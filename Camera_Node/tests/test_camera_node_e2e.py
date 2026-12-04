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
                "--log-dir",
                tmp,
            ])
            self.assertEqual(rc, 0)
            self.assertTrue((Path(tmp) / "camera0.jsonl").exists())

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


if __name__ == "__main__":
    unittest.main()
