"""Shared-clock and PTP sync status reader (ClockStatus)."""

from __future__ import annotations

import time
from typing import NamedTuple

from common.types import MonoNs, Ns


class SyncState(NamedTuple):
    synced: bool
    offset_ns: int
    status_age_ns: int


class ClockStatus:
    """Read shared clock (CLOCK_REALTIME), local monotonic clock, and ptp4l sync state."""

    def __init__(
        self,
        sync_limit_ns: int = 500_000,
        status_max_age_ns: int = 100_000_000,
    ) -> None:
        self._sync_limit_ns = int(sync_limit_ns)
        self._status_max_age_ns = int(status_max_age_ns)
        self._offset_ns: int = 0
        self._last_poll_mono_ns: MonoNs = self.mono()
        self._ptp_locked: bool = False

    def now(self) -> Ns:
        if hasattr(time, "CLOCK_REALTIME"):
            return time.clock_gettime_ns(time.CLOCK_REALTIME)
        return time.time_ns()

    def mono(self) -> MonoNs:
        if hasattr(time, "CLOCK_MONOTONIC_RAW"):
            return time.clock_gettime_ns(time.CLOCK_MONOTONIC_RAW)
        return time.monotonic_ns()

    def update_ptp_sample(self, offset_ns: int, ptp_locked: bool) -> None:
        """Update cached PTP status from the 20 ms ptp4l poller."""
        self._offset_ns = int(offset_ns)
        self._ptp_locked = bool(ptp_locked)
        self._last_poll_mono_ns = self.mono()

    def sync(self) -> SyncState:
        age_ns = max(0, self.mono() - self._last_poll_mono_ns)
        synced = (
            self._ptp_locked
            and abs(self._offset_ns) <= self._sync_limit_ns
            and age_ns <= self._status_max_age_ns
        )
        return SyncState(synced=synced, offset_ns=self._offset_ns, status_age_ns=age_ns)
