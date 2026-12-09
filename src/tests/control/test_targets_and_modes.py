"""TargetBuilder (F-VLT-5/22, A-1) and the interim ModeMachine (D-32, F-VLT-11/30/33/35)."""

from __future__ import annotations

import dataclasses
import math
import unittest
from typing import NamedTuple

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


def galvo(kill: bool = False, laser_on: bool = False, reason: str | None = None, synced: bool = True,
          session: str = "c" * 32) -> GalvoStatus:
    off = None if laser_on else (reason or ("kill_switch" if kill else "not_armed"))
    return GalvoStatus(session, "b" * 64, 0, 7, T0 + 10 * MS, laser_on, off, kill, T0, synced, 0)


class _Out(NamedTuple):
    ok: bool
    reason: str | None
    model: object = None
    residual_mm: float | None = 1.0


class _Eff(NamedTuple):
    alarm: str | None = None
    watchdog_expired: bool = False


OK, CHECK_FAIL, SCAN_FAIL = _Out(True, None), _Out(False, "check_error"), _Out(False, "residual")


class ModeMachineTest(unittest.TestCase):
    """Full rule set (block 4, D-48 … D-51): F-VLT-8/11/13/21/25/26/28/30/31/35/41/42."""

    def setUp(self) -> None:
        self.log = RecordingLog()
        self.mm = ModeMachine(control_config(), self.log)
        self.t = 0
        self.cal_valid = True

    def step(self, cams=(B, B, B), ball=True, g="default", dt_ms=10, t_applied=None, **kw):
        """`g`: the galvo status, by default fresh with the laser on in the laser modes; its
        t_applied_ns is this slot (the galvo has applied one of our targets) unless `t_applied`."""
        self.t += dt_ms * MS
        g = galvo(laser_on=self.mm.mode in (Mode.CALIBRATING_GALVO, Mode.ARMING_CHECK, Mode.TRACKING)) \
            if g == "default" else g
        if g is not None:
            g = dataclasses.replace(g, t_applied_ns=T0 + self.t if t_applied is None else t_applied)
        kw.setdefault("galvo_cal_valid", self.cal_valid)
        return self.mm.step(Facts(T0 + self.t, self.t, True, dict(enumerate(cams)), ball, g, **kw))

    def to_check(self, laser: bool = True):
        """READY, then ARMING_CHECK once ≥ 2 cameras have seen the ball for 2 s (seen in START counts)."""
        for _ in range(201):
            d = self.step()
            if d.mode is Mode.ARMING_CHECK:
                break
            self.assertIs(d.mode, Mode.READY)
        self.assertIs(d.mode, Mode.ARMING_CHECK)
        self.assertEqual(self.mm.request, "start_check")
        self.assertEqual((d.purpose, d.laser_allowed), (Purpose.CHECK, laser))
        return d

    def arm(self):
        c = self.to_check()
        d = self.step(check=OK)
        self.assertIs(d.mode, Mode.TRACKING)
        self.assertEqual(d.epoch, c.epoch + 1)
        return d

    def names(self):
        return [e[0] for e in self.log.events]

    def test_start_ready_check_tracking(self) -> None:
        self.assertIs(self.step((A, A, B)).mode, Mode.START)                    # < 2 cameras
        self.assertIs(self.step(g=None).mode, Mode.START)                        # no galvo status
        self.assertIs(self.step(g=galvo(synced=False)).mode, Mode.START)
        self.assertIs(self.step(g=dataclasses.replace(galvo(), applied_target_seq=None)).mode, Mode.START)
        self.assertIs(self.step(g=galvo(), t_applied=T0).mode, Mode.START)      # applied before our start
        d = self.arm()
        self.assertEqual((d.epoch, d.laser_allowed, d.purpose, d.degraded), (2, True, Purpose.TRACK, False))
        self.assertIn("armed", self.names())
        self.assertEqual(self.names().count("mode_change"), 3)

    def test_ready_needs_ball_seen_continuously(self) -> None:
        self.step()
        for _ in range(150):
            self.step()
        self.step((B, NB, NB))                                                   # interruption restarts the 2 s
        for _ in range(200):
            self.assertIs(self.step().mode, Mode.READY)
        self.assertIs(self.step().mode, Mode.ARMING_CHECK)

    def test_start_without_calibration_scans(self) -> None:
        self.cal_valid = False
        d = self.step()
        self.assertEqual((d.mode, d.purpose, d.laser_allowed, d.epoch), (Mode.CALIBRATING_GALVO, Purpose.SCAN, True, 1))
        self.assertEqual(self.mm.request, "start_scan")
        self.cal_valid = True
        self.assertIs(self.step(scan=OK).mode, Mode.READY)
        self.assertEqual(self.mm.scan_failures, 0)

    def test_failed_scan_retries_after_laser_off_then_safe(self) -> None:
        self.cal_valid = False
        self.step()
        d = self.step(scan=SCAN_FAIL)
        self.assertEqual((d.mode, d.laser_allowed, d.reason), (Mode.CALIBRATING_GALVO, False, "scan_restart"))
        self.assertEqual(self.mm.request, "abort")
        d = self.step(g=galvo(laser_on=True))                                    # still on: wait
        self.assertFalse(d.laser_allowed)
        d = self.step(g=galvo(laser_on=False))                                   # off: second attempt
        self.assertEqual((self.mm.request, d.laser_allowed, d.epoch), ("start_scan", True, 2))
        d = self.step(scan=_Out(False, "search_timeout"))
        self.assertEqual((d.mode, d.reason), (Mode.SAFE, "galvo_scan_exhausted"))
        self.assertIn("diagnostic", self.names())
        for _ in range(300):                                                    # no further scan until restart
            self.assertIs(self.step(g=galvo()).mode, Mode.SAFE)

    def test_watchdog_expiry_fails_the_scan_not_an_alarm(self) -> None:
        self.cal_valid = False
        self.step()
        d = self.step(effect=_Eff(watchdog_expired=True))
        self.assertIs(d.mode, Mode.CALIBRATING_GALVO)
        self.assertEqual(self.mm.scan_failures, 1)
        self.assertFalse(d.latched)

    def test_failed_check_starts_a_scan(self) -> None:
        self.to_check()
        d = self.step(check=CHECK_FAIL)
        self.assertEqual((d.mode, d.laser_allowed), (Mode.CALIBRATING_GALVO, False))
        self.assertIn("check_failed", self.names())
        d = self.step(g=galvo(laser_on=False))
        self.assertEqual((self.mm.request, d.laser_allowed), ("start_scan", True))

    def test_degraded_and_ball_loss(self) -> None:
        e = self.arm().epoch
        d = self.step((B, B, NB))
        self.assertTrue(d.degraded and d.laser_allowed)
        for _ in range(50):                                                     # 0.5 s: only one camera sees it
            d = self.step((B, NB, NB))
            self.assertIs(d.mode, Mode.TRACKING)
            self.assertFalse(d.laser_allowed)
        d = self.step((B, B, NB))
        self.assertTrue(d.laser_allowed)
        self.assertEqual(d.epoch, e)                                            # no re-arming
        for _ in range(102):                                                    # lost for more than 1 s
            d = self.step((B, NB, NB))
        self.assertEqual((d.mode, d.reason), (Mode.SAFE, "ball_lost"))
        self.assertIn("disarmed", self.names())
        self.mm, self.t = ModeMachine(control_config()), 0
        self.arm()
        self.assertEqual(self.step((B, A, A)).mode, Mode.SAFE)                  # < 2 present → SAFE at once

    def test_kill_switch_and_dry_run(self) -> None:
        self.arm()
        d = self.step(g=galvo(kill=True))
        self.assertEqual((d.mode, d.laser_allowed), (Mode.SAFE, False))
        self.assertIs(self.step(g=galvo(kill=True)).mode, Mode.SAFE)
        self.assertIs(self.step(g=galvo()).mode, Mode.READY)                     # released, not latched
        for dry, why in (("laser_disabled", "dry_run_laser"), ("galvo_disabled", "dry_run_galvo")):
            self.mm, self.t, self.cal_valid = ModeMachine(control_config(dry_run=dry)), 0, False
            self.to_check(laser=False)                                           # no calibration: no scan
            d = self.step()                                                      # check skipped (D-51)
            self.assertEqual((d.mode, d.laser_allowed, d.reason), (Mode.TRACKING, False, why))

    def test_kill_held_at_start_stays_unarmed(self) -> None:
        for _ in range(10):
            d = self.step(g=galvo(kill=True))
        self.assertEqual((d.mode, d.reason), (Mode.START, "kill_switch"))

    def test_alarm_latches_until_kill_cycled(self) -> None:
        self.arm()
        d = self.step(effect=_Eff(alarm="aiming_error"))
        self.assertEqual((d.mode, d.latched, d.reason), (Mode.SAFE, True, "latched"))
        self.assertEqual(self.mm.latch, {"cause": "aiming_error", "t_ns": str(T0 + self.t)})  # §11.1 status
        for _ in range(50):
            self.assertIs(self.step(g=galvo()).mode, Mode.SAFE)                  # faults gone, still latched
        self.step(g=galvo(kill=True))
        d = self.step(g=galvo())
        self.assertFalse(d.latched)
        self.assertIsNone(self.mm.latch)
        self.assertIs(d.mode, Mode.READY)
        self.assertIn("latch_cleared", self.names())

    def test_watchdog_while_tracking_is_an_alarm(self) -> None:
        self.arm()
        d = self.step(effect=_Eff(watchdog_expired=True))
        self.assertEqual((d.mode, d.latched), (Mode.SAFE, True))

    def test_three_faults_in_window_latch(self) -> None:
        for i in range(3):
            self.arm()
            d = self.step(g=galvo(kill=True))
            self.assertEqual(d.latched, i == 2, i)
            if i < 2:
                self.assertIs(self.step(g=galvo()).mode, Mode.READY)
        self.assertIs(self.step(g=galvo()).mode, Mode.SAFE)

    def test_galvo_faults(self) -> None:
        self.arm()
        self.assertEqual(self.step(g=galvo(reason="timeout")).reason, "galvo_timeout")      # target timeout
        self.mm, self.t = ModeMachine(control_config()), 0
        self.step(galvo_new_session=True)                                       # the galvo's first session
        self.arm()
        self.assertEqual(self.step(g=galvo(laser_on=True, session="d" * 32), galvo_new_session=True).reason,
                         "galvo_restart")
        self.mm, self.t = ModeMachine(control_config()), 0
        self.step(galvo_new_session=True)                                       # first session: not a restart
        self.arm()
        self.assertEqual(self.step(g=None).reason, "galvo_status_lost")
        self.mm, self.t = ModeMachine(control_config()), 0
        self.arm()
        self.assertEqual(self.step(g=galvo(laser_on=True, synced=False)).reason, "galvo_unsynced")
        self.mm, self.t = ModeMachine(control_config()), 0
        self.arm()
        self.assertEqual(self.step(g=galvo(reason="link_error")).reason, "galvo_link_error")   # F-VLT-15


if __name__ == "__main__":
    unittest.main()
