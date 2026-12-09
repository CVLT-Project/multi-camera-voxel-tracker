"""The simulated system → MonitorServer (S7 part 2 integration).

Three control test-double cameras (σ 0.5 px) → ControlNode → stand-in GalvoNodeSim on one SimClock
(memory transport); the cameras, the control node and the galvo stand-in push into a MonitorServer
in-process (ServerFeed, arrival = SimClock monotonic time). Needs numpy + opencv like the control tests.
"""

import importlib.util
import statistics
import tempfile
import unittest
from pathlib import Path

HAVE_DEPS = all(importlib.util.find_spec(m) for m in ("numpy", "cv2"))
HOLD_NS = 3_000_000_000


def watched_world(tmp: str, seconds: float = 6.0, on_slot=None, config: dict | None = None, **camera_faults):
    """Run the held swing with every node pushing into one MonitorServer; returns (server, world).
    `on_slot(server, world)` is called after every control step; `config`: control_config overrides."""
    from monitor.monitor_server import MonitorServer
    from sim.lockstep import Lockstep
    from sim.s1_world import T0_NS, build_world, held_swing
    from tests.control.helpers import control_config, setup_and_cals
    from tests.control.synthetic_cameras import noisy
    from tests.monitor.helpers import ServerFeed

    cfg = control_config(**(config or {}))
    setup, _ = setup_and_cals(cfg)
    server = MonitorServer(cfg, ("127.0.0.1", 0), ("127.0.0.1", 0), session_dir=Path(tmp))
    sc = held_swing(setup.revision, t0_ns=T0_NS + HOLD_NS, duration_s=seconds)
    ctrl_feed = ServerFeed(server, "control", "", None)
    w = build_world(cfg, setup, transport="memory", scenario=sc, cameras=(0, 1, 2),
                    camera_factory=noisy(0.5, **camera_faults), start_before_ns=HOLD_NS, monitor=ctrl_feed)
    ctrl_feed.session_id, ctrl_feed.clock = w.control.session_id, w.clock
    w.galvo.monitor = ServerFeed(server, "galvo", w.galvo.session_id, w.clock)
    for cam in w.cameras:
        cam.monitor = ServerFeed(server, f"camera{cam.camera_id}", cam.session_id, w.clock)
    ls = Lockstep(w.clock, w.participants())
    if on_slot is not None:
        ls.after.append(lambda who, now: on_slot(server, w) if who is w.driver else None)
    ls.run(sc.t0_ns + int(seconds * 1e9))
    w.close()
    return server, w


@unittest.skipUnless(HAVE_DEPS, "needs numpy and opencv-python (extra 'camera')")
class WorldToMonitorTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.tmp = tempfile.TemporaryDirectory()
        cls.server, cls.world = watched_world(cls.tmp.name)
        cls.view = cls.server.view(cls.world.clock.mono())

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.close()
        cls.tmp.cleanup()

    def test_control_and_galvo_live(self) -> None:
        """F-VLT-34: mode, aiming error, hit rate, galvo and laser state on the laptop."""
        ctl, glv = self.view["nodes"]["control"], self.view["nodes"]["galvo"]
        self.assertFalse(ctl["stale"] or glv["stale"])
        self.assertFalse(ctl["incomplete"] or glv["incomplete"])
        s = ctl["latest"]["status"]
        self.assertEqual(s["mode"], "TRACKING")
        self.assertIsNone(s["latch"])
        self.assertLess(s["aiming_error_mm"], 50.0)
        self.assertGreater(s["hit_rate_run"], 0.8)
        self.assertTrue(glv["latest"]["status"]["laser_on"])
        self.assertEqual(ctl["highlights"], {})
        self.assertEqual(glv["highlights"], {})
        self.assertEqual(self.view["rejected"], {})

    def test_events_from_the_run(self) -> None:
        """D-60: the mode changes and the run start are kept in order, newest first."""
        names = [e["name"] for e in self.view["events"] if e["node"] == "control"]
        self.assertIn("run_start", names)
        self.assertIn("armed", names)
        self.assertLess(names.index("run_start"), names.index("armed"))

    def test_fused_position_drawn_on_the_detection(self) -> None:
        """F-VLT-38: with a correct setup drawn and detected ball agree (< 1 px in the 320 × 240 image; medians
        measured 0.2–0.3 px, max 0.8 px)."""
        for c in range(3):
            f = self.view["nodes"][f"camera{c}"]["fused"]
            self.assertEqual(f["match"], "frame", c)
            self.assertIsNotNone(f["aim"])
            self.assertLess(f["offset_px"], 1.0, c)

    def test_laptop_chain_equals_the_control_nodes(self) -> None:
        """D-66: ChainStats recomputed on the laptop from the mirror stream and the slot records equals the
        control node's own, for the session and the current run (F-VLT-39)."""
        chain = self.view["chain"]
        for window in ("session", "run"):
            self.assertEqual(chain[window], self.world.control.chain.snapshot(window), window)
        self.assertGreater(chain["session"]["stages"]["end_to_end"]["count"], 500)
        self.assertGreater(chain["run"]["stages"]["end_to_end"]["count"], 100)          # run started at release

    def test_no_incident_in_a_healthy_run(self) -> None:
        """D-68: every cross-node check runs on the whole world (scan-free start, arming, tracking, a run)
        and none fires — no false alarm from the monitor."""
        self.assertEqual(self.view["incident_counts"], {})


@unittest.skipUnless(HAVE_DEPS, "needs numpy and opencv-python (extra 'camera')")
class MisaimedGalvoTest(unittest.TestCase):
    def test_alarm_and_recomputation_agree(self) -> None:
        """F-VLT-26 / T6: the galvo is knocked ≈ 80 mm off once tracking runs; the control node raises the
        aiming-error alarm and latches, the laptop's recomputation agrees (no `missed_alarm`), the laser
        never burns without a request."""
        from common.galvo_model import GalvoModel
        knocked = []

        def knock(server, w) -> None:
            if not knocked and w.control.last.decision.mode.value == "TRACKING":
                knocked.append(True)
                n = w.rig.truth
                w.rig.truth = GalvoModel(n.origin, n.R, n.scale, (n.offset[0] + 0.03, n.offset[1]), n.spacing,
                                         (400.0, 400.0, 400.0))

        with tempfile.TemporaryDirectory() as tmp:
            server, w = watched_world(tmp, seconds=3.0, on_slot=knock)
            view = server.view(w.clock.mono())
            server.close()
        alarms = [e for e in view["events"] if e["name"] == "alarm" and e["reason"] == "aiming_error"]
        self.assertTrue(alarms)
        self.assertEqual(view["nodes"]["control"]["latest"]["status"]["latch"]["cause"], "aiming_error")
        self.assertNotIn("missed_alarm", view["incident_counts"])
        self.assertNotIn("laser_without_request", view["incident_counts"])


@unittest.skipUnless(HAVE_DEPS, "needs numpy and opencv-python (extra 'camera')")
class WrongCalibrationVisibleTest(unittest.TestCase):
    def test_shifted_camera_is_off(self) -> None:
        """F-VLT-38: camera 1 announces a calibration 5 px off (accepted, valid ID). Its image shows the drawn
        ball beside the detection (median > 1 px in the 320 × 240 image, ≈ 0.3 px with a correct setup).
        Finding S7-2: the fusion spreads the error — camera 2 shows ≈ the same offset, camera 0 ≈ 0.4 px —
        so "the other two match" of the acceptance text does not hold in this geometry; not asserted."""
        seen: dict[int, dict[int, float]] = {0: {}, 1: {}, 2: {}}      # camera → frame_seq → offset

        def sample(server, w) -> None:
            nodes = server.view(w.clock.mono())["nodes"]
            for c in range(3):
                f, img = nodes[f"camera{c}"]["fused"], nodes[f"camera{c}"]["latest"].get("image")
                if f is not None and f["match"] == "frame" and f["offset_px"] is not None:
                    seen[c][img["frame_seq"]] = f["offset_px"]

        with tempfile.TemporaryDirectory() as tmp:
            server, _ = watched_world(tmp, seconds=4.0, on_slot=sample, c1={"announced_cx_shift_px": 5.0})
            server.close()
        median = {c: statistics.median(v.values()) for c, v in seen.items()}
        self.assertTrue(all(len(v) >= 30 for v in seen.values()), {c: len(v) for c, v in seen.items()})
        self.assertGreater(median[1], 1.0, median)                  # 5 px sensor = 2.5 px in the image
        self.assertLess(median[0], 0.7, median)
