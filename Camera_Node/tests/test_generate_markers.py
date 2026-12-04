"""Tests for printable ArUco calibration marker generator (tools/generate_markers.py)."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import cv2

from camera.calibrator import detect_known_markers
from common.setup_identity import MarkerMap
from tools.generate_markers import (
    main as markers_main,
    marker_orientation_labels,
    write_markers_pdf,
    write_markers_pngs,
)


class GenerateMarkersTests(unittest.TestCase):
    def setUp(self) -> None:
        self.map_path = Path(__file__).resolve().parent.parent / "config" / "marker_map_400mm.json"
        self.marker_map = MarkerMap.load(self.map_path)

    def test_marker_orientation_labels_match_cube_planes(self) -> None:
        up0, right0, ctr0 = marker_orientation_labels(self.marker_map.markers[0])
        self.assertEqual((up0, right0, ctr0), ("+Y", "+X", (100.0, 100.0, 0.0)))

        up4, right4, ctr4 = marker_orientation_labels(self.marker_map.markers[4])
        self.assertEqual((up4, right4, ctr4), ("+Z", "-Y", (400.0, 100.0, 100.0)))

        up8, right8, ctr8 = marker_orientation_labels(self.marker_map.markers[8])
        self.assertEqual((up8, right8, ctr8), ("+Z", "+X", (100.0, 400.0, 100.0)))

    def test_generate_pdf_and_png_markers_all_detect_upright(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_pdf = Path(tmp) / "markers_test.pdf"
            png_dir = Path(tmp) / "pngs"

            rc = markers_main([
                "--marker-map",
                str(self.map_path),
                "--out-pdf",
                str(out_pdf),
                "--png-dir",
                str(png_dir),
                "--dpi",
                "150",
            ])
            self.assertEqual(rc, 0)
            self.assertTrue(out_pdf.exists())
            pdf_bytes = out_pdf.read_bytes()
            self.assertTrue(pdf_bytes.startswith(b"%PDF-1.4"))
            self.assertIn(b"/Count 12", pdf_bytes)
            self.assertIn(b"VLT Calibration Marker  |  ID 0  |  Panel: floor", pdf_bytes)
            self.assertIn(b"VLT Calibration Marker  |  ID 11  |  Panel: far_y", pdf_bytes)

            pngs = sorted(png_dir.glob("marker_*.png"))
            self.assertEqual(len(pngs), 12)
            for expected_id, png_path in enumerate(pngs):
                img = cv2.imread(str(png_path), cv2.IMREAD_COLOR)
                self.assertIsNotNone(img)
                ids, corners, _planes = detect_known_markers(img, self.marker_map)
                self.assertEqual(ids, [expected_id])
                c = corners[0]  # TL, TR, BR, BL in image coordinates
                self.assertGreater(c[1][0], c[0][0])  # TR.u > TL.u (upright)
                self.assertGreater(c[3][1], c[0][1])  # BL.v > TL.v (upright)


if __name__ == "__main__":
    unittest.main()
