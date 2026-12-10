use std::sync::Mutex;

use laser_node::{Actuator, ActuatorMetrics, Setpoint, MAX_LASER_DELAY_US};

#[derive(Clone, Copy, Debug, PartialEq)]
pub struct SimState {
    pub x: f64,
    pub y: f64,
    pub laser: bool,
    pub laser_delay_us: f64,
    pub parked: bool,
    pub underruns: u64,
    pub short_writes: u64,
}

impl Default for SimState {
    fn default() -> Self {
        Self {
            x: 0.0,
            y: 0.0,
            laser: false,
            laser_delay_us: 333.333,
            parked: false,
            underruns: 0,
            short_writes: 0,
        }
    }
}

pub struct SimActuator {
    state: Mutex<SimState>,
}

impl SimActuator {
    pub fn new() -> Self {
        Self {
            state: Mutex::new(SimState::default()),
        }
    }

    pub fn state(&self) -> SimState {
        *self.state.lock().expect("sim actuator mutex poisoned")
    }
}

impl Default for SimActuator {
    fn default() -> Self {
        Self::new()
    }
}

impl Actuator for SimActuator {
    fn set(&self, x: f64, y: f64, laser: f64) -> Setpoint {
        let mut state = self.state.lock().expect("sim actuator mutex poisoned");
        if x.is_finite() {
            state.x = x.clamp(-1.0, 1.0);
        } else {
            state.laser = false;
        }
        if y.is_finite() {
            state.y = y.clamp(-1.0, 1.0);
        } else {
            state.laser = false;
        }
        state.laser = laser.is_finite() && laser > 0.0;
        state.parked = false;
        Setpoint {
            x: state.x,
            y: state.y,
            laser: state.laser,
        }
    }

    fn get(&self) -> Setpoint {
        let state = self.state.lock().expect("sim actuator mutex poisoned");
        Setpoint {
            x: state.x,
            y: state.y,
            laser: state.laser,
        }
    }

    fn laser_delay_us(&self) -> f64 {
        self.state
            .lock()
            .expect("sim actuator mutex poisoned")
            .laser_delay_us
    }

    fn set_laser_delay_us(&self, us: f64) -> f64 {
        let mut state = self.state.lock().expect("sim actuator mutex poisoned");
        state.laser_delay_us = us.clamp(0.0, MAX_LASER_DELAY_US);
        state.laser_delay_us
    }

    fn park(&self) {
        let mut state = self.state.lock().expect("sim actuator mutex poisoned");
        state.laser = false;
        state.parked = true;
    }

    fn metrics(&self) -> ActuatorMetrics {
        let state = self.state.lock().expect("sim actuator mutex poisoned");
        ActuatorMetrics {
            underruns: state.underruns,
            short_writes: state.short_writes,
            heartbeats: 0,
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn sim_actuator_clamps_positions_and_reports_laser() {
        let actuator = SimActuator::new();
        let sp = actuator.set(4.0, -9.0, 0.25);
        assert_eq!((sp.x, sp.y, sp.laser), (1.0, -1.0, true));
        assert_eq!(actuator.get().x, 1.0);
    }

    #[test]
    fn sim_actuator_park_turns_laser_off() {
        let actuator = SimActuator::new();
        actuator.set(0.0, 0.0, 1.0);
        actuator.park();
        assert!(!actuator.get().laser);
        assert!(actuator.state().parked);
    }
}
