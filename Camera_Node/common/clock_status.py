"""Shared-clock and PTP sync status reader with ptp4l/pmc poller (ClockStatus)."""

from __future__ import annotations

import re
import subprocess
import threading
import time
from typing import Callable, NamedTuple

from common.types import MonoNs, Ns

_OFFSET_RE = re.compile(r"offsetFromMaster\s+(-?\d+)")
_GM_PRESENT_RE = re.compile(r"gmPresent\s+(true|false)", re.IGNORECASE)
_PORT_STATE_RE = re.compile(r"portState\s+(\w+)")


class SyncState(NamedTuple):
    synced: bool
    offset_ns: int
    status_age_ns: int


def parse_pmc_output(output: str) -> tuple[int, bool] | None:
    """Parse `pmc` GET CURRENT_DATA_SET / TIME_STATUS_NP output into (offset_ns, locked)."""
    m_off = _OFFSET_RE.search(output)
    if m_off is None:
        return None
    offset_ns = int(m_off.group(1))
    m_gm = _GM_PRESENT_RE.search(output)
    m_port = _PORT_STATE_RE.search(output)
    gm_ok = True if m_gm is None else (m_gm.group(1).lower() == "true")
    port_ok = True if m_port is None else (m_port.group(1).upper() in ("SLAVE", "UNCALIBRATED", "MASTER"))
    if m_port is not None and m_port.group(1).upper() == "UNCALIBRATED":
        port_ok = False
    return offset_ns, (gm_ok and port_ok)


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
        self._poller_stop = threading.Event()
        self._poller_thread: threading.Thread | None = None

    def now(self) -> Ns:
        if hasattr(time, "CLOCK_REALTIME"):
            return time.clock_gettime_ns(time.CLOCK_REALTIME)
        return time.time_ns()

    def mono(self) -> MonoNs:
        if hasattr(time, "CLOCK_MONOTONIC_RAW"):
            return time.clock_gettime_ns(time.CLOCK_MONOTONIC_RAW)
        return time.monotonic_ns()

    def boottime(self) -> int:
        """Read CLOCK_BOOTTIME (libcamera SensorTimestamp domain on Linux), falling back to mono()."""
        if hasattr(time, "CLOCK_BOOTTIME"):
            return time.clock_gettime_ns(time.CLOCK_BOOTTIME)
        return self.mono()

    def update_ptp_sample(self, offset_ns: int, ptp_locked: bool) -> None:
        """Update cached PTP status from the 20 ms ptp4l poller."""
        self._offset_ns = int(offset_ns)
        self._ptp_locked = bool(ptp_locked)
        self._last_poll_mono_ns = self.mono()

    def start_ptp_poller(
        self,
        domain: int = 0,
        poll_interval_s: float = 0.02,
        runner: Callable[[list[str]], str] | None = None,
    ) -> None:
        """Start background 20 ms ptp4l management poller via `pmc`."""
        if self._poller_thread is not None and self._poller_thread.is_alive():
            return
        self._poller_stop.clear()
        cmd = [
            "pmc",
            "-u",
            "-b",
            "0",
            "-d",
            str(int(domain)),
            "GET CURRENT_DATA_SET",
            "GET TIME_STATUS_NP",
            "GET PORT_DATA_SET",
        ]

        def _default_runner(c: list[str]) -> str:
            res = subprocess.run(c, capture_output=True, text=True, timeout=0.5)
            return res.stdout if res.returncode == 0 else ""

        exec_fn = runner or _default_runner

        def _loop() -> None:
            while not self._poller_stop.is_set():
                try:
                    out = exec_fn(cmd)
                    parsed = parse_pmc_output(out)
                    if parsed is not None:
                        self.update_ptp_sample(parsed[0], parsed[1])
                except Exception:
                    pass
                self._poller_stop.wait(poll_interval_s)

        self._poller_thread = threading.Thread(target=_loop, name="vlt-ptp-poll", daemon=True)
        self._poller_thread.start()

    def stop_ptp_poller(self) -> None:
        self._poller_stop.set()
        if self._poller_thread is not None:
            self._poller_thread.join(timeout=1.0)
            self._poller_thread = None

    def sync(self) -> SyncState:
        age_ns = max(0, self.mono() - self._last_poll_mono_ns)
        synced = (
            self._ptp_locked
            and abs(self._offset_ns) <= self._sync_limit_ns
            and age_ns <= self._status_max_age_ns
        )
        return SyncState(synced=synced, offset_ns=self._offset_ns, status_age_ns=age_ns)
