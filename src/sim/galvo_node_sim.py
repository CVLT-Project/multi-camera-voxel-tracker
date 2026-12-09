"""Galvo node simulator — **stand-in until the laser team delivers** (D-35).

20-concept.v6.md §11 GalvoNodeSim, NF-VLT-31, F-VLT-5/10/21/22/25. Owner: laser team (§11.8).

Speaks the real protocol (Target in on `ports.target`, GalvoStatus out to `ports.galvo_status`)
and never drives hardware. The spec's GalvoNodeSim runs the real TargetGuard and LaserPolicy,
which do not exist yet; this stand-in carries their essential rules so the control node has a
peer: a Target is accepted only with our setup, before its expiry and with a transport age
≤ `target_transport_max_age_ms`; the newest accepted target with t_place ≤ now is applied and
never after its expiry; a laser-off target acts on reception; no fresh valid target for
`laser_timeout_ms` (local monotonic clock) → laser off and the epoch blocked; the first epoch
of a new control session is blocked; GalvoStatus on each newly applied target and at least
every 50 ms.

v8: `command(t)` is the mirror command on the output at time t — the OutputStream's
c + ċ·dt + ½c̈·dt² of the applied target, clamped to `galvo_limits` (F-VLT-9). The node holds
no galvo model.
"""

from __future__ import annotations

import secrets
from collections import Counter
from typing import Any, NamedTuple

from common.config import Config
from common.messages import GalvoStatus, MessageCodec, Target
from common.types import Ns

STATUS_PERIOD_NS = 50_000_000


class Applied(NamedTuple):
    t_applied_ns: Ns
    target: Target
    laser_on: bool


class GalvoNodeSim:
    def __init__(self, config: Config, link: Any, clock: Any, setup_revision: str, monitor: Any = None) -> None:
        self.link = link
        self.clock = clock
        self.monitor = monitor
        self.setup_revision = setup_revision
        self.session_id = secrets.token_hex(16)
        self._codec = MessageCodec()
        self._block_ns = int(config.get("galvo_block_ms") * 1e6)
        self._timeout_ns = int(config.get("laser_timeout_ms") * 1e6)
        self._transport_ns = int(config.get("target_transport_max_age_ms") * 1e6)
        self._limits = config.get("galvo_limits")
        self._next: Ns = clock.now()
        self._seq = 0
        self._pending: Target | None = None           # newest accepted, maybe not yet due
        self.current: Target | None = None            # on the output
        self._applied: Target | None = None           # last target ever applied
        self._last_fresh_mono: int | None = None
        self.blocked_epoch: int | None = None
        self.laser_on = False
        self.laser_off_reason: str | None = "startup"
        self._t_laser_change: Ns = clock.now()
        self._last_status: Ns | None = None
        self.kill_switch_pressed = False
        self.applied: list[Applied] = []
        self.rejected: Counter[str] = Counter()
        self.statuses_sent = 0

    def command(self, t: Ns) -> tuple[float, float] | None:
        """Mirror command on the output at t (v8 OutputStream), None before the first target."""
        tgt = self.current
        if tgt is None:
            return None
        dt = (t - tgt.t_place_ns) / 1e9
        x0, x1, y0, y1 = self._limits
        cx, cy = (c + r * dt + 0.5 * a * dt * dt for c, r, a in zip(tgt.mirror, tgt.mirror_rate, tgt.mirror_accel))
        return min(max(cx, x0), x1), min(max(cy, y0), y1)

    def next_time(self) -> Ns:
        return self._next

    def _accept(self, t: Target, now: Ns) -> bool:
        if t.setup_revision != self.setup_revision:
            self.rejected["setup_mismatch"] += 1
        elif now >= t.t_valid_until_ns:
            self.rejected["expired"] += 1
        elif now - t.t_created_ns > self._transport_ns:
            self.rejected["transport_age"] += 1
        else:
            return True
        return False

    def _block(self, epoch: int) -> None:
        self.blocked_epoch = epoch if self.blocked_epoch is None else max(self.blocked_epoch, epoch)

    def step(self, now: Ns) -> None:
        res = self.link.drain(Target, now)
        for reason, n in res.rejected.items():
            self.rejected[reason] += n
        t = res.latest.get("control")
        if t is not None:
            if "control" in res.new_sessions:
                self._block(t.arm_epoch)                       # a new control session must re-arm
            if self._accept(t, now):
                self._pending = t
                self._last_fresh_mono = self.clock.mono()
        changed = False
        if self._pending is not None and now >= self._pending.t_valid_until_ns:
            self._pending = None
        if self._pending is not None and self._pending.t_place_ns <= now + self._block_ns:
            if self._pending is not self._applied:
                self.current, self._applied, changed = self._pending, self._pending, True
        if self.current is not None and now >= self.current.t_valid_until_ns:
            self.current = None                                 # never applied after its expiry
        timed_out = self._last_fresh_mono is not None and self.clock.mono() - self._last_fresh_mono > self._timeout_ns

        reason: str | None
        if self.kill_switch_pressed:
            reason = "kill_switch"
        elif self._last_fresh_mono is None:
            reason = "startup"
        elif timed_out:
            reason = "timeout"
        elif self._pending is not None and not self._pending.laser_on:
            reason = "not_armed"                                # a laser-off target acts on reception
        elif self.current is None or not self.current.laser_on:
            reason = "not_armed"
        elif self.blocked_epoch is not None and self.current.arm_epoch <= self.blocked_epoch:
            reason = "not_armed"
        else:
            reason = None
        if reason in ("kill_switch", "timeout") and self._applied is not None:
            self._block(self._applied.arm_epoch)                # a local safety fault blocks the epoch
        laser = reason is None
        if laser != self.laser_on:
            self.laser_on, self._t_laser_change = laser, now
        self.laser_off_reason = reason
        if changed:
            self.applied.append(Applied(now, self.current, laser))
        if changed or self._last_status is None or now - self._last_status >= STATUS_PERIOD_NS:
            self._send_status(now)
        self._next = now + self._block_ns

    def _send_status(self, now: Ns) -> None:
        sync = self.clock.sync()
        status = GalvoStatus(
            session_id=self.session_id, setup_revision=self.setup_revision, seq=self._seq,
            applied_target_seq=None if self.current is None else self.current.seq,
            t_applied_ns=now, laser_on=self.laser_on, laser_off_reason=self.laser_off_reason,
            kill_switch_pressed=self.kill_switch_pressed, t_laser_change_ns=self._t_laser_change,
            synced=sync.synced, clock_offset_ns=sync.offset_ns,
        )
        self._seq = (self._seq + 1) & 0xFFFFFFFF
        self._last_status = now
        if self.link.send("galvo_status", status):
            self.statuses_sent += 1
        if self.monitor is not None:
            self.monitor.push("GalvoStatus", self._codec.encode(status))
