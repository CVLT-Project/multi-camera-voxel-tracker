"""Per-stage and end-to-end delays of the tracking chain (ChainStats) — 20-concept.v8.md §11.

F-VLT-39, NF-VLT-18, NF-VLT-33 (D-53, D-54).

One entry per position update whose Target the galvo node applied. Stages that the timestamps can
see (§11.2 T1), plus the two the nodes cannot time directly (v10):

    frame_wait       t_exposure − previous t_exposure  wait for the frame (row 1)       budget 13 ms
    camera_input     t_readout − t_exposure          mid-exposure → readout complete   budget 6 ms
    camera_action    t_sent − t_readout              detection, encode, send           budget 4 ms
    to_control       t_received − t_sent             transmission + wait for the step  budget 12 ms
    control_action   target t_created − t_received   gate … Target                     budget 1 ms
    to_galvo         t_applied − target t_created    transmission + wait for t_place   budget 5 ms
    mirror_settle    constant from the budget         mirror step and settling (row 8)  budget 1 ms
    end_to_end       frame_wait + (t_applied − t_exposure) + mirror_settle             deadline 45 ms

The wait for t_place (fusion step + placement lead) absorbs whatever the control action leaves of
its 1 ms, so `to_galvo` is budgeted with the whole placement lead, 5 ms (§11.2 T1 stages 5–7;
revised in S7 part 2, finding S7-3 — it was 4 ms and every update exceeded it).
`t_received` is the drain time at the start of the fusion step (the links keep no per-datagram
receive stamp), so transmission and the wait for the step form one stage. The chain stages use the
camera with the oldest exposure among those used (the one that sets t_source), so they add up to
end_to_end exactly (v10: the whole T1 chain, held against the 45 ms deadline of NF-VLT-18); every
used camera's own stages are kept as `cameraN/<stage>`. A camera contributes only when its
observation is new since its last contribution.
`frame_wait` is the interval to the frame this camera contributed last: the control node keeps only
the newest frame per camera, so frames superseded in between were captured but never seen here, and
the interval is divided by the sequence step — exact for consecutive frames, their mean otherwise;
frames the camera dropped carry no sequence number and lengthen it. A camera's first contribution,
a new camera session or a sequence number that did not grow give no `frame_wait`, and an update
without one gives no `end_to_end`. `mirror_settle` is taken from the budget (only the independent
measurement of NF-VLT-29 sees it).
Windows: last second (by t_applied), current run, session. Deadline misses (end_to_end > 45 ms) and
targets never applied (dropped after `PENDING_MAX_NS`) are counted.
"""

from __future__ import annotations

import math
from collections import deque
from typing import Literal

from common.messages import GalvoStatus, Observation, Target
from common.types import Ns

STAGES = ("frame_wait", "camera_input", "camera_action", "to_control", "control_action", "to_galvo", "mirror_settle")
BUDGET_MS = {"frame_wait": 13.0, "camera_input": 6.0, "camera_action": 4.0, "to_control": 12.0, "control_action": 1.0,
             "to_galvo": 5.0, "mirror_settle": 1.0, "end_to_end": 45.0}
MIRROR_SETTLE_MS = BUDGET_MS["mirror_settle"]
DEADLINE_MS = 45.0
PENDING_MAX_NS = 200_000_000
WINDOW_NS = 1_000_000_000
HIST_BIN_MS = 1.0
HIST_BINS = 60


def _stats(values: list[float]) -> dict:
    n = len(values)
    if n == 0:
        return {"count": 0}
    v = sorted(values)

    def pct(p: float) -> float:
        k = (n - 1) * p / 100.0
        lo, hi = math.floor(k), math.ceil(k)
        return v[lo] + (v[hi] - v[lo]) * (k - lo)

    mean = sum(v) / n
    std = math.sqrt(sum((x - mean) ** 2 for x in v) / n)
    r = lambda x: round(x, 3)                                          # noqa: E731
    return {"count": n, "min": r(v[0]), "max": r(v[-1]), "mean": r(mean), "std": r(std),
            "p50": r(pct(50)), "p95": r(pct(95)), "p99": r(pct(99))}


class ChainStats:
    def __init__(self) -> None:
        self._pending: dict[int, tuple[Ns, dict[str, float]]] = {}    # target seq → (t_created, stages so far)
        self._last: dict[int, tuple[str, int, Ns]] = {}               # camera → (session, frame_seq, t_exposure) last counted
        self._session: list[tuple[Ns, dict[str, float]]] = []
        self._run: list[tuple[Ns, dict[str, float]]] = []
        self._recent: deque[tuple[Ns, dict[str, float]]] = deque()
        self.deadline_misses = {"run": 0, "session": 0}
        self.not_applied = {"run": 0, "session": 0}

    # -- input ---------------------------------------------------------------------------------
    def add(self, obs: dict[int, Observation], t_received: dict[int, Ns], t_fused: Ns, target: Target | None) -> None:
        """A position update: the observations used, their receive times, the fusion time and its Target.
        `t_fused` is kept for the interface; the target's t_created ends control_action."""
        if target is None or not obs:
            return
        new = {c: o for c, o in obs.items()
               if (self._last.get(c) or (None, None))[1] != o.frame_seq and c in t_received}
        if not new:
            return
        rec: dict[str, float] = {}
        oldest = min(obs, key=lambda c: obs[c].t_exposure_ns)
        for c, o in new.items():
            st = self._camera_stages(o, t_received[c], target.t_created_ns)
            wait = self._frame_wait(self._last.get(c), o)
            if wait is not None:
                st["frame_wait"] = wait
            self._last[c] = (o.session_id, o.frame_seq, o.t_exposure_ns)
            for k, v in st.items():
                rec[f"camera{c}/{k}"] = v
            if c == oldest:
                rec.update(st)
        if "camera_input" not in rec:                                 # oldest camera not new: no chain entry
            rec = {k: v for k, v in rec.items() if "/" in k}
        rec["_t_exposure"] = obs[oldest].t_exposure_ns / 1e6
        self._pending[target.seq] = (target.t_created_ns, rec)

    @staticmethod
    def _frame_wait(last: tuple[str, int, Ns] | None, o: Observation) -> float | None:
        if last is None or last[0] != o.session_id or o.frame_seq <= last[1]:
            return None
        return (o.t_exposure_ns - last[2]) / (o.frame_seq - last[1]) / 1e6

    @staticmethod
    def _camera_stages(o: Observation, t_rx: Ns, t_target: Ns) -> dict[str, float]:
        ms = 1e6
        return {"camera_input": (o.t_readout_ns - o.t_exposure_ns) / ms,
                "camera_action": (o.t_sent_ns - o.t_readout_ns) / ms,
                "to_control": (t_rx - o.t_sent_ns) / ms,
                "control_action": (t_target - t_rx) / ms}

    def applied(self, status: GalvoStatus) -> dict[str, float] | None:
        """A GalvoStatus naming an applied target completes its entry; returns the entry's stages (ms),
        used by the monitor's per-update checks (S7 part 2, D-68)."""
        seq = status.applied_target_seq
        t = status.t_applied_ns
        for s in [s for s, (tc, _) in self._pending.items() if t - tc > PENDING_MAX_NS]:
            del self._pending[s]
            self.not_applied["run"] += 1
            self.not_applied["session"] += 1
        if seq is None or seq not in self._pending:
            return None
        t_created, rec = self._pending.pop(seq)
        # older pending targets were superseded before they were applied
        for s in [s for s in self._pending if s < seq]:
            del self._pending[s]
        rec["to_galvo"] = (t - t_created) / 1e6
        t_exp = rec.pop("_t_exposure")
        if "camera_input" in rec:
            rec["mirror_settle"] = MIRROR_SETTLE_MS
        if "frame_wait" in rec and "camera_input" in rec:
            rec["end_to_end"] = rec["frame_wait"] + t / 1e6 - t_exp + MIRROR_SETTLE_MS
            if rec["end_to_end"] > DEADLINE_MS:
                self.deadline_misses["run"] += 1
                self.deadline_misses["session"] += 1
        elif "camera_input" not in rec:
            del rec["to_galvo"]
        entry = (t, rec)
        self._session.append(entry)
        self._run.append(entry)
        self._recent.append(entry)
        while self._recent and t - self._recent[0][0] > WINDOW_NS:
            self._recent.popleft()
        return rec

    def start_run(self) -> None:
        self._run = []
        self.deadline_misses["run"] = self.not_applied["run"] = 0

    def reset_session(self) -> None:
        self._session, self._run = [], []
        self._recent.clear()
        self.deadline_misses = {"run": 0, "session": 0}
        self.not_applied = {"run": 0, "session": 0}

    # -- output --------------------------------------------------------------------------------
    def snapshot(self, window: Literal["1s", "run", "session"]) -> dict:
        entries = {"1s": list(self._recent), "run": self._run, "session": self._session}[window]
        keys = sorted({k for _, r in entries for k in r})
        stats = {k: _stats([r[k] for _, r in entries if k in r]) for k in keys}
        e2e = stats.get("end_to_end", {})
        shares = {}
        if e2e.get("count") and e2e["mean"] > 0:
            shares = {s: round(stats[s]["mean"] / e2e["mean"], 4) for s in STAGES if s in stats}
        hist = [0] * HIST_BINS
        for _, r in entries:
            if "end_to_end" in r:
                hist[min(HIST_BINS - 1, max(0, int(r["end_to_end"] // HIST_BIN_MS)))] += 1
        w = "session" if window == "1s" else window
        return {"window": window, "stages": stats, "shares": shares,
                "histogram": {"bin_ms": HIST_BIN_MS, "counts": hist, "deadline_ms": DEADLINE_MS,
                              "budgets_ms": BUDGET_MS},
                "deadline_misses": self.deadline_misses[w], "not_applied": self.not_applied[w]}
