"""Chain statistics recomputed on the laptop (S7 part 2 slice 3; F-VLT-39, NF-VLT-18; D-66, D-67)."""

import json
import tempfile
import unittest
from pathlib import Path

from monitor.monitor_server import MonitorServer
from tests.common import fixtures as fx
from tests.monitor.helpers import MS, S, config, monitor

T = 10 * S
CTRL = fx.TARGET["session_id"]
T_RX = int(fx.OBSERVATION["t_exposure_ns"]) + 17_200_000          # drain time of the slot: to_control 9.89 ms
SEQ, TSEQ = fx.OBSERVATION["frame_seq"], fx.TARGET["seq"]


def slot(target_seq: int = TSEQ, used=((1, SEQ),), rx=((1, SEQ, T_RX),), slot_seq: int = 0) -> dict:
    return {"slot_seq": slot_seq, "t_slot_ns": str(T_RX), "t_start_ns": str(T_RX), "t_end_ns": str(T_RX + MS),
            "received": [{"camera_id": c, "session_id": fx.OBSERVATION["session_id"], "seq": s, "t_rx_ns": str(t)}
                         for c, s, t in rx],
            "discarded": [], "used": [{"camera_id": c, "seq": s} for c, s in used],
            "ball": {"pos_mm": [200.0, 200.0, 150.0], "vel_mm_s": [0.0] * 3, "acc_mm_s2": [0.0] * 3, "residual_px": 0.2},
            "prediction": None, "spot_mm": None, "mode": "TRACKING", "laser_request": True,
            "target_seq": target_seq, "overrun": False}


class LaptopChainTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.server = MonitorServer(config(), ("127.0.0.1", 0), ("127.0.0.1", 0), session_dir=Path(self.tmp.name))
        self.mseq = 0

    def tearDown(self) -> None:
        self.server.close()
        self.tmp.cleanup()

    def control(self, kind: str, payload: dict, session: str = CTRL) -> None:
        self.server.feed(monitor("control", kind, payload, seq=self.mseq, session=session), T)
        self.mseq += 1

    def one_update(self, shift: int = 0, slot_seq: int = 0) -> None:
        """The §11.1 example chain: Observation, slot record, Target, GalvoStatus (mirrors), all `shift` later."""
        obs = {k: str(int(v) + shift) if k.startswith("t_") and v is not None else v
               for k, v in fx.OBSERVATION.items()}
        obs["frame_seq"] = SEQ + slot_seq
        self.server.feed(json.dumps(obs).encode(), T)
        self.server.feed(fx.raw(fx.TARGET, seq=TSEQ + slot_seq,
                                t_created_ns=str(int(fx.TARGET["t_created_ns"]) + shift)), T)
        self.control("slot", slot(TSEQ + slot_seq, used=((1, SEQ + slot_seq),),
                                  rx=((1, SEQ + slot_seq, T_RX + shift),), slot_seq=slot_seq))
        self.server.feed(fx.raw(fx.GALVO_STATUS, seq=fx.GALVO_STATUS["seq"] + slot_seq,
                                applied_target_seq=TSEQ + slot_seq,
                                t_applied_ns=str(int(fx.GALVO_STATUS["t_applied_ns"]) + shift)), T)

    def chain(self, window: str = "session") -> dict:
        return self.server.view(T)["chain"][window]

    def test_stages_of_one_update(self) -> None:
        """The second of two frames 10 ms apart: frame wait 10 ms + 22.2 ms exposure → applied + 1 ms (v10)."""
        self.one_update()
        self.one_update(shift=10 * MS, slot_seq=1)
        st = self.chain()["stages"]
        expected = {"camera_input": 3.4, "camera_action": 3.91, "to_control": 9.89, "control_action": 1.0,
                    "to_galvo": 4.0, "mirror_settle": 1.0}
        for stage, ms in expected.items():
            self.assertEqual(st[stage]["count"], 2, stage)
            self.assertAlmostEqual(st[stage]["mean"], ms, places=3, msg=stage)
        for stage, ms in {"frame_wait": 10.0, "end_to_end": 33.2}.items():
            self.assertEqual(st[stage]["count"], 1, stage)                      # the first frame has no wait
            self.assertAlmostEqual(st[stage]["mean"], ms, places=3, msg=stage)
        self.assertAlmostEqual(st["camera1/to_control"]["mean"], 9.89, places=3)
        self.assertEqual(self.chain()["deadline_misses"], 0)

    def test_nothing_without_the_observation(self) -> None:
        """A used frame whose mirror never arrived (monitor input incomplete) gives no entry."""
        self.server.feed(fx.raw(fx.TARGET), T)
        self.control("slot", slot())
        self.server.feed(fx.raw(fx.GALVO_STATUS), T)
        self.assertEqual(self.chain()["stages"], {})

    def test_run_window_and_saved_per_run(self) -> None:
        """D-67: the run window follows the control node's run_start; each run_result writes the run's statistics."""
        self.one_update(shift=0, slot_seq=0)
        self.control("event", {"name": "run_start", "t_mono_ns": "1", "reason": "release", "details": {"run_id": 4}})
        self.one_update(shift=20 * MS, slot_seq=1)
        self.one_update(shift=40 * MS, slot_seq=2)
        self.assertEqual(self.chain("run")["stages"]["end_to_end"]["count"], 2)
        self.assertEqual(self.chain("session")["stages"]["end_to_end"]["count"], 2)   # the first frame has no wait
        self.control("run_result", {"run_id": 4, "t_start_ns": "1", "t_end_ns": "2", "duration_s": 5.0,
                                    "hit_s": 4.0, "gap_s": 0.0, "hit_rate": 0.8, "outcome": "completed"})
        last = self.server.view(T)["chain"]["last_run"]
        self.assertEqual((last["run_id"], last["stages"]["end_to_end"]["count"]), (4, 2))
        self.server.close()
        lines = [json.loads(x) for x in self.server.session_file.read_text().splitlines()]
        runs = [x["chain_run"] for x in lines if "chain_run" in x]
        self.assertEqual([(r["run_id"], r["stages"]["end_to_end"]["count"]) for r in runs], [(4, 2)])
        sessions = [x["chain_session"] for x in lines if "chain_session" in x]
        self.assertEqual(sessions[-1]["stages"]["to_galvo"]["count"], 3)            # written at close

    def test_new_control_session_starts_afresh(self) -> None:
        self.one_update()
        self.control("status", {"mode": "START"}, session="d" * 32)
        self.assertEqual(self.chain()["stages"], {})

    def test_view_refreshes_at_most_once_per_second(self) -> None:
        """D-67: snapshots are recomputed at most every 1 s of laptop time, not on every 250 ms event."""
        self.one_update(slot_seq=0)
        self.assertEqual(self.server.view(T)["chain"]["session"]["stages"]["to_galvo"]["count"], 1)
        self.one_update(shift=20 * MS, slot_seq=1)
        self.assertEqual(self.server.view(T + 500 * MS)["chain"]["session"]["stages"]["to_galvo"]["count"], 1)
        self.assertEqual(self.server.view(T + S)["chain"]["session"]["stages"]["to_galvo"]["count"], 2)

    def test_stage_incident_carries_the_update(self) -> None:
        """D-68 drill-down: a control action of 2 ms (> 1 ms, T1 stage 5) gives an incident with the update's
        stage times."""
        late = str(int(fx.TARGET["t_created_ns"]) + MS)
        self.server.feed(json.dumps(fx.OBSERVATION).encode(), T)
        self.server.feed(fx.raw(fx.TARGET, t_created_ns=late), T)
        self.control("slot", slot())
        self.server.feed(fx.raw(fx.GALVO_STATUS), T)
        inc = [i for i in self.server.view(T)["incidents"] if i["check"] == "control_action"]
        self.assertEqual(len(inc), 1)
        self.assertEqual((inc[0]["transaction"], inc[0]["seqs"], inc[0]["limit"]), ("T1", [TSEQ], 1.0))
        self.assertAlmostEqual(inc[0]["stages"]["control_action"], 2.0)
        self.assertAlmostEqual(inc[0]["stages"]["to_galvo"], 3.0)
        self.assertNotIn("end_to_end", inc[0]["stages"])                       # first frame: no frame wait (v10)


if __name__ == "__main__":
    unittest.main()
