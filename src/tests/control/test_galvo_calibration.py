"""GalvoCalibration (v8, D-45/D-46): search, response, steering, fit, arming check — closed loop.

A small loop stands in for the chain: the command returned in a slot is placed `placement_lead_ms`
later; the physical galvo (`truth`) puts the spot on the first surface (LaserRig.beam_spot); frames
are exposed every 12.5 ms and reach the step 15 ms later with σ 0.3 mm noise; the cameras see a
spot inside the cube (± 50 mm), not one on the ball.
"""

from __future__ import annotations

import math
import random
import unittest

import numpy as np

from common.galvo_model import GalvoModel, look_at
from common.geometry import CubeGeometry
from control.galvo_calibration import (CHECK_POINTS, ScanPhase, GalvoCalibration, spiral)
from sim.laser_rig import LaserRig
from tests.control.helpers import MS, T0, control_config

CUBE = (400.0, 400.0, 400.0)
SLOT_NS = 10 * MS
FRAME_NS = 12_500_000
LATENCY_NS = 15 * MS


class _Still:
    def __init__(self, ball):
        self._ball = ball

    def ball(self, t):
        return self._ball


def truth_galvo(aim=(215.0, 180.0, 190.0), signs=(1, -1), offset=(0.002, -0.003)) -> GalvoModel:
    origin = (-1585.0, -1620.0, 2010.0)
    s = math.radians(8.9)
    return GalvoModel(origin, look_at(origin, aim), (signs[0] * s * 1.03, signs[1] * s * 0.97), offset, 10.0, CUBE)


class Loop:
    def __init__(self, truth: GalvoModel, ball=None, covered: bool = False, seed: int = 1,
                 visible_mm: float = 50.0) -> None:
        self.visible_mm = visible_mm
        self.cfg = control_config()
        self.truth, self.ball, self.covered = truth, ball, covered
        self.rig = LaserRig(None, _Still(ball), CUBE, self.cfg.get("ball_radius_mm"), truth=truth)
        self.cube = CubeGeometry(CUBE)
        self.rng = random.Random(seed)
        self.lead = int(self.cfg.get("placement_lead_ms") * MS)
        self.placed: list[tuple[int, tuple[float, float]]] = []
        self.frames: list[tuple[int, tuple[float, float, float] | None]] = []
        self.spots_on_ball = 0

    def _command_at(self, t: int):
        c = None
        for tp, cmd in self.placed:
            if tp <= t:
                c = cmd
        return c

    def run(self, cal: GalvoCalibration, t0: int, max_s: float = 70.0):
        t, next_frame = t0, t0
        cmd, out, searching_seen = None, None, False
        while t - t0 < int(max_s * 1e9):
            while next_frame <= t - LATENCY_NS:                          # frames that have arrived
                c = self._command_at(next_frame)
                spot = None
                if c is not None and not self.covered:
                    s = self.rig.beam_spot(c, next_frame)
                    if s is not None and s.normal is None and self.cube.outside_distance(s.position) <= self.visible_mm:
                        spot = tuple(v + self.rng.gauss(0, 0.3) for v in s.position)
                    elif s is not None and s.normal is not None:
                        self.spots_on_ball += 1
                self.frames.append((next_frame, spot))
                next_frame += FRAME_NS
            te, spot = self.frames[-1] if self.frames else (None, None)
            searching_seen |= cal.searching()
            cmd, out = cal.step(t, spot, 3 if spot is not None else 0, te if spot is not None else None,
                                self.ball, True)
            if out is not None:
                return out, t - t0
            if cmd is not None and (not self.placed or self.placed[-1][1] != cmd):
                self.placed.append((t + self.lead, cmd))
            t += SLOT_NS
        raise AssertionError("no outcome")


def aim_error(model: GalvoModel, truth: GalvoModel, p) -> float:
    return GalvoModel.line_distance(truth.beam(*model.command(p)), p)


class SpiralTest(unittest.TestCase):
    def test_search_points_taken_one_at_a_time(self) -> None:
        """start_scan builds no point list (12 ms on the control Pi made a target expire, galvo_timeout):
        the points come one at a time, the same as the first n spiral points inside the limits."""
        cal = GalvoCalibration(control_config(), CubeGeometry(CUBE), None)
        cal.start_scan(1)
        got = [cal._cmd]                                                     # noqa: SLF001
        while True:
            cal._spiral_i += 1                                               # noqa: SLF001
            c = cal._next_spiral_point() if cal._spiral_i < cal._spiral_n else None   # noqa: SLF001
            if c is None:
                break
            got.append(c)
        c0, step = cal._c0, cal._step                                        # noqa: SLF001
        want = [c for c in ((c0[0] + i * step, c0[1] + j * step) for i, j in spiral(4 * cal._spiral_n))
                if cal._inside_limits(c)][:cal._spiral_n]                    # noqa: SLF001
        self.assertEqual(got, want)

    def test_square_spiral(self) -> None:
        s = spiral(25)
        self.assertEqual(s[:9], [(0, 0), (1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1), (0, -1), (1, -1)])
        self.assertEqual(len(set(s)), 25)
        self.assertTrue(all(max(abs(x), abs(y)) <= 2 for x, y in s))


class GalvoScanTest(unittest.TestCase):
    def setUp(self) -> None:
        self.cfg = control_config()
        self.cube = CubeGeometry(CUBE)

    def check_model(self, model: GalvoModel, truth: GalvoModel) -> None:
        rng = random.Random(5)
        pts = [(rng.uniform(20, 380), rng.uniform(20, 380), rng.uniform(20, 380)) for _ in range(50)]
        errs = [aim_error(model, truth, p) for p in pts]
        self.assertLess(max(errs), 2.0, max(errs))

    def test_scan_without_prior_model(self) -> None:
        """F-VLT-13: no calibration, unknown orientation (y mirrored): the scan finds and fits the galvo."""
        truth = truth_galvo()
        cal = GalvoCalibration(self.cfg, self.cube, None)
        cal.start_scan(T0)
        out, dur = Loop(truth).run(cal, T0)
        self.assertTrue(out.ok, out)
        self.assertLessEqual(out.residual_mm, 3.0)
        self.assertLess(dur, 60e9)
        self.check_model(out.model, truth)
        print(f"\n  scan without prior: {dur / 1e9:.1f} s, {len(cal.points)} measurements, "
              f"{len(cal.reached)} targets, rms {out.residual_mm:.2f} mm")

    def test_search_finds_a_galvo_aimed_off_the_cube(self) -> None:
        """The mirror centre points beside the cube (56 mm, not seen): the spiral finds the spot and the
        model is fitted; with the reference geometry such a galvo puts part of the cube beyond
        galvo_limits, so the scan fails on the envelope check (F-VLT-9), not on the search."""
        truth = truth_galvo(aim=(-30.0, -30.0, 0.0))
        cal = GalvoCalibration(self.cfg, self.cube, None)
        cal.start_scan(T0)
        out, dur = Loop(truth, visible_mm=0.0).run(cal, T0)
        self.assertGreater(cal._spiral_i, 0)                                 # noqa: SLF001 — it had to search
        self.assertEqual((out.ok, out.reason), (False, "envelope_outside_limits"))
        self.assertIsNotNone(out.model)
        self.assertLess(out.residual_mm, 3.0)

    def test_covered_galvo_fails_after_search_limit(self) -> None:
        cal = GalvoCalibration(self.cfg, self.cube, None)
        cal.start_scan(T0)
        out, dur = Loop(truth_galvo(), covered=True).run(cal, T0)
        self.assertFalse(out.ok)
        self.assertEqual(out.reason, "search_timeout")
        limit = self.cfg.get("galvo_search_max_s") * 1e9
        self.assertGreaterEqual(dur, limit)
        self.assertLessEqual(dur, limit + 100 * MS)                       # F-VLT-42 exception bound
        self.assertFalse(cal.searching())

    def test_stored_model_needs_no_search(self) -> None:
        truth = truth_galvo()
        cal = GalvoCalibration(self.cfg, self.cube, None)
        cal.start_scan(T0)
        first, _ = Loop(truth).run(cal, T0)
        cal2 = GalvoCalibration(self.cfg, self.cube, first.model)
        cal2.start_scan(T0)
        out, dur = Loop(truth, seed=2).run(cal2, T0)
        self.assertTrue(out.ok)
        self.assertEqual(cal2._spiral_i, 0)                                # noqa: SLF001 — found at the start

    def test_ball_in_the_cube(self) -> None:
        """A ball hangs in the cube: targets behind it are skipped, no spot on the ball is used."""
        truth = truth_galvo()
        ball = (200.0, 200.0, 150.0)
        cal = GalvoCalibration(self.cfg, self.cube, None)
        cal.start_scan(T0)
        out, _ = Loop(truth, ball=ball).run(cal, T0)
        self.assertTrue(out.ok, out)
        r = self.cfg.get("ball_radius_mm")
        self.assertTrue(all(math.dist(p, ball) > r + 10 for _, p in cal.points))
        self.check_model(out.model, truth)

    def test_abort(self) -> None:
        cal = GalvoCalibration(self.cfg, self.cube, None)
        cal.start_scan(T0)
        cal.abort()
        self.assertEqual(cal.phase, ScanPhase.IDLE)
        self.assertEqual(cal.step(T0, None, 0, None, None, True), (None, None))


class ArmingCheckTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.cfg = control_config()
        cls.cube = CubeGeometry(CUBE)
        cls.truth = truth_galvo()
        cal = GalvoCalibration(cls.cfg, cls.cube, None)
        cal.start_scan(T0)
        out, _ = Loop(cls.truth).run(cal, T0)
        assert out.ok
        cls.model = out.model

    def test_check_passes(self) -> None:
        cal = GalvoCalibration(self.cfg, self.cube, self.model)
        cal.start_check(T0, None)
        out, dur = Loop(self.truth).run(cal, T0, max_s=2)
        self.assertTrue(out.ok, out)
        self.assertLessEqual(out.residual_mm, 5.0)
        self.assertLessEqual(dur, 1e9)

    def test_moved_galvo_fails_the_check(self) -> None:
        moved = GalvoModel(self.truth.origin, self.truth.R, self.truth.scale,
                           (self.truth.offset[0] + 0.004, self.truth.offset[1]), 10.0, CUBE)   # ≈ 14 mm
        cal = GalvoCalibration(self.cfg, self.cube, self.model)
        cal.start_check(T0, None)
        out, _ = Loop(moved).run(cal, T0, max_s=2)
        self.assertFalse(out.ok)
        self.assertEqual(out.reason, "check_error")
        self.assertGreater(out.check_offsets_mm[0], 5.0)                 # v11: offsets reported

    def test_aiming_measurement_check(self) -> None:  # v11, ADR-VLT-029
        moved = GalvoModel(self.truth.origin, self.truth.R, self.truth.scale,
                           (self.truth.offset[0] + 0.004, self.truth.offset[1]), 10.0, CUBE)   # ≈ 14 mm
        cfg = control_config(profile="test", aiming_measurement=True)
        cal = GalvoCalibration(cfg, self.cube, self.model)
        cal.start_check(T0, None)
        out, _ = Loop(moved).run(cal, T0, max_s=2)
        self.assertTrue(out.ok, out)                                     # offset > 5 mm does not refuse
        self.assertEqual(len(out.check_offsets_mm), 3)
        self.assertTrue(all(o > 5.0 for o in out.check_offsets_mm), out.check_offsets_mm)
        cal = GalvoCalibration(cfg, self.cube, self.model)
        cal.start_check(T0, None)
        out, _ = Loop(self.truth, covered=True).run(cal, T0, max_s=2)
        self.assertEqual((out.ok, out.reason), (False, "check_no_spot"))  # an unmeasured point still fails
        self.assertEqual(out.check_offsets_mm, (None, None, None))

    def test_hidden_point_is_replaced(self) -> None:
        ray = self.model.beam(*self.model.command(CHECK_POINTS[0]))
        o, d = np.asarray(ray.origin), np.asarray(ray.direction)
        p = np.asarray(CHECK_POINTS[0])
        ball = tuple(o + (p - o) @ d * 0.9 * d)                            # on the beam before the point
        cal = GalvoCalibration(self.cfg, self.cube, self.model)
        cal.start_check(T0, ball)
        self.assertNotIn(CHECK_POINTS[0], cal._check_targets)              # noqa: SLF001
        self.assertEqual(len(cal._check_targets), 3)                       # noqa: SLF001
        out, _ = Loop(self.truth, ball=ball).run(cal, T0, max_s=2)
        self.assertTrue(out.ok, out)

    def test_no_spot_fails(self) -> None:
        cal = GalvoCalibration(self.cfg, self.cube, self.model)
        cal.start_check(T0, None)
        out, dur = Loop(self.truth, covered=True).run(cal, T0, max_s=2)
        self.assertEqual((out.ok, out.reason), (False, "check_no_spot"))
        self.assertLessEqual(dur, 260 * MS)


if __name__ == "__main__":
    unittest.main()
