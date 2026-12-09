"""Setup revision and calibration-file binding (SetupIdentity, F-VLT-24).

setup_revision = SHA-256 of the canonical manifest: the shared configuration that defines the
setup (Config.setup_items, without per-node and operational keys), the marker map and the camera
profile. A calibration file is the CameraCalibration message as JSON; its calibration_id is the
SHA-256 of its content (everything but session_id and calibration_id), so a file edited after
it was stored no longer matches its ID.

load_galvo_calibration follows with GalvoModel (laser team, S3/S4).
"""

from __future__ import annotations

import dataclasses
import hashlib
import json
import os
import tempfile
from pathlib import Path
from typing import Any

from common.config import Config
from common.galvo_model import GalvoModel
from common.messages import CameraCalibration, MessageCodec, Rejected


class SetupError(Exception):
    def __init__(self, file: str, reason: str) -> None:
        super().__init__(f"{file}: {reason}")
        self.file = file
        self.reason = reason


def _sha256(obj: Any) -> str:
    canonical = json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _read_json_object(path: Path) -> dict[str, Any]:
    try:
        obj = json.loads(Path(path).read_text(encoding="utf-8"))
    except OSError:
        raise SetupError(str(path), "file missing or unreadable") from None
    except ValueError as exc:
        raise SetupError(str(path), f"invalid JSON: {exc}") from None
    if not isinstance(obj, dict):
        raise SetupError(str(path), "must be a JSON object")
    return obj


class SetupIdentity:
    _codec = MessageCodec()

    def __init__(self, config: Config, marker_map: Path, camera_profile: Path) -> None:
        profile = _read_json_object(camera_profile)
        if not isinstance(profile.get("profile_id"), str):
            raise SetupError(str(camera_profile), "profile_id missing")
        self.profile_id: str = profile["profile_id"]
        self.revision: str = _sha256({
            "config": config.setup_items(),
            "marker_map": _read_json_object(marker_map),
            "camera_profile": profile,
        })

    @classmethod
    def calibration_id(cls, cal: CameraCalibration) -> str:
        content = json.loads(cls._codec.encode(cal))
        del content["session_id"], content["calibration_id"]
        return _sha256(content)

    def store(self, path: Path, data: CameraCalibration | GalvoModel, points: int = 0,
              residual_mm: float | None = None, created_ns: int = 0) -> str:
        """Write the calibration atomically with its content hash as calibration_id; return the ID.
        A GalvoModel (v8, control node only) is stored with the setup revision, the number of scan
        points, the residual and the time (§10 `galvo_calibration`)."""
        if isinstance(data, GalvoModel):
            content = {"type": "GalvoCalibration", "setup_revision": self.revision, "model": data.to_dict(),
                       "points": int(points), "residual_mm": residual_mm, "created_ns": str(created_ns)}
            cal_id = _sha256(content)
            raw = json.dumps({**content, "calibration_id": cal_id}, sort_keys=True, indent=1).encode("utf-8")
        else:
            cal_id = self.calibration_id(data)
            raw = self._codec.encode(dataclasses.replace(data, calibration_id=cal_id))
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
        try:
            with os.fdopen(fd, "wb") as fh:
                fh.write(raw)
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(tmp, path)
        except BaseException:
            Path(tmp).unlink(missing_ok=True)
            raise
        return cal_id

    def load_camera_calibration(self, path: Path, camera_id: int) -> CameraCalibration:
        try:
            raw = Path(path).read_bytes()
        except OSError:
            raise SetupError(str(path), "file missing or unreadable") from None
        cal = self._codec.decode(raw, CameraCalibration)
        if isinstance(cal, Rejected):
            raise SetupError(str(path), f"invalid calibration ({cal.reason})")
        if cal.camera_id != camera_id:
            raise SetupError(str(path), f"camera_id {cal.camera_id}, expected {camera_id}")
        if cal.setup_revision != self.revision:
            raise SetupError(str(path), "setup_revision differs from this installation")
        if cal.profile_id != self.profile_id:
            raise SetupError(str(path), f"image mode {cal.profile_id}, expected {self.profile_id}")
        if cal.calibration_id != self.calibration_id(cal):
            raise SetupError(str(path), "content does not match its calibration_id")
        return cal

    def load_galvo_calibration(self, path: Path) -> GalvoModel | None:
        """The stored galvo model; None when the file is missing; SetupError when corrupt, of another
        setup revision or altered (control node only, v8)."""
        if not Path(path).exists():
            return None
        obj = _read_json_object(Path(path))
        cal_id = obj.pop("calibration_id", None)
        if obj.get("type") != "GalvoCalibration":
            raise SetupError(str(path), "not a galvo calibration")
        if obj.get("setup_revision") != self.revision:
            raise SetupError(str(path), "setup_revision differs from this installation")
        if cal_id != _sha256(obj):
            raise SetupError(str(path), "content does not match its calibration_id")
        try:
            return GalvoModel.from_dict(obj["model"])
        except (KeyError, ValueError) as exc:
            raise SetupError(str(path), f"invalid galvo model ({exc})") from None
