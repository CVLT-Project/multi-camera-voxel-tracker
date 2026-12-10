use std::sync::atomic::{AtomicU64, Ordering};
use std::sync::{Arc, Mutex};

use laser_node::{Actuator, Setpoint as ActuatorSetpoint};

use crate::clock::Clock;
use crate::estop::KillSwitchInput;
use crate::model::{ClampedTarget, GalvoModel};
use crate::monitor::Monitor;
use crate::protocol::{DecisionCounts, GalvoStatus, Target};
use crate::safety::{
    combined_guard, laser_allowed, SafetyCause, SafetyDecision, SafetyState, TargetGuard,
};
use crate::NodeMode;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct NodeDecision {
    pub safety: SafetyDecision,
    pub applied: bool,
    pub clamped: bool,
    pub age_ns: u64,
}

pub struct GalvoNode {
    mode: NodeMode,
    clock: Arc<dyn Clock>,
    guard: TargetGuard,
    model: GalvoModel,
    state: Mutex<SafetyState>,
    last_reason: Mutex<Option<SafetyCause>>,
    last_target: Mutex<Option<Target>>,
    monitor: Mutex<Monitor>,
    sequence: AtomicU64,
    calibration_override: bool,
    actuator: Arc<dyn Actuator>,
    estop: Option<Arc<dyn KillSwitchInput>>,
}

impl GalvoNode {
    pub fn new(
        mode: NodeMode,
        actuator: Arc<dyn Actuator>,
        clock: Arc<dyn Clock>,
        guard: TargetGuard,
        state: SafetyState,
        calibration_override: bool,
    ) -> Self {
        Self::new_with_model(mode, actuator, clock, guard, GalvoModel::default(), state, calibration_override)
    }

    pub fn new_with_model(
        mode: NodeMode,
        actuator: Arc<dyn Actuator>,
        clock: Arc<dyn Clock>,
        guard: TargetGuard,
        model: GalvoModel,
        state: SafetyState,
        calibration_override: bool,
    ) -> Self {
        Self {
            mode,
            clock,
            guard,
            model,
            state: Mutex::new(state),
            last_reason: Mutex::new(None),
            last_target: Mutex::new(None),
            monitor: Mutex::new(Monitor::default()),
            sequence: AtomicU64::new(0),
            calibration_override,
            actuator,
            estop: None,
        }
    }

    pub fn mode(&self) -> NodeMode {
        self.mode
    }

    pub fn set_model(&mut self, model: GalvoModel) {
        self.model = model;
    }

    pub fn set_direct(&self, x: f64, y: f64, laser: f64) -> NodeDecision {
        let requested = Target {
            x,
            y,
            laser: laser.is_finite() && laser > 0.0,
            epoch: 0,
            sent_ns: self.clock.now_ns(),
        };

        if self.mode == NodeMode::System && !self.calibration_override {
            let safety = SafetyDecision::Block(SafetyCause::CommandDenied);
            self.finish(safety, false, false, 0);
            return NodeDecision {
                safety,
                applied: false,
                clamped: false,
                age_ns: 0,
            };
        }

        match self.model.apply(&requested) {
            Ok(ClampedTarget {
                target,
                was_clamped,
                ..
            }) => {
                let state = *self.state.lock().expect("safety state mutex poisoned");
                let safety = laser_allowed(&state, &target);
                let applied = self.apply_safety(&target, safety);
                self.finish(safety, applied, was_clamped, 0);
                NodeDecision {
                    safety,
                    applied,
                    clamped: was_clamped,
                    age_ns: 0,
                }
            }
            Err(_) => {
                let safety = SafetyDecision::Block(SafetyCause::InvalidTarget);
                let applied = self.apply_safety(&requested, safety);
                self.finish(safety, applied, false, 0);
                NodeDecision {
                    safety,
                    applied: false,
                    clamped: false,
                    age_ns: 0,
                }
            }
        }
    }

    pub fn apply_target(&self, target: &Target) -> NodeDecision {
        let age_ns = self.age_ns(target);
        match self.model.apply(target) {
            Ok(ClampedTarget {
                target: clamped_target,
                was_clamped,
                ..
            }) => {
                let state = *self.state.lock().expect("safety state mutex poisoned");
                let safety = combined_guard(&state, &clamped_target, &self.guard, age_ns);
                let applied = self.apply_safety(&clamped_target, safety);
                self.finish(safety, applied, was_clamped, age_ns);
                NodeDecision {
                    safety,
                    applied,
                    clamped: was_clamped,
                    age_ns,
                }
            }
            Err(_) => {
                let state = *self.state.lock().expect("safety state mutex poisoned");
                let safety = if state.kill_switch_pressed {
                    SafetyDecision::Block(SafetyCause::KillSwitchPressed)
                } else {
                    SafetyDecision::Block(SafetyCause::InvalidTarget)
                };
                let applied = self.apply_safety(target, safety);
                self.finish(safety, applied, false, age_ns);
                NodeDecision {
                    safety,
                    applied: false,
                    clamped: false,
                    age_ns,
                }
            }
        }
    }

    pub fn status(&self) -> GalvoStatus {
        let setpoint: ActuatorSetpoint = self.actuator.get();
        let state = *self.state.lock().expect("safety state mutex poisoned");
        let last_reason = *self.last_reason.lock().expect("last reason mutex poisoned");
        let last_target = *self.last_target.lock().expect("last target mutex poisoned");
        let monitor = *self.monitor.lock().expect("monitor mutex poisoned");
        let metrics = self.actuator.metrics();
        let sequence = self.sequence.fetch_add(1, Ordering::Relaxed) + 1;

        let mut status = GalvoStatus::nominal(
            self.clock.now_ns(),
            last_target.map_or(0, |target| target.epoch),
        );
        status.sequence = sequence;
        status.laser_on = setpoint.laser;
        status.clock_valid = self.clock.ptp_valid();
        status.clock_offset_ns = self.clock.ptp_offset_ns();
        status.kill_switch_pressed = state.kill_switch_pressed;
        status.underruns = metrics.underruns + monitor.underruns;
        status.short_writes = metrics.short_writes + monitor.short_writes;
        status.decisions = DecisionCounts {
            targets_total: monitor.targets_total,
            targets_applied: monitor.targets_applied,
            targets_blocked: monitor.targets_blocked,
            targets_clamped: monitor.targets_clamped,
            stale_rejects: monitor.stale_rejects,
            invalid_rejects: monitor.invalid_rejects,
            safety_blocks: monitor.safety_blocks,
        };

        if let Some(reason) = safety_block_reason(&state) {
            status.laser_off_reason = Some(reason);
        } else if !setpoint.laser {
            status.laser_off_reason = last_reason;
        }

        status
    }

    pub fn monitor(&self) -> Monitor {
        *self.monitor.lock().expect("monitor mutex poisoned")
    }

    pub fn update_safety_state(&self, state: SafetyState) {
        *self.state.lock().expect("safety state mutex poisoned") = state;
        if let Some(reason) = safety_block_reason(&state) {
            if self.actuator.get().laser {
                self.force_laser_off();
            }
            *self.last_reason.lock().expect("last reason mutex poisoned") = Some(reason);
        }
    }

    pub fn set_estop(&mut self, input: Arc<dyn KillSwitchInput>) {
        self.estop = Some(input);
    }

    pub fn poll_estop(&self) -> Result<Option<bool>, String> {
        let Some(input) = &self.estop else {
            return Ok(None);
        };
        let pressed = input.pressed()?;
        let state = *self.state.lock().expect("safety state mutex poisoned");
        self.update_safety_state(SafetyState {
            kill_switch_pressed: pressed,
            interlock_closed: state.interlock_closed,
            watchdog_active: state.watchdog_active,
        });
        Ok(Some(pressed))
    }

    pub fn park(&self) {
        *self.last_reason.lock().expect("last reason mutex poisoned") = None;
        self.actuator.park();
    }

    fn age_ns(&self, target: &Target) -> u64 {
        self.clock.now_ns().saturating_sub(target.sent_ns)
    }

    fn apply_safety(&self, target: &Target, safety: SafetyDecision) -> bool {
        if safety == SafetyDecision::Allow {
            self.actuator.set(
                target.x,
                target.y,
                if target.laser { 1.0 } else { 0.0 },
            );
            *self.last_target.lock().expect("last target mutex poisoned") = Some(*target);
            true
        } else {
            if self.actuator.get().laser {
                self.force_laser_off();
            }
            false
        }
    }

    fn force_laser_off(&self) {
        let current = self.actuator.get();
        self.actuator.set(current.x, current.y, 0.0);
    }

    fn finish(&self, safety: SafetyDecision, applied: bool, was_clamped: bool, _age_ns: u64) {
        let reason = match safety {
            SafetyDecision::Allow => None,
            SafetyDecision::Block(reason) => Some(reason),
        };
        *self.last_reason.lock().expect("last reason mutex poisoned") = reason;
        self.monitor
            .lock()
            .expect("monitor mutex poisoned")
            .record_decision(was_clamped, safety, applied);
    }
}

fn safety_block_reason(state: &SafetyState) -> Option<SafetyCause> {
    if state.kill_switch_pressed {
        Some(SafetyCause::KillSwitchPressed)
    } else if !state.interlock_closed {
        Some(SafetyCause::InterlockOpen)
    } else if state.watchdog_active {
        Some(SafetyCause::WatchdogExpired)
    } else {
        None
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::clock::SimClock;
    use crate::estop::SimKillSwitch;
    use crate::sim::SimActuator;

    fn node(mode: NodeMode, state: SafetyState, clock_offset_ns: u64) -> GalvoNode {
        let actuator: Arc<dyn Actuator> = Arc::new(SimActuator::new());
        let clock: Arc<dyn Clock> = Arc::new(SimClock::with_offset(clock_offset_ns));
        GalvoNode::new(
            mode,
            actuator,
            clock,
            TargetGuard::default(),
            state,
            false,
        )
    }

    #[test]
    fn bench_direct_set_is_allowed() {
        let node = node(NodeMode::Bench, SafetyState::nominal(), 0);
        let decision = node.set_direct(0.1, -0.2, 1.0);
        assert_eq!(decision.safety, SafetyDecision::Allow);
        assert!(decision.applied);
        assert!(!decision.clamped);
        assert!(node.status().laser_on);
    }

    #[test]
    fn system_direct_set_is_denied() {
        let node = node(NodeMode::System, SafetyState::nominal(), 0);
        let decision = node.set_direct(0.1, -0.2, 1.0);
        assert_eq!(decision.safety, SafetyDecision::Block(SafetyCause::CommandDenied));
        assert!(!decision.applied);
        assert!(!node.status().laser_on);
    }

    #[test]
    fn system_target_is_applied() {
        let clock_offset_ns = 100_000_000;
        let node = node(NodeMode::System, SafetyState::nominal(), clock_offset_ns);
        let target = Target {
            x: 0.25,
            y: -0.25,
            laser: true,
            epoch: 42,
            sent_ns: clock_offset_ns,
        };
        let decision = node.apply_target(&target);
        assert_eq!(decision.safety, SafetyDecision::Allow);
        assert!(decision.applied);
        assert!(!decision.clamped);
        assert!(node.status().laser_on);
    }

    #[test]
    fn system_stale_target_is_blocked_and_leaves_laser_off() {
        let node = node(NodeMode::System, SafetyState::nominal(), 10_000_000_000);
        let target = Target {
            x: 0.25,
            y: -0.25,
            laser: true,
            epoch: 42,
            sent_ns: 0,
        };
        let decision = node.apply_target(&target);
        assert_eq!(decision.safety, SafetyDecision::Block(SafetyCause::StaleTarget));
        assert!(!decision.applied);
        assert!(!node.status().laser_on);
    }

    #[test]
    fn out_of_cube_target_is_clamped_before_it_is_applied() {
        let clock_offset_ns = 100_000_000;
        let node = node(NodeMode::System, SafetyState::nominal(), clock_offset_ns);
        let target = Target {
            x: 4.0,
            y: -9.0,
            laser: true,
            epoch: 7,
            sent_ns: clock_offset_ns,
        };
        let decision = node.apply_target(&target);
        assert_eq!(decision.safety, SafetyDecision::Allow);
        assert!(decision.applied);
        assert!(decision.clamped);
        assert!(node.status().laser_on);
        assert_eq!(node.monitor().targets_clamped, 1);
    }

    #[test]
    fn invalid_target_is_blocked_and_counted() {
        let node = node(NodeMode::System, SafetyState::nominal(), 100_000_000);
        let target = Target {
            x: f64::NAN,
            y: 0.0,
            laser: true,
            epoch: 7,
            sent_ns: 100_000_000,
        };
        let decision = node.apply_target(&target);
        assert_eq!(decision.safety, SafetyDecision::Block(SafetyCause::InvalidTarget));
        assert!(!decision.applied);
        assert_eq!(node.monitor().invalid_rejects, 1);
        assert!(!node.status().laser_on);
    }

    #[test]
    fn poll_estop_updates_safety_and_blocks_target() {
        let mut node = node(NodeMode::System, SafetyState::nominal(), 100_000_000);
        let switch = Arc::new(SimKillSwitch::new());
        switch.press();
        node.set_estop(switch);

        let pressed = node.poll_estop().unwrap().expect("estop configured");
        assert!(pressed);

        let target = Target {
            x: 0.0,
            y: 0.0,
            laser: true,
            epoch: 7,
            sent_ns: 100_000_000,
        };
        let decision = node.apply_target(&target);
        assert_eq!(
            decision.safety,
            SafetyDecision::Block(SafetyCause::KillSwitchPressed)
        );
        assert!(!node.status().laser_on);
    }

    #[test]
    fn kill_switch_blocks_target_turns_laser_off_and_keeps_position() {
        let node = node(NodeMode::System, SafetyState::nominal(), 100_000_000);
        let target = Target {
            x: 0.5,
            y: -0.5,
            laser: true,
            epoch: 42,
            sent_ns: 100_000_000,
        };
        let applied = node.apply_target(&target);
        assert!(applied.applied);
        assert!(node.status().laser_on);

        node.update_safety_state(SafetyState {
            kill_switch_pressed: true,
            interlock_closed: true,
            watchdog_active: false,
        });
        let decision = node.apply_target(&target);
        assert_eq!(
            decision.safety,
            SafetyDecision::Block(SafetyCause::KillSwitchPressed)
        );
        let status = node.status();
        assert!(!status.laser_on);
        assert!(status.kill_switch_pressed);
        assert_eq!(status.laser_off_reason, Some(SafetyCause::KillSwitchPressed));
        assert_eq!((status.clock_valid, status.epoch), (false, 42));
    }
}
