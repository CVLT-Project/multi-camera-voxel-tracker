"""ChainStats (F-VLT-39, NF-VLT-18) and SessionRecorder with replay (F-VLT-32, NF-VLT-22) — block 6."""

from __future__ import annotations

import dataclasses
import tempfile
import unittest
from pathlib import Path

from common.messages import GalvoStatus, MessageCodec, Observation, Target
from control.chain_stats import ChainStats
from control.session_recorder import SessionRecorder, read_records
from sim.lockstep import Lockstep
from sim.replay import replay_recording
from sim.s1_world import T0_NS, build_world, held_swing
from tests.common import fixtures as fx
from tests.control.helpers import MS, control_config, setup_and_cals
from tests.control.synthetic_cameras import noisy

HOLD_NS = 3_000_000_000


def obs(cid: int, seq: int, t_exp: int, readout=6, sent=10) -> Observation:
    o = MessageCodec().decode(fx.raw(fx.OBSERVATION), Observation)
    return dataclasses.replace(o, camera_id=cid, frame_seq=seq, t_exposure_ns=t_exp, t_readout_ns=t_exp + readout * MS,
                               t_detected_ns=t_exp + (sent - 1) * MS, t_sent_ns=t_exp + sent * MS)


def target(seq: int, t_created: int) -> Target:
    t = MessageCodec().decode(fx.raw(fx.TARGET), Target)
    return dataclasses.replace(t, seq=seq, t_created_ns=t_created, t_place_ns=t_created + 5 * MS)


def status(seq: int | None, t_applied: int) -> GalvoStatus:
    g = MessageCodec().decode(fx.raw(fx.GALVO_STATUS), GalvoStatus)
    return dataclasses.replace(g, applied_target_seq=seq, t_applied_ns=t_applied)


class ChainStatsTest(unittest.TestCase):
    def update(self, c: ChainStats, i: int, t0: int, sent=10) -> None:
        o = {0: obs(0, i, t0, sent=sent), 1: obs(1, i, t0 + 2 * MS, sent=sent)}
        t_rx = t0 + 20 * MS
        c.add(o, {0: t_rx, 1: t_rx}, t_rx, target(i, t_rx + 1 * MS))
        c.applied(status(i, t_rx + 6 * MS))

    def test_stages_add_up_to_end_to_end(self) -> None:
        c = ChainStats()
        self.update(c, 1, T0_NS)
        s = c.snapshot("session")["stages"]
        self.assertEqual(s["end_to_end"]["mean"], 26.0)                         # exposure → applied
        chain = sum(s[k]["mean"] for k in ("camera_input", "camera_action", "to_control", "control_action", "to_galvo"))
        self.assertAlmostEqual(chain, 26.0, places=6)
        self.assertEqual((s["camera_input"]["mean"], s["camera_action"]["mean"], s["to_control"]["mean"],
                          s["control_action"]["mean"], s["to_galvo"]["mean"]), (6.0, 4.0, 10.0, 1.0, 5.0))
        self.assertEqual(s["camera1/to_control"]["mean"], 8.0)                  # per camera
        self.assertAlmostEqual(sum(c.snapshot("session")["shares"].values()), 1.0, places=3)

    def test_same_frame_counted_once_and_unapplied(self) -> None:
        c = ChainStats()
        o = {0: obs(0, 5, T0_NS), 1: obs(1, 5, T0_NS)}
        c.add(o, {0: T0_NS + 20 * MS, 1: T0_NS + 20 * MS}, 0, target(1, T0_NS + 21 * MS))
        c.add(o, {0: T0_NS + 30 * MS, 1: T0_NS + 30 * MS}, 0, target(2, T0_NS + 31 * MS))   # no new frame
        c.applied(status(2, T0_NS + 36 * MS))
        c.applied(status(1, T0_NS + 300 * MS))
        snap = c.snapshot("session")
        self.assertEqual(snap["stages"].get("end_to_end", {"count": 0})["count"], 0)
        self.assertEqual(snap["not_applied"], 1)

    def test_delay_in_one_stage_shows_only_there(self) -> None:
        """F-VLT-39: + 5 ms in camera_action moves that stage and end_to_end, nothing else."""
        a, b = ChainStats(), ChainStats()
        for i in range(100):
            self.update(a, i, T0_NS + i * 10 * MS)
            self.update(b, i, T0_NS + i * 10 * MS, sent=15)
        sa, sb = a.snapshot("session")["stages"], b.snapshot("session")["stages"]
        self.assertAlmostEqual(sb["camera_action"]["mean"] - sa["camera_action"]["mean"], 5.0)
        self.assertAlmostEqual(sb["to_control"]["mean"] - sa["to_control"]["mean"], -5.0)   # rx time fixed here
        for k in ("camera_input", "control_action", "to_galvo"):
            self.assertEqual(sa[k]["mean"], sb[k]["mean"], k)

    def test_windows_runs_and_deadline(self) -> None:
        c = ChainStats()
        for i in range(300):                                                    # 3 s of updates
            self.update(c, i, T0_NS + i * 10 * MS)
        self.assertEqual(c.snapshot("1s")["stages"]["end_to_end"]["count"], 101)
        c.start_run()
        self.assertEqual(c.snapshot("run")["stages"], {})
        o = {0: obs(0, 999, T0_NS + 4000 * MS), 1: obs(1, 999, T0_NS + 4000 * MS)}
        c.add(o, {0: T0_NS + 4040 * MS, 1: T0_NS + 4040 * MS}, 0, target(999, T0_NS + 4041 * MS))
        c.applied(status(999, T0_NS + 4046 * MS))                              # 46 ms > 45 ms
        self.assertEqual((c.snapshot("run")["deadline_misses"], c.snapshot("session")["deadline_misses"]), (1, 1))
        self.assertEqual(c.snapshot("session")["histogram"]["counts"][46], 1)


class ChainInTheWorldTest(unittest.TestCase):
    def test_world_chain_statistics(self) -> None:
        cfg = control_config()
        setup, _ = setup_and_cals(cfg)
        sc = held_swing(setup.revision, t0_ns=T0_NS + HOLD_NS, duration_s=2.0)
        w = build_world(cfg, setup, scenario=sc, cameras=(0, 1, 2), camera_factory=noisy(0.5),
                        start_before_ns=HOLD_NS)
        Lockstep(w.clock, w.participants()).run(sc.t0_ns + 2000 * MS)
        w.close()
        snap = w.control.chain.snapshot("session")
        st = snap["stages"]
        self.assertGreater(st["end_to_end"]["count"], 300)
        chain = sum(st[k]["mean"] for k in ("camera_input", "camera_action", "to_control", "control_action", "to_galvo"))
        self.assertAlmostEqual(chain, st["end_to_end"]["mean"], delta=1.0)     # F-VLT-39 acceptance
        self.assertAlmostEqual(st["to_galvo"]["mean"], 5.0, delta=0.6)          # placement lead
        self.assertEqual(snap["deadline_misses"], 0)
        print(f"\n  block 6 world chain: end-to-end p50 {st['end_to_end']['p50']:.1f} ms, "
              f"p99 {st['end_to_end']['p99']:.1f} ms (visible part, sim)")


class RecordingTest(unittest.TestCase):
    def setUp(self) -> None:
        self.cfg = control_config()
        self.setup, _ = setup_and_cals(self.cfg)
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "session.vltr"

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def record(self, recorder: SessionRecorder, seconds: float, hook=None):
        sc = held_swing(self.setup.revision, t0_ns=T0_NS + HOLD_NS, duration_s=seconds)
        w = build_world(self.cfg, self.setup, scenario=sc, cameras=(0, 1, 2), camera_factory=noisy(0.5),
                        start_before_ns=HOLD_NS, galvo_model=None, recorder=recorder)
        ls = Lockstep(w.clock, w.participants())
        if hook is not None:
            ls.after.append(lambda who, now: hook(w) if who is w.driver else None)
        ls.run(sc.t0_ns + int(seconds * 1000) * MS)
        w.close()
        recorder.close()
        return w

    def test_record_and_replay_gives_the_same_decisions(self) -> None:
        """F-VLT-32: scan, check, tracking, a kill switch — replayed decisions and targets identical."""
        tracked = []

        def kill(w):
            if w.control.modes.mode.value == "TRACKING":
                tracked.append(1)
                if len(tracked) == 100:                                          # after 1 s of tracking
                    w.galvo.kill_switch_pressed = True
        w = self.record(SessionRecorder(self.path, synchronous=True), 6.0, hook=kill)
        self.assertTrue(w.galvo.kill_switch_pressed)
        res = replay_recording(self.cfg, self.setup, self.path)
        self.assertTrue(res.complete)
        self.assertEqual(res.slots, 900)
        self.assertEqual(res.mismatches[:3], [])
        self.assertEqual(len(res.mismatches), 0)
        from control.session_recorder import payload_json
        modes = {payload_json(p)["mode"] for k, _, _, p in read_records(self.path) if k == "decision"}
        self.assertTrue({"CALIBRATING_GALVO", "READY", "ARMING_CHECK", "TRACKING", "SAFE"} <= modes, modes)
        kinds = {k for k, *_ in read_records(self.path)}
        self.assertTrue({"observation", "calibration", "galvo_status", "target", "decision", "event"} <= kinds)

    def test_writer_process_never_blocks_and_limit(self) -> None:
        rec = SessionRecorder(self.path, max_bytes=200_000)
        self.record(rec, 1.0)
        records = read_records(self.path)
        self.assertEqual(records[-1][0], "limit")                               # stops at its bound
        self.assertLessEqual(self.path.stat().st_size, 200_000 + 64)
        self.assertFalse(replay_recording(self.cfg, self.setup, self.path).complete)


if __name__ == "__main__":
    unittest.main()
