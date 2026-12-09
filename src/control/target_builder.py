"""One Target per fusion slot (TargetBuilder).

20-concept.v6.md §11 TargetBuilder, F-VLT-5/8/22, NF-VLT-18, A-1 (target expiry).

t_place = t_slot + placement_lead_ms. Expiry (exclusive) = min(t_place + fusion period + g,
t_source + prediction_horizon_max_ms), g = 2 ms (§11.3). A tracking target whose placement
time is already past its expiry is not built (counts as a miss, NF-VLT-18).
"""

from __future__ import annotations

from common.clock_status import ClockStatus
from common.config import Config
from common.messages import Purpose, Target
from common.types import Ns, Vec3

GRANULARITY_NS = 2_000_000           # g of §11.3
_ZERO = (0.0, 0.0, 0.0)


class TargetBuilder:
    def __init__(self, config: Config, session_id: str, setup_revision: str, clock: ClockStatus) -> None:
        self._session = session_id
        self._setup = setup_revision
        self._clock = clock
        self._lead_ns = int(config.get("placement_lead_ms") * 1e6)
        self._period_ns = int(config.get("fusion_period_ms") * 1e6)
        self._horizon_ns = int(config.get("prediction_horizon_max_ms") * 1e6)
        size = config.get("cube_size_mm")
        self.centre: Vec3 = (size[0] / 2.0, size[1] / 2.0, size[2] / 2.0)
        self._seq = 0
        self.misses = 0

    def _next_seq(self) -> int:
        seq = self._seq
        self._seq = (self._seq + 1) & 0xFFFFFFFF
        return seq

    def place_time(self, t_slot: Ns) -> Ns:
        return t_slot + self._lead_ns

    def _target(self, purpose: Purpose, t_source: Ns, t_place: Ns, t_valid: Ns, p: Vec3, v: Vec3, a: Vec3,
                epoch: int, laser: bool) -> Target:
        return Target(
            session_id=self._session, setup_revision=self._setup, seq=self._next_seq(), purpose=purpose,
            t_created_ns=self._clock.now(), t_source_ns=t_source, t_place_ns=t_place, t_valid_until_ns=t_valid,
            position=tuple(map(float, p)), velocity=tuple(map(float, v)), acceleration=tuple(map(float, a)),
            arm_epoch=int(epoch), laser_on=bool(laser),
        )

    def track(self, k, t_slot: Ns, t_source: Ns, laser: bool, epoch: int) -> Target | None:
        """`k`: Kinematic predicted to the placement time (Predictor.predict(place_time(t_slot)))."""
        t_place = self.place_time(t_slot)
        t_valid = min(t_place + self._period_ns + GRANULARITY_NS, t_source + self._horizon_ns)
        if t_valid <= t_place:
            self.misses += 1
            return None
        return self._target(Purpose.TRACK, t_source, t_place, t_valid, k.p, k.v, k.a, epoch, laser)

    def static(self, p: Vec3, t_slot: Ns, purpose: Purpose, laser: bool, epoch: int, dwell_ms: int) -> Target:
        """A fixed aim point held for `dwell_ms` (galvo scan / arming check)."""
        t_place = self.place_time(t_slot)
        return self._target(purpose, t_slot, t_place, t_place + int(dwell_ms * 1e6), p, _ZERO, _ZERO, epoch, laser)

    def idle(self, t_slot: Ns, epoch: int = 0) -> Target:
        """Laser off, aim at the cube centre; keeps the galvo timeout fed while not tracking."""
        t_place = self.place_time(t_slot)
        return self._target(Purpose.IDLE, t_slot, t_place, t_place + self._period_ns + GRANULARITY_NS,
                            self.centre, _ZERO, _ZERO, epoch, False)
