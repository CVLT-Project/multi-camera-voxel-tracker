"""End-to-end hardware-free CameraNode + CameraNodeSim loopback UDP tests."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parents[1]
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from camera.camera_node import CameraNode  # noqa: E402
from camera.sim_camera import ImageFaults, SimFrameSource  # noqa: E402
from common.config import Config  # noqa: E402
from common.messages import CameraCalibration, MessageCodec, MonitorMessage, Observation  # noqa: E402
from common.monitor_link import MonitorLink  # noqa: E402
from common.sequence import SequenceTracker  # noqa: E402
from common.setup_identity import SetupIdentity  # noqa: E402
from common.sim_clock import SimClock  # noqa: E402
from common.trace_pin import TracePin  # noqa: E402
from common.udp_link import StateLink  # noqa: E402
from sim.camera_node_sim import CameraNodeSim, MessageFaults  # noqa: E402
from sim.scenario import Scenario  # noqa: E402


class CameraNodeE2ETests(unittest.TestCase):
    def setUp(self) -> None:
        cfg_dir = SRC_DIR / "config"
        self.cfg = Config.load(cfg_dir / "config.toml", node="camera")
        self.setup = SetupIdentity(self.cfg, cfg_dir / "marker_map_400mm.json", cfg_dir / "camera_profile.json")
        self.codec = MessageCodec()

    def test_camera_node_calibrate_stream_sync_move_and_monitor(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            clock = SimClock()
            scenario = Scenario.swing(release_mm=130.0, duration_s=4.0, seed=7, t0_ns=clock.now(), setup_revision=self.setup.revision)
            sim = SimFrameSource(scenario, 0, self.setup.camera_profile, clock, marker_map=self.setup.marker_map, frame_rate_hz=100.0)

            ctrl_obs_rx = StateLink(("127.0.0.1", 0), {}, self.codec, SequenceTracker())
            cam_tx = StateLink(("127.0.0.1", 0), {"control": ctrl_obs_rx.local_addr}, self.codec, SequenceTracker())
            captured_mon: list[bytes] = []
            from common.event_log import EventLog
            log = EventLog(Path(tmp) / "events.jsonl", clock)
            mon = MonitorLink(self.cfg, "camera0", clock, capture_list=captured_mon)
            trace = TracePin(None, clock=clock)

            node = CameraNode(
                config=self.cfg,
                setup=self.setup,
                clock=clock,
                link=cam_tx,
                log=log,
                monitor=mon,
                frame_source=sim,
                trace_pin=trace,
                camera_id=0,
            )

            try:
                cal = node.start_and_calibrate()
                self.assertIsNotNone(cal)
                self.assertTrue(node.calibrated)

                # Receiver gets CameraCalibration announcement
                cal_drain = ctrl_obs_rx.drain(CameraCalibration, now=clock.now())
                self.assertIn("camera0", cal_drain.latest)

                # Run 10 frames synced, then toggle unsynced
                for _ in range(10):
                    obs = node.step_once()
                    self.assertIsNotNone(obs)
                obs_drain = ctrl_obs_rx.drain(Observation, now=clock.now())
                self.assertIn("camera0", obs_drain.latest)
                self.assertTrue(obs_drain.latest["camera0"].synced)
                self.assertIsNotNone(obs_drain.latest["camera0"].ball)

                clock.set_sync(False, offset_ns=800_000)
                obs_unsynced = node.step_once()
                self.assertIsNotNone(obs_unsynced)
                assert obs_unsynced is not None
                self.assertFalse(obs_unsynced.synced)

                # Missing timestamp frame must be dropped without inventing exposure time
                sim.faults.missing_timestamp = True
                self.assertIsNone(node.step_once())
                sim.faults.missing_timestamp = False

                # Move camera > 2 px and verify PoseChecker flags camera_moved within 1 s
                clock.set_sync(True, offset_ns=0)
                sim.faults.moved_camera_px = 4.0
                for _ in range(105):
                    node.step_once()
                    if not node.calibrated:
                        break
                self.assertFalse(node.calibrated)
                self.assertFalse(node.pose_ok)

                mon.flush()
                log.flush()
                self.assertEqual(len(trace.pulses), node.observations_sent)
                self.assertGreater(len(captured_mon), 0)

                # Verify MonitorMessage image payload constraint (<= 320x240, <= 40 kB b64)
                mon_images = [
                    m for raw in captured_mon
                    if isinstance((m := self.codec.decode(raw, MonitorMessage)), MonitorMessage) and m.kind == "image"
                ]
                self.assertGreater(len(mon_images), 0)
                for m in mon_images:
                    self.assertLessEqual(m.payload["width"], 320)
                    self.assertLessEqual(m.payload["height"], 240)
                    self.assertLessEqual(len(m.payload["jpeg_b64"]), 40_000)
            finally:
                log.close()
                mon.close()
                cam_tx.close()
                ctrl_obs_rx.close()

    def test_camera_node_sim_udp_with_faults(self) -> None:
        clock = SimClock()
        scenario = Scenario.swing(release_mm=130.0, duration_s=1.0, seed=2, t0_ns=clock.now(), setup_revision=self.setup.revision)
        ctrl_rx = StateLink(("127.0.0.1", 0), {}, self.codec, SequenceTracker())
        sim_tx = StateLink(("127.0.0.1", 0), {"control": ctrl_rx.local_addr}, self.codec, SequenceTracker())
        try:
            sim_node = CameraNodeSim(
                scenario=scenario,
                camera_id=1,
                link=sim_tx,
                clock=clock,
                frame_rate_hz=100.0,
                faults=MessageFaults(duplicate_every_n=5, corrupt_every_n=7),
            )
            sent = sim_node.run(until=clock.now() + 250_000_000)
            self.assertGreater(sent, 15)
            res = ctrl_rx.drain(Observation, now=clock.now())
            self.assertIn("camera1", res.latest)
            self.assertGreater(res.rejected["format"], 0)
            self.assertGreater(res.rejected["duplicate"], 0)
        finally:
            sim_tx.close()
            ctrl_rx.close()

    def test_camera_restart_gives_new_session_and_rejoin(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            clock = SimClock()
            scenario = Scenario.swing(release_mm=120.0, duration_s=3.0, seed=11, t0_ns=clock.now(), setup_revision=self.setup.revision)
            ctrl_rx = StateLink(("127.0.0.1", 0), {}, self.codec, SequenceTracker())
            tx1 = StateLink(("127.0.0.1", 0), {"control": ctrl_rx.local_addr}, self.codec, SequenceTracker())
            tx2 = StateLink(("127.0.0.1", 0), {"control": ctrl_rx.local_addr}, self.codec, SequenceTracker())
            from common.event_log import EventLog
            log = EventLog(Path(tmp) / "restart.jsonl", clock)
            mon = MonitorLink(self.cfg, "camera2", clock)
            try:
                sim1 = SimFrameSource(scenario, 2, self.setup.camera_profile, clock, marker_map=self.setup.marker_map)
                n1 = CameraNode(self.cfg, self.setup, clock, tx1, log, mon, frame_source=sim1, camera_id=2)
                self.assertIsNotNone(n1.start_and_calibrate())
                obs1 = n1.step_once()
                self.assertIsNotNone(obs1)
                d1 = ctrl_rx.drain(Observation, now=clock.now())
                self.assertEqual(d1.new_sessions, ["camera2"])

                # Simulate node process restart (new session_id, fresh ground state, recalibrate)
                sim2 = SimFrameSource(scenario, 2, self.setup.camera_profile, clock, marker_map=self.setup.marker_map)
                n2 = CameraNode(self.cfg, self.setup, clock, tx2, log, mon, frame_source=sim2, camera_id=2)
                self.assertNotEqual(n2.session_id, n1.session_id)
                self.assertIsNotNone(n2.start_and_calibrate())
                obs2 = n2.step_once()
                self.assertIsNotNone(obs2)
                d2 = ctrl_rx.drain(Observation, now=clock.now())
                self.assertEqual(d2.new_sessions, ["camera2"])
                self.assertEqual(d2.latest["camera2"].session_id, n2.session_id)
            finally:
                log.close()
                mon.close()
                tx1.close()
                tx2.close()
                ctrl_rx.close()

    def test_camera_node_cli_sim_flag_runs_without_hardware(self) -> None:
        from camera.camera_node import main as camera_main

        with tempfile.TemporaryDirectory() as tmp:
            rc = camera_main([
                "--sim",
                "--camera-id",
                "0",
                "--frames",
                "12",
                "--inline-pose",
                "--save-images",
                "--log-dir",
                tmp,
            ])
            self.assertEqual(rc, 0)
            self.assertTrue((Path(tmp) / "camera0.jsonl").exists())
            self.assertTrue((Path(tmp) / "camera0_observations.jsonl").exists())
            saved_pngs = [p for p in (Path(tmp) / "frames").glob("cam0_*.png") if not p.name.endswith("_detected.png")]
            overlay_pngs = list((Path(tmp) / "frames").glob("cam0_*_detected.png"))
            self.assertEqual(len(saved_pngs), 12)
            self.assertEqual(len(overlay_pngs), 12)

            rc_moved = camera_main([
                "--sim",
                "--camera-id",
                "1",
                "--frames",
                "110",
                "--moved-after",
                "3",
                "--inline-pose",
                "--log-dir",
                tmp,
            ])
            self.assertEqual(rc_moved, 0)
            log_text = (Path(tmp) / "camera1.jsonl").read_text(encoding="utf-8")
            self.assertIn("camera_moved", log_text)
            self.assertTrue((Path(tmp) / "camera0_calibration.json").exists())

    def test_status_messages_seq_wrap_and_skipping_cn_l7_l13_l14(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            clock = SimClock()
            scenario = Scenario.swing(release_mm=130.0, duration_s=4.0, seed=5, t0_ns=clock.now(), setup_revision=self.setup.revision)
            sim = SimFrameSource(scenario, 0, self.setup.camera_profile, clock, marker_map=self.setup.marker_map, frame_rate_hz=100.0)
            ctrl_rx = StateLink(("127.0.0.1", 0), {}, self.codec, SequenceTracker())
            cam_tx = StateLink(("127.0.0.1", 0), {"control": ctrl_rx.local_addr}, self.codec, SequenceTracker())
            captured_mon: list[bytes] = []
            from common.event_log import EventLog
            log = EventLog(Path(tmp) / "events.jsonl", clock)
            mon = MonitorLink(self.cfg, "camera0", clock, capture_list=captured_mon)
            cal_file = Path(tmp) / "persisted_cal.json"

            node = CameraNode(
                config=self.cfg,
                setup=self.setup,
                clock=clock,
                link=cam_tx,
                log=log,
                monitor=mon,
                frame_source=sim,
                camera_id=0,
                calibration_out_path=cal_file,
            )
            try:
                cal = node.start_and_calibrate()
                self.assertIsNotNone(cal)
                self.assertTrue(cal_file.exists())

                # CN-L7: frame_seq wraps past 2^32 - 5 -> 0
                node._frame_seq = (1 << 32) - 5  # noqa: SLF001
                seqs: list[int] = []
                for _ in range(8):
                    clock.advance(55_000_000)  # triggers status + newest-frame skipping (CN-L13)
                    obs = node.step_once()
                    self.assertIsNotNone(obs)
                    assert obs is not None
                    seqs.append(obs.frame_seq)
                self.assertEqual(seqs, [4294967291, 4294967292, 4294967293, 4294967294, 4294967295, 0, 1, 2])
                self.assertGreater(node._skipped_frames, 0)  # noqa: SLF001

                mon.flush()
                statuses = [
                    m for raw in captured_mon
                    if isinstance((m := self.codec.decode(raw, MonitorMessage)), MonitorMessage) and m.kind == "status"
                ]
                self.assertGreater(len(statuses), 0)
                self.assertIn("calibrated", statuses[0].payload)
                self.assertIn("frame_rate_fps", statuses[0].payload)
                self.assertIn("ball_seen", statuses[0].payload)

                # CN-L14: MonitorLink back-pressure drops without raising or blocking
                tiny_mon = MonitorLink(self.cfg, "camera0", clock, queue_len=2, capture_list=[])
                try:
                    tiny_mon._worker = None  # noqa: SLF001 — simulate stalled consumer
                    for i in range(10):
                        tiny_mon.push("status", {"calibrated": True, "i": i})
                    self.assertGreater(tiny_mon.dropped, 0)
                finally:
                    tiny_mon._stop.set()  # noqa: SLF001
            finally:
                log.close()
                mon.close()
                cam_tx.close()
                ctrl_rx.close()

    def test_invalid_setup_logs_setup_invalid_cn_l12(self) -> None:
        from camera.camera_node import main as camera_main

        with tempfile.TemporaryDirectory() as tmp:
            bad_map = Path(tmp) / "bad_map.json"
            bad_map.write_text("{not valid json", encoding="utf-8")
            rc = camera_main([
                "--sim",
                "--marker-map",
                str(bad_map),
                "--log-dir",
                tmp,
            ])
            self.assertEqual(rc, 2)
            startup_log = (Path(tmp) / "startup.jsonl").read_text(encoding="utf-8")
            self.assertIn("setup_invalid", startup_log)

    def test_reference_dataset_export_validate_replay_and_cnt7(self) -> None:
        from sim.reference_dataset import export_synthetic_reference, validate_reference_dataset
        from tools.check_timing_offset import estimate_camera_time_offset

        with tempfile.TemporaryDirectory() as tmp:
            ref_dir = Path(tmp) / "ref"
            sc = Scenario.swing(release_mm=140.0, duration_s=1.0, seed=9, setup_revision=self.setup.revision)
            export_synthetic_reference(ref_dir, sc, self.setup.marker_map, self.setup.camera_profile, num_frames_per_camera=6)
            summary = validate_reference_dataset(ref_dir)
            self.assertEqual(summary["records"], 18)

            loaded_sc = Scenario.from_reference(ref_dir)
            clock = SimClock()
            sim_playback = SimFrameSource(loaded_sc, 0, self.setup.camera_profile, clock, marker_map=self.setup.marker_map)
            fr = sim_playback.next_frame()
            self.assertIsNotNone(fr)
            assert fr is not None
            self.assertEqual(fr.image.shape, (480, 640, 3))

        # CN-T7 timing offset estimation across 3 cameras (clean vs 2 ms biased)
        sc2 = Scenario.swing(release_mm=140.0, duration_s=1.0, seed=4, setup_revision=self.setup.revision)
        from common.camera_model import CameraModel
        from common.messages import BallObservation
        obs_by_cam: dict[int, list[Observation]] = {0: [], 1: [], 2: []}
        for i in range(40):
            t_ns = sc2.t0_ns + i * 10_000_000
            b3 = sc2.ball(t_ns)
            assert b3 is not None
            for cid in (0, 1, 2):
                m = CameraModel(sc2.calibrations[cid])
                u, v = m.project(b3)
                obs_by_cam[cid].append(Observation(
                    camera_id=cid,
                    session_id="a" * 32,
                    frame_seq=i,
                    setup_revision=self.setup.revision,
                    calibration_id=sc2.calibrations[cid].calibration_id,
                    t_exposure_ns=t_ns,
                    t_ball_sample_ns=t_ns,
                    t_spot_sample_ns=None,
                    t_readout_ns=t_ns + 6_000_000,
                    t_detected_ns=t_ns + 8_000_000,
                    t_sent_ns=t_ns + 9_000_000,
                    exposure_us=1000,
                    analogue_gain=2.0,
                    ball=BallObservation(u, v, 15.0),
                    spot=None,
                    clock_offset_ns=0,
                    synced=True,
                ))
        est_clean = estimate_camera_time_offset(2, obs_by_cam, sc2.calibrations)
        self.assertTrue(est_clean.passed)
        self.assertLessEqual(abs(est_clean.offset_ms), 0.2)

        # Inject +2.0 ms timestamp error on camera 2
        biased = [
            Observation(
                camera_id=o.camera_id,
                session_id=o.session_id,
                frame_seq=o.frame_seq,
                setup_revision=o.setup_revision,
                calibration_id=o.calibration_id,
                t_exposure_ns=o.t_exposure_ns + 2_000_000,
                t_ball_sample_ns=(o.t_ball_sample_ns + 2_000_000) if o.t_ball_sample_ns else None,
                t_spot_sample_ns=None,
                t_readout_ns=o.t_readout_ns,
                t_detected_ns=o.t_detected_ns,
                t_sent_ns=o.t_sent_ns,
                exposure_us=o.exposure_us,
                analogue_gain=o.analogue_gain,
                ball=o.ball,
                spot=None,
                clock_offset_ns=o.clock_offset_ns,
                synced=o.synced,
            )
            for o in obs_by_cam[2]
        ]
        obs_by_cam[2] = biased
        est_biased = estimate_camera_time_offset(2, obs_by_cam, sc2.calibrations)
        self.assertFalse(est_biased.passed)
        self.assertAlmostEqual(est_biased.offset_ms, 2.0, delta=0.3)


if __name__ == "__main__":
    unittest.main()
