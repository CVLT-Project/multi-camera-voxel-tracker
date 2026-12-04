"""Bounded non-blocking JSON-lines event log (EventLog)."""

from __future__ import annotations

import json
import queue
import threading
from pathlib import Path
from typing import Any

from common.clock_status import ClockStatus

_CRITICAL_KINDS = frozenset({"mode_change", "safe", "latch_set", "latch_cleared", "kill_switch", "alarm", "camera_moved"})


class EventLog:
    """Non-blocking JSONL event logger backed by a bounded queue and background writer."""

    def __init__(
        self,
        path: Path,
        clock: ClockStatus,
        max_mb: int = 50,
        queue_len: int = 1024,
    ) -> None:
        self.path = path
        self._clock = clock
        self._max_bytes = int(max_mb) * 1024 * 1024
        self._queue: queue.Queue[dict[str, Any] | None] = queue.Queue(maxsize=max(1, int(queue_len)))
        self.dropped: int = 0
        self.records: list[dict[str, Any]] = []
        self._bytes_written: int = 0
        self._stop = threading.Event()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._worker = threading.Thread(target=self._run, name="vlt-eventlog", daemon=True)
        self._worker.start()

    def event(self, kind: str, **fields: Any) -> None:
        entry: dict[str, Any] = {
            "t_ns": str(self._clock.now()),
            "t_mono_ns": str(self._clock.mono()),
            "name": kind,
            "reason": fields.get("reason"),
            "details": {k: v for k, v in fields.items() if k != "reason"},
        }
        try:
            self._queue.put_nowait(entry)
        except queue.Full:
            self.dropped += 1

    def _run(self) -> None:
        with self.path.open("a", encoding="utf-8") as fh:
            while not (self._stop.is_set() and self._queue.empty()):
                try:
                    item = self._queue.get(timeout=0.05)
                except queue.Empty:
                    continue
                if item is None:
                    break
                line = json.dumps(item, separators=(",", ":")) + "\n"
                raw = line.encode("utf-8")
                if self._bytes_written + len(raw) <= self._max_bytes or item["name"] in _CRITICAL_KINDS:
                    fh.write(line)
                    fh.flush()
                    self._bytes_written += len(raw)
                self.records.append(item)

    def flush(self, timeout_s: float = 0.5) -> None:
        deadline = self._clock.mono() + int(timeout_s * 1_000_000_000)
        while not self._queue.empty() and self._clock.mono() < deadline:
            threading.Event().wait(0.005)

    def close(self) -> None:
        self._stop.set()
        try:
            self._queue.put_nowait(None)
        except queue.Full:
            pass
        self._worker.join(timeout=1.0)
