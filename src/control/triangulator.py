"""Motion-compensated multi-ray triangulation with a reprojection vote (Triangulator).

20-concept.v6.md §11 Triangulator, F-VLT-3, F-VLT-27, D-37.

The ball centre is computed for one instant `t_fuse` (newest ball sample time used). Each
camera's ray is moved by velocity × (t_fuse − t_ball_sample), so samples taken at different
times meet. The point is the least-squares intersection of the rays. A fix is plausible if
every used camera reprojects it within `plausibility_px`; with three cameras one camera may be
outvoted by the other two (the best-agreeing pair wins). With two cameras nothing can outvote:
a disagreement > `plausibility_px` gives no fix (D-37); a false ball moved along the pair's
epipolar line is not detectable with two cameras at all. A point outside the cube is no fix.
"""

from __future__ import annotations

from itertools import combinations
from typing import NamedTuple

import numpy as np

from common.camera_model import CameraModel
from common.geometry import CubeGeometry
from common.messages import Observation
from common.types import Ns, Vec3


class Fix(NamedTuple):
    position: Vec3
    t_fuse: Ns
    cameras: frozenset[int]
    residual_px: float                 # RMS reprojection error of the cameras used
    excluded: frozenset[int]           # outvoted by the reprojection check (F-VLT-27)


def _intersect(origins: np.ndarray, dirs: np.ndarray) -> np.ndarray | None:
    """Least-squares point closest to all lines (origin, unit direction)."""
    eye = np.eye(3)
    a = np.zeros((3, 3))
    b = np.zeros(3)
    for o, d in zip(origins, dirs):
        m = eye - np.outer(d, d)
        a += m
        b += m @ o
    if np.linalg.cond(a) > 1e8:
        return None
    return np.linalg.solve(a, b)


class Triangulator:
    def __init__(self, cameras: dict[int, CameraModel], cube: CubeGeometry, plausibility_px: float) -> None:
        self.cameras = dict(cameras)
        self.cube = cube
        self.plausibility_px = float(plausibility_px)

    def set_camera(self, camera_id: int, model: CameraModel) -> None:
        self.cameras[camera_id] = model

    def _rays(self, usable: dict[int, Observation], velocity: Vec3, t_fuse: Ns):
        v = np.asarray(velocity, dtype=np.float64)
        rays = {}
        for cid, obs in usable.items():
            model = self.cameras[cid]
            ray = model.ray(obs.ball.u, obs.ball.v)
            dt_s = (t_fuse - obs.t_ball_sample_ns) / 1e9
            rays[cid] = (np.asarray(ray.origin) + v * dt_s, np.asarray(ray.direction))
        return rays

    def _errors(self, p: np.ndarray, usable: dict[int, Observation], velocity: Vec3, t_fuse: Ns,
                cams) -> dict[int, float]:
        """Reprojection error per camera of the ball at p (moved back to each sample time)."""
        v = np.asarray(velocity, dtype=np.float64)
        errs = {}
        for cid in cams:
            obs = usable[cid]
            q = p - v * (t_fuse - obs.t_ball_sample_ns) / 1e9
            try:
                u, w = self.cameras[cid].project((float(q[0]), float(q[1]), float(q[2])))
            except ValueError:
                errs[cid] = float("inf")
                continue
            errs[cid] = float(np.hypot(u - obs.ball.u, w - obs.ball.v))
        return errs

    def fuse(self, usable: dict[int, Observation], velocity: Vec3) -> Fix | None:
        seeing = {cid: o for cid, o in usable.items()
                  if o.ball is not None and o.t_ball_sample_ns is not None and cid in self.cameras}
        if len(seeing) < 2:
            return None
        t_fuse = max(o.t_ball_sample_ns for o in seeing.values())
        rays = self._rays(seeing, velocity, t_fuse)

        def solve(cams):
            p = _intersect(np.array([rays[c][0] for c in cams]), np.array([rays[c][1] for c in cams]))
            if p is None:
                return None, None
            return p, self._errors(p, seeing, velocity, t_fuse, cams)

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
                oe = self._errors(pp, seeing, velocity, t_fuse, (out,))[out]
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
        pos: Vec3 = (float(p[0]), float(p[1]), float(p[2]))
        if not self.cube.contains(pos):
            return None
        residual = float(np.sqrt(np.mean([e * e for e in errs.values()])))
        return Fix(pos, t_fuse, frozenset(cams), residual, excluded)
