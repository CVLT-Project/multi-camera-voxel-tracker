"""Per-node health metrics sampler (NodeHealth)."""

from __future__ import annotations

import os
import subprocess
from typing import Any

from common.clock_status import ClockStatus


def _git_version() -> str:
    try:
        res = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True, timeout=1.0)
        if res.returncode == 0 and res.stdout.strip():
            return res.stdout.strip()
    except Exception:
        pass
    return "unknown"


def _ram_mb() -> int:
    try:
        with open("/proc/self/statm", "r", encoding="utf-8") as fh:
            pages = int(fh.read().split()[1])
        return max(1, (pages * os.sysconf("SC_PAGE_SIZE")) // (1024 * 1024))
    except Exception:
        return 0


class NodeHealth:
    """Sample CPU, RAM, software version, setup revision, clock state, and loop metrics."""

    def __init__(self, clock: ClockStatus, setup_revision: str) -> None:
        self._clock = clock
        self._setup_revision = setup_revision
        self._node_start_ns = clock.now()
        self._software_version = _git_version()
        self._last_cpu_time = os.times()
        self._last_mono = clock.mono()
        self.rates_hz: dict[str, dict[str, float]] = {}
        self.dropped: dict[str, int] = {"loop_queue": 0, "monitor_queue": 0, "socket": 0}
        self.rejected: dict[str, int] = {}
        self.loops: dict[str, dict[str, Any]] = {}

    def sample(self) -> dict[str, Any]:
        now_mono = self._clock.mono()
        now_times = os.times()
        dt_wall = max(1e-6, (now_mono - self._last_mono) / 1e9)
        dt_cpu = (now_times.user - self._last_cpu_time.user) + (now_times.system - self._last_cpu_time.system)
        cpu_count = os.cpu_count() or 1
        cpu_pct = round(min(100.0, max(0.0, 100.0 * dt_cpu / (dt_wall * cpu_count))), 2)
        self._last_mono = now_mono
        self._last_cpu_time = now_times

        sync = self._clock.sync()
        return {
            "software_version": self._software_version,
            "setup_revision": self._setup_revision,
            "node_start_ns": str(self._node_start_ns),
            "clock": {
                "synced": sync.synced,
                "offset_ns": str(sync.offset_ns),
                "steps": 0,
                "stopped": False,
            },
            "cpu_percent": cpu_pct,
            "ram_mb": _ram_mb(),
            "rates_hz": dict(self.rates_hz),
            "dropped": dict(self.dropped),
            "rejected": dict(self.rejected),
            "loops": dict(self.loops),
        }
