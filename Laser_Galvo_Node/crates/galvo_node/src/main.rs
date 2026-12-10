use std::env;
use std::net::UdpSocket;
use std::path::PathBuf;
use std::sync::Arc;
use std::time::Duration;

use galvo_node::clock::{Clock, PtpFileClock, SimClock, SystemClock};
use galvo_node::estop::{EstopConfig, EstopPolarity, HwKillSwitchInput, KillSwitchInput, SimKillSwitch};
use galvo_node::node::GalvoNode;
use galvo_node::protocol::Target;
use galvo_node::safety::{SafetyState, TargetGuard};
use galvo_node::sim::SimActuator;
use galvo_node::transport::{parse_target_json, UdpProtocol};
use galvo_node::NodeMode;
use laser_node::{
    exit_signals_seen, install_exit_signals, Actuator, ActuatorConfig, GalvoActuator, Timing,
    BLOCK, LASER_GPIO, PERIOD, PERIODS, RATE, RT_PRIO,
};

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum Backend {
    Sim,
    Hw,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum ClockBackend {
    Sim,
    System,
    PtpFile,
}

const DEFAULT_PTP_OFFSET_FILE: &str = "/var/lib/galvo-node/ptp-offset.json";

#[derive(Clone, Debug)]
struct Cli {
    mode: NodeMode,
    backend: Backend,
    device: Option<String>,
    gpio: u8,
    rate: u32,
    period: u32,
    periods: u32,
    block: u32,
    ramp: bool,
    rt: Option<i32>,
    laser_delay_us: Option<f64>,
    calibration_override: bool,
    estop_gpio: u8,
    no_estop: bool,
    sim_estop: bool,
    estop_polarity: EstopPolarity,
    listen: Option<String>,
    status_peer: Option<String>,
    clock: ClockBackend,
    ptp_offset_file: PathBuf,
    send_target: Option<String>,
    target_json: Option<String>,
    status_timeout_ms: u64,
    target_age_ms: Option<u64>,
    status_interval_ms: Option<u64>,
}

impl Default for Cli {
    fn default() -> Self {
        Self {
            mode: NodeMode::Bench,
            backend: Backend::Sim,
            device: None,
            gpio: LASER_GPIO,
            rate: RATE,
            period: PERIOD,
            periods: PERIODS,
            block: BLOCK,
            ramp: true,
            rt: Some(RT_PRIO),
            laser_delay_us: None,
            calibration_override: false,
            estop_gpio: 17,
            no_estop: false,
            sim_estop: false,
            estop_polarity: EstopPolarity::ReleasedLow,
            listen: None,
            status_peer: None,
            clock: ClockBackend::Sim,
            ptp_offset_file: PathBuf::from(DEFAULT_PTP_OFFSET_FILE),
            send_target: None,
            target_json: None,
            status_timeout_ms: 1000,
            target_age_ms: None,
            status_interval_ms: None,
        }
    }
}

fn parse_backend(value: &str) -> Result<Backend, String> {
    match value {
        "sim" => Ok(Backend::Sim),
        "hw" => Ok(Backend::Hw),
        other => Err(format!("unknown backend: {other}")),
    }
}

fn parse_estop_polarity(value: &str) -> Result<EstopPolarity, String> {
    match value {
        "released-low" => Ok(EstopPolarity::ReleasedLow),
        "released-high" => Ok(EstopPolarity::ReleasedHigh),
        other => Err(format!("unknown estop polarity: {other}")),
    }
}

fn parse_clock_backend(value: &str) -> Result<ClockBackend, String> {
    match value {
        "sim" => Ok(ClockBackend::Sim),
        "system" => Ok(ClockBackend::System),
        "ptp-file" => Ok(ClockBackend::PtpFile),
        other => Err(format!("unknown clock backend: {other}")),
    }
}

fn parse_cli(args: &[String]) -> Result<Cli, String> {
    let mut cli = Cli::default();
    let mut i = 0;
    while i < args.len() {
        match args[i].as_str() {
            "--mode" => {
                let Some(value) = args.get(i + 1) else {
                    return Err("usage: --mode bench|system".to_string());
                };
                cli.mode = match value.as_str() {
                    "bench" => NodeMode::Bench,
                    "system" => NodeMode::System,
                    other => return Err(format!("unknown mode: {other}")),
                };
                i += 2;
            }
            "--backend" => {
                let Some(value) = args.get(i + 1) else {
                    return Err("usage: --backend sim|hw".to_string());
                };
                cli.backend = parse_backend(value)?;
                i += 2;
            }
            "--device" => {
                let Some(value) = args.get(i + 1) else {
                    return Err("usage: --device hw:N".to_string());
                };
                cli.device = Some(value.clone());
                i += 2;
            }
            "--gpio" => {
                let Some(value) = args.get(i + 1) else {
                    return Err("usage: --gpio <BCM pin>".to_string());
                };
                cli.gpio = value
                    .parse::<u8>()
                    .map_err(|_| format!("--gpio needs a number: {value}"))?;
                i += 2;
            }
            "--rate" => {
                let Some(value) = args.get(i + 1) else {
                    return Err("usage: --rate <hz>".to_string());
                };
                cli.rate = value
                    .parse::<u32>()
                    .map_err(|_| format!("--rate needs a number: {value}"))?;
                i += 2;
            }
            "--period" => {
                let Some(value) = args.get(i + 1) else {
                    return Err("usage: --period <frames>".to_string());
                };
                cli.period = value
                    .parse::<u32>()
                    .map_err(|_| format!("--period needs a number: {value}"))?
                    .max(8);
                i += 2;
            }
            "--periods" => {
                let Some(value) = args.get(i + 1) else {
                    return Err("usage: --periods <2..16>".to_string());
                };
                cli.periods = value
                    .parse::<u32>()
                    .map_err(|_| format!("--periods needs a number: {value}"))?
                    .clamp(2, 16);
                i += 2;
            }
            "--block" => {
                let Some(value) = args.get(i + 1) else {
                    return Err("usage: --block <1..16>".to_string());
                };
                cli.block = value
                    .parse::<u32>()
                    .map_err(|_| format!("--block needs a number: {value}"))?
                    .clamp(1, 16);
                i += 2;
            }
            "--no-ramp" => {
                cli.ramp = false;
                i += 1;
            }
            "--rt" => {
                let Some(value) = args.get(i + 1) else {
                    return Err("usage: --rt <1..99>".to_string());
                };
                cli.rt = Some(
                    value
                        .parse::<i32>()
                        .map_err(|_| format!("--rt needs a number: {value}"))?
                        .clamp(1, 99),
                );
                i += 2;
            }
            "--no-rt" => {
                cli.rt = None;
                i += 1;
            }
            "--laser-delay" => {
                let Some(value) = args.get(i + 1) else {
                    return Err("usage: --laser-delay <us>".to_string());
                };
                let us = value
                    .parse::<f64>()
                    .map_err(|_| format!("--laser-delay needs a number: {value}"))?;
                if !us.is_finite() || us < 0.0 {
                    return Err(format!("--laser-delay needs a finite 0..us value: {value}"));
                }
                cli.laser_delay_us = Some(us);
                i += 2;
            }
            "--calibration-override" => {
                cli.calibration_override = true;
                i += 1;
            }
            "--estop-gpio" => {
                let Some(value) = args.get(i + 1) else {
                    return Err("usage: --estop-gpio <BCM pin>".to_string());
                };
                cli.estop_gpio = value
                    .parse::<u8>()
                    .map_err(|_| format!("--estop-gpio needs a number: {value}"))?;
                i += 2;
            }
            "--no-estop" => {
                cli.no_estop = true;
                i += 1;
            }
            "--sim-estop" => {
                cli.sim_estop = true;
                i += 1;
            }
            "--estop-polarity" => {
                let Some(value) = args.get(i + 1) else {
                    return Err("usage: --estop-polarity released-low|released-high".to_string());
                };
                cli.estop_polarity = parse_estop_polarity(value)?;
                i += 2;
            }
            "--clock" => {
                let Some(value) = args.get(i + 1) else {
                    return Err("usage: --clock sim|system|ptp-file".to_string());
                };
                cli.clock = parse_clock_backend(value)?;
                i += 2;
            }
            "--ptp-offset-file" => {
                let Some(value) = args.get(i + 1) else {
                    return Err("usage: --ptp-offset-file <path>".to_string());
                };
                cli.ptp_offset_file = PathBuf::from(value);
                i += 2;
            }
            "--listen" => {
                let Some(value) = args.get(i + 1) else {
                    return Err("usage: --listen <host:port>".to_string());
                };
                cli.listen = Some(value.clone());
                i += 2;
            }
            "--status-peer" => {
                let Some(value) = args.get(i + 1) else {
                    return Err("usage: --status-peer <host:port>".to_string());
                };
                cli.status_peer = Some(value.clone());
                i += 2;
            }
            "--send-target" => {
                let Some(value) = args.get(i + 1) else {
                    return Err("usage: --send-target <host:port> --target-json '<json>'".to_string());
                };
                cli.send_target = Some(value.clone());
                i += 2;
            }
            "--target-json" => {
                let Some(value) = args.get(i + 1) else {
                    return Err("usage: --target-json '<json>'".to_string());
                };
                cli.target_json = Some(value.clone());
                i += 2;
            }
            "--status-timeout-ms" => {
                let Some(value) = args.get(i + 1) else {
                    return Err("usage: --status-timeout-ms <1..60000>".to_string());
                };
                cli.status_timeout_ms = value
                    .parse::<u64>()
                    .map_err(|_| format!("--status-timeout-ms needs a number: {value}"))?
                    .clamp(1, 60_000);
                i += 2;
            }
            "--target-age-ms" => {
                let Some(value) = args.get(i + 1) else {
                    return Err("usage: --target-age-ms <1..60000>".to_string());
                };
                cli.target_age_ms = Some(
                    value
                        .parse::<u64>()
                        .map_err(|_| format!("--target-age-ms needs a number: {value}"))?
                        .clamp(1, 60_000),
                );
                i += 2;
            }
            "--status-interval-ms" => {
                let Some(value) = args.get(i + 1) else {
                    return Err("usage: --status-interval-ms <1..60000>".to_string());
                };
                cli.status_interval_ms = Some(
                    value
                        .parse::<u64>()
                        .map_err(|_| format!("--status-interval-ms needs a number: {value}"))?
                        .clamp(1, 60_000),
                );
                i += 2;
            }
            _ => i += 1,
        }
    }
    Ok(cli)
}

fn send_and_read_status(addr: &str, json: &str, timeout_ms: u64) -> Result<(), String> {
    parse_target_json(json.as_bytes())?;

    let socket = UdpSocket::bind("0.0.0.0:0").map_err(|e| format!("UDP client bind failed: {e}"))?;
    socket
        .send_to(json.as_bytes(), addr)
        .map_err(|e| format!("UDP target send failed: {e}"))?;
    socket
        .set_read_timeout(Some(Duration::from_millis(timeout_ms)))
        .map_err(|e| format!("UDP timeout failed: {e}"))?;

    let mut buf = [0u8; 4096];
    let len = socket.recv(&mut buf).map_err(|e| format!("UDP status wait failed: {e}"))?;
    println!("galvo_node: status {}", String::from_utf8_lossy(&buf[..len]));
    Ok(())
}

fn main() {
    let args: Vec<String> = env::args().skip(1).collect();
    let cli = match parse_cli(&args) {
        Ok(cli) => cli,
        Err(err) => {
            eprintln!("galvo_node: {err}");
            std::process::exit(2);
        }
    };

    if let Some(addr) = &cli.send_target {
        let Some(json) = &cli.target_json else {
            eprintln!("galvo_node: --send-target needs --target-json");
            std::process::exit(2);
        };
        match send_and_read_status(addr, json, cli.status_timeout_ms) {
            Ok(()) => return,
            Err(err) => {
                eprintln!("galvo_node: {err}");
                std::process::exit(1);
            }
        }
    }

    let clock: Arc<dyn Clock> = match cli.clock {
        ClockBackend::Sim => Arc::new(SimClock::default()),
        ClockBackend::System => Arc::new(SystemClock),
        ClockBackend::PtpFile => Arc::new(PtpFileClock::new(cli.ptp_offset_file.clone())),
    };
    let now_ns = clock.now_ns();
    let actuator: Arc<dyn Actuator> = match cli.backend {
        Backend::Sim => Arc::new(SimActuator::new()),
        Backend::Hw => match GalvoActuator::start(ActuatorConfig {
            device: cli.device.clone(),
            gpio: cli.gpio,
            timing: Timing {
                rate: cli.rate,
                period: cli.period,
                periods: cli.periods,
                block: cli.block,
                ramp: cli.ramp,
                rt: cli.rt,
                explicit_ring: cli.period != PERIOD || cli.periods != PERIODS,
            },
            laser_delay_us: cli.laser_delay_us,
        }) {
            Ok(actuator) => Arc::new(actuator),
            Err(err) => {
                eprintln!("galvo_node: {err}");
                std::process::exit(1);
            }
        },
    };
    let estop: Option<Arc<dyn KillSwitchInput>> = match cli.backend {
        Backend::Sim => {
            if cli.sim_estop {
                Some(Arc::new(SimKillSwitch::new()))
            } else {
                None
            }
        }
        Backend::Hw => {
            if cli.no_estop {
                None
            } else {
                match HwKillSwitchInput::new(EstopConfig {
                    gpio: cli.estop_gpio,
                    polarity: cli.estop_polarity,
                }) {
                    Ok(input) => Some(Arc::new(input)),
                    Err(err) => {
                        eprintln!("galvo_node: {err}");
                        std::process::exit(1);
                    }
                }
            }
        }
    };

    let guard = match cli.target_age_ms {
        Some(ms) => TargetGuard {
            max_age_ns: ms * 1_000_000,
        },
        None => TargetGuard::default(),
    };
    let mut node = GalvoNode::new(
        cli.mode,
        actuator,
        clock,
        guard,
        SafetyState::nominal(),
        cli.calibration_override,
    );
    if let Some(input) = estop {
        node.set_estop(input);
    }
    let estop_state = match node.poll_estop() {
        Ok(state) => state,
        Err(err) => {
            eprintln!("galvo_node: {err}");
            std::process::exit(1);
        }
    };
    install_exit_signals();
    let node = Arc::new(node);
    let signal_node = Arc::clone(&node);
    std::thread::spawn(move || loop {
        if exit_signals_seen() {
            signal_node.park();
            std::thread::sleep(Duration::from_millis(50));
            std::process::exit(0);
        }
        std::thread::sleep(Duration::from_millis(20));
    });
    if let Some(listen) = &cli.listen {
        let protocol = match UdpProtocol::bind(listen) {
            Ok(protocol) => protocol,
            Err(err) => {
                eprintln!("galvo_node: {err}");
                std::process::exit(1);
            }
        };
        let local_addr = match protocol.local_addr() {
            Ok(addr) => addr,
            Err(err) => {
                eprintln!("galvo_node: {err}");
                std::process::exit(1);
            }
        };
        eprintln!(
            "galvo_node: mode={:?} backend={:?} clock={:?} ptp_offset_file={:?} gpio={} estop_gpio={} calibration_override={} estop={:?} target_age_ms={:?} status_interval_ms={:?} udp_listen={local_addr:?}",
            cli.mode,
            cli.backend,
            cli.clock,
            cli.ptp_offset_file,
            cli.gpio,
            cli.estop_gpio,
            cli.calibration_override,
            estop_state,
            cli.target_age_ms,
            cli.status_interval_ms
        );

        let mut last_peer = None;
        loop {
            let received = if let Some(ms) = cli.status_interval_ms {
                match protocol.recv_target_or_timeout(Duration::from_millis(ms)) {
                    Ok(received) => received,
                    Err(err) => {
                        eprintln!("galvo_node: {err}");
                        continue;
                    }
                }
            } else {
                match protocol.recv_target() {
                    Ok((target, peer)) => Some((target, peer)),
                    Err(err) => {
                        eprintln!("galvo_node: {err}");
                        continue;
                    }
                }
            };

            if let Some((target, peer)) = received {
                last_peer = Some(peer);
                if let Err(err) = node.poll_estop() {
                    eprintln!("galvo_node: {err}");
                }
                let decision = node.apply_target(&target);
                let status = node.status();
                eprintln!(
                    "galvo_node: decision={decision:?} status={status:?}"
                );
                let send_result = if let Some(addr) = &cli.status_peer {
                    protocol.send_status(&status, addr.as_str())
                } else {
                    protocol.send_status(&status, peer)
                };
                if let Err(err) = send_result {
                    eprintln!("galvo_node: {err}");
                }
            } else if let Some(addr) = &cli.status_peer {
                let status = node.status();
                if let Err(err) = protocol.send_status(&status, addr.as_str()) {
                    eprintln!("galvo_node: {err}");
                }
            } else if let Some(addr) = last_peer {
                let status = node.status();
                if let Err(err) = protocol.send_status(&status, addr) {
                    eprintln!("galvo_node: {err}");
                }
            }
        }
    }

    let target = Target {
        x: 0.0,
        y: 0.0,
        laser: true,
        epoch: 0,
        sent_ns: now_ns,
    };
    let decision = node.apply_target(&target);
    let status = node.status();

    eprintln!(
        "galvo_node: mode={:?} backend={:?} clock={:?} ptp_offset_file={:?} gpio={} estop_gpio={} calibration_override={} estop={:?} decision={:?} status={:?}",
        cli.mode,
        cli.backend,
        cli.clock,
        cli.ptp_offset_file,
        cli.gpio,
        cli.estop_gpio,
        cli.calibration_override,
        estop_state,
        decision,
        status
    );
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn default_cli_is_bench_and_sim() {
        let cli = parse_cli(&[]).unwrap();
        assert_eq!(cli.mode, NodeMode::Bench);
        assert_eq!(cli.backend, Backend::Sim);
        assert!(!cli.calibration_override);
    }

    #[test]
    fn cli_can_switch_mode_backend_and_calibration() {
        let cli = parse_cli(&[
            "--mode".to_string(),
            "system".to_string(),
            "--backend".to_string(),
            "hw".to_string(),
            "--calibration-override".to_string(),
        ])
        .unwrap();
        assert_eq!(cli.mode, NodeMode::System);
        assert_eq!(cli.backend, Backend::Hw);
        assert!(cli.calibration_override);
    }

    #[test]
    fn cli_clock_defaults_to_sim() {
        let cli = parse_cli(&[]).unwrap();
        assert_eq!(cli.clock, ClockBackend::Sim);
        assert_eq!(
            cli.ptp_offset_file,
            PathBuf::from(DEFAULT_PTP_OFFSET_FILE)
        );
    }

    #[test]
    fn cli_can_select_ptp_file_clock() {
        let cli = parse_cli(&[
            "--clock".to_string(),
            "ptp-file".to_string(),
            "--ptp-offset-file".to_string(),
            "/tmp/galvo-ptp.json".to_string(),
        ])
        .unwrap();
        assert_eq!(cli.clock, ClockBackend::PtpFile);
        assert_eq!(cli.ptp_offset_file, PathBuf::from("/tmp/galvo-ptp.json"));
    }

    #[test]
    fn cli_can_configure_udp_target_sender() {
        let cli = parse_cli(&[
            "--send-target".to_string(),
            "127.0.0.1:9001".to_string(),
            "--target-json".to_string(),
            r#"{"x":0.25,"y":-0.25,"laser":true,"epoch":1,"sent_ns":123}"#.to_string(),
            "--status-timeout-ms".to_string(),
            "2000".to_string(),
        ])
        .unwrap();
        assert_eq!(cli.send_target.as_deref(), Some("127.0.0.1:9001"));
        assert!(cli.target_json.unwrap().contains("epoch"));
        assert_eq!(cli.status_timeout_ms, 2000);
    }

    #[test]
    fn unknown_clock_backend_is_rejected() {
        let err = parse_cli(&["--clock".to_string(), "sideways".to_string()]).unwrap_err();
        assert!(err.contains("unknown clock backend"));
    }

    #[test]
    fn cli_can_configure_udp_listen() {
        let cli = parse_cli(&[
            "--listen".to_string(),
            "127.0.0.1:9001".to_string(),
            "--status-peer".to_string(),
            "127.0.0.1:9002".to_string(),
        ])
        .unwrap();
        assert_eq!(cli.listen.as_deref(), Some("127.0.0.1:9001"));
        assert_eq!(cli.status_peer.as_deref(), Some("127.0.0.1:9002"));
    }

    #[test]
    fn cli_estop_options_default_to_gpio_17() {
        let cli = parse_cli(&[]).unwrap();
        assert_eq!(cli.estop_gpio, 17);
        assert_eq!(cli.estop_polarity, EstopPolarity::ReleasedLow);
        assert!(!cli.no_estop);
        assert!(!cli.sim_estop);
    }

    #[test]
    fn cli_can_configure_target_age() {
        assert_eq!(parse_cli(&[]).unwrap().target_age_ms, None);
        assert_eq!(
            parse_cli(&[
                "--target-age-ms".to_string(),
                "150".to_string(),
            ])
            .unwrap()
            .target_age_ms,
            Some(150)
        );
    }

    #[test]
    fn cli_can_configure_status_interval() {
        assert_eq!(parse_cli(&[]).unwrap().status_interval_ms, None);
        assert_eq!(
            parse_cli(&[
                "--status-interval-ms".to_string(),
                "50".to_string(),
            ])
            .unwrap()
            .status_interval_ms,
            Some(50)
        );
    }

    #[test]
    fn unknown_estop_polarity_is_rejected() {
        let err = parse_cli(&[
            "--estop-polarity".to_string(),
            "sideways".to_string(),
        ])
        .unwrap_err();
        assert!(err.contains("unknown estop polarity"));
    }

    #[test]
    fn unknown_backend_is_rejected() {
        let err = parse_cli(&["--backend".to_string(), "sideways".to_string()]).unwrap_err();
        assert!(err.contains("unknown backend"));
    }

    #[test]
    fn unknown_mode_is_rejected() {
        let err = parse_cli(&["--mode".to_string(), "sideways".to_string()]).unwrap_err();
        assert!(err.contains("unknown mode"));
    }
}
