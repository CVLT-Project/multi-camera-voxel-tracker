"""Generate print-ready ArUco calibration markers from a MarkerMap JSON file.

Outputs:
- A multi-page A4 PDF (default: ``Camera_Node/config/markers_400mm_a4.pdf``) with
  one marker per sheet at exact physical dimensions (``coded_square_mm`` plus
  ``white_margin_mm`` cut box), orientation arrows derived from ``corners_mm``,
  and a 100 mm ruler bar to verify 100% print scaling.
- Optional high-DPI PNG sheets via ``--png-dir``.
"""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Sequence

import cv2
import numpy as np

from common.setup_identity import MarkerDef, MarkerMap

MM_TO_PT = 72.0 / 25.4
A4_WIDTH_MM = 210.0
A4_HEIGHT_MM = 297.0


def _axis_label(vec: np.ndarray) -> str:
    """Format a 3D unit-like edge vector into a readable cube-axis string."""
    idx = int(np.argmax(np.abs(vec)))
    sign = "+" if vec[idx] >= 0 else "-"
    axis = ("X", "Y", "Z")[idx]
    return f"{sign}{axis}"


def marker_orientation_labels(marker: MarkerDef) -> tuple[str, str, tuple[float, float, float]]:
    """Return (top_axis_label, right_axis_label, center_mm) from marker corners_mm."""
    c = np.asarray(marker.corners_mm, dtype=np.float64)
    tl, tr, _br, bl = c[0], c[1], c[2], c[3]
    right_vec = tr - tl
    up_vec = tl - bl
    center = tuple(float(v) for v in c.mean(axis=0))
    return _axis_label(up_vec), _axis_label(right_vec), (center[0], center[1], center[2])


def _pdf_escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _pdf_text(x_mm: float, y_mm: float, text: str, size_pt: float = 11.0, bold: bool = False) -> str:
    font = "/F2" if bold else "/F1"
    return (
        f"BT {font} {size_pt:.2f} Tf "
        f"{x_mm * MM_TO_PT:.3f} {y_mm * MM_TO_PT:.3f} Td "
        f"({_pdf_escape(text)}) Tj ET"
    )


def _aruco_grid(marker_id: int) -> np.ndarray:
    """Return 6x6 uint8 grid (0=black, 255=white) for DICT_4X4_50 marker_id."""
    aruco_dict = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_50)
    return cv2.aruco.generateImageMarker(aruco_dict, int(marker_id), 6)


def _build_marker_page_stream(marker_map: MarkerMap, marker: MarkerDef) -> bytes:
    """Build exact-scale PDF vector drawing commands for one A4 sheet."""
    coded_mm = float(marker_map.coded_square_mm)
    margin_mm = float(marker_map.white_margin_mm)
    outer_mm = coded_mm + 2.0 * margin_mm

    cx_mm = A4_WIDTH_MM / 2.0
    cy_mm = 152.0  # centered vertically with room for header + scale bar

    up_axis, right_axis, center_mm = marker_orientation_labels(marker)
    grid = _aruco_grid(marker.marker_id)
    n_cells = grid.shape[0]
    cell_mm = coded_mm / float(n_cells)

    code_left = cx_mm - coded_mm / 2.0
    code_bottom = cy_mm - coded_mm / 2.0
    code_top = cy_mm + coded_mm / 2.0
    outer_left = cx_mm - outer_mm / 2.0
    outer_bottom = cy_mm - outer_mm / 2.0
    outer_top = cy_mm + outer_mm / 2.0
    outer_right = cx_mm + outer_mm / 2.0

    cmds: list[str] = []

    # Header block
    cmds.append("0 0 0 rg")
    cmds.append(
        _pdf_text(
            20.0,
            274.0,
            f"VLT Calibration Marker  |  ID {marker.marker_id}  |  Panel: {marker.plane}",
            size_pt=15.0,
            bold=True,
        )
    )
    cmds.append(
        _pdf_text(
            20.0,
            265.0,
            (
                f"Center: ({center_mm[0]:.0f}, {center_mm[1]:.0f}, {center_mm[2]:.0f}) mm   |   "
                f"Dict: {marker_map.dictionary}   |   "
                f"Coded: {coded_mm:.0f}x{coded_mm:.0f} mm   |   "
                f"Cut box: {outer_mm:.0f}x{outer_mm:.0f} mm"
            ),
            size_pt=9.5,
        )
    )
    cmds.append(
        _pdf_text(
            20.0,
            257.0,
            f"Cube orientation when mounted: TOP points to {up_axis}, RIGHT points to {right_axis}",
            size_pt=9.5,
            bold=True,
        )
    )

    # TOP arrow (above the white margin, outside quiet zone)
    arrow_y0 = outer_top + 6.0
    arrow_y1 = outer_top + 19.0
    cmds.append("0 0 0 RG 1.4 w")
    cmds.append(
        f"{cx_mm * MM_TO_PT:.3f} {arrow_y0 * MM_TO_PT:.3f} m "
        f"{cx_mm * MM_TO_PT:.3f} {arrow_y1 * MM_TO_PT:.3f} l S"
    )
    cmds.append(
        f"{(cx_mm - 2.5) * MM_TO_PT:.3f} {(arrow_y1 - 4.0) * MM_TO_PT:.3f} m "
        f"{cx_mm * MM_TO_PT:.3f} {arrow_y1 * MM_TO_PT:.3f} l "
        f"{(cx_mm + 2.5) * MM_TO_PT:.3f} {(arrow_y1 - 4.0) * MM_TO_PT:.3f} l S"
    )
    cmds.append(_pdf_text(cx_mm - 12.0, arrow_y1 + 3.0, f"TOP ({up_axis})", size_pt=11.0, bold=True))

    # RIGHT arrow (to the right of the cut box)
    rx0 = outer_right + 5.0
    rx1 = outer_right + 17.0
    cmds.append(
        f"{rx0 * MM_TO_PT:.3f} {cy_mm * MM_TO_PT:.3f} m "
        f"{rx1 * MM_TO_PT:.3f} {cy_mm * MM_TO_PT:.3f} l S"
    )
    cmds.append(
        f"{(rx1 - 4.0) * MM_TO_PT:.3f} {(cy_mm + 2.5) * MM_TO_PT:.3f} m "
        f"{rx1 * MM_TO_PT:.3f} {cy_mm * MM_TO_PT:.3f} l "
        f"{(rx1 - 4.0) * MM_TO_PT:.3f} {(cy_mm - 2.5) * MM_TO_PT:.3f} l S"
    )
    cmds.append(_pdf_text(rx1 + 2.0, cy_mm - 1.5, f"RIGHT ({right_axis})", size_pt=10.0, bold=True))

    # Dashed outer cut line (120 x 120 mm white margin boundary)
    cmds.append("0.45 0.45 0.45 RG 0.7 w [4 4] 0 d")
    cmds.append(
        f"{outer_left * MM_TO_PT:.3f} {outer_bottom * MM_TO_PT:.3f} "
        f"{outer_mm * MM_TO_PT:.3f} {outer_mm * MM_TO_PT:.3f} re S"
    )
    cmds.append("[] 0 d")

    # External alignment ticks for the 90 x 90 mm coded square edges (placed outside cut box)
    cmds.append("0.3 0.3 0.3 RG 0.6 w")
    code_right = code_left + coded_mm
    for x_tick in (code_left, code_right):
        cmds.append(
            f"{x_tick * MM_TO_PT:.3f} {(outer_bottom - 4.0) * MM_TO_PT:.3f} m "
            f"{x_tick * MM_TO_PT:.3f} {outer_bottom * MM_TO_PT:.3f} l S"
        )
        cmds.append(
            f"{x_tick * MM_TO_PT:.3f} {outer_top * MM_TO_PT:.3f} m "
            f"{x_tick * MM_TO_PT:.3f} {(outer_top + 4.0) * MM_TO_PT:.3f} l S"
        )
    for y_tick in (code_bottom, code_top):
        cmds.append(
            f"{(outer_left - 4.0) * MM_TO_PT:.3f} {y_tick * MM_TO_PT:.3f} m "
            f"{outer_left * MM_TO_PT:.3f} {y_tick * MM_TO_PT:.3f} l S"
        )
        cmds.append(
            f"{outer_right * MM_TO_PT:.3f} {y_tick * MM_TO_PT:.3f} m "
            f"{(outer_right + 4.0) * MM_TO_PT:.3f} {y_tick * MM_TO_PT:.3f} l S"
        )

    # Exact ArUco black cells (row=0 is top edge -> PDF y goes up)
    cmds.append("0 0 0 rg")
    for row in range(n_cells):
        y0_mm = code_top - (row + 1) * cell_mm
        for col in range(n_cells):
            if int(grid[row, col]) == 0:
                x0_mm = code_left + col * cell_mm
                cmds.append(
                    f"{x0_mm * MM_TO_PT:.3f} {y0_mm * MM_TO_PT:.3f} "
                    f"{cell_mm * MM_TO_PT:.3f} {cell_mm * MM_TO_PT:.3f} re f"
                )

    # Subtle bottom-left note inside quiet margin? Keep quiet zone 100% pure white!
    cmds.append(_pdf_text(outer_left, outer_bottom - 9.0, "Dashed box = 120x120 mm cut line (keep 15 mm white margin clean)", size_pt=8.5))

    # 100 mm calibration scale check bar at bottom of page
    bar_x0 = 20.0
    bar_x1 = 120.0
    bar_y = 32.0
    cmds.append("0 0 0 RG 1.2 w")
    cmds.append(f"{bar_x0 * MM_TO_PT:.3f} {bar_y * MM_TO_PT:.3f} m {bar_x1 * MM_TO_PT:.3f} {bar_y * MM_TO_PT:.3f} l S")
    for tick_mm, h_mm, label in ((0.0, 4.0, "0 mm"), (50.0, 3.0, "50 mm"), (100.0, 4.0, "100 mm")):
        tx = bar_x0 + tick_mm
        cmds.append(f"{tx * MM_TO_PT:.3f} {(bar_y - h_mm) * MM_TO_PT:.3f} m {tx * MM_TO_PT:.3f} {(bar_y + h_mm) * MM_TO_PT:.3f} l S")
        cmds.append(_pdf_text(tx - 3.0, bar_y - 8.5, label, size_pt=8.5))
    cmds.append(
        _pdf_text(
            20.0,
            16.0,
            'PRINT AT 100% SCALE ("Actual size", disable "Fit to page"). Verify this bar measures exactly 100.0 mm.',
            size_pt=9.5,
            bold=True,
        )
    )

    return ("\n".join(cmds) + "\n").encode("ascii")


def write_markers_pdf(marker_map: MarkerMap, out_pdf: Path) -> Path:
    """Write a multi-page exact-scale A4 PDF containing all markers in marker_map."""
    markers = [marker_map.markers[mid] for mid in sorted(marker_map.markers)]
    w_pt = A4_WIDTH_MM * MM_TO_PT
    h_pt = A4_HEIGHT_MM * MM_TO_PT

    # Object numbering:
    # 1 = Catalog, 2 = Pages, 3 = Helvetica, 4 = Helvetica-Bold
    # Per marker i (0..N-1): page_obj = 5 + 2*i, content_obj = 6 + 2*i
    objects: list[bytes] = []
    page_ids = [5 + 2 * i for i in range(len(markers))]

    objects.append(b"<< /Type /Catalog /Pages 2 0 R >>")
    kids = " ".join(f"{pid} 0 R" for pid in page_ids)
    objects.append(f"<< /Type /Pages /Kids [ {kids} ] /Count {len(markers)} >>".encode("ascii"))
    objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>")

    for i, marker in enumerate(markers):
        content_id = 6 + 2 * i
        stream = _build_marker_page_stream(marker_map, marker)
        page_dict = (
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {w_pt:.3f} {h_pt:.3f}] "
            f"/Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> "
            f"/Contents {content_id} 0 R >>"
        ).encode("ascii")
        content_obj = (
            f"<< /Length {len(stream)} >>\nstream\n".encode("ascii")
            + stream
            + b"endstream"
        )
        objects.append(page_dict)
        objects.append(content_obj)

    parts: list[bytes] = [b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n"]
    offsets: list[int] = [0]
    for obj_num, body in enumerate(objects, start=1):
        offsets.append(sum(len(p) for p in parts))
        parts.append(f"{obj_num} 0 obj\n".encode("ascii") + body + b"\nendobj\n")

    xref_offset = sum(len(p) for p in parts)
    xref_lines = [f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode("ascii")]
    for off in offsets[1:]:
        xref_lines.append(f"{off:010d} 00000 n \n".encode("ascii"))
    trailer = (
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
        f"startxref\n{xref_offset}\n%%EOF\n"
    ).encode("ascii")

    out_pdf.parent.mkdir(parents=True, exist_ok=True)
    out_pdf.write_bytes(b"".join(parts + xref_lines + [trailer]))
    return out_pdf


def write_markers_pngs(marker_map: MarkerMap, out_dir: Path, dpi: int = 300) -> list[Path]:
    """Write individual 120x120 mm (exact DPI) marker PNGs into out_dir."""
    out_dir.mkdir(parents=True, exist_ok=True)
    px_per_mm = dpi / 25.4
    coded_px = int(round(marker_map.coded_square_mm * px_per_mm))
    # Snap coded_px to a multiple of 6 for crisp cell edges
    coded_px = max(60, (coded_px // 6) * 6)
    margin_px = int(round(marker_map.white_margin_mm * px_per_mm))
    total_px = coded_px + 2 * margin_px

    written: list[Path] = []
    for mid in sorted(marker_map.markers):
        m = marker_map.markers[mid]
        grid = _aruco_grid(mid)
        cell_px = coded_px // 6
        coded_img = np.repeat(np.repeat(grid, cell_px, axis=0), cell_px, axis=1)
        canvas = np.full((total_px, total_px), 255, dtype=np.uint8)
        canvas[margin_px : margin_px + coded_px, margin_px : margin_px + coded_px] = coded_img
        out_path = out_dir / f"marker_{mid:02d}_{m.plane}.png"
        cv2.imwrite(str(out_path), canvas)
        written.append(out_path)
    return written


def _build_arg_parser() -> argparse.ArgumentParser:
    default_map = Path(__file__).resolve().parent.parent / "config" / "marker_map_400mm.json"
    default_pdf = Path(__file__).resolve().parent.parent / "config" / "markers_400mm_a4.pdf"
    p = argparse.ArgumentParser(description="Generate print-ready ArUco calibration markers")
    p.add_argument("--marker-map", type=Path, default=default_map, help="Path to marker_map JSON")
    p.add_argument("--out-pdf", type=Path, default=default_pdf, help="Output A4 PDF path")
    p.add_argument("--png-dir", type=Path, default=None, help="Optional directory for individual PNGs")
    p.add_argument("--dpi", type=int, default=300, help="PNG resolution in DPI when --png-dir is set")
    return p


def main(argv: Sequence[str] | None = None) -> int:
    args = _build_arg_parser().parse_args(argv)
    marker_map = MarkerMap.load(args.marker_map)
    pdf_path = write_markers_pdf(marker_map, args.out_pdf)
    print(f"Wrote {len(marker_map.markers)}-page A4 PDF: {pdf_path}")
    if args.png_dir is not None:
        pngs = write_markers_pngs(marker_map, args.png_dir, dpi=args.dpi)
        print(f"Wrote {len(pngs)} PNG marker files to: {args.png_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
