"""Cross-node plausibility checks on the mirror stream (PlausibilityChecker, §11, §11.7).

S7 part 1 (D-25): the checks that need only one camera node's mirrored Observations — stage
times against the T1 budgets of §11.2, timestamp order, time going backwards, clock offset and
frame rate. S7 part 2 (D-68, D-69): the checks across nodes — sent vs received (camera → control,
control → galvo), Targets rejected, never applied or applied after their expiry, the chain stages of
every position update against §11.2 and the whole chain end to end against 45 ms (v10), timestamps out of order across
nodes, the galvo's clock offset, Target and GalvoStatus rates, the physical plausibility of the ball
track, the laser on without a request, and the aiming-error alarm recomputed from the control
node's own reports. Incidents only notify; the monitor never acts on the system (NF-VLT-6,
NF-VLT-10). The caller (MonitorServer) does not feed a sender while its input is marked
incomplete, and passes the incomplete nodes to `tick` so that a gap is never taken for a loss.
"""

from __future__ import annotations

import math
from collections import deque
from typing import NamedTuple

from common.config import Config
from common.messages import GalvoStatus, MonitorMessage, Observation, Target
from common.types import Ns

# §11.2 T1: stage 1 readout part (mid-exposure → readout complete) and stage 2 camera action WCET;
# the chain stages the laptop sees per update (D-53 budgets, v10 frame wait and mirror settling) and
# the end-to-end deadline of the whole chain (NF-VLT-18).
WCET_MS: dict[str, dict[str, float]] = {"T1": {"frame_wait": 13.0, "camera_input": 6.0, "camera_action": 4.0,
                                               "to_control": 12.0, "control_action": 1.0, "to_galvo": 5.0,
                                               "mirror_settle": 1.0, "end_to_end": 45.0}}
MIN_FRAME_RATE = 80                     # F-VLT-43
MIN_GALVO_STATUS_RATE = 20              # F-VLT-25: GalvoStatus at least every 50 ms
TARGET_RATE_SHARE = 0.95                # D-68: Targets per second ≥ 95 % of the fusion rate
ENVELOPE_SPEED_MM_S = 500.0             # NF-VLT-1 operating envelope
ENVELOPE_ACCEL_MM_S2 = 1500.0
IMPLAUSIBLE_FACTOR = 1.5                # D-68: flag a track beyond 1.5 × the envelope, not the filter settling
LOSS_GRACE_NS = 200_000_000             # D-69: a sent message not received after 200 ms is lost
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
        self._target_rate = TARGET_RATE_SHARE * 1000.0 / config.get("fusion_period_ms")
        self._residual_px = config.get("plausibility_px")
        self._cube = config.get("cube_size_mm")
        self._radius = config.get("ball_radius_mm")
        self._aim_limit = config.get("aiming_error_max_mm")
        self._aim_persist_ns = int(config.get("aiming_error_persist_ms") * _MS)
        self._last_exposure: dict[str, tuple[str, Ns]] = {}           # node → (session, t_exposure)
        self._window: dict[str, tuple[int, int, int]] = {}            # rate key → (start, last arrival, count)
        self._sent_obs: dict[int, deque[tuple[int, int, Ns]]] = {}    # camera → (frame_seq, arrival, t_exposure)
        self._obs_t_sent: dict[tuple[int, int], Ns] = {}              # (camera, frame_seq) → t_sent
        self._sent_targets: deque[tuple[int, int, Ns]] = deque()      # (seq, arrival, t_created) not yet recorded
        self._targets: dict[int, Target] = {}                         # seq → Target, last ≈ 2 s
        self._last_slot: int | None = None                            # arrival of the newest control slot
        self._last_record: int | None = None                          # arrival of the newest target_record
        self._aim_since: Ns | None = None                             # aiming error above the limit since
        self._aim_alarm = False                                       # the control node reported it
        self._aim_flagged = False

    # -- input ---------------------------------------------------------------------------------
    def feed(self, node: str, msg: object, t_arrival: int) -> list[Incident]:
        if isinstance(msg, Observation):
            return self._observation(node, msg, t_arrival)
        if isinstance(msg, Target):
            return self._target(msg, t_arrival)
        if isinstance(msg, GalvoStatus):
            return self._galvo_status(msg, t_arrival)
        if isinstance(msg, MonitorMessage):
            if node == "control" and msg.kind == "slot":
                return self._slot(msg, t_arrival)
            if node == "control" and msg.kind == "status":
                return self._control_status(msg)
            if node == "control" and msg.kind == "event":
                if msg.payload.get("name") == "alarm" and msg.payload.get("reason") == "aiming_error":
                    self._aim_alarm = True
            if node == "galvo" and msg.kind == "target_record":
                return self._target_record(msg, t_arrival)
        return []

    def _rate(self, key: str, t_arrival: int, minimum: float, make) -> list[Incident]:
        start, prev, count = self._window.get(key, (t_arrival, t_arrival, 0))
        out = []
        if t_arrival - prev > _WINDOW_NS:             # a pause: the stale rule's case, not a rate
            start, count = t_arrival, 0
        elif t_arrival - start >= _WINDOW_NS:
            if count < minimum:
                out.append(make(count, minimum))
            start, count = t_arrival, 0
        self._window[key] = (start, t_arrival, count + 1)
        return out

    def _observation(self, node: str, msg: Observation, t_arrival: int) -> list[Incident]:
        out: list[Incident] = []
        seqs = (msg.frame_seq,)

        def incident(check: str, value: float, limit: float, stage: str | None = None) -> Incident:
            return Incident(msg.t_exposure_ns, check, "T1" if stage else None, stage, node, seqs, value, limit)

        stamps = (msg.t_exposure_ns, msg.t_readout_ns, msg.t_detected_ns, msg.t_sent_ns)
        if any(a > b for a, b in zip(stamps, stamps[1:])):
            out.append(incident("timestamp_order", 0.0, 0.0))
        for stage, ms in (("camera_input", (msg.t_readout_ns - msg.t_exposure_ns) / _MS),
                          ("camera_action", (msg.t_sent_ns - msg.t_readout_ns) / _MS)):
            if ms > self._wcet["T1"][stage]:
                out.append(incident(stage, ms, self._wcet["T1"][stage], stage))

        last = self._last_exposure.get(node)
        if last is not None and last[0] == msg.session_id and msg.t_exposure_ns < last[1]:
            out.append(incident("time_backwards", (last[1] - msg.t_exposure_ns) / _MS, 0.0))
        self._last_exposure[node] = (msg.session_id, msg.t_exposure_ns)

        offset_ms = abs(msg.clock_offset_ns) / _MS
        if offset_ms > self._offset_limit_ms:
            out.append(incident("clock_offset", offset_ms, self._offset_limit_ms))
        out += self._rate(node, t_arrival, MIN_FRAME_RATE, lambda n, m: incident("frame_rate", n, m))

        self._sent_obs.setdefault(msg.camera_id, deque()).append((msg.frame_seq, t_arrival, msg.t_exposure_ns))
        self._obs_t_sent[(msg.camera_id, msg.frame_seq)] = msg.t_sent_ns
        if len(self._obs_t_sent) > 2000:
            del self._obs_t_sent[next(iter(self._obs_t_sent))]
        return out

    def _target(self, t: Target, t_arrival: int) -> list[Incident]:
        self._targets[t.seq] = t
        if len(self._targets) > 200:
            del self._targets[next(iter(self._targets))]
        self._sent_targets.append((t.seq, t_arrival, t.t_created_ns))
        return self._rate("control/Target", t_arrival, self._target_rate,
                          lambda n, m: Incident(t.t_created_ns, "target_rate", None, None, "control", (t.seq,), n, m))

    def _galvo_status(self, s: GalvoStatus, t_arrival: int) -> list[Incident]:
        out = []
        offset_ms = abs(s.clock_offset_ns) / _MS
        if offset_ms > self._offset_limit_ms:
            out.append(Incident(s.t_applied_ns, "clock_offset", None, None, "galvo", (s.seq,), offset_ms,
                                self._offset_limit_ms))
        tgt = self._targets.get(s.applied_target_seq) if s.applied_target_seq is not None else None
        if tgt is not None and s.t_applied_ns < tgt.t_created_ns:
            out.append(Incident(s.t_applied_ns, "time_order", "T1", "to_galvo", "galvo", (s.seq, tgt.seq),
                                (s.t_applied_ns - tgt.t_created_ns) / _MS, 0.0))
        out += self._rate("galvo/GalvoStatus", t_arrival, MIN_GALVO_STATUS_RATE,
                          lambda n, m: Incident(s.t_applied_ns, "galvo_status_rate", None, None, "galvo", (s.seq,), n, m))
        return out

    def _slot(self, msg: MonitorMessage, t_arrival: int) -> list[Incident]:
        p, out = msg.payload, []
        self._last_slot = t_arrival
        t_slot = int(p["t_slot_ns"])
        for r in [*p.get("received", ()), *p.get("discarded", ())]:
            cam, seq = r.get("camera_id"), r.get("seq")
            if cam is None or seq is None:
                continue
            q = self._sent_obs.get(cam)
            while q and q[0][0] <= seq:               # this frame and older ones: arrived or superseded (D-69)
                q.popleft()
            t_sent = self._obs_t_sent.get((cam, seq))
            if "t_rx_ns" in r and t_sent is not None and int(r["t_rx_ns"]) < t_sent:
                out.append(Incident(int(r["t_rx_ns"]), "time_order", "T1", "to_control", "control", (seq,),
                                    (int(r["t_rx_ns"]) - t_sent) / _MS, 0.0))
        ball = p.get("ball")
        if ball is not None:
            seqs = (p["slot_seq"],)
            speed = math.hypot(*ball["vel_mm_s"])
            accel = math.hypot(*ball["acc_mm_s2"])
            pos = ball["pos_mm"]
            for check, value, limit in (("ball_speed", speed, IMPLAUSIBLE_FACTOR * ENVELOPE_SPEED_MM_S),
                                        ("ball_accel", accel, IMPLAUSIBLE_FACTOR * ENVELOPE_ACCEL_MM_S2),
                                        ("fusion_residual", ball["residual_px"], self._residual_px)):
                if value > limit:
                    out.append(Incident(t_slot, check, None, None, "control", seqs, value, limit))
            outside = max(max(-c, c - s) for c, s in zip(pos, self._cube))
            if outside > self._radius:
                out.append(Incident(t_slot, "ball_outside_cube", None, None, "control", seqs, outside, self._radius))
        return out

    def _target_record(self, msg: MonitorMessage, t_arrival: int) -> list[Incident]:
        p, out = msg.payload, []
        self._last_record = t_arrival
        seq = p["target_seq"]
        while self._sent_targets and self._sent_targets[0][0] <= seq:
            self._sent_targets.popleft()
        t_rx = int(p["t_rx_ns"])

        def incident(check: str, value: float, limit: float, stage: str | None = "to_galvo") -> None:
            out.append(Incident(t_rx, check, "T1" if stage else None, stage, "galvo", (seq,), value, limit))

        if not p["accepted"]:
            incident("target_rejected", 0.0, 0.0)
            return out
        if p["t_applied_ns"] is None:
            incident("target_not_applied", 0.0, 0.0)
            return out
        tgt = self._targets.get(seq)
        if tgt is not None:
            t_applied = int(p["t_applied_ns"])
            if t_applied >= tgt.t_valid_until_ns:                          # F-VLT-22: never after its expiry
                incident("applied_after_expiry", (t_applied - tgt.t_valid_until_ns) / _MS, 0.0)
            if p["laser_on"] and not tgt.laser_on:                          # F-VLT-21: only on request
                incident("laser_without_request", 1.0, 0.0, None)
        return out

    def _control_status(self, msg: MonitorMessage) -> list[Incident]:
        """D-68: F-VLT-26 recomputed — aiming error above the limit for the persistence time while
        tracking must bring the control node's `alarm` (aiming_error)."""
        p = msg.payload
        err = p.get("aiming_error_mm")
        if p.get("configuration") == "aiming_measurement":                   # v11: T6 is no alarm there
            self._aim_since, self._aim_alarm, self._aim_flagged = None, False, False
            return []
        if p.get("mode") != "TRACKING" or (err is not None and err <= self._aim_limit):
            self._aim_since, self._aim_alarm, self._aim_flagged = None, False, False
            return []
        if err is None:                                                      # unmeasurable: no change
            return []
        if self._aim_since is None:
            self._aim_since = msg.t_ns
        late = msg.t_ns - self._aim_since - self._aim_persist_ns
        if late > LOSS_GRACE_NS // 2 and not self._aim_alarm and not self._aim_flagged:
            self._aim_flagged = True
            return [Incident(msg.t_ns, "missed_alarm", "T6", None, "control", (), (msg.t_ns - self._aim_since) / _MS,
                             self._aim_persist_ns / _MS)]
        return []

    def chain_entry(self, rec: dict[str, float], t_applied: Ns, target_seq: int) -> list[Incident]:
        """One completed position update of ChainStats: the control and galvo stages against §11.2 T1."""
        out = []
        node = {"frame_wait": "camera", "to_galvo": "galvo"}
        for stage in ("frame_wait", "to_control", "control_action", "to_galvo", "end_to_end"):
            limit = self._wcet["T1"][stage]
            if stage in rec and rec[stage] > limit:
                out.append(Incident(t_applied, "deadline" if stage == "end_to_end" else stage, "T1", stage,
                                    node.get(stage, "control"), (target_seq,), rec[stage], limit))
        return out

    def tick(self, t_now: int, incomplete: set[str]) -> list[Incident]:
        """D-69: messages sent but not received within LOSS_GRACE_NS. Only while the receiver keeps
        reporting (its last record ≤ 200 ms old) and neither side's monitor input has a gap."""
        out: list[Incident] = []
        control_live = self._last_slot is not None and t_now - self._last_slot <= LOSS_GRACE_NS
        for cam, q in self._sent_obs.items():
            while q and t_now - q[0][1] > LOSS_GRACE_NS:
                seq, _, t_exp = q.popleft()
                if control_live and not {f"camera{cam}", "control"} & incomplete:
                    out.append(Incident(t_exp, "observation_lost", "T1", "to_control", f"camera{cam}", (seq,), 1.0, 0.0))
        galvo_live = self._last_record is not None and t_now - self._last_record <= LOSS_GRACE_NS
        while self._sent_targets and t_now - self._sent_targets[0][1] > LOSS_GRACE_NS:
            seq, _, t_created = self._sent_targets.popleft()
            if galvo_live and not {"control", "galvo"} & incomplete:
                out.append(Incident(t_created, "target_lost", "T1", "to_galvo", "control", (seq,), 1.0, 0.0))
        return out

    def reset_session(self) -> None:
        """A new control session: its slots and Targets are numbered afresh."""
        self._sent_targets.clear()
        self._targets.clear()
        self._aim_since, self._aim_alarm, self._aim_flagged = None, False, False

