"""Per-camera validity of the newest observation at each fusion slot (ValidityGate).

20-concept.v6.md §11 ValidityGate, F-VLT-11/20/22/23/24/44, OQ-18 option 1 (D-27).

An Observation is *usable* at a slot if its setup revision is ours, its calibration is valid at
the camera (`calibration_valid`) and matches a CameraCalibration this gate validated for the
camera's current session, the camera is synced, its exposure is at most
`observation_max_age_ms` old and at most 2 ms in the future, and its exposure lies within
`exposure_skew_max_ms` of the newest usable one. The gate keeps the newest drained Observation
per camera between slots (a camera delivers ≈ one frame per slot), never a backlog.
"""

from __future__ import annotations

from enum import Enum
from typing import NamedTuple

from common.config import Config, calibration_limit_px, observation_age_limits_ms
from common.messages import CameraCalibration, Observation
from common.setup_identity import SetupIdentity
from common.types import Ns

CAMERA_IDS = (0, 1, 2)
FUTURE_TOLERANCE_NS = 2_000_000          # §11.2 numeric validity limits: future-timestamp tolerance


class CamStatus(Enum):
    ABSENT = "absent"
    UNSYNCED = "unsynced"
    PRESENT_NO_BALL = "present_no_ball"
    PRESENT_BALL = "present_ball"


class GateResult(NamedTuple):
    usable: dict[int, Observation]
    status: dict[int, CamStatus]
    excluded: dict[int, str]              # camera → reason (absent cameras without data: "no_data")


class ValidityGate:
    def __init__(self, config: Config, setup_revision: str) -> None:
        self._setup = setup_revision
        age_ms, skew_ms, _ = observation_age_limits_ms(config)          # DEBUG override possible
        self._max_age_ns = int(age_ms * 1e6)
        self._skew_ns = int(skew_ms * 1e6)
        self._max_reproj = calibration_limit_px(config)
        self.calibrations: dict[int, CameraCalibration] = {}      # validated, per camera
        self._latest: dict[int, Observation] = {}
        self.refused_calibrations = 0
        self.refusals: dict[int, dict] = {}       # camera → reason and count of its last refused calibration

    def refusal_reason(self, cal: CameraCalibration) -> str | None:
        """Why accept_calibration() refuses `cal`, None when it accepts it (diagnostics, F-VLT-40)."""
        obs = self._latest.get(cal.camera_id)
        if cal.setup_revision != self._setup:
            return "setup_mismatch"
        if cal.calibration_id != SetupIdentity.calibration_id(cal):
            return "calibration_id_mismatch"
        if not cal.reprojection_error_px <= self._max_reproj:
            return f"reprojection {cal.reprojection_error_px:.2f} px > {self._max_reproj:.2f} px"
        if obs is not None and obs.session_id != cal.session_id:
            return "session_mismatch"
        return None

    def accept_calibration(self, cal: CameraCalibration) -> bool:
        """Validate a CameraCalibration; on success it replaces the camera's previous one."""
        reason = self.refusal_reason(cal)
        if reason is None:
            self.calibrations[cal.camera_id] = cal
            self.refusals.pop(cal.camera_id, None)
            return True
        self.refused_calibrations += 1
        prev = self.refusals.get(cal.camera_id, {})
        self.refusals[cal.camera_id] = {"reason": reason, "count": prev.get("count", 0) + 1}
        return False

    def offer(self, obs: Observation) -> None:
        """Keep the newest drained Observation of its camera (the link already checked order)."""
        self._latest[obs.camera_id] = obs

    def latest(self) -> dict[int, Observation]:
        return dict(self._latest)

    def _reason(self, obs: Observation, t_slot: Ns) -> str | None:
        if obs.setup_revision != self._setup:
            return "setup_mismatch"
        if not obs.calibration_valid:
            return "calibration_invalid"
        cal = self.calibrations.get(obs.camera_id)
        if cal is None or cal.session_id != obs.session_id or cal.calibration_id != obs.calibration_id:
            return "calibration_unknown"
        if t_slot - obs.t_exposure_ns > self._max_age_ns:
            return "too_old"
        if obs.t_exposure_ns - t_slot > FUTURE_TOLERANCE_NS:
            return "future"
        if not obs.synced:
            return "unsynced"
        return None

    def evaluate(self, t_slot: Ns, latest: dict[int, Observation] | None = None) -> GateResult:
        """Decide per camera at slot time `t_slot` (from the kept observations, or `latest`)."""
        pool = self._latest if latest is None else latest
        usable: dict[int, Observation] = {}
        status: dict[int, CamStatus] = {}
        excluded: dict[int, str] = {}
        for cid in CAMERA_IDS:
            obs = pool.get(cid)
            if obs is None:
                status[cid], excluded[cid] = CamStatus.ABSENT, "no_data"
                continue
            reason = self._reason(obs, t_slot)
            if reason is None:
                usable[cid] = obs
            else:
                excluded[cid] = reason
                status[cid] = CamStatus.UNSYNCED if reason == "unsynced" else CamStatus.ABSENT
        if usable:
            newest = max(o.t_exposure_ns for o in usable.values())
            for cid in [c for c, o in usable.items() if newest - o.t_exposure_ns > self._skew_ns]:
                del usable[cid]
                status[cid], excluded[cid] = CamStatus.ABSENT, "skew"
        for cid, obs in usable.items():
            status[cid] = CamStatus.PRESENT_BALL if obs.ball is not None else CamStatus.PRESENT_NO_BALL
        return GateResult(usable, status, excluded)
