"""EventLog: non-blocking, bounded JSON-lines log in a writer process (F-VLT-29, NF-VLT-6)."""

import json
import os
import signal
import tempfile
import time
import unittest
from pathlib import Path

from common.event_log import EventLog
from common.sim_clock import SimClock


def lines(path: Path) -> list[dict]:
    return [json.loads(l) for l in path.read_text().splitlines()]


class EventLogTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "logs" / "control.jsonl"
        self.clock = SimClock(t0=1_000_000)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_writes_jsonl(self) -> None:
        log = EventLog(self.path, self.clock, max_mb=1)
        log.event("arm", arm_epoch=3)
        self.clock.advance(5)
        log.event("safe_state", reason="kill switch")
        log.event("degraded", camera_id=2)
        log.close()
        got = lines(self.path)
        self.assertEqual([g["kind"] for g in got], ["arm", "safe_state", "degraded"])
        self.assertEqual(got[0], {"t_ns": "1000000", "t_mono_ns": "0", "kind": "arm", "fields": {"arm_epoch": 3}})
        self.assertEqual(got[1]["t_ns"], "1000005")

    def test_never_blocks_and_counts_drops(self) -> None:
        log = EventLog(self.path, self.clock, max_mb=1, queue_len=64)
        os.kill(log._proc.pid, signal.SIGSTOP)
        try:
            times = []
            for i in range(10_000):
                t0 = time.perf_counter_ns()
                log.event("alarm", i=i)
                times.append(time.perf_counter_ns() - t0)
        finally:
            os.kill(log._proc.pid, signal.SIGCONT)
        times.sort()
        self.assertLess(times[int(len(times) * 0.99)], 1_000_000)     # p99 < 1 ms
        self.assertLess(times[-1], 20_000_000)                        # no wait on the stopped writer
        self.assertGreater(log.dropped, 9_000)
        dropped = log.dropped
        log.close()
        got = lines(self.path)
        self.assertIn({"count": dropped}, [g["fields"] for g in got if g["kind"] == "log_dropped"])
        self.assertEqual(sum(g["kind"] == "alarm" for g in got), 10_000 - dropped)

    def test_size_bound_keeps_safety_events(self) -> None:
        log = EventLog(self.path, self.clock, max_mb=1 / 1024)       # 1 KiB
        for i in range(100):
            log.event("frame_note", i=i)
        log.event("latch_set", cause="effect_watchdog_expired")
        log.close()
        got = lines(self.path)
        self.assertLess(sum(g["kind"] == "frame_note" for g in got), 100)
        self.assertEqual(got[-1]["kind"], "latch_set")
        self.assertLess(self.path.stat().st_size, 1024 + 200)


if __name__ == "__main__":
    unittest.main()
