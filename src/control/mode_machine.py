"""Operating modes, safety faults, the latch and the laser decision (ModeMachine) — full rule set.

20-concept.v8.md §11 ModeMachine and *State machine*; F-VLT-8/11/13/20/21/25/26/28/30/31/33/35/41/42.
Replaces the interim S1 rule set (D-32) with the same `step(Facts) -> Decision` (D-48 … D-51).

Modes and transitions (no others, F-VLT-41):
- START → CALIBRATING_GALVO / READY: setup valid, ≥ 2 cameras present (calibrated, synced), galvo
  status fresh and synced, kill switch released; READY with a valid galvo calibration, else the scan.
- CALIBRATING_GALVO → READY on a passed scan; a failed scan (or F-VLT-42 expiry) starts the next
  attempt once the galvo reports the laser off; after `galvo_scan_max_attempts` consecutive failures
  → SAFE, and no further scan until the control node restarts (F-VLT-13).
- READY → ARMING_CHECK: no fault, ≥ 2 cameras see the ball for `auto_rearm_holdoff_ms` (F-VLT-35).
- ARMING_CHECK → TRACKING on a passed check; failed (no model included) → CALIBRATING_GALVO with
  attempts left, else SAFE (F-VLT-31).
- TRACKING: normal / degraded; laser off while < 2 cameras see the ball, SAFE after
  `ball_loss_grace_ms` (F-VLT-11).
- any mode but START → SAFE on a safety fault (F-VLT-21); SAFE → READY when the faults are gone and
  the safe state is not latched; an alarm, or `safety_fault_latch_count` faults within
  `safety_fault_latch_window_s`, latch it; the latch clears when the kill switch is pressed and released.

Dry runs (F-VLT-33: "a full run produces tracking data", the laser stays off): no spot can be
measured, so the scan is skipped (START → READY without a calibration) and the arming check passes
at once, logged as skipped; the laser is never allowed (D-51).

Debug option `laser_safety_shutdown = false` (user, 2026-12-16): once the laser has been allowed it
stays allowed in every mode, also after a safety fault, ball loss or in SAFE (idle targets keep it on).
Modes, faults, events and the latch are unchanged. The kill switch and `dry_run` still switch it off,
and so does the laser-off wait before a new scan attempt (otherwise the scan could never restart).

`arm_epoch` + 1 on every entry into a laser mode (each scan attempt, check, tracking), so the galvo
node, which blocks the epoch of a fault and the first epoch of a new control session, accepts the
laser again only after a new arming (D-49). `request` tells the node what to start or abort.
"""

from __future__ import annotations

from collections import deque
from enum import Enum
from typing import Any, NamedTuple

from common.config import Config
from common.messages import GalvoStatus, Purpose
from common.types import MonoNs, Ns
from control.validity_gate import CamStatus

# Laser-off reasons of the galvo node that are safety faults when they appear (F-VLT-15/21, D-50)
GALVO_FAULT_REASONS = frozenset({"timeout", "link_error", "non_finite", "clamped_invalid", "safe"})


class Mode(Enum):
    START = "START"
    CALIBRATING_GALVO = "CALIBRATING_GALVO"
    READY = "READY"
    ARMING_CHECK = "ARMING_CHECK"
    TRACKING = "TRACKING"
    SAFE = "SAFE"


class Facts(NamedTuple):
    t: Ns
    mono: MonoNs
    setup_valid: bool
    cams: dict[int, CamStatus]
    ball_state: bool                      # a predicted ball state for this slot exists
    galvo: GalvoStatus | None = None      # None: no fresh status (never seen, or older than the limit)
    kill_pressed: bool = False
    galvo_cal_valid: bool = False
    galvo_new_session: bool = False
    effect: Any = None                    # control.effect_supervisor.Effect
    scan: Any = None                      # control.galvo_calibration.ScanOutcome of this slot
    check: Any = None


class Decision(NamedTuple):
    mode: Mode
    degraded: bool
    latched: bool
    laser_allowed: bool
    purpose: Purpose
    epoch: int
    reason: str | None                    # why the laser is not allowed / not armed (F-VLT-40)


class ModeMachine:
    def __init__(self, config: Config, log: Any = None) -> None:
        self._log = log
        self._grace_ns = int(config.get("ball_loss_grace_ms") * 1e6)
        self._holdoff_ns = int(config.get("auto_rearm_holdoff_ms") * 1e6)
        self._max_attempts = int(config.get("galvo_scan_max_attempts"))
        self._latch_count = int(config.get("safety_fault_latch_count"))
        self._latch_window_ns = int(config.get("safety_fault_latch_window_s") * 1e9)
        self._laser_disabled = config.get("dry_run") == "laser_disabled"
        self._dry = config.get("dry_run") != "none"
        self._safety_shutdown = bool(config.get("laser_safety_shutdown"))
        self._laser_hold = False                  # debug: the laser stays on once allowed
        self.mode = Mode.START
        self.epoch = 0
        self.latched = False
        self.latch: dict[str, str] | None = None  # §11.1 status `latch`: cause and shared-clock time
        self._t: Ns = 0
        self.scan_failures = 0                    # consecutive failed scans (F-VLT-13)
        self.request: str | None = None           # start_scan / start_check / abort, for this step
        self.safe_reason: str | None = None
        self._seeing_since: MonoNs | None = None
        self._lost_since: MonoNs | None = None
        self._faults: deque[MonoNs] = deque()
        self._kill_seen_latched = False
        self._galvo_session_seen = False
        self._last_off_reason: str | None = None
        self._relaunch = False                    # next scan attempt waits for the laser to be off
        self._t_first: Ns | None = None
        self.events: list[dict[str, Any]] = []
        # The conditions of the last step, exactly as step() evaluated them (diagnostics only, read by
        # ControlNode.readiness(); nothing here acts on them).
        self.checks: dict[str, Any] = {}

    @property
    def max_attempts(self) -> int:
        return self._max_attempts

    @property
    def dry(self) -> bool:
        return self._dry

    # -- events -------------------------------------------------------------------------------
    def _event(self, name: str, reason: str | None = None, **details: Any) -> None:
        ev = {"name": name, "reason": reason, "details": details}
        self.events.append(ev)
        if self._log is not None:
            self._log.event(name, reason=reason, **details)

    def _go(self, mode: Mode, reason: str | None) -> None:
        if mode is self.mode:
            return
        self._event("mode_change", reason, **{"from": self.mode.value, "to": mode.value})
        if mode is Mode.SAFE:
            self.safe_reason = reason
            self._event("safe", reason)
        if self.mode is Mode.TRACKING:
            self._event("disarmed", reason)
        if self.mode in (Mode.CALIBRATING_GALVO, Mode.ARMING_CHECK):
            self.request = "abort"
        self.mode = mode

    def _new_epoch(self) -> None:
        self.epoch = (self.epoch + 1) & 0xFFFFFFFF

    def _start_scan(self) -> None:
        self._new_epoch()
        self._relaunch = False
        self.request = "start_scan"
        self._event("scan_start", None, attempt=self.scan_failures + 1, arm_epoch=self.epoch)

    # -- faults -------------------------------------------------------------------------------
    def _fault(self, f: Facts, present: int, seeing: int, kill: bool) -> tuple[str | None, bool]:
        """(reason, alarm) of a safety fault in this slot (F-VLT-21), None when there is none."""
        if kill:
            return "kill_switch", False
        if f.galvo_new_session and self._galvo_session_seen:
            return "galvo_restart", False
        if f.galvo is None:
            return "galvo_status_lost", False
        if not f.galvo.synced:
            return "galvo_unsynced", False
        e = f.effect
        if e is not None and e.alarm is not None:
            return e.alarm, True
        if e is not None and e.watchdog_expired and self.mode is Mode.TRACKING:
            return "no_measurable_spot", True                        # F-VLT-42 while tracking
        if not f.setup_valid:
            return "setup_invalid", False
        if present < 2:
            return "cameras_absent", False
        off = f.galvo.laser_off_reason
        if off in GALVO_FAULT_REASONS and off != self._last_off_reason:
            return "galvo_" + off, False
        if self.mode is Mode.TRACKING and self._lost_since is not None and f.mono - self._lost_since > self._grace_ns:
            return "ball_lost", False
        return None, False

    def _record_fault(self, mono: MonoNs, reason: str, alarm: bool) -> None:
        self._faults.append(mono)
        while self._faults and mono - self._faults[0] > self._latch_window_ns:
            self._faults.popleft()
        self._event("safety_fault", reason, alarm=alarm)
        if not self.latched and (alarm or len(self._faults) >= self._latch_count):
            self.latched, self._kill_seen_latched = True, False
            self.latch = {"cause": reason, "t_ns": str(self._t)}
            self._event("latched", reason, faults_in_window=len(self._faults))

    # -- step ---------------------------------------------------------------------------------
    def step(self, f: Facts) -> Decision:
        self.events, self.request, self._t = [], None, f.t
        present = sum(s in (CamStatus.PRESENT_NO_BALL, CamStatus.PRESENT_BALL) for s in f.cams.values())
        seeing = sum(s is CamStatus.PRESENT_BALL for s in f.cams.values())
        kill = f.kill_pressed or (f.galvo is not None and f.galvo.kill_switch_pressed)
        if seeing < 2:
            self._seeing_since = None
        elif self._seeing_since is None:
            self._seeing_since = f.mono
        if self.mode is Mode.TRACKING and seeing < 2:
            self._lost_since = self._lost_since if self._lost_since is not None else f.mono
        else:
            self._lost_since = None
        if self.latched:                                             # pressed and released clears it
            if kill:
                self._kill_seen_latched = True
            elif self._kill_seen_latched:
                self.latched, self.latch = False, None
                self._event("latch_cleared", "kill_switch_cycled")

        if self._t_first is None:
            self._t_first = f.t
        galvo_ok = f.galvo is not None and f.galvo.synced
        prerequisites = f.setup_valid and present >= 2 and galvo_ok and not kill
        # the galvo node blocks the epoch of our session's first target: leave START only once it has
        # applied one of ours (epoch 0), so the first laser epoch is a new one (D-49)
        galvo_knows_us = galvo_ok and f.galvo.applied_target_seq is not None and f.galvo.t_applied_ns >= self._t_first

        faulted = False
        if self.mode not in (Mode.START, Mode.SAFE):
            reason, alarm = self._fault(f, present, seeing, kill)
            faulted = reason is not None
            if reason is not None:
                if reason == "kill_switch":
                    self._event("kill_switch", "pressed")
                self._record_fault(f.mono, reason, alarm)
                self._go(Mode.SAFE, reason)
        elif self.mode is Mode.SAFE and f.effect is not None and f.effect.alarm is not None and not self.latched:
            self._record_fault(f.mono, f.effect.alarm, True)         # an alarm in SAFE still latches

        if faulted:
            pass                                                      # SAFE for at least this slot
        elif self.mode is Mode.START:
            if prerequisites and galvo_knows_us:
                if f.galvo_cal_valid or self._dry:
                    self._go(Mode.READY, None)
                elif self.scan_failures < self._max_attempts:
                    self._go(Mode.CALIBRATING_GALVO, "no_galvo_calibration")
                    self._start_scan()
        elif self.mode is Mode.CALIBRATING_GALVO:
            self._step_scan(f)
        elif self.mode is Mode.READY:
            if f.setup_valid and seeing >= 2 and f.mono - self._seeing_since >= self._holdoff_ns:
                self._go(Mode.ARMING_CHECK, None)
                self._new_epoch()
                self.request = "start_check"
                self._event("check_start", None, arm_epoch=self.epoch)
        elif self.mode is Mode.ARMING_CHECK:
            self._step_check(f)
        elif self.mode is Mode.SAFE:
            exhausted = self.scan_failures >= self._max_attempts
            if prerequisites and not self.latched and not exhausted:
                self._go(Mode.READY, None)

        if f.galvo is not None:
            self._last_off_reason = f.galvo.laser_off_reason
        if f.galvo_new_session:
            self._galvo_session_seen = True
        self.checks = {
            "setup_valid": f.setup_valid, "present": present, "seeing": seeing,
            "seeing_ms": None if self._seeing_since is None else (f.mono - self._seeing_since) / 1e6,
            "holdoff_ms": self._holdoff_ns / 1e6,
            "galvo_fresh": f.galvo is not None, "galvo_synced": galvo_ok, "kill": kill,
            "galvo_knows_us": galvo_knows_us, "galvo_cal_valid": f.galvo_cal_valid,
            "scan_failures": self.scan_failures, "relaunch": self._relaunch,
        }
        return self._decision(f, seeing, kill)

    def _failed(self, what: str, reason: str | None) -> None:
        if what == "scan":
            self.scan_failures += 1
        self._event(what + "_failed", reason, attempts=self.scan_failures)
        if self.scan_failures >= self._max_attempts:
            self._event("diagnostic", "galvo_scan_exhausted", attempts=self.scan_failures)
            self._go(Mode.SAFE, "galvo_scan_exhausted")
            return
        self._go(Mode.CALIBRATING_GALVO, reason)
        self.request = "abort"
        self._relaunch = True                                         # laser off first (F-VLT-13)

    def _step_scan(self, f: Facts) -> None:
        if self._relaunch:
            if f.galvo is not None and not f.galvo.laser_on:
                self._start_scan()
            return
        expired = f.effect is not None and f.effect.watchdog_expired
        if f.scan is not None and f.scan.ok:
            self.scan_failures = 0
            self._event("scan_ok", None, residual_mm=round(float(f.scan.residual_mm), 3))
            self._go(Mode.READY, None)
        elif f.scan is not None or expired:
            self._failed("scan", f.scan.reason if f.scan is not None else "no_measurable_spot")

    def _step_check(self, f: Facts) -> None:
        expired = f.effect is not None and f.effect.watchdog_expired
        if self._dry:
            self._event("check_skipped", "dry_run")
        if self._dry or (f.check is not None and f.check.ok):
            self._go(Mode.TRACKING, None)
            self._new_epoch()
            self._lost_since = None
            err = None if f.check is None or f.check.residual_mm is None else round(float(f.check.residual_mm), 3)
            self._event("armed", None, arm_epoch=self.epoch, check_error_mm=err)
        elif f.check is not None or expired:
            self._failed("check", f.check.reason if f.check is not None else "no_measurable_spot")

    def _decision(self, f: Facts, seeing: int, kill: bool) -> Decision:
        m = self.mode
        tracking = m is Mode.TRACKING
        degraded = tracking and seeing == 2
        if m is Mode.CALIBRATING_GALVO:
            laser, purpose = not self._relaunch, Purpose.SCAN
        elif m is Mode.ARMING_CHECK:
            laser, purpose = not self._dry, Purpose.CHECK
        elif tracking:
            laser, purpose = seeing >= 2 and f.ball_state, Purpose.TRACK
        else:
            laser, purpose = False, Purpose.IDLE
        laser = laser and not self._dry
        if not self._safety_shutdown:                                 # debug: no automatic switch-off
            if kill or self._dry:
                self._laser_hold = False
            elif laser:
                self._laser_hold = True
            elif self._laser_hold and not self._relaunch:
                laser = True
        reason: str | None = None
        if m is Mode.START:
            reason = "kill_switch" if kill else "start"
        elif m is Mode.READY:
            reason = "waiting_for_ball" if seeing < 2 else "arming"
        elif m is Mode.SAFE:
            reason = "latched" if self.latched else "kill_switch" if kill else self.safe_reason or "safe"
        elif not laser:
            reason = ("dry_run_laser" if self._laser_disabled else "dry_run_galvo" if self._dry else "scan_restart" if self._relaunch else
                      "ball_not_seen" if seeing < 2 else "no_ball_state")
        return Decision(m, degraded, self.latched, laser, purpose, self.epoch, reason)
