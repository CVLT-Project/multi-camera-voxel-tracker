"""Health values of one node for the health overview (NodeHealth, F-VLT-37, NF-VLT-19).

sample() is called once per second by the node, outside its loop process, and returns the
payload of a MonitorMessage kind `health`. CPU and RAM are node-wide (NF-VLT-19 limits the
node), ram_mb is this process. Clock counters (F-VLT-37, D-9): frequency correction of the
system clock (adjtimex), shared-clock steps (change of shared − monotonic > 1 ms between two
samples) and whether the shared clock stopped. Rates, drop and reject counters and loop
statistics are filled in by the node in the dicts of the same name.
"""

from __future__ import annotations

import ctypes
import os
import subprocess
from pathlib import Path
from typing import Any

STEP_THRESHOLD_NS = 1_000_000


def software_version(tree: Path = Path(__file__).resolve().parent) -> str:
    """Git commit of the deployed tree, or 'unknown'."""
    try:
        res = subprocess.run(["git", "-C", str(tree), "rev-parse", "--short", "HEAD"],
                             capture_output=True, text=True, timeout=2.0)
    except (OSError, subprocess.TimeoutExpired):
        return "unknown"
    return res.stdout.strip() if res.returncode == 0 and res.stdout.strip() else "unknown"


def frequency_ppb() -> float | None:
    """Frequency correction of the system clock (adjtimex, read only), or None off Linux."""
    try:
        libc = ctypes.CDLL(None, use_errno=True)
        buf = ctypes.create_string_buffer(512)                 # struct timex, modes = 0: read only
        if libc.adjtimex(buf) < 0:
            return None
    except (OSError, AttributeError):
        return None
    freq = ctypes.c_long.from_buffer(buf, 2 * ctypes.sizeof(ctypes.c_long)).value   # after modes, offset
    return freq * 1000 / 65536                                  # 2^-16 ppm → ppb


def _cpu_times() -> tuple[int, int]:
    """(busy, total) jiffies of the whole node."""
    with open("/proc/stat", encoding="ascii") as fh:
        values = [int(v) for v in fh.readline().split()[1:]]
    idle = values[3] + (values[4] if len(values) > 4 else 0)   # idle + iowait
    total = sum(values[:8])                                     # guest time is already in user
    return total - idle, total


def _ram_percent() -> float:
    info = {}
    with open("/proc/meminfo", encoding="ascii") as fh:
        for line in fh:
            key, value = line.split(":", 1)
            info[key] = int(value.split()[0])
    return round(100.0 * (info["MemTotal"] - info["MemAvailable"]) / info["MemTotal"], 1)


def _process_ram_mb() -> int:
    with open("/proc/self/statm", encoding="ascii") as fh:
        pages = int(fh.read().split()[1])
    return pages * os.sysconf("SC_PAGE_SIZE") // 2**20


class NodeHealth:
    def __init__(self, clock, setup_revision: str, version: str | None = None) -> None:
        self._clock = clock
        self._setup_revision = setup_revision
        self._version = version or software_version()
        self._start_ns = clock.now()
        self._last_cpu = _cpu_times()
        self._last_shared, self._last_mono = clock.now(), clock.mono()
        self.steps = 0
        self.stopped = False
        self.rates_hz: dict[str, dict[str, float]] = {}
        self.dropped: dict[str, int] = {}
        self.rejected: dict[str, int] = {}
        self.loops: dict[str, dict[str, Any]] = {}

    def _clock_counters(self) -> None:
        shared, mono = self._clock.now(), self._clock.mono()
        d_shared, d_mono = shared - self._last_shared, mono - self._last_mono
        if abs(d_shared - d_mono) > STEP_THRESHOLD_NS:
            self.steps += 1
        if d_mono > 0 and d_shared == 0:
            self.stopped = True
        self._last_shared, self._last_mono = shared, mono

    def sample(self) -> dict[str, Any]:
        self._clock_counters()
        busy, total = _cpu_times()
        d_busy, d_total = busy - self._last_cpu[0], total - self._last_cpu[1]
        self._last_cpu = (busy, total)
        sync = self._clock.sync()
        return {
            "software_version": self._version,
            "setup_revision": self._setup_revision,
            "node_start_ns": str(self._start_ns),
            "clock": {"synced": sync.synced, "offset_ns": str(sync.offset_ns), "steps": self.steps,
                      "stopped": self.stopped, "freq_ppb": frequency_ppb()},
            "cpu_percent": round(100.0 * d_busy / d_total, 1) if d_total > 0 else 0.0,
            "ram_percent": _ram_percent(),
            "ram_mb": _process_ram_mb(),
            "rates_hz": dict(self.rates_hz),
            "dropped": dict(self.dropped),
            "rejected": dict(self.rejected),
            "loops": dict(self.loops),
        }
