"""End-to-end hardware-free CameraNode + CameraNodeSim tests over loopback UDP, on the shared package."""

from __future__ import annotations

import json
import socket
import tempfile
import time
import unittest
from pathlib import Path

from camera.camera_node import CameraNode
from camera.sim_camera import SimFrameSource
from common.event_log import EventLog
from common.messages import CameraCalibration, MessageCodec, MonitorMessage, Observation
from common.monitor_link import MonitorLink
from common.sim_clock import SimClock
from common.trace_pin import TracePin
from sim.camera_node_sim import CameraNodeSim, MessageFaults
from sim.scenario import Scenario
from tests.camera.helpers import (
    ControlPorts,
    RecordingMonitor,
    load_config,
    load_marker_map,
    load_profile,
    load_setup,
    new_session,
)


def read_events(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


class CameraNodeE2ETests(unittest.TestCase):
    def setUp(self) -> None:
        self.cfg = load_config("camera0")
        self.setup = load_setup(self.cfg)
        self.profile = load_profile()
        self.marker_map = load_marker_map()
        self.codec = MessageCodec()

    def make_node(self, clock, frame_source, link, log, monitor, camera_id: int, **kw) -> CameraNode:
        return CameraNode(
            load_config(f"camera{camera_id}"), self.setup, clock, link, log, monitor,
            profile=self.profile, marker_map=self.marker_map, session_id=new_session(),
            frame_source=frame_source, camera_id=camera_id, **kw,
        )

    def sim_source(self, scenario, camera_id: int, clock) -> SimFrameSource:
        return SimFrameSource(scenario, camera_id, self.profile, clock, marker_map=self.marker_map, frame_rate_hz=100.0)

    def test_camera_node_calibrate_stream_sync_move_and_monitor(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            clock = SimClock()
            scenario = Scenario.swing(release_mm=130.0, duration_s=4.0, seed=7, t0_ns=clock.now(), setup_revision=self.setup.revision)
            sim = self.sim_source(scenario, 0, clock)
            ctrl = ControlPorts()
            cam_tx = ctrl.sender()
            log_path = Path(tmp) / "events.jsonl"
            log = EventLog(log_path, clock, max_mb=50)
            mon = RecordingMonitor()
            trace = TracePin(None, clock=clock)
            node = self.make_node(clock, sim, cam_tx, log, mon, 0, trace_pin=trace)
            try:
                cal = node.start_and_calibrate()
                self.assertIsNotNone(cal)
                self.assertTrue(node.calibrated)

                # CameraCalibration arrives on the calibration port, never on the observation port (D-1)
                self.assertIn("camera0", ctrl.calibration.drain(CameraCalibration, now=clock.now()).latest)

                for _ in range(10):
                    self.assertIsNotNone(node.step_once())
                obs_drain = ctrl.observation.drain(Observation, now=clock.now())
                self.assertIn("camera0", obs_drain.latest)
                self.assertEqual(obs_drain.rejected["field"], 0)
                self.assertTrue(obs_drain.latest["camera0"].synced)
                self.assertIsNotNone(obs_drain.latest["camera0"].ball)
                self.assertEqual(obs_drain.latest["camera0"].calibration_id, cal.calibration_id)

                clock.set_sync(False, offset_ns=800_000)
                obs_unsynced = node.step_once()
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
                self.assertEqual(len(trace.pulses), node.observations_sent)

                # Monitor images ≤ 320 × 240 and ≤ 40 kB base64; mirror copies of every sent message
                images = mon.kinds("image")
                self.assertGreater(len(images), 0)
                for img in images:
                    self.assertLessEqual(img["width"], 320)
                    self.assertLessEqual(img["height"], 240)
                    self.assertLessEqual(len(img["jpeg_b64"]), 40_000)
                mirrors = [p for _, p in mon.pushed if isinstance(p, bytes)]
                self.assertEqual(len(mirrors), node.observations_sent + node.calibrations_sent)
                self.assertTrue(any(e["name"] == "camera_moved" for e in mon.kinds("event")))
            finally:
                log.close()
                cam_tx.close()
                ctrl.close()
            self.assertIn("camera_moved", [e["kind"] for e in read_events(log_path)])

    def test_camera_node_sim_udp_with_faults(self) -> None:
        clock = SimClock()
        scenario = Scenario.swing(release_mm=130.0, duration_s=1.0, seed=2, t0_ns=clock.now(), setup_revision=self.setup.revision)
        ctrl = ControlPorts()
        sim_tx = ctrl.sender()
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
            res = ctrl.observation.drain(Observation, now=clock.now())
            self.assertIn("camera1", res.latest)
            self.assertGreater(res.rejected["format"], 0)
            self.assertGreater(res.rejected["duplicate"], 0)
            self.assertEqual(res.rejected["field"], 0)        # no CameraCalibration on the observation port
            cal = ctrl.calibration.drain(CameraCalibration, now=clock.now())
            self.assertIn("camera1", cal.latest)                 # same session as the Observations (D-2)
        finally:
            sim_tx.close()
            ctrl.close()

    def test_camera_restart_gives_new_session_and_rejoin(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            clock = SimClock()
            scenario = Scenario.swing(release_mm=120.0, duration_s=3.0, seed=11, t0_ns=clock.now(), setup_revision=self.setup.revision)
            ctrl = ControlPorts()
            tx1, tx2 = ctrl.sender(), ctrl.sender()
            log = EventLog(Path(tmp) / "restart.jsonl", clock, max_mb=50)
            mon = RecordingMonitor()
            try:
                n1 = self.make_node(clock, self.sim_source(scenario, 2, clock), tx1, log, mon, 2)
                self.assertIsNotNone(n1.start_and_calibrate())
                self.assertIsNotNone(n1.step_once())
                d1 = ctrl.observation.drain(Observation, now=clock.now())
                self.assertEqual(d1.new_sessions, ["camera2"])
                ctrl.calibration.drain(CameraCalibration, now=clock.now())

                # Node process restart: new session_id, fresh ground state, recalibrate
                n2 = self.make_node(clock, self.sim_source(scenario, 2, clock), tx2, log, mon, 2)
                self.assertNotEqual(n2.session_id, n1.session_id)
                cal2 = n2.start_and_calibrate()
                self.assertIsNotNone(cal2)
                self.assertIsNotNone(n2.step_once())
                d2 = ctrl.observation.drain(Observation, now=clock.now())
                self.assertEqual(d2.new_sessions, ["camera2"])
                self.assertEqual(d2.latest["camera2"].session_id, n2.session_id)
                n2.announce_calibration()                         # after the new session is adopted (D-2)
                c2 = ctrl.calibration.drain(CameraCalibration, now=clock.now())
                self.assertEqual(c2.latest["camera2"].session_id, n2.session_id)
            finally:
                log.close()
                tx1.close()
                tx2.close()
                ctrl.close()

    def test_camera_node_cli_sim_flag_runs_without_hardware(self) -> None:
        from camera.camera_node import main as camera_main

        with tempfile.TemporaryDirectory() as tmp:
            rc = camera_main(["--sim", "--camera-id", "0", "--frames", "12", "--inline-pose", "--save-images",
                              "--log-dir", tmp])
            self.assertEqual(rc, 0)
            self.assertTrue((Path(tmp) / "camera0.jsonl").exists())
            self.assertTrue((Path(tmp) / "camera0_observations.jsonl").exists())
            saved_pngs = [p for p in (Path(tmp) / "frames").glob("cam0_*.png") if not p.name.endswith("_detected.png")]
            overlay_pngs = list((Path(tmp) / "frames").glob("cam0_*_detected.png"))
            self.assertEqual(len(saved_pngs), 12)
            self.assertEqual(len(overlay_pngs), 0)                # annotated copies only with --debug-markers
            dbg = Path(tmp) / "dbg"
            self.assertEqual(camera_main(["--sim", "--camera-id", "0", "--frames", "3", "--inline-pose",
                                          "--save-images", "--debug-markers", "--log-dir", str(dbg)]), 0)
            self.assertEqual(len(list((dbg / "frames").glob("cam0_*_detected.png"))), 3)

            rc_moved = camera_main(["--sim", "--camera-id", "1", "--frames", "110", "--moved-after", "3",
                                    "--inline-pose", "--log-dir", tmp])
            self.assertEqual(rc_moved, 0)
            log_text = (Path(tmp) / "camera1.jsonl").read_text(encoding="utf-8")
            self.assertIn("camera_moved", log_text)
            stored = Path(tmp) / "camera0_calibration.json"
            self.assertTrue(stored.exists())
            # The stored file passes the control team's load check (calibration_id = content hash)
            self.assertEqual(load_setup(load_config("camera0")).load_camera_calibration(stored, 0).camera_id, 0)

    def test_paced_run_records_wcet(self) -> None:
        clock = SimClock()
        scenario = Scenario.swing(release_mm=130.0, duration_s=2.0, seed=3, t0_ns=clock.now(), setup_revision=self.setup.revision)
        ctrl = ControlPorts()
        cam_tx = ctrl.sender()
        with tempfile.TemporaryDirectory() as tmp:
            log = EventLog(Path(tmp) / "events.jsonl", clock, max_mb=50)
            node = self.make_node(clock, self.sim_source(scenario, 0, clock), cam_tx, log, RecordingMonitor(), 0)
            try:
                node.run(max_frames=20)
                self.assertEqual(node.rt_loop.stats.slots, 20)
                self.assertEqual(node.observations_sent, 20)
            finally:
                log.close()
                cam_tx.close()
                ctrl.close()

    def test_sim_stage_stamps_in_order_at_frame_rate(self) -> None:
        """Finding S7-1: a simulated frame is delivered at its readout time, never before (as on the
        sensor), so exposure <= readout <= detected <= sent; exposures stay one frame period apart."""
        with tempfile.TemporaryDirectory() as tmp:
            clock = SimClock()
            scenario = Scenario.swing(release_mm=130.0, duration_s=4.0, seed=5, t0_ns=clock.now(), setup_revision=self.setup.revision)
            ctrl = ControlPorts()
            cam_tx = ctrl.sender()
            log = EventLog(Path(tmp) / "events.jsonl", clock, max_mb=50)
            node = self.make_node(clock, self.sim_source(scenario, 0, clock), cam_tx, log, RecordingMonitor(), 0)
            try:
                self.assertIsNotNone(node.start_and_calibrate())
                obs = [node.step_once() for _ in range(20)]
                for o in obs:
                    self.assertLessEqual(o.t_exposure_ns, o.t_readout_ns)
                    self.assertLess(o.t_exposure_ns, o.t_readout_ns)
                    self.assertLessEqual(o.t_readout_ns, o.t_detected_ns)
                    self.assertLessEqual(o.t_detected_ns, o.t_sent_ns)
                periods = {b.t_exposure_ns - a.t_exposure_ns for a, b in zip(obs, obs[1:])}
                self.assertEqual(periods, {10_000_000})
            finally:
                log.close()
                cam_tx.close()
                ctrl.close()

    def test_status_messages_seq_wrap_and_skipping_cn_l7_l13_l14(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            clock = SimClock()
            scenario = Scenario.swing(release_mm=130.0, duration_s=4.0, seed=5, t0_ns=clock.now(), setup_revision=self.setup.revision)
            ctrl = ControlPorts()
            cam_tx = ctrl.sender()
            log = EventLog(Path(tmp) / "events.jsonl", clock, max_mb=50)
            mon = RecordingMonitor()
            cal_file = Path(tmp) / "persisted_cal.json"
            node = self.make_node(clock, self.sim_source(scenario, 0, clock), cam_tx, log, mon, 0,
                                  calibration_out_path=cal_file)
            try:
                self.assertIsNotNone(node.start_and_calibrate())
                self.assertTrue(cal_file.exists())

                # CN-L7: frame_seq wraps past 2^32 - 5 -> 0
                node._frame_seq = (1 << 32) - 5  # noqa: SLF001
                seqs: list[int] = []
                for _ in range(8):
                    clock.advance(55_000_000)  # triggers status + newest-frame skipping (CN-L13)
                    obs = node.step_once()
                    assert obs is not None
                    seqs.append(obs.frame_seq)
                self.assertEqual(seqs, [4294967291, 4294967292, 4294967293, 4294967294, 4294967295, 0, 1, 2])
                self.assertGreater(node._skipped_frames, 0)  # noqa: SLF001

                statuses = mon.kinds("status")
                self.assertGreater(len(statuses), 0)
                for key in ("calibrated", "pose_ok", "frame_rate_fps", "ball_seen"):
                    self.assertIn(key, statuses[0])
                self.assertEqual(mon.kinds("diagnostics"), [])     # MonitorLink builds diagnostics itself
            finally:
                log.close()
                cam_tx.close()
                ctrl.close()

    def test_calibration_keys_come_from_config(self) -> None:
        """OQ-19 (v4): timeout, reprojection limit and announce period are read from Config, not constants."""
        cfg = load_config("camera0", calibration_timeout_s=4.0, calibration_max_reprojection_px=0.3,
                          calibration_announce_period_ms=200)
        clock = SimClock()
        scenario = Scenario.swing(release_mm=130.0, duration_s=0.5, seed=3, t0_ns=clock.now(), setup_revision=self.setup.revision)
        ctrl = ControlPorts()
        cam_tx = ctrl.sender()
        with tempfile.TemporaryDirectory() as tmp:
            log = EventLog(Path(tmp) / "events.jsonl", clock, max_mb=50)
            try:
                node = CameraNode(cfg, self.setup, clock, cam_tx, log, RecordingMonitor(), profile=self.profile,
                                  marker_map=self.marker_map, session_id=new_session(),
                                  frame_source=self.sim_source(scenario, 0, clock), camera_id=0)
                self.assertEqual(node._cal_timeout_ns, 4_000_000_000)
                self.assertEqual(node._cal_announce_period_ns, 200_000_000)
                self.assertEqual(node.calibrator.max_reprojection_px, 0.3)
            finally:
                log.close()
                cam_tx.close()
                ctrl.close()

    def test_real_monitor_link_receives_camera_status(self) -> None:
        """CN-L14 path through the control team's MonitorLink: valid MonitorMessages and mirrors on the wire."""
        laptop = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        laptop.bind(("127.0.0.1", 0))
        laptop.settimeout(0.2)
        cfg = load_config("camera0", monitor_host=f"127.0.0.1:{laptop.getsockname()[1]}")
        clock = SimClock(t0=1_000_000_000)
        scenario = Scenario.swing(release_mm=130.0, duration_s=2.0, seed=5, t0_ns=clock.now(), setup_revision=self.setup.revision)
        ctrl = ControlPorts()
        cam_tx = ctrl.sender()
        session = new_session()
        with tempfile.TemporaryDirectory() as tmp:
            log = EventLog(Path(tmp) / "events.jsonl", clock, max_mb=50)
            mon = MonitorLink(cfg, "camera0", clock, session)
            node = CameraNode(cfg, self.setup, clock, cam_tx, log, mon, profile=self.profile,
                              marker_map=self.marker_map, session_id=session,
                              frame_source=self.sim_source(scenario, 0, clock), camera_id=0)
            try:
                node.start_and_calibrate()
                for _ in range(30):                               # > 200 ms: one image is due (5 Hz)
                    node.step_once()
                kinds, types = set(), set()
                deadline = time.monotonic() + 3.0
                while time.monotonic() < deadline and not {"status", "image"} <= kinds:
                    try:
                        data = laptop.recv(65535)
                    except socket.timeout:
                        continue
                    msg = self.codec.decode(data)
                    if isinstance(msg, MonitorMessage):
                        self.assertEqual((msg.node, msg.session_id), ("camera0", session))
                        kinds.add(msg.kind)
                    else:
                        types.add(type(msg).__name__)
                self.assertLessEqual({"status", "image"}, kinds)
                self.assertIn("Observation", types)
            finally:
                mon.close()
                log.close()
                cam_tx.close()
                ctrl.close()
                laptop.close()

    def test_invalid_setup_logs_setup_invalid_cn_l12(self) -> None:
        from camera.camera_node import main as camera_main

        with tempfile.TemporaryDirectory() as tmp:
            bad_map = Path(tmp) / "bad_map.json"
            bad_map.write_text("{not valid json", encoding="utf-8")
            rc = camera_main(["--sim", "--marker-map", str(bad_map), "--log-dir", tmp])
            self.assertEqual(rc, 2)
            startup_log = (Path(tmp) / "startup.jsonl").read_text(encoding="utf-8")
            self.assertIn("setup_invalid", startup_log)

    def test_reference_dataset_export_validate_replay_and_cnt7(self) -> None:
        from common.camera_model import CameraModel
        from common.messages import BallObservation
        from sim.reference_dataset import export_synthetic_reference, validate_reference_dataset
        from tools.check_timing_offset import estimate_camera_time_offset

        with tempfile.TemporaryDirectory() as tmp:
            ref_dir = Path(tmp) / "ref"
            sc = Scenario.swing(release_mm=140.0, duration_s=1.0, seed=9, setup_revision=self.setup.revision)
            export_synthetic_reference(ref_dir, sc, self.marker_map, self.profile, num_frames_per_camera=6)
            summary = validate_reference_dataset(ref_dir)
            self.assertEqual(summary["records"], 18)

            loaded_sc = Scenario.from_reference(ref_dir)
            sim_playback = SimFrameSource(loaded_sc, 0, self.profile, SimClock(), marker_map=self.marker_map)
            fr = sim_playback.next_frame()
            assert fr is not None
            self.assertEqual(fr.image.shape, (480, 640, 3))

        # CN-T7 timing offset estimation across 3 cameras (clean vs 2 ms biased)
        sc2 = Scenario.swing(release_mm=140.0, duration_s=1.0, seed=4, setup_revision=self.setup.revision)
        obs_by_cam: dict[int, list[Observation]] = {0: [], 1: [], 2: []}
        for i in range(40):
            t_ns = sc2.t0_ns + i * 10_000_000
            b3 = sc2.ball(t_ns)
            assert b3 is not None
            for cid in (0, 1, 2):
                u, v = CameraModel(sc2.calibrations[cid]).project(b3)
                obs_by_cam[cid].append(Observation(
                    camera_id=cid, session_id="a" * 32, frame_seq=i, setup_revision=self.setup.revision,
                    calibration_id=sc2.calibrations[cid].calibration_id, t_exposure_ns=t_ns, t_ball_sample_ns=t_ns,
                    t_spot_sample_ns=None, t_readout_ns=t_ns + 6_000_000, t_detected_ns=t_ns + 8_000_000,
                    t_sent_ns=t_ns + 9_000_000, exposure_us=1000, analogue_gain=2.0,
                    ball=BallObservation(u, v, 15.0), spot=None, clock_offset_ns=0, synced=True, calibration_valid=True,
                ))
        est_clean = estimate_camera_time_offset(2, obs_by_cam, sc2.calibrations)
        self.assertTrue(est_clean.passed)
        self.assertLessEqual(abs(est_clean.offset_ms), 0.2)

        import dataclasses
        obs_by_cam[2] = [
            dataclasses.replace(o, t_exposure_ns=o.t_exposure_ns + 2_000_000,
                                t_ball_sample_ns=(o.t_ball_sample_ns + 2_000_000) if o.t_ball_sample_ns else None)
            for o in obs_by_cam[2]
        ]
        est_biased = estimate_camera_time_offset(2, obs_by_cam, sc2.calibrations)
        self.assertFalse(est_biased.passed)
        self.assertAlmostEqual(est_biased.offset_ms, 2.0, delta=0.3)


if __name__ == "__main__":
    unittest.main()
