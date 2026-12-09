"""Constant-acceleration Kalman filter in cube coordinates (Predictor).

20-concept.v6.md §11 Predictor, F-VLT-4, ADR-VLT-011 (no pendulum model), D-34.

The 9-state filter of §11 with a diagonal process model is three independent 3-state filters
(position, velocity, acceleration) per axis; that is how it is computed here. Process noise is
white jerk with spectral density Q_JERK, measurement noise is R_MM per axis. Units inside:
mm and seconds.
"""

from __future__ import annotations

from typing import NamedTuple

import numpy as np

from common.types import Ns, Vec3

# Tuned on the D-33 replay (held-then-released 130 mm swing, σ = 0.5 px, see slice log).
Q_JERK = 2.0e6          # mm²/s⁵
R_MM = 1.5              # mm, 1 σ per axis of a fused position
INIT_V_MM_S = 1000.0    # 1 σ of the velocity before it is observed (NF-VLT-1 envelope)
INIT_A_MM_S2 = 4000.0   # 1 σ of the acceleration before it is observed


class Kinematic(NamedTuple):
    p: Vec3
    v: Vec3
    a: Vec3
    t: Ns


def _transition(dt: float) -> np.ndarray:
    return np.array([[1.0, dt, 0.5 * dt * dt], [0.0, 1.0, dt], [0.0, 0.0, 1.0]])


def _process(dt: float, q: float) -> np.ndarray:
    d2, d3, d4, d5 = dt ** 2, dt ** 3, dt ** 4, dt ** 5
    return q * np.array([[d5 / 20, d4 / 8, d3 / 6], [d4 / 8, d3 / 3, d2 / 2], [d3 / 6, d2 / 2, dt]])


class Predictor:
    def __init__(self, ball_loss_grace_ms: float = 1000.0, q_jerk: float = Q_JERK, r_mm: float = R_MM) -> None:
        self._grace_ns = int(ball_loss_grace_ms * 1e6)
        self._q = float(q_jerk)
        self._r2 = float(r_mm) ** 2
        self.reset()

    def reset(self) -> None:
        self._x: np.ndarray | None = None        # (3 axes, 3 states)
        self._p: np.ndarray | None = None        # (3 axes, 3, 3)
        self._t: Ns | None = None
        self.updates = 0

    def update(self, fix) -> None:
        """Fuse one Fix (position at fix.t_fuse); older or equal fixes are ignored."""
        t = int(fix.t_fuse)
        z = np.asarray(fix.position, dtype=np.float64)
        if self._t is not None and t - self._t > self._grace_ns:
            self.reset()
        if self._t is None:
            self._x = np.zeros((3, 3))
            self._x[:, 0] = z
            p0 = np.diag([self._r2, INIT_V_MM_S ** 2, INIT_A_MM_S2 ** 2])
            self._p = np.repeat(p0[None, :, :], 3, axis=0)
            self._t = t
            self.updates = 1
            return
        if t <= self._t:
            return
        dt = (t - self._t) / 1e9
        f, q = _transition(dt), _process(dt, self._q)
        x = self._x @ f.T                                     # each row: f @ state
        p = f @ self._p @ f.T + q
        s = p[:, 0, 0] + self._r2                            # innovation variance per axis
        k = p[:, :, 0] / s[:, None]                          # gain per axis (3 × 3)
        y = z - x[:, 0]
        self._x = x + k * y[:, None]
        self._p = p - k[:, :, None] * p[:, 0, :][:, None, :]
        self._t = t
        self.updates += 1

    def predict(self, t: Ns) -> Kinematic | None:
        """State propagated to shared time t; None before 2 updates or after a reset."""
        if self.updates < 2 or self._x is None:
            return None
        dt = (int(t) - self._t) / 1e9
        x = self._x @ _transition(dt).T
        return Kinematic(tuple(map(float, x[:, 0])), tuple(map(float, x[:, 1])),
                         tuple(map(float, x[:, 2])), int(t))

    def velocity(self) -> Vec3:
        if self.updates < 2 or self._x is None:
            return (0.0, 0.0, 0.0)
        return tuple(map(float, self._x[:, 1]))

    @property
    def last_update_ns(self) -> Ns | None:
        return self._t
