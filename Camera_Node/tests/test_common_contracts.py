"""Contract and unit tests for common/ wire codecs, sequencing, UDP links, config, and setup."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parents[1]
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from common.clock_status import ClockStatus, parse_pmc_output  # noqa: E402
from common.config import Config, ConfigError  # noqa: E402
from common.messages import (  # noqa: E402
    BallObservation,
    CameraCalibration,
    GalvoStatus,
    MessageCodec,
    MonitorMessage,
    Observation,
    Purpose,
    Rejected,
    SpotObservation,
    Target,
)
from common.sequence import SequenceTracker, Verdict  # noqa: E402
from common.setup_identity import SetupIdentity  # noqa: E402
from common.sim_clock import SimClock  # noqa: E402
from common.udp_link import StateLink  # noqa: E402


class CommonContractTests(unittest.TestCase):
    def setUp(self) -> None:
        self.codec = MessageCodec()
        self.session = "a" * 32
        self.setup_rev = "b" * 64
        self.cal_id = "c" * 64

    def test_observation_and_calibration_roundtrip(self) -> None:
        obs = Observation(
            camera_id=1,
            session_id=self.session,
            frame_seq=48213,
            setup_revision=self.setup_rev,
            calibration_id=self.cal_id,
            t_exposure_ns=1795432800123456789,
            t_ball_sample_ns=1795432800123318040,
            t_spot_sample_ns=1795432800123288039,
            t_readout_ns=1795432800126856789,
            t_detected_ns=1795432800130606789,
            t_sent_ns=1795432800130766789,
            exposure_us=800,
            analogue_gain=2.0,
            ball=BallObservation(312.4, 228.9, 15.6),
            spot=SpotObservation(314.1, 226.5),
            clock_offset_ns=-41250,
            synced=True,
        )
        raw = self.codec.encode(obs)
        self.assertLessEqual(len(raw), 1400)
        parsed = json.loads(raw.decode("utf-8"))
        self.assertIsInstance(parsed["t_exposure_ns"], str)
        self.assertIsInstance(parsed["clock_offset_ns"], str)
        decoded = self.codec.decode(raw, Observation)
        self.assertEqual(decoded, obs)

        cal = CameraCalibration(
            camera_id=1,
            session_id=self.session,
            setup_revision=self.setup_rev,
            calibration_id=self.cal_id,
            K=(1362.5, 0.0, 321.8, 0.0, 1361.9, 238.4, 0.0, 0.0, 1.0),
            distortion=(-0.081, 0.142, 0.0004, -0.0002, -0.051),
            R=(1.0, 0.0, 0.0, 0.0, -0.349, 0.937, 0.0, -0.937, -0.349),
            t_mm=(201.4, -1437.9, 812.6),
            reprojection_error_px=0.21,
            marker_count=12,
            marker_ids=tuple(range(12)),
        )
        cal_raw = self.codec.encode(cal)
        self.assertLessEqual(len(cal_raw), 1400)
        self.assertEqual(self.codec.decode(cal_raw, CameraCalibration), cal)

    def test_target_galvo_monitor_roundtrip_and_rejections(self) -> None:
        tgt = Target(
            session_id=self.session,
            setup_revision=self.setup_rev,
            seq=10,
            purpose=Purpose.TRACK,
            t_created_ns=100,
            t_source_ns=80,
            t_place_ns=120,
            t_valid_until_ns=132,
            position=(200.0, 210.0, 150.0),
            velocity=(10.0, -5.0, 0.0),
            acceleration=(0.0, 0.0, 0.0),
            arm_epoch=2,
            laser_on=True,
        )
        self.assertEqual(self.codec.decode(self.codec.encode(tgt), Target), tgt)

        gs = GalvoStatus(
            session_id=self.session,
            setup_revision=self.setup_rev,
            seq=11,
            applied_target_seq=10,
            t_applied_ns=120,
            laser_on=True,
            laser_off_reason=None,
            kill_switch_pressed=False,
            t_laser_change_ns=90,
            synced=True,
            clock_offset_ns=0,
        )
        self.assertEqual(self.codec.decode(self.codec.encode(gs), GalvoStatus), gs)

        mon = MonitorMessage(
            node="camera0",
            session_id=self.session,
            monitor_seq=1,
            t_ns=1000,
            kind="status",
            payload={"calibrated": True, "pose_ok": True},
        )
        self.assertEqual(self.codec.decode(self.codec.encode(mon), MonitorMessage), mon)

        # Reject malformed, NaN, version mismatch, oversized, wrong type
        self.assertEqual(self.codec.decode(b"not-json", Observation), Rejected("format"))
        self.assertEqual(self.codec.decode(b'{"type":"Observation","schema_version":1,"x":NaN}', Observation), Rejected("non_finite"))
        self.assertEqual(self.codec.decode(b'{"type":"Observation","schema_version":2}', Observation), Rejected("version"))
        self.assertEqual(self.codec.decode(b"x" * 1401, Observation), Rejected("size"))
        self.assertEqual(self.codec.decode(self.codec.encode(tgt), Observation), Rejected("field"))

    def test_sequence_tracker_wrap_and_session(self) -> None:
        seq = SequenceTracker()
        s1 = "1" * 32
        s2 = "2" * 32
        self.assertEqual(seq.check("camera0", s1, (1 << 32) - 5), Verdict.NEW_SESSION)
        self.assertEqual(seq.check("camera0", s1, (1 << 32) - 5), Verdict.DUPLICATE)
        self.assertEqual(seq.check("camera0", s1, (1 << 32) - 1), Verdict.NEWER)
        self.assertEqual(seq.check("camera0", s1, 0), Verdict.NEWER)
        self.assertEqual(seq.check("camera0", s1, (1 << 32) - 2), Verdict.OLDER)
        self.assertEqual(seq.check("camera0", s1, 1 << 31), Verdict.INVALID)
        self.assertEqual(seq.check("camera0", s2, 0), Verdict.NEW_SESSION)
        self.assertEqual(seq.session_of("camera0"), s2)

    def test_udp_state_link_drain_latest(self) -> None:
        rx = StateLink(("127.0.0.1", 0), {}, self.codec, SequenceTracker())
        tx = StateLink(("127.0.0.1", 0), {"control": rx.local_addr}, self.codec, SequenceTracker())
        try:
            for i in range(5):
                obs = Observation(
                    camera_id=0,
                    session_id=self.session,
                    frame_seq=i,
                    setup_revision=self.setup_rev,
                    calibration_id=self.cal_id,
                    t_exposure_ns=1000 + i,
                    t_ball_sample_ns=None,
                    t_spot_sample_ns=None,
                    t_readout_ns=1010 + i,
                    t_detected_ns=1020 + i,
                    t_sent_ns=1030 + i,
                    exposure_us=1000,
                    analogue_gain=2.0,
                    ball=None,
                    spot=None,
                    clock_offset_ns=0,
                    synced=True,
                )
                self.assertTrue(tx.send("control", obs))
            res = rx.drain(Observation, now=2000)
            self.assertIn("camera0", res.latest)
            self.assertEqual(res.latest["camera0"].frame_seq, 4)
            self.assertEqual(res.new_sessions, ["camera0"])
        finally:
            tx.close()
            rx.close()

    def test_config_validation_and_setup_identity(self) -> None:
        cfg_dir = SRC_DIR / "config"
        cfg = Config.load(cfg_dir / "config.toml", node="camera")
        setup = SetupIdentity(cfg, cfg_dir / "marker_map_400mm.json", cfg_dir / "camera_profile.json")
        self.assertEqual(len(setup.revision), 64)
        self.assertEqual(len(setup.marker_map.markers), 12)

        with self.assertRaises(ConfigError):
            Config.from_dict({"observation_max_age_ms": 42.0, "placement_lead_ms": 5.0, "prediction_horizon_max_ms": 45.0}, node="camera")

        with tempfile.TemporaryDirectory() as tmp:
            cal_path = Path(tmp) / "cal0.json"
            cal = CameraCalibration(
                camera_id=0,
                session_id=self.session,
                setup_revision=setup.revision,
                calibration_id=self.cal_id,
                K=(1357.0, 0.0, 320.0, 0.0, 1357.0, 240.0, 0.0, 0.0, 1.0),
                distortion=(0.0, 0.0, 0.0, 0.0, 0.0),
                R=(1.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 1.0),
                t_mm=(-1440.0, 200.0, 810.0),
                reprojection_error_px=0.15,
                marker_count=8,
                marker_ids=tuple(range(8)),
            )
            setup.store(cal_path, cal)
            loaded = setup.load_camera_calibration(cal_path, camera_id=0)
            self.assertEqual(loaded, cal)

    def test_sim_clock_and_clock_status(self) -> None:
        sc = SimClock(t0=1_000_000_000)
        sc.set_sync(True, offset_ns=400_000, status_age_ns=10_000_000)
        self.assertTrue(sc.sync().synced)
        sc.set_sync(True, offset_ns=600_000, status_age_ns=10_000_000)
        self.assertFalse(sc.sync().synced)
        sc.set_sync(True, offset_ns=100_000, status_age_ns=150_000_000)
        self.assertFalse(sc.sync().synced)
        mono_before = sc.mono()
        sc.step_shared(50_000_000)
        self.assertEqual(sc.mono(), mono_before)

        cs = ClockStatus()
        cs.update_ptp_sample(offset_ns=100_000, ptp_locked=True)
        self.assertTrue(cs.sync().synced)

        self.assertEqual(
            parse_pmc_output("offsetFromMaster -12500\ngmPresent true\nportState SLAVE\n"),
            (-12500, True),
        )
        self.assertEqual(
            parse_pmc_output("offsetFromMaster 100\ngmPresent true\nportState UNCALIBRATED\n"),
            (100, False),
        )
        self.assertIsNone(parse_pmc_output("no offset here"))

        cs_polled = ClockStatus()
        cs_polled.start_ptp_poller(
            poll_interval_s=0.005,
            runner=lambda _cmd: "offsetFromMaster 42000\ngmPresent true\nportState SLAVE\n",
        )
        try:
            import time as _time
            _time.sleep(0.03)
            st = cs_polled.sync()
            self.assertTrue(st.synced)
            self.assertEqual(st.offset_ns, 42000)
        finally:
            cs_polled.stop_ptp_poller()


if __name__ == "__main__":
    unittest.main()
