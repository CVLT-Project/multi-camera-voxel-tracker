"""Setup revision manifest hashing, marker map loading, and calibration identity (SetupIdentity)."""

from __future__ import annotations

import hashlib
import json
import math
import os
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from common.config import Config
from common.messages import CameraCalibration, MessageCodec, Rejected


class SetupError(Exception):
    """Raised when setup manifest, marker map, profile, or calibration files are invalid."""

    def __init__(self, file: str, reason: str) -> None:
        self.file = file
        self.reason = reason
        super().__init__(f"{file}: {reason}")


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


def compute_calibration_id(cal_payload: dict[str, Any]) -> str:
    """Compute canonical SHA-256 calibration_id excluding calibration_id itself."""
    material = {k: v for k, v in cal_payload.items() if k != "calibration_id"}
    canonical = json.dumps(material, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


class SetupIdentity:
    """Compute canonical setup_revision and validate/store per-camera calibrations."""

    def __init__(self, config: Config, marker_map_path: Path, camera_profile_path: Path) -> None:
        self.config = config
        self.marker_map = MarkerMap.load(marker_map_path)
        if not camera_profile_path.exists():
            raise SetupError(str(camera_profile_path), "camera profile missing")
        try:
            self.camera_profile: dict[str, Any] = json.loads(camera_profile_path.read_text(encoding="utf-8"))
        except Exception as exc:
            raise SetupError(str(camera_profile_path), f"invalid JSON: {exc}") from exc
        if self.camera_profile.get("profile_id") != "VLT-CAM-1":
            raise SetupError(str(camera_profile_path), "profile_id must be VLT-CAM-1")

        manifest = {
            "config": config.shared_manifest_dict(),
            "marker_map": json.loads(marker_map_path.read_text(encoding="utf-8")),
            "camera_profile": self.camera_profile,
        }
        canonical = json.dumps(manifest, sort_keys=True, separators=(",", ":")).encode("utf-8")
        self.revision: str = hashlib.sha256(canonical).hexdigest()
        self._codec = MessageCodec()

    def load_camera_calibration(self, path: Path, camera_id: int) -> CameraCalibration:
        if not path.exists():
            raise SetupError(str(path), "calibration file missing")
        decoded = self._codec.decode(path.read_bytes(), CameraCalibration)
        if isinstance(decoded, Rejected):
            raise SetupError(str(path), f"invalid calibration ({decoded.reason})")
        if decoded.camera_id != camera_id:
            raise SetupError(str(path), f"camera_id mismatch ({decoded.camera_id} != {camera_id})")
        if decoded.setup_revision != self.revision:
            raise SetupError(str(path), "setup_revision mismatch")
        return decoded

    def store(self, path: Path, data: CameraCalibration) -> str:
        """Atomically persist CameraCalibration JSON and return its calibration_id."""
        raw = self._codec.encode(data)
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp_name = tempfile.mkstemp(prefix=".cal_", suffix=".tmp", dir=str(path.parent))
        try:
            with os.fdopen(fd, "wb") as handle:
                handle.write(raw)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(tmp_name, path)
        except Exception:
            if os.path.exists(tmp_name):
                os.unlink(tmp_name)
            raise
        return data.calibration_id
