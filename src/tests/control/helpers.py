"""Shared fixtures for the control tests: installation, calibrations, Observation builder."""

from __future__ import annotations

import dataclasses
import secrets
from typing import Any

from common.camera_model import CameraModel
from common.messages import BallObservation, CameraCalibration, Observation, SpotObservation
from common.sim_clock import SimClock
from sim.scenario import default_compact_calibrations
from tests.camera.helpers import load_config, load_setup

T0 = 1_795_432_800_000_000_000
MS = 1_000_000


def control_config(**overrides: Any):
    """The installation file for the control node; `laser_safety_shutdown` true unless a test sets it
    (config.toml may carry the debug value false)."""
    overrides.setdefault("laser_safety_shutdown", True)
    return load_config("control", **overrides)


def setup_and_cals(cfg=None):
    cfg = cfg or control_config()
    setup = load_setup(cfg)
    cals = default_compact_calibrations(setup_revision=setup.revision)
    return setup, cals


def with_session(cal: CameraCalibration, session_id: str) -> CameraCalibration:
    return dataclasses.replace(cal, session_id=session_id)


class Cam:
    """Builds Observations for one camera as its node would send them."""

    def __init__(self, cal: CameraCalibration, setup_revision: str, session_id: str | None = None) -> None:
        self.session_id = session_id or secrets.token_hex(16)
        self.cal = with_session(cal, self.session_id)
        self.model = CameraModel(cal)
        self.setup = setup_revision
        self.seq = 0

    def obs(self, t_exposure: int, ball_mm=None, ball_px=None, spot_px=None, t_ball: int | None = None,
            **changes: Any) -> Observation:
        ball = None
        if ball_mm is not None:
            u, v = self.model.project(ball_mm)
            ball = BallObservation(u, v, 14.0)
        elif ball_px is not None:
            ball = BallObservation(*ball_px, 14.0)
        spot = None if spot_px is None else SpotObservation(*spot_px)
        o = Observation(
            camera_id=self.cal.camera_id, session_id=self.session_id, frame_seq=self.seq,
            setup_revision=self.setup, calibration_id=self.cal.calibration_id,
            t_exposure_ns=t_exposure, t_ball_sample_ns=None if ball is None else (t_ball or t_exposure),
            t_spot_sample_ns=None if spot is None else t_exposure,
            t_readout_ns=t_exposure + 6 * MS, t_detected_ns=t_exposure + 9 * MS, t_sent_ns=t_exposure + 9_500_000,
            exposure_us=800, analogue_gain=2.0, ball=ball, spot=spot, clock_offset_ns=0, synced=True, calibration_valid=True,
        )
        self.seq += 1
        return dataclasses.replace(o, **changes) if changes else o


class RecordingLog:
    def __init__(self) -> None:
        self.events: list[tuple[str, dict]] = []

    def event(self, kind: str, **fields: Any) -> None:
        self.events.append((kind, fields))


def sim_clock(t0: int = T0) -> SimClock:
    return SimClock(t0=t0)
