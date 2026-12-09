"""Background thread for the monitor preview image, so its JPEG encoding stays out of camera_action.

DEBUG BRANCH (debug/camera-exposure-gain): made outside the build workflow, a proposal only.

The loop hands over the newest job and never waits; an older job that has not started yet is replaced.
The thread is created before the loop raises itself to SCHED_FIFO, so it keeps the normal policy, and it
keeps off the loop's core: if it held the GIL while preempted on that core, the loop would wait for it.
"""

from __future__ import annotations

import os
import threading
from typing import Any, Callable


class MonitorImageWorker:
    def __init__(self, render: Callable[[Any], None], avoid_cpu: int | None = 3, nice: int = 10) -> None:
        self._render = render
        self._avoid_cpu = avoid_cpu
        self._nice = nice
        self._cv = threading.Condition()
        self._job: Any = None
        self._stop = False
        self.submitted = 0
        self.replaced = 0
        self.rendered = 0
        self.errors = 0
        self._thread = threading.Thread(target=self._main, name="vlt-monitor-image", daemon=True)
        self._thread.start()

    def submit(self, job: Any) -> None:
        """Never blocks: the newest job replaces one that has not started yet."""
        with self._cv:
            if self._job is not None:
                self.replaced += 1
            self._job = job
            self.submitted += 1
            self._cv.notify()

    def _configure(self) -> None:
        try:
            cpus = os.sched_getaffinity(0) - ({self._avoid_cpu} if self._avoid_cpu is not None else set())
            if cpus:
                os.sched_setaffinity(0, cpus)          # 0 = this thread on Linux
        except (OSError, AttributeError):
            pass
        try:
            os.setpriority(os.PRIO_PROCESS, threading.get_native_id(), self._nice)
        except (OSError, AttributeError):
            pass

    def _main(self) -> None:
        self._configure()
        while True:
            with self._cv:
                while self._job is None and not self._stop:
                    self._cv.wait()
                if self._stop:
                    return
                job, self._job = self._job, None
            try:
                self._render(job)
                self.rendered += 1
            except Exception:                            # a preview failure must never stop the node
                self.errors += 1

    def close(self, timeout_s: float = 1.0) -> None:
        with self._cv:
            self._stop = True
            self._cv.notify()
        self._thread.join(timeout_s)
