"""Physical two-mirror galvo model in mirror commands (GalvoModel) — control team, control node only.

20-concept.v8.md §11 common/galvo_model.py, ADR-VLT-012, F-VLT-5/6/13, NF-VLT-32 (D-38, v8).

Unit (v8): a mirror command is a fraction of the DAC full scale per axis, −1 … 1, the unit of the
Target and of the laser team's `SET x y`. The galvo node maps it linearly to DAC codes; the model
lives only on the control node.

Geometry. The galvo frame has its origin on the axis of the second (y) mirror; its rows (x, y, z)
are given by the rotation `R` (cube → galvo), z pointing into the scene. The first (x) mirror sits
`spacing` mm before the second one along the beam. For optical angles (θx, θy) the outgoing beam is

    x = (spacing + sqrt(y² + z²)) · tan θx,   y = z · tan θy          (standard XY-scanner model)

Command → optical angle per axis: θ = scale · c + offset (scale carries the sign, i.e. the
orientation, and the full-scale angle; both are measured by the scan, v8). The mirror spacing is a
setup value from the laser team (`galvo_mirror_spacing_mm`), fixed in the fit.

`initial()` gives a starting model without any hand-measured pose: with small angles the galvo is a
pinhole camera in reverse (command ≈ affine in (gx/gz, gy/gz)), so a DLT on ≥ 6 (command, spot)
pairs on ≥ 2 planes yields origin, rotation, scale and offset. `fit()` refines all of them
(Levenberg-damped Gauss–Newton). NumPy only.
"""

from __future__ import annotations

import math
from typing import NamedTuple

import numpy as np

from common.types import Mm, Vec3

# Reference installation (§11.5) and [estimated] full scale — for simulations and tests only;
# the control node gets its model from the scan (v8).
NOMINAL_ORIGIN: Vec3 = (-1600.0, -1600.0, 2000.0)
NOMINAL_AIM: Vec3 = (200.0, 200.0, 200.0)
NOMINAL_FULL_SCALE_RAD = math.radians(8.9)

Point = tuple[tuple[float, float], Vec3]          # (mirror command, measured spot)


class Ray(NamedTuple):
    origin: Vec3
    direction: Vec3            # unit vector, cube coordinates


def _rodrigues(r: np.ndarray) -> np.ndarray:
    th = float(np.linalg.norm(r))
    if th < 1e-15:
        return np.eye(3)
    k = r / th
    kx = np.array([[0, -k[2], k[1]], [k[2], 0, -k[0]], [-k[1], k[0], 0]])
    return np.eye(3) + math.sin(th) * kx + (1 - math.cos(th)) * kx @ kx


def look_at(origin: Vec3, aim: Vec3) -> np.ndarray:
    """Rows = galvo x, y, z axes in cube coordinates; z towards `aim`, x horizontal."""
    z = np.asarray(aim, float) - np.asarray(origin, float)
    z /= np.linalg.norm(z)
    x = np.cross(np.array([0.0, 0.0, 1.0]), z)
    x /= np.linalg.norm(x)
    return np.vstack([x, np.cross(z, x), z])


class GalvoModel:
    def __init__(self, origin: Vec3, R: np.ndarray, scale: tuple[float, float], offset: tuple[float, float],
                 spacing_mm: Mm, cube_size: Vec3) -> None:
        self.origin: Vec3 = tuple(float(c) for c in origin)          # type: ignore[assignment]
        self.R = np.asarray(R, float).reshape(3, 3)
        self.scale = (float(scale[0]), float(scale[1]))
        self.offset = (float(offset[0]), float(offset[1]))
        self.spacing = float(spacing_mm)
        self.cube_size: Vec3 = tuple(float(c) for c in cube_size)    # type: ignore[assignment]
        self.envelope: tuple[float, float, float, float] = self._envelope()

    @classmethod
    def nominal(cls, cube_size: Vec3, spacing_mm: Mm = 10.0, origin: Vec3 = NOMINAL_ORIGIN,
                aim: Vec3 = NOMINAL_AIM, signs: tuple[int, int] = (1, 1)) -> "GalvoModel":
        """The reference installation with the estimated full scale (simulations and tests)."""
        s = NOMINAL_FULL_SCALE_RAD
        return cls(origin, look_at(origin, aim), (signs[0] * s, signs[1] * s), (0.0, 0.0), spacing_mm, cube_size)

    def to_dict(self) -> dict:
        """Parameters for the `galvo_calibration` file (§10)."""
        return {"origin_mm": list(self.origin), "rotation": [list(map(float, r)) for r in self.R],
                "scale_rad": list(self.scale), "offset_rad": list(self.offset), "mirror_spacing_mm": self.spacing,
                "cube_size_mm": list(self.cube_size), "envelope": list(self.envelope)}

    @classmethod
    def from_dict(cls, d: dict) -> "GalvoModel":
        """Inverse of to_dict; ValueError on a malformed or non-physical entry."""
        try:
            R = np.asarray(d["rotation"], float).reshape(3, 3)
            m = cls(tuple(d["origin_mm"]), R, tuple(d["scale_rad"]), tuple(d["offset_rad"]),   # type: ignore[arg-type]
                    float(d["mirror_spacing_mm"]), tuple(d["cube_size_mm"]))                  # type: ignore[arg-type]
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError(f"galvo model: {exc}") from None
        values = [*m.origin, *m.R.ravel(), *m.scale, *m.offset, m.spacing]
        if not all(math.isfinite(v) for v in values) or not np.allclose(m.R @ m.R.T, np.eye(3), atol=1e-6) \
                or abs(m.scale[0]) < 1e-6 or abs(m.scale[1]) < 1e-6:
            raise ValueError("galvo model: non-physical parameters")
        return m

    @property
    def params(self) -> np.ndarray:
        """origin (3), scale (2), offset (2) — the fitted values besides the rotation."""
        return np.array([*self.origin, *self.scale, *self.offset])

    def _perturbed(self, v: np.ndarray) -> "GalvoModel":
        """v = origin (3), rotation correction (3), scale (2), offset (2)."""
        return GalvoModel(tuple(v[0:3]), _rodrigues(v[3:6]) @ self.R, tuple(v[6:8]), tuple(v[8:10]),   # type: ignore[arg-type]
                          self.spacing, self.cube_size)

    # -- geometry ---------------------------------------------------------------------------
    def _unclipped(self, p: Vec3) -> tuple[float, float]:
        g = self.R @ (np.asarray(p, float) - np.asarray(self.origin, float))
        tx = math.atan2(g[0], self.spacing + math.hypot(g[1], g[2]))
        ty = math.atan2(g[1], g[2])
        return (tx - self.offset[0]) / self.scale[0], (ty - self.offset[1]) / self.scale[1]

    def _envelope(self) -> tuple[float, float, float, float]:
        sx, sy, sz = self.cube_size
        a = np.array([self._unclipped((x, y, z)) for x in (0.0, sx) for y in (0.0, sy) for z in (0.0, sz)])
        return float(a[:, 0].min()), float(a[:, 0].max()), float(a[:, 1].min()), float(a[:, 1].max())

    def command(self, p: Vec3, clip: bool = True) -> tuple[float, float]:
        """Mirror command that puts the beam through cube point p, clipped to the cube's envelope."""
        cx, cy = self._unclipped(p)
        if not clip:
            return cx, cy
        x0, x1, y0, y1 = self.envelope
        return min(max(cx, x0), x1), min(max(cy, y0), y1)

    def beam(self, cx: float, cy: float) -> Ray:
        """The outgoing beam line for a mirror command, in cube coordinates."""
        tx = self.scale[0] * cx + self.offset[0]
        ty = self.scale[1] * cy + self.offset[1]
        start_g = np.array([self.spacing * math.tan(tx), 0.0, 0.0])
        dir_g = np.array([math.tan(tx) / math.cos(ty), math.tan(ty), 1.0])
        dir_g /= np.linalg.norm(dir_g)
        start = self.R.T @ start_g + np.asarray(self.origin, float)
        d = self.R.T @ dir_g
        return Ray(tuple(float(c) for c in start), tuple(float(c) for c in d))   # type: ignore[arg-type]

    @staticmethod
    def line_distance(ray: Ray, p: Vec3) -> Mm:
        w = np.asarray(p, float) - np.asarray(ray.origin, float)
        d = np.asarray(ray.direction, float)
        return float(np.linalg.norm(w - (w @ d) * d))

    def rms(self, points: list[Point]) -> Mm:
        d = [self.line_distance(self.beam(*c), p) for c, p in points]
        return float(math.sqrt(sum(v * v for v in d) / len(d)))

    # -- initialization (DLT) ---------------------------------------------------------------
    @staticmethod
    def initial(points: list[Point], spacing_mm: Mm, cube_size: Vec3) -> "GalvoModel":
        """Starting model from ≥ 6 (command, spot) pairs on ≥ 2 planes, no prior knowledge."""
        if len(points) < 6:
            raise ValueError("galvo initialization needs at least 6 points")
        X = np.array([p for _, p in points], float)
        c = np.array([cmd for cmd, _ in points], float)
        mX, sX = X.mean(axis=0), X.std() or 1.0                      # normalization (Hartley)
        mc, sc = c.mean(axis=0), c.std() or 1.0
        Xn, cn = (X - mX) / sX, (c - mc) / sc
        A = []
        for (u, v), (x, y, z) in zip(cn, Xn):
            A.append([x, y, z, 1, 0, 0, 0, 0, -u * x, -u * y, -u * z, -u])
            A.append([0, 0, 0, 0, x, y, z, 1, -v * x, -v * y, -v * z, -v])
        _, sv, vt = np.linalg.svd(np.asarray(A))
        if sv[-2] < 1e-9 * sv[0]:
            raise ValueError("galvo initialization: points are degenerate (need ≥ 2 planes)")
        Pn = vt[-1].reshape(3, 4)
        Tc = np.array([[1 / sc, 0, -mc[0] / sc], [0, 1 / sc, -mc[1] / sc], [0, 0, 1]])
        TX = np.diag([1 / sX, 1 / sX, 1 / sX, 1.0])
        TX[:3, 3] = -mX / sX
        P = np.linalg.inv(Tc) @ Pn @ TX                               # command ~ P · [X; 1]
        M = P[:, :3]
        C = -np.linalg.solve(M, P[:, 3])                              # centre of projection = galvo origin
        # RQ decomposition M = K R
        Rq, Kq = np.linalg.qr(np.flipud(M).T)
        K = np.flipud(np.fliplr(Kq.T))
        Rm = np.flipud(Rq.T)
        D = np.diag(np.sign(np.diag(K)))
        K, Rm = K @ D, D @ Rm
        if np.linalg.det(Rm) < 0:
            Rm = -Rm
        K = K / K[2, 2]
        # points must lie in front (+z): otherwise flip x and z (a 180° turn about y)
        if np.median((Rm @ (X - C).T)[2]) < 0:
            Rm = np.diag([-1.0, 1.0, -1.0]) @ Rm
            K = K @ np.diag([-1.0, 1.0, -1.0])
            K = K / K[2, 2]
        fx, fy = K[0, 0], K[1, 1]
        scale = (1.0 / fx, 1.0 / fy)
        offset = (-K[0, 2] / fx, -K[1, 2] / fy)
        return GalvoModel(tuple(C), Rm, scale, offset, spacing_mm, cube_size)   # type: ignore[arg-type]

    # -- fit --------------------------------------------------------------------------------
    @staticmethod
    def fit(points: list[Point], initial: "GalvoModel", iterations: int = 50) -> tuple["GalvoModel", Mm]:
        """Refine origin, rotation, scale and offset (spacing fixed) to the (command, spot) pairs;
        residual per point = distance of the spot from the beam line. Returns model and RMS (mm)."""
        if len(points) < 6:
            raise ValueError("galvo fit needs at least 6 points")
        x = np.concatenate([np.asarray(initial.origin, float), np.zeros(3),
                            np.asarray(initial.scale), np.asarray(initial.offset)])
        x0 = x.copy()
        prior = np.full(x.size, 1e-6)                 # conditioning only (rotation vs. offset)
        steps = np.concatenate([np.full(3, 1e-3), np.full(3, 1e-7), np.full(4, 1e-8)])

        def residuals(v: np.ndarray) -> np.ndarray:
            m = initial._perturbed(v)
            out = []
            for cmd, p in points:
                r = m.beam(*cmd)
                w = np.asarray(p, float) - np.asarray(r.origin, float)
                d = np.asarray(r.direction, float)
                out.extend(w - (w @ d) * d)
            return np.concatenate([np.asarray(out), prior * (v - x0)])

        lam = 1e-3
        r = residuals(x)
        cost = float(r @ r)
        for _ in range(iterations):
            J = np.empty((r.size, x.size))
            for i in range(x.size):
                dx = np.zeros_like(x)
                dx[i] = steps[i]
                J[:, i] = (residuals(x + dx) - r) / steps[i]
            A, g = J.T @ J, J.T @ r
            improved = False
            for _ in range(12):
                delta = np.linalg.solve(A + lam * np.diag(np.diag(A) + 1e-12), -g)
                rn = residuals(x + delta)
                cn = float(rn @ rn)
                if cn < cost:
                    x, r, cost, lam, improved = x + delta, rn, cn, max(lam / 10, 1e-12), True
                    break
                lam *= 10
            if not improved or float(np.linalg.norm(delta)) < 1e-10:
                break
        model = initial._perturbed(x)
        return model, model.rms(points)
