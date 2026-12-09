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
