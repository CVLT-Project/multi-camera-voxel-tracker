"""Local event log that never blocks the loop (EventLog, F-VLT-29).

The loop puts (shared time, local time, kind, fields) into a bounded multiprocessing queue
with put_nowait; a writer process appends JSON lines. A full queue drops the event and counts
it; the writer logs the count later as a `log_dropped` line. The file size per session is
bounded by `log_max_mb`; beyond it only mode and safety events are still written.
"""

from __future__ import annotations

import json
import multiprocessing as mp
import queue
from pathlib import Path
from typing import Any

# Mode and safety events of F-VLT-29; they are written even beyond the size bound.
SAFETY_KINDS = frozenset({
    "mode_change", "arm", "disarm", "safe_state", "latch_set", "latch_cleared", "kill_switch",
    "degraded", "alarm", "sync_lost", "sync_regained", "arming_refused", "setup_invalid",
    "galvo_scan_started", "galvo_scan_failed", "galvo_scan_given_up", "effect_watchdog_expired",
    "log_dropped",
    # names the control node's ModeMachine and ControlNode emit (blocks 2–4, D-58)
    "safe", "armed", "disarmed", "latched", "safety_fault", "scan_start", "scan_failed", "scan_ok",
    "check_start", "check_failed", "check_skipped", "diagnostic", "galvo_calibration_stored",
})


def _line(t_ns: int, t_mono_ns: int, kind: str, fields: dict[str, Any]) -> bytes:
    return (json.dumps({"t_ns": str(t_ns), "t_mono_ns": str(t_mono_ns), "kind": kind, "fields": fields},
                       separators=(",", ":"), default=str) + "\n").encode("utf-8")


def _append(fh, kind: str, line: bytes, written: int, max_bytes: int) -> int:
    if written + len(line) <= max_bytes or kind in SAFETY_KINDS:
        fh.write(line)
        return len(line)
    return 0


def _write(path: str, q: mp.Queue, max_bytes: int, dropped) -> None:
    """Writer process: append lines until the None sentinel arrives."""
    written = reported = 0
    last_t = (0, 0)                        # the writer has no clock: drop reports carry the last event's time
    with open(path, "ab") as fh:
        while True:
            try:
                item = q.get(timeout=0.5)
            except queue.Empty:
                item = ()
            if dropped.value > reported:
                reported = dropped.value
                written += _append(fh, "log_dropped", _line(*last_t, "log_dropped", {"count": reported}),
                                   written, max_bytes)
            if item is None:
                break
            if item:
                t_ns, t_mono_ns, kind, fields = item
                last_t = (t_ns, t_mono_ns)
                written += _append(fh, kind, _line(t_ns, t_mono_ns, kind, fields), written, max_bytes)
            fh.flush()


class EventLog:
    def __init__(self, path: Path, clock, max_mb: float, queue_len: int = 1024) -> None:
        self._clock = clock
        self._queue: mp.Queue = mp.Queue(maxsize=queue_len)
        self._dropped = mp.Value("q", 0, lock=False)       # written by the loop only
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._proc = mp.Process(target=_write, args=(str(path), self._queue, int(max_mb * 2**20), self._dropped),
                                name="vlt-event-log", daemon=True)
        self._proc.start()

    @property
    def dropped(self) -> int:
        return self._dropped.value

    def event(self, kind: str, **fields: Any) -> None:
        """Never blocks: a full queue drops the event and counts it."""
        try:
            self._queue.put_nowait((self._clock.now(), self._clock.mono(), kind, fields))
        except queue.Full:
            self._dropped.value += 1

    def close(self, timeout_s: float = 2.0) -> None:
        try:
            self._queue.put(None, timeout=timeout_s)
        except queue.Full:
            pass
        self._proc.join(timeout_s)
        if self._proc.is_alive():
            self._proc.terminate()
            self._proc.join()
