use std::sync::atomic::{AtomicU64, Ordering};
use std::sync::mpsc::{channel, Sender};
use std::sync::Arc;
use std::thread;

use crate::{
    alsa_loop, apply_numbers, estimate_delay_ns, find_dac, laser_clock, pack, setpoint_raw,
    ActuatorCounters, LaserDelay, LaserLine, LaserMsg, Timing,
};

#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Setpoint {
    pub x: f64,
    pub y: f64,
    pub laser: bool,
}

#[derive(Clone, Debug)]
pub struct ActuatorConfig {
    pub device: Option<String>,
    pub gpio: u8,
    pub timing: Timing,
    pub laser_delay_us: Option<f64>,
}

impl Default for ActuatorConfig {
    fn default() -> Self {
        Self {
            device: None,
            gpio: crate::LASER_GPIO,
            timing: Timing {
                rate: crate::RATE,
                period: crate::PERIOD,
                periods: crate::PERIODS,
                block: crate::BLOCK,
                ramp: true,
                rt: Some(crate::RT_PRIO),
                explicit_ring: false,
            },
            laser_delay_us: None,
        }
    }
}

#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub struct ActuatorMetrics {
    pub underruns: u64,
    pub short_writes: u64,
    pub heartbeats: u64,
}

pub trait Actuator: Send + Sync {
    fn set(&self, x: f64, y: f64, laser: f64) -> Setpoint;
    fn get(&self) -> Setpoint;
    fn laser_delay_us(&self) -> f64;
    fn set_laser_delay_us(&self, us: f64) -> f64;
    fn park(&self);

    fn metrics(&self) -> ActuatorMetrics {
        ActuatorMetrics::default()
    }
}

pub struct GalvoActuator {
    device: String,
    gpio: u8,
    timing: Timing,
    setpoint: Arc<AtomicU64>,
    delay: Arc<LaserDelay>,
    tx: Sender<LaserMsg>,
    counters: ActuatorCounters,
}

impl GalvoActuator {
    pub fn start(cfg: ActuatorConfig) -> Result<Self, String> {
        let device = match cfg.device.clone() {
            Some(device) => device,
            None => find_dac().ok_or_else(|| {
                "no usable DAC card; set ActuatorConfig::device to a named ALSA card".to_string()
            })?,
        };
        let timing = cfg.timing;
        let estimate = estimate_delay_ns(timing.rate, timing.period, timing.periods);
        let delay = Arc::new(LaserDelay::new(cfg.laser_delay_us, estimate));
        let setpoint = Arc::new(AtomicU64::new(pack(0, 0, 0)));
        let line = LaserLine::open(cfg.gpio)?;
        let (tx, rx) = channel::<LaserMsg>();

        thread::spawn(move || laser_clock(line, rx, timing.rt));

        let counters = ActuatorCounters::new();
        let alsa_device = device.clone();
        let alsa_setpoint = Arc::clone(&setpoint);
        let alsa_delay = Arc::clone(&delay);
        let alsa_counters = counters.clone();
        thread::spawn(move || {
            alsa_loop(
                &alsa_device,
                timing,
                alsa_setpoint,
                &alsa_delay,
                alsa_counters,
            )
        });

        Ok(Self {
            device,
            gpio: cfg.gpio,
            timing,
            setpoint,
            delay,
            tx,
            counters,
        })
    }

    pub fn device(&self) -> String {
        self.device.clone()
    }

    pub fn gpio(&self) -> u8 {
        self.gpio
    }

    pub fn timing(&self) -> Timing {
        self.timing
    }
}

impl Actuator for GalvoActuator {
    fn set(&self, x: f64, y: f64, laser: f64) -> Setpoint {
        apply_numbers(x, y, laser, &self.setpoint, &self.tx, &self.delay);
        self.get()
    }

    fn get(&self) -> Setpoint {
        let (x, y, p) = setpoint_raw(&self.setpoint);
        Setpoint {
            x: x as f64 / 32767.0,
            y: y as f64 / 32767.0,
            laser: p > 0,
        }
    }

    fn laser_delay_us(&self) -> f64 {
        self.delay.us()
    }

    fn set_laser_delay_us(&self, us: f64) -> f64 {
        self.delay.set_us(us)
    }

    fn park(&self) {
        let _ = self.tx.send(LaserMsg::Park);
    }

    fn metrics(&self) -> ActuatorMetrics {
        ActuatorMetrics {
            underruns: self.counters.underruns.load(Ordering::Relaxed),
            short_writes: self.counters.short_writes.load(Ordering::Relaxed),
            heartbeats: 0,
        }
    }
}

impl Drop for GalvoActuator {
    fn drop(&mut self) {
        let _ = self.tx.send(LaserMsg::Park);
    }
}
