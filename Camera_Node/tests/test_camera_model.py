"""Tests for CameraModel projection, back-projection rays, distortion, and sphere intersection."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

import numpy as np

SRC_DIR = Path(__file__).resolve().parents[1]
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from common.camera_model import CameraModel  # noqa: E402
from sim.scenario import build_lookat_calibration  # noqa: E402


class CameraModelTests(unittest.TestCase):
    def test_project_ray_roundtrip_with_distortion(self) -> None:
        cal = build_lookat_calibration(
            camera_id=0,
            position_mm=(-1440.0, 200.0, 810.0),
            look_at_mm=(200.0, 200.0, 200.0),
            distortion=(-0.09, 0.14, 0.0005, -0.0003, -0.04),
        )
        model = CameraModel(cal)

        pts = [
            (200.0, 200.0, 150.0),
            (50.0, 50.0, 0.0),
            (380.0, 380.0, 380.0),
            (400.0, 200.0, 300.0),
        ]
        for p in pts:
            u, v = model.project(p)
            self.assertTrue(0.0 <= u < 640.0 and 0.0 <= v < 480.0)
            ray = model.ray(u, v)
            self.assertAlmostEqual(float(np.linalg.norm(ray.direction)), 1.0, places=6)

            # Distance from 3D point p to reconstructed ray must be near zero
            vec = np.asarray(p) - np.asarray(ray.origin)
            proj_len = float(np.dot(vec, np.asarray(ray.direction)))
            closest = np.asarray(ray.origin) + proj_len * np.asarray(ray.direction)
            err_mm = float(np.linalg.norm(np.asarray(p) - closest))
            self.assertLess(err_mm, 1e-3)

    def test_near_sphere_hit(self) -> None:
        cal = build_lookat_calibration(0, (-1440.0, 200.0, 810.0), (200.0, 200.0, 200.0))
        model = CameraModel(cal)
        centre = (200.0, 200.0, 150.0)
        u, v = model.project(centre)
        ray = model.ray(u, v)
        hit = model.near_sphere_hit(ray, centre, radius=20.0)
        self.assertIsNotNone(hit)
        assert hit is not None
        dist_to_centre = float(np.linalg.norm(np.asarray(hit) - np.asarray(centre)))
        self.assertAlmostEqual(dist_to_centre, 20.0, places=3)

        miss_ray = model.ray(10.0, 10.0)
        self.assertIsNone(model.near_sphere_hit(miss_ray, centre, radius=20.0))


if __name__ == "__main__":
    unittest.main()
