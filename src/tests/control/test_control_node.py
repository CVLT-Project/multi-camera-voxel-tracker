"""ControlNode slot behaviour and the S1 walking skeleton (§11 S1 acceptance, D-28 … D-36).

Camera sources (user, 2026-12-09):
- the camera team's `CameraNodeSim`, unchanged, for ONE camera (`CameraNodeSimTest`); their
  simulator can not yet run several cameras on one clock — `test_three_camera_node_sims_on_one_clock`
  is an expected failure that turns into an "unexpected success" once they fix it;
- the control team's test double `synthetic_cameras` for everything that needs two or three cameras.
"""

from __future__ import annotations

import math
import unittest

from common.messages import MessageCodec, Purpose, Target
from sim.camera_node_sim import CameraNodeSim, MessageFaults
from sim.lockstep import Lockstep
from sim.replay import Replay, errors, percentile
from sim.s1_world import (PathScenario, StillScenario, T0_NS, build_world, camera_node_sim_factory,
                          held_swing)
from tests.camera.helpers import RecordingMonitor
from tests.control.helpers import MS, control_config, setup_and_cals
from tests.control.synthetic_cameras import SyntheticFaults, noisy, synthetic_factory

HOLD_NS = 3_000_000_000


def run_world(w, until, hook=None):
    ls = Lockstep(w.clock, w.participants())
    if hook is not None:
        ls.after.append(hook)
    ls.run(until)
    return ls


class ControlNodeTest(unittest.TestCase):
    def setUp(self) -> None:
        self.cfg = control_config()
        self.setup, _ = setup_and_cals(self.cfg)

    def test_target_every_slot_every_mode(self) -> None:
        monitor = RecordingMonitor()
        w = build_world(self.cfg, self.setup, monitor=monitor, cameras=(),
                        scenario=held_swing(self.setup.revision, t0_ns=T0_NS + HOLD_NS))
        run_world(w, w.clock.now() + 500 * MS)                                 # 50 slots without cameras
        targets = [MessageCodec().decode(p, Target) for k, p in monitor.pushed if k == "Target"]
        self.assertEqual(len(targets), 50)
        self.assertEqual([t.seq for t in targets], list(range(50)))
        self.assertTrue(all(t.purpose is Purpose.IDLE and not t.laser_on for t in targets))
        self.assertEqual(w.control.modes.mode.value, "START")
        self.assertGreaterEqual(len(w.galvo.applied), 49)
        w.close()

    def test_rejects_counted_and_slot_record(self) -> None:
        monitor = RecordingMonitor()
        faults = {0: SyntheticFaults(duplicate_every_n=5, corrupt_every_n=7),
                  2: SyntheticFaults(setup_revision="3" * 64)}                  # a camera of another installation
        w = build_world(self.cfg, self.setup, monitor=monitor, cameras=(0, 1, 2),
                        camera_factory=synthetic_factory(faults), start_before_ns=HOLD_NS,
                        scenario=held_swing(self.setup.revision, t0_ns=T0_NS + HOLD_NS))
        run_world(w, w.clock.now() + 3_000 * MS)
        rej = w.control.rejected
        self.assertGreater(rej["duplicate"], 0)
        self.assertGreater(rej["format"], 0)
        self.assertGreater(rej["calibration_refused"], 0)
        slots = monitor.kinds("slot")
        self.assertEqual(len(slots), 300)
        last = slots[-1]
        self.assertEqual({d["reason"] for d in last["discarded"] if d["camera_id"] == 2}, {"setup_mismatch"})
        self.assertEqual([u["camera_id"] for u in last["used"]], [0, 1])
        self.assertEqual(last["mode"], "TRACKING")
        self.assertIsNotNone(last["ball"])
        self.assertIsNotNone(last["prediction"])
        self.assertEqual(last["target_seq"], 299)
        status = monitor.kinds("status")[-1]
        self.assertTrue(status["degraded"])
        self.assertEqual(status["camera_status"]["2"]["reason"], "setup_mismatch")
        self.assertIn("armed", [e["name"] for e in monitor.kinds("event")])
        w.close()


class CameraNodeSimTest(unittest.TestCase):
    """The camera team's CameraNodeSim, unchanged, feeding the control node."""

    def setUp(self) -> None:
        self.cfg = control_config()
        self.setup, _ = setup_and_cals(self.cfg)
        self.sc = held_swing(self.setup.revision, t0_ns=T0_NS + HOLD_NS, duration_s=3.0)

    def test_one_camera_node_sim_over_udp(self) -> None:
        faults = {0: MessageFaults(duplicate_every_n=5, corrupt_every_n=7)}
        w = build_world(self.cfg, self.setup, transport="udp", scenario=self.sc, cameras=(0,),
                        camera_factory=camera_node_sim_factory(faults), start_before_ns=HOLD_NS)
        rec = []
        run_world(w, self.sc.t0_ns + 2_000 * MS, lambda who, now: rec.append(w.control.last) if who is w.driver else None)
        w.close()
        self.assertEqual(len(rec), 500)
        self.assertGreater(w.control.counts["observation_in"], 400)
        self.assertGreater(w.control.rejected["duplicate"], 0)                  # faults of their simulator
        self.assertGreater(w.control.rejected["format"], 0)
        last = rec[-1]
        self.assertEqual(last.gate.status[0].value, "present_ball")
        self.assertEqual((last.gate.excluded[1], last.gate.excluded[2]), ("no_data", "no_data"))
        self.assertIsNone(last.fix)                                              # one camera: no 3-D position
        self.assertEqual(last.decision.mode.value, "START")                      # needs ≥ 2 cameras present
        self.assertEqual(len({r.target.seq for r in rec}), len(rec))             # still one Target per slot
        self.assertTrue(all(r.target.purpose is Purpose.IDLE and not r.target.laser_on for r in rec))
        self.assertGreaterEqual(len(w.galvo.applied), len(rec) - 1)

    @unittest.expectedFailure
    def test_three_camera_node_sims_on_one_clock(self) -> None:
        """Known limitation, camera team to fix: three CameraNodeSims on one shared SimClock.

        `run(until)` blocks and moves the shared clock itself, so the three simulators run one after
        another: once the first has covered the window, the clock is past `until` for the other two,
        which send no frames. Expected: the control node finds ≥ 2 cameras usable. Fails today; when
        the camera team's fix lands this reports an unexpected success — then drop the decorator.
        """
        world = build_world(self.cfg, self.setup, transport="memory", scenario=self.sc, cameras=())
        links = world.control.links
        net = links.observation._sock._net                                     # noqa: SLF001 — the world's network
        peers = {"observation": links.observation.local_addr, "calibration": links.calibration.local_addr}
        sims = [CameraNodeSim(self.sc, cid, net.link(("camera", cid), peers), world.clock,
                              setup_revision=self.setup.revision) for cid in (0, 1, 2)]
        until = self.sc.t0_ns + 1_000 * MS
        for sim in sims:                                                         # as their API intends
            sim.run(until)
        world.control.step(0, until)
        usable = world.control.last.gate.usable
        world.close()
        self.assertGreaterEqual(len(usable), 2, f"usable cameras: {sorted(usable)}")


class S1EndToEndTest(unittest.TestCase):
    """Three cameras (control test double) → loopback UDP → ControlNode → UDP → stand-in GalvoNodeSim."""

    def setUp(self) -> None:
        self.cfg = control_config()
        self.setup, _ = setup_and_cals(self.cfg)

    def _world(self, faults=None, seconds: float = 6.0):
        sc = held_swing(self.setup.revision, t0_ns=T0_NS + HOLD_NS, duration_s=seconds)
        w = build_world(self.cfg, self.setup, transport="udp", scenario=sc, cameras=(0, 1, 2),
                        camera_factory=synthetic_factory(faults), start_before_ns=HOLD_NS)
        return w, sc

    def test_s1_walking_skeleton(self) -> None:
        w, sc = self._world()
        rec = []
        run_world(w, sc.t0_ns + 6_000 * MS, lambda who, now: rec.append(w.control.last) if who is w.driver else None)
        w.close()
        modes = [r.decision.mode.value for r in rec]
        self.assertIn(modes[0], ("START", "READY"))                              # READY once 2 cameras are validated
        first_check, first_tracking = modes.index("ARMING_CHECK"), modes.index("TRACKING")
        self.assertAlmostEqual(first_check, 200, delta=3)                       # ≥ 2 cameras see the ball for 2 s
        self.assertLessEqual(first_tracking - first_check, 100)                 # F-VLT-31: check ≤ 1 s (≈ 70 ms)
        self.assertEqual(modes[first_check:first_tracking], ["ARMING_CHECK"] * (first_tracking - first_check))
        self.assertEqual(len(rec), len({r.target.seq for r in rec}))             # one Target per slot
        self.assertTrue(all(r.t_slot % (10 * MS) == 0 for r in rec))             # on the 10 ms grid
        errs = [math.dist(r.fix.position, sc.ball(r.fix.t_fuse)) for r in rec if r.fix is not None]
        self.assertLessEqual(max(errs), 10.0)                                    # F-VLT-3
        on = [a for a in w.galvo.applied if a.laser_on]
        self.assertGreater(len(on), 0.9 * (len(rec) - first_tracking - 2))
        self.assertTrue(all(a.t_applied_ns < a.target.t_valid_until_ns for a in w.galvo.applied))
        self.assertEqual(dict(w.control.rejected), {})

    def test_faults_and_moved_camera(self) -> None:
        w, sc = self._world({0: SyntheticFaults(duplicate_every_n=4, corrupt_every_n=9)})
        ls = run_world(w, sc.t0_ns + 1_000 * MS)
        self.assertGreater(w.control.rejected["duplicate"], 0)
        self.assertGreater(w.control.rejected["format"], 0)
        self.assertEqual(w.control.last.decision.mode.value, "TRACKING")
        w.cameras[1].faults.invalid_calibration = True                           # OQ-18 option 1: camera 1 moved
        ls.run(w.clock.now() + 30 * MS)
        r = w.control.last
        self.assertEqual(r.gate.excluded.get(1), "calibration_invalid")
        self.assertTrue(r.decision.degraded)
        self.assertTrue(r.target.laser_on)                                       # tracking goes on, degraded
        w.close()


class ReplayAccuracyTest(unittest.TestCase):
    """F-VLT-3 resting positions and F-VLT-4 / NF-VLT-35 prediction share (D-33), control test double."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.cfg = control_config()
        cls.setup, _ = setup_and_cals(cls.cfg)
        cls.t0 = T0_NS + HOLD_NS
        sc = held_swing(cls.setup.revision, release_mm=130.0, t0_ns=cls.t0, duration_s=10.0)
        cls.report = Replay(cls.cfg, cls.setup, sc, noisy(0.5), cameras=(0, 1, 2), start_before_ns=HOLD_NS).run()

    def test_prediction_swinging_p99_within_4mm(self) -> None:
        swing_from = self.t0 + 500 * MS
        place = percentile(errors(self.report, "place", swing_from), 99)
        h45 = percentile(errors(self.report, "45", swing_from), 99)
        rel_place = percentile(errors(self.report, "place", self.t0, swing_from), 99)
        rel_45 = percentile(errors(self.report, "45", self.t0, swing_from), 99)
        print(f"\n  D-33 prediction p99 (σ 0.5 px): swinging {place:.2f} mm (real horizons), {h45:.2f} mm (45 ms); "
              f"release {rel_place:.2f} / {rel_45:.2f} mm (reported, not gated)")
        self.assertLessEqual(place, 4.0)
        self.assertLessEqual(h45, 4.0)

    def test_line_and_circle(self) -> None:
        def line(t):                                       # 400 mm/s along the floor diagonal
            s = 50.0 + 400.0 * t / math.sqrt(2.0)
            return (s, s, 150.0)

        def circle(t):                                     # r 150 mm, 450 mm/s (1350 mm/s² ≤ NF-VLT-1)
            a = 3.0 * t
            return (200.0 + 150.0 * math.cos(a), 200.0 + 150.0 * math.sin(a), 150.0)

        base = held_swing(self.setup.revision, t0_ns=self.t0)
        for name, path, dur in (("line", line, 1.0), ("circle", circle, 6.0)):
            sc = PathScenario(path, t0_ns=self.t0, duration_s=dur, release_mm=0.0, seed=1,
                              calibrations=base.calibrations)
            rep = Replay(self.cfg, self.setup, sc, noisy(0.5), cameras=(0, 1, 2)).run()
            p99 = percentile(errors(rep, "place", self.t0 + 300 * MS), 99)
            print(f"\n  D-33 {name}: prediction p99 {p99:.2f} mm")
            self.assertLessEqual(p99, 4.0, name)

    def test_resting_positions_any_pair(self) -> None:
        base = held_swing(self.setup.revision, t0_ns=self.t0)
        for pos in ((200.0, 200.0, 150.0), (100.0, 300.0, 80.0), (300.0, 120.0, 250.0), (150.0, 150.0, 40.0)):
            for cams in ((0, 1, 2), (0, 1), (0, 2), (1, 2)):
                sc = StillScenario(pos, t0_ns=self.t0, duration_s=0.5, release_mm=0.0, seed=1,
                                   calibrations=base.calibrations)
                rep = Replay(self.cfg, self.setup, sc, noisy(0.5), cameras=cams).run()
                errs = errors(rep, "fix")
                self.assertTrue(errs, (pos, cams))
                self.assertLessEqual(max(errs), 10.0, (pos, cams))

    def test_replay_is_deterministic(self) -> None:
        sc = held_swing(self.setup.revision, t0_ns=self.t0, duration_s=2.0)
        a = Replay(self.cfg, self.setup, sc, noisy(0.5), cameras=(0, 1, 2), start_before_ns=HOLD_NS).run()
        b = Replay(self.cfg, self.setup, sc, noisy(0.5), cameras=(0, 1, 2), start_before_ns=HOLD_NS).run()
        self.assertEqual(len(a.slots), 500)
        self.assertEqual(a.decisions(), b.decisions())


if __name__ == "__main__":
    unittest.main()
