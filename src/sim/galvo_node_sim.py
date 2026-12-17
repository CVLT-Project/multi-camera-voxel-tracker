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

Debug option `laser_safety_shutdown = false` (user, 2026-12-16): no automatic laser switch-off —
no timeout, the applied target stays on the output after its expiry, no epoch block. The kill
switch, a laser-off target and every acceptance check (setup, expiry on reception, transport age)
stay.

Monitoring (S7 part 2, D-61): besides the mirrored GalvoStatus it pushes the §11.1 `status` at
most every 50 ms (≤ 20 Hz) and one `target_record` per received Target, sent when its fate is
known: rejected at once; accepted when it is applied, or with `t_applied_ns` null when it expired
or a newer target replaced it before it was played (a miss, F-VLT-39).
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
        self.safety_shutdown = bool(config.get("laser_safety_shutdown"))
        self._next: Ns = clock.now()
        self._seq = 0
        self._pending: Target | None = None           # newest accepted, maybe not yet due
        self._pending_rx: Ns = 0
        self._last_status_push: Ns | None = None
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
        if monitor is not None and not self.safety_shutdown:
            monitor.push("event", {"name": "laser_safety_shutdown_off", "t_mono_ns": str(clock.mono()),
                                   "reason": "debug configuration", "details": {}})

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

    def _reject_reason(self, t: Target, now: Ns) -> str | None:
        if t.setup_revision != self.setup_revision:
            reason = "setup_mismatch"
        elif now >= t.t_valid_until_ns:
            reason = "expired"
        elif now - t.t_created_ns > self._transport_ns:
            reason = "transport_age"
        else:
            return None
        self.rejected[reason] += 1
        return reason

    def _record(self, t: Target, t_rx: Ns, reason: str | None, t_applied: Ns | None, laser: bool) -> None:
        if self.monitor is not None:
            self.monitor.push("target_record", {
                "target_seq": t.seq, "control_session_id": t.session_id, "t_rx_ns": str(t_rx),
                "accepted": reason is None, "reject_reason": reason, "t_place_ns": str(t.t_place_ns),
                "t_applied_ns": None if t_applied is None else str(t_applied), "laser_on": laser})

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
            reason = self._reject_reason(t, now)
            if reason is None:
                if self._pending is not None and self._pending is not self._applied:
                    self._record(self._pending, self._pending_rx, None, None, False)   # replaced, never played
                self._pending, self._pending_rx = t, now
                self._last_fresh_mono = self.clock.mono()
            else:
                self._record(t, now, reason, None, False)
        changed = False
        if self._pending is not None and now >= self._pending.t_valid_until_ns:
            if self._pending is not self._applied:
                self._record(self._pending, self._pending_rx, None, None, False)       # expired unused
            self._pending = None
        if self._pending is not None and self._pending.t_place_ns <= now + self._block_ns:
            if self._pending is not self._applied:
                self.current, self._applied, changed = self._pending, self._pending, True
        safety = self.safety_shutdown
        if safety and self.current is not None and now >= self.current.t_valid_until_ns:
            self.current = None                                 # never applied after its expiry
        timed_out = (safety and self._last_fresh_mono is not None
                     and self.clock.mono() - self._last_fresh_mono > self._timeout_ns)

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
        elif safety and self.blocked_epoch is not None and self.current.arm_epoch <= self.blocked_epoch:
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
            self._record(self.current, self._pending_rx, None, now, laser)
        if changed or self._last_status is None or now - self._last_status >= STATUS_PERIOD_NS:
            self._send_status(now)
        if self.monitor is not None and (self._last_status_push is None
                                         or now - self._last_status_push >= STATUS_PERIOD_NS):
            self._push_status(now)
        self._next = now + self._block_ns

    def _push_status(self, now: Ns) -> None:
        """§11.1 `status` of the galvo node (D-61); the stand-in has no output stream, so no underruns."""
        self._last_status_push = now
        sync, mirror = self.clock.sync(), self.command(now)
        self.monitor.push("status", {
            "laser_on": self.laser_on, "laser_off_reason": self.laser_off_reason,
            "kill_switch_pressed": self.kill_switch_pressed, "blocked_epoch": self.blocked_epoch,
            "target_age_ms": None if self._last_fresh_mono is None
            else round((self.clock.mono() - self._last_fresh_mono) / 1e6, 2),
            "mirror": None if mirror is None else [round(c, 6) for c in mirror], "underruns": 0,
            "synced": sync.synced, "clock_offset_ns": str(sync.offset_ns)})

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


def main(argv: list[str] | None = None) -> int:
    """Run the stand-in galvo node as its own process (real clock, UDP), e.g. to test ControlNodeSim or
    the control node over the network: `python3 -m sim.galvo_node_sim`."""
    import argparse
    import time
    from pathlib import Path

    from common.clock_status import ClockStatus
    from common.sequence import SequenceTracker
    from common.setup_identity import SetupIdentity
    from common.udp_link import StateLink

    cfg_dir = Path(__file__).resolve().parents[1] / "config"
    ap = argparse.ArgumentParser(description="Stand-in galvo node (no hardware): Targets in, GalvoStatus out")
    ap.add_argument("--config", type=Path, default=cfg_dir / "config.toml")
    ap.add_argument("--marker-map", type=Path, default=cfg_dir / "marker_map_400mm.json")
    ap.add_argument("--profile", type=Path, default=cfg_dir / "camera_profile.json")
    ap.add_argument("--seconds", type=float, default=0.0, help="stop after this many seconds (0 = until Ctrl+C)")
    args = ap.parse_args(argv)
    cfg = Config.load(args.config, "galvo")
    setup = SetupIdentity(cfg, args.marker_map, args.profile)
    addresses, ports = cfg.get("addresses"), cfg.get("ports")
    clock = ClockStatus()
    link = StateLink(("0.0.0.0", ports["target"]), {"galvo_status": (addresses["control"], ports["galvo_status"])},
                     MessageCodec(), SequenceTracker())
    galvo = GalvoNodeSim(cfg, link, clock, setup.revision)
    print(f"GalvoNodeSim (stand-in): Targets on :{ports['target']}, GalvoStatus to "
          f"{addresses['control']}:{ports['galvo_status']}. Ctrl+C to stop.")
    if not galvo.safety_shutdown:
        print("  laser_safety_shutdown = false: no timeout, no expiry switch-off, no epoch block (debug)")
    end = time.monotonic() + args.seconds if args.seconds > 0 else None
    last_print = time.monotonic()
    try:
        while end is None or time.monotonic() < end:
            galvo.step(clock.now())
            if time.monotonic() - last_print >= 1.0:
                last_print = time.monotonic()
                cmd = galvo.command(clock.now())
                print(f"  applied {len(galvo.applied):5d}  laser {'ON ' if galvo.laser_on else 'off'}"
                      f" ({galvo.laser_off_reason or '-'})  mirror {None if cmd is None else tuple(round(c, 3) for c in cmd)}"
                      f"  rejected {dict(galvo.rejected)}")
            time.sleep(max(0.0, (galvo.next_time() - clock.now()) / 1e9))
    except KeyboardInterrupt:
        pass
    finally:
        link.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
