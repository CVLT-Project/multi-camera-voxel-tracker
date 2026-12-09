"""Offline replay of the control node on a Scenario with a SimClock and message faults (Replay).

20-concept.v6.md §11 Replay, NF-VLT-21/22, F-VLT-3/4; D-36. Owner: control team.

Runs the S1 world (cameras from a camera factory → ControlNode → stand-in GalvoNodeSim) in
lockstep on in-memory links, without network, and records per fusion slot what the loop decided next to
the ground truth. Deterministic: the same scenario, faults and configuration always give the
same report (NF-VLT-22). Session recordings as a source follow with SessionRecorder (S7 part 2).
"""

from __future__ import annotations

import math
from typing import Any, NamedTuple

from common.config import Config
from common.types import Ns, Vec3
from sim.lockstep import Lockstep
from sim.s1_world import CameraFactory, World, build_world
from sim.scenario import Scenario

HORIZON_45_NS = 45_000_000


class SlotRecord(NamedTuple):
    t_slot: Ns
    mode: str
    degraded: bool
    usable: tuple[int, ...]
    excluded: dict[int, str]
    fix: Vec3 | None
    fix_cameras: tuple[int, ...]
    fix_truth: Vec3 | None            # true ball at the fix's t_fuse
    t_source: Ns | None
    t_place: Ns
    predicted: Vec3 | None            # aim at t_place (None: no ball state)
    truth_place: Vec3 | None          # true ball at t_place
    predicted_45: Vec3 | None         # filter state propagated to t_source + 45 ms
    truth_45: Vec3 | None
    target_seq: int
    purpose: str
    laser_on: bool


class ReplayReport(NamedTuple):
    slots: list[SlotRecord]
    rejected: dict[str, int]
    applied: int

    def decisions(self) -> list[tuple]:
        """What NF-VLT-22 requires to repeat exactly: validity, mode and target per slot."""
        return [(s.t_slot, s.mode, s.degraded, s.usable, tuple(sorted(s.excluded.items())), s.purpose,
                 s.laser_on, s.predicted) for s in self.slots]


def _dist(a: Vec3 | None, b: Vec3 | None) -> float | None:
    return None if a is None or b is None else math.dist(a, b)


def errors(report: ReplayReport, which: str, t_from: Ns | None = None, t_to: Ns | None = None) -> list[float]:
    """Errors in mm: 'fix' (position at t_fuse), 'place' (aim at t_place), '45' (45 ms horizon)."""
    pairs = {"fix": ("fix", "fix_truth"), "place": ("predicted", "truth_place"), "45": ("predicted_45", "truth_45")}
    a, b = pairs[which]
    out = []
    for s in report.slots:
        if (t_from is not None and s.t_slot < t_from) or (t_to is not None and s.t_slot >= t_to):
            continue
        d = _dist(getattr(s, a), getattr(s, b))
        if d is not None:
            out.append(d)
    return out


def percentile(values: list[float], q: float) -> float:
    if not values:
        return float("nan")
    v = sorted(values)
    k = (len(v) - 1) * q / 100.0
    lo, hi = math.floor(k), math.ceil(k)
    return v[lo] + (v[hi] - v[lo]) * (k - lo)


class Replay:
    def __init__(self, config: Config, setup: Any, scenario: Scenario, camera_factory: CameraFactory | None = None,
                 cameras: tuple[int, ...] = (0,), start_before_ns: int = 0) -> None:
        """Default camera source: the camera team's CameraNodeSim, one camera (see sim/s1_world.py)."""
        self.world: World = build_world(config, setup, transport="memory", scenario=scenario,
                                        cameras=cameras, camera_factory=camera_factory,
                                        start_before_ns=start_before_ns)
        self.scenario = scenario

    def run(self, until: Ns | None = None) -> ReplayReport:
        w, sc = self.world, self.scenario
        until = sc.t0_ns + sc.duration_ns if until is None else until
        slots: list[SlotRecord] = []

        def hook(who: Any, now: Ns) -> None:
            if who is not w.driver or w.control.last is None:
                return
            r = w.control.last
            t_source = w.control._t_source                                   # noqa: SLF001
            k45 = (w.control.predictor.predict(t_source + HORIZON_45_NS)
                   if r.prediction is not None and t_source is not None else None)
            slots.append(SlotRecord(
                t_slot=r.t_slot, mode=r.decision.mode.value, degraded=r.decision.degraded,
                usable=tuple(sorted(r.gate.usable)), excluded=dict(r.gate.excluded),
                fix=None if r.fix is None else r.fix.position,
                fix_cameras=() if r.fix is None else tuple(sorted(r.fix.cameras)),
                fix_truth=None if r.fix is None else sc.ball(r.fix.t_fuse),
                t_source=t_source, t_place=r.target.t_place_ns,
                predicted=None if r.prediction is None else r.prediction.p,
                truth_place=sc.ball(r.target.t_place_ns),
                predicted_45=None if k45 is None else k45.p,
                truth_45=None if k45 is None else sc.ball(t_source + HORIZON_45_NS),
                target_seq=r.target.seq, purpose=r.target.purpose.value, laser_on=r.target.laser_on,
            ))

        ls = Lockstep(w.clock, w.participants())
        ls.after.append(hook)
        ls.run(until)
        w.close()
        return ReplayReport(slots, dict(w.control.rejected), len(w.galvo.applied))


# ---- session recordings (F-VLT-32, SessionRecorder; D-56) ---------------------------------------
class RecordingResult(NamedTuple):
    slots: int
    mismatches: list[tuple[int, str, Any, Any]]     # (slot, what, recorded, replayed)
    complete: bool                                  # no limit and no dropped records


class _RecordedClock:
    """Shared and monotonic time frozen at each recorded slot start."""

    def __init__(self) -> None:
        self._now, self._mono, self._sync = 0, 0, None

    def set(self, now: int, mono: int, sync: Any) -> None:
        self._now, self._mono, self._sync = now, mono, sync

    def now(self) -> int:
        return self._now

    def mono(self) -> int:
        return self._mono

    def sync(self) -> Any:
        return self._sync


class _RecordedLink:
    def __init__(self) -> None:
        self.result: Any = None

    def drain(self, expected: type, now: int) -> Any:
        return self.result

    def send(self, peer: str, msg: Any) -> bool:
        return True


def _target_record(t: Any) -> tuple:
    return (t.seq, t.purpose.value, t.laser_on, t.arm_epoch, t.t_place_ns, t.t_valid_until_ns,
            tuple(round(v, 9) for v in t.mirror), tuple(round(v, 6) for v in t.mirror_rate))


def replay_recording(config: Config, setup: Any, path: Any) -> RecordingResult:
    """Feed a SessionRecorder recording through a fresh ControlNode and compare every decision,
    target and alarm with the recorded ones (F-VLT-32, NF-VLT-22)."""
    from collections import Counter

    from common.clock_status import SyncState
    from common.galvo_model import GalvoModel
    from common.messages import CameraCalibration, GalvoStatus, MessageCodec, Observation, Target
    from common.udp_link import DrainResult, sender_of
    from control.control_node import ControlLinks, ControlNode, decision_record
    from control.session_recorder import payload_json, read_records
    from sim.s1_world import NullMonitor

    codec = MessageCodec()
    records = read_records(path)
    kinds = {k for k, *_ in records}
    complete = "limit" not in kinds and "dropped" not in kinds
    header = next(payload_json(p) for k, _, _, p in records if k == "session")
    model = next(payload_json(p) for k, _, _, p in records if k == "galvo_model")
    clock = _RecordedClock()
    links = ControlLinks(_RecordedLink(), _RecordedLink(), _RecordedLink())
    node = ControlNode(config, setup, clock, links, None, NullMonitor(), header["session_id"],
                       galvo_model=None if model is None else GalvoModel.from_dict(model))
    types = {"observation": (Observation, 0), "calibration": (CameraCalibration, 1), "galvo_status": (GalvoStatus, 2)}
    mismatches: list[tuple[int, str, Any, Any]] = []
    slot: dict | None = None
    latest: list[dict] = [{}, {}, {}]
    n = 0

    def run_slot() -> None:
        nonlocal n
        assert slot is not None
        clock.set(slot["t_start"], slot["mono"], SyncState(slot["synced"], slot["offset_ns"], slot["status_age_ns"]))
        for i, link in enumerate(links):
            link.result = DrainResult(latest[i], Counter(slot["rejected"][i]), list(slot["new_sessions"][i]))
        node.step(slot["slot"], slot["t_slot"])
        n += 1

    expect: dict[str, Any] = {}

    def compare() -> None:
        last = node.last
        got = {"decision": decision_record(last.decision), "target": _target_record(last.target),
               "alarm": last.effect.alarm}
        for what, rec in expect.items():
            if rec != got[what]:
                mismatches.append((slot["slot"], what, rec, got[what]))

    for kind, t, mono, payload in records:
        if kind == "slot":
            if slot is not None:
                run_slot()
                compare()
            slot = {**payload_json(payload), "t_slot": t}
            latest, expect = [{}, {}, {}], {}
        elif kind in types and slot is not None:
            cls, i = types[kind]
            msg = codec.decode(payload, cls)
            latest[i][sender_of(msg)] = msg
        elif kind == "target" and slot is not None:
            expect["target"] = _target_record(codec.decode(payload, Target))
        elif kind == "decision" and slot is not None:
            expect["decision"] = payload_json(payload)
        elif kind == "effect" and slot is not None:
            expect["alarm"] = payload_json(payload)["alarm"]
    if slot is not None and expect:
        run_slot()
        compare()
    return RecordingResult(n, mismatches, complete)
