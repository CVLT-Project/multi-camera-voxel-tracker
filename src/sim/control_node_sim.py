"""Control node simulator: scripted Targets to a galvo node, GalvoStatus recorded (ControlNodeSim).

20-concept.v11.md §11 ControlNodeSim, NF-VLT-31; delivered to the laser team for S3. Owner: control team.

Tests the control ↔ galvo link without cameras: it speaks the real protocol (Target to the galvo
node's `ports.target`, GalvoStatus back on `ports.galvo_status`), sends one Target per fusion
period like the control node, and plays a *script* of steps:

    idle            laser off, aim at the cube centre (keeps the galvo timeout fed)
    point           one fixed aim point (purpose SCAN unless given), or a raw mirror command `mirror`
    grid            a grid of points on the floor or a wall, each held `dwell_ms`
    circle          a moving aim on a circle (purpose TRACK, with velocity and acceleration)
    silence         send nothing (galvo timeout → laser off, F-VLT-10)
    expired         targets whose validity has already ended (must never be applied, F-VLT-22)
    wrong_setup     targets of another installation (must be refused, F-VLT-24)
    malformed       invalid datagrams (must be dropped and counted, F-VLT-23)

Every step may set `laser` and `epoch`. The galvo node blocks the first arm epoch of a new
control session, so the built-in scripts send epoch 0 first and switch the laser on with epoch 1.

v8: a Target carries mirror commands (fraction of the DAC full scale), not an aim point. Aim points
in mm go through a GalvoModel like the control node's TargetBuilder (rate and acceleration along the
path included): the stored galvo calibration with `--galvo-calibration`, else the nominal model of
the reference installation. A `point` step with `mirror: [x, y]` sends that command as is, e.g. for
a galvo node that has never been scanned.

Command line (in src/):
    python3 -m sim.control_node_sim --local                      # against the stand-in GalvoNodeSim
    python3 -m sim.control_node_sim --script basic               # against the galvo node of config.toml
    python3 -m sim.control_node_sim --script my_script.json --galvo 192.168.50.30:5020
The galvo node checks a Target's age on the shared clock (≤ `target_transport_max_age_ms`), so run
this on a machine whose clock is synchronised with the galvo node's (PTP, or the same machine).
"""

from __future__ import annotations

import json
import math
import secrets
import time
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, NamedTuple

from common.config import Config
from common.galvo_model import GalvoModel
from common.messages import GalvoStatus, MessageCodec, Purpose, Target
from common.types import Ns, Vec3
from control.target_builder import GRANULARITY_NS, TargetBuilder

MS = 1_000_000
STEPS = ("idle", "point", "grid", "circle", "silence", "expired", "wrong_setup", "malformed")

BUILTIN_SCRIPTS: dict[str, list[dict[str, Any]]] = {
    # Link and laser basics: idle, a point with laser off, then on (epoch 1), a floor grid, a circle.
    "basic": [
        {"do": "idle", "for_ms": 500},
        {"do": "point", "pos": [200, 200, 0], "laser": False, "for_ms": 500},
        {"do": "point", "pos": [200, 200, 0], "laser": True, "epoch": 1, "for_ms": 1000},
        {"do": "grid", "plane": "floor", "n": 3, "dwell_ms": 300, "laser": True, "epoch": 1},
        {"do": "circle", "center": [200, 200, 0], "radius": 100, "speed_mm_s": 300, "plane": "floor",
         "laser": True, "epoch": 1, "for_ms": 3000},
        {"do": "idle", "epoch": 1, "for_ms": 500},
    ],
    # Safety reactions of the galvo node: silence (timeout), expired, wrong setup, malformed, re-arming.
    "safety": [
        {"do": "idle", "for_ms": 300},
        {"do": "point", "pos": [200, 200, 0], "laser": True, "epoch": 1, "for_ms": 500},
        {"do": "silence", "for_ms": 300},
        {"do": "point", "pos": [200, 200, 0], "laser": True, "epoch": 1, "for_ms": 300},
        {"do": "point", "pos": [200, 200, 0], "laser": True, "epoch": 2, "for_ms": 300},
        {"do": "expired", "pos": [300, 300, 0], "laser": True, "epoch": 2, "for_ms": 200},
        {"do": "wrong_setup", "pos": [100, 100, 0], "laser": True, "epoch": 2, "for_ms": 200},
        {"do": "malformed", "for_ms": 200},
        {"do": "point", "pos": [200, 200, 0], "laser": False, "epoch": 2, "for_ms": 300},
    ],
}


@dataclass
class Step:
    do: str
    for_ms: float = 0.0
    pos: Vec3 | None = None                    # None: cube centre
    mirror: tuple[float, float] | None = None  # point: raw mirror command instead of `pos`
    laser: bool = False
    epoch: int = 0
    purpose: str | None = None
    plane: str = "floor"
    n: int = 3
    dwell_ms: float = 300.0
    center: Vec3 = (200.0, 200.0, 0.0)
    radius: float = 100.0
    speed_mm_s: float = 300.0

    @property
    def duration_ns(self) -> int:
        if self.do == "grid":
            return int(self.n * self.n * self.dwell_ms * MS)
        return int(self.for_ms * MS)


def load_script(script: str | Path) -> list[Step]:
    """A built-in script name or a JSON file with a list of steps."""
    raw = BUILTIN_SCRIPTS.get(str(script))
    if raw is None:
        raw = json.loads(Path(script).read_text(encoding="utf-8"))
    steps = []
    for item in raw:
        item = dict(item)
        for key in ("pos", "center", "mirror"):
            if key in item:
                item[key] = tuple(float(v) for v in item[key])
        steps.append(Step(**item))
    for s in steps:
        if s.do not in STEPS:
            raise ValueError(f"unknown step: {s.do}")
    return steps


def _plane_point(plane: str, a: float, b: float, size: Vec3) -> Vec3:
    """(a, b) on a face → cube coordinates (floor z = 0, wall x = size x, wall y = size y)."""
    return {"floor": (a, b, 0.0), "far_x": (size[0], a, b), "far_y": (a, size[1], b)}[plane]


def _grid_points(plane: str, n: int, size: Vec3, margin: float = 60.0) -> list[Vec3]:
    ea, eb = {"floor": (size[0], size[1]), "far_x": (size[1], size[2]), "far_y": (size[0], size[2])}[plane]
    va = [margin + i * (ea - 2 * margin) / max(n - 1, 1) for i in range(n)]
    vb = [margin + i * (eb - 2 * margin) / max(n - 1, 1) for i in range(n)]
    return [_plane_point(plane, a, b, size) for b in vb for a in va]


class Sent(NamedTuple):
    t_sent: Ns
    target: Target
    step: int
    kind: str


@dataclass
class Report:
    sent: Counter = field(default_factory=Counter)
    statuses: int = 0
    applied: int = 0
    placement_delay_ms: list[float] = field(default_factory=list)    # t_applied − t_place per applied target
    laser_changes: list[tuple[float, bool, str | None]] = field(default_factory=list)  # (s since start, on, reason)
    applied_after_expiry: int = 0
    applied_foreign: int = 0                                        # applied seq that was never sent as a valid target
    laser_on_while_commanded_off: int = 0
    silence_laser_off_ms: list[tuple[float, str | None]] = field(default_factory=list)  # last target → laser off

    def lines(self) -> list[str]:
        d = sorted(self.placement_delay_ms)
        delay = (f"median {d[len(d) // 2]:.2f} ms, max {d[-1]:.2f} ms" if d else "—")
        out = [
            "ControlNodeSim report",
            f"  targets sent:          {dict(self.sent)}",
            f"  GalvoStatus received:  {self.statuses}",
            f"  targets applied:       {self.applied} (t_applied − t_place: {delay})",
            f"  laser changes:         " + (", ".join(f"{t:.2f} s {'ON' if on else 'OFF'}"
                                                     + (f" ({r})" if r else "") for t, on, r in self.laser_changes) or "none"),
            f"  silence → laser off:   " + (", ".join(f"{x:.0f} ms ({r})" for x, r in self.silence_laser_off_ms) or "—")
            + " (limit 100 ms + 10 ms from the last target, F-VLT-10)",
            f"  VIOLATIONS: applied after expiry {self.applied_after_expiry}, applied invalid/foreign target "
            f"{self.applied_foreign}, laser on while commanded off {self.laser_on_while_commanded_off}",
        ]
        return out

    @property
    def ok(self) -> bool:
        return (self.applied_after_expiry == 0 and self.applied_foreign == 0
                and self.laser_on_while_commanded_off == 0 and self.statuses > 0)


class ControlNodeSim:
    """Lockstep participant (`next_time`/`step`) or real-time runner (`run`)."""

    def __init__(self, script: list[Step] | str | Path, link: Any, clock: Any, config: Config,
                 setup_revision: str, session_id: str | None = None, monitor: Any = None,
                 model: GalvoModel | None = None) -> None:
        """`model`: the galvo model for aim points in mm (default: the nominal reference installation)."""
        self.steps = script if isinstance(script, list) else load_script(script)
        self.link, self.clock, self.monitor = link, clock, monitor
        self.setup_revision = setup_revision
        self.session_id = session_id or secrets.token_hex(16)
        self._codec = MessageCodec()
        self._size: Vec3 = tuple(config.get("cube_size_mm"))                  # type: ignore[assignment]
        self.model = model or GalvoModel.nominal(self._size, config.get("galvo_mirror_spacing_mm"))
        self._mirror = TargetBuilder(config, self.session_id, setup_revision, clock)   # its mm → mirror maths
        self._mirror.model = self.model
        self._period = int(config.get("fusion_period_ms") * MS)
        self._lead = int(config.get("placement_lead_ms") * MS)
        self._t0: Ns = clock.now()
        self._next: Ns = self._t0
        self._ends = []
        t = self._t0
        for s in self.steps:
            t += s.duration_ns
            self._ends.append(t)
        self._seq = 0
        self.sent: list[Sent] = []
        self.statuses: list[tuple[Ns, GalvoStatus]] = []
        self.rejected: Counter[str] = Counter()
        self.aims: list[Vec3] = []                    # aim point in mm of every Target built (tests, report)

    @property
    def end_ns(self) -> Ns:
        return self._ends[-1] if self._ends else self._t0

    def next_time(self) -> Ns:
        return self._next

    def _step_at(self, now: Ns) -> tuple[int, Step, Ns] | None:
        start = self._t0
        for i, (s, end) in enumerate(zip(self.steps, self._ends)):
            if now < end:
                return i, s, now - start
            start = end
        return None

    def _target(self, s: Step, now: Ns, in_step_ns: int) -> Target:
        t_place = now + self._lead
        dt = (t_place - now) / 1e9
        vel = acc = (0.0, 0.0, 0.0)
        centre = tuple(c / 2 for c in self._size)
        pos, purpose, laser = s.pos or centre, Purpose[s.purpose] if s.purpose else Purpose.SCAN, s.laser
        if s.do == "idle":
            pos, purpose, laser = centre, Purpose.IDLE, False
        elif s.do == "grid":
            pts = _grid_points(s.plane, s.n, self._size)
            pos = pts[min(int(in_step_ns // (s.dwell_ms * MS)), len(pts) - 1)]
        elif s.do == "circle":
            w = s.speed_mm_s / s.radius
            a = w * (in_step_ns / 1e9 + dt)
            ca, sa = math.cos(a), math.sin(a)
            u = (s.center[0] if s.plane != "far_x" else s.center[1]) + s.radius * ca
            v = (s.center[1] if s.plane == "floor" else s.center[2]) + s.radius * sa
            pos = _plane_point(s.plane, u, v, self._size)
            du, dv = -s.radius * w * sa, s.radius * w * ca
            au, av = -s.radius * w * w * ca, -s.radius * w * w * sa
            vel = {"floor": (du, dv, 0.0), "far_x": (0.0, du, dv), "far_y": (du, 0.0, dv)}[s.plane]
            acc = {"floor": (au, av, 0.0), "far_x": (0.0, au, av), "far_y": (au, 0.0, av)}[s.plane]
            purpose = Purpose[s.purpose] if s.purpose else Purpose.TRACK
        if s.do == "point" and s.mirror is not None:
            cmd, rate, accel = s.mirror, (0.0, 0.0), (0.0, 0.0)
        else:
            cmd, rate, accel = self._mirror.mirror(tuple(map(float, pos)), vel, acc)
        self.aims.append(tuple(map(float, pos)))
        valid = t_place + self._period + GRANULARITY_NS
        if s.do == "expired":
            valid = now - 1                                               # already over when sent
        seq, self._seq = self._seq, (self._seq + 1) & 0xFFFFFFFF
        return Target(
            session_id=self.session_id, setup_revision="0" * 64 if s.do == "wrong_setup" else self.setup_revision,
            seq=seq, purpose=purpose, t_created_ns=self.clock.now(), t_source_ns=now, t_place_ns=t_place,
            t_valid_until_ns=valid, mirror=tuple(map(float, cmd)), mirror_rate=tuple(map(float, rate)),
            mirror_accel=tuple(map(float, accel)), arm_epoch=int(s.epoch), laser_on=bool(laser),
        )

    def step(self, now: Ns) -> None:
        res = self.link.drain(GalvoStatus, now)
        for reason, n in res.rejected.items():
            self.rejected[reason] += n
        for st in res.latest.values():
            self.statuses.append((now, st))
        cur = self._step_at(now)
        if cur is not None:
            i, s, in_step = cur
            if s.do == "malformed":
                addr = self.link._peers.get("target")                           # noqa: SLF001
                self.link._sock.sendto(b'{"type":"Target","broken":', addr)      # noqa: SLF001
                self.sent.append(Sent(now, None, i, s.do))
            elif s.do != "silence":
                t = self._target(s, now, in_step)
                self.link.send("target", t)
                self.sent.append(Sent(now, t, i, s.do))
                if self.monitor is not None:
                    self.monitor.push("Target", self._codec.encode(t))
        self._next = now + self._period

    def run(self, until: Ns | None = None, linger_ms: float = 300.0) -> Report:
        """Real time (ClockStatus) or simulated time (SimClock) until the script ends, plus `linger_ms`
        to collect the last GalvoStatus."""
        until = (self.end_ns if until is None else until) + int(linger_ms * MS)
        while self.clock.now() <= until:
            now = self.clock.now()
            if now >= self._next:
                self.step(now)
            if hasattr(self.clock, "advance"):
                self.clock.advance(max(1, self._next - self.clock.now()))
            else:
                time.sleep(max(0.0, (self._next - self.clock.now()) / 1e9))
        return self.report()

    def report(self) -> Report:
        r = Report()
        valid = {x.target.seq: x for x in self.sent if x.target is not None
                 and x.kind not in ("expired", "wrong_setup")}
        anyseq = {x.target.seq: x for x in self.sent if x.target is not None}
        for x in self.sent:
            r.sent[x.kind] += 1
        r.statuses = len(self.statuses)
        silences = self._silence_starts()
        seen_applied, expired_seqs, last_laser = set(), set(), None
        for t_rx, st in self.statuses:
            seq = st.applied_target_seq
            x = anyseq.get(seq) if seq is not None else None
            if seq is not None and seq not in seen_applied:
                seen_applied.add(seq)
                if x is None or seq not in valid:
                    r.applied_foreign += 1
                else:
                    r.applied += 1
                    r.placement_delay_ms.append((st.t_applied_ns - x.target.t_place_ns) / MS)
            if x is not None and seq in valid and st.t_applied_ns >= x.target.t_valid_until_ns:
                expired_seqs.add(seq)                              # still on the output after its expiry
            if st.laser_on != last_laser:
                r.laser_changes.append(((st.t_laser_change_ns - self._t0) / 1e9, st.laser_on, st.laser_off_reason))
                last_laser = st.laser_on
            if st.laser_on and st.applied_target_seq in anyseq and not anyseq[st.applied_target_seq].target.laser_on:
                r.laser_on_while_commanded_off += 1
        r.applied_after_expiry = len(expired_seqs)
        for t_sil in silences:
            off = [st for _, st in self.statuses if not st.laser_on and st.t_laser_change_ns >= t_sil]
            if off:
                first = min(off, key=lambda st: st.t_laser_change_ns)
                r.silence_laser_off_ms.append(((first.t_laser_change_ns - t_sil) / MS, first.laser_off_reason))
        return r

    def _silence_starts(self) -> list[Ns]:
        """Time of the last Target sent before each silence step (origin of the target-loss reaction)."""
        out, start = [], self._t0
        for s, end in zip(self.steps, self._ends):
            if s.do == "silence":
                before = [x.t_sent for x in self.sent if x.t_sent < start and x.target is not None]
                if before:
                    out.append(max(before))
            start = end
        return out


# ---- command line ------------------------------------------------------------------------------
def main(argv: list[str] | None = None) -> int:
    import argparse

    from common.sequence import SequenceTracker
    from common.setup_identity import SetupIdentity
    from common.udp_link import StateLink

    cfg_dir = Path(__file__).resolve().parents[1] / "config"
    ap = argparse.ArgumentParser(description="Control node simulator: scripted Targets to a galvo node")
    ap.add_argument("--script", default="basic", help=f"built-in ({', '.join(BUILTIN_SCRIPTS)}) or a JSON file")
    ap.add_argument("--local", action="store_true", help="run against the stand-in GalvoNodeSim (no hardware, SimClock)")
    ap.add_argument("--galvo", help="galvo node HOST:PORT (default: addresses.galvo and ports.target of the config)")
    ap.add_argument("--listen", help="HOST:PORT for GalvoStatus (default: addresses.control and ports.galvo_status)")
    ap.add_argument("--config", type=Path, default=cfg_dir / "config.toml")
    ap.add_argument("--marker-map", type=Path, default=cfg_dir / "marker_map_400mm.json")
    ap.add_argument("--profile", type=Path, default=cfg_dir / "camera_profile.json")
    ap.add_argument("--galvo-calibration", type=Path, default=Path("data") / "galvo_calibration.json",
                    help="stored galvo model for the aim points (default of the control node); missing → nominal")
    ap.add_argument("--monitor", action="store_true", help="mirror the Targets to the monitor (dashboard)")
    args = ap.parse_args(argv)

    cfg = Config.load(args.config, "control")
    setup = SetupIdentity(cfg, args.marker_map, args.profile)
    steps = load_script(args.script)
    model = None if args.local else setup.load_galvo_calibration(args.galvo_calibration)
    if not args.local:
        print(f"galvo model: {args.galvo_calibration if model is not None else 'nominal (no stored calibration)'}")
    if not cfg.get("laser_safety_shutdown"):
        print("laser_safety_shutdown = false in this configuration (debug): with --local the stand-in keeps "
              "the laser on and the applied target after its expiry, so 'applied after expiry' is expected "
              "and the safety script's reactions are not shown")

    if args.local:
        from common.sim_clock import SimClock
        from sim.galvo_node_sim import GalvoNodeSim
        from sim.lockstep import Lockstep, MemoryNetwork
        clock = SimClock(t0=1_795_432_800_000_000_000)
        net = MemoryNetwork()
        ctl = net.link(("control", 5030), {"target": ("galvo", 5020)})
        galvo = GalvoNodeSim(cfg, net.link(("galvo", 5020), {"galvo_status": ("control", 5030)}), clock, setup.revision)
        sim = ControlNodeSim(steps, ctl, clock, cfg, setup.revision)
        Lockstep(clock, [galvo, sim]).run(sim.end_ns + 300 * MS)
        report = sim.report()
        print("(local: stand-in GalvoNodeSim, simulated time)")
    else:
        from common.clock_status import ClockStatus
        addresses, ports = cfg.get("addresses"), cfg.get("ports")

        def hostport(text: str | None, host: str, port: int) -> tuple[str, int]:
            if not text:
                return host, port
            h, p = text.rsplit(":", 1)
            return h, int(p)
        galvo_addr = hostport(args.galvo, addresses["galvo"], ports["target"])
        listen = hostport(args.listen, "0.0.0.0", ports["galvo_status"])
        clock = ClockStatus()
        link = StateLink(listen, {"target": galvo_addr}, MessageCodec(), SequenceTracker())
        monitor = None
        if args.monitor:
            from common.monitor_link import MonitorLink
            monitor = MonitorLink(cfg, "control", clock, secrets.token_hex(16))
        sim = ControlNodeSim(steps, link, clock, cfg, setup.revision, monitor=monitor, model=model)
        print(f"ControlNodeSim: script '{args.script}', {len(steps)} steps, "
              f"{(sim.end_ns - sim._t0) / 1e9:.1f} s → galvo {galvo_addr[0]}:{galvo_addr[1]}, "  # noqa: SLF001
              f"GalvoStatus on {listen[0]}:{listen[1]}")
        try:
            report = sim.run()
        finally:
            link.close()
            if monitor is not None:
                monitor.close()
    for line in report.lines():
        print(line)
    if report.statuses == 0:
        print("  no GalvoStatus received: is the galvo node running, does it speak Target/GalvoStatus, "
              "and does it send to this address?")
    return 0 if report.ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
