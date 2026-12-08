"""MonitorServer, part 1 (F-VLT-18, F-VLT-34, F-VLT-37, F-VLT-40, NF-VLT-11; D-17 … D-26)."""

import base64
import http.client
import json
import socket
import tempfile
import threading
import time
import unittest
from pathlib import Path

from monitor.monitor_server import MonitorServer
from tests.common import fixtures as fx
from tests.monitor.helpers import (CAM_SESSION, MS, S, camera_status, config, health, image, monitor,
                                   observation)

T = 10 * S                                 # laptop arrival time of the first datagram


class MonitorServerTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.server = self.make()

    def tearDown(self) -> None:
        self.server.close()
        self.tmp.cleanup()

    def make(self, **keys) -> MonitorServer:
        return MonitorServer(config(**keys), ("127.0.0.1", 0), ("127.0.0.1", 0), session_dir=self.dir)

    def feed(self, data: bytes, t: int = T) -> None:
        self.server.feed(data, t)

    def node(self, name: str, t: int = T) -> dict:
        return self.server.view(t)["nodes"][name]

    # --- F-VLT-34: latest per node and kind -------------------------------------------------
    def test_latest_per_node_and_kind(self) -> None:
        self.feed(monitor("camera1", "status", camera_status(frame_rate_fps=97.0), seq=0))
        self.feed(monitor("camera1", "status", camera_status(frame_rate_fps=98.0), seq=1))
        self.feed(monitor("camera1", "health", health(), seq=2))
        self.feed(monitor("camera1", "image", image(), seq=3))
        cam = self.node("camera1")
        self.assertTrue(cam["seen"])
        self.assertEqual(cam["latest"]["status"]["frame_rate_fps"], 98.0)
        self.assertEqual(cam["latest"]["health"]["software_version"], "b64371e")
        self.assertEqual(cam["latest"]["image"]["frame_seq"], 1)
        self.assertEqual(cam["session_id"], CAM_SESSION)
        self.assertFalse(self.node("camera0")["seen"])
        self.assertEqual(set(self.server.view(T)["nodes"]), {"camera0", "camera1", "camera2", "control", "galvo"})
        json.dumps(self.server.view(T))                     # the view goes to the browser as JSON

    # --- D-13, F-VLT-23: mirror stream decoded by type, bad input counted ---------------------
    def test_decodes_mirror_and_counts_rejects(self) -> None:
        self.feed(observation())
        self.feed(fx.raw(fx.CAMERA_CALIBRATION))
        self.feed(fx.raw(fx.TARGET))
        self.feed(fx.raw(fx.GALVO_STATUS))
        self.assertEqual(self.node("camera1")["mirror"]["Observation"]["frame_seq"], 48213)
        self.assertIn("CameraCalibration", self.node("camera1")["mirror"])
        self.assertIn("Target", self.node("control")["mirror"])
        self.assertIn("GalvoStatus", self.node("galvo")["mirror"])
        for bad in (b"\xff\x00", b"x" * 70_000, fx.raw(fx.OBSERVATION, schema_version=2), b"[]"):
            self.feed(bad)
        self.assertEqual(self.server.view(T)["rejected"], {"format": 2, "size": 1, "version": 1})

    # --- F-VLT-40 (b): stale after 2 s --------------------------------------------------------
    def test_stale_after_2s(self) -> None:
        self.feed(monitor("camera2", "status", camera_status()))
        self.assertFalse(self.node("camera2", T + 1_900 * MS)["stale"])
        late = self.node("camera2", T + 2 * S)
        self.assertTrue(late["stale"])
        self.assertAlmostEqual(late["age_s"], 2.0)
        self.assertEqual(late["latest"]["status"]["frame_rate_fps"], 99.0)      # last values kept

    # --- F-VLT-40 (a): late connect ----------------------------------------------------------
    def test_late_connect_shows_state(self) -> None:
        diag = {"state": {"mode": "SAFE", "armed": False, "latch": {"cause": "spot_outside_cube", "t_ns": "1"},
                          "not_armed_reason": "latch", "kill_switch_pressed": False},
                "recent": [{"t_ns": str(i), "name": "alarm", "reason": f"r{i}"} for i in range(20)],
                "counts": {"alarm": 31, "latch_set": 1}}
        self.feed(monitor("control", "diagnostics", diag, seq=4711, session="a1" * 16))
        ctl = self.node("control")
        self.assertEqual(ctl["latest"]["diagnostics"]["state"]["latch"]["cause"], "spot_outside_cube")
        self.assertEqual(ctl["latest"]["diagnostics"]["state"]["not_armed_reason"], "latch")
        self.assertEqual(len(ctl["latest"]["diagnostics"]["recent"]), 20)
        self.assertFalse(ctl["incomplete"])                 # first message of a session is no gap

    # --- D-19: gaps in the monitor's own input ------------------------------------------------
    def test_monitor_seq_gap_marks_incomplete(self) -> None:
        for seq in (1, 2):
            self.feed(monitor("camera0", "status", camera_status(), seq=seq))
        self.assertFalse(self.node("camera0")["incomplete"])
        self.feed(monitor("camera0", "status", camera_status(), seq=4), T + 100 * MS)
        self.assertTrue(self.node("camera0", T + 100 * MS)["incomplete"])
        self.assertTrue(self.node("camera0", T + 1_099 * MS)["incomplete"])
        self.assertFalse(self.node("camera0", T + 1_100 * MS)["incomplete"])
        self.feed(monitor("camera0", "status", camera_status(), seq=0, session="cd" * 16), T + 2 * S)
        self.assertFalse(self.node("camera0", T + 2 * S)["incomplete"])

    def test_mirror_gap_marks_incomplete(self) -> None:
        self.feed(observation(frame_seq=10))
        self.feed(observation(frame_seq=11))
        self.assertFalse(self.node("camera1")["incomplete"])
        self.feed(observation(frame_seq=13))
        self.assertTrue(self.node("camera1")["incomplete"])
        # while incomplete, the checker gets nothing: a late Observation raises no incident
        late = observation(frame_seq=14, t_sent_ns=str(int(fx.OBSERVATION["t_readout_ns"]) + 9 * MS))
        self.feed(late, T + 10 * MS)
        self.assertEqual(self.server.view(T + 10 * MS)["incidents"], [])
        self.feed(observation(frame_seq=15, t_sent_ns=str(int(fx.OBSERVATION["t_readout_ns"]) + 9 * MS)),
                  T + 2 * S)
        self.assertEqual([i["check"] for i in self.server.view(T + 2 * S)["incidents"]], ["camera_action"])

    # --- F-VLT-18: worst pairwise offset ------------------------------------------------------
    def test_worst_pairwise_offset(self) -> None:
        self.feed(monitor("camera0", "status", camera_status(clock_offset_ns="-300000")))
        self.feed(monitor("camera1", "status", camera_status(clock_offset_ns="400000")))
        self.feed(monitor("camera2", "status", camera_status(clock_offset_ns="5000000", synced=False)))
        clock = self.server.view(T)["clock"]
        self.assertAlmostEqual(clock["worst_offset_ms"], 0.7)
        self.assertEqual(clock["pi_ms"], 1.0)
        self.assertFalse(clock["flag"])
        self.feed(monitor("camera1", "status", camera_status(clock_offset_ns="800000"), seq=1), T + 100 * MS)
        clock = self.server.view(T + 100 * MS)["clock"]
        self.assertAlmostEqual(clock["worst_offset_ms"], 1.1)
        self.assertTrue(clock["flag"])

    # --- F-VLT-37: highlights with their limits -----------------------------------------------
    def test_highlights_with_limits(self) -> None:
        self.feed(monitor("camera0", "status", camera_status(frame_rate_fps=70.0, clock_offset_ns="600000",
                                                             reprojection_px=3.0), seq=0))
        self.feed(monitor("camera0", "health", health(hwm_ms=5.0), seq=1))
        self.feed(monitor("camera1", "status", camera_status(), seq=0))
        self.feed(monitor("camera1", "health", health(), seq=1))
        hl = self.node("camera0")["highlights"]
        self.assertEqual(hl["frame_rate_fps"], {"value": 70.0, "limit": 80})
        self.assertEqual(hl["clock_offset_ms"], {"value": 0.6, "limit": 0.5})
        self.assertEqual(hl["reprojection_px"], {"value": 3.0, "limit": 2.0})
        self.assertEqual(hl["camera_action_hwm_ms"], {"value": 5.0, "limit": 4.0})
        self.assertEqual(self.node("camera1")["highlights"], {})
        self.feed(monitor("camera1", "status", camera_status(synced=False), seq=2))
        self.assertEqual(self.node("camera1")["highlights"]["synced"], {"value": False, "limit": True})

    def test_version_and_setup_mismatch(self) -> None:
        for i, name in enumerate(("camera0", "camera1", "camera2")):
            self.feed(monitor(name, "health", health(version="other" if name == "camera2" else "b64371e")))
        self.assertEqual(self.node("camera2")["highlights"]["software_version"],
                         {"value": "other", "limit": "b64371e"})
        self.assertNotIn("software_version", self.node("camera0")["highlights"])
        self.feed(monitor("camera0", "health", health(setup="0" * 64), seq=1))
        self.assertEqual(self.node("camera0")["highlights"]["setup_revision"]["value"], "0" * 64)
        self.assertNotIn("setup_revision", self.node("camera1")["highlights"])

    def test_clock_step_highlighted(self) -> None:
        self.feed(monitor("camera0", "health", health(steps=0), seq=0))
        self.assertNotIn("clock_steps", self.node("camera0")["highlights"])
        self.feed(monitor("camera0", "health", health(steps=1), seq=1))
        self.assertEqual(self.node("camera0")["highlights"]["clock_steps"], {"value": 1, "limit": 0})
        self.feed(monitor("camera0", "health", health(steps=1, stopped=True), seq=2))
        self.assertEqual(self.node("camera0")["highlights"]["clock_stopped"], {"value": True, "limit": False})

    # --- incident list -------------------------------------------------------------------------
    def test_incidents_in_view(self) -> None:
        sent = str(int(fx.OBSERVATION["t_readout_ns"]) + 6 * MS)
        self.feed(observation(t_sent_ns=sent), T + 500 * MS)
        incidents = self.server.view(T + 500 * MS)["incidents"]
        self.assertEqual(len(incidents), 1)
        inc = incidents[0]
        self.assertEqual((inc["node"], inc["check"], inc["transaction"], inc["stage"]),
                         ("camera1", "camera_action", "T1", "camera_action"))
        self.assertAlmostEqual(inc["value"], 6.0, places=3)
        self.assertEqual(inc["limit"], 4.0)
        self.assertEqual(inc["seqs"], [48213])

    # --- D-24, NF-VLT-11: session file without images -------------------------------------------
    def lines(self) -> list[dict]:
        return [json.loads(line) for line in self.server.session_file.read_text().splitlines()]

    def test_session_file_has_no_images(self) -> None:
        self.feed(monitor("camera0", "status", camera_status(), seq=0))
        self.feed(monitor("camera0", "image", image(), seq=1))
        self.feed(observation())
        self.feed(observation(frame_seq=48214, t_sent_ns=str(int(fx.OBSERVATION["t_readout_ns"]) + 6 * MS)))
        self.feed(b"garbage")
        self.server.flush()
        lines = self.lines()
        self.assertNotIn("jpeg_b64", self.server.session_file.read_text())
        kinds = [ln.get("datagram", {}).get("kind") or ln.get("datagram", {}).get("type") or next(
            k for k in ("incident", "rejected") if k in ln) for ln in lines]
        self.assertEqual(kinds, ["status", "Observation", "Observation", "incident", "rejected"])
        self.assertTrue(all("t_arrival_ns" in ln for ln in lines))
        self.assertEqual([p.name for p in self.dir.iterdir()], [self.server.session_file.name])

    def test_store_images_writes_jpeg(self) -> None:
        self.server.close()
        self.server = self.make(store_images=True)
        self.feed(monitor("camera2", "image", image(frame_seq=77), seq=0))
        self.server.flush()
        jpegs = sorted(self.dir.glob("*.jpg"))
        self.assertEqual(len(jpegs), 1)
        self.assertIn("camera2", jpegs[0].name)
        self.assertEqual(jpegs[0].read_bytes(), base64.b64decode(image()["jpeg_b64"]))
        self.assertNotIn("jpeg_b64", self.server.session_file.read_text())

    # --- D-22, D-23: HTTP page and server-sent events ---------------------------------------------
    def test_http_page_and_events(self) -> None:
        thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        thread.start()
        host, port = self.server.http_address
        conn = http.client.HTTPConnection(host, port, timeout=2)
        conn.request("GET", "/")
        page = conn.getresponse()
        self.assertEqual(page.status, 200)
        self.assertIn(b"<title>VLT Monitor</title>", page.read())
        conn.close()

        sender = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sender.sendto(monitor("camera0", "status", camera_status(frame_rate_fps=91.5)), self.server.udp_address)
        sender.close()

        events = http.client.HTTPConnection(host, port, timeout=2)
        events.request("GET", "/events")
        resp = events.getresponse()
        self.assertEqual(resp.getheader("Content-Type"), "text/event-stream")
        deadline = time.monotonic() + 1.0
        seen = False
        while time.monotonic() < deadline and not seen:
            line = resp.fp.readline()
            if line.startswith(b"data: "):
                view = json.loads(line[6:])
                seen = view["nodes"]["camera0"]["latest"].get("status", {}).get("frame_rate_fps") == 91.5
        events.close()
        self.assertTrue(seen, "the datagram did not reach the event stream within 1 s")
        self.server.shutdown()
        thread.join(2)
        self.assertFalse(thread.is_alive())


if __name__ == "__main__":
    unittest.main()
