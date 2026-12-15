"""Generate dynamic-subset WOFF2 files and CSS stylesheets for web distribution."""

from __future__ import annotations

import argparse
import io
import json
import os
import re
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from pathlib import Path

from fontTools.subset import Options, Subsetter
from fontTools.ttLib import TTFont

_WORKER_SFNT_BYTES: bytes = b""


@dataclass(frozen=True)
class SubsetPlan:
    index: int
    name: str
    codepoints: tuple[int, ...]


def parse_hex_ranges(spec: str) -> set[int]:
    codepoints: set[int] = set()
    for raw_part in spec.split(","):
        part = raw_part.strip()
        if not part:
            continue
        if part.upper().startswith("U+"):
            part = part[2:]
        if "-" in part:
            start_str, end_str = part.split("-", 1)
            start = int(start_str, 16)
            end = int(end_str, 16)
            if start > end:
                raise ValueError(f"invalid unicode range: {raw_part!r}")
            codepoints.update(range(start, end + 1))
        else:
            codepoints.add(int(part, 16))
    return codepoints


def format_unicode_range(codepoints: tuple[int, ...], *, compact: bool) -> str:
    if not codepoints:
        raise ValueError("cannot format an empty codepoint set")
    ordered = sorted(codepoints)
    ranges: list[tuple[int, int]] = []
    start = prev = ordered[0]
    for cp in ordered[1:]:
        if cp == prev + 1:
            prev = cp
        else:
            ranges.append((start, prev))
            start = prev = cp
    ranges.append((start, prev))

    parts: list[str] = []
    for lo, hi in ranges:
        if compact:
            parts.append(f"U+{lo:X}" if lo == hi else f"U+{lo:X}-{hi:X}")
        else:
            parts.append(f"U+{lo:04X}" if lo == hi else f"U+{lo:04X}-{hi:04X}")
    return ("," if compact else ", ").join(parts)


def _split_evenly(items: list[int], max_chunk_size: int) -> list[tuple[int, ...]]:
    if not items:
        return []
    if max_chunk_size <= 0:
        raise ValueError("chunk_size must be positive")
    chunk_count = (len(items) + max_chunk_size - 1) // max_chunk_size
    base_size, remainder = divmod(len(items), chunk_count)
    chunks: list[tuple[int, ...]] = []
    cursor = 0
    for i in range(chunk_count):
        size = base_size + (1 if i < remainder else 0)
        chunks.append(tuple(items[cursor : cursor + size]))
        cursor += size
    return chunks


def build_subset_plans(
    font_codepoints: set[int], config: dict
) -> tuple[SubsetPlan, ...]:
    remaining = set(font_codepoints)
    plans: list[SubsetPlan] = []

    for group in config.get("groups", []):
        name = str(group["name"])
        raw_ranges = group["ranges"]
        range_spec = (
            ",".join(raw_ranges) if isinstance(raw_ranges, list) else str(raw_ranges)
        )
        matched = sorted(parse_hex_ranges(range_spec) & remaining)
        if not matched:
            continue
        remaining.difference_update(matched)

        chunk_size = group.get("chunk_size")
        if chunk_size is None:
            plans.append(SubsetPlan(len(plans), name, tuple(matched)))
        else:
            chunks = _split_evenly(matched, int(chunk_size))
            for part_index, chunk in enumerate(chunks, start=1):
                part_name = name if len(chunks) == 1 else f"{name}-{part_index}"
                plans.append(SubsetPlan(len(plans), part_name, chunk))

    if remaining:
        fallback = config.get("fallback", {})
        fallback_name = str(fallback.get("name", "other"))
        fallback_chunk_size = int(fallback.get("chunk_size", 500))
        chunks = _split_evenly(sorted(remaining), fallback_chunk_size)
        for part_index, chunk in enumerate(chunks, start=1):
            part_name = (
                fallback_name
                if len(chunks) == 1
                else f"{fallback_name}-{part_index}"
            )
            plans.append(SubsetPlan(len(plans), part_name, chunk))

    if not plans:
        raise ValueError("font contains no mapped Unicode codepoints")
    return tuple(plans)


def extract_font_metadata(font: TTFont) -> tuple[str, int, str]:
    name_table = font["name"]
    family = (
        name_table.getDebugName(16)
        or name_table.getDebugName(1)
        or "UnnamedFont"
    )
    weight = int(font["OS/2"].usWeightClass) if "OS/2" in font else 400
    is_italic = bool(font["head"].macStyle & 0x02) or (
        "OS/2" in font and bool(font["OS/2"].fsSelection & 0x01)
    )
    style = "italic" if is_italic else "normal"
    return family, weight, style


def decode_sfnt_bytes(source_bytes: bytes) -> bytes:
    """Decompress WOFF/WOFF2 once so subset workers skip repeated Brotli decoding."""
    with TTFont(io.BytesIO(source_bytes), recalcTimestamp=False) as font:
        if font.flavor is None:
            return source_bytes
        font.flavor = None
        buffer = io.BytesIO()
        font.save(buffer)
        return buffer.getvalue()


def create_woff2_subset(sfnt_bytes: bytes, codepoints: tuple[int, ...]) -> bytes:
    with TTFont(io.BytesIO(sfnt_bytes), recalcTimestamp=False) as font:
        # Glyphs changes the source font's modified time on every export. Keep
        # subset metadata stable when the font's actual contents are unchanged.
        font["head"].modified = font["head"].created
        options = Options()
        options.flavor = "woff2"
        options.layout_features = ["*"]
        options.name_IDs = ["*"]
        options.name_languages = ["*"]
        options.notdef_outline = True
        options.recalc_timestamp = False

        subsetter = Subsetter(options)
        subsetter.populate(unicodes=codepoints)
        subsetter.subset(font)

        # TTFont.save() reads font.flavor directly rather than Options.flavor.
        font.flavor = "woff2"
        buffer = io.BytesIO()
        font.save(buffer)
        return buffer.getvalue()


def _init_subset_worker(sfnt_bytes: bytes) -> None:
    global _WORKER_SFNT_BYTES
    _WORKER_SFNT_BYTES = sfnt_bytes


def _build_subset_in_worker(
    task: tuple[tuple[int, ...], Path],
) -> int:
    codepoints, output_path = task
    subset_bytes = create_woff2_subset(_WORKER_SFNT_BYTES, codepoints)
    write_bytes_atomically(output_path, subset_bytes)
    return len(subset_bytes)


def write_bytes_atomically(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = path.with_name(path.name + ".tmp")
    try:
        temporary_path.write_bytes(data)
        os.replace(temporary_path, path)
    finally:
        temporary_path.unlink(missing_ok=True)


def _relative_posix_url(css_path: Path, font_path: Path) -> str:
    rel = Path(os.path.relpath(font_path, css_path.parent)).as_posix()
    if not rel.startswith(("./", "../")):
        rel = f"./{rel}"
    return rel


def render_css(
    plans: tuple[SubsetPlan, ...],
    subset_paths: list[Path],
    css_path: Path,
    *,
    font_family: str,
    font_weight: int,
    font_style: str,
    font_display: str,
    minify: bool,
) -> str:
    escaped_family = font_family.replace("\\", "\\\\").replace("'", "\\'")
    blocks: list[str] = []

    for plan, subset_path in zip(plans, subset_paths):
        url = _relative_posix_url(css_path, subset_path)
        unicode_range = format_unicode_range(plan.codepoints, compact=minify)

        if minify:
            # Unquoted url() is valid when no whitespace or CSS URL delimiters appear.
            needs_quotes = any(ch in url for ch in " \t\n\"'()")
            url_token = f"'{url}'" if needs_quotes else url
            blocks.append(
                f"@font-face{{"
                f"font-family:'{escaped_family}';"
                f"font-style:{font_style};"
                f"font-weight:{font_weight};"
                f"font-display:{font_display};"
                f"src:url({url_token}) format('woff2');"
                f"unicode-range:{unicode_range}"
                f"}}"
            )
        else:
            blocks.append(
                f"/* [{plan.index}] {plan.name} */\n"
                f"@font-face {{\n"
                f"  font-family: '{escaped_family}';\n"
                f"  font-style: {font_style};\n"
                f"  font-weight: {font_weight};\n"
                f"  font-display: {font_display};\n"
                f"  src: url('{url}') format('woff2');\n"
                f"  unicode-range: {unicode_range};\n"
                f"}}\n"
            )

    return "".join(blocks) if minify else "\n".join(blocks)


def _parse_css_font_faces(css_path: Path) -> list[tuple[Path, set[int]]]:
    text = css_path.read_text(encoding="utf-8")
    raw_blocks = re.findall(r"@font-face\s*\{([^}]+)\}", text)
    parsed: list[tuple[Path, set[int]]] = []
    for block in raw_blocks:
        url_match = re.search(r"url\(\s*['\"]?([^'\")]+)['\"]?\s*\)", block)
        range_match = re.search(r"unicode-range\s*:\s*([^;]+)", block)
        if not url_match or not range_match:
            raise RuntimeError(f"{css_path}: malformed @font-face block")
        resolved = (css_path.parent / url_match.group(1)).resolve()
        codepoints = parse_hex_ranges(range_match.group(1))
        parsed.append((resolved, codepoints))
    return parsed


def validate_outputs(
    source_bytes: bytes,
    plans: tuple[SubsetPlan, ...],
    subset_paths: list[Path],
    css_path: Path,
    min_css_path: Path,
) -> None:
    with TTFont(io.BytesIO(source_bytes), recalcTimestamp=False) as source_font:
        expected_cmap = set((source_font.getBestCmap() or {}).keys())
        source_name_ids = {rec.nameID for rec in source_font["name"].names}
        required_name_ids = source_name_ids & {0, 1, 2, 13}

    covered_cmap: set[int] = set()
    for plan, subset_path in zip(plans, subset_paths):
        if not subset_path.is_file() or subset_path.stat().st_size == 0:
            raise RuntimeError(f"missing or empty subset file: {subset_path}")
        with TTFont(subset_path, recalcTimestamp=False) as subset_font:
            if subset_font.flavor != "woff2":
                raise RuntimeError(f"{subset_path} is not a WOFF2 font")
            subset_cmap = set((subset_font.getBestCmap() or {}).keys())
            expected = set(plan.codepoints)
            if not expected.issubset(subset_cmap):
                missing = len(expected - subset_cmap)
                raise RuntimeError(
                    f"{subset_path} is missing {missing} expected codepoints"
                )
            subset_name_ids = {rec.nameID for rec in subset_font["name"].names}
            if not required_name_ids.issubset(subset_name_ids):
                raise RuntimeError(
                    f"{subset_path} dropped required name records: "
                    f"{sorted(required_name_ids - subset_name_ids)}"
                )
            covered_cmap.update(subset_cmap)

    if covered_cmap != expected_cmap:
        raise RuntimeError(
            f"subset coverage mismatch: missing={len(expected_cmap - covered_cmap)}, "
            f"extra={len(covered_cmap - expected_cmap)}"
        )

    for stylesheet in (css_path, min_css_path):
        entries = _parse_css_font_faces(stylesheet)
        if len(entries) != len(plans):
            raise RuntimeError(
                f"{stylesheet}: expected {len(plans)} @font-face rules, found {len(entries)}"
            )
        seen: set[int] = set()
        for resolved_path, codepoints in entries:
            if not resolved_path.is_file() or resolved_path.stat().st_size == 0:
                raise RuntimeError(
                    f"{stylesheet}: broken font URL {resolved_path}"
                )
            overlap = seen & codepoints
            if overlap:
                raise RuntimeError(
                    f"{stylesheet}: overlapping unicode-range ({len(overlap)} codepoints)"
                )
            seen.update(codepoints)
        if seen != expected_cmap:
            raise RuntimeError(
                f"{stylesheet}: unicode-range coverage mismatch "
                f"(missing={len(expected_cmap - seen)}, extra={len(seen - expected_cmap)})"
            )


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Build dynamic-subset WOFF2 files and CSS stylesheets."
    )
    parser.add_argument(
        "--input", required=True, type=Path, help="source WOFF2/TTF/OTF font"
    )
    parser.add_argument(
        "--subsets", required=True, type=Path, help="subset plan JSON file"
    )
    parser.add_argument(
        "--output-dir",
        required=True,
        type=Path,
        help="directory to write subset WOFF2 files",
    )
    parser.add_argument(
        "--css", required=True, type=Path, help="readable CSS output path"
    )
    parser.add_argument(
        "--min-css",
        required=True,
        type=Path,
        help="minified distribution CSS output path",
    )
    parser.add_argument(
        "--font-family",
        default=None,
        help="override CSS font-family (defaults to font name table)",
    )
    parser.add_argument(
        "--font-display",
        default="swap",
        help="CSS font-display descriptor (default: swap)",
    )
    parser.add_argument(
        "--subset-prefix",
        default=None,
        help="filename prefix for subset WOFF2 files (defaults to input stem)",
    )
    parser.add_argument(
        "--workers",
        type=int,
        default=None,
        help="worker processes for parallel WOFF2 generation (default: CPU count)",
    )
    args = parser.parse_args()

    source_bytes = args.input.read_bytes()
    config = json.loads(args.subsets.read_text(encoding="utf-8"))

    with TTFont(io.BytesIO(source_bytes), recalcTimestamp=False) as font:
        font_cmap = set((font.getBestCmap() or {}).keys())
        detected_family, font_weight, font_style = extract_font_metadata(font)

    font_family = args.font_family or detected_family
    subset_prefix = args.subset_prefix or args.input.stem
    plans = build_subset_plans(font_cmap, config)

    args.output_dir.mkdir(parents=True, exist_ok=True)
    subset_paths = [
        args.output_dir / f"{subset_prefix}.subset.{plan.index}.woff2"
        for plan in plans
    ]
    sfnt_bytes = decode_sfnt_bytes(source_bytes)
    tasks = [(plan.codepoints, path) for plan, path in zip(plans, subset_paths)]
    worker_count = args.workers if args.workers is not None else (os.cpu_count() or 1)
    worker_count = max(1, min(worker_count, len(tasks)))

    if worker_count == 1:
        _init_subset_worker(sfnt_bytes)
        total_woff2_bytes = sum(_build_subset_in_worker(task) for task in tasks)
    else:
        with ProcessPoolExecutor(
            max_workers=worker_count,
            initializer=_init_subset_worker,
            initargs=(sfnt_bytes,),
        ) as executor:
            total_woff2_bytes = sum(executor.map(_build_subset_in_worker, tasks))

    expected_names = {path.name for path in subset_paths}
    for existing in args.output_dir.glob(f"{subset_prefix}.subset.*.woff2"):
        if existing.name not in expected_names:
            existing.unlink()

    css_text = render_css(
        plans,
        subset_paths,
        args.css,
        font_family=font_family,
        font_weight=font_weight,
        font_style=font_style,
        font_display=args.font_display,
        minify=False,
    )
    min_css_text = render_css(
        plans,
        subset_paths,
        args.min_css,
        font_family=font_family,
        font_weight=font_weight,
        font_style=font_style,
        font_display=args.font_display,
        minify=True,
    )

    write_bytes_atomically(args.css, css_text.encode("utf-8"))
    write_bytes_atomically(args.min_css, min_css_text.encode("utf-8"))

    validate_outputs(source_bytes, plans, subset_paths, args.css, args.min_css)

    print(
        f"Built {len(plans)} dynamic subsets ({total_woff2_bytes:,} bytes total) "
        f"in {args.output_dir}"
    )
    print(f"Wrote {args.css} ({args.css.stat().st_size:,} bytes)")
    print(f"Wrote {args.min_css} ({args.min_css.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
