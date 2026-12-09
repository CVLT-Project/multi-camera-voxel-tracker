"""Triangulator (F-VLT-3, F-VLT-27, D-37) and Predictor (F-VLT-4, ADR-VLT-011)."""

from __future__ import annotations

import math
import unittest
from itertools import combinations

from common.camera_model import CameraModel
from common.geometry import CubeGeometry
from control.predictor import Predictor
from control.triangulator import Fix, Triangulator
from tests.control.helpers import MS, T0, Cam, setup_and_cals

POINTS = [(200.0, 200.0, 150.0), (80.0, 120.0, 60.0), (320.0, 300.0, 250.0), (150.0, 330.0, 330.0), (300.0, 90.0, 40.0)]


class TriangulatorTest(unittest.TestCase):
    def setUp(self) -> None:
        self.setup, cals = setup_and_cals()
        self.cams = {cid: Cam(cal, self.setup.revision) for cid, cal in cals.items()}
        self.tri = Triangulator({cid: CameraModel(c) for cid, c in cals.items()}, CubeGeometry((400, 400, 400)), 10.0)

    def _obs(self, p, cids=(0, 1, 2), t=T0):
        return {cid: self.cams[cid].obs(t, p) for cid in cids}

    def test_static_three_and_pairs(self) -> None:
        for p in POINTS:
            for cids in [(0, 1, 2), *combinations((0, 1, 2), 2)]:
                fix = self.tri.fuse(self._obs(p, cids), (0.0, 0.0, 0.0))
                self.assertIsNotNone(fix, (p, cids))
                self.assertLessEqual(math.dist(fix.position, p), 0.5, (p, cids))
                self.assertEqual(fix.cameras, frozenset(cids))

    def test_motion_compensation(self) -> None:
        v = (500.0, 0.0, 0.0)                                   # mm/s
        p_fuse = (200.0, 200.0, 150.0)
        usable = {}
        for cid, dt_ms in ((0, 8), (1, 4), (2, 0)):             # samples 8 and 4 ms before t_fuse
            t = T0 - dt_ms * MS
            p_then = (p_fuse[0] - v[0] * dt_ms / 1000.0, p_fuse[1], p_fuse[2])
            usable[cid] = self.cams[cid].obs(t, p_then)
        fix = self.tri.fuse(usable, v)
        self.assertEqual(fix.t_fuse, T0)
        self.assertLessEqual(math.dist(fix.position, p_fuse), 0.5)
        uncompensated = Triangulator(self.tri.cameras, self.tri.cube, 50.0).fuse(usable, (0.0, 0.0, 0.0))
        self.assertGreater(math.dist(uncompensated.position, p_fuse), 1.0)

    def test_false_ball_outvoted(self) -> None:
        p = POINTS[0]
        usable = self._obs(p)
        good = usable[1].ball
        usable[1] = self.cams[1].obs(T0, ball_px=(good.u + 30.0, good.v))
        fix = self.tri.fuse(usable, (0.0, 0.0, 0.0))
        self.assertEqual(fix.excluded, frozenset({1}))
        self.assertEqual(fix.cameras, frozenset({0, 2}))
        self.assertLessEqual(math.dist(fix.position, p), 1.0)

    def test_no_fix_cases(self) -> None:
        p = POINTS[0]
        self.assertIsNone(self.tri.fuse(self._obs(p, (0,)), (0.0, 0.0, 0.0)))
        pair = self._obs(p, (0, 1))
        b = pair[1].ball
        pair[1] = self.cams[1].obs(T0, ball_px=(b.u, b.v + 30.0))   # across the epipolar line of this pair
        self.assertIsNone(self.tri.fuse(pair, (0.0, 0.0, 0.0)))
        three = self._obs(p)
        for cid, du in ((0, 40.0), (1, -40.0), (2, 25.0)):
            b = three[cid].ball
            three[cid] = self.cams[cid].obs(T0, ball_px=(b.u + du, b.v + du))
        self.assertIsNone(self.tri.fuse(three, (0.0, 0.0, 0.0)))
        self.assertIsNone(self.tri.fuse(self._obs((200.0, 200.0, 450.0)), (0.0, 0.0, 0.0)))   # above the cube


class PredictorTest(unittest.TestCase):
    @staticmethod
    def _fix(t_ns: int, p) -> Fix:
        return Fix(tuple(p), t_ns, frozenset({0, 1}), 0.0, frozenset())

    def test_constant_acceleration_exact(self) -> None:
        p0, v0, a = (100.0, 200.0, 150.0), (300.0, -200.0, 50.0), (-800.0, 600.0, -100.0)

        def truth(t_s):
            return tuple(p + v * t_s + 0.5 * ac * t_s * t_s for p, v, ac in zip(p0, v0, a))

        pred = Predictor()
        for i in range(60):                                      # 0.6 s at 100 Hz
            pred.update(self._fix(T0 + i * 10 * MS, truth(i * 0.01)))
        t_last = 0.59
        k = pred.predict(T0 + int((t_last + 0.045) * 1e9))
        self.assertLessEqual(math.dist(k.p, truth(t_last + 0.045)), 0.2)
        self.assertLessEqual(math.dist(k.a, a), 20.0)

    def test_none_before_two_updates_and_reset(self) -> None:
        pred = Predictor(ball_loss_grace_ms=1000.0)
        self.assertIsNone(pred.predict(T0))
        self.assertEqual(pred.velocity(), (0.0, 0.0, 0.0))
        pred.update(self._fix(T0, (0, 0, 0)))
        self.assertIsNone(pred.predict(T0))
        pred.update(self._fix(T0 + 10 * MS, (1, 0, 0)))
        self.assertIsNotNone(pred.predict(T0 + 20 * MS))
        pred.update(self._fix(T0 + 1_100 * MS, (5, 0, 0)))       # gap > 1 s → reset, this is update 1
        self.assertIsNone(pred.predict(T0 + 1_110 * MS))
        pred.update(self._fix(T0 + 1_110 * MS, (5, 0, 0)))
        pred.reset()
        self.assertIsNone(pred.predict(T0 + 1_120 * MS))


if __name__ == "__main__":
    unittest.main()
