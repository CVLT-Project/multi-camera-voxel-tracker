"""Shared-clock real-time loop runner with WCET high-water marks (RtLoop)."""

from __future__ import annotations

import gc
import os
import time
from dataclasses import dataclass
from typing import Callable, NoReturn

from common.clock_status import ClockStatus
from common.types import Ns


@dataclass
class LoopStats:
    wcet_hwm_ns: int = 0
    late_hwm_ns: int = 0
    overruns: int = 0
    iterations: int = 0


class RtLoop:
    """Periodic loop aligned to the shared clock with GC management and HWM tracking."""

    def __init__(
        self,
        clock: ClockStatus,
        period_ns: int,
        phase_ns: int = 0,
        priority: int = 0,
        cpu: int | None = None,
    ) -> None:
        self._clock = clock
        self._period_ns = int(period_ns)
        self._phase_ns = int(phase_ns)
        self._priority = int(priority)
        self._cpu = cpu
        self.stats = LoopStats()

    def configure_rt(self) -> None:
        """Apply CPU pinning and SCHED_FIFO scheduling when supported by the OS."""
        if self._cpu is not None and hasattr(os, "sched_setaffinity"):
            try:
                os.sched_setaffinity(0, {self._cpu})
            except OSError:
                pass
        if self._priority > 0 and hasattr(os, "sched_setscheduler") and hasattr(os, "SCHED_FIFO"):
            try:
                param = os.sched_param(self._priority)
                os.sched_setscheduler(0, os.SCHED_FIFO, param)
            except (OSError, PermissionError):
                pass

    def record_sample(self, duration_ns: int, late_ns: int = 0) -> None:
        """Record execution duration and lateness for event-paced loops (e.g. camera frames)."""
        dt = max(0, int(duration_ns))
        late = max(0, int(late_ns))
        self.stats.iterations += 1
        if dt > self.stats.wcet_hwm_ns:
            self.stats.wcet_hwm_ns = dt
        if late > self.stats.late_hwm_ns:
            self.stats.late_hwm_ns = late
        if dt > self._period_ns:
            self.stats.overruns += 1

    def run_once(self, slot_index: int, t_slot: Ns, step: Callable[[int, Ns], None]) -> None:
        t0 = self._clock.mono()
        step(slot_index, t_slot)
        self.record_sample(self._clock.mono() - t0)

    def run(self, step: Callable[[int, Ns], None], max_iterations: int | None = None) -> NoReturn | None:
        self.configure_rt()
        gc_was_enabled = gc.isenabled()
        gc.disable()
        try:
            now = self._clock.now()
            slot = ((now - self._phase_ns) // self._period_ns) + 1
            while max_iterations is None or self.stats.iterations < max_iterations:
                t_slot = self._phase_ns + slot * self._period_ns
                wait_ns = t_slot - self._clock.now()
                if wait_ns > 0:
                    time.sleep(wait_ns / 1e9)
                late = max(0, self._clock.now() - t_slot)
                if late > self.stats.late_hwm_ns:
                    self.stats.late_hwm_ns = late
                self.run_once(slot, t_slot, step)
                if self._clock.now() < t_slot + self._period_ns:
                    gc.collect(0)
                next_slot = ((self._clock.now() - self._phase_ns) // self._period_ns) + 1
                slot = max(slot + 1, next_slot)
        finally:
            if gc_was_enabled:
                gc.enable()
        return None
