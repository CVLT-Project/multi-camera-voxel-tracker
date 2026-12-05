"""Periodic loop on the shared clock (RtLoop, NF-VLT-33, ADR-VLT-023).

Slots lie on the grid phase + k · period of the shared clock. The process runs with
SCHED_FIFO on one core; automatic garbage collection is off and gc.collect(0) runs only in
the slack after a step. Execution time (local monotonic clock) and wake-up lateness are kept
as high-water marks and histograms. An overrun is counted, never queued: the next slot is the
next grid point. With a TracePin, the loop gives the 1 ms mark at every full shared-clock
second, at that second (D-10); failures to get RT priority or the core are reported in the
stats, not raised (they are checked on the target in S8).

`run_paced` is the frame-paced form for the camera node: the input (a camera frame) sets the
pace instead of the grid, so there is no lateness; an overrun is a step longer than the
expected input period.
"""

from __future__ import annotations

import gc
import os
import time
from dataclasses import dataclass, field
from typing import Callable, TypeVar

from common.types import Ns

HIST_BINS = 100                  # bin width = period / 100; the last bin counts ≥ one period
SECOND_NS = 1_000_000_000
T = TypeVar("T")


@dataclass
class LoopStats:
    wcet_hwm_ns: int = 0
    late_hwm_ns: int = 0
    overruns: int = 0
    slots: int = 0
    exec_hist: list[int] = field(default_factory=lambda: [0] * (HIST_BINS + 1))
    late_hist: list[int] = field(default_factory=lambda: [0] * (HIST_BINS + 1))
    rt_priority_set: bool = False
    cpu_pinned: bool = False


class RtLoop:
    def __init__(self, clock, period_ns: int, phase_ns: int, priority: int, cpu: int | None,
                 trace_pin=None, sleep: Callable[[int], None] | None = None) -> None:
        self._clock = clock
        self._period = int(period_ns)
        self._phase = int(phase_ns)
        self._priority = priority
        self._cpu = cpu
        self._trace_pin = trace_pin
        self._sleep = sleep or (lambda ns: time.sleep(ns / 1e9))
        self.stats = LoopStats()

    def _configure(self) -> None:
        try:
            if self._cpu is not None:
                os.sched_setaffinity(0, {self._cpu})
                self.stats.cpu_pinned = True
        except (OSError, AttributeError):
            pass
        try:
            if self._priority > 0:
                os.sched_setscheduler(0, os.SCHED_FIFO, os.sched_param(self._priority))
                self.stats.rt_priority_set = True
        except (OSError, AttributeError):
            pass

    def _wait_until(self, t: Ns) -> None:
        while (left := t - self._clock.now()) > 0:
            self._sleep(left)

    def _bin(self, ns: int) -> int:
        return min(HIST_BINS, ns * HIST_BINS // self._period)

    def _record(self, exec_ns: int, late_ns: int) -> None:
        s = self.stats
        s.slots += 1
        s.wcet_hwm_ns = max(s.wcet_hwm_ns, exec_ns)
        s.late_hwm_ns = max(s.late_hwm_ns, late_ns)
        s.exec_hist[self._bin(exec_ns)] += 1
        s.late_hist[self._bin(late_ns)] += 1

    def run(self, step: Callable[[int, Ns], None], max_slots: int | None = None) -> None:
        """Call step(slot_index, t_slot) once per slot; forever unless max_slots is given (tests)."""
        self._configure()
        gc_was_enabled = gc.isenabled()
        gc.disable()
        try:
            slot = (self._clock.now() - self._phase) // self._period + 1
            while max_slots is None or self.stats.slots < max_slots:
                t_slot = self._phase + slot * self._period
                if self._trace_pin is not None:
                    second = (self._clock.now() // SECOND_NS + 1) * SECOND_NS
                    if second <= t_slot:
                        self._wait_until(second)
                        self._trace_pin.second_mark()
                self._wait_until(t_slot)
                late = max(0, self._clock.now() - t_slot)
                m0 = self._clock.mono()
                step(slot, t_slot)
                self._record(self._clock.mono() - m0, late)
                s = self.stats
                next_slot = max(slot + 1, (self._clock.now() - self._phase) // self._period + 1)
                if next_slot > slot + 1:
                    s.overruns += 1
                if self._clock.now() < self._phase + next_slot * self._period:
                    gc.collect(0)
                slot = next_slot
        finally:
            if gc_was_enabled:
                gc.enable()

    def run_paced(self, wait: Callable[[], T | None], step: Callable[[int, T], None],
                  max_steps: int | None = None) -> None:
        """Frame-paced loop: wait() blocks for the next input and returns it (None = nothing yet,
        StopIteration = input ended); step(index, item) runs at once. Execution time covers step
        only, not the wait; a step longer than period_ns counts as an overrun. With a TracePin the
        1 ms mark is given after the first step of each full shared-clock second, so up to one
        input period late (the loop cannot wait for the second without delaying a frame)."""
        self._configure()
        gc_was_enabled = gc.isenabled()
        gc.disable()
        second = self._clock.now() // SECOND_NS
        try:
            while max_steps is None or self.stats.slots < max_steps:
                try:
                    item = wait()
                except StopIteration:
                    return
                if item is None:
                    continue
                m0 = self._clock.mono()
                step(self.stats.slots, item)
                exec_ns = self._clock.mono() - m0
                self._record(exec_ns, 0)
                if exec_ns > self._period:
                    self.stats.overruns += 1
                if self._trace_pin is not None and self._clock.now() // SECOND_NS > second:
                    second = self._clock.now() // SECOND_NS
                    self._trace_pin.second_mark()
                gc.collect(0)
        finally:
            if gc_was_enabled:
                gc.enable()
