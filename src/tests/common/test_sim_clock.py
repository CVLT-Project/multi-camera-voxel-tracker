"""SimClock: hardware simulator for ClockStatus (NF-VLT-22, F-VLT-20, F-VLT-22)."""

import unittest

from common.sim_clock import SimClock


class SimClockTest(unittest.TestCase):
    def test_advance_step_sync(self) -> None:
        c = SimClock(t0=1_000)
        self.assertEqual((c.now(), c.mono()), (1_000, 0))
        c.advance(500)
        self.assertEqual((c.now(), c.mono()), (1_500, 500))
        c.step_shared(-200)                       # clock correction: mono unchanged
        self.assertEqual((c.now(), c.mono()), (1_300, 500))
        with self.assertRaises(ValueError):
            c.advance(-1)

    def test_boottime_follows_mono(self) -> None:
        c = SimClock(t0=5_000, boot_offset_ns=7_000)
        self.assertEqual(c.boottime(), 7_000)
        c.advance(1_000)
        c.step_shared(300)                        # a shared-clock step never moves boot time
        self.assertEqual(c.boottime(), 8_000)

    def test_sync_rule(self) -> None:
        c = SimClock()
        self.assertTrue(c.sync().synced)
        c.set_sync(True, offset_ns=600_000)       # beyond π/2
        self.assertFalse(c.sync().synced)
        self.assertEqual(c.sync().offset_ns, 600_000)
        c.set_sync(True, offset_ns=400_000)
        self.assertTrue(c.sync().synced)
        c.set_status_age(120_000_000)             # stale status
        self.assertFalse(c.sync().synced)
        c.set_status_age(0)
        c.set_sync(False)
        self.assertFalse(c.sync().synced)


if __name__ == "__main__":
    unittest.main()
