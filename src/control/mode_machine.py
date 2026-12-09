"""Operating modes and the laser decision (ModeMachine) — **interim S1 rule set** (D-32).

20-concept.v6.md §11 ModeMachine and *State machine*, F-VLT-8/11/30/33/35/41.

Same interface as §11 (`step(Facts) -> Decision`), reduced until S4/S5:
- START → READY: setup valid and ≥ 2 cameras present.
- READY → TRACKING (arm_epoch + 1): ≥ 2 cameras see the ball for 2 s, kill switch released.
  No galvo scan and no arming check yet (S4: CALIBRATING_GALVO, ARMING_CHECK).
- TRACKING: normal with 3, degraded with exactly 2 cameras seeing the ball; laser off while
  fewer than 2 see it, SAFE after `ball_loss_grace_ms`; SAFE at once with < 2 cameras present.
- kill switch pressed (GalvoStatus) → SAFE; SAFE → READY when the cause is gone (no safety
  latch yet, S5). `dry_run = laser_disabled` never requests the laser (F-VLT-33).
"""

from __future__ import annotations

from enum import Enum
from typing import Any, NamedTuple

from common.config import Config
from common.messages import GalvoStatus, Purpose
from common.types import MonoNs, Ns
from control.validity_gate import CamStatus

ARMING_SEE_NS = 2_000_000_000          # State machine: ≥ 2 cameras see the ball for 2 s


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
    galvo: GalvoStatus | None = None
    kill_pressed: bool = False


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
        self._laser_disabled = config.get("dry_run") == "laser_disabled"
        self.mode = Mode.START
        self.epoch = 0
        self._seeing_since: MonoNs | None = None
        self._lost_since: MonoNs | None = None
        self.events: list[dict[str, Any]] = []      # emitted this step; the node logs and pushes them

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
            self._event("safe", reason)
        if self.mode is Mode.TRACKING and mode is not Mode.TRACKING:
            self._event("disarmed", reason)
        self.mode = mode

    def step(self, f: Facts) -> Decision:
        self.events = []
        present = sum(s in (CamStatus.PRESENT_NO_BALL, CamStatus.PRESENT_BALL) for s in f.cams.values())
        seeing = sum(s is CamStatus.PRESENT_BALL for s in f.cams.values())
        kill = f.kill_pressed or (f.galvo is not None and f.galvo.kill_switch_pressed)
        if seeing < 2:
            self._seeing_since = None
        elif self._seeing_since is None:
            self._seeing_since = f.mono

        reason: str | None = None
        if kill and self.mode is not Mode.SAFE and self.mode is not Mode.START:
            self._event("kill_switch", "pressed")
            self._go(Mode.SAFE, "kill_switch")
        elif self.mode is Mode.START:
            if f.setup_valid and present >= 2:
                self._go(Mode.READY, None)
        elif self.mode is Mode.READY:
            if f.setup_valid and seeing >= 2 and f.mono - self._seeing_since >= ARMING_SEE_NS:
                self.epoch = (self.epoch + 1) & 0xFFFFFFFF
                self._lost_since = None
                self._go(Mode.TRACKING, None)
                self._event("armed", None, arm_epoch=self.epoch)
        elif self.mode is Mode.TRACKING:
            if not f.setup_valid:
                self._go(Mode.SAFE, "setup_invalid")
            elif present < 2:
                self._go(Mode.SAFE, "cameras_absent")
            elif seeing < 2:
                if self._lost_since is None:
                    self._lost_since = f.mono
                if f.mono - self._lost_since > self._grace_ns:
                    self._go(Mode.SAFE, "ball_lost")
            else:
                self._lost_since = None
        elif self.mode is Mode.SAFE:
            if not kill and f.setup_valid and present >= 2:
                self._go(Mode.READY, None)

        tracking = self.mode is Mode.TRACKING
        degraded = tracking and seeing == 2
        laser = tracking and seeing >= 2 and f.ball_state and not self._laser_disabled
        if self.mode is Mode.START:
            reason = "start"
        elif self.mode is Mode.READY:
            reason = "waiting_for_ball" if seeing < 2 else "arming"
        elif self.mode is Mode.SAFE:
            reason = "kill_switch" if kill else "safe"
        elif not laser:
            reason = ("dry_run_laser" if self._laser_disabled else
                      "ball_not_seen" if seeing < 2 else "no_ball_state")
        return Decision(self.mode, degraded, False, laser,
                        Purpose.TRACK if tracking else Purpose.IDLE, self.epoch, reason)
