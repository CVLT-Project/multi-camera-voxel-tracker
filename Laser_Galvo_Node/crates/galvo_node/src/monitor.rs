use crate::safety::SafetyCause;
use crate::safety::SafetyDecision;

#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub struct Monitor {
    pub targets_total: u64,
    pub targets_applied: u64,
    pub targets_blocked: u64,
    pub targets_clamped: u64,
    pub stale_rejects: u64,
    pub invalid_rejects: u64,
    pub safety_blocks: u64,
    pub underruns: u64,
    pub short_writes: u64,
}

impl Monitor {
    pub fn record_decision(&mut self, was_clamped: bool, safety: SafetyDecision, applied: bool) {
        self.targets_total += 1;

        if applied {
            self.targets_applied += 1;
            if was_clamped {
                self.targets_clamped += 1;
            }
            return;
        }

        self.targets_blocked += 1;
        match safety {
            SafetyDecision::Allow => {}
            SafetyDecision::Block(SafetyCause::StaleTarget) => self.stale_rejects += 1,
            SafetyDecision::Block(SafetyCause::InvalidTarget) => self.invalid_rejects += 1,
            SafetyDecision::Block(_) => self.safety_blocks += 1,
        }
    }

    pub fn record_underrun(&mut self) {
        self.underruns += 1;
    }

    pub fn record_short_write(&mut self) {
        self.short_writes += 1;
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::safety::SafetyCause;

    #[test]
    fn monitor_counts_applied_clamped_targets() {
        let mut monitor = Monitor::default();
        monitor.record_decision(true, SafetyDecision::Allow, true);
        assert_eq!(monitor.targets_total, 1);
        assert_eq!(monitor.targets_applied, 1);
        assert_eq!(monitor.targets_clamped, 1);
    }

    #[test]
    fn monitor_counts_stale_and_safety_rejects() {
        let mut monitor = Monitor::default();
        monitor.record_decision(false, SafetyDecision::Block(SafetyCause::StaleTarget), false);
        monitor.record_decision(false, SafetyDecision::Block(SafetyCause::KillSwitchPressed), false);
        assert_eq!(monitor.stale_rejects, 1);
        assert_eq!(monitor.safety_blocks, 1);
    }
}
