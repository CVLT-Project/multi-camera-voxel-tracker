"""The simulated system → MonitorServer (S7 part 2 integration).

Three control test-double cameras (σ 0.5 px) → ControlNode → stand-in GalvoNodeSim on one SimClock
(memory transport); the control node and the galvo stand-in push into a MonitorServer in-process
(ServerFeed, arrival = SimClock monotonic time). Needs numpy + opencv like the control tests.
"""

import importlib.util
import tempfile
import unittest
from pathlib import Path

HAVE_DEPS = all(importlib.util.find_spec(m) for m in ("numpy", "cv2"))
HOLD_NS = 3_000_000_000


@unittest.skipUnless(HAVE_DEPS, "needs numpy and opencv-python (extra 'camera')")
class WorldToMonitorTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        from monitor.monitor_server import MonitorServer
        from sim.lockstep import Lockstep
        from sim.s1_world import T0_NS, build_world, held_swing
        from tests.control.helpers import control_config, setup_and_cals
        from tests.control.synthetic_cameras import noisy
        from tests.monitor.helpers import ServerFeed

        cfg = control_config()
        setup, _ = setup_and_cals(cfg)
        cls.tmp = tempfile.TemporaryDirectory()
        cls.server = MonitorServer(cfg, ("127.0.0.1", 0), ("127.0.0.1", 0), session_dir=Path(cls.tmp.name))
        sc = held_swing(setup.revision, t0_ns=T0_NS + HOLD_NS, duration_s=6.0)
        ctrl_feed = ServerFeed(cls.server, "control", "", None)
        w = build_world(cfg, setup, transport="memory", scenario=sc, cameras=(0, 1, 2),
                        camera_factory=noisy(0.5), start_before_ns=HOLD_NS, monitor=ctrl_feed)
        ctrl_feed.session_id, ctrl_feed.clock = w.control.session_id, w.clock
        w.galvo.monitor = ServerFeed(cls.server, "galvo", w.galvo.session_id, w.clock)
        Lockstep(w.clock, w.participants()).run(sc.t0_ns + 6_000_000_000)
        w.close()
        cls.world = w
        cls.view = cls.server.view(w.clock.mono())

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
