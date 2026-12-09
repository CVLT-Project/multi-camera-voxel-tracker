"""Network-boundary camera node simulator (CameraNodeSim) for S1/control testing."""

from __future__ import annotations

import secrets
from dataclasses import dataclass

from common.camera_model import CameraModel
from common.clock_status import ClockStatus
from common.messages import BallObservation, CameraCalibration, MessageCodec, Observation, SpotObservation
from common.types import Ns
from common.udp_link import StateLink
from sim.scenario import Scenario


@dataclass
class MessageFaults:
    drop_every_n: int = 0
    duplicate_every_n: int = 0
    reorder_swap: bool = False
    corrupt_every_n: int = 0
    force_unsynced: bool = False
    clock_offset_ns: int = 0


class CameraNodeSim:
    """Protocol-compatible camera node simulator sending Observation and CameraCalibration over UDP.

    `link` needs the peers "observation" and "calibration": the control node's two ports (D-1).
    """

    def __init__(
        self,
        scenario: Scenario,
        camera_id: int,
        link: StateLink,
        clock: ClockStatus,
        frame_rate_hz: float = 100.0,
        faults: MessageFaults | None = None,
        setup_revision: str | None = None,
    ) -> None:
        self.scenario = scenario
        self.camera_id = int(camera_id)
        self.link = link
        self.clock = clock
        self.frame_rate_hz = float(frame_rate_hz)
        self.faults = faults or MessageFaults()
        self.session_id = secrets.token_hex(16)
        self._cal = scenario.calibrations[self.camera_id]
        self.setup_revision = setup_revision or self._cal.setup_revision
        self._model = CameraModel(self._cal)
        self._codec = MessageCodec()
        self._seq = 0
        self._period_ns = int(round(1_000_000_000 / self.frame_rate_hz))

    def _build_calibration(self) -> CameraCalibration:
        return CameraCalibration(
            camera_id=self.camera_id,
            session_id=self.session_id,
            setup_revision=self.setup_revision,
            calibration_id=self._cal.calibration_id,
            K=self._cal.K,
            distortion=self._cal.distortion,
            R=self._cal.R,
            t_mm=self._cal.t_mm,
            reprojection_error_px=self._cal.reprojection_error_px,
            marker_count=self._cal.marker_count,
            marker_ids=self._cal.marker_ids,
        )

    def _build_observation(self, t_ns: Ns) -> Observation:
        ball_3d = self.scenario.ball(t_ns)
        spot_3d = self.scenario.spot(t_ns)

        ball_obs: BallObservation | None = None
        t_ball: Ns | None = None
        if ball_3d is not None:
            u, v = self._model.project(ball_3d)
            if 0.0 <= u <= 639.0 and 0.0 <= v <= 479.0:
                import numpy as np
                dist = float(np.linalg.norm(np.asarray(ball_3d) - self._model.t_mm))
                r_px = float(self._cal.K[0]) * self.scenario.ball_radius_mm / max(1.0, dist)
                ball_obs = BallObservation(u, v, r_px)
                t_ball = t_ns

        spot_obs: SpotObservation | None = None
        t_spot: Ns | None = None
        if spot_3d is not None:
            u, v = self._model.project(spot_3d)
            if 0.0 <= u <= 639.0 and 0.0 <= v <= 479.0:
                spot_obs = SpotObservation(u, v)
                t_spot = t_ns

        sync = self.clock.sync()
        seq = self._seq
        self._seq = (self._seq + 1) & 0xFFFFFFFF

        return Observation(
            camera_id=self.camera_id,
            session_id=self.session_id,
            frame_seq=seq,
            setup_revision=self.setup_revision,
            calibration_id=self._cal.calibration_id,
            t_exposure_ns=t_ns,
            t_ball_sample_ns=t_ball,
            t_spot_sample_ns=t_spot,
            t_readout_ns=t_ns + 6_000_000,
            t_detected_ns=t_ns + 9_000_000,
            t_sent_ns=t_ns + 9_500_000,
            exposure_us=1000,
            analogue_gain=2.0,
            ball=ball_obs,
            spot=spot_obs,
            clock_offset_ns=self.faults.clock_offset_ns or sync.offset_ns,
            synced=False if self.faults.force_unsynced else sync.synced,
            calibration_valid=True,   # concept v7 §10: the simulated camera always holds its announced calibration
        )

    def run(self, until: Ns) -> int:
        """Emit CameraCalibration and Observation datagrams up to shared-clock time `until`."""
        sent = 0
        self.link.send("calibration", self._build_calibration())
        last_cal_t = self.clock.now()
        buffered: Observation | None = None

        while self.clock.now() <= until:
            now = self.clock.now()
            if now - last_cal_t >= 500_000_000:
                self.link.send("calibration", self._build_calibration())
                last_cal_t = now

            obs = self._build_observation(now)
            idx = obs.frame_seq + 1

            if self.faults.drop_every_n > 0 and idx % self.faults.drop_every_n == 0:
                pass
            elif self.faults.corrupt_every_n > 0 and idx % self.faults.corrupt_every_n == 0:
                addr = self.link._peers.get("observation")  # noqa: SLF001
                if addr is not None:
                    self.link._sock.sendto(b"{not-valid-json", addr)  # noqa: SLF001
            elif self.faults.reorder_swap:
                if buffered is None:
                    buffered = obs
                else:
                    self.link.send("observation", obs)
                    self.link.send("observation", buffered)
                    buffered = None
                    sent += 2
            else:
                if self.link.send("observation", obs):
                    sent += 1
                if self.faults.duplicate_every_n > 0 and idx % self.faults.duplicate_every_n == 0:
                    self.link.send("observation", obs)

            if hasattr(self.clock, "advance"):
                self.clock.advance(self._period_ns)  # type: ignore[attr-defined]
            else:
                break

        if buffered is not None and self.link.send("observation", buffered):
            sent += 1
        return sent
