"""One Target per fusion slot (TargetBuilder).

20-concept.v8.md §11 TargetBuilder, F-VLT-5/8/22, NF-VLT-18, A-1 (target expiry).

t_place = t_slot + placement_lead_ms. Expiry (exclusive) = min(t_place + fusion period + g,
t_source + prediction_horizon_max_ms), g = 2 ms (§11.3). A tracking target whose placement
time is already past its expiry is not built (counts as a miss, NF-VLT-18).

v8: the Target carries mirror commands. TRACK and IDLE convert the aim point through `model`
(the current GalvoModel; the control node swaps it after a scan). Rate and acceleration are the
first and second derivative of the command along the predicted path, by central differences of
the model over ±`_DIFF_S` (exact to second order, so the model's Jacobian and curvature are both
in). Without a model IDLE commands the mirror centre (0, 0) and TRACK is refused (D-44).
SCAN and CHECK send GalvoCalibration's command as is.
"""

from __future__ import annotations

from common.clock_status import ClockStatus
from common.config import Config, observation_age_limits_ms
from common.galvo_model import GalvoModel
from common.messages import Purpose, Target
from common.types import Ns, Vec3

GRANULARITY_NS = 2_000_000           # g of §11.3
_ZERO2 = (0.0, 0.0)
_DIFF_S = 0.005                      # central-difference step along the predicted path


class TargetBuilder:
    def __init__(self, config: Config, session_id: str, setup_revision: str, clock: ClockStatus) -> None:
        self._session = session_id
        self._setup = setup_revision
        self._clock = clock
        self._lead_ns = int(config.get("placement_lead_ms") * 1e6)
        self._period_ns = int(config.get("fusion_period_ms") * 1e6)
        self._horizon_ns = int(observation_age_limits_ms(config)[2] * 1e6)   # DEBUG override possible
        size = config.get("cube_size_mm")
        self.centre: Vec3 = (size[0] / 2.0, size[1] / 2.0, size[2] / 2.0)
        self._seq = 0
        self.misses = 0
        self.model: GalvoModel | None = None

    def _next_seq(self) -> int:
        seq = self._seq
        self._seq = (self._seq + 1) & 0xFFFFFFFF
        return seq

    def place_time(self, t_slot: Ns) -> Ns:
        return t_slot + self._lead_ns

    def mirror(self, p: Vec3, v: Vec3 = (0.0, 0.0, 0.0), a: Vec3 = (0.0, 0.0, 0.0)
               ) -> tuple[tuple[float, float], tuple[float, float], tuple[float, float]]:
        """Command, rate (1/s) and acceleration (1/s²) for the path p + v·t + ½a·t² at t = 0."""
        m = self.model
        if m is None:
            raise ValueError("no galvo model")
        h = _DIFF_S
        c0 = m.command(p, clip=False)
        cp = m.command(tuple(pi + vi * h + 0.5 * ai * h * h for pi, vi, ai in zip(p, v, a)), clip=False)
        cm = m.command(tuple(pi - vi * h + 0.5 * ai * h * h for pi, vi, ai in zip(p, v, a)), clip=False)
        rate = tuple((x1 - x2) / (2 * h) for x1, x2 in zip(cp, cm))
        acc = tuple((x1 - 2 * x0 + x2) / (h * h) for x0, x1, x2 in zip(c0, cp, cm))
        return m.command(p), rate, acc                                     # type: ignore[return-value]

    def _target(self, purpose: Purpose, t_source: Ns, t_place: Ns, t_valid: Ns, c: tuple[float, float],
                rate: tuple[float, float], acc: tuple[float, float], epoch: int, laser: bool) -> Target:
        return Target(
            session_id=self._session, setup_revision=self._setup, seq=self._next_seq(), purpose=purpose,
            t_created_ns=self._clock.now(), t_source_ns=t_source, t_place_ns=t_place, t_valid_until_ns=t_valid,
            mirror=tuple(map(float, c)), mirror_rate=tuple(map(float, rate)), mirror_accel=tuple(map(float, acc)),
            arm_epoch=int(epoch), laser_on=bool(laser),
        )

    def track(self, k, t_slot: Ns, t_source: Ns, laser: bool, epoch: int) -> Target | None:
        """`k`: Kinematic predicted to the placement time (Predictor.predict(place_time(t_slot)))."""
        t_place = self.place_time(t_slot)
        t_valid = min(t_place + self._period_ns + GRANULARITY_NS, t_source + self._horizon_ns)
        if t_valid <= t_place:
            self.misses += 1
            return None
        return self._target(Purpose.TRACK, t_source, t_place, t_valid, *self.mirror(k.p, k.v, k.a), epoch, laser)

    def static(self, command: tuple[float, float], t_slot: Ns, purpose: Purpose, laser: bool, epoch: int,
               dwell_ms: int) -> Target:
        """A fixed mirror command held for `dwell_ms` (galvo scan / arming check), sent as is (v8)."""
        t_place = self.place_time(t_slot)
        return self._target(purpose, t_slot, t_place, t_place + int(dwell_ms * 1e6), command, _ZERO2, _ZERO2,
                            epoch, laser)

    def idle(self, t_slot: Ns, epoch: int = 0, laser: bool = False) -> Target:
        """Laser off, aim at the cube centre (mirror centre without a model); keeps the galvo timeout fed.
        `laser` true only with `laser_safety_shutdown = false` (debug: idle targets keep the laser)."""
        t_place = self.place_time(t_slot)
        c = _ZERO2 if self.model is None else self.model.command(self.centre)
        return self._target(Purpose.IDLE, t_slot, t_place, t_place + self._period_ns + GRANULARITY_NS,
                            c, _ZERO2, _ZERO2, epoch, laser)
