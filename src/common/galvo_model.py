"""Physical two-mirror galvo model (GalvoModel) — control-team STAND-IN until the laser team's.

20-concept.v7.md §11 common/galvo_model.py, ADR-VLT-012, F-VLT-5/6/9/13/15, NF-VLT-32.
User decision 2026-12-09: the control team writes a stand-in with the §11 interface so the galvo
blocks (EffectSupervisor, GalvoCalibration) can proceed; the laser team replaces it (D-38).

Geometry. The galvo frame has its origin on the axis of the second (y) mirror; its z axis points
at the aim point, its x axis is horizontal. The first (x) mirror sits `spacing` mm before the
second one along the beam. For optical angles (θx, θy) the outgoing beam is the line

    x = (spacing + sqrt(y² + z²)) · tan θx,   y = z · tan θy

(standard XY-scanner model). Commanded angles map to optical angles per axis as
θ = scale · a + offset. `angles()` returns commanded angles, `beam()` takes commanded angles.

Parameters (`params`, the fit vector): rotation correction of the frame (3, rotation vector, rad),
spacing (mm), scale x/y, offset x/y (rad). `origin` is fitted too. NumPy only (galvo node: no cv2).
"""

from __future__ import annotations

import math
from typing import NamedTuple

import numpy as np

from common.types import Mm, Vec3

# [estimated] until the laser team's bench values (OQ-4): full DAC scale ≈ ±8.9° optical, unamplified.
FULL_SCALE_RAD = math.radians(8.9)
DAC_MAX = 2**31 - 1
NOMINAL_SPACING_MM = 10.0                 # [estimated] typical small XY galvo set
NOMINAL_ORIGIN: Vec3 = (-1600.0, -1600.0, 2000.0)   # §11.5 reference installation
NOMINAL_AIM: Vec3 = (200.0, 200.0, 200.0)           # §11.5
P_ROT = slice(0, 3)
P_SPACING, P_SX, P_SY, P_OX, P_OY = 3, 4, 5, 6, 7
N_PARAMS = 8


class Ray(NamedTuple):
    origin: Vec3
    direction: Vec3            # unit vector, cube coordinates


def _rodrigues(r: np.ndarray) -> np.ndarray:
    th = float(np.linalg.norm(r))
    if th < 1e-12:
        return np.eye(3)
    k = r / th
    kx = np.array([[0, -k[2], k[1]], [k[2], 0, -k[0]], [-k[1], k[0], 0]])
    return np.eye(3) + math.sin(th) * kx + (1 - math.cos(th)) * kx @ kx


def _base_frame(origin: Vec3, aim: Vec3) -> np.ndarray:
    """Rows = galvo x, y, z axes in cube coordinates; z towards `aim`, x horizontal."""
    z = np.asarray(aim, float) - np.asarray(origin, float)
    z /= np.linalg.norm(z)
    x = np.cross(np.array([0.0, 0.0, 1.0]), z)
    x /= np.linalg.norm(x)
    y = np.cross(z, x)
    return np.vstack([x, y, z])


class GalvoModel:
    def __init__(self, origin: Vec3, params: np.ndarray | list[float], cube_size: Vec3,
                 aim: Vec3 = NOMINAL_AIM) -> None:
        self.origin: Vec3 = tuple(float(c) for c in origin)          # type: ignore[assignment]
        self.params = np.asarray(params, dtype=float).reshape(N_PARAMS)
        self.aim: Vec3 = tuple(float(c) for c in aim)                # type: ignore[assignment]
        self.cube_size: Vec3 = tuple(float(c) for c in cube_size)    # type: ignore[assignment]
        self._R = _rodrigues(self.params[P_ROT]) @ _base_frame(self.origin, self.aim)   # cube → galvo
        self.envelope: tuple[float, float, float, float] = self._envelope()

    @classmethod
    def nominal(cls, cube_size: Vec3, origin: Vec3 = NOMINAL_ORIGIN, aim: Vec3 = NOMINAL_AIM) -> "GalvoModel":
        p = np.zeros(N_PARAMS)
        p[P_SPACING], p[P_SX], p[P_SY] = NOMINAL_SPACING_MM, 1.0, 1.0
        return cls(origin, p, cube_size, aim)

    def with_params(self, origin: Vec3, params: np.ndarray) -> "GalvoModel":
        return GalvoModel(origin, params, self.cube_size, self.aim)

    # -- geometry ---------------------------------------------------------------------------
    def _optical(self, ax: float, ay: float) -> tuple[float, float]:
        p = self.params
        return p[P_SX] * ax + p[P_OX], p[P_SY] * ay + p[P_OY]

    def _unclipped_angles(self, p: Vec3) -> tuple[float, float]:
        g = self._R @ (np.asarray(p, float) - np.asarray(self.origin, float))
        tx = math.atan2(g[0], self.params[P_SPACING] + math.hypot(g[1], g[2]))
        ty = math.atan2(g[1], g[2])
        pr = self.params
        return (tx - pr[P_OX]) / pr[P_SX], (ty - pr[P_OY]) / pr[P_SY]

    def _envelope(self) -> tuple[float, float, float, float]:
        sx, sy, sz = self.cube_size
        corners = [(x, y, z) for x in (0.0, sx) for y in (0.0, sy) for z in (0.0, sz)]
        a = np.array([self._unclipped_angles(c) for c in corners])
        return float(a[:, 0].min()), float(a[:, 0].max()), float(a[:, 1].min()), float(a[:, 1].max())

    def angles(self, p: Vec3) -> tuple[float, float]:
        """Commanded angles (rad) that put the beam through cube point p, clipped to the envelope (F-VLT-9)."""
        ax, ay = self._unclipped_angles(p)
        x0, x1, y0, y1 = self.envelope
        return min(max(ax, x0), x1), min(max(ay, y0), y1)

    def samples(self, ax: float, ay: float) -> tuple[int, int]:
        """DAC codes (int32, PCM5102A) for commanded angles, clipped to the driver range (F-VLT-15)."""
        def code(a: float) -> int:
            if not math.isfinite(a):
                raise ValueError("non-finite angle")
            return int(max(-DAC_MAX, min(DAC_MAX, round(a / FULL_SCALE_RAD * DAC_MAX))))
        return code(ax), code(ay)

    def beam(self, ax: float, ay: float) -> Ray:
        """The outgoing beam line for commanded angles, in cube coordinates."""
        tx, ty = self._optical(ax, ay)
        e = self.params[P_SPACING]
        start_g = np.array([e * math.tan(tx), 0.0, 0.0])
        dir_g = np.array([math.tan(tx) / math.cos(ty), math.tan(ty), 1.0])
        dir_g /= np.linalg.norm(dir_g)
        start = self._R.T @ start_g + np.asarray(self.origin, float)
        d = self._R.T @ dir_g
        return Ray(tuple(float(c) for c in start), tuple(float(c) for c in d))   # type: ignore[arg-type]

    @staticmethod
    def line_distance(ray: Ray, p: Vec3) -> Mm:
        w = np.asarray(p, float) - np.asarray(ray.origin, float)
        d = np.asarray(ray.direction, float)
        return float(np.linalg.norm(w - (w @ d) * d))

    # -- fit --------------------------------------------------------------------------------
    @staticmethod
    def fit(points: list[tuple[tuple[float, float], Vec3]], initial: "GalvoModel",
            iterations: int = 50) -> tuple["GalvoModel", Mm]:
        """Levenberg-damped Gauss–Newton fit of origin + params to (commanded angles, measured spot)
        pairs; residual per point = distance of the spot from the model's beam line. Returns the
        model and the RMS residual (mm)."""
        if len(points) < 6:
            raise ValueError("galvo fit needs at least 6 points")
        x = np.concatenate([np.asarray(initial.origin, float), initial.params])
        x0 = x.copy()
        # weak prior towards the initial model keeps the near-degenerate directions
        # (frame rotation vs. angle offsets) well-defined
        prior = np.concatenate([np.full(3, 1e-3), np.full(3, 1e-1), [1e-3], np.full(2, 1e-1), np.full(2, 1e-1)])

        def residuals(v: np.ndarray) -> np.ndarray:
            m = initial.with_params(tuple(v[:3]), v[3:])          # type: ignore[arg-type]
            out = []
            for (ax, ay), p in points:
                r = m.beam(ax, ay)
                w = np.asarray(p, float) - np.asarray(r.origin, float)
                d = np.asarray(r.direction, float)
                out.extend(w - (w @ d) * d)
            return np.concatenate([np.asarray(out), prior * (v - x0)])

        lam = 1e-3
        r = residuals(x)
        cost = float(r @ r)
        steps = np.concatenate([np.full(3, 1e-3), np.full(3, 1e-7), [1e-4], np.full(2, 1e-7), np.full(2, 1e-7)])
        for _ in range(iterations):
            J = np.empty((r.size, x.size))
            for i in range(x.size):
                dx = np.zeros_like(x)
                dx[i] = steps[i]
                J[:, i] = (residuals(x + dx) - r) / steps[i]
            A = J.T @ J
            g = J.T @ r
            improved = False
            for _ in range(10):
                delta = np.linalg.solve(A + lam * np.diag(np.diag(A) + 1e-12), -g)
                xn = x + delta
                rn = residuals(xn)
                cn = float(rn @ rn)
                if cn < cost:
                    x, r, cost, lam, improved = xn, rn, cn, max(lam / 10, 1e-9), True
                    break
                lam *= 10
            if not improved or float(np.linalg.norm(delta)) < 1e-9:
                break
        model = initial.with_params(tuple(x[:3]), x[3:])           # type: ignore[arg-type]
        d = [GalvoModel.line_distance(model.beam(ax, ay), p) for (ax, ay), p in points]
        return model, float(math.sqrt(sum(v * v for v in d) / len(d)))
