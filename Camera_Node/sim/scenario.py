"""Ground-truth simulation Scenario for camera and control tests (Scenario)."""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from common.messages import CameraCalibration
from common.setup_identity import MarkerMap, compute_calibration_id
from common.types import Mm, Ns, Vec3


@dataclass(frozen=True)
class RecordedFrameRef:
    camera_id: int
    frame_seq: int
    t_exposure_ns: Ns
    frame_path: Path
    ball: tuple[float, float, float] | None
    spot: tuple[float, float] | None
    laser_on: bool
    case: str


def build_lookat_calibration(
    camera_id: int,
    position_mm: Vec3,
    look_at_mm: Vec3,
    setup_revision: str = "0" * 64,
    session_id: str = "a" * 32,
    fx: float = 1357.0,
    fy: float = 1357.0,
    cx: float = 320.0,
    cy: float = 240.0,
    distortion: tuple[float, ...] = (0.0, 0.0, 0.0, 0.0, 0.0),
    marker_ids: tuple[int, ...] = tuple(range(12)),
    up_hint: Vec3 = (0.0, 0.0, 1.0),
) -> CameraCalibration:
    """Construct a valid CameraCalibration from camera optical centre and look-at point."""
    pos = np.asarray(position_mm, dtype=np.float64)
    target = np.asarray(look_at_mm, dtype=np.float64)
    forward = target - pos
    forward /= np.linalg.norm(forward)

    world_up = np.asarray(up_hint, dtype=np.float64)
    if abs(float(np.dot(forward, world_up))) > 0.99:
        world_up = np.array([0.0, 1.0, 0.0], dtype=np.float64)
    right = np.cross(forward, world_up)
    right /= np.linalg.norm(right)
    down = np.cross(forward, right)
    down /= np.linalg.norm(down)

    R = np.column_stack([right, down, forward])
    K_list = [float(fx), 0.0, float(cx), 0.0, float(fy), float(cy), 0.0, 0.0, 1.0]
    R_list = [float(x) for x in R.reshape(9)]
    t_list = [float(pos[0]), float(pos[1]), float(pos[2])]
    dist_list = [float(x) for x in distortion]

    payload: dict[str, Any] = {
        "type": "CameraCalibration",
        "schema_version": 1,
        "profile_id": "VLT-CAM-1",
        "camera_id": camera_id,
        "session_id": session_id,
        "setup_revision": setup_revision,
        "K": K_list,
        "distortion": dist_list,
        "R": R_list,
        "t_mm": t_list,
        "reprojection_error_px": 0.1,
        "marker_count": len(marker_ids),
        "marker_ids": list(marker_ids),
    }
    cal_id = compute_calibration_id(payload)
    return CameraCalibration(
        camera_id=camera_id,
        session_id=session_id,
        setup_revision=setup_revision,
        calibration_id=cal_id,
        K=tuple(K_list),
        distortion=tuple(dist_list),
        R=tuple(R_list),
        t_mm=(t_list[0], t_list[1], t_list[2]),
        reprojection_error_px=0.1,
        marker_count=len(marker_ids),
        marker_ids=marker_ids,
    )


def default_compact_calibrations(setup_revision: str = "0" * 64) -> dict[int, CameraCalibration]:
    """Return the three ADR-VLT-026 compact 400 mm cube camera calibrations."""
    mounts = {
        0: ((-1440.0, 200.0, 810.0), (0.0, 0.0, 1.0)),
        1: ((200.0, -1440.0, 810.0), (0.0, 0.0, 1.0)),
        2: ((490.0, -240.0, 1760.0), (0.0, 1.0, 0.0)),
    }
    look_at = (200.0, 200.0, 200.0)
    return {
        cid: build_lookat_calibration(cid, pos, look_at, setup_revision=setup_revision, up_hint=up)
        for cid, (pos, up) in mounts.items()
    }


class Scenario:
    """Shared deterministic ground truth for SimFrameSource and CameraNodeSim."""

    def __init__(
        self,
        t0_ns: Ns,
        duration_s: float,
        release_mm: Mm,
        seed: int,
        calibrations: dict[int, CameraCalibration],
        ball_radius_mm: Mm = 20.0,
        rest_mm: Vec3 = (200.0, 200.0, 150.0),
        pendulum_len_mm: Mm = 1000.0,
        laser_active: bool = True,
        spot_offset_mm: Vec3 = (0.0, 0.0, 0.0),
        linear_velocity_mm_s: Vec3 | None = None,
    ) -> None:
        self.t0_ns = int(t0_ns)
        self.duration_ns = int(duration_s * 1_000_000_000)
        self.release_mm = float(release_mm)
        self.seed = int(seed)
        self.calibrations = dict(calibrations)
        self.ball_radius_mm = float(ball_radius_mm)
        self.rest_mm = rest_mm
        self.pendulum_len_mm = float(pendulum_len_mm)
        self._laser_active = bool(laser_active)
        self._spot_offset_mm = spot_offset_mm
        self._linear_vel = linear_velocity_mm_s

        # Small deterministic swing plane rotation from seed
        rng = np.random.default_rng(self.seed)
        self._angle_rad = float(rng.uniform(0.0, math.pi))
        self._omega = math.sqrt(9810.0 / self.pendulum_len_mm)  # ~3.13 rad/s
        self._recorded: dict[int, list[RecordedFrameRef]] = {}

    @staticmethod
    def swing(
        release_mm: Mm = 130.0,
        duration_s: float = 5.0,
        seed: int = 1,
        t0_ns: Ns = 1_795_432_800_000_000_000,
        setup_revision: str = "0" * 64,
        laser_active: bool = True,
        spot_offset_mm: Vec3 = (0.0, 0.0, 0.0),
        linear_velocity_mm_s: Vec3 | None = None,
    ) -> "Scenario":
        return Scenario(
            t0_ns=t0_ns,
            duration_s=duration_s,
            release_mm=release_mm,
            seed=seed,
            calibrations=default_compact_calibrations(setup_revision=setup_revision),
            laser_active=laser_active,
            spot_offset_mm=spot_offset_mm,
            linear_velocity_mm_s=linear_velocity_mm_s,
        )

    @staticmethod
    def from_reference(path: Path) -> "Scenario":
        """Load a recorded reference dataset directory (manifest.json + annotations.jsonl)."""
        manifest_path = path / "manifest.json"
        ann_path = path / "annotations.jsonl"
        if not manifest_path.exists() or not ann_path.exists():
            raise FileNotFoundError(f"Reference dataset incomplete at {path}")

        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        cals: dict[int, CameraCalibration] = {}
        for k, raw in manifest.get("calibrations", {}).items():
            cid = int(k)
            cals[cid] = CameraCalibration(
                camera_id=int(raw["camera_id"]),
                session_id=str(raw["session_id"]),
                setup_revision=str(raw["setup_revision"]),
                calibration_id=str(raw["calibration_id"]),
                K=tuple(float(x) for x in raw["K"]),
                distortion=tuple(float(x) for x in raw["distortion"]),
                R=tuple(float(x) for x in raw["R"]),
                t_mm=(float(raw["t_mm"][0]), float(raw["t_mm"][1]), float(raw["t_mm"][2])),
                reprojection_error_px=float(raw["reprojection_error_px"]),
                marker_count=int(raw["marker_count"]),
                marker_ids=tuple(int(x) for x in raw["marker_ids"]),
            )

        rest = manifest.get("rest_position_mm", [200.0, 200.0, 150.0])
        sc = Scenario(
            t0_ns=int(manifest.get("t0_ns", 0)),
            duration_s=float(manifest.get("duration_s", 10.0)),
            release_mm=float(manifest.get("release_mm", 130.0)),
            seed=1,
            calibrations=cals or default_compact_calibrations(),
            ball_radius_mm=float(manifest.get("ball_radius_mm", 20.0)),
            rest_mm=(float(rest[0]), float(rest[1]), float(rest[2])),
        )
        for line in ann_path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            rec = json.loads(line)
            cid = int(rec["camera_id"])
            rel = rec.get("frame_path")
            if not rel:
                continue
            b = rec.get("ball")
            s = rec.get("spot")
            ref = RecordedFrameRef(
                camera_id=cid,
                frame_seq=int(rec["frame_seq"]),
                t_exposure_ns=int(rec["t_exposure_ns"]),
                frame_path=path / rel,
                ball=None if b is None else (float(b["u"]), float(b["v"]), float(b["radius_px"])),
                spot=None if s is None else (float(s["u"]), float(s["v"])),
                laser_on=bool(rec["laser_on"]),
                case=str(rec.get("case", "swing")),
            )
            sc._recorded.setdefault(cid, []).append(ref)
        return sc

    def recorded_frames(self, camera_id: int) -> list[RecordedFrameRef]:
        return list(self._recorded.get(int(camera_id), ()))

    def ball(self, t: Ns) -> Vec3 | None:
        dt_s = (int(t) - self.t0_ns) / 1e9
        if dt_s < 0.0 or dt_s * 1e9 > self.duration_ns:
            return None
        rx, ry, rz = self.rest_mm
        if self._linear_vel is not None:
            vx, vy, vz = self._linear_vel
            return (rx + vx * dt_s, ry + vy * dt_s, rz + vz * dt_s)

        # Lightly damped harmonic swing inside the 400 mm cube
        damping = math.exp(-0.08 * dt_s)
        disp = self.release_mm * damping * math.cos(self._omega * dt_s)
        dx = disp * math.cos(self._angle_rad)
        dy = disp * math.sin(self._angle_rad)
        dz = self.pendulum_len_mm - math.sqrt(max(0.0, self.pendulum_len_mm ** 2 - disp ** 2))
        return (rx + dx, ry + dy, rz + dz)

    def laser_on(self, t: Ns) -> bool:
        return self._laser_active and self.ball(t) is not None

    def spot(self, t: Ns) -> Vec3 | None:
        if not self.laser_on(t):
            return None
        b = self.ball(t)
        if b is None:
            return None
        return (
            b[0] + self._spot_offset_mm[0],
            b[1] + self._spot_offset_mm[1],
            b[2] + self._spot_offset_mm[2],
        )
