"""MonitorServer, S7 part 2 slice 1: control and galvo data in the view (F-VLT-7, F-VLT-34, F-VLT-37, F-VLT-40;
D-59, D-60)."""

import tempfile
import unittest
from pathlib import Path

from monitor.monitor_server import MonitorServer
from tests.monitor.helpers import MS, S, camera_status, config, health, monitor

T = 10 * S
CTRL = "c" * 32
GALVO = "9" * 32


def control_status(**changes) -> dict:
    status = {"mode": "TRACKING", "degraded": False, "configuration": "normal", "recording": False, "armed": True,
              "arm_epoch": 3, "laser_request": True, "not_armed_reason": None, "latch": None,
              "camera_status": {str(c): {"state": "usable", "reason": None} for c in range(3)},
              "aiming_error_mm": 4.2, "hit_rate_run": 0.9, "hit_rate_last_run": None,
              "galvo": {"laser_on": True, "laser_off_reason": None, "age_ms": 12.0},
              "synced": True, "clock_offset_ns": "0"}
    status.update(changes)
    return status


def galvo_status(**changes) -> dict:
    status = {"laser_on": True, "laser_off_reason": None, "kill_switch_pressed": False, "blocked_epoch": None,
              "target_age_ms": 8.0, "mirror": [0.1, -0.2], "underruns": 0, "synced": True,
              "clock_offset_ns": "-90000"}
    status.update(changes)
    return status


def run_result(run_id: int, hit_rate: float = 0.85) -> dict:
    return {"run_id": run_id, "t_start_ns": str(T + run_id * S), "t_end_ns": str(T + run_id * S + 5 * S),
            "duration_s": 5.0, "hit_s": 5.0 * hit_rate, "gap_s": 0.1, "hit_rate": hit_rate, "outcome": "completed"}


def event(name: str, t_ns: int, reason=None) -> dict:
    return {"name": name, "t_mono_ns": str(t_ns), "reason": reason, "details": {}}


class ControlGalvoViewTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.server = MonitorServer(config(), ("127.0.0.1", 0), ("127.0.0.1", 0), session_dir=Path(self.tmp.name))
        self.seq = {}

    def tearDown(self) -> None:
        self.server.close()
        self.tmp.cleanup()

    def feed(self, node: str, kind: str, payload: dict, t: int = T, t_ns: int = 1_795_432_800_000_000_000) -> None:
        session = CTRL if node == "control" else GALVO
        seq = self.seq.get(node, 0)
        self.seq[node] = seq + 1
        self.server.feed(monitor(node, kind, payload, seq=seq, session=session, t_ns=t_ns), t)

    def view(self, t: int = T) -> dict:
        return self.server.view(t)

    def test_control_and_galvo_shown(self) -> None:
        self.feed("control", "status", control_status())
        self.feed("galvo", "status", galvo_status())
        nodes = self.view()["nodes"]
        self.assertEqual(nodes["control"]["latest"]["status"]["mode"], "TRACKING")
        self.assertEqual(nodes["galvo"]["latest"]["status"]["mirror"], [0.1, -0.2])
        self.assertEqual(nodes["control"]["highlights"], {})
        self.assertEqual(nodes["galvo"]["highlights"], {})

    # --- D-60: run results and events are kept, not only the newest --------------------------------
    def test_run_results_kept_newest_first(self) -> None:
        for i in range(25):
            self.feed("control", "run_result", run_result(i))
        runs = self.view()["runs"]
        self.assertEqual(len(runs), 20)
        self.assertEqual([r["run_id"] for r in runs[:3]], [24, 23, 22])
        self.assertEqual(runs[0]["session_id"], CTRL)

    def test_events_kept_from_all_nodes(self) -> None:
        t0 = 1_795_432_800_000_000_000
        self.feed("control", "event", event("mode_change", 1), t_ns=t0)
        self.feed("galvo", "event", event("kill_switch", 2, "pressed"), t_ns=t0 + 5 * MS)
        self.server.feed(monitor("camera0", "event", event("camera_moved", 3), seq=0, t_ns=t0 + 9 * MS), T)
        for i in range(60):
            self.feed("control", "event", event("degraded", 10 + i), t_ns=t0 + (10 + i) * MS)
        events = self.view()["events"]
        self.assertEqual(len(events), 50)
        self.assertEqual((events[0]["node"], events[0]["name"], events[0]["t_ns"]),
                         ("control", "degraded", str(t0 + 69 * MS)))
        self.feed("galvo", "event", event("kill_switch", 99, "released"), t_ns=t0 + 100 * MS)
        self.assertEqual((self.view()["events"][0]["node"], self.view()["events"][0]["reason"]), ("galvo", "released"))

    # --- D-59: limits of the control and galvo values ------------------------------------------------
    def test_control_and_galvo_highlights(self) -> None:
        self.feed("control", "status", control_status(aiming_error_mm=61.0,
                                                      galvo={"laser_on": True, "laser_off_reason": None,
                                                             "age_ms": 150.0}))
        self.feed("galvo", "status", galvo_status(target_age_ms=120.0, underruns=2))
        hl = self.view()["nodes"]["control"]["highlights"]
        self.assertEqual(hl["aiming_error_mm"], {"value": 61.0, "limit": 50.0})
        self.assertEqual(hl["galvo_age_ms"], {"value": 150.0, "limit": 100.0})
        hl = self.view()["nodes"]["galvo"]["highlights"]
        self.assertEqual(hl["target_age_ms"], {"value": 120.0, "limit": 100.0})
        self.assertEqual(hl["underruns"], {"value": 2, "limit": 0})
        limits = self.view()["limits"]
        self.assertEqual((limits["aiming_error_mm"], limits["galvo_age_ms"], limits["target_age_ms"]),
                         (50.0, 100.0, 100.0))

    def test_loop_overruns_highlighted_on_any_node(self) -> None:
        h = health()
        h["loops"]["camera_action"]["overruns"] = 3
        self.server.feed(monitor("camera0", "health", h, seq=0), T)
        self.server.feed(monitor("camera0", "status", camera_status(), seq=1), T)
        self.assertEqual(self.view()["nodes"]["camera0"]["highlights"]["overruns"], {"value": 3, "limit": 0})


if __name__ == "__main__":
    unittest.main()
