"""Debug option `laser_safety_shutdown` (user, 2026-12-16): false = no automatic laser switch-off.

The kill switch, `dry_run = laser_disabled` and every data check stay; the option is operational (not
in `setup_revision`). Control node: ModeMachine keeps the laser allowed once it was allowed, idle
targets keep it, event `laser_safety_shutdown_off`, field in the status. Galvo stand-in: no timeout,
no switch-off at expiry, no epoch block.
"""

from __future__ import annotations

import dataclasses
import tomllib
import unittest

import tests.control.test_targets_and_modes as tm
from common.config import Config, ConfigError
from common.galvo_model import GalvoModel
from common.messages import Purpose
from control.mode_machine import Facts, Mode, ModeMachine
from control.target_builder import TargetBuilder
from control.validity_gate import CamStatus
from sim.galvo_node_sim import GalvoNodeSim
from sim.lockstep import Lockstep, MemoryNetwork
from sim.s1_world import T0_NS, build_world, held_swing
from tests.camera.helpers import CONFIG_PATH, load_config, load_setup
from tests.control.helpers import MS, T0, RecordingLog, control_config, setup_and_cals, sim_clock
from tests.control.synthetic_cameras import noisy

B, NB = CamStatus.PRESENT_BALL, CamStatus.PRESENT_NO_BALL
DEBUG = {"laser_safety_shutdown": False}


class ConfigKeyTest(unittest.TestCase):
    def test_default_true_operational_and_checked(self) -> None:
        data = tomllib.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        data.pop("laser_safety_shutdown", None)
        self.assertIs(Config.parse(data, "control").get("laser_safety_shutdown"), True)         # default
        self.assertIs(load_config("control").get("laser_safety_shutdown"), False)                # config.toml: debug
        self.assertIs(control_config().get("laser_safety_shutdown"), True)                       # tests: on
        on, off = load_setup(control_config()), load_setup(control_config(**DEBUG))
        self.assertEqual(on.revision, off.revision)                                              # not in the hash
        with self.assertRaises(ConfigError) as ctx:
            control_config(laser_safety_shutdown="no")
        self.assertEqual(ctx.exception.key, "laser_safety_shutdown")


class ModeMachineOptionTest(unittest.TestCase):
    def setUp(self) -> None:
        self.make(**DEBUG)

    def make(self, **keys) -> None:
        self.log = RecordingLog()
        self.mm = ModeMachine(control_config(**keys), self.log)
        self.t = 0
        self.cal_valid = True

    def step(self, cams=(B, B, B), g="default", **kw):
        self.t += 10 * MS
        g = tm.galvo(laser_on=self.mm.mode in (Mode.CALIBRATING_GALVO, Mode.ARMING_CHECK, Mode.TRACKING)) \
            if g == "default" else g
        if g is not None:
            g = dataclasses.replace(g, t_applied_ns=T0 + self.t)
        kw.setdefault("galvo_cal_valid", self.cal_valid)
        return self.mm.step(Facts(T0 + self.t, self.t, True, dict(enumerate(cams)), True, g, **kw))

    def arm(self):
        for _ in range(202):
            d = self.step()
            if d.mode is Mode.ARMING_CHECK:
                break
        d = self.step(check=tm.OK)
        self.assertIs(d.mode, Mode.TRACKING)
        return d

    def test_ball_loss_and_safe_keep_the_laser(self) -> None:
        self.arm()
        modes = []
        for _ in range(150):                                                     # lost for 1.5 s
            d = self.step((B, NB, NB))
            modes.append(d.mode)
            self.assertTrue(d.laser_allowed)
        self.assertIn(Mode.SAFE, modes)                                          # modes and faults unchanged
        self.assertIn(("safety_fault", "ball_lost"), [(e[0], e[1].get("reason")) for e in self.log.events])
        self.assertTrue(self.step((A := CamStatus.ABSENT, A, A)).laser_allowed)  # SAFE, cameras gone: still on
        self.make()                                                              # option on: off as before
        self.arm()
        for _ in range(150):
            d = self.step((B, NB, NB))
            self.assertFalse(d.laser_allowed)

    def test_kill_switch_still_switches_off(self) -> None:
        self.arm()
        d = self.step(g=tm.galvo(kill=True))
        self.assertEqual((d.mode, d.laser_allowed), (Mode.SAFE, False))
        d = self.step(g=tm.galvo())                                              # released: READY, laser off
        self.assertEqual((d.mode, d.laser_allowed), (Mode.READY, False))

    def test_dry_run_still_never_allows_the_laser(self) -> None:
        self.make(dry_run="laser_disabled", **DEBUG)
        for _ in range(400):
            self.assertFalse(self.step().laser_allowed)

    def test_scan_restart_still_waits_for_laser_off(self) -> None:
        self.cal_valid = False
        self.assertTrue(self.step().laser_allowed)                               # scan, laser on
        d = self.step(scan=tm.SCAN_FAIL)
        self.assertEqual((d.laser_allowed, d.reason), (False, "scan_restart"))


class GalvoStandInOptionTest(unittest.TestCase):
    def setUp(self) -> None:
        self.setup, _ = setup_and_cals()

    def galvo(self, **keys):
        cfg = control_config(**keys)
        clock = sim_clock()
        net = MemoryNetwork()
        ctrl = net.link(("control", 5030), {"target": ("galvo", 5020)})
        g = GalvoNodeSim(cfg, net.link(("galvo", 5020), {"galvo_status": ("control", 5030)}), clock,
                         self.setup.revision)
        tb = TargetBuilder(cfg, "a" * 32, self.setup.revision, clock)
        tb.model = GalvoModel.nominal(cfg.get("cube_size_mm"))
        return g, ctrl, tb, clock

    @staticmethod
    def run_for(g, clock, ms: float) -> None:
        end = clock.now() + int(ms * MS)
        while g.next_time() <= end:
            clock.advance(max(0, g.next_time() - clock.now()))
            g.step(clock.now())

    def test_no_timeout_no_expiry_no_epoch_block(self) -> None:
        g, ctrl, tb, clock = self.galvo(**DEBUG)
        t = tb.static((0.1, 0.1), clock.now(), Purpose.TRACK, True, 1, dwell_ms=12)
        ctrl.send("target", t)                                                   # first epoch of the session
        self.run_for(g, clock, 20)
        self.assertTrue(g.laser_on)                                              # not blocked
        self.run_for(g, clock, 300)                                              # silence, target expired
        self.assertTrue(g.laser_on)
        self.assertIsNone(g.laser_off_reason)
        self.assertEqual(g.current.seq, t.seq)                                   # stays on the output
        old = tb.static((0.2, 0.2), clock.now() - 50 * MS, Purpose.TRACK, True, 1, dwell_ms=12)
        ctrl.send("target", old)                                                 # data checks stay
        self.run_for(g, clock, 2)
        self.assertEqual(g.rejected["expired"], 1)
        g.kill_switch_pressed = True                                             # kill switch stays
        self.run_for(g, clock, 2)
        self.assertEqual((g.laser_on, g.laser_off_reason), (False, "kill_switch"))
        g.kill_switch_pressed = False
        ctrl.send("target", tb.static((0.1, 0.1), clock.now(), Purpose.TRACK, False, 1, dwell_ms=12))
        self.run_for(g, clock, 2)                                                # a laser-off target acts
        self.assertEqual((g.laser_on, g.laser_off_reason), (False, "not_armed"))

    def test_option_on_keeps_the_rules(self) -> None:
        g, ctrl, tb, clock = self.galvo()
        ctrl.send("target", tb.static((0.1, 0.1), clock.now(), Purpose.TRACK, True, 1, dwell_ms=12))
        self.run_for(g, clock, 20)
        self.assertEqual((g.laser_on, g.laser_off_reason), (False, "not_armed"))   # first epoch blocked
        self.run_for(g, clock, 200)
        self.assertEqual(g.laser_off_reason, "timeout")


class _Monitor:
    def __init__(self) -> None:
        self.pushed: list[tuple[str, object]] = []

    def push(self, kind: str, payload: object) -> None:
        self.pushed.append((kind, payload))

    def close(self, timeout_s: float = 2.0) -> None:
        pass


class ControlNodeOptionTest(unittest.TestCase):
    """End to end: three cameras → ControlNode → galvo stand-in; two cameras lose their calibration
    after tracking started → SAFE; with the option off the laser stays on through idle targets."""

    def run_world(self, **keys):
        cfg = control_config(**keys)
        setup, _ = setup_and_cals(cfg)
        hold = 6_000_000_000
        sc = held_swing(setup.revision, t0_ns=T0_NS + hold, duration_s=6.0)
        mon = _Monitor()
        w = build_world(cfg, setup, transport="memory", scenario=sc, cameras=(0, 1, 2),
                        camera_factory=noisy(0.5), start_before_ns=hold, monitor=mon)
        rec = []

        def after(who, now):
            if who is not w.driver:
                return
            rec.append((w.control.last, w.galvo.laser_on))
            tracking = [r for r, _ in rec if r.decision.mode is Mode.TRACKING]
            if len(tracking) == 50:
                for cam in w.cameras[1:]:
                    cam.faults.invalid_calibration = True
        ls = Lockstep(w.clock, w.participants())
        ls.after.append(after)
        ls.run(w.clock.now() + 11_000_000_000)
        w.close()
        return w, rec, mon

    def test_idle_targets_keep_the_laser_and_it_is_reported(self) -> None:
        w, rec, mon = self.run_world(**DEBUG)
        safe = [(r, on) for r, on in rec if r.decision.mode is Mode.SAFE]
        self.assertGreater(len(safe), 50)
        self.assertTrue(all(r.target.laser_on and r.target.purpose is Purpose.IDLE for r, _ in safe[1:]))
        self.assertTrue(all(on for _, on in safe[5:]))                           # galvo stand-in keeps it on
        events = [p["name"] for k, p in mon.pushed if k == "event"]
        self.assertEqual(events.count("laser_safety_shutdown_off"), 1)
        status = [p for k, p in mon.pushed if k == "status"]
        self.assertIs(status[-1]["laser_safety_shutdown"], False)
        w, rec, mon = self.run_world()                                           # option on: off in SAFE
        safe = [(r, on) for r, on in rec if r.decision.mode is Mode.SAFE]
        self.assertGreater(len(safe), 50)
        self.assertFalse(any(r.target.laser_on for r, _ in safe))
        self.assertFalse(safe[-1][1])
        self.assertNotIn("laser_safety_shutdown_off", [p["name"] for k, p in mon.pushed if k == "event"])
        self.assertIs([p for k, p in mon.pushed if k == "status"][-1]["laser_safety_shutdown"], True)


if __name__ == "__main__":
    unittest.main()
