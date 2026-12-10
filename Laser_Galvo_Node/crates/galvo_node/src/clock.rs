use std::path::PathBuf;
use std::sync::Mutex;
use std::time::{Duration, Instant, SystemTime, UNIX_EPOCH};

use serde::Deserialize;

pub trait Clock: Send + Sync {
    fn now_ns(&self) -> u64;

    fn ptp_valid(&self) -> bool {
        false
    }

    fn ptp_offset_ns(&self) -> i64 {
        0
    }
}

#[derive(Clone)]
pub struct SimClock {
    start: Instant,
    offset_ns: u64,
}

impl SimClock {
    pub fn new() -> Self {
        Self {
            start: Instant::now(),
            offset_ns: 0,
        }
    }

    pub fn with_offset(offset_ns: u64) -> Self {
        Self {
            start: Instant::now(),
            offset_ns,
        }
    }
}

impl Default for SimClock {
    fn default() -> Self {
        Self::new()
    }
}

impl Clock for SimClock {
    fn now_ns(&self) -> u64 {
        self.start.elapsed().as_nanos() as u64 + self.offset_ns
    }
}

#[derive(Clone)]
pub struct SystemClock;

impl Clock for SystemClock {
    fn now_ns(&self) -> u64 {
        epoch_ns()
    }
}

#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub struct PtpReading {
    pub valid: bool,
    pub offset_ns: i64,
}

#[derive(Deserialize)]
struct PtpReadingFile {
    valid: bool,
    offset_ns: i64,
}

pub fn read_ptp_json(bytes: &[u8]) -> PtpReading {
    serde_json::from_slice::<PtpReadingFile>(bytes)
        .map(|file| PtpReading {
            valid: file.valid,
            offset_ns: file.offset_ns,
        })
        .unwrap_or_default()
}

pub struct PtpFileClock {
    path: PathBuf,
    cache: Mutex<Option<(Instant, PtpReading)>>,
}

impl PtpFileClock {
    pub fn new(path: impl Into<PathBuf>) -> Self {
        Self {
            path: path.into(),
            cache: Mutex::new(None),
        }
    }

    pub fn path(&self) -> PathBuf {
        self.path.clone()
    }

    fn current(&self) -> PtpReading {
        let mut cache = self.cache.lock().expect("PTP cache mutex poisoned");
        if let Some((updated_at, reading)) = cache.as_ref() {
            if updated_at.elapsed() < Duration::from_millis(250) {
                return *reading;
            }
        }

        let reading = read_ptp_file(&self.path);
        cache.replace((Instant::now(), reading));
        reading
    }
}

impl Clock for PtpFileClock {
    fn now_ns(&self) -> u64 {
        apply_offset(epoch_ns(), self.current().offset_ns)
    }

    fn ptp_valid(&self) -> bool {
        self.current().valid
    }

    fn ptp_offset_ns(&self) -> i64 {
        self.current().offset_ns
    }
}

fn read_ptp_file(path: &PathBuf) -> PtpReading {
    std::fs::read(path)
        .map(|bytes| read_ptp_json(&bytes))
        .unwrap_or_default()
}

fn epoch_ns() -> u64 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .unwrap_or_default()
        .as_nanos()
        .try_into()
        .unwrap_or(u64::MAX)
}

fn apply_offset(base_ns: u64, offset_ns: i64) -> u64 {
    let signed = i128::from(base_ns) + i128::from(offset_ns);
    signed.max(0).min(i128::from(u64::MAX)) as u64
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn sim_clock_starts_at_zero() {
        let clock = SimClock::new();
        assert!(clock.now_ns() < 1_000_000_000);
    }

    #[test]
    fn system_clock_is_epoch_based() {
        let now = SystemClock.now_ns();
        assert!(now > 1_000_000_000_000_000_000);
    }

    #[test]
    fn ptp_reader_accepts_offset_file() {
        let reading = read_ptp_json(br#"{"valid":true,"offset_ns":-12345}"#);
        assert!(reading.valid);
        assert_eq!(reading.offset_ns, -12345);
    }

    #[test]
    fn ptp_reader_rejects_bad_payload() {
        let reading = read_ptp_json(br#"not json"#);
        assert!(!reading.valid);
        assert_eq!(reading.offset_ns, 0);
    }

    #[test]
    fn ptp_file_clock_applies_offset_file() {
        let path = std::env::temp_dir().join(format!(
            "galvo_ptp_clock_{}_{}.json",
            std::process::id(),
            SimClock::new().now_ns()
        ));
        std::fs::write(&path, br#"{"valid":true,"offset_ns":5000}"#).unwrap();

        let clock = PtpFileClock::new(path.clone());
        assert!(clock.ptp_valid());
        assert_eq!(clock.ptp_offset_ns(), 5000);
        assert!(clock.now_ns() > SystemClock.now_ns());

        std::fs::remove_file(path).unwrap();
    }
}
