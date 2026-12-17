"""Generate three A3 marker sheets, one per cube face, with the four markers of that face at their
exact positions from the MarkerMap (marker_map_400mm.json is not changed).

Each sheet is A3 landscape (420 × 297 mm) and is glued centred on its face: the sheet centre is
the face centre (200, 200) mm. Printed on it:
- medium-grey background (the ball is white; ADR-VLT-016 walls are grey),
- each ArUco code (DICT_4X4_50) at its MarkerMap corners, with a narrow white margin,
- centre lines through the face centre in both directions, to place the sheet centred,
- cut lines at the face edges along the long side (420 mm > 400 mm face),
- face name, orientation, marker IDs and a 100 mm scale bar.

The codes reach to 3.5 mm from the long paper edges (codes 55 … 345 mm on a 297 mm sheet centred
at 200 mm): print borderless, or on a larger sheet (A3+) at 100 % and trim.

    cd src && python3 -m tools.generate_marker_sheets_a3 --out-pdf config/marker_sheets_400mm_a3.pdf
"""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Sequence

import numpy as np

from camera.marker_map import MarkerMap
from tools.generate_markers import MM_TO_PT, _aruco_grid, _pdf_escape

A3_W_MM, A3_H_MM = 420.0, 297.0
FACE_MM = 400.0
CENTRE_MM = 200.0
WHITE_MARGIN_MM = 5.0                 # narrow white border around each code (user, 2026-12-16)
GREY = 0.5                            # background grey (0 = black, 1 = white)

# Per plane: name, mapping 3-D → (u, v) on the face as seen from inside the cube, and edge notes.
PLANES = {
    "floor": ("Boden (z = 0)", lambda p: (p[0], p[1]),
              "Blick von oben. Rechte Schnittkante = Wand x = 400, obere Blattkante zeigt zur Wand y = 400.",
              ("+X", "+Y")),
    "far_x": ("Wand x = 400", lambda p: (FACE_MM - p[1], p[2]),
              "Blick von innen auf die Wand. Linke Schnittkante = Ecke zur Wand y = 400, oben = oben (+Z).",
              ("-Y", "+Z")),
    "far_y": ("Wand y = 400", lambda p: (p[0], p[2]),
              "Blick von innen auf die Wand. Rechte Schnittkante = Ecke zur Wand x = 400, oben = oben (+Z).",
              ("+X", "+Z")),
}


def _paper(u: float, v: float) -> tuple[float, float]:
    """Face coordinates (mm) → paper coordinates (mm, origin bottom left), face centre = paper centre."""
    return u - CENTRE_MM + A3_W_MM / 2.0, v - CENTRE_MM + A3_H_MM / 2.0


def _pt(x: float, y: float) -> str:
    return f"{x * MM_TO_PT:.3f} {y * MM_TO_PT:.3f}"


def _text(x: float, y: float, s: str, size: float = 9.0, bold: bool = False, gray: float = 0.0) -> str:
    font = "/F2" if bold else "/F1"
    return f"{gray:.2f} g BT {font} {size:.2f} Tf {_pt(x, y)} Td ({_pdf_escape(s)}) Tj ET"


def _line(x0: float, y0: float, x1: float, y1: float) -> str:
    return f"{_pt(x0, y0)} m {_pt(x1, y1)} l S"


def _rect_fill(x0: float, y0: float, x1: float, y1: float) -> str:
    x0, x1 = max(0.0, min(x0, x1)), min(A3_W_MM, max(x0, x1))
    y0, y1 = max(0.0, min(y0, y1)), min(A3_H_MM, max(y0, y1))
    return f"{_pt(x0, y0)} {(x1 - x0) * MM_TO_PT:.3f} {(y1 - y0) * MM_TO_PT:.3f} re f"


def build_sheet(marker_map: MarkerMap, plane: str) -> bytes:
    title, to_face, note, (right_axis, up_axis) = PLANES[plane]
    markers = sorted((m for m in marker_map.markers.values() if m.plane == plane), key=lambda m: m.marker_id)
    if len(markers) != 4:
        raise ValueError(f"plane {plane}: expected 4 markers, found {len(markers)}")
    c: list[str] = []

    # Grey background over the whole sheet.
    c.append(f"{GREY:.2f} g")
    c.append(_rect_fill(0.0, 0.0, A3_W_MM, A3_H_MM))

    centres = []
    for m in markers:
        uv = np.array([to_face(p) for p in m.corners_mm], dtype=np.float64)   # TL, TR, BR, BL on the face
        lo, hi = uv.min(axis=0), uv.max(axis=0)
        (x0, y0), (x1, y1) = _paper(*lo), _paper(*hi)
        c.append("1 g")                                                         # narrow white margin
        c.append(_rect_fill(x0 - WHITE_MARGIN_MM, y0 - WHITE_MARGIN_MM, x1 + WHITE_MARGIN_MM, y1 + WHITE_MARGIN_MM))
        grid = _aruco_grid(m.marker_id)
        n = grid.shape[0]
        tl, tr, bl = uv[0], uv[1], uv[3]
        du, dv = (tr - tl) / n, (bl - tl) / n                                   # one cell along the code's x / y
        c.append("0 g")
        for row in range(n):
            for col in range(n):
                if int(grid[row, col]) != 0:
                    continue
                q = [tl + col * du + row * dv, tl + (col + 1) * du + row * dv,
                     tl + (col + 1) * du + (row + 1) * dv, tl + col * du + (row + 1) * dv]
                pts = [_paper(*p) for p in q]
                c.append(f"{_pt(*pts[0])} m " + " ".join(f"{_pt(*p)} l" for p in pts[1:]) + " h f")
        centres.append((m.marker_id, _paper(*(uv.mean(axis=0)))))

    # Centre lines through the face centre (for placing the sheet centred on the face).
    cx, cy = _paper(CENTRE_MM, CENTRE_MM)
    c.append("0 G 0.6 w")
    c.append(_line(cx, 0.0, cx, A3_H_MM))
    c.append(_line(10.0, cy, A3_W_MM - 10.0, cy))
    for x in (cx - 4.0, cx + 4.0):                                              # small cross ticks at the centre
        c.append(_line(x, cy - 4.0, x, cy + 4.0))
    c.append(_text(cx + 2.0, A3_H_MM - 12.0, "MITTE", 8.0, True))
    c.append(_text(cx + 2.0, 9.0, "MITTE", 8.0, True))
    c.append(_text(14.0, cy + 2.0, "MITTE", 8.0, True))
    c.append(_text(A3_W_MM - 30.0, cy + 2.0, "MITTE", 8.0, True))

    # Cut lines at the face edges (u = 0 and u = 400 → 10 mm from the short paper edges).
    c.append("0 G 0.5 w [3 2] 0 d")
    for u in (0.0, FACE_MM):
        x, _ = _paper(u, 0.0)
        c.append(_line(x, 0.0, x, A3_H_MM))
    c.append("[] 0 d")
    for u, label_x in ((0.0, 1.5), (FACE_MM, A3_W_MM - 8.5)):
        c.append(f"q 1 0 0 1 {_pt(label_x + 5.0, 80.0)} cm 0 1 -1 0 0 0 cm "
                 f"BT /F1 7.5 Tf 0 0 Td (Schnittlinie = Wuerfelkante, Rest abschneiden) Tj ET Q")

    # Text in the free centre column (between the markers), left of the centre line above it and
    # right of it below, so no text crosses a centre line.
    def block(x: float, y: float, lines: list[tuple[str, float, bool]]) -> None:
        for txt, size, bold in lines:
            c.append(_text(x, y, txt, size, bold))
            y -= size * 0.42 + 2.2

    def wrap(text: str, width: int = 30) -> list[str]:
        out, line = [], ""
        for w in text.split():
            if line and len(line) + len(w) + 1 > width:
                out.append(line)
                line = w
            else:
                line = f"{line} {w}".strip()
        return out + [line]

    left_x, right_x = cx - 45.0, cx + 3.0
    block(left_x, A3_H_MM - 22.0,
          [(title, 12.0, True), (f"Marker {', '.join(str(i) for i, _ in centres)}", 8.0, False),
           (f"{marker_map.dictionary}", 7.0, False), (f"rechts = {right_axis}, oben = {up_axis}", 8.0, True)]
          + [(ln, 7.0, False) for ln in wrap(note)])
    block(right_x, cy - 14.0,
          [("Ausrichten:", 8.0, True)]
          + [(ln, 7.0, False) for ln in wrap("Mittellinien auf die Mitte der Wuerfelseite (200 mm von den Kanten) legen. "
                                              "Gestrichelte Linien = Wuerfelkanten, Rest abschneiden.")]
          + [("Drucken:", 8.0, True)]
          + [(ln, 7.0, False) for ln in wrap("100 % / Originalgroesse, nicht an Seite anpassen. Codes reichen bis "
                                              "3,5 mm an den Rand: randlos drucken oder auf A3+ und zuschneiden.")])

    # 100 mm scale bar, vertical, in the free strip left of the markers.
    bx, by0 = 30.0, 24.0
    c.append("0 G 0.8 w")
    c.append(_line(bx, by0, bx, by0 + 100.0))
    for t, h in ((0.0, 3.0), (50.0, 2.0), (100.0, 3.0)):
        c.append(_line(bx - h, by0 + t, bx + h, by0 + t))
    c.append(f"q 1 0 0 1 {_pt(bx - 5.0, by0 + 6.0)} cm 0 1 -1 0 0 0 cm "
             f"0 g BT /F1 7 Tf 0 0 Td (100 mm - muss genau 100,0 mm messen) Tj ET Q")

    # Marker IDs in the free strips beside the markers.
    for mid, (mx, my) in centres:
        x = 40.0 if mx < cx else A3_W_MM - 48.0
        c.append(_text(x, my - 2.0, f"ID {mid}", 10.0, True))

    return ("\n".join(c) + "\n").encode("latin-1")


def write_sheets_pdf(marker_map: MarkerMap, out_pdf: Path) -> Path:
    planes = ["floor", "far_x", "far_y"]
    w_pt, h_pt = A3_W_MM * MM_TO_PT, A3_H_MM * MM_TO_PT
    objects: list[bytes] = [b"<< /Type /Catalog /Pages 2 0 R >>"]
    page_ids = [5 + 2 * i for i in range(len(planes))]
    objects.append(f"<< /Type /Pages /Kids [ {' '.join(f'{p} 0 R' for p in page_ids)} ] /Count {len(planes)} >>".encode())
    objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")
    objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>")
    for i, plane in enumerate(planes):
        stream = build_sheet(marker_map, plane)
        objects.append((f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {w_pt:.3f} {h_pt:.3f}] "
                        f"/Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> /Contents {6 + 2 * i} 0 R >>").encode())
        objects.append(f"<< /Length {len(stream)} >>\nstream\n".encode() + stream + b"endstream")
    parts = [b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n"]
    offsets = []
    for num, body in enumerate(objects, start=1):
        offsets.append(sum(len(p) for p in parts))
        parts.append(f"{num} 0 obj\n".encode() + body + b"\nendobj\n")
    xref = sum(len(p) for p in parts)
    tail = [f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()]
    tail += [f"{o:010d} 00000 n \n".encode() for o in offsets]
    tail.append(f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode())
    out_pdf.parent.mkdir(parents=True, exist_ok=True)
    out_pdf.write_bytes(b"".join(parts + tail))
    return out_pdf


def main(argv: Sequence[str] | None = None) -> int:
    cfg = Path(__file__).resolve().parent.parent / "config"
    ap = argparse.ArgumentParser(description="Three A3 marker sheets, one per cube face")
    ap.add_argument("--marker-map", type=Path, default=cfg / "marker_map_400mm.json")
    ap.add_argument("--out-pdf", type=Path, default=cfg / "marker_sheets_400mm_a3.pdf")
    args = ap.parse_args(argv)
    out = write_sheets_pdf(MarkerMap.load(args.marker_map), args.out_pdf)
    print(f"Wrote 3-page A3 PDF: {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
