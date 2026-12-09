"""TargetBuilder (F-VLT-5/22, A-1) and the interim ModeMachine (D-32, F-VLT-11/30/33/35)."""

from __future__ import annotations

import math
import unittest

from common.galvo_model import GalvoModel
from common.messages import MAX_LOOP_DATAGRAM_BYTES, GalvoStatus, MessageCodec, Purpose
from control.mode_machine import Facts, Mode, ModeMachine
from control.predictor import Kinematic
from control.target_builder import TargetBuilder
from control.validity_gate import CamStatus
from tests.control.helpers import MS, T0, RecordingLog, control_config, sim_clock

B, NB, A = CamStatus.PRESENT_BALL, CamStatus.PRESENT_NO_BALL, CamStatus.ABSENT


class TargetBuilderTest(unittest.TestCase):
    def setUp(self) -> None:
        self.clock = sim_clock()
        self.tb = TargetBuilder(control_config(), "a" * 32, "b" * 64, self.clock)
        self.model = GalvoModel.nominal((400.0, 400.0, 400.0))
        self.tb.model = self.model
        self.k = Kinematic((200.0, 200.0, 150.0), (100.0, 0.0, 0.0), (0.0, 0.0, -50.0), T0 + 5 * MS)

    def test_track_times_and_expiry(self) -> None:
        t = self.tb.track(self.k, T0, t_source=T0 - 15 * MS, laser=True, epoch=3)
        self.assertEqual(t.t_place_ns, T0 + 5 * MS)
        self.assertEqual(t.t_valid_until_ns, T0 + 5 * MS + 10 * MS + 2 * MS)        # t_place + period + g
        self.assertEqual((t.purpose, t.laser_on, t.arm_epoch), (Purpose.TRACK, True, 3))
        self.assertEqual(t.mirror, self.model.command(self.k.p))
        t = self.tb.track(self.k, T0, t_source=T0 - 35 * MS, laser=True, epoch=3)
        self.assertEqual(t.t_valid_until_ns, T0 + 10 * MS)                          # source + 45 ms
        self.assertIsNone(self.tb.track(self.k, T0, t_source=T0 - 40 * MS, laser=True, epoch=3))
        self.assertEqual(self.tb.misses, 1)

    def test_idle_and_static(self) -> None:
        codec = MessageCodec()
        idle = self.tb.idle(T0, epoch=2)
        self.assertEqual((idle.purpose, idle.laser_on), (Purpose.IDLE, False))
        self.assertEqual(idle.mirror, self.model.command((200.0, 200.0, 200.0)))
        self.assertEqual(idle.t_valid_until_ns - idle.t_place_ns, 12 * MS)
        st = self.tb.static((0.31, -0.12), T0, Purpose.CHECK, True, 4, dwell_ms=250)
        self.assertEqual((st.mirror, st.mirror_rate, st.mirror_accel), ((0.31, -0.12), (0.0, 0.0), (0.0, 0.0)))
        self.assertEqual(st.t_valid_until_ns - st.t_place_ns, 250 * MS)
        self.assertEqual(st.seq, idle.seq + 1)
        self.tb._seq = 0xFFFFFFFF                                                    # noqa: SLF001
        self.assertEqual(self.tb.idle(T0).seq, 0xFFFFFFFF)
        self.assertEqual(self.tb.idle(T0).seq, 0)
        for t in (idle, st, self.tb.track(self.k, T0, T0, True, 1)):
            self.assertLessEqual(len(codec.encode(t)), MAX_LOOP_DATAGRAM_BYTES)

    def test_mirror_rate_and_accel_follow_the_path(self) -> None:
        """c + ċ·dt + ½c̈·dt² (what the galvo node outputs) stays on the model's command of the path."""
        t = self.tb.track(self.k, T0, T0, True, 1)
        p, v, a = self.k.p, (900.0, -400.0, 300.0), (0.0, 0.0, -9810.0)
        c, rate, acc = self.tb.mirror(p, v, a)
        for dt in (0.005, 0.0125):
            q = tuple(pi + vi * dt + 0.5 * ai * dt * dt for pi, vi, ai in zip(p, v, a))
            want = self.model.command(q)
            got = tuple(ci + ri * dt + 0.5 * ai * dt * dt for ci, ri, ai in zip(c, rate, acc))
            ray = self.model.beam(*got)
            self.assertLess(GalvoModel.line_distance(ray, q), 0.05, (dt, want, got))   # mm at the ball
        self.assertTrue(all(math.isfinite(x) for x in (*t.mirror_rate, *t.mirror_accel)))

    def test_without_model(self) -> None:
        self.tb.model = None
        self.assertEqual(self.tb.idle(T0).mirror, (0.0, 0.0))
        with self.assertRaises(ValueError):
            self.tb.track(self.k, T0, T0, True, 1)


def galvo(kill: bool) -> GalvoStatus:
    return GalvoStatus("c" * 32, "b" * 64, 0, None, T0, False, "kill_switch" if kill else "not_armed",
                       kill, T0, True, 0)


class ModeMachineTest(unittest.TestCase):
    def setUp(self) -> None:
        self.log = RecordingLog()
        self.mm = ModeMachine(control_config(), self.log)
        self.t = 0

    def step(self, cams, ball=True, galvo_status=None, dt_ms=10):
        self.t += dt_ms * MS
        return self.mm.step(Facts(T0 + self.t, self.t, True, dict(enumerate(cams)), ball, galvo_status))

    def arm(self):
        self.assertIs(self.step((B, B, B)).mode, Mode.READY)
        for _ in range(199):
            self.assertIs(self.step((B, B, B)).mode, Mode.READY)
        d = self.step((B, B, B))
        self.assertIs(d.mode, Mode.TRACKING)
        return d

    def test_start_ready_tracking(self) -> None:
        self.assertIs(self.step((A, A, B)).mode, Mode.START)
        d = self.arm()
        self.assertEqual((d.epoch, d.laser_allowed, d.purpose, d.degraded), (1, True, Purpose.TRACK, False))
        names = [e[0] for e in self.log.events]
        self.assertIn("armed", names)
        self.assertEqual(names.count("mode_change"), 2)

    def test_degraded_and_ball_loss(self) -> None:
        self.arm()
        d = self.step((B, B, NB))
        self.assertTrue(d.degraded and d.laser_allowed)
        for _ in range(50):                                       # 0.5 s: only one camera sees the ball
            d = self.step((B, NB, NB))
            self.assertIs(d.mode, Mode.TRACKING)
            self.assertFalse(d.laser_allowed)
        d = self.step((B, B, NB))
        self.assertTrue(d.laser_allowed)
        self.assertEqual(d.epoch, 1)                              # no re-arming
        for _ in range(102):                                      # lost for more than 1 s
            d = self.step((B, NB, NB))
        self.assertIs(d.mode, Mode.SAFE)
        self.assertEqual(self.mm.events[-1]["name"], "disarmed")
        mm2 = ModeMachine(control_config())
        self.mm = mm2
        self.t = 0
        self.arm()
        self.assertIs(self.step((B, A, A)).mode, Mode.SAFE)       # < 2 present → SAFE at once

    def test_kill_switch_and_dry_run(self) -> None:
        self.arm()
        d = self.step((B, B, B), galvo_status=galvo(True))
        self.assertIs(d.mode, Mode.SAFE)
        self.assertFalse(d.laser_allowed)
        self.assertIs(self.step((B, B, B), galvo_status=galvo(True)).mode, Mode.SAFE)
        self.assertIs(self.step((B, B, B), galvo_status=galvo(False)).mode, Mode.READY)
        self.mm = ModeMachine(control_config(dry_run="laser_disabled"))
        self.t = 0
        d = self.arm()
        self.assertFalse(d.laser_allowed)
        self.assertEqual(d.reason, "dry_run_laser")


if __name__ == "__main__":
    unittest.main()
