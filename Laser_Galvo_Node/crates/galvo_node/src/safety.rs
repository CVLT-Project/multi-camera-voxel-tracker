use serde::{Deserialize, Serialize};

use crate::protocol::Target;

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub enum SafetyCause {
    KillSwitchPressed,
    InterlockOpen,
    StaleTarget,
    InvalidTarget,
    WatchdogExpired,
    CommandDenied,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum SafetyDecision {
    Allow,
    Block(SafetyCause),
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct SafetyState {
    pub kill_switch_pressed: bool,
    pub interlock_closed: bool,
    pub watchdog_active: bool,
}

impl SafetyState {
    pub fn nominal() -> Self {
        Self {
            kill_switch_pressed: false,
            interlock_closed: true,
            watchdog_active: false,
        }
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct TargetGuard {
    pub max_age_ns: u64,
}

impl Default for TargetGuard {
    fn default() -> Self {
        Self {
            max_age_ns: 200_000_000,
        }
    }
}

pub fn target_allowed(guard: &TargetGuard, age_ns: u64) -> SafetyDecision {
    if age_ns > guard.max_age_ns {
        SafetyDecision::Block(SafetyCause::StaleTarget)
    } else {
        SafetyDecision::Allow
    }
}

pub fn laser_allowed(state: &SafetyState, target: &Target) -> SafetyDecision {
    if state.kill_switch_pressed {
        return SafetyDecision::Block(SafetyCause::KillSwitchPressed);
    }
    if !state.interlock_closed {
        return SafetyDecision::Block(SafetyCause::InterlockOpen);
    }
    if state.watchdog_active {
        return SafetyDecision::Block(SafetyCause::WatchdogExpired);
    }
    if !target.x.is_finite() || !target.y.is_finite() {
        return SafetyDecision::Block(SafetyCause::InvalidTarget);
    }
    SafetyDecision::Allow
}

pub fn combined_guard(
    state: &SafetyState,
    target: &Target,
    guard: &TargetGuard,
    age_ns: u64,
) -> SafetyDecision {
    if state.kill_switch_pressed {
        return SafetyDecision::Block(SafetyCause::KillSwitchPressed);
    }
    let age = target_allowed(guard, age_ns);
    if let SafetyDecision::Block(reason) = age {
        return SafetyDecision::Block(reason);
    }
    laser_allowed(state, target)
}

#[cfg(test)]
mod tests {
    use super::*;

    fn target() -> Target {
        Target {
            x: 0.1,
            y: -0.2,
            laser: true,
            epoch: 17,
            sent_ns: 100_000_000,
        }
    }

    #[test]
    fn nominal_state_allows_a_finite_target() {
        assert_eq!(
            combined_guard(&SafetyState::nominal(), &target(), &TargetGuard::default(), 10_000_000),
            SafetyDecision::Allow
        );
    }

    #[test]
    fn kill_switch_has_priority_over_age() {
        let state = SafetyState {
            kill_switch_pressed: true,
            interlock_closed: true,
            watchdog_active: false,
        };
        assert_eq!(
            combined_guard(
                &state,
                &target(),
                &TargetGuard::default(),
                TargetGuard::default().max_age_ns + 1
            ),
            SafetyDecision::Block(SafetyCause::KillSwitchPressed)
        );
    }

    #[test]
    fn stale_target_is_blocked_before_laser_policy() {
        assert_eq!(
            combined_guard(
                &SafetyState::nominal(),
                &target(),
                &TargetGuard::default(),
                TargetGuard::default().max_age_ns + 1
            ),
            SafetyDecision::Block(SafetyCause::StaleTarget)
        );
    }

    #[test]
    fn invalid_target_is_blocked() {
        let mut bad = target();
        bad.x = f64::NAN;
        assert_eq!(
            combined_guard(&SafetyState::nominal(), &bad, &TargetGuard::default(), 10_000_000),
            SafetyDecision::Block(SafetyCause::InvalidTarget)
        );
    }
}
