"""Stand-in GalvoNodeSim (D-35): applies on time, never expired, timeout, epoch block, status rate."""

from __future__ import annotations

import dataclasses
import unittest

from common.galvo_model import GalvoModel
from common.messages import GalvoStatus
from control.target_builder import TargetBuilder
from sim.galvo_node_sim import GalvoNodeSim
from sim.lockstep import MemoryNetwork
from tests.control.helpers import MS, control_config, setup_and_cals, sim_clock


class GalvoNodeSimTest(unittest.TestCase):
    def setUp(self) -> None:
        self.cfg = control_config()
        self.setup, _ = setup_and_cals(self.cfg)
        self.clock = sim_clock()
        net = MemoryNetwork()
        self.ctrl = net.link(("control", 5030), {"target": ("galvo", 5020)})
        self.galvo = GalvoNodeSim(self.cfg, net.link(("galvo", 5020), {"galvo_status": ("control", 5030)}),
                                  self.clock, self.setup.revision)
        self.tb = TargetBuilder(self.cfg, "a" * 32, self.setup.revision, self.clock)
        self.tb.model = GalvoModel.nominal(self.cfg.get("cube_size_mm"))

    def run_for(self, ms: float) -> None:
        end = self.clock.now() + int(ms * MS)
        while self.galvo.next_time() <= end:
            self.clock.advance(max(0, self.galvo.next_time() - self.clock.now()))
            self.galvo.step(self.clock.now())

    def send(self, target) -> None:
        self.ctrl.send("target", target)

    def test_command_follows_rate_and_clamps_to_limits(self) -> None:
        """v8 OutputStream: c + ċ·dt + ½c̈·dt², clamped to galvo_limits (F-VLT-9)."""
        import dataclasses as dc
        t = self.tb.static((0.5, -0.5), self.clock.now(), _purpose(), False, 0, dwell_ms=500)
        t = dc.replace(t, mirror_rate=(10.0, 0.0), mirror_accel=(0.0, -40.0))
        self.assertIsNone(self.galvo.command(self.clock.now()))
        self.send(t)
        self.run_for(10)
        c = self.galvo.command(t.t_place_ns + 10 * MS)
        self.assertAlmostEqual(c[0], 0.6, places=9)
        self.assertAlmostEqual(c[1], -0.502, places=9)
        self.assertEqual(self.galvo.command(t.t_place_ns + 100 * MS), (0.8, -0.7))    # x clamped, y 0.5·40·0.01 = 0.2

    def statuses(self) -> list[GalvoStatus]:
        return list(self.ctrl.drain(GalvoStatus, self.clock.now()).latest.values())

    def test_applies_at_t_place_and_never_expired(self) -> None:
        t = self.tb.static((0.1, -0.2), self.clock.now(), _purpose(), False, 0, dwell_ms=20)
        self.send(t)
        self.run_for(4)
        self.assertEqual(self.galvo.applied, [])                       # t_place is 5 ms ahead
        self.run_for(2)
        self.assertEqual(len(self.galvo.applied), 1)
        self.assertLessEqual(abs(self.galvo.applied[0].t_applied_ns - t.t_place_ns), int(0.5 * MS))
        expired = dataclasses.replace(self.tb.idle(self.clock.now()), t_valid_until_ns=self.clock.now())
        self.send(expired)
        wrong_setup = dataclasses.replace(self.tb.idle(self.clock.now()), setup_revision="1" * 64)
        self.run_for(1)
        self.send(wrong_setup)
        self.run_for(20)
        self.assertEqual(len(self.galvo.applied), 1)
        self.assertEqual(self.galvo.rejected["expired"], 1)
        self.assertEqual(self.galvo.rejected["setup_mismatch"], 1)
        self.assertIsNone(self.galvo.current)                          # the first one expired, nothing on output

    def test_timeout_and_epoch_block(self) -> None:
        for _ in range(3):                                              # session's first epoch 0 is blocked
            self.send(self.tb.track(_k(self.clock.now()), self.clock.now(), self.clock.now(), True, 0))
            self.run_for(10)
        self.assertFalse(self.galvo.laser_on)
        self.assertEqual(self.galvo.laser_off_reason, "not_armed")
        for _ in range(3):
            self.send(self.tb.track(_k(self.clock.now()), self.clock.now(), self.clock.now(), True, 1))
            self.run_for(10)
        self.assertTrue(self.galvo.laser_on)
        self.run_for(101)                                               # control silent
        self.assertFalse(self.galvo.laser_on)
        self.assertEqual(self.galvo.laser_off_reason, "timeout")
        self.send(self.tb.track(_k(self.clock.now()), self.clock.now(), self.clock.now(), True, 1))
        self.run_for(10)
        self.assertFalse(self.galvo.laser_on)                           # epoch 1 blocked after the timeout
        self.ctrl.drain(GalvoStatus, self.clock.now())
        sent = self.galvo.statuses_sent
        self.run_for(200)
        self.assertGreaterEqual(self.galvo.statuses_sent - sent, 4)    # ≥ every 50 ms without targets

    # --- S7 part 2, D-61: what the galvo stand-in tells the monitor ----------------------------
    def with_monitor(self) -> list[tuple[str, object]]:
        pushed: list[tuple[str, object]] = []

        class Recorder:
            def push(self, kind, payload) -> None:
                pushed.append((kind, payload))

        self.galvo.monitor = Recorder()
        return pushed

    def test_status_payload_and_rate(self) -> None:
        """§11.1 `status` of the galvo node, at most 20 Hz although targets come at 100 Hz."""
        pushed = self.with_monitor()
        for _ in range(30):                                             # 300 ms of 100 Hz targets
            self.send(self.tb.static((0.25, -0.5), self.clock.now(), _purpose(), False, 0, dwell_ms=20))
            self.run_for(10)
        status = [p for k, p in pushed if k == "status"]
        self.assertLessEqual(len(status), 7)                            # ≤ 20 Hz over 300 ms (+1 at start)
        self.assertGreaterEqual(len(status), 5)
        s = status[-1]
        self.assertEqual(set(s), {"laser_on", "laser_off_reason", "kill_switch_pressed", "blocked_epoch",
                                  "target_age_ms", "mirror", "underruns", "synced", "clock_offset_ns"})
        self.assertEqual(s["mirror"], [0.25, -0.5])
        self.assertFalse(s["laser_on"])
        self.assertEqual(s["laser_off_reason"], "not_armed")
        self.assertEqual(s["underruns"], 0)
        self.assertLess(s["target_age_ms"], 11.0)
        self.assertIsInstance(s["clock_offset_ns"], str)

    def test_target_records(self) -> None:
        """§11.1 `target_record`: one per received Target, sent once its fate is known (D-61)."""
        pushed = self.with_monitor()
        applied = self.tb.static((0.1, 0.1), self.clock.now(), _purpose(), False, 0, dwell_ms=20)
        self.send(applied)
        self.run_for(10)
        wrong = dataclasses.replace(self.tb.idle(self.clock.now()), setup_revision="1" * 64)
        self.send(wrong)
        self.run_for(1)
        first = self.tb.static((0.2, 0.2), self.clock.now(), _purpose(), False, 0, dwell_ms=20)
        self.send(first)
        self.run_for(1)                                                 # accepted, its t_place 5 ms ahead
        newer = self.tb.static((0.3, 0.3), self.clock.now(), _purpose(), False, 0, dwell_ms=20)
        self.send(newer)                                                # replaces `first` before it was played
        self.run_for(20)
        records = {p["target_seq"]: p for k, p in pushed if k == "target_record"}
        self.assertEqual(set(records), {applied.seq, wrong.seq, first.seq, newer.seq})
        a = records[applied.seq]
        self.assertTrue(a["accepted"])
        self.assertIsNone(a["reject_reason"])
        self.assertEqual(a["control_session_id"], applied.session_id)
        self.assertLessEqual(abs(int(a["t_applied_ns"]) - applied.t_place_ns), int(0.5 * MS))
        self.assertEqual(a["t_place_ns"], str(applied.t_place_ns))
        self.assertFalse(a["laser_on"])
        self.assertEqual((records[wrong.seq]["accepted"], records[wrong.seq]["reject_reason"]),
                         (False, "setup_mismatch"))
        self.assertIsNone(records[wrong.seq]["t_applied_ns"])
        self.assertTrue(records[first.seq]["accepted"])
        self.assertIsNone(records[first.seq]["t_applied_ns"])            # never played: a miss (F-VLT-39)
        self.assertIsNotNone(records[newer.seq]["t_applied_ns"])


def _purpose():
    from common.messages import Purpose
    return Purpose.SCAN


def _k(t):
    from control.predictor import Kinematic
    return Kinematic((200.0, 200.0, 150.0), (0.0, 0.0, 0.0), (0.0, 0.0, 0.0), t)


if __name__ == "__main__":
    unittest.main()
