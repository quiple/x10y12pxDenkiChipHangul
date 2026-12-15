![GitHub Downloads (all assets, all releases)](https://img.shields.io/github/downloads/quiple/x10y12pxDenkiChipHangul/total)

# x10y12pxDenkiChipHangul (전기칩 한글)

![A specimen of x10y12pxDenkiChipHangul](./documentation/x10y12pxDenkiChipHangul.png)

x10y12pxDenkiChipHangul is a 12-pixel Korean and Japanese pixel font. It extends [x8y12pxDenkiChip (でんきチップ)](https://github.com/hicchicc/x8y12pxDenkiChip), the Japanese pixel font designed by [hicc (患者長ひっく)](https://x.com/hicchicc), with Hangul and additional characters for Korean text. The project is intended for games, user interfaces, web pages, and other settings that benefit from crisp, compact pixel lettering.

Except for Hangul and the other newly added characters, the glyph shapes inherited from x8y12pxDenkiChip are preserved unchanged. See the [live demo](https://blog.quiple.dev/font/denkichip-hangul) for an interactive specimen.

## Language and character support

The font includes Latin, Hangul, Hiragana, Katakana, punctuation, symbols, and a selection of CJK unified ideographs. Its Korean repertoire contains 4,358 Hangul syllables from Adobe-KR-0 and Adobe-KR-1. It also supports all 2,965 JIS Level 1 kanji used in Japanese text.

## Webfont (Dynamic Subset)

Dynamic-subset WOFF2 files and CSS stylesheets are provided under [`fonts/webfonts/`](./fonts/webfonts/) using Google Fonts ML slicing patterns (as used by [`font-range`](https://github.com/black7375/font-range)) across Western (`Noto Sans`), Korean (`Noto Sans KR`), and Japanese (`Noto Sans JP`) ranges so browsers only download the character subsets used on a page:

- `fonts/webfonts/x10y12pxDenkiChipHangul-dynamic-subset.min.css` — minified CSS for production deployment
- `fonts/webfonts/x10y12pxDenkiChipHangul-dynamic-subset.css` — unminified CSS for inspection
- `fonts/webfonts/dynamic-subset/` — subset WOFF2 files referenced via relative URLs

```html
<link rel="stylesheet" href="./fonts/webfonts/x10y12pxDenkiChipHangul-dynamic-subset.min.css">
```

```css
body {
  font-family: 'x10y12pxDenkiChipHangul', sans-serif;
}
```

## Building

The build currently requires macOS because it uses [Glyphs 4](https://glyphsapp.com/) and the [Glyphs command-line tool](https://pypi.org/project/glyphs-cli/).

Install the following prerequisites:

- Glyphs 4 or later with a valid license and its Python framework installed via the Glyphs Plugin Manager
- The `BDF` plug-in from the modified [`quiple/BDFFileFormat`](https://github.com/quiple/BDFFileFormat) repository, installed in Glyphs 4
- Python 3.10 or later
- Make

Create the project-specific Python environment and install the pinned dependencies:

```sh
make setup
```

Build all font formats from the repository root:

```sh
make
```

The build uses the Python framework installed by Glyphs 4 for the BDF export. If your Glyphs Python framework is installed elsewhere, pass the path to its `Python` binary:

```sh
make GLYPHS_PYTHON="/path/to/Python.framework/Versions/3.14/Python"
```

The build outputs OTF, TTF, WOFF2, dynamic-subset WOFF2 + CSS, and BDF font files.

To regenerate only the dynamic-subset WOFF2 files and CSS from the existing `fonts/webfonts/x10y12pxDenkiChipHangul.woff2` (without requiring Glyphs 4):

```sh
make webfonts
```

After Glyphs exports the OTF, fontTools restores its CFF font matrix to match the units per em. This preserves the intended pixel size in Photoshop.

After the outline TTF is generated, fontTools embeds integer-scaled 1-bit `EBDT`/`EBLC` bitmap strikes at 12, 24, 36, 48, and 60 pixels per em.

## License

Copyright 2026 Lee Minseo (`quiple@quiple.dev`).

Copyright 2026 The x8y12pxDenkiChip Project Authors ([github.com/hicchicc/x8y12pxDenkiChip](https://github.com/hicchicc/x8y12pxDenkiChip)).

This Font Software is licensed under the SIL Open Font License, Version 1.1. The license is included in this repository as [`OFL.txt`](./OFL.txt) and is also available with a FAQ at [openfontlicense.org](https://openfontlicense.org/).

## Credits

- [hicc (患者長ひっく)](https://x.com/hicchicc) and the [x8y12pxDenkiChip project authors](https://github.com/hicchicc/x8y12pxDenkiChip) — original x8y12pxDenkiChip design
- [Lee Minseo (quiple)](https://quiple.dev) (quiple@quiple.dev) — Korean extension, additional glyph design, font engineering, and project maintenance
- [Kim Kyeowool (kwxl)](https://github.com/kwxl) — dynamic-subset webfonts and build integration

The official copyright authors and project contributors are also listed in [`AUTHORS.txt`](./AUTHORS.txt) and [`CONTRIBUTORS.txt`](./CONTRIBUTORS.txt).
