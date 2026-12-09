"""Sender contract tests of the camera team: its messages against the shared codec (§11.8 rule)."""

from __future__ import annotations

import json
import unittest

from common.messages import BallObservation, CameraCalibration, MessageCodec, Observation, SpotObservation
from common.setup_identity import SetupIdentity
from sim.scenario import Scenario


class CameraSenderContractTests(unittest.TestCase):
    def setUp(self) -> None:
        self.codec = MessageCodec()
        self.session = "a" * 32
        self.setup_rev = "b" * 64
        self.cal_id = "c" * 64

    def observation(self, **kw) -> Observation:
        fields = dict(
            camera_id=1, session_id=self.session, frame_seq=48213, setup_revision=self.setup_rev,
            calibration_id=self.cal_id, t_exposure_ns=1795432800123456789, t_ball_sample_ns=1795432800123318040,
            t_spot_sample_ns=1795432800123288039, t_readout_ns=1795432800126856789,
            t_detected_ns=1795432800130606789, t_sent_ns=1795432800130766789, exposure_us=800, analogue_gain=2.0,
            ball=BallObservation(312.4, 228.9, 15.6), spot=SpotObservation(314.1, 226.5),
            clock_offset_ns=-41250, synced=True, calibration_valid=True,
        )
        fields.update(kw)
        return Observation(**fields)

    def test_observation_roundtrip(self) -> None:
        for obs in (self.observation(),
                    self.observation(ball=None, spot=None, t_ball_sample_ns=None, t_spot_sample_ns=None, synced=False)):
            raw = self.codec.encode(obs)
            self.assertLessEqual(len(raw), 1400)
            parsed = json.loads(raw.decode("utf-8"))
            self.assertIsInstance(parsed["t_exposure_ns"], str)
            self.assertIsInstance(parsed["clock_offset_ns"], str)
            self.assertEqual(self.codec.decode(raw, Observation), obs)

    def test_calibration_roundtrip(self) -> None:
        cal = CameraCalibration(
            camera_id=1, session_id=self.session, setup_revision=self.setup_rev, calibration_id=self.cal_id,
            K=(1362.5, 0.0, 321.8, 0.0, 1361.9, 238.4, 0.0, 0.0, 1.0),
            distortion=(-0.081, 0.142, 0.0004, -0.0002, -0.051),
            R=(1.0, 0.0, 0.0, 0.0, -0.349, 0.937, 0.0, -0.937, -0.349),
            t_mm=(201.4, -1437.9, 812.6), reprojection_error_px=0.21, marker_count=12, marker_ids=tuple(range(12)),
        )
        raw = self.codec.encode(cal)
        self.assertLessEqual(len(raw), 1400)
        self.assertEqual(self.codec.decode(raw, CameraCalibration), cal)

    def test_scenario_calibrations_carry_shared_calibration_id(self) -> None:
        """calibration_id is the control team's content hash (SetupIdentity.calibration_id), not the camera's own."""
        sc = Scenario.swing(release_mm=130.0, duration_s=0.1, seed=1, setup_revision=self.setup_rev)
        for cal in sc.calibrations.values():
            self.assertEqual(cal.calibration_id, SetupIdentity.calibration_id(cal))
            self.assertEqual(self.codec.decode(self.codec.encode(cal), CameraCalibration), cal)


if __name__ == "__main__":
    unittest.main()
