use std::sync::Mutex;

use rppal::gpio::{Gpio, InputPin, Level};

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum EstopPolarity {
    ReleasedLow,
    ReleasedHigh,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct EstopConfig {
    pub gpio: u8,
    pub polarity: EstopPolarity,
}

impl Default for EstopConfig {
    fn default() -> Self {
        Self {
            gpio: 17,
            polarity: EstopPolarity::ReleasedLow,
        }
    }
}

pub trait KillSwitchInput: Send + Sync {
    fn pressed(&self) -> Result<bool, String>;
}

fn pressed_from_level(level: Level, polarity: EstopPolarity) -> bool {
    matches!(
        (level, polarity),
        (Level::High, EstopPolarity::ReleasedLow) | (Level::Low, EstopPolarity::ReleasedHigh)
    )
}

pub struct SimKillSwitch {
    pressed: Mutex<bool>,
}

impl SimKillSwitch {
    pub fn new() -> Self {
        Self {
            pressed: Mutex::new(false),
        }
    }

    pub fn press(&self) {
        *self.pressed.lock().expect("sim kill switch mutex poisoned") = true;
    }

    pub fn release(&self) {
        *self.pressed.lock().expect("sim kill switch mutex poisoned") = false;
    }
}

impl Default for SimKillSwitch {
    fn default() -> Self {
        Self::new()
    }
}

impl KillSwitchInput for SimKillSwitch {
    fn pressed(&self) -> Result<bool, String> {
        Ok(*self.pressed.lock().expect("sim kill switch mutex poisoned"))
    }
}

pub struct HwKillSwitchInput {
    pin: Mutex<InputPin>,
    polarity: EstopPolarity,
}

impl HwKillSwitchInput {
    pub fn new(cfg: EstopConfig) -> Result<Self, String> {
        let gpio = Gpio::new().map_err(|e| {
            format!(
                "GPIO: cannot open /dev/gpiomem for the emergency stop input (is the user in group gpio?) {e}"
            )
        })?;
        let pin = gpio
            .get(cfg.gpio)
            .map_err(|e| format!("GPIO: emergency stop input pin {} not available: {e}", cfg.gpio))?;
        Ok(Self {
            pin: Mutex::new(pin.into_input_pullup()),
            polarity: cfg.polarity,
        })
    }
}

impl KillSwitchInput for HwKillSwitchInput {
    fn pressed(&self) -> Result<bool, String> {
        let level = self
            .pin
            .lock()
            .expect("emergency stop input mutex poisoned")
            .read();
        Ok(pressed_from_level(level, self.polarity))
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn released_low_reads_pressed_on_high() {
        assert!(pressed_from_level(Level::High, EstopPolarity::ReleasedLow));
        assert!(!pressed_from_level(Level::Low, EstopPolarity::ReleasedLow));
    }

    #[test]
    fn sim_kill_switch_can_be_pressed_and_released() {
        let switch = SimKillSwitch::new();
        assert!(!switch.pressed().unwrap());
        switch.press();
        assert!(switch.pressed().unwrap());
        switch.release();
        assert!(!switch.pressed().unwrap());
    }
}
