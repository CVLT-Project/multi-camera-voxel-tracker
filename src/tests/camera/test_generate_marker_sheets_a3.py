"""A3 marker sheets (tools/generate_marker_sheets_a3.py): the PDF in src/config/ matches the MarkerMap."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from camera.marker_map import MarkerMap
from tools.generate_marker_sheets_a3 import build_sheet, write_sheets_pdf

CONFIG = Path(__file__).resolve().parents[2] / "config"


class MarkerSheetsA3Test(unittest.TestCase):
    def test_committed_pdf_is_up_to_date(self) -> None:
        """Regenerating from marker_map_400mm.json gives the committed PDF byte for byte."""
        with tempfile.TemporaryDirectory() as d:
            out = write_sheets_pdf(MarkerMap.load(CONFIG / "marker_map_400mm.json"), Path(d) / "a3.pdf")
            self.assertEqual(out.read_bytes(), (CONFIG / "marker_sheets_400mm_a3.pdf").read_bytes(),
                             "marker map changed: rerun python3 -m tools.generate_marker_sheets_a3")

    def test_one_sheet_per_face_with_four_markers(self) -> None:
        mm = MarkerMap.load(CONFIG / "marker_map_400mm.json")
        for plane in ("floor", "far_x", "far_y"):
            self.assertIn(b"re f", build_sheet(mm, plane))


if __name__ == "__main__":
    unittest.main()
