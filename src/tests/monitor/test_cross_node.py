"""Cross-node plausibility checks (S7 part 2 slice 4; F-VLT-39, NF-VLT-18, F-VLT-21/22/26; D-68 … D-70)."""

import json
import tempfile
import unittest
from pathlib import Path

from common.messages import MessageCodec
from monitor.monitor_server import MonitorServer
from monitor.plausibility import WCET_MS, PlausibilityChecker
from tests.common import fixtures as fx
from tests.monitor.helpers import MS, S, config, monitor

T = 10 * S
CTRL = fx.TARGET["session_id"]
SEQ, TSEQ = fx.OBSERVATION["frame_seq"], fx.TARGET["seq"]
T_EXP = int(fx.OBSERVATION["t_exposure_ns"])
T_RX = int(fx.OBSERVATION["t_sent_ns"]) + 5 * MS
CODEC = MessageCodec()


def decode(raw: bytes):
    return CODEC.decode(raw)


def mon(node: str, kind: str, payload: dict, t_ns: int = T_EXP, seq: int = 0, session: str | None = None):
    return decode(monitor(node, kind, payload, seq=seq, session=session or ("9" * 32 if node == "galvo" else CTRL),
                          t_ns=t_ns))


def slot_payload(received=(), used=(), ball=None, slot_seq: int = 0, t_slot: int = T_EXP + 20 * MS) -> dict:
    return {"slot_seq": slot_seq, "t_slot_ns": str(t_slot), "t_start_ns": str(t_slot), "t_end_ns": str(t_slot + MS),
            "received": [{"camera_id": c, "session_id": fx.OBSERVATION["session_id"], "seq": s, "t_rx_ns": str(t)}
                         for c, s, t in received],
            "discarded": [], "used": [{"camera_id": c, "seq": s} for c, s in used], "ball": ball,
            "prediction": None, "spot_mm": None, "mode": "TRACKING", "laser_request": False,
            "target_seq": TSEQ, "overrun": False}


def ball(pos=(200.0, 200.0, 150.0), vel=(100.0, 0.0, 0.0), acc=(0.0, 0.0, 0.0), residual=0.4) -> dict:
    return {"pos_mm": list(pos), "vel_mm_s": list(vel), "acc_mm_s2": list(acc), "residual_px": residual}


def record(seq: int = TSEQ, accepted=True, reason=None, applied: int | None = None, laser=False) -> dict:
    return {"target_seq": seq, "control_session_id": CTRL, "t_rx_ns": str(int(fx.TARGET["t_created_ns"]) + MS),
            "accepted": accepted, "reject_reason": reason, "t_place_ns": fx.TARGET["t_place_ns"],
            "t_applied_ns": None if applied is None else str(applied), "laser_on": laser}


class CheckerTest(unittest.TestCase):
    """The checks one by one, on the checker itself."""

    def setUp(self) -> None:
        self.c = PlausibilityChecker(config(), WCET_MS)

    def checks(self, incidents) -> list[str]:
        return [i.check for i in incidents]

    def test_target_record_checks(self) -> None:
        """Rejected, never applied, applied after its expiry, laser on without a request (F-VLT-21/22, D-68)."""
        target = decode(fx.raw(fx.TARGET, laser_on=False))
        self.c.feed("control", target, T)
        self.assertEqual(self.checks(self.c.feed("galvo", mon("galvo", "target_record",
                                                                 record(accepted=False, reason="expired")), T)),
                         ["target_rejected"])
        self.assertEqual(self.checks(self.c.feed("galvo", mon("galvo", "target_record", record()), T)),
                         ["target_not_applied"])
        late = target.t_valid_until_ns + 2 * MS
        inc = self.c.feed("galvo", mon("galvo", "target_record", record(applied=late, laser=True)), T)
        self.assertEqual(self.checks(inc), ["applied_after_expiry", "laser_without_request"])
        self.assertAlmostEqual(inc[0].value, 2.0)
        good = self.c.feed("galvo", mon("galvo", "target_record", record(applied=target.t_place_ns)), T)
        self.assertEqual(good, [])

    def test_chain_stages_per_update(self) -> None:
        """§11.2 T1 per position update: frame wait 13 ms, control action 1 ms, to_control 12 ms, to_galvo 5 ms,
        the whole chain end to end 45 ms (v10)."""
        ok = {"frame_wait": 10.0, "camera_input": 3.0, "camera_action": 3.0, "to_control": 9.0, "control_action": 0.5,
              "to_galvo": 4.5, "mirror_settle": 1.0, "end_to_end": 31.0}
        self.assertEqual(self.c.chain_entry(ok, T_EXP, TSEQ), [])
        bad = {**ok, "frame_wait": 14.0, "control_action": 1.4, "to_control": 13.0, "to_galvo": 5.5, "end_to_end": 46.0}
        inc = self.c.chain_entry(bad, T_EXP, TSEQ)
        self.assertEqual(sorted(self.checks(inc)), ["control_action", "deadline", "frame_wait", "to_control", "to_galvo"])
        self.assertTrue(all(i.transaction == "T1" for i in inc))
        self.assertEqual({i.check: i.node for i in inc}["frame_wait"], "camera")

    def test_ball_track(self) -> None:
        """Physical plausibility: beyond 1.5 × the NF-VLT-1 envelope, fusion residual, outside the cube."""
        self.assertEqual(self.c.feed("control", mon("control", "slot", slot_payload(ball=ball(vel=(700.0, 0, 0)))), T), [])
        inc = self.c.feed("control", mon("control", "slot", slot_payload(ball=ball(
            pos=(200.0, 200.0, -30.0), vel=(0.0, 800.0, 0.0), acc=(0.0, 0.0, 2500.0), residual=12.0))), T)
        self.assertEqual(sorted(self.checks(inc)), ["ball_accel", "ball_outside_cube", "ball_speed", "fusion_residual"])

    def test_received_before_sent(self) -> None:
        obs = decode(fx.raw(fx.OBSERVATION))
        self.c.feed("camera1", obs, T)
        early = obs.t_sent_ns - MS
        inc = self.c.feed("control", mon("control", "slot", slot_payload(received=[(1, SEQ, early)])), T)
        self.assertEqual([(i.check, i.stage) for i in inc], [("time_order", "to_control")])

    def test_galvo_clock_and_rates(self) -> None:
        st = decode(fx.raw(fx.GALVO_STATUS, clock_offset_ns="700000"))
        self.assertEqual(self.checks(self.c.feed("galvo", st, T)), ["clock_offset"])
        out = []
        for i in range(17):                                        # 16 statuses in ≈ 1 s: < 20 (F-VLT-25)
            out += self.c.feed("galvo", decode(fx.raw(fx.GALVO_STATUS, seq=i)), T + i * 66 * MS)
        self.assertIn("galvo_status_rate", self.checks(out))
        out = []
        for i in range(92):                                        # 91 Targets in a second: < 95
            out += self.c.feed("control", decode(fx.raw(fx.TARGET, seq=i)), T + i * 11 * MS)
        self.assertEqual(self.checks(out), ["target_rate"])

    def test_missed_aiming_alarm(self) -> None:
        """F-VLT-26 recomputed: > 50 mm for 500 ms while tracking must bring the alarm (T6)."""
        def status(i, err, mode="TRACKING"):
            return mon("control", "status", {"mode": mode, "aiming_error_mm": err}, t_ns=T_EXP + i * 50 * MS)
        out = []
        for i in range(14):                                         # 650 ms above, one unmeasurable sample
            out += self.c.feed("control", status(i, None if i == 3 else 60.0), T)
        self.assertEqual(self.checks(out), ["missed_alarm"])
        self.assertEqual(out[0].transaction, "T6")
        self.c.feed("control", status(20, 10.0), T)                  # episode over
        out = []
        for i in range(30, 44):
            out += self.c.feed("control", status(i, 60.0), T)
            if i == 40:
                self.c.feed("control", mon("control", "event", {"name": "alarm", "t_mono_ns": "1",
                                                                "reason": "aiming_error", "details": {}}), T)
        self.assertEqual(out, [])                                    # alarm came at 500 ms: agrees
        self.c.feed("control", status(50, 10.0), T)                  # episode over
        out = []                                                     # v11: aiming measurement, no T6 alarm due
        for i in range(60, 74):
            out += self.c.feed("control", mon("control", "status", {"mode": "TRACKING", "aiming_error_mm": 60.0,
                                                                    "configuration": "aiming_measurement"},
                                              t_ns=T_EXP + i * 50 * MS), T)
        self.assertEqual(out, [])


class LossTest(unittest.TestCase):
    """Sent vs received (D-69), through the server so that the incomplete marks apply."""

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.server = MonitorServer(config(), ("127.0.0.1", 0), ("127.0.0.1", 0), session_dir=Path(self.tmp.name))
        self.mseq = {"control": 0, "galvo": 0}

    def tearDown(self) -> None:
        self.server.close()
        self.tmp.cleanup()

    def send(self, node: str, kind: str, payload: dict, t: int) -> None:
        session = "9" * 32 if node == "galvo" else CTRL
        self.server.feed(monitor(node, kind, payload, seq=self.mseq[node], session=session), t)
        self.mseq[node] += 1

    def obs(self, seq: int, t: int) -> None:
        o = dict(fx.OBSERVATION, frame_seq=seq)
        self.server.feed(json.dumps(o).encode(), t)

    def counts(self, t: int) -> dict:
        return self.server.view(t)["incident_counts"]

    def control_slots(self, t0: int, n: int, received=lambda i: ()) -> None:
        for i in range(n):
            self.send("control", "slot", slot_payload(received=received(i), slot_seq=i), t0 + i * 10 * MS)

    def test_observation_lost_or_superseded(self) -> None:
        self.obs(SEQ, T)
        self.obs(SEQ + 1, T + 10 * MS)                               # superseded by SEQ + 2 in the same drain
        self.obs(SEQ + 2, T + 20 * MS)
        self.obs(SEQ + 3, T + 30 * MS)                               # never received: lost
        self.control_slots(T + 5 * MS, 30, lambda i: [(1, SEQ, T_RX)] if i == 0 else
                           [(1, SEQ + 2, T_RX)] if i == 2 else ())
        self.assertEqual(self.counts(T + 300 * MS), {"observation_lost": 1})
        lost = [i for i in self.server.view(T + 300 * MS)["incidents"] if i["check"] == "observation_lost"][0]
        self.assertEqual((lost["node"], lost["seqs"], lost["stage"]), ("camera1", [SEQ + 3], "to_control"))

    def test_no_loss_while_control_is_silent_or_incomplete(self) -> None:
        self.obs(SEQ, T)
        self.server.feed(json.dumps(dict(fx.OBSERVATION, frame_seq=SEQ + 1)).encode(), T + 300 * MS)
        self.assertEqual(self.counts(T + 300 * MS), {})                # no control slots: the stale rule's case
        self.obs(SEQ + 2, T + 400 * MS)
        self.send("control", "slot", slot_payload(slot_seq=0), T + 410 * MS)
        self.mseq["control"] += 5                                    # a gap in the monitor's own input
        self.control_slots(T + 420 * MS, 25)
        self.assertEqual(self.counts(T + 700 * MS), {})

    def test_target_lost(self) -> None:
        for i in range(3):
            self.server.feed(fx.raw(fx.TARGET, seq=TSEQ + i), T + i * 10 * MS)
        self.send("galvo", "target_record", record(seq=TSEQ, applied=int(fx.TARGET["t_place_ns"])), T + 5 * MS)
        for i in range(25):                                           # galvo still reports (other records)
            self.send("galvo", "target_record", record(seq=TSEQ, applied=int(fx.TARGET["t_place_ns"])),
                      T + (30 + i * 10) * MS)
        self.assertEqual(self.counts(T + 300 * MS).get("target_lost"), 2)

    def test_camera_status_against_stale_camera(self) -> None:
        self.obs(SEQ, T)
        usable = {"0": {"state": "absent"}, "1": {"state": "usable"}, "2": {"state": "usable"}}
        self.send("control", "status", {"mode": "TRACKING", "camera_status": usable}, T + S)
        self.assertEqual(self.counts(T + S), {})
        self.send("control", "status", {"mode": "TRACKING", "camera_status": usable}, T + 2500 * MS)
        self.assertEqual(self.counts(T + 2500 * MS), {"camera_status": 1})   # camera2 never seen: no claim


if __name__ == "__main__":
    unittest.main()
