"""RtLoop: slots on the shared-clock grid, overruns skipped, statistics (NF-VLT-33, NF-VLT-18)."""

import gc
import time
import unittest

from common.rt_loop import HIST_BINS, RtLoop
from common.sim_clock import SimClock

MS = 1_000_000


class FakeTracePin:
    """Recording stand-in with the TracePin interface (laser team, §11)."""

    def __init__(self, clock: SimClock) -> None:
        self.clock = clock
        self.marks: list[int] = []

    def pulse(self) -> None:
        pass

    def second_mark(self) -> None:
        self.marks.append(self.clock.now())


class RtLoopTest(unittest.TestCase):
    def loop(self, clock: SimClock, **kw) -> RtLoop:
        return RtLoop(clock, period_ns=10 * MS, phase_ns=5 * MS, priority=0, cpu=None, sleep=clock.advance, **kw)

    def test_slots_on_grid(self) -> None:
        clock = SimClock(t0=1_000_000_000 + 7 * MS)
        seen = []
        self.loop(clock).run(lambda i, t: seen.append((i, t, clock.now())), max_slots=5)
        self.assertEqual([i for i, _, _ in seen], [101, 102, 103, 104, 105])
        self.assertEqual([t for _, t, _ in seen], [1_000_000_000 + 15 * MS + k * 10 * MS for k in range(5)])
        self.assertTrue(all(now == t for _, t, now in seen))           # woken exactly at the slot

    def test_overrun_skips_not_queues(self) -> None:
        clock = SimClock(t0=0)
        seen = []

        def step(i: int, t: int) -> None:
            seen.append(i)
            if len(seen) == 2:
                clock.advance(25 * MS)                                 # one long step

        rt = self.loop(clock)
        rt.run(step, max_slots=4)
        self.assertEqual(seen, [0, 1, 4, 5])                           # first slot 0 at 5 ms; 2 and 3 skipped
        self.assertEqual(rt.stats.overruns, 1)
        self.assertEqual(rt.stats.wcet_hwm_ns, 25 * MS)
        self.assertEqual(rt.stats.late_hwm_ns, 0)

    def test_stats_and_histogram(self) -> None:
        clock = SimClock(t0=0)
        durations = iter([1 * MS, 2 * MS, 2 * MS, 12 * MS])
        rt = self.loop(clock)
        rt.run(lambda i, t: clock.advance(next(durations)), max_slots=4)
        self.assertEqual(rt.stats.slots, 4)
        self.assertEqual(rt.stats.exec_hist[10], 1)                     # 1 ms = bin 10 of 100 per 10 ms
        self.assertEqual(rt.stats.exec_hist[20], 2)
        self.assertEqual(rt.stats.exec_hist[HIST_BINS], 1)              # ≥ one period
        self.assertEqual(sum(rt.stats.late_hist), 4)

    def test_lateness_measured(self) -> None:
        clock = SimClock(t0=0)
        rt = RtLoop(clock, 10 * MS, 5 * MS, 0, None, sleep=lambda ns: clock.advance(ns + 300_000))
        rt.run(lambda i, t: None, max_slots=3)
        self.assertEqual(rt.stats.late_hwm_ns, 300_000)

    def test_second_mark(self) -> None:  # D-10
        clock = SimClock(t0=500 * MS)
        pin = FakeTracePin(clock)
        self.loop(clock, trace_pin=pin).run(lambda i, t: None, max_slots=300)   # 3 s of slots
        self.assertEqual(pin.marks, [1_000_000_000, 2_000_000_000, 3_000_000_000])

    def test_second_mark_on_a_slot(self) -> None:
        clock = SimClock(t0=500 * MS)
        pin = FakeTracePin(clock)
        RtLoop(clock, 10 * MS, 0, 0, None, trace_pin=pin, sleep=clock.advance).run(lambda i, t: None, max_slots=60)
        self.assertEqual(pin.marks, [1_000_000_000])

    def test_gc_disabled_in_loop(self) -> None:
        clock = SimClock(t0=0)
        states = []
        self.loop(clock).run(lambda i, t: states.append(gc.isenabled()), max_slots=2)
        self.assertEqual(states, [False, False])
        self.assertTrue(gc.isenabled())

    def test_rt_failure_reported_not_raised(self) -> None:
        clock = SimClock(t0=0)
        rt = RtLoop(clock, 10 * MS, 0, priority=80, cpu=0, sleep=clock.advance)
        rt.run(lambda i, t: None, max_slots=1)                         # not root: no SCHED_FIFO
        self.assertIsInstance(rt.stats.rt_priority_set, bool)
        self.assertTrue(rt.stats.cpu_pinned)

    def test_real_clock(self) -> None:
        from common.clock_status import ClockStatus
        rt = RtLoop(ClockStatus(), 10 * MS, 0, 0, None)
        t0 = time.monotonic()
        rt.run(lambda i, t: None, max_slots=10)
        self.assertLess(time.monotonic() - t0, 0.2)
        self.assertLess(rt.stats.late_hwm_ns, 10 * MS)


class RtLoopPacedTest(unittest.TestCase):
    """run_paced: frame-paced form for the camera node (input sets the pace)."""

    def frames(self, clock: SimClock, n: int, period: int = 10 * MS):
        items = iter(range(n))

        def wait():
            clock.advance(period)                                       # time spent waiting for the frame
            try:
                return next(items)
            except StopIteration:
                raise StopIteration from None
        return wait

    def test_steps_once_per_input_and_ends(self) -> None:
        clock = SimClock(t0=0)
        seen = []
        rt = RtLoop(clock, 10 * MS, 0, 0, None)
        rt.run_paced(self.frames(clock, 5), lambda i, item: seen.append((i, item)))
        self.assertEqual(seen, [(k, k) for k in range(5)])             # StopIteration ends the loop
        self.assertEqual(rt.stats.slots, 5)

    def test_none_is_skipped_and_max_steps(self) -> None:
        clock = SimClock(t0=0)
        items = iter([None, "a", None, "b", "c"])
        seen = []
        RtLoop(clock, 10 * MS, 0, 0, None).run_paced(lambda: next(items), lambda i, x: seen.append(x), max_steps=2)
        self.assertEqual(seen, ["a", "b"])

    def test_exec_time_excludes_wait_and_overruns(self) -> None:
        clock = SimClock(t0=0)
        durations = iter([1 * MS, 4 * MS, 12 * MS])
        rt = RtLoop(clock, 10 * MS, 0, 0, None)
        rt.run_paced(self.frames(clock, 3, period=20 * MS), lambda i, x: clock.advance(next(durations)))
        self.assertEqual(rt.stats.wcet_hwm_ns, 12 * MS)                 # 20 ms waits not counted
        self.assertEqual(rt.stats.overruns, 1)                          # 12 ms > 10 ms period
        self.assertEqual(rt.stats.late_hwm_ns, 0)
        self.assertEqual(rt.stats.exec_hist[10], 1)

    def test_second_mark_after_first_step_of_each_second(self) -> None:
        clock = SimClock(t0=500 * MS)
        pin = FakeTracePin(clock)
        RtLoop(clock, 10 * MS, 0, 0, None, trace_pin=pin).run_paced(
            self.frames(clock, 250, period=12 * MS), lambda i, x: None)  # 0.5 s + 3.0 s of frames
        self.assertEqual(len(pin.marks), 3)
        for k, t in enumerate(pin.marks, start=1):
            self.assertTrue(k * 1_000_000_000 <= t < k * 1_000_000_000 + 12 * MS)

    def test_gc_disabled_in_paced_loop(self) -> None:
        clock = SimClock(t0=0)
        states = []
        RtLoop(clock, 10 * MS, 0, 0, None).run_paced(self.frames(clock, 2), lambda i, x: states.append(gc.isenabled()))
        self.assertEqual(states, [False, False])
        self.assertTrue(gc.isenabled())


if __name__ == "__main__":
    unittest.main()
