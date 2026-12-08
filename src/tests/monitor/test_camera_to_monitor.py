"""Camera node → real MonitorLink → MonitorServer (S7 part 1 integration; F-VLT-34, F-VLT-37, F-VLT-40).

Needs numpy + opencv like the other camera tests; skipped without them.
"""

import importlib.util
import tempfile
import threading
import time
import unittest
from pathlib import Path

HAVE_CAMERA_DEPS = all(importlib.util.find_spec(m) for m in ("numpy", "cv2"))


@unittest.skipUnless(HAVE_CAMERA_DEPS, "needs numpy and opencv-python (extra 'camera')")
class CameraToMonitorTest(unittest.TestCase):
    def test_camera_shown_on_monitor(self) -> None:
        from camera.camera_node import CameraNode
        from camera.sim_camera import SimFrameSource
        from common.event_log import EventLog
        from common.monitor_link import MonitorLink
        from common.sim_clock import SimClock
        from monitor.monitor_server import MonitorServer
        from sim.scenario import Scenario
        from tests.camera.helpers import (ControlPorts, load_config, load_marker_map, load_profile, load_setup,
                                          new_session)

        profile, marker_map = load_profile(), load_marker_map()
        ctrl = ControlPorts()
        cam_tx = ctrl.sender()
        session = new_session()
        with tempfile.TemporaryDirectory() as tmp:
            # The server reads continuously in its own thread, as on the laptop: a socket read only
            # after the run overflows its receive buffer and loses the last datagrams.
            server = MonitorServer(load_config("camera0"), ("127.0.0.1", 0), ("127.0.0.1", 0),
                                   session_dir=Path(tmp))
            serving = threading.Thread(target=server.serve_forever, daemon=True)
            serving.start()
            cfg = load_config("camera0", monitor_host=f"127.0.0.1:{server.udp_address[1]}")
            setup = load_setup(cfg)
            clock = SimClock(t0=1_000_000_000)
            scenario = Scenario.swing(release_mm=130.0, duration_s=2.0, seed=5, t0_ns=clock.now(),
                                      setup_revision=setup.revision)
            log = EventLog(Path(tmp) / "events.jsonl", clock, max_mb=50)
            mon = MonitorLink(cfg, "camera0", clock, session)
            source = SimFrameSource(scenario, 0, profile, clock, marker_map=marker_map, frame_rate_hz=100.0)
            node = CameraNode(cfg, setup, clock, cam_tx, log, mon, profile=profile, marker_map=marker_map,
                              session_id=session, frame_source=source, camera_id=0)
            try:
                node.start_and_calibrate()
                for _ in range(110):                                  # > 1 s of sim time: health is due (1 Hz)
                    node.step_once()
                deadline = time.monotonic() + 3.0
                while time.monotonic() < deadline:
                    cam = server.view(time.monotonic_ns())["nodes"]["camera0"]
                    if {"status", "health", "image"} <= set(cam["latest"]) and "Observation" in cam["mirror"]:
                        break
                    time.sleep(0.05)
                view = server.view(time.monotonic_ns())
                cam = view["nodes"]["camera0"]
                self.assertLessEqual({"status", "health", "image"}, set(cam["latest"]))
                self.assertIn("Observation", cam["mirror"])
                self.assertIn("CameraCalibration", cam["mirror"])
                self.assertEqual(cam["session_id"], session)
                self.assertFalse(cam["stale"])
                self.assertFalse(cam["incomplete"])
                self.assertEqual(view["rejected"], {})
                # Finding S7-1 (slice log): SimFrameSource returns a frame before its t_readout_ns on the
                # SimClock, so every simulated Observation has t_detected < t_readout. Excluded here until
                # the camera team fixes the simulator; every other check must stay quiet.
                checks = {i["check"] for i in view["incidents"] if i["node"] == "camera0"}
                self.assertEqual(checks - {"timestamp_order"}, set())
            finally:
                mon.close()
                log.close()
                cam_tx.close()
                ctrl.close()
                server.shutdown()
                serving.join(2)
                server.close()


if __name__ == "__main__":
    unittest.main()
