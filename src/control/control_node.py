"""Control node main: one fusion slot per period (ControlNode).

20-concept.v7.md §11 ControlNode, F-VLT-3/4/5/6/8/11/22/23/28, NF-VLT-10/33, ADR-VLT-009; D-31.

Each slot, in this order: drain links → ValidityGate → Triangulator → Predictor → EffectSupervisor
→ ModeMachine → TargetBuilder → send Target → monitoring (non-blocking). A Target is sent every slot
in every mode (an idle one when the laser is not allowed), so the galvo timeout tells "control alive"
from "control dead". The EffectSupervisor's alarms and watchdog are logged and reported; ModeMachine
acts on them from a later block. RunScorer scores runs after the Target is sent. GalvoCalibration,
ChainStats and SessionRecorder join in later blocks; the ModeMachine is the interim S1 rule set (D-32).

Run on the node: `python3 -m control.control_node` (PTP grandmaster, RT priority, core 3).
Hardware-free demo of S1: `python3 -m control.control_node --sim` (the camera team's CameraNodeSim
for one camera and the stand-in GalvoNodeSim on loopback UDP, one SimClock paced in real time).
With one camera the node receives frames but stays in START: tracking needs two cameras, and
CameraNodeSim can not yet run several on one clock (camera team).
"""

from __future__ import annotations

from collections import Counter
from typing import Any, NamedTuple

from common.camera_model import CameraModel
from common.config import Config
from common.galvo_model import GalvoModel
from common.geometry import CubeGeometry
from common.messages import CameraCalibration, GalvoStatus, MessageCodec, Observation, Purpose, Target
from common.node_health import NodeHealth
from common.types import Ns
from common.udp_link import StateLink
from control.chain_stats import ChainStats
from control.effect_supervisor import Effect, EffectSupervisor
from control.galvo_calibration import GalvoCalibration, ScanOutcome
from control.mode_machine import Decision, Facts, Mode, ModeMachine
from control.predictor import Kinematic, Predictor
from control.run_scorer import RunResult, RunScorer
from control.target_builder import TargetBuilder
from control.triangulator import Fix, Triangulator
from control.validity_gate import GateResult, ValidityGate

HEALTH_PERIOD_NS = 1_000_000_000
GALVO_STATUS_MAX_AGE_NS = 100_000_000      # two status periods (F-VLT-25: ≤ 50 ms); older → status lost (D-50)
_CONFIGURATION = {"none": "normal", "laser_disabled": "dry_run_laser", "galvo_disabled": "dry_run_galvo"}


class ControlLinks(NamedTuple):
    observation: StateLink        # binds ports.observation (camera → control)
    calibration: StateLink        # binds ports.calibration; shares the SequenceTracker of `observation` (D-2)
    galvo: StateLink              # binds ports.galvo_status, peer "target" = galvo node's ports.target


class SlotResult(NamedTuple):
    slot: int
    t_slot: Ns
    gate: GateResult
    fix: Fix | None
    prediction: Kinematic | None
    decision: Decision
    target: Target
    effect: Effect | None = None


def _vec(v) -> list[float]:
    return [round(float(c), 3) for c in v]


def decision_record(d: Decision) -> dict[str, Any]:
    return {"mode": d.mode.value, "degraded": d.degraded, "latched": d.latched, "laser_allowed": d.laser_allowed,
            "purpose": d.purpose.value, "epoch": d.epoch, "reason": d.reason}


class ControlNode:
    def __init__(self, config: Config, setup: Any, clock: Any, links: ControlLinks, log: Any, monitor: Any,
                 session_id: str, health: NodeHealth | None = None, galvo_calibration_path: Any = None,
                 galvo_model: GalvoModel | None = None, recorder: Any = None) -> None:
        """`galvo_calibration_path`: the stored galvo model (loaded at start, written after a passed
        scan); `galvo_model`: a model given directly (simulations), used when no file is given."""
        self.config = config
        self.setup_revision: str = setup.revision
        self.clock = clock
        self.links = links
        self.log = log
        self.monitor = monitor
        self.session_id = session_id
        self.health = health
        self._codec = MessageCodec()
        cube = CubeGeometry(config.get("cube_size_mm"))
        self.gate = ValidityGate(config, self.setup_revision)
        self.triangulator = Triangulator({}, cube, config.get("plausibility_px"))
        self.setup = setup
        self._cal_path = galvo_calibration_path
        self.galvo_model: GalvoModel | None = galvo_model
        self._load_galvo_calibration()
        self.effect = EffectSupervisor(config, self.triangulator.cameras, self.galvo_model, cube, clock)
        self.calibration = GalvoCalibration(config, cube, self.galvo_model)
        self._scan_dwell_ms = int(config.get("fusion_period_ms")) + 2
        self.chain = ChainStats()
        self._rx: dict[int, tuple[int, Ns]] = {}           # camera → (frame_seq, drain time) of its newest
        self.recorder = recorder                              # SessionRecorder or None (F-VLT-32)
        self._recorded_header = False
        self._drained: tuple = ()
        self._alarm: str | None = None
        self.runs = RunScorer(config)
        self._run_id = 0
        self._watchdog_reported = False
        self.predictor = Predictor(config.get("ball_loss_grace_ms"))
        self.modes = ModeMachine(config, log)
        self.builder = TargetBuilder(config, session_id, self.setup_revision, clock)
        self.builder.model = self.galvo_model
        self._horizon_ns = int(config.get("prediction_horizon_max_ms") * 1e6)
        self._measuring = bool(config.get("aiming_measurement"))                # v11, ADR-VLT-029
        self._configuration = "aiming_measurement" if self._measuring else _CONFIGURATION[config.get("dry_run")]
        self._aim_persist_ms = float(config.get("aiming_error_persist_ms"))
        self._aim_reported = False
        self._recording = bool(config.get("record_session"))
        self._safety_shutdown = bool(config.get("laser_safety_shutdown"))       # debug option (2026-12-16)
        self._t_source: Ns | None = None
        self._epoch_seen = 0
        self._slot_seq = 0
        self._last_health_mono: int | None = None
        self.galvo_status: GalvoStatus | None = None
        self._galvo_rx_mono: int | None = None
        self._galvo_new_session = False
        self.rejected: Counter[str] = Counter()
        self.counts: Counter[str] = Counter()
        self.last: SlotResult | None = None
        if not self._safety_shutdown:
            self._event("laser_safety_shutdown_off", "debug configuration",
                        {"note": "no automatic laser switch-off; kill switch and dry_run still act"})

    # ---- inputs -------------------------------------------------------------------------
    def _drain(self, now: Ns) -> tuple[list[dict], list[dict]]:
        received, discarded = [], []
        obs_res = self.links.observation.drain(Observation, now)
        cal_res = self.links.calibration.drain(CameraCalibration, now)
        gal_res = self.links.galvo.drain(GalvoStatus, now)
        self._drained = (obs_res, cal_res, gal_res)
        for res in (obs_res, cal_res, gal_res):
            self.rejected.update(res.rejected)
        for reason, n in obs_res.rejected.items():
            discarded.append({"camera_id": None, "seq": None, "reason": reason, "count": n})
        for obs in obs_res.latest.values():
            self.gate.offer(obs)
            self._rx[obs.camera_id] = (obs.frame_seq, now)
            self.counts["observation_in"] += 1
            received.append({"camera_id": obs.camera_id, "session_id": obs.session_id,
                             "seq": obs.frame_seq, "t_rx_ns": str(now)})
        for cal in cal_res.latest.values():
            known = self.gate.calibrations.get(cal.camera_id)
            if known == cal:
                continue
            if self.gate.accept_calibration(cal):
                if known is None or known.calibration_id != cal.calibration_id:
                    self.triangulator.set_camera(cal.camera_id, CameraModel(cal))
            else:
                self.rejected["calibration_refused"] += 1
        self._galvo_new_session = "galvo" in gal_res.new_sessions
        status = gal_res.latest.get("galvo")
        if status is not None:
            self.galvo_status = status
            self.effect.laser_state(status)
            self.chain.applied(status)
            self._galvo_rx_mono = self.clock.mono()
        return received, discarded

    # ---- one fusion slot ----------------------------------------------------------------
    def step(self, slot: int, t_slot: Ns) -> None:
        t_start, mono_start = self.clock.now(), self.clock.mono()
        received, discarded = self._drain(t_start)
        if self.recorder is not None:
            self._record_inputs(slot, t_slot, t_start, mono_start)
        gate = self.gate.evaluate(t_slot)
        for cid, reason in gate.excluded.items():
            if reason != "no_data" and cid in self.gate.latest():
                o = self.gate.latest()[cid]
                discarded.append({"camera_id": cid, "seq": o.frame_seq, "reason": reason})

        fix = self.triangulator.fuse(gate.usable, self.predictor.velocity())
        if fix is not None:
            self.predictor.update(fix)
            self._t_source = min(gate.usable[c].t_exposure_ns for c in fix.cameras)
        effect = self.effect.evaluate(gate.usable, fix, self.modes.mode, searching=self.calibration.searching())
        self._effect_events(effect)
        _, outcome = self.calibration.step(t_slot, effect.spot, effect.spot_cameras, effect.t_spot,
                                           None if fix is None else fix.position, self.effect.laser_on)
        if outcome is not None and outcome.check_offsets_mm:                    # arming check (v11)
            self.counts["check_point_offset"] += 1
            self._event("check_point_offset", outcome.reason,
                        {"ok": outcome.ok, "offsets_mm": [None if o is None else round(o, 2)
                                                          for o in outcome.check_offsets_mm]})
        t_place = self.builder.place_time(t_slot)
        k = self.predictor.predict(t_place)
        ball_state = (k is not None and self._t_source is not None
                      and t_place - self._t_source < self._horizon_ns)

        scanning = self.modes.mode is Mode.CALIBRATING_GALVO
        decision = self.modes.step(Facts(
            t=t_slot, mono=self.clock.mono(), setup_valid=True, cams=gate.status, ball_state=ball_state,
            galvo=self._fresh_galvo(), galvo_cal_valid=self.galvo_model is not None,
            galvo_new_session=self._galvo_new_session, effect=effect,
            scan=outcome if scanning else None, check=None if scanning else outcome))
        self._calibration_request(t_slot, outcome if scanning else None, None if fix is None else fix.position)
        if decision.epoch != self._epoch_seen:            # new arming: start the filter afresh (§11 Predictor)
            self._epoch_seen = decision.epoch
            self.predictor.reset()
            if fix is not None:
                self.predictor.update(fix)
            k, ball_state = None, False

        target: Target | None = None
        cmd = self.calibration.command
        if decision.purpose in (Purpose.SCAN, Purpose.CHECK) and cmd is not None:
            target = self.builder.static(cmd, t_slot, decision.purpose, decision.laser_allowed, decision.epoch,
                                         self._scan_dwell_ms)
        elif decision.purpose is Purpose.TRACK and ball_state:
            target = self.builder.track(k, t_slot, self._t_source, decision.laser_allowed, decision.epoch)
        if target is None:
            target = self.builder.idle(t_slot, decision.epoch,
                                       laser=decision.laser_allowed and not self._safety_shutdown)
        if self.links.galvo.send("target", target):
            self.counts["target_out"] += 1
        if fix is not None:
            used = {c: gate.usable[c] for c in fix.cameras}
            rx = {c: self._rx[c][1] for c, o in used.items() if self._rx.get(c, (None,))[0] == o.frame_seq}
            self.chain.add(used, rx, t_start, target)
        self._score(t_slot, k if ball_state else None, effect, decision)
        self.last = SlotResult(slot, t_slot, gate, fix, k if ball_state else None, decision, target, effect)
        if self.recorder is not None:
            self._record_outputs(t_slot, mono_start, decision, target, effect)
        self._push(t_slot, t_start, received, discarded, gate, fix, k if ball_state else None, decision, target)

    # ---- session recording (F-VLT-32) -----------------------------------------------------
    def _record_inputs(self, slot: int, t_slot: Ns, t_start: Ns, mono: int) -> None:
        """Everything the slot consumes: clock, the three drain results, their messages (D-56)."""
        rec = self.recorder
        if not self._recorded_header:
            self._recorded_header = True
            rec.record("session", t_start, {"session_id": self.session_id, "setup_revision": self.setup_revision},
                       mono)
            rec.record("galvo_model", t_start, None if self.galvo_model is None else self.galvo_model.to_dict(), mono)
        sync = self.clock.sync()
        obs_res, cal_res, gal_res = self._drained
        rec.record("slot", t_slot, {
            "slot": slot, "t_start": t_start, "mono": mono, "synced": sync.synced, "offset_ns": sync.offset_ns,
            "status_age_ns": getattr(sync, "status_age_ns", 0),
            "rejected": [dict(r.rejected) for r in self._drained],
            "new_sessions": [list(r.new_sessions) for r in self._drained]}, mono)
        for kind, res in (("observation", obs_res), ("calibration", cal_res), ("galvo_status", gal_res)):
            for sender, msg in res.latest.items():
                rec.record(kind, t_start, msg, mono)

    def _record_outputs(self, t_slot: Ns, mono: int, decision: Decision, target: Target, effect: Effect) -> None:
        rec = self.recorder
        rec.record("target", t_slot, target, mono)
        rec.record("decision", t_slot, decision_record(decision), mono)
        rec.record("effect", t_slot, {"spot": effect.spot, "aiming_error_mm": effect.aiming_error_mm,
                                      "hit": effect.hit, "alarm": effect.alarm,
                                      "watchdog_expired": effect.watchdog_expired}, mono)
        for ev in self.modes.events:
            rec.record("event", t_slot, ev, mono)

    # ---- galvo calibration (F-VLT-13/31, v8) ---------------------------------------------
    def _load_galvo_calibration(self) -> None:
        if self._cal_path is None:
            return
        from common.setup_identity import SetupError
        try:
            self.galvo_model = self.setup.load_galvo_calibration(self._cal_path)
        except SetupError as exc:
            self.galvo_model = None
            self._event("diagnostic", "galvo_calibration_invalid", {"file": exc.file, "detail": exc.reason})

    def _use_model(self, model: GalvoModel | None) -> None:
        self.galvo_model = model
        self.builder.model = model
        self.effect.galvo = model
        self.calibration.current = model

    def _calibration_request(self, t_slot: Ns, scan: ScanOutcome | None, ball: Any) -> None:
        """Acts on a passed scan (store, swap) and on ModeMachine's request of this slot."""
        if scan is not None and scan.ok and scan.model is not None:
            self._use_model(scan.model)
            if self._cal_path is not None:
                cal_id = self.setup.store(self._cal_path, scan.model, points=len(self.calibration.points),
                                          residual_mm=scan.residual_mm, created_ns=t_slot)
                self._event("galvo_calibration_stored", None, {"calibration_id": cal_id})
        req = self.modes.request
        if req == "abort":
            self.calibration.abort()
        elif req == "start_scan":
            self.calibration.start_scan(t_slot)
        elif req == "start_check":
            self.calibration.start_check(t_slot, ball)

    def _fresh_galvo(self) -> GalvoStatus | None:
        if self.galvo_status is None or self._galvo_rx_mono is None:
            return None
        return self.galvo_status if self.clock.mono() - self._galvo_rx_mono <= GALVO_STATUS_MAX_AGE_NS else None

    def _effect_events(self, effect: Effect) -> None:
        """Alarms and the watchdog expiry are logged and pushed once each (F-VLT-29); acting on them is
        ModeMachine's (next block)."""
        if effect.alarm is not None and effect.alarm != self._alarm:
            self.counts["alarm_" + effect.alarm] += 1
            self._event("alarm", effect.alarm, {})
        self._alarm = effect.alarm
        if effect.watchdog_expired and not self._watchdog_reported:
            self.counts["effect_watchdog_expired"] += 1
            self._event("effect_watchdog_expired", "no measurable spot for 500 ms",
                        {"origin_ns": str(self.effect.watchdog_origin_ns)})
        self._watchdog_reported = effect.watchdog_expired
        # v11, ADR-VLT-029: in aiming measurement, T6 is logged once per episode instead of raised
        exceeded = (self._measuring and effect.aim_exceeded_ms is not None
                    and effect.aim_exceeded_ms >= self._aim_persist_ms)
        if exceeded and not self._aim_reported:
            self.counts["aiming_error_exceeded"] += 1
            self._event("aiming_error_exceeded", "T6 in aiming measurement",
                        {"aiming_error_mm": None if effect.aiming_error_mm is None else round(effect.aiming_error_mm, 2),
                         "duration_ms": round(effect.aim_exceeded_ms, 1)})
        if effect.aim_exceeded_ms is None:
            self._aim_reported = False
        elif exceeded:
            self._aim_reported = True

    def _score(self, t_slot: Ns, k: Kinematic | None, effect: Effect, decision: Decision) -> None:
        """RunScorer per slot (F-VLT-7): run_start / run_end events and the run_result (ADR-VLT-006)."""
        res = self.runs.update(t_slot, k, effect.hit, self.effect.laser_on, decision.mode is Mode.SAFE)
        if self.runs.started:
            self._run_id = (self._run_id + 1) & 0xFFFFFFFF
            self.counts["run_start"] += 1
            self.chain.start_run()
            self._event("run_start", "release", {"run_id": self._run_id, "t_ns": str(t_slot)})
        if res is not None:
            self.last_run_chain = self.chain.snapshot("run")          # F-VLT-39: per run (laptop view: S7-2)
            self.counts["run_" + res.outcome] += 1
            self._event("run_end", res.outcome, {"run_id": self._run_id, "t_ns": str(t_slot)})
            self.monitor.push("run_result", self._run_payload(res))

    def _run_payload(self, res: RunResult) -> dict[str, Any]:
        return {"run_id": self._run_id, "t_start_ns": str(res.t_start), "t_end_ns": str(res.t_end),
                "duration_s": round(res.duration_s, 3), "hit_s": round(res.hit_s, 3), "gap_s": round(res.gap_s, 3),
                "hit_rate": round(res.hit_rate, 4), "outcome": res.outcome}

    def _event(self, name: str, reason: str, details: dict) -> None:
        if self.log is not None:
            self.log.event(name, reason=reason, **details)
        self.monitor.push("event", {"name": name, "t_mono_ns": str(self.clock.mono()), "reason": reason,
                                    "details": details})

    # ---- monitoring (never blocks; MonitorLink drops and counts) --------------------------
    def _push(self, t_slot, t_start, received, discarded, gate, fix, k, decision, target) -> None:
        m = self.monitor
        try:
            m.push("Target", self._codec.encode(target))
        except ValueError:
            pass
        for ev in self.modes.events:
            m.push("event", {"name": ev["name"], "t_mono_ns": str(self.clock.mono()), "reason": ev["reason"],
                             "details": ev["details"]})
        m.push("slot", {
            "slot_seq": self._slot_seq, "t_slot_ns": str(t_slot),
            "t_start_ns": str(t_start), "t_end_ns": str(self.clock.now()),
            "received": received, "discarded": discarded,
            "used": [{"camera_id": c, "seq": gate.usable[c].frame_seq} for c in sorted(fix.cameras)] if fix else [],
            "ball": None if fix is None else {
                "pos_mm": _vec(fix.position), "vel_mm_s": _vec(self.predictor.velocity()),
                "acc_mm_s2": _vec(k.a) if k is not None else [0.0, 0.0, 0.0],
                "residual_px": round(fix.residual_px, 3)},
            "prediction": None if k is None else {
                "t_place_ns": str(target.t_place_ns), "aim_mm": _vec(k.p),
                "horizon_ms": round((target.t_place_ns - target.t_source_ns) / 1e6, 3)},
            "spot_mm": None if self.last is None or self.last.effect is None or self.last.effect.spot is None
            else _vec(self.last.effect.spot),
            "mode": decision.mode.value, "laser_request": target.laser_on,
            "target_seq": target.seq, "overrun": False,
        })
        self._slot_seq = (self._slot_seq + 1) & 0xFFFFFFFF
        m.push("status", self.status(decision, gate, target))
        mono = self.clock.mono()
        if self.health is not None and (self._last_health_mono is None
                                        or mono - self._last_health_mono >= HEALTH_PERIOD_NS):
            self._last_health_mono = mono
            self.health.rejected = dict(self.rejected)
            m.push("health", self.health.sample())

    def status(self, decision: Decision, gate: GateResult, target: Target) -> dict[str, Any]:
        sync = self.clock.sync()
        g = self.galvo_status
        cams = {}
        for cid, st in gate.status.items():
            if cid in gate.usable:
                cams[str(cid)] = {"state": "usable", "status": st.value, "reason": None}
            else:
                reason = gate.excluded.get(cid)
                cams[str(cid)] = {"state": "absent" if reason in (None, "no_data", "too_old") else "excluded",
                                  "status": st.value, "reason": reason}
        return {
            "mode": decision.mode.value, "degraded": decision.degraded, "configuration": self._configuration,
            "recording": self._recording, "armed": decision.mode is Mode.TRACKING, "arm_epoch": decision.epoch,
            "laser_request": target.laser_on, "not_armed_reason": decision.reason,
            "laser_safety_shutdown": self._safety_shutdown,
            "latch": self.modes.latch, "camera_status": cams,
            "scan_attempts_failed": self.modes.scan_failures,
            "aiming_error_mm": None if self.last is None or self.last.effect is None
            or self.last.effect.aiming_error_mm is None else round(self.last.effect.aiming_error_mm, 2),
            "hit_rate_run": None if self.runs.hit_rate() is None else round(self.runs.hit_rate(), 4),
            "hit_rate_last_run": None if self.runs.last_result is None else round(self.runs.last_result.hit_rate, 4),
            "galvo": None if g is None else {
                "laser_on": g.laser_on, "laser_off_reason": g.laser_off_reason,
                "age_ms": round((self.clock.mono() - self._galvo_rx_mono) / 1e6, 1)},
            "synced": sync.synced, "clock_offset_ns": str(sync.offset_ns),
        }

    def run(self) -> None:
        from common.rt_loop import RtLoop
        period = int(self.config.get("fusion_period_ms") * 1e6)
        loop = RtLoop(self.clock, period, 0, priority=80, cpu=3, trace_pin=getattr(self, "trace_pin", None))
        self.loop_stats = loop.stats
        loop.run(self.step)


# ---- command line ------------------------------------------------------------------------------
def main(argv: list[str] | None = None) -> int:
    import argparse
    import secrets
    from pathlib import Path

    from common.event_log import EventLog
    from common.monitor_link import MonitorLink
    from common.sequence import SequenceTracker
    from common.setup_identity import SetupError, SetupIdentity

    cfg_dir = Path(__file__).resolve().parents[1] / "config"
    ap = argparse.ArgumentParser(description="VLT control node")
    ap.add_argument("--config", type=Path, default=cfg_dir / "config.toml")
    ap.add_argument("--marker-map", type=Path, default=cfg_dir / "marker_map_400mm.json")
    ap.add_argument("--profile", type=Path, default=cfg_dir / "camera_profile.json")
    ap.add_argument("--log-dir", type=Path, default=Path("logs"))
    ap.add_argument("--galvo-calibration", type=Path, default=Path("data") / "galvo_calibration.json",
                    help="stored galvo model: loaded at start, written after a passed scan (v8)")
    ap.add_argument("--sim", action="store_true",
                    help="S1 world on one PC: CameraNodeSim (one camera) + stand-in GalvoNodeSim, SimClock")
    ap.add_argument("--seconds", type=float, default=60.0, help="--sim: length of the run")
    ap.add_argument("--fast", action="store_true", help="--sim: do not pace the SimClock in real time")
    args = ap.parse_args(argv)

    from common.config import ConfigError
    try:
        cfg = Config.load(args.config, "control")
        setup = SetupIdentity(cfg, args.marker_map, args.profile)
    except (ConfigError, SetupError, OSError) as exc:
        print(f"control: setup_invalid: {exc}")
        return 2

    if args.sim:
        from sim.lockstep import Lockstep
        from sim.s1_world import build_world
        world = build_world(cfg, setup, transport="udp", monitor=True, log_dir=args.log_dir)
        try:
            Lockstep(world.clock, world.participants(), realtime=not args.fast).run(
                world.clock.now() + int(args.seconds * 1e9))
        except KeyboardInterrupt:
            pass
        finally:
            world.close()
        n, last = world.control.counts, world.control.last
        print(f"control: {n['target_out']} targets sent, {n['observation_in']} observations in, "
              f"mode {world.control.modes.mode.value}, rejected {dict(world.control.rejected)}")
        if last is not None:
            cams = ", ".join(f"camera{c} {st.value}" for c, st in sorted(last.gate.status.items()))
            print(f"control: {cams}; galvo applied {len(world.galvo.applied)} targets")
            print("control: one simulated camera — tracking needs two; CameraNodeSim can not yet run "
                  "several cameras on one clock (camera team)")
        return 0

    from common.clock_status import ClockStatus
    from common.trace_pin import TracePin
    clock = ClockStatus(sync_limit_ns=int(cfg.get("clock_sync_limit_ms") * 1e6),
                        status_max_age_ns=int(cfg.get("sync_status_max_age_ms") * 1e6))
    clock.start()
    addresses, ports = cfg.get("addresses"), cfg.get("ports")
    me = addresses["control"]
    codec, seq = MessageCodec(), SequenceTracker()
    links = ControlLinks(
        observation=StateLink((me, ports["observation"]), {}, codec, seq),
        calibration=StateLink((me, ports["calibration"]), {}, codec, seq),
        galvo=StateLink((me, ports["galvo_status"]), {"target": (addresses["galvo"], ports["target"])},
                        codec, SequenceTracker()),
    )
    session_id = secrets.token_hex(16)
    log = EventLog(args.log_dir / "control.jsonl", clock, max_mb=cfg.get("log_max_mb"))
    monitor = MonitorLink(cfg, "control", clock, session_id)
    recorder = None
    if cfg.record_session:
        from control.session_recorder import SessionRecorder
        recorder = SessionRecorder(args.log_dir / f"session-{session_id}.vltr")
    node = ControlNode(cfg, setup, clock, links, log, monitor, session_id, NodeHealth(clock, setup.revision),
                       galvo_calibration_path=args.galvo_calibration, recorder=recorder)
    node.trace_pin = TracePin(cfg.get("trace_pin"), clock=clock) if cfg.get("trace_pin") is not None else None
    try:
        node.run()
    except KeyboardInterrupt:
        return 0
    finally:
        if recorder is not None:
            recorder.close()
        monitor.close()
        log.close()
        clock.stop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
