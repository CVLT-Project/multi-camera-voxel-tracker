"""Runs and their score (RunScorer).

20-concept.v7.md §11 control/run_scorer.py; F-VLT-7, NF-VLT-1, ADR-VLT-006.

- Rest position: from the setup (`rest_position_mm`); while no run is active and the ball hangs
  still (speed < 20 mm/s) for ≥ 3 s within 30 mm of it, the stored value follows the measured one.
- Still (D-43): the positions of the last 0.5 s lie within a box whose diagonal is ≤ 20 mm/s × 0.5 s
  = 10 mm — the mean speed over the window, robust to the filter's velocity noise on a still ball
  (R-3); "still for 3 s" = still at every update for 3 s.
- Start (release): the ball was held still (speed < 20 mm/s) for ≥ 0.5 s more than
  `run_start_amplitude_mm` from rest (horizontal distance), then moves towards rest faster than
  `release_speed_mm_s`. Moving away from rest (carrying the ball out) never starts a run.
- End: the amplitude — the largest horizontal distance from rest over the last swing period
  (≈ 2 s) — falls below `run_end_amplitude_mm`; the safe state ends a run as aborted.
- Score: every update weighs one fusion period. An update is a hit if the EffectSupervisor says so,
  the ball state is valid and the laser is actually on; without a valid ball state it counts as gap
  time (and as a miss). Hit rate = hit time ÷ duration.
"""

from __future__ import annotations

import math
from collections import deque
from typing import Literal, NamedTuple

from common.config import Config
from common.types import Ns, Vec3
from control.predictor import Kinematic

# D-42: thresholds F-VLT-7 names ("all configurable") without a §10 key yet — module constants.
STILL_SPEED_MM_S = 20.0
HOLD_NS = 500_000_000                 # held still before a release
REST_STILL_NS = 3_000_000_000         # still this long to update the rest position
REST_WINDOW_MM = 30.0
SWING_PERIOD_NS = 2_000_000_000       # amplitude window (≈ one swing period of the 1 m pendulum)
RELEASE_WINDOW_NS = 500_000_000       # a held ball must reach the release speed this soon after the hold ends


class RunResult(NamedTuple):
    t_start: Ns
    t_end: Ns
    duration_s: float
    hit_s: float
    gap_s: float
    hit_rate: float
    outcome: Literal["completed", "aborted"]


def _horizontal(p: Vec3, rest: Vec3) -> tuple[float, float]:
    return p[0] - rest[0], p[1] - rest[1]


class RunScorer:
    def __init__(self, config: Config) -> None:
        r = config.get("rest_position_mm")
        self.rest: Vec3 = (float(r[0]), float(r[1]), float(r[2])) if not isinstance(r, dict) else \
            (float(r["x"]), float(r["y"]), float(r["z"]))
        self.rest_known = True
        self._period_s = float(config.get("fusion_period_ms")) / 1000.0
        self._start_mm = float(config.get("run_start_amplitude_mm"))
        self._end_mm = float(config.get("run_end_amplitude_mm"))
        self._release_mm_s = float(config.get("release_speed_mm_s"))
        self._still_since: Ns | None = None
        self._recent: deque[tuple[Ns, Vec3]] = deque()     # positions of the last HOLD_NS (stillness)
        self._held_until: Ns | None = None          # a far hold ended here; release possible until + window
        self._active = False
        self._t_start: Ns = 0
        self._n = self._hits = self._gaps = 0
        self._window: deque[tuple[Ns, float]] = deque()
        self.last_result: RunResult | None = None
        self.started = False                         # True in the update that started a run

    @property
    def active(self) -> bool:
        return self._active

    def hit_rate(self) -> float | None:
        return (self._hits / self._n) if self._active and self._n else None

    def _result(self, t: Ns, outcome: Literal["completed", "aborted"]) -> RunResult:
        self._active = False
        dur = self._n * self._period_s
        res = RunResult(self._t_start, t, dur, self._hits * self._period_s, self._gaps * self._period_s,
                        (self._hits / self._n) if self._n else 0.0, outcome)
        self.last_result = res
        return res

    def _still(self, t: Ns, p: Vec3) -> bool:
        self._recent.append((t, p))
        while t - self._recent[0][0] > HOLD_NS:
            self._recent.popleft()
        if t - self._recent[0][0] < HOLD_NS - int(self._period_s * 1e9):
            return False                                       # window not yet filled
        lo = [min(q[i] for _, q in self._recent) for i in range(3)]
        hi = [max(q[i] for _, q in self._recent) for i in range(3)]
        return math.dist(lo, hi) <= STILL_SPEED_MM_S * HOLD_NS / 1e9

    def update(self, t: Ns, ball: Kinematic | None, hit: bool, laser_on: bool, safe: bool) -> RunResult | None:
        self.started = False
        if self._active:
            if safe:
                return self._result(t, "aborted")
            self._n += 1
            if ball is None:
                self._gaps += 1
            elif hit and laser_on:
                self._hits += 1
            if ball is not None:
                dx, dy = _horizontal(ball.p, self.rest)
                self._window.append((t, math.hypot(dx, dy)))
            while self._window and t - self._window[0][0] > SWING_PERIOD_NS:
                self._window.popleft()
            if t - self._t_start >= SWING_PERIOD_NS and self._window \
                    and max(a for _, a in self._window) < self._end_mm:
                return self._result(t, "completed")
            return None

        if ball is None:
            self._still_since = self._held_until = None
            self._recent.clear()
            return None
        dx, dy = _horizontal(ball.p, self.rest)
        dist = math.hypot(dx, dy)
        if self._still(t, ball.p):
            if self._still_since is None:
                self._still_since = t
            held = t - self._still_since + HOLD_NS            # the window itself was already still
            if dist > self._start_mm and held >= HOLD_NS:
                self._held_until = t
            if dist <= REST_WINDOW_MM and held >= REST_STILL_NS:
                self.rest = ball.p                    # F-VLT-7: rest follows the measured position
            return None
        self._still_since = None
        if self._held_until is None or t - self._held_until > RELEASE_WINDOW_NS:
            self._held_until = None
            return None
        # towards rest: the horizontal velocity component along −(p − rest)
        towards = -(ball.v[0] * dx + ball.v[1] * dy) / dist if dist > 0 else 0.0
        if towards > self._release_mm_s:
            self._active, self.started = True, True
            self._recent.clear()
            self._t_start = t
            self._n = self._hits = self._gaps = 0
            self._window.clear()
            self._held_until = None
        elif towards < -STILL_SPEED_MM_S:
            self._held_until = None                   # carried outward: no release
        return None
