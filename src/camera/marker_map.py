"""Marker map of the installation: ArUco DICT_4X4_50 markers and their measured cube corners (camera team).

The control team's SetupIdentity hashes the marker-map file into setup_revision; the camera
node needs the parsed markers for calibration, pose check, masking and rendering.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path

from common.setup_identity import SetupError

@dataclass(frozen=True)
class MarkerDef:
    marker_id: int
    plane: str
    corners_mm: tuple[tuple[float, float, float], ...]  # 4 corners: TL, TR, BR, BL in cube mm


@dataclass(frozen=True)
class MarkerMap:
    dictionary: str
    coded_square_mm: float
    white_margin_mm: float
    markers: dict[int, MarkerDef]

    @staticmethod
    def load(path: Path) -> "MarkerMap":
        if not path.exists():
            raise SetupError(str(path), "marker map file missing")
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except Exception as exc:
            raise SetupError(str(path), f"invalid JSON: {exc}") from exc

        if not isinstance(raw, dict):
            raise SetupError(str(path), "marker map root must be an object")
        dictionary = raw.get("dictionary")
        coded_mm = raw.get("coded_square_mm")
        margin_mm = raw.get("white_margin_mm")
        raw_markers = raw.get("markers")
        if dictionary != "DICT_4X4_50":
            raise SetupError(str(path), "dictionary must be DICT_4X4_50")
        if not isinstance(coded_mm, (int, float)) or coded_mm <= 0:
            raise SetupError(str(path), "coded_square_mm must be positive")
        if not isinstance(margin_mm, (int, float)) or margin_mm < 0:
            raise SetupError(str(path), "white_margin_mm must be non-negative")
        if not isinstance(raw_markers, list) or len(raw_markers) < 8:
            raise SetupError(str(path), "markers must have at least 8 entries")

        markers: dict[int, MarkerDef] = {}
        planes: set[str] = set()
        for entry in raw_markers:
            if not isinstance(entry, dict):
                raise SetupError(str(path), "marker entry must be an object")
            mid = entry.get("id")
            plane = entry.get("plane")
            corners = entry.get("corners_mm")
            if isinstance(mid, bool) or not isinstance(mid, int) or mid < 0 or mid in markers:
                raise SetupError(str(path), f"invalid or duplicate marker id: {mid}")
            if not isinstance(plane, str) or not plane:
                raise SetupError(str(path), f"marker {mid} missing plane")
            if not isinstance(corners, list) or len(corners) != 4:
                raise SetupError(str(path), f"marker {mid} must have 4 corners")
            parsed_corners: list[tuple[float, float, float]] = []
            for c in corners:
                if (not isinstance(c, list) or len(c) != 3
                        or any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(float(v)) for v in c)):
                    raise SetupError(str(path), f"marker {mid} has non-finite or malformed corner")
                parsed_corners.append((float(c[0]), float(c[1]), float(c[2])))
            markers[mid] = MarkerDef(marker_id=mid, plane=plane, corners_mm=tuple(parsed_corners))
            planes.add(plane)

        if len(planes) < 2:
            raise SetupError(str(path), "marker map must span at least 2 planes")
        return MarkerMap(
            dictionary=dictionary,
            coded_square_mm=float(coded_mm),
            white_margin_mm=float(margin_mm),
            markers=markers,
        )


