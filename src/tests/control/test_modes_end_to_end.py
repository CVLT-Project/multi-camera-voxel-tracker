"""Full ModeMachine in the running control node (block 4): scan at start, arming check, kill switch,
failed scans, stored galvo calibration (F-VLT-13/21/28/30/31/35/41).

Three control test-double cameras (σ 0.5 px) → ControlNode → stand-in GalvoNodeSim; the LaserRig puts
the spot of the physical galvo (the nominal installation) into the cameras.
"""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from sim.lockstep import Lockstep
from sim.s1_world import T0_NS, build_world, held_swing
from tests.control.helpers import MS, control_config, setup_and_cals
from tests.control.synthetic_cameras import noisy

HOLD_NS = 6_000_000_000


class ModesEndToEndTest(unittest.TestCase):
    def setUp(self) -> None:
        self.cfg = control_config(galvo_search_max_s=2.0)
        self.setup, _ = setup_and_cals(self.cfg)
        self.tmp = tempfile.TemporaryDirectory()
        self.cal_path = Path(self.tmp.name) / "galvo_calibration.json"

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def world(self, seconds: float, galvo_model=None, hook=None):
        sc = held_swing(self.setup.revision, t0_ns=T0_NS + HOLD_NS, duration_s=seconds)
        w = build_world(self.cfg, self.setup, transport="memory", scenario=sc, cameras=(0, 1, 2),
                        camera_factory=noisy(0.5), start_before_ns=HOLD_NS, galvo_model=galvo_model,
                        galvo_calibration_path=self.cal_path)
        rec = []

        def after(who, now):
            if who is w.driver:
                rec.append(w.control.last)
                if hook is not None:
                    hook(w, rec)

        ls = Lockstep(w.clock, w.participants())
        ls.after.append(after)
        ls.run(w.clock.now() + int(seconds * 1e9))
        w.close()
        return w, rec

    @staticmethod
    def modes(rec):
        out = []
        for r in rec:
            m = r.decision.mode.value
            if not out or out[-1] != m:
                out.append(m)
        return out

    def test_first_start_scans_then_arms_and_stores(self) -> None:
        """F-VLT-13/28: no calibration → scan (≤ 60 s) → READY → arming check → TRACKING; stored."""
        w, rec = self.world(10.0)
        self.assertEqual(self.modes(rec)[:5], ["START", "CALIBRATING_GALVO", "READY", "ARMING_CHECK", "TRACKING"])
        self.assertEqual(rec[0].target.arm_epoch, 0)                             # galvo blocks this one (D-49)
        i_scan = next(i for i, r in enumerate(rec) if r.decision.mode.value == "CALIBRATING_GALVO")
        i_ready = next(i for i, r in enumerate(rec) if r.decision.mode.value == "READY")
        self.assertLess((i_ready - i_scan) * 10, 60_000)
        scan_targets = [r.target for r in rec[i_scan:i_ready]]
        self.assertTrue(all(t.purpose.value == "SCAN" for t in scan_targets))
        self.assertTrue(self.cal_path.exists())
        model = self.setup.load_galvo_calibration(self.cal_path)
        self.assertIsNotNone(model)
        self.assertIs(w.control.builder.model, w.control.galvo_model)
        on_before = [a for a in w.galvo.applied if a.laser_on and a.target.purpose.value not in ("SCAN", "CHECK", "TRACK")]
        self.assertEqual(on_before, [])                                          # F-VLT-8/41: laser only there
        print(f"\n  block 4 world: scan {(i_ready - i_scan) * 10 / 1000:.1f} s")
        # restart: the stored calibration is loaded, no scan
        w2, rec2 = self.world(1.0)
        self.assertNotIn("CALIBRATING_GALVO", self.modes(rec2))
        self.assertIn("READY", self.modes(rec2))

    def test_kill_switch_aborts_the_scan(self) -> None:
        def press(w, rec):
            if rec[-1].decision.mode.value == "CALIBRATING_GALVO" and not w.galvo.kill_switch_pressed \
                    and len(w.control.calibration.points) >= 5:
                w.galvo.kill_switch_pressed = True
                press.at = len(rec)
        press.at = None
        w, rec = self.world(1.5, hook=press)
        self.assertIsNotNone(press.at)
        after = rec[press.at:]
        safe = next(i for i, r in enumerate(after) if r.decision.mode.value == "SAFE")
        self.assertLessEqual(safe * 10, 100)                                     # F-VLT-30: ≤ 100 ms
        self.assertFalse(after[-1].target.laser_on)
        self.assertEqual(w.control.calibration.phase.value, "IDLE")              # aborted
        self.assertFalse(self.cal_path.exists())                                 # nothing stored

    def test_covered_galvo_two_failed_scans_then_safe(self) -> None:
        def cover(w, rec):
            w.rig.enabled = False
        w, rec = self.world(8.0, hook=cover)
        modes = self.modes(rec)
        self.assertEqual(modes[-1], "SAFE")
        self.assertEqual(w.control.modes.scan_failures, 2)
        self.assertEqual(w.control.modes.safe_reason, "galvo_scan_exhausted")
        self.assertFalse(rec[-1].target.laser_on)
        scans = [r.decision.epoch for r in rec if r.decision.mode.value == "CALIBRATING_GALVO"]
        self.assertEqual(len(set(scans)), 2)                                     # two attempts, new epoch each
        restarts = [i for i, r in enumerate(rec) if r.decision.reason == "scan_restart"]
        self.assertTrue(restarts)                                                # laser off before attempt 2


if __name__ == "__main__":
    unittest.main()
