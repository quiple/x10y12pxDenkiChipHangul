import io
from pathlib import Path
import sys
import unittest

from fontTools.ttLib import TTFont

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "sources"))
from build_webfonts import create_woff2_subset


class WebfontReproducibilityTests(unittest.TestCase):
    def test_export_timestamp_does_not_change_subset(self):
        source = ROOT / "fonts/webfonts/x10y12pxDenkiChipHangul.woff2"

        def export(modified_offset, width_offset=0):
            with TTFont(source, recalcTimestamp=False) as font:
                font["head"].modified += modified_offset
                glyph_name = font.getBestCmap()[ord("A")]
                width, left_side_bearing = font["hmtx"][glyph_name]
                font["hmtx"][glyph_name] = (width + width_offset, left_side_bearing)
                font.flavor = None
                sfnt = io.BytesIO()
                font.save(sfnt)
            return create_woff2_subset(sfnt.getvalue(), (ord("A"),))

        original = export(0)
        self.assertEqual(original, export(3600))
        self.assertNotEqual(original, export(3600, width_offset=1))


if __name__ == "__main__":
    unittest.main()
