"""PlainCamera and the plain-float _intersect against CameraModel (OpenCV) and NumPy (Pi timing, 2026-12-15)."""

from __future__ import annotations

import math
import unittest

import numpy as np

from common.camera_model import CameraModel
from control.plain_camera import ModelCamera, PlainCamera, PlainCameras, plain_camera
from control.triangulator import _intersect
from tests.control.helpers import setup_and_cals


def numpy_intersect(rays):
    """The former NumPy implementation (reference)."""
    a, b = np.zeros((3, 3)), np.zeros(3)
    for o, d in rays:
        m = np.eye(3) - np.outer(d, d)
        a += m
        b += m @ np.asarray(o)
    if np.linalg.cond(a) > 1e8:
        return None
    return np.linalg.solve(a, b)


class PlainCameraTest(unittest.TestCase):
    def setUp(self) -> None:
        _, cals = setup_and_cals()
        self.models = {cid: CameraModel(c) for cid, c in cals.items()}

    def test_ray_matches_camera_model_over_the_image(self) -> None:
        for cid, m in self.models.items():
            pc = plain_camera(m)
            self.assertIsInstance(pc, PlainCamera)
            for u in range(0, 640, 23):
                for v in range(0, 480, 19):
                    ref = m.ray(float(u), float(v))
                    o, d = pc.ray(float(u), float(v))
                    self.assertEqual(o, ref.origin)
                    for a, b in zip(d, ref.direction):
                        self.assertAlmostEqual(a, b, delta=1e-12, msg=(cid, u, v))

    def test_project_matches_camera_model(self) -> None:
        for cid, m in self.models.items():
            pc = plain_camera(m)
            for x in range(0, 401, 50):
                for y in range(0, 401, 50):
                    for z in range(0, 401, 50):
                        p = (float(x), float(y), float(z))
                        try:
                            ref = m.project(p)
                        except ValueError:
                            self.assertIsNone(pc.project(p))
                            continue
                        uv = pc.project(p)
                        self.assertAlmostEqual(uv[0], ref[0], delta=1e-7, msg=(cid, p))
                        self.assertAlmostEqual(uv[1], ref[1], delta=1e-7, msg=(cid, p))

    def test_behind_camera_is_none(self) -> None:
        m = next(iter(self.models.values()))
        o, d = plain_camera(m).ray(320.0, 240.0)
        behind = tuple(o[i] - 100.0 * d[i] for i in range(3))
        self.assertIsNone(plain_camera(m).project(behind))
        with self.assertRaises(ValueError):
            m.project(behind)

    def test_skewed_k_uses_the_camera_model(self) -> None:
        m = next(iter(self.models.values()))
        m.K = m.K.copy()
        m.K[0, 1] = 0.5
        pc = plain_camera(m)
        self.assertIsInstance(pc, ModelCamera)
        self.assertEqual(pc.ray(100.0, 200.0), tuple(m.ray(100.0, 200.0)))


    def test_cache_follows_the_shared_models(self) -> None:
        models = dict(self.models)
        cache = PlainCameras(models)
        first = cache.get(0)
        self.assertIs(cache.get(0), first)
        models[0] = CameraModel(models[0].calibration)            # a new calibration replaces the model
        self.assertIsNot(cache.get(0), first)
        self.assertIs(cache.get(0).model, models[0])
        self.assertIsNone(cache.get(7))


class IntersectTest(unittest.TestCase):
    def test_matches_numpy(self) -> None:
        rng = np.random.default_rng(7)
        for _ in range(500):
            n = int(rng.integers(2, 4))
            rays = []
            for _ in range(n):
                o = tuple(float(x) for x in rng.uniform(-500, 900, 3))
                d = rng.normal(size=3)
                d /= np.linalg.norm(d)
                rays.append((o, tuple(float(x) for x in d)))
            ref, got = numpy_intersect(rays), _intersect(rays)
            if ref is None:
                self.assertIsNone(got)
                continue
            self.assertIsNotNone(got)
            for a, b in zip(got, ref):
                self.assertAlmostEqual(a, float(b), delta=1e-6 * max(1.0, abs(float(b))))

    def test_parallel_rays_give_none(self) -> None:
        d = (0.0, 0.6, 0.8)
        self.assertIsNone(_intersect([((0.0, 0.0, 0.0), d), ((10.0, 0.0, 0.0), d)]))
        self.assertIsNone(numpy_intersect([((0.0, 0.0, 0.0), d), ((10.0, 0.0, 0.0), d)]))
        e = (math.sin(1e-5), 0.6 * math.cos(1e-5), 0.8 * math.cos(1e-5))
        self.assertIsNone(_intersect([((0.0, 0.0, 0.0), d), ((10.0, 0.0, 0.0), e)]))


if __name__ == "__main__":
    unittest.main()
