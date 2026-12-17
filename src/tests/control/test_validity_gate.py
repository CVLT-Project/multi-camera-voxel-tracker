"""ValidityGate: calibration handoff, OQ-18 option 1, F-VLT-22 limits, camera status (F-VLT-11)."""

from __future__ import annotations

import dataclasses
import unittest

from common.messages import MessageCodec, Observation, Rejected
from control.validity_gate import CamStatus, ValidityGate
from tests.common import fixtures as fx
from tests.control.helpers import MS, T0, Cam, control_config, setup_and_cals


class CalibrationValidCodecTest(unittest.TestCase):
    def test_calibration_valid_roundtrip_and_required(self) -> None:
        codec = MessageCodec()
        msg = codec.decode(fx.raw(fx.OBSERVATION), Observation)
        self.assertTrue(msg.calibration_valid)
        off = dataclasses.replace(msg, calibration_valid=False)
        self.assertEqual(codec.decode(codec.encode(off), Observation), off)
        for bad in (fx.without(fx.OBSERVATION, "calibration_valid"), fx.raw(fx.OBSERVATION, calibration_valid=1)):
            res = codec.decode(bad, Observation)
            self.assertIsInstance(res, Rejected)
            self.assertEqual(res.reason, "field")


class ValidityGateTest(unittest.TestCase):
    def setUp(self) -> None:
        self.cfg = control_config()
        self.setup, self.cals = setup_and_cals(self.cfg)
        self.gate = ValidityGate(self.cfg, self.setup.revision)
        self.cams = {cid: Cam(cal, self.setup.revision) for cid, cal in self.cals.items()}
        self.ball = (200.0, 200.0, 150.0)

    def _ready(self, *cids: int) -> None:
        for cid in cids:
            self.assertTrue(self.gate.accept_calibration(self.cams[cid].cal))

    def test_accept_calibration(self) -> None:
        cam = self.cams[0]
        self.assertTrue(self.gate.accept_calibration(cam.cal))
        other_setup = dataclasses.replace(cam.cal, setup_revision="1" * 64)
        self.assertFalse(self.gate.accept_calibration(other_setup))
        tampered = dataclasses.replace(cam.cal, t_mm=(0.0, 0.0, 1000.0))
        self.assertFalse(self.gate.accept_calibration(tampered))
        high = dataclasses.replace(cam.cal, reprojection_error_px=0.9)
        from common.setup_identity import SetupIdentity
        high = dataclasses.replace(high, calibration_id=SetupIdentity.calibration_id(high))
        self.assertFalse(self.gate.accept_calibration(high))
        self.gate.offer(cam.obs(T0, self.ball))
        foreign = dataclasses.replace(cam.cal, session_id="f" * 32)
        self.assertFalse(self.gate.accept_calibration(foreign))
        self.assertEqual(self.gate.refused_calibrations, 4)

    def test_debug_calibration_limit_accepts_a_worse_calibration(self) -> None:  # test branch only
        from common.setup_identity import SetupIdentity
        gate = ValidityGate(control_config(debug_calibration_max_reprojection_px=2.0), self.setup.revision)
        high = dataclasses.replace(self.cams[0].cal, reprojection_error_px=1.5)
        high = dataclasses.replace(high, calibration_id=SetupIdentity.calibration_id(high))
        self.assertTrue(gate.accept_calibration(high))
        worse = dataclasses.replace(high, reprojection_error_px=2.5)
        worse = dataclasses.replace(worse, calibration_id=SetupIdentity.calibration_id(worse))
        self.assertFalse(gate.accept_calibration(worse))

    def test_worse_calibration_passes_the_codec_and_the_gate_decides(self) -> None:  # test branch only
        from common.messages import CameraCalibration, MessageCodec
        from common.setup_identity import SetupIdentity
        codec = MessageCodec()
        for err, debug_ok in ((1.5, True), (6.0, False)):
            cal = dataclasses.replace(self.cams[0].cal, reprojection_error_px=err)
            cal = dataclasses.replace(cal, calibration_id=SetupIdentity.calibration_id(cal))
            decoded = codec.decode(codec.encode(cal))
            self.assertEqual(isinstance(decoded, CameraCalibration), debug_ok, err)
            if debug_ok:
                self.assertFalse(self.gate.accept_calibration(decoded))           # 0.5 px without debug
                debug_gate = ValidityGate(control_config(debug_calibration_max_reprojection_px=5.0),
                                          self.setup.revision)
                self.assertTrue(debug_gate.accept_calibration(decoded))
    def test_refusal_reasons_for_the_monitor(self) -> None:
        """Diagnostics: the last refusal per camera, with its reason; an accepted calibration clears it."""
        cam = self.cams[0]
        from common.setup_identity import SetupIdentity
        other_setup = dataclasses.replace(cam.cal, setup_revision="1" * 64)
        tampered = dataclasses.replace(cam.cal, t_mm=(0.0, 0.0, 1000.0))
        high = dataclasses.replace(cam.cal, reprojection_error_px=0.9)
        high = dataclasses.replace(high, calibration_id=SetupIdentity.calibration_id(high))
        self.assertEqual(self.gate.refusal_reason(other_setup), "setup_mismatch")
        self.assertEqual(self.gate.refusal_reason(tampered), "calibration_id_mismatch")
        self.assertTrue(self.gate.refusal_reason(high).startswith("reprojection 0.90 px"))
        self.assertIsNone(self.gate.refusal_reason(cam.cal))
        self.gate.accept_calibration(other_setup)
        self.gate.accept_calibration(other_setup)
        self.assertEqual(self.gate.refusals[0], {"reason": "setup_mismatch", "count": 2})
        self.gate.offer(cam.obs(T0, self.ball))
        self.assertEqual(self.gate.refusal_reason(dataclasses.replace(cam.cal, session_id="f" * 32)),
                         "session_mismatch")
        self.assertTrue(self.gate.accept_calibration(cam.cal))
        self.assertNotIn(0, self.gate.refusals)

    def test_unknown_calibration_discarded(self) -> None:
        cam = self.cams[1]
        self.gate.offer(cam.obs(T0, self.ball))
        self.assertEqual(self.gate.evaluate(T0).excluded[1], "calibration_unknown")      # before its calibration
        self._ready(1)
        self.assertIn(1, self.gate.evaluate(T0).usable)
        self.gate.offer(cam.obs(T0 + 10 * MS, self.ball, calibration_id="e" * 64))
        self.assertEqual(self.gate.evaluate(T0 + 10 * MS).excluded[1], "calibration_unknown")
        restarted = Cam(self.cals[1], self.setup.revision)                                  # new session
        self.gate.offer(restarted.obs(T0 + 20 * MS, self.ball))
        self.assertEqual(self.gate.evaluate(T0 + 20 * MS).excluded[1], "calibration_unknown")
        self.assertTrue(self.gate.accept_calibration(restarted.cal))
        self.gate.offer(restarted.obs(T0 + 30 * MS, self.ball))
        self.assertIn(1, self.gate.evaluate(T0 + 30 * MS).usable)

    def test_calibration_invalid_excluded(self) -> None:
        self._ready(2)
        self.gate.offer(self.cams[2].obs(T0, self.ball, calibration_valid=False))
        res = self.gate.evaluate(T0)
        self.assertEqual(res.excluded[2], "calibration_invalid")
        self.assertIs(res.status[2], CamStatus.ABSENT)

    def test_age_future_skew_boundaries(self) -> None:
        self._ready(0, 1)
        self.gate.offer(self.cams[0].obs(T0, self.ball))
        self.assertIn(0, self.gate.evaluate(T0 + 25 * MS).usable)
        self.assertEqual(self.gate.evaluate(T0 + 25 * MS + 1).excluded[0], "too_old")
        self.assertIn(0, self.gate.evaluate(T0 - 2 * MS).usable)
        self.assertEqual(self.gate.evaluate(T0 - 2 * MS - 1).excluded[0], "future")
        self.gate.offer(self.cams[1].obs(T0 + 20 * MS, self.ball))
        self.assertEqual(set(self.gate.evaluate(T0 + 21 * MS).usable), {0, 1})              # skew exactly 20 ms
        self.gate.offer(self.cams[1].obs(T0 + 20 * MS + 1, self.ball))
        res = self.gate.evaluate(T0 + 21 * MS)
        self.assertEqual(set(res.usable), {1})
        self.assertEqual(res.excluded[0], "skew")

    def test_debug_observation_age_raises_age_and_skew(self) -> None:  # test branch only
        gate = ValidityGate(control_config(debug_observation_max_age_ms=150.0), self.setup.revision)
        for cid in (0, 1):
            self.assertTrue(gate.accept_calibration(self.cams[cid].cal))
        gate.offer(self.cams[0].obs(T0, self.ball))
        gate.offer(self.cams[1].obs(T0 + 90 * MS, self.ball))                  # 90 ms skew
        self.assertEqual(set(gate.evaluate(T0 + 150 * MS).usable), {0, 1})
        self.assertEqual(gate.evaluate(T0 + 150 * MS + 1).excluded[0], "too_old")

    def test_status_per_camera(self) -> None:
        self._ready(0, 1, 2)
        self.gate.offer(self.cams[0].obs(T0, self.ball))
        self.gate.offer(self.cams[1].obs(T0))
        self.gate.offer(self.cams[2].obs(T0, self.ball, synced=False))
        res = self.gate.evaluate(T0)
        self.assertEqual(res.status, {0: CamStatus.PRESENT_BALL, 1: CamStatus.PRESENT_NO_BALL, 2: CamStatus.UNSYNCED})
        fresh = ValidityGate(self.cfg, self.setup.revision)
        self.assertEqual(fresh.evaluate(T0).status[0], CamStatus.ABSENT)
        fresh.offer(self.cams[0].obs(T0, self.ball, setup_revision="2" * 64))
        res = fresh.evaluate(T0)
        self.assertEqual((res.status[0], res.excluded[0]), (CamStatus.ABSENT, "setup_mismatch"))


if __name__ == "__main__":
    unittest.main()
