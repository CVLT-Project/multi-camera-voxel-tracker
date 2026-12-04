"""Hardware simulator for ClockStatus (SimClock)."""

from __future__ import annotations

from common.clock_status import SyncState
from common.types import MonoNs, Ns


class SimClock:
    """Deterministic ClockStatus simulator with independent shared/monotonic clocks."""

    def __init__(
        self,
        t0: Ns = 1_795_432_800_000_000_000,
        sync_limit_ns: int = 500_000,
        status_max_age_ns: int = 100_000_000,
    ) -> None:
        self._shared_ns: Ns = int(t0)
        self._mono_ns: MonoNs = 1_000_000_000
        self._sync_limit_ns = int(sync_limit_ns)
        self._status_max_age_ns = int(status_max_age_ns)
        self._synced: bool = True
        self._offset_ns: int = 0
        self._status_age_ns: int = 0

    def now(self) -> Ns:
        return self._shared_ns

    def mono(self) -> MonoNs:
        return self._mono_ns

    def boottime(self) -> int:
        return self._mono_ns

    def advance(self, dt_ns: int) -> None:
        if dt_ns < 0:
            raise ValueError("SimClock cannot advance backwards")
        self._shared_ns += int(dt_ns)
        self._mono_ns += int(dt_ns)

    def step_shared(self, dt_ns: int) -> None:
        """Step the shared clock without altering monotonic time."""
        self._shared_ns += int(dt_ns)

    def set_sync(self, synced: bool, offset_ns: int = 0, status_age_ns: int = 0) -> None:
        self._synced = bool(synced)
        self._offset_ns = int(offset_ns)
        self._status_age_ns = int(status_age_ns)

    def set_status_age(self, status_age_ns: int) -> None:
        self._status_age_ns = int(status_age_ns)

    def sync(self) -> SyncState:
        ok = (
            self._synced
            and abs(self._offset_ns) <= self._sync_limit_ns
            and self._status_age_ns <= self._status_max_age_ns
        )
        return SyncState(synced=ok, offset_ns=self._offset_ns, status_age_ns=self._status_age_ns)
