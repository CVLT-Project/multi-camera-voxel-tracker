"""Hardware simulator for ClockStatus (SimClock) — same interface: now(), mono(), boottime(), sync()."""

from __future__ import annotations

from common.clock_status import SyncState
from common.types import MonoNs, Ns


class SimClock:
    """Shared and monotonic time advanced by the test or by Replay; settable sync state."""

    def __init__(
        self,
        t0: Ns = 0,
        sync_limit_ns: int = 500_000,
        status_max_age_ns: int = 100_000_000,
        boot_offset_ns: int = 0,
    ) -> None:
        self._shared_ns: Ns = int(t0)
        self._mono_ns: MonoNs = 0
        self._sync_limit_ns = int(sync_limit_ns)
        self._status_max_age_ns = int(status_max_age_ns)
        self._synced = True
        self._offset_ns = 0
        self._status_age_ns = 0
        self._boot_offset_ns = int(boot_offset_ns)      # CLOCK_BOOTTIME − monotonic (time suspended)

    def now(self) -> Ns:
        return self._shared_ns

    def mono(self) -> MonoNs:
        return self._mono_ns

    def boottime(self) -> int:
        """Advances with the monotonic clock, at a fixed offset; never stepped."""
        return self._mono_ns + self._boot_offset_ns

    def advance(self, dt_ns: int) -> None:
        if dt_ns < 0:
            raise ValueError("SimClock cannot advance backwards")
        self._shared_ns += int(dt_ns)
        self._mono_ns += int(dt_ns)

    def step_shared(self, dt_ns: int) -> None:
        """Clock correction: the shared clock steps, the monotonic clock never does."""
        self._shared_ns += int(dt_ns)

    def set_sync(self, synced: bool, offset_ns: int = 0) -> None:
        self._synced = bool(synced)
        self._offset_ns = int(offset_ns)

    def set_status_age(self, status_age_ns: int) -> None:
        self._status_age_ns = int(status_age_ns)

    def sync(self) -> SyncState:
        ok = (
            self._synced
            and abs(self._offset_ns) <= self._sync_limit_ns
            and self._status_age_ns <= self._status_max_age_ns
        )
        return SyncState(synced=ok, offset_ns=self._offset_ns, status_age_ns=self._status_age_ns)
