"""Diagnostics of the control node: the start-up checklist and the detail in its status.

The checklist must say, in the control node's own terms, which condition keeps it from its next
mode (ModeMachine.checks → ControlNode.readiness); it is pushed with the status (≤ 20 Hz) and a
change of the blockers is logged as a `readiness` event.
"""

from __future__ import annotations

import unittest

from control.mode_machine import Facts, Mode, ModeMachine
from control.validity_gate import CamStatus
from sim.s1_world import T0_NS, build_world, held_swing
from tests.camera.helpers import RecordingMonitor
from tests.control.helpers import MS, T0, control_config, setup_and_cals
from tests.control.synthetic_cameras import SyntheticFaults, synthetic_factory
from tests.control.test_control_node import HOLD_NS, run_world


def items(status) -> dict[str, dict]:
    return {i["key"]: i for i in status["readiness"]["items"]}


class ModeMachineChecksTest(unittest.TestCase):
    def test_checks_without_galvo(self) -> None:
        mm = ModeMachine(control_config())
        d = mm.step(Facts(T0, 0, True, {0: CamStatus.PRESENT_BALL, 1: CamStatus.ABSENT, 2: CamStatus.ABSENT},
                          False, None))
        self.assertIs(d.mode, Mode.START)
        c = mm.checks
        self.assertEqual((c["present"], c["seeing"]), (1, 1))
        self.assertFalse(c["galvo_fresh"])
        self.assertFalse(c["galvo_synced"])
        self.assertFalse(c["galvo_knows_us"])
        self.assertFalse(c["kill"])


class ReadinessWorldTest(unittest.TestCase):
    def setUp(self) -> None:
        self.cfg = control_config()
        self.setup, _ = setup_and_cals(self.cfg)

    def world(self, cameras, faults=None):
        mon = RecordingMonitor()
        w = build_world(self.cfg, self.setup, monitor=mon, cameras=cameras,
                        camera_factory=synthetic_factory(faults or {}), start_before_ns=HOLD_NS,
                        scenario=held_swing(self.setup.revision, t0_ns=T0_NS + HOLD_NS))
        run_world(w, w.clock.now() + 3_000 * MS)
        w.close()
        return mon

    def test_one_camera_blocks_the_start(self) -> None:
        mon = self.world((0,))
        statuses = mon.kinds("status")
        self.assertLessEqual(len(statuses), 61)                          # ≤ 20 Hz over 3 s, not every slot
        s = statuses[-1]
        r = s["readiness"]
        self.assertEqual((r["mode"], r["next"], r["blocking"]), ("START", "READY", ["cameras_present"]))
        it = items(s)
        self.assertIn("cam1: no_data", it["cameras_present"]["detail"])
        for key in ("galvo_status", "galvo_synced", "kill_switch_released", "galvo_applied_our_target"):
            self.assertEqual(it[key]["state"], "ok", key)
        self.assertGreater(r["mode_for_s"], 2.0)
        self.assertIsNone(s["camera_status"]["1"]["observation"])
        self.assertTrue(s["camera_status"]["0"]["calibration"]["known"])
        self.assertTrue(s["camera_status"]["0"]["observation"]["calibration_matches"])
        self.assertTrue(s["galvo"]["applied_ours"])
        self.assertGreater(s["links"]["targets_sent"], 0)
        ev = [e for e in mon.kinds("event") if e["name"] == "readiness"]
        self.assertEqual(ev[-1]["reason"], "cameras_present")
        self.assertIn("cameras_present", ev[-1]["details"]["detail"])
        cfg = mon.kinds("health")[-1]["config"]
        self.assertEqual(cfg["ports"]["observation"], self.cfg.get("ports")["observation"])

    def test_tracking_with_a_foreign_camera(self) -> None:
        mon = self.world((0, 1, 2), {2: SyntheticFaults(setup_revision="3" * 64)})
        s = mon.kinds("status")[-1]
        self.assertEqual(s["mode"], "TRACKING")
        self.assertEqual(s["readiness"]["blocking"], [])
        self.assertIsNone(s["readiness"]["next"])
        cam2 = s["camera_status"]["2"]
        self.assertEqual(cam2["calibration"]["refused"]["reason"], "setup_mismatch")
        self.assertFalse(cam2["observation"]["setup_match"])
        self.assertGreater(s["links"]["calibrations_refused"], 0)
        reasons = [(e["reason"], e["details"]["mode"]) for e in mon.kinds("event") if e["name"] == "readiness"]
        self.assertEqual(reasons[-1], ("none", "ARMING_CHECK"))         # last change: nothing blocks


if __name__ == "__main__":
    unittest.main()
