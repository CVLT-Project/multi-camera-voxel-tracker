"""NodeHealth: health values incl. clock counters (F-VLT-37, NF-VLT-19)."""

import unittest

from common.clock_status import SyncState
from common.node_health import NodeHealth
from common.sim_clock import SimClock

SETUP = "8f" * 32


class FrozenSharedClock:
    """Shared clock that stops while the monotonic clock runs."""

    def __init__(self) -> None:
        self.m = 0

    def now(self) -> int:
        return 1_000

    def mono(self) -> int:
        self.m += 1_000_000
        return self.m

    def sync(self) -> SyncState:
        return SyncState(False, 0, 0)


class NodeHealthTest(unittest.TestCase):
    def test_sample_fields(self) -> None:
        clock = SimClock(t0=7_000)
        health = NodeHealth(clock, SETUP, version="b6660bf")
        health.dropped["monitor_queue"] = 2
        s = health.sample()
        for key in ("software_version", "setup_revision", "node_start_ns", "clock", "cpu_percent",
                    "ram_percent", "ram_mb", "rates_hz", "dropped", "rejected", "loops"):
            self.assertIn(key, s)
        self.assertEqual((s["software_version"], s["setup_revision"], s["node_start_ns"]), ("b6660bf", SETUP, "7000"))
        self.assertEqual(set(s["clock"]), {"synced", "offset_ns", "steps", "stopped", "freq_ppb"})
        self.assertTrue(0.0 <= s["cpu_percent"] <= 100.0)
        self.assertTrue(0.0 < s["ram_percent"] <= 100.0)
        self.assertGreater(s["ram_mb"], 0)
        self.assertEqual(s["dropped"], {"monitor_queue": 2})
        self.assertIsInstance(s["clock"]["freq_ppb"], float)         # Linux dev machine and Pi

    def test_software_version_from_git(self) -> None:
        self.assertRegex(NodeHealth(SimClock(), SETUP).sample()["software_version"], r"^([0-9a-f]{7,}|unknown)$")

    def test_clock_step_detected(self) -> None:  # D-9
        clock = SimClock()
        health = NodeHealth(clock, SETUP, version="x")
        clock.advance(1_000_000_000)
        self.assertEqual(health.sample()["clock"]["steps"], 0)
        clock.step_shared(5_000_000)
        clock.advance(1_000_000_000)
        self.assertEqual(health.sample()["clock"]["steps"], 1)
        clock.step_shared(500_000)                                    # below 1 ms: a normal correction
        self.assertEqual(health.sample()["clock"]["steps"], 1)

    def test_clock_stopped_detected(self) -> None:
        health = NodeHealth(FrozenSharedClock(), SETUP, version="x")
        self.assertTrue(health.sample()["clock"]["stopped"])


if __name__ == "__main__":
    unittest.main()
