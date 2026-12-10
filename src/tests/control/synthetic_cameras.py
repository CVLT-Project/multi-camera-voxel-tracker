"""Test double for the control tests: synthetic camera nodes (control team, tests only).

The camera team's `CameraNodeSim` can not yet run several cameras on one clock (they fix that
themselves, user 2026-12-09), so the control tests that need two or three cameras — fusion end to
end, Replay accuracy (D-33), the OQ-18 exclusion — use this double instead. It is not a camera
simulator for other teams and is not used by `control_node --sim`; replace it by `CameraNodeSim`
once that runs several cameras.

Each `SyntheticCamera` is a lockstep participant (`next_time`/`step`): free-running with a phase,
it sends one Observation per frame whose exposure lies `SEND_LATENCY_NS` before the send time
(T1 stages 1–2 of §11.2), and a CameraCalibration every 500 ms. Faults: detection noise
(`pixel_noise_px`), timestamp error (`time_bias_ns`), duplicates, corrupt datagrams, another
installation's setup, and `calibration_valid = false` (OQ-18 option 1).

Monitoring (S7 part 2): with `monitor` set (a MonitorLink-like object), every sent Observation and
CameraCalibration is mirrored and a small `image` with the camera's own detection goes out at 5 Hz,
so the monitor can be tested on a simulated world. The image is a grey placeholder unless `render`
is set: a function of the exposure time that returns the 640 × 480 RGB frame (the monitor demo
plugs in the camera team's SimFrameSource, so the dashboard shows the markers and the ball).
`announced_cx_shift_px` sends a calibration whose
principal point is shifted (with its own valid `calibration_id`) while the camera keeps detecting with
the true one — a wrong calibration the system accepts (F-VLT-38 acceptance).
"""

from __future__ import annotations

import dataclasses
import secrets
from dataclasses import dataclass
from typing import Any

import numpy as np

from common.camera_model import CameraModel
from common.messages import BallObservation, CameraCalibration, MessageCodec, Observation, SpotObservation
from common.types import Ns
from sim.s1_world import CAMERA_PHASES_NS
from sim.scenario import Scenario

SEND_LATENCY_NS = 9_500_000
CALIBRATION_PERIOD_NS = 500_000_000
IMAGE_PERIOD_NS = 200_000_000                 # 5 Hz, monitor_image_rate_hz
IMAGE_SCALE = 0.5                             # 640 × 480 sensor → 320 × 240 image


@dataclass
class SyntheticFaults:
    pixel_noise_px: float = 0.0
    time_bias_ns: int = 0
    seed: int = 0
    duplicate_every_n: int = 0
    corrupt_every_n: int = 0
    invalid_calibration: bool = False
    setup_revision: str | None = None        # send another installation's setup revision
    announced_cx_shift_px: float = 0.0       # the sent calibration's cx is off by this much (S7 part 2)


class SyntheticCamera:
    def __init__(self, scenario: Scenario, camera_id: int, link: Any, clock: Any, setup_revision: str,
                 faults: SyntheticFaults | None = None, frame_rate_hz: float = 100.0, phase_ns: int = 0) -> None:
        self.scenario, self.camera_id, self.link, self.clock = scenario, int(camera_id), link, clock
        self.faults = faults or SyntheticFaults()
        self.session_id = secrets.token_hex(16)
        self._setup = setup_revision
        self._cal = scenario.calibrations[self.camera_id]
        self._model = CameraModel(self._cal)                 # detection always with the true camera
        if self.faults.announced_cx_shift_px:                # a wrong calibration, consistent in itself
            from common.setup_identity import SetupIdentity
            K = list(self._cal.K)
            K[2] += self.faults.announced_cx_shift_px
            wrong = dataclasses.replace(self._cal, K=tuple(K))
            self._cal = dataclasses.replace(wrong, calibration_id=SetupIdentity.calibration_id(wrong))
        self._period = int(round(1e9 / frame_rate_hz))
        self._next: Ns = clock.now() + int(phase_ns)
        self._last_cal: Ns | None = None
        self._seq = 0
        self._rng = np.random.default_rng((self.faults.seed, self.camera_id))
        self.spot_source: Any = None             # a sim.laser_rig.LaserRig; None = no laser in the scene
        self.monitor: Any = None                 # S7 part 2: mirror and images to the monitor
        self.render: Any = None                  # t_exposure → 640 × 480 RGB frame for the image; None = placeholder
        self._codec = MessageCodec()
        self._last_image: Ns | None = None

    def next_time(self) -> Ns:
        return self._next

    def _calibration(self) -> CameraCalibration:
        return dataclasses.replace(self._cal, session_id=self.session_id,
                                   setup_revision=self.faults.setup_revision or self._setup)

    def _send(self, peer: str, msg: Any) -> None:
        self.link.send(peer, msg)
        if self.monitor is not None:
            self.monitor.push(msg.type, self._codec.encode(msg))

    def _push_image(self, obs: Observation) -> None:
        from tests.monitor.helpers import image
        ball, spot = obs.ball, obs.spot
        frame = image(obs.frame_seq)
        if self.render is not None:
            import base64

            import cv2
            small = cv2.resize(self.render(obs.t_exposure_ns), (frame["width"], frame["height"]),
                               interpolation=cv2.INTER_AREA)
            ok, enc = cv2.imencode(".jpg", cv2.cvtColor(small, cv2.COLOR_RGB2BGR), [int(cv2.IMWRITE_JPEG_QUALITY), 70])
            if ok:
                frame["jpeg_b64"] = base64.b64encode(enc.tobytes()).decode("ascii")
        self.monitor.push("image", {**frame, "t_exposure_ns": str(obs.t_exposure_ns), "overlay": {
            "ball": None if ball is None else {"u": round(ball.u * IMAGE_SCALE, 2), "v": round(ball.v * IMAGE_SCALE, 2),
                                               "radius_px": round(ball.radius_px * IMAGE_SCALE, 2)},
            "spot": None if spot is None else {"u": round(spot.u * IMAGE_SCALE, 2), "v": round(spot.v * IMAGE_SCALE, 2)}}})

    def _observation(self, t: Ns) -> Observation:
        f = self.faults
        ball_3d = self.scenario.ball(t + f.time_bias_ns)
        ball = None
        if ball_3d is not None:
            u, v = self._model.project(ball_3d)
            if f.pixel_noise_px > 0.0:
                du, dv = self._rng.normal(0.0, f.pixel_noise_px, 2)
                u, v = u + float(du), v + float(dv)
            if 0.0 <= u <= 639.0 and 0.0 <= v <= 479.0:
                dist = float(np.linalg.norm(np.asarray(ball_3d) - np.asarray(self._cal.t_mm)))
                ball = BallObservation(float(u), float(v), float(self._cal.K[0] * 20.0 / max(dist, 1.0)))
        spot, t_spot = None, None
        if self.spot_source is not None:
            s = self.spot_source.spot(t + f.time_bias_ns)
            if s is not None and self.spot_source.visible(s, self._cal.t_mm):
                su, sv = self._model.project(s.position)
                if f.pixel_noise_px > 0.0:
                    du, dv = self._rng.normal(0.0, f.pixel_noise_px, 2)
                    su, sv = su + float(du), sv + float(dv)
                if 0.0 <= su <= 639.0 and 0.0 <= sv <= 479.0:
                    spot, t_spot = SpotObservation(float(su), float(sv)), t
        obs = Observation(
            camera_id=self.camera_id, session_id=self.session_id, frame_seq=self._seq,
            setup_revision=f.setup_revision or self._setup, calibration_id=self._cal.calibration_id,
            t_exposure_ns=t, t_ball_sample_ns=None if ball is None else t, t_spot_sample_ns=t_spot,
            t_readout_ns=t + 6_000_000, t_detected_ns=t + 9_000_000, t_sent_ns=t + SEND_LATENCY_NS,
            exposure_us=800, analogue_gain=2.0, ball=ball, spot=spot, clock_offset_ns=0, synced=True,
            calibration_valid=not f.invalid_calibration,
        )
        self._seq = (self._seq + 1) & 0xFFFFFFFF
        return obs

    def step(self, now: Ns) -> None:
        if self._last_cal is None or now - self._last_cal >= CALIBRATION_PERIOD_NS:
            self._send("calibration", self._calibration())
            self._last_cal = now
        obs = self._observation(now - SEND_LATENCY_NS)
        idx = obs.frame_seq + 1
        f = self.faults
        if f.corrupt_every_n and idx % f.corrupt_every_n == 0:
            self.link._sock.sendto(b"{not-valid-json", self.link._peers["observation"])   # noqa: SLF001
        else:
            self._send("observation", obs)
            if f.duplicate_every_n and idx % f.duplicate_every_n == 0:
                self._send("observation", obs)
        if self.monitor is not None and (self._last_image is None or now - self._last_image >= IMAGE_PERIOD_NS):
            self._last_image = now
            self._push_image(obs)
        self._next = max(self._next, now) + self._period


def synthetic_factory(faults: dict[int, SyntheticFaults] | None = None, frame_rate_hz: float = 100.0):
    """Camera factory for `build_world` / `Replay` (same shape as `camera_node_sim_factory`)."""
    faults = faults or {}

    def make(scenario: Scenario, cid: int, link: Any, clock: Any, setup_revision: str) -> SyntheticCamera:
        return SyntheticCamera(scenario, cid, link, clock, setup_revision, faults.get(cid), frame_rate_hz,
                               CAMERA_PHASES_NS[cid % 3])
    return make


TIME_BIAS_NS = {0: 400_000, 1: -300_000, 2: 200_000}      # D-33 timestamp errors per camera


def noisy(px: float = 0.5, seed: int = 1, **per_camera: dict) -> Any:
    """D-33 noise: σ px on u, v and the per-camera timestamp biases; extra faults per camera ID."""
    return synthetic_factory({c: SyntheticFaults(pixel_noise_px=px, time_bias_ns=TIME_BIAS_NS[c], seed=seed,
                                                 **per_camera.get(f"c{c}", {})) for c in range(3)})
