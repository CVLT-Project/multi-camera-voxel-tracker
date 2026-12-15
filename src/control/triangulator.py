"""Motion-compensated multi-ray triangulation with a reprojection vote (Triangulator).

20-concept.v6.md §11 Triangulator, F-VLT-3, F-VLT-27, D-37.

The ball centre is computed for one instant `t_fuse` (newest ball sample time used). Each
camera's ray is moved by velocity × (t_fuse − t_ball_sample), so samples taken at different
times meet. The point is the least-squares intersection of the rays. A fix is plausible if
every used camera reprojects it within `plausibility_px`; with three cameras one camera may be
outvoted by the other two (the best-agreeing pair wins). With two cameras nothing can outvote:
a disagreement > `plausibility_px` gives no fix (D-37); a false ball moved along the pair's
epipolar line is not detectable with two cameras at all. A point outside the cube is no fix.

The per-slot maths runs in plain Python floats (`control.plain_camera`, `_intersect`), not NumPy or
OpenCV: on the Pi the call overhead on 3-vectors made a fix take ~6.9 ms (measured 2026-12-15).
"""

from __future__ import annotations

import math
from itertools import combinations
from typing import NamedTuple

from common.camera_model import CameraModel
from common.geometry import CubeGeometry
from common.messages import Observation
from common.types import Ns, Vec3
from control.plain_camera import ModelCamera, PlainCamera, PlainCameras


class Fix(NamedTuple):
    position: Vec3
    t_fuse: Ns
    cameras: frozenset[int]
    residual_px: float                 # RMS reprojection error of the cameras used
    excluded: frozenset[int]           # outvoted by the reprojection check (F-VLT-27)


COND_LIMIT = 1e8                  # rays (nearly) parallel: no point


def _intersect(rays) -> Vec3 | None:
    """Least-squares point closest to all lines (origin, unit direction): A·p = b with
    A = Σ (I − d dᵀ), b = Σ (I − d dᵀ) o; None when cond₂(A) > COND_LIMIT. Plain floats: on the Pi
    NumPy's per-call overhead on 3×3 matrices was ~1.5 ms a slot (2026-12-15)."""
    a00 = a11 = a22 = float(len(rays))
    a01 = a02 = a12 = 0.0
    b0 = b1 = b2 = 0.0
    for (ox, oy, oz), (dx, dy, dz) in rays:
        a00 -= dx * dx
        a11 -= dy * dy
        a22 -= dz * dz
        a01 -= dx * dy
        a02 -= dx * dz
        a12 -= dy * dz
        do = dx * ox + dy * oy + dz * oz
        b0 += ox - dx * do
        b1 += oy - dy * do
        b2 += oz - dz * do
    # cond₂ of the symmetric positive semi-definite A = largest / smallest eigenvalue (closed form)
    q = (a00 + a11 + a22) / 3.0
    off = a01 * a01 + a02 * a02 + a12 * a12
    p = math.sqrt(((a00 - q) ** 2 + (a11 - q) ** 2 + (a22 - q) ** 2 + 2.0 * off) / 6.0)
    if p == 0.0:
        lo, hi = q, q
    else:
        c00, c11, c22 = (a00 - q) / p, (a11 - q) / p, (a22 - q) / p
        c01, c02, c12 = a01 / p, a02 / p, a12 / p
        r = (c00 * (c11 * c22 - c12 * c12) - c01 * (c01 * c22 - c12 * c02) + c02 * (c01 * c12 - c11 * c02)) / 2.0
        phi = math.acos(max(-1.0, min(1.0, r))) / 3.0
        hi = q + 2.0 * p * math.cos(phi)
        lo = q + 2.0 * p * math.cos(phi + 2.0 * math.pi / 3.0)
    if lo <= 0.0 or hi > COND_LIMIT * lo:
        return None
    m00 = a11 * a22 - a12 * a12                         # adjugate (A symmetric) → Cramer
    m01 = a02 * a12 - a01 * a22
    m02 = a01 * a12 - a02 * a11
    m11 = a00 * a22 - a02 * a02
    m12 = a01 * a02 - a00 * a12
    m22 = a00 * a11 - a01 * a01
    det = a00 * m00 + a01 * m01 + a02 * m02
    return ((m00 * b0 + m01 * b1 + m02 * b2) / det,
            (m01 * b0 + m11 * b1 + m12 * b2) / det,
            (m02 * b0 + m12 * b1 + m22 * b2) / det)


class Triangulator:
    def __init__(self, cameras: dict[int, CameraModel], cube: CubeGeometry, plausibility_px: float) -> None:
        self.cameras = dict(cameras)
        self.cube = cube
        self.plausibility_px = float(plausibility_px)
        self._plain = PlainCameras(self.cameras)

    def set_camera(self, camera_id: int, model: CameraModel) -> None:
        self.cameras[camera_id] = model

    def _camera(self, cid: int) -> PlainCamera | ModelCamera:
        """The plain-float copy of the camera's current model (rebuilt when the model changes)."""
        return self._plain.get(cid)

    def _rays(self, usable: dict[int, Observation], v: Vec3, t_fuse: Ns):
        vx, vy, vz = v
        rays = {}
        for cid, obs in usable.items():
            (ox, oy, oz), d = self._camera(cid).ray(obs.ball.u, obs.ball.v)
            dt_s = (t_fuse - obs.t_ball_sample_ns) / 1e9
            rays[cid] = ((ox + vx * dt_s, oy + vy * dt_s, oz + vz * dt_s), d)
        return rays

    def _errors(self, p: Vec3, usable: dict[int, Observation], v: Vec3, t_fuse: Ns, cams) -> dict[int, float]:
        """Reprojection error per camera of the ball at p (moved back to each sample time)."""
        errs = {}
        for cid in cams:
            obs = usable[cid]
            dt_s = (t_fuse - obs.t_ball_sample_ns) / 1e9
            uv = self._camera(cid).project((p[0] - v[0] * dt_s, p[1] - v[1] * dt_s, p[2] - v[2] * dt_s))
            errs[cid] = math.inf if uv is None else math.hypot(uv[0] - obs.ball.u, uv[1] - obs.ball.v)
        return errs

    def fuse(self, usable: dict[int, Observation], velocity: Vec3) -> Fix | None:
        seeing = {cid: o for cid, o in usable.items()
                  if o.ball is not None and o.t_ball_sample_ns is not None and cid in self.cameras}
        if len(seeing) < 2:
            return None
        t_fuse = max(o.t_ball_sample_ns for o in seeing.values())
        v = (float(velocity[0]), float(velocity[1]), float(velocity[2]))
        rays = self._rays(seeing, v, t_fuse)

        def solve(cams):
            p = _intersect([rays[c] for c in cams])
            if p is None:
                return None, None
            return p, self._errors(p, seeing, v, t_fuse, cams)

        cams = tuple(sorted(seeing))
        p, errs = solve(cams)
        if p is None:
            return None
        excluded: frozenset[int] = frozenset()
        if max(errs.values()) > self.plausibility_px:
            if len(cams) < 3:
                return None
            good = []
            for pair in combinations(cams, 2):
                (out,) = set(cams) - set(pair)
                pp, pe = solve(pair)
                if pp is None or max(pe.values()) > self.plausibility_px:
                    continue
                oe = self._errors(pp, seeing, v, t_fuse, (out,))[out]
                if oe > self.plausibility_px:
                    good.append((max(pe.values()), pp, pe, out))
            if not good:
                return None
            # The pair that agrees best wins. A false ball shifted along the epipolar line of one pair
            # leaves that pair plausible too (two rays always nearly meet there); the true pair agrees
            # far better, so the best-agreeing pair outvotes the odd camera (F-VLT-27).
            _, p, errs, out = min(good, key=lambda g: g[0])
            cams = tuple(c for c in cams if c != out)
            excluded = frozenset({out})
        pos: Vec3 = p
        if not self.cube.contains(pos):
            return None
        residual = math.sqrt(sum(e * e for e in errs.values()) / len(errs))
        return Fix(pos, t_fuse, frozenset(cams), residual, excluded)
