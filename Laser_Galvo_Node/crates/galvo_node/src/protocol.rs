use serde::{Deserialize, Serialize};

use crate::safety::SafetyCause;

#[derive(Clone, Copy, Debug, PartialEq, Serialize, Deserialize)]
pub struct Target {
    pub x: f64,
    pub y: f64,
    pub laser: bool,
    pub epoch: u64,
    pub sent_ns: u64,
}

#[derive(Clone, Copy, Debug, Default, PartialEq, Serialize, Deserialize)]
pub struct DecisionCounts {
    pub targets_total: u64,
    pub targets_applied: u64,
    pub targets_blocked: u64,
    pub targets_clamped: u64,
    pub stale_rejects: u64,
    pub invalid_rejects: u64,
    pub safety_blocks: u64,
}

#[derive(Clone, Copy, Debug, PartialEq, Serialize, Deserialize)]
pub struct GalvoStatus {
    pub epoch: u64,
    pub sequence: u64,
    pub timestamp_ns: u64,
    pub clock_valid: bool,
    pub clock_offset_ns: i64,
    pub laser_on: bool,
    pub laser_off_reason: Option<SafetyCause>,
    pub kill_switch_pressed: bool,
    pub underruns: u64,
    pub short_writes: u64,
    pub decisions: DecisionCounts,
}

impl GalvoStatus {
    pub fn nominal(timestamp_ns: u64, epoch: u64) -> Self {
        Self {
            epoch,
            sequence: 0,
            timestamp_ns,
            clock_valid: false,
            clock_offset_ns: 0,
            laser_on: false,
            laser_off_reason: None,
            kill_switch_pressed: false,
            underruns: 0,
            short_writes: 0,
            decisions: DecisionCounts::default(),
        }
    }

    pub fn blocked(
        timestamp_ns: u64,
        epoch: u64,
        reason: SafetyCause,
        kill_switch_pressed: bool,
    ) -> Self {
        Self {
            epoch,
            sequence: 0,
            timestamp_ns,
            clock_valid: false,
            clock_offset_ns: 0,
            laser_on: false,
            laser_off_reason: Some(reason),
            kill_switch_pressed,
            underruns: 0,
            short_writes: 0,
            decisions: DecisionCounts::default(),
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn target_json_roundtrip() {
        let target = Target {
            x: 0.25,
            y: -0.25,
            laser: true,
            epoch: 42,
            sent_ns: 1_234_567_890,
        };
        let json = serde_json::to_string(&target).unwrap();
        let parsed: Target = serde_json::from_str(&json).unwrap();
        assert_eq!(parsed, target);
    }

    #[test]
    fn status_json_roundtrip() {
        let status = GalvoStatus::blocked(
            123,
            17,
            SafetyCause::KillSwitchPressed,
            true,
        );
        let json = serde_json::to_string(&status).unwrap();
        let parsed: GalvoStatus = serde_json::from_str(&json).unwrap();
        assert_eq!(parsed, status);
    }

    #[test]
    fn blocked_status_reports_the_blocking_reason() {
        let status = GalvoStatus::blocked(
            123,
            17,
            SafetyCause::KillSwitchPressed,
            true,
        );
        assert_eq!(status.epoch, 17);
        assert_eq!(status.laser_off_reason, Some(SafetyCause::KillSwitchPressed));
        assert!(status.kill_switch_pressed);
        assert!(!status.laser_on);
    }
}
