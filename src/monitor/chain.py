"""Chain statistics recomputed on the laptop (F-VLT-39, NF-VLT-18; S7 part 2, D-66, D-67).

User decision 2026-12-10: no new MonitorMessage kind; the laptop runs the control node's own
ChainStats on what it already receives. The inputs ChainStats takes in the control node are rebuilt
from the mirror stream: the mirrored Observations (camera stamps), the `slot` records (`received`
gives each frame's drain time, `used` the frames fused, `target_seq` the Target built), the
mirrored Targets (`t_created_ns`) and the mirrored GalvoStatus (`applied_target_seq`,
`t_applied_ns`). A frame or Target whose mirror did not arrive gives no entry. The run window
follows the control node's `run_start` event; `run_result` closes it. A new control session starts
afresh. Snapshots for the view are recomputed at most once per second of laptop time, because the
session window grows to ≈ 60 000 entries in 10 min.
"""

from __future__ import annotations

from collections import OrderedDict
from typing import Any

from common.messages import GalvoStatus, Observation, Target
from control.chain_stats import ChainStats

_S = 1_000_000_000
_KEEP = 2000                                 # frames, receive stamps and Targets kept (≈ 6 s at 3 × 100/s)


def _put(d: OrderedDict, key: Any, value: Any) -> None:
    d[key] = value
    while len(d) > _KEEP:
        d.popitem(last=False)


class LaptopChain:
    def __init__(self) -> None:
        self.session_id: str | None = None
        self._reset()

    def _reset(self) -> None:
        self.stats = ChainStats()
        self._obs: OrderedDict[tuple[int, int], Observation] = OrderedDict()
        self._rx: OrderedDict[tuple[int, int], int] = OrderedDict()
        self._targets: OrderedDict[int, Target] = OrderedDict()
        self.last_run: dict[str, Any] | None = None
        self._cache: dict[str, Any] | None = None
        self._cache_t: int | None = None

    # -- input -------------------------------------------------------------------------------
    def control_session(self, session_id: str) -> None:
        if session_id != self.session_id:
            if self.session_id is not None:
                self._reset()
            self.session_id = session_id

    def observation(self, o: Observation) -> None:
        _put(self._obs, (o.camera_id, o.frame_seq), o)

    def target(self, t: Target) -> None:
        _put(self._targets, t.seq, t)

    def galvo_status(self, s: GalvoStatus) -> dict[str, float] | None:
        """The completed update's stages (ms), if this status completes one."""
        return self.stats.applied(s)

    def slot(self, p: dict[str, Any]) -> None:
        for r in p.get("received", ()):
            _put(self._rx, (r["camera_id"], r["seq"]), int(r["t_rx_ns"]))
        used = {u["camera_id"]: self._obs.get((u["camera_id"], u["seq"])) for u in p.get("used", ())}
        target = self._targets.get(p.get("target_seq"))
        if not used or None in used.values() or target is None:
            return
        rx = {c: self._rx[(c, o.frame_seq)] for c, o in used.items() if (c, o.frame_seq) in self._rx}
        self.stats.add(used, rx, int(p["t_start_ns"]), target)

    def run_start(self) -> None:
        self.stats.start_run()

    def run_end(self, run_id: int) -> dict[str, Any]:
        self.last_run = {"run_id": run_id, **self.stats.snapshot("run")}
        return self.last_run

    # -- output ------------------------------------------------------------------------------
    def view(self, t_now: int) -> dict[str, Any]:
        if self._cache is None or self._cache_t is None or t_now - self._cache_t >= _S:
            self._cache_t = t_now
            self._cache = {w: self.stats.snapshot(w) for w in ("1s", "run", "session")}
        return {**self._cache, "last_run": self.last_run}
