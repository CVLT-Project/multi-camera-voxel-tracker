"""EffectSupervisor: spot, aiming error, hit, alarms, watchdog (F-VLT-6/7/16/26/42)."""

from __future__ import annotations

import math
import unittest

import numpy as np

from common.camera_model import CameraModel, Ray
from common.galvo_model import GalvoModel
from common.geometry import CubeGeometry
from common.messages import GalvoStatus
from common.sim_clock import SimClock
from control.effect_supervisor import FRAME_PERIOD_NS, EffectSupervisor
from control.mode_machine import Mode
from control.triangulator import Fix
from tests.control.helpers import MS, T0, Cam, control_config, setup_and_cals

CUBE = (400.0, 400.0, 400.0)
BALL = (200.0, 200.0, 150.0)


class EffectSupervisorTest(unittest.TestCase):
    def setUp(self) -> None:
        self.cfg = control_config()
        self.r = float(self.cfg.get("ball_radius_mm"))
        self.setup, cals = setup_and_cals(self.cfg)
        self.cams = {cid: Cam(cal, self.setup.revision) for cid, cal in cals.items()}
        self.models = {cid: CameraModel(c) for cid, c in cals.items()}
        self.galvo = GalvoModel.nominal(CUBE)
        self.clock = SimClock(t0=T0)
        self.eff = EffectSupervisor(self.cfg, self.models, self.galvo, CubeGeometry(CUBE), self.clock)

    # -- helpers -----------------------------------------------------------------------------
    def status(self, on: bool, t_change: int) -> GalvoStatus:
        return GalvoStatus(session_id="e" * 32, setup_revision=self.setup.revision, seq=0, applied_target_seq=None,
                           t_applied_ns=self.clock.now(), laser_on=on, laser_off_reason=None if on else "not_armed",
                           kill_switch_pressed=False, t_laser_change_ns=t_change, synced=True, clock_offset_ns=0)

    def spot_on_ball(self, aim=BALL, ball=BALL):
        """The galvo beam aimed at `aim` hits the ball (near side) — the spot and the cameras that see it."""
        o = np.asarray(self.galvo.origin)
        d = np.asarray(aim) - o
        s = CameraModel.near_sphere_hit(Ray(tuple(o), tuple(d / np.linalg.norm(d))), ball, self.r)
        assert s is not None
        n = (np.asarray(s) - np.asarray(ball)) / self.r
        seen = [cid for cid, m in self.models.items() if n @ (np.asarray(m.calibration.t_mm) - np.asarray(s)) > 0]
        return s, seen

    def obs(self, t, ball=BALL, spot=None, cids=(0, 1, 2)):
        out = {}
        for cid in cids:
            sp = None if spot is None else self.models[cid].project(spot)
            out[cid] = self.cams[cid].obs(t, ball_mm=ball, spot_px=sp)
        return out

    def fix(self, t, ball=BALL) -> Fix:
        return Fix(ball, t, frozenset((0, 1, 2)), 0.1, frozenset())

    # -- tests -------------------------------------------------------------------------------
    def test_aiming_error_on_ball_and_hit(self) -> None:
        s, seen = self.spot_on_ball()
        self.assertTrue(seen)
        e = self.eff.evaluate(self.obs(T0, spot=s, cids=seen), self.fix(T0), Mode.TRACKING)
        self.assertIsNotNone(e.spot)
        self.assertLess(e.aiming_error_mm, 1.0)
        self.assertTrue(e.hit)
        aim = (200.0, 212.0, 150.0)                                     # beam aimed 12 mm beside the centre
        s2, seen2 = self.spot_on_ball(aim=aim)
        e2 = self.eff.evaluate(self.obs(T0, spot=s2, cids=seen2), self.fix(T0), Mode.TRACKING)
        expected = CubeGeometry.point_line_distance(BALL, self.galvo.origin, aim)   # perpendicular to the beam
        self.assertGreater(expected, 8.0)
        self.assertAlmostEqual(e2.aiming_error_mm, expected, delta=1.0)

    def test_off_ball_spot_needs_two_cameras(self) -> None:
        floor = (100.0, 300.0, 0.0)
        e = self.eff.evaluate(self.obs(T0, spot=floor, cids=(0, 1)), self.fix(T0), Mode.TRACKING)
        self.assertLess(math.dist(e.spot, floor), 1.0)
        self.assertGreater(e.aiming_error_mm, 50.0)
        self.assertFalse(e.hit)
        e1 = self.eff.evaluate(self.obs(T0, spot=floor, cids=(0,)), self.fix(T0), Mode.TRACKING)
        self.assertIsNone(e1.spot)
        self.assertIsNone(e1.aiming_error_mm)                           # unmeasurable, never 0

    def test_hit_only_within_one_frame_period(self) -> None:
        s, seen = self.spot_on_ball()
        late = self.obs(T0 - FRAME_PERIOD_NS - MS, spot=s, cids=seen)
        self.assertFalse(self.eff.evaluate(late, self.fix(T0), Mode.TRACKING).hit)

    def test_spot_outside_cube_only_while_armed(self) -> None:
        out = (450.0, 200.0, 100.0)                                     # 50 mm outside
        u = self.obs(T0, ball=None, spot=out, cids=(0, 2))
        self.assertEqual(self.eff.evaluate(u, None, Mode.TRACKING).alarm, "spot_outside_cube")
        self.assertIsNone(self.eff.evaluate(u, None, Mode.READY).alarm)
        near = (410.0, 200.0, 100.0)                                    # 10 mm outside: below 20 mm
        self.assertIsNone(self.eff.evaluate(self.obs(T0, ball=None, spot=near, cids=(0, 2)), None, Mode.TRACKING).alarm)

    def test_spot_while_laser_off_window(self) -> None:
        self.eff.laser_state(self.status(False, T0))
        window = 8 * MS + FRAME_PERIOD_NS                               # switch-off delay + one frame period
        half_exposure = 800 * 500                                       # exposure_us 800 → start 0.4 ms earlier
        inside = self.obs(T0 + window + half_exposure, ball=None, spot=(100.0, 300.0, 0.0), cids=(0,))
        self.assertIsNone(self.eff.evaluate(inside, None, Mode.READY).alarm)
        after = self.obs(T0 + window + half_exposure + 1, ball=None, spot=(100.0, 300.0, 0.0), cids=(0,))
        self.assertEqual(self.eff.evaluate(after, None, Mode.READY).alarm, "spot_while_laser_off")

    def test_aiming_error_persistence(self) -> None:
        self.eff.laser_state(self.status(True, T0))
        floor = (100.0, 300.0, 0.0)                                     # far off the ball
        t = T0
        first = None
        for k in range(80):                                            # 10 ms slots
            t = T0 + k * 10 * MS
            self.clock.advance(10 * MS) if k else None
            bad = k % 7 != 3                                           # every 7th slot unmeasurable: no reset
            u = self.obs(t, spot=floor if bad else None, cids=(0, 1))
            e = self.eff.evaluate(u, self.fix(t), Mode.TRACKING)
            if e.alarm == "aiming_error":
                first = k
                break
        self.assertIsNotNone(first)
        self.assertEqual(first * 10 * MS, self.cfg.get("aiming_error_persist_ms") * MS)   # decided at the slot it is due
        # a measured error ≤ 50 mm ends the episode
        eff = EffectSupervisor(self.cfg, self.models, self.galvo, CubeGeometry(CUBE), self.clock)
        eff.laser_state(self.status(True, self.clock.now()))
        s, seen = self.spot_on_ball()
        t0 = self.clock.now()
        for k in range(60):
            self.clock.advance(10 * MS)
            t = t0 + (k + 1) * 10 * MS
            good = k == 30
            u = self.obs(t, spot=s if good else floor, cids=tuple(seen) if good else (0, 1))
            self.assertNotEqual(eff.evaluate(u, self.fix(t), Mode.TRACKING).alarm, "aiming_error")

    def misaimed_until_alarm(self, eff, slots=100):
        """Spot on the floor far off the ball every 10 ms slot; (slot of the T6 alarm, last Effect)."""
        eff.laser_state(self.status(True, self.clock.now()))
        t0, e = self.clock.now(), None
        for k in range(slots):
            if k:
                self.clock.advance(10 * MS)
            t = t0 + k * 10 * MS
            e = eff.evaluate(self.obs(t, spot=(100.0, 300.0, 0.0), cids=(0, 1)), self.fix(t), Mode.TRACKING)
            if e.alarm == "aiming_error":
                return k, e
        return None, e

    def test_aiming_limits_from_the_configuration(self) -> None:  # v11: the v8 keys, not constants
        cfg = control_config(profile="test", aiming_error_persist_ms=300)
        eff = EffectSupervisor(cfg, self.models, self.galvo, CubeGeometry(CUBE), self.clock)
        k, _ = self.misaimed_until_alarm(eff)
        self.assertEqual(k, 30)
        cfg = control_config(profile="test", aiming_error_max_mm=5000.0)
        eff = EffectSupervisor(cfg, self.models, self.galvo, CubeGeometry(CUBE), self.clock)
        self.assertIsNone(self.misaimed_until_alarm(eff, slots=80)[0])
        cfg = control_config(profile="test", effect_watchdog_ms=200)
        eff = EffectSupervisor(cfg, self.models, self.galvo, CubeGeometry(CUBE), self.clock)
        eff.laser_state(self.status(True, self.clock.now()))
        self.clock.advance(201 * MS)
        self.assertTrue(eff.evaluate({}, None, Mode.CALIBRATING_GALVO).watchdog_expired)

    def test_aiming_measurement_logs_instead_of_alarm(self) -> None:  # v11, ADR-VLT-029
        cfg = control_config(profile="test", aiming_measurement=True)
        eff = EffectSupervisor(cfg, self.models, self.galvo, CubeGeometry(CUBE), self.clock)
        k, e = self.misaimed_until_alarm(eff, slots=80)
        self.assertIsNone(k)                                             # T6 is not an alarm
        self.assertGreater(e.aiming_error_mm, 50.0)
        self.assertGreaterEqual(e.aim_exceeded_ms, 500.0)                # but the episode is measured
        self.assertIsNone(self.eff.evaluate({}, None, Mode.TRACKING).aim_exceeded_ms)
        outside = (100.0, 300.0, -40.0)                                  # T3 unchanged: 40 mm below the floor
        t = self.clock.now()
        e = eff.evaluate(self.obs(t, spot=outside, cids=(0, 1)), self.fix(t), Mode.TRACKING)
        self.assertEqual(e.alarm, "spot_outside_cube")

    def test_watchdog_tracking(self) -> None:
        self.eff.laser_state(self.status(True, T0))
        s, seen = self.spot_on_ball()
        self.clock.advance(400 * MS)
        self.assertFalse(self.eff.evaluate(self.obs(T0 + 390 * MS, spot=s, cids=seen),
                                           self.fix(T0 + 390 * MS), Mode.TRACKING).watchdog_expired)
        self.clock.advance(480 * MS)                                   # now 880 ms: 490 ms after the valid exposure
        e = self.eff.evaluate(self.obs(T0 + 870 * MS, spot=None), self.fix(T0 + 870 * MS), Mode.TRACKING)
        self.assertFalse(e.watchdog_expired)
        self.clock.advance(15 * MS)                                    # now 895 ms: 505 ms
        e = self.eff.evaluate(self.obs(T0 + 895 * MS, spot=None), self.fix(T0 + 895 * MS), Mode.TRACKING)
        self.assertTrue(e.watchdog_expired)
        e = self.eff.evaluate(self.obs(T0 + 900 * MS, spot=s, cids=seen), self.fix(T0 + 900 * MS), Mode.TRACKING)
        self.assertTrue(e.watchdog_expired)                            # sticky: a later measurement can't cancel
        self.eff.laser_state(self.status(False, self.clock.now()))
        self.assertFalse(self.eff.evaluate({}, None, Mode.SAFE).watchdog_expired)

    def test_watchdog_from_first_placement_and_scan_measurement(self) -> None:
        self.eff.laser_state(self.status(True, T0))
        self.clock.advance(self.cfg.get("effect_watchdog_ms") * MS + MS)
        self.assertTrue(self.eff.evaluate({}, None, Mode.CALIBRATING_GALVO).watchdog_expired)
        eff = EffectSupervisor(self.cfg, self.models, self.galvo, CubeGeometry(CUBE), self.clock)
        t = self.clock.now()
        eff.laser_state(self.status(True, t))
        self.clock.advance(400 * MS)
        one = self.obs(t + 390 * MS, ball=None, spot=(100.0, 300.0, 0.0), cids=(0,))
        eff.evaluate(one, None, Mode.CALIBRATING_GALVO)                # one camera: does not count
        self.clock.advance(150 * MS)
        self.assertTrue(eff.evaluate({}, None, Mode.CALIBRATING_GALVO).watchdog_expired)
        eff2 = EffectSupervisor(self.cfg, self.models, self.galvo, CubeGeometry(CUBE), self.clock)
        t = self.clock.now()
        eff2.laser_state(self.status(True, t))
        self.clock.advance(400 * MS)
        two = self.obs(t + 390 * MS, ball=None, spot=(100.0, 300.0, 0.0), cids=(0, 1))
        eff2.evaluate(two, None, Mode.CALIBRATING_GALVO)               # two cameras, no ball: counts
        self.clock.advance(150 * MS)
        self.assertFalse(eff2.evaluate({}, None, Mode.CALIBRATING_GALVO).watchdog_expired)

    def test_scan_spot_counts_with_a_ball_elsewhere(self) -> None:
        """D-57: a hanging ball does not void scan measurements; only a spot on or near it does."""
        t = self.clock.now()
        self.eff.laser_state(self.status(True, t))
        self.clock.advance(400 * MS)
        floor = self.obs(t + 390 * MS, ball=BALL, spot=(100.0, 300.0, 0.0), cids=(0, 1))
        self.eff.evaluate(floor, self.fix(t + 390 * MS), Mode.CALIBRATING_GALVO)
        self.clock.advance(150 * MS)
        self.assertFalse(self.eff.evaluate({}, None, Mode.CALIBRATING_GALVO).watchdog_expired)
        near = (BALL[0], BALL[1], BALL[2] - self.r - 5.0)                     # just below the ball
        self.clock.advance(300 * MS)
        self.eff.evaluate(self.obs(self.clock.now() - 10 * MS, ball=None, spot=near, cids=(0, 1)),
                          self.fix(self.clock.now()), Mode.CALIBRATING_GALVO)
        self.clock.advance(100 * MS)                                           # 560 ms after the floor spot
        self.assertTrue(self.eff.evaluate({}, None, Mode.CALIBRATING_GALVO).watchdog_expired)

    def test_watchdog_held_while_searching(self) -> None:
        """F-VLT-42 search exception (v8): no expiry while searching; 500 ms from the first spot found."""
        self.eff.laser_state(self.status(True, T0))
        for _ in range(30):                                            # 3 s of search, spot never seen
            self.clock.advance(100 * MS)
            self.assertFalse(self.eff.evaluate({}, None, Mode.CALIBRATING_GALVO, searching=True).watchdog_expired)
        t = self.clock.now()
        two = self.obs(t - 10 * MS, ball=None, spot=(100.0, 300.0, 0.0), cids=(0, 1))
        e = self.eff.evaluate(two, None, Mode.CALIBRATING_GALVO, searching=True)   # found in this slot
        self.assertEqual((e.spot_cameras, e.t_spot), (2, t - 10 * MS))
        self.clock.advance(10 * MS)
        self.assertFalse(self.eff.evaluate({}, None, Mode.CALIBRATING_GALVO).watchdog_expired)
        self.clock.advance(480 * MS)
        self.assertFalse(self.eff.evaluate({}, None, Mode.CALIBRATING_GALVO).watchdog_expired)
        self.clock.advance(30 * MS)                                    # > 500 ms after the search ended
        self.assertTrue(self.eff.evaluate({}, None, Mode.CALIBRATING_GALVO).watchdog_expired)


if __name__ == "__main__":
    unittest.main()
