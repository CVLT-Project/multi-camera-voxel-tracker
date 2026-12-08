"""Cross-node plausibility checks on the mirror stream (PlausibilityChecker, §11, §11.7).

S7 part 1 (D-25): the checks that need only one camera node's mirrored Observations — stage
times against the T1 budgets of §11.2, timestamp order, time going backwards, clock offset and
frame rate. Incidents only notify; the monitor never acts on the system (NF-VLT-6, NF-VLT-10).
The caller (MonitorServer) does not feed a sender while its input is marked incomplete.
"""

from __future__ import annotations

from collections import deque
from typing import NamedTuple

from common.config import Config
from common.messages import Observation
from common.types import Ns

# §11.2 T1: stage 1 readout part (mid-exposure → readout complete) and stage 2 camera action WCET.
WCET_MS: dict[str, dict[str, float]] = {"T1": {"camera_input": 6.0, "camera_action": 4.0}}
MIN_FRAME_RATE = 80                     # F-VLT-43
_WINDOW_NS = 1_000_000_000
_MS = 1e6


class Incident(NamedTuple):
    t: Ns                                # node shared-clock time of the message that shows it
    check: str
    transaction: str | None
    stage: str | None
    node: str
    seqs: tuple[int, ...]
    value: float
    limit: float


class PlausibilityChecker:
    def __init__(self, config: Config, wcet: dict[str, dict[str, float]]) -> None:
        self._wcet = wcet
        self._offset_limit_ms = config.get("clock_sync_limit_ms")
        self._last_exposure: dict[str, tuple[str, Ns]] = {}           # node → (session, t_exposure)
        self._window: dict[str, tuple[int, int, int]] = {}            # node → (start, last arrival, count)

    def feed(self, node: str, msg: object, t_arrival: int) -> list[Incident]:
        if not isinstance(msg, Observation):
            return []
        out: list[Incident] = []
        seqs = (msg.frame_seq,)

        def incident(check: str, value: float, limit: float, stage: str | None = None) -> None:
            out.append(Incident(msg.t_exposure_ns, check, "T1" if stage else None, stage, node, seqs,
                                value, limit))

        stamps = (msg.t_exposure_ns, msg.t_readout_ns, msg.t_detected_ns, msg.t_sent_ns)
        if any(a > b for a, b in zip(stamps, stamps[1:])):
            incident("timestamp_order", 0.0, 0.0)
        for stage, ms in (("camera_input", (msg.t_readout_ns - msg.t_exposure_ns) / _MS),
                          ("camera_action", (msg.t_sent_ns - msg.t_readout_ns) / _MS)):
            if ms > self._wcet["T1"][stage]:
                incident(stage, ms, self._wcet["T1"][stage], stage)

        last = self._last_exposure.get(node)
        if last is not None and last[0] == msg.session_id and msg.t_exposure_ns < last[1]:
            incident("time_backwards", (last[1] - msg.t_exposure_ns) / _MS, 0.0)
        self._last_exposure[node] = (msg.session_id, msg.t_exposure_ns)

        offset_ms = abs(msg.clock_offset_ns) / _MS
        if offset_ms > self._offset_limit_ms:
            incident("clock_offset", offset_ms, self._offset_limit_ms)

        start, prev, count = self._window.get(node, (t_arrival, t_arrival, 0))
        if t_arrival - prev > _WINDOW_NS:             # a pause: the stale rule's case, not a rate
            start, count = t_arrival, 0
        elif t_arrival - start >= _WINDOW_NS:
            if count < MIN_FRAME_RATE:
                incident("frame_rate", count, MIN_FRAME_RATE)
            start, count = t_arrival, 0
        self._window[node] = (start, t_arrival, count + 1)
        return out
