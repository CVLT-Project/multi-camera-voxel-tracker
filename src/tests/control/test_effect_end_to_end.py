"""EffectSupervisor in the running control node, with a simulated laser spot (LaserRig, D-39).

Three control test-double cameras (σ 0.5 px) → ControlNode → stand-in GalvoNodeSim; the LaserRig
turns the galvo's applied target into a spot on the ball or a wall, which the cameras then see.
"""

from __future__ import annotations

import unittest

import numpy as np

from common.galvo_model import GalvoModel
from sim.laser_rig import LaserRig
from sim.lockstep import Lockstep
from sim.s1_world import T0_NS, build_world, held_swing
from tests.control.helpers import MS, control_config, setup_and_cals
from tests.control.synthetic_cameras import noisy

HOLD_NS = 3_000_000_000
CUBE = (400.0, 400.0, 400.0)


class EffectEndToEndTest(unittest.TestCase):
    def setUp(self) -> None:
        self.cfg = control_config()
        self.setup, _ = setup_and_cals(self.cfg)

    def run_world(self, seconds: float = 6.0, on_tracking=None):
        """`on_tracking(rig)`: changes the physical galvo or the scene once tracking has started (after
        the arming check, block 4) — a galvo knocked or a spot hidden while armed."""
        sc = held_swing(self.setup.revision, t0_ns=T0_NS + HOLD_NS, duration_s=seconds)
        w = build_world(self.cfg, self.setup, transport="memory", scenario=sc, cameras=(0, 1, 2),
                        camera_factory=noisy(0.5), start_before_ns=HOLD_NS)
        rec, done = [], []

        def after(who, now):
            if who is not w.driver:
                return
            rec.append(w.control.last)
            if on_tracking is not None and not done and w.control.last.decision.mode.value == "TRACKING":
                done.append(True)
                on_tracking(w.rig)

        ls = Lockstep(w.clock, w.participants())
        ls.after.append(after)
        ls.run(sc.t0_ns + int(seconds * 1000) * MS)
        w.close()
        return w, rec

    def test_tracking_measures_small_error_and_hits(self) -> None:
        w, rec = self.run_world()
        on = [r for r in rec if r.decision.mode.value == "TRACKING" and w.control.effect.laser_on]
        tracked = [r for r in rec if r.decision.mode.value == "TRACKING"][50:]   # after 0.5 s of tracking
        errs = [r.effect.aiming_error_mm for r in tracked if r.effect.aiming_error_mm is not None]
        self.assertTrue(on)
        self.assertGreater(len(errs), 0.8 * len(tracked))                       # measurable most of the time
        self.assertLess(float(np.percentile(errs, 95)), 10.0)                   # NF-VLT-35 joint error ≤ 18 mm p95
        hits = sum(r.effect.hit for r in tracked)
        self.assertGreater(hits, 0.8 * len(tracked))
        self.assertTrue(all(r.effect.alarm is None and not r.effect.watchdog_expired for r in rec))
        self.assertEqual(w.control.counts["effect_watchdog_expired"], 0)

    def test_run_detected_and_scored(self) -> None:
        w, rec = self.run_world(seconds=6.0)
        self.assertEqual(w.control.counts["run_start"], 1)                        # F-VLT-7: the release
        self.assertTrue(w.control.runs.active)                                   # amplitude still > 50 mm
        self.assertGreater(w.control.runs.hit_rate(), 0.9)
        self.assertEqual(w.control.counts["run_completed"] + w.control.counts["run_aborted"], 0)

    def test_misaimed_galvo_raises_aiming_error_alarm(self) -> None:
        def knock(rig):                                                          # ≈ 1.7° offset: ≈ 80 mm off
            n = rig.truth
            rig.truth = GalvoModel(n.origin, n.R, n.scale, (n.offset[0] + 0.03, n.offset[1]), n.spacing, CUBE)
        w, rec = self.run_world(seconds=3.0, on_tracking=knock)
        alarms = [i for i, r in enumerate(rec) if r.effect.alarm == "aiming_error"]
        tracking = [i for i, r in enumerate(rec) if r.decision.mode.value == "TRACKING"]
        self.assertTrue(alarms)
        delay_ms = (alarms[0] - tracking[0]) * 10
        self.assertGreaterEqual(delay_ms, 500)                                   # persistence: 500 ms
        self.assertLessEqual(delay_ms, 600)                                      # T6: decided within 600 ms
        safe = [r for r in rec[alarms[0]:] if r.decision.mode.value == "SAFE"]
        self.assertTrue(safe and safe[0].decision.latched)                       # F-VLT-21: alarm latches
        self.assertIs(rec[alarms[0]].decision.mode.value, "SAFE")                 # same slot (T6 ≤ 600 ms)
        self.assertFalse(rec[-1].target.laser_on)

    def test_aiming_measurement_keeps_tracking(self) -> None:  # v11, ADR-VLT-029
        self.cfg = control_config(profile="test", aiming_measurement=True)
        self.setup, _ = setup_and_cals(self.cfg)

        def knock(rig):
            n = rig.truth
            rig.truth = GalvoModel(n.origin, n.R, n.scale, (n.offset[0] + 0.03, n.offset[1]), n.spacing, CUBE)
        w, rec = self.run_world(seconds=3.0, on_tracking=knock)
        tracking = [i for i, r in enumerate(rec) if r.decision.mode.value == "TRACKING"]
        self.assertEqual(w.control._configuration, "aiming_measurement")       # noqa: SLF001 (status field)
        self.assertGreaterEqual(w.control.counts["check_point_offset"], 1)     # the arming check logged its offsets
        self.assertFalse(any(r.effect.alarm == "aiming_error" for r in rec))
        self.assertEqual(rec[-1].decision.mode.value, "TRACKING")               # no safe state, no latch
        self.assertTrue(rec[-1].target.laser_on)
        errs = [r.effect.aiming_error_mm for r in rec[tracking[0]:] if r.effect.aiming_error_mm is not None]
        self.assertGreater(max(errs), 50.0)                                    # the error is measured
        episodes, long_ones, since = 0, 0, None                                 # once per episode ≥ 500 ms
        for r in rec:
            a = r.effect.aim_exceeded_ms
            if a is None:
                since = None
            elif since is None:
                since, episodes = a, episodes + 1
            if a is not None and a >= 500.0 and since is not False:
                long_ones, since = long_ones + 1, False
        self.assertGreaterEqual(long_ones, 1)
        self.assertEqual(w.control.counts["aiming_error_exceeded"], long_ones)

    def test_no_spot_expires_the_watchdog(self) -> None:
        def cover(rig):
            rig.enabled = False
        w, rec = self.run_world(seconds=3.0, on_tracking=cover)
        tracking = [i for i, r in enumerate(rec) if r.decision.mode.value == "TRACKING"]
        expired = [i for i, r in enumerate(rec) if r.effect.watchdog_expired]
        self.assertTrue(expired)
        self.assertLessEqual((expired[0] - tracking[0]) * 10, 600)               # F-VLT-42: 500 ms + one slot + status
        self.assertGreaterEqual((expired[0] - tracking[0]) * 10, 500)
        self.assertEqual(w.control.counts["effect_watchdog_expired"], 1)
        self.assertEqual(rec[expired[0]].decision.mode.value, "SAFE")             # F-VLT-42 while tracking: alarm
        self.assertTrue(rec[expired[0]].decision.latched)


if __name__ == "__main__":
    unittest.main()
