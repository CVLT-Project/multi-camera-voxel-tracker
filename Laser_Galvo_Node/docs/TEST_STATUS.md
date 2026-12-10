# GalvoNode Test Documentation

**Project:** Multi-camera voxel tracker — laser galvo node  
**Node:** `galvo-node` / `laser-node`  
**Generated:** 10 December 2026  
**Scope:** Rust unit tests, local integration helpers, manual bench evidence, and Pi 4 hardware validation evidence collected so far.

---

## 1. Current local validation summary

These tests were run on the development PC without the Pi being connected.

| Check | Command | Result | Notes |
|---|---|---|---|
| Rust unit tests | `cargo test --workspace` | **Pass** | 62 tests passed: 32 `galvo_node`, 13 `galvo-node` CLI tests, 17 `laser-node` tests |
| Rust lint | `cargo clippy --workspace --all-targets -- -D warnings` | **Pass** | No warnings treated as errors |
| C example build | `gcc -Wall -Wextra -std=c99 examples/laser_control.c -o /tmp/opencode/laser_control` | **Pass** | C UDP laser-control example compiles |
| Rust example build | `cargo build --manifest-path examples/rust_client/Cargo.toml` | **Pass** | Rust UDP laser-control example compiles |
| UDP loopback helper | `./scripts/test-galvo-loopback.sh` | **Pass** | Sim backend target applied, `laser_on: true`, decision counters updated |
| Periodic status helper | `./scripts/test-galvo-periodic.sh` | **Pass** | Status peer received multiple `GalvoStatus` messages with increasing sequence numbers; target applied |

### Example loopback result

```json
{
  "epoch": 1,
  "sequence": 1,
  "timestamp_ns": 1796904581280233614,
  "clock_valid": false,
  "clock_offset_ns": 0,
  "laser_on": true,
  "laser_off_reason": null,
  "kill_switch_pressed": false,
  "underruns": 0,
  "short_writes": 0,
  "decisions": {
    "targets_total": 1,
    "targets_applied": 1,
    "targets_blocked": 0,
    "targets_clamped": 0,
    "stale_rejects": 0,
    "invalid_rejects": 0,
    "safety_blocks": 0
  }
}
```

---

## 1a. Pi 4 rerun — 2026-12-10

The Pi 4 bench target became reachable again and the following tests were run against the current code on the Pi.

| Check | Command or scenario | Result | Notes |
|---|---|---|---|
| Pi 4 Rust unit tests | `cargo test --workspace` on the Pi 4 node | **Pass** | 62 tests passed: 32 + 13 + 17 |
| Pi 4 Rust lint | `cargo clippy --workspace --all-targets -- -D warnings` on the Pi 4 node | **Pass** | No warnings treated as errors |
| Pi 4 loopback helper | `CARGO=$HOME/.cargo/bin/cargo ./scripts/test-galvo-loopback.sh` | **Pass** | Sim backend target applied, status `laser_on: true`, decisions applied 1 |
| Pi 4 periodic status helper | `BINARY=./target/release/galvo-node ./scripts/test-galvo-periodic.sh` | **Pass** | Status peer received multiple `GalvoStatus` messages with increasing sequence numbers |
| Live service restart | `scripts/install-galvo-service.sh` | **Pass** | `galvo-node.service` active with target age 3000 ms and status interval 50 ms |
| Rust client against live Pi 4 service | `GALVO_LASER=off cargo run` | **Pass** | Target applied, status `laser_on: false`, no stale reject |
| C client against live Pi 4 service | `GALVO_LASER=off /tmp/opencode/laser_control` | **Pass** | Target applied, status `laser_on: false`, no stale reject |

### Important timing observation

The PC clock and Pi 4 system clock differ by roughly 1 s to 2 s in the current uncalibrated bench state. Because of that, the local helper tests and the live service now use `--target-age-ms 3000` as a bench workaround. Once proper time synchronization or PTP is configured, this should be tightened again.

---

## 2. Automated Rust tests: `galvo_node` facade

**Total:** 32 tests  
**Command:** `cargo test -p galvo-node`  
**Result:** **All passed**

These tests cover the M3-facing behavior of `galvo-node`: safety, protocol, clock, model, transport, monitoring, and simulation.

| Test | What was tested | Why it matters | Result |
|---|---|---|---|
| `clock::tests::sim_clock_starts_at_zero` | Simulated clock deterministic start | Safety timing must be testable without real wall-clock time | Pass |
| `clock::tests::system_clock_is_epoch_based` | System clock returns Unix epoch nanoseconds | `Target.sent_ns` must be comparable to node timestamps | Pass |
| `clock::tests::ptp_reader_accepts_offset_file` | Valid JSON PTP offset file is read | Node can consume an externally supplied PTP offset | Pass |
| `clock::tests::ptp_reader_rejects_bad_payload` | Bad PTP offset files are rejected | Invalid clock data must not silently affect safety | Pass |
| `clock::tests::ptp_file_clock_applies_offset_file` | PTP offset appears in status | Control side can see clock validity and offset | Pass |
| `estop::tests::sim_kill_switch_can_be_pressed_and_released` | Simulated kill switch transitions | Kill-switch safety behavior can be tested without GPIO | Pass |
| `estop::tests::released_low_reads_pressed_on_high` | Default GPIO polarity: high/floating means pressed | Open or disconnected wire must fail safe as “pressed” | Pass |
| `model::tests::default_model_clamps_a_target_to_the_cube` | Out-of-cube targets are clamped | Protects galvos from driving beyond allowed envelope | Pass |
| `model::tests::model_projects_offset_and_scale` | Cube target is projected through axis model | Allows calibration mapping before actuation | Pass |
| `model::tests::model_rejects_non_finite_targets` | NaN and infinite values are rejected | Invalid geometry must never move mirrors or enable laser | Pass |
| `monitor::tests::monitor_counts_applied_clamped_targets` | Applied/clamped counters increase | Control node can observe usage and clamping events | Pass |
| `monitor::tests::monitor_counts_stale_and_safety_rejects` | Stale/safety reject counters increase | Fault accounting is required for supervision | Pass |
| `node::tests::bench_direct_set_is_allowed` | Direct manual set is allowed in bench mode | Bench bring-up and calibration need direct control | Pass |
| `node::tests::system_direct_set_is_denied` | Direct set is denied in system mode | Prevents unsafe manual laser control during system operation | Pass |
| `node::tests::system_target_is_applied` | Valid system target is applied | Core command path works in normal operation | Pass |
| `node::tests::system_stale_target_is_blocked_and_leaves_laser_off` | Stale target is rejected and laser remains off | Target-age guard prevents applying expired commands | Pass |
| `node::tests::kill_switch_blocks_target_turns_laser_off_and_keeps_position` | Kill switch blocks laser while position is preserved | Emergency shutdown must not unnecessarily disturb mirrors | Pass |
| `node::tests::poll_estop_updates_safety_and_blocks_target` | Estop polling updates safety state | GPIO kill-switch input can enforce laser block | Pass |
| `node::tests::invalid_target_is_blocked_and_counted` | Invalid targets are blocked and counted | Malformed commands must be visible and safe | Pass |
| `node::tests::out_of_cube_target_is_clamped_before_it_is_applied` | Clamping happens before actuation | Hardware limit must be enforced before sending commands | Pass |
| `safety::tests::nominal_state_allows_a_finite_target` | Finite target in nominal state is allowed | Establishes the normal safe operating path | Pass |
| `safety::tests::stale_target_is_blocked_before_laser_policy` | Staleness has priority over laser request | Expired commands must not enable laser | Pass |
| `safety::tests::kill_switch_has_priority_over_age` | Kill-switch block reason outranks other reasons | Safety cause reporting must be deterministic and conservative | Pass |
| `safety::tests::invalid_target_is_blocked` | Invalid target values are blocked | Non-finite or malformed commands are unsafe | Pass |
| `protocol::tests::target_json_roundtrip` | JSON `Target` serializes and parses correctly | Control clients and node must agree on the protocol | Pass |
| `protocol::tests::status_json_roundtrip` | JSON `GalvoStatus` serializes and parses correctly | Control node can consume node status | Pass |
| `protocol::tests::blocked_status_reports_the_blocking_reason` | Blocked status contains the reason | Control side can diagnose why laser was not enabled | Pass |
| `transport::tests::udp_transport_round_trips_a_target_and_status` | UDP target receive and status send work | Core network loop for the node interface | Pass |
| `transport::tests::empty_udp_datagram_is_rejected` | Empty UDP datagram is ignored | Accidental zero-length packets must not become targets | Pass |
| `transport::tests::recv_target_or_timeout_returns_none_on_timeout` | Timed UDP receive distinguishes timeout from target | Enables periodic status behavior without a target | Pass |
| `sim::tests::sim_actuator_clamps_positions_and_reports_laser` | Sim actuator clamps position and reports state | Lets higher layers be tested without hardware | Pass |
| `sim::tests::sim_actuator_park_turns_laser_off` | Sim actuator park turns laser off | Fail-safe state must clear the laser | Pass |

---

## 3. Automated Rust tests: `galvo-node` CLI

**Total:** 13 tests  
**Command:** `cargo test -p galvo-node`  
**Result:** **All passed**

These tests make sure the command-line node starts with safe defaults and rejects invalid configuration.

| Test | What was tested | Why it matters | Result |
|---|---|---|---|
| `default_cli_is_bench_and_sim` | Default mode is bench and backend is sim | Local runs must not accidentally touch hardware | Pass |
| `cli_clock_defaults_to_sim` | Default clock is sim | Deterministic behavior unless system/PTP time is intentionally selected | Pass |
| `cli_can_switch_mode_backend_and_calibration` | Bench/system, sim/hw, calibration override parsed | Control mode and backend selection is explicit | Pass |
| `cli_can_select_ptp_file_clock` | `--clock ptp-file` selectable | Node can integrate with an external PTP offset file | Pass |
| `cli_estop_options_default_to_gpio_17` | Default GPIO17 e-stop and released-low polarity | Matches the planned safety input design | Pass |
| `cli_can_configure_udp_listen` | UDP listen and status peer options parsed | Enables control-node communication | Pass |
| `cli_can_configure_udp_target_sender` | One-shot target sender mode parsed | Enables manual/simple client operation | Pass |
| `cli_can_configure_target_age` | Target age limit can be configured | Useful for bench testing and controlled experiments | Pass |
| `cli_can_configure_status_interval` | Periodic status interval can be configured | Supports status supervision without a target stream | Pass |
| `unknown_mode_is_rejected` | Unknown mode fails fast | Prevents silent misconfiguration | Pass |
| `unknown_backend_is_rejected` | Unknown backend fails fast | Prevents accidental wrong hardware/sim selection | Pass |
| `unknown_clock_backend_is_rejected` | Unknown clock backend fails fast | Prevents wrong time-base assumptions | Pass |
| `unknown_estop_polarity_is_rejected` | Unknown e-stop polarity fails fast | Safety input polarity must be explicit | Pass |

---

## 4. Automated Rust tests: `laser-node` actuator

**Total:** 17 tests  
**Command:** `cargo test -p laser-node`  
**Result:** **All passed**

These tests protect the low-level ALSA/GPIO actuator behavior used by both the old socket node and the new `galvo-node` facade.

| Test | What was tested | Why it matters | Result |
|---|---|---|---|
| `pack_unpack_and_clamp_roundtrip` | Packed setpoint encode/decode/clamp | Prevents position corruption in shared actuator state | Pass |
| `a_set_is_clamped_and_never_rejected` | Out-of-range values are clamped | Control commands must not overdrive DAC outputs | Pass |
| `full_rail_to_rail_swing` | Extreme full-scale transitions work | Verifies large commanded motion | Pass |
| `ramp_lands_monotone_and_inside_the_range` | Ramp reaches target without overshoot | Smooth DAC output avoids step artifacts | Pass |
| `ramp_on_a_held_setpoint_is_flat` | No motion when setpoint is unchanged | Avoids unnecessary DAC chatter | Pass |
| `ramps_chain_across_periods` | Continuous ramping across ALSA periods | Stream stays continuous under repeated updates | Pass |
| `the_ring_delay_is_the_default_spacing` | Ring delay determines laser edge spacing | Laser and position should land together | Pass |
| `the_running_delay_can_be_replaced_and_clamped` | Delay can be overridden safely | Calibration/bench experiments need control | Pass |
| `the_no_realtime_fallback_keeps_its_deadline` | Wider ring fallback when realtime is unavailable | Node stays usable on hosts without RT permissions | Pass |
| `a_digital_line_reports_on_or_off` | Laser line reports digital state | Status must reflect actual line state | Pass |
| `a_zero_brightness_is_a_park_and_not_an_edge_too` | Brightness 0 is park behavior | Zero laser request should fail safe | Pass |
| `a_set_dates_the_edge_itself` | Laser edge inherits command timestamp | Edge timing comes from command time | Pass |
| `an_edge_is_not_applied_before_its_deadline` | Edge waits until scheduled time | Avoids early laser switching | Pass |
| `only_the_newest_expired_edge_reaches_the_line` | Coalesces expired edges to newest state | Avoids unnecessary toggling under load | Pass |
| `edges_are_earliest_first_whatever_order_they_arrive_in` | Edge queue orders by deadline | Timing correctness under reordering | Pass |
| `a_stalled_clock_drops_the_oldest_intents` | Stale queue overflow handled | Bounded behavior under timing stalls | Pass |
| `a_broken_set_changes_neither_the_position_nor_the_line` | Invalid set leaves actuator unchanged | Invalid commands must not affect hardware | Pass |

---

## 5. Pi 4 bench validation performed earlier

These tests were performed on the Pi 4 bench when the node was connected. They are not repeated here because the Pi is currently not connected.

| Test | What was tested | Why it matters | Result |
|---|---|---|---|
| Pi 4 release build | `cargo build --release --workspace` | Confirms the node builds on the target hardware | Pass |
| Service startup | `galvo-node.service` starts with hardware backend | Confirms autostart/service deployment path | Pass |
| DAC discovery | HiFiBerry/PCM5102A card discovered and opened | Confirms I2S DAC is reachable and usable | Pass |
| GPIO12 laser output | Laser target toggled status `laser_on: true` / `laser_on: false` | Confirms laser enable path responds to JSON targets | Pass |
| UDP target accepted | Fresh target applied with `decisions.targets_applied` incrementing | Confirms target protocol works against the node | Pass |
| UDP laser on/off | Sent `laser:false`, then `laser:true`, then `laser:false` | Confirms laser can be enabled and parked safely | Pass |
| Stale target block | Sent target with old `sent_ns`, status reported `StaleTarget` | Confirms target-age safety guard works in hardware service | Pass |
| Kill-switch GPIO input | GPIO17 default pull-up read high/floating as pressed and blocked target | Confirms open-wire fail-safe behavior before physical switch is wired | Pass |
| PTP-file clock | Valid JSON offset file produced `clock_valid: true` and `clock_offset_ns` | Confirms clock abstraction can reflect PTP offset data | Pass |
| Periodic status option on Pi4 | Service started with `--status-interval-ms 50` | Confirms option is accepted in service configuration | Pass |
| C client against Pi4 service | C example sent `laser:false`, received status JSON | Confirms non-Rust control path works | Pass |
| Rust client against Pi4 service | Rust example sent `laser:false`, received status JSON | Confirms Rust control path works | Pass |

### Notes from Pi 4 validation

- The service used:

```text
galvo-node --mode system --backend hw --listen 0.0.0.0:9001 --clock system --status-interval-ms 50 --target-age-ms 3000 --no-estop
```

- The old `laser-node.service` was stopped and disabled so both services do not compete for DAC and GPIO12.
- Physical GPIO17 emergency-stop wiring is deferred. The default software polarity is fail-safe: floating/open reads as pressed.
- Full LinuxPTP integration has not been installed/configured on the Pi 4 bench yet.
- Repeated stale-target messages were observed in the running service logs when sender and Pi clocks differed significantly.

---

## 6. Earlier `laser-node` ALSA/GPIO performance evidence

These are historical hardware measurements for the original ALSA/GPIO actuator. They are relevant because `galvo-node` reuses that actuator core.

| Test | Command or scenario | Result | Notes |
|---|---|---|---|
| ALSA underrun bench | `scripts/bench-underrun.sh 384000:64:2:1:50`, demo traffic, 300 s | **Pass** | 0 underruns, 0 short writes, about 16.7 % CPU |
| Single-connection soak | `scripts/soak.sh`, about 3000 setpoints, 60 s | **Pass** | 0 underruns, about 15.5 % CPU |
| Harsh client soak | `scripts/soak.sh HARSH=1`, one client process per setpoint, 105 s | **Pass** | 0 underruns, about 15.3 % CPU |
| No-realtime fallback ring | 256-frame period, 4 periods, 300 s | **Pass** | 0 underruns, about 7.1 % CPU |
| Tight ring without realtime | Default tight ring without `SCHED_FIFO`, 300 s | **Known limitation** | 8 underruns and 6 short writes; shows why wider fallback ring exists |

---

## 7. Manual helper tests

| Helper | Purpose | Result | Notes |
|---|---|---|---|
| `scripts/test-galvo-loopback.sh` | Local sim UDP target/status loopback | Pass | Target applied, status shows `laser_on: true` |
| `scripts/test-galvo-periodic.sh` | Local periodic `GalvoStatus` receiver test | Pass | Status peer received increasing sequence numbers |
| `scripts/send-galvo-target-stream.sh` | Manual UDP target stream helper | Used successfully during Pi 4 validation | Useful for checking target-age behavior and status replies |
| `scripts/galvo-control-gui.py` | Manual PC control/status GUI | Used for manual control; socket-address issue fixed | GUI sends `Target` and displays `GalvoStatus` |
| C example | Minimal C UDP client | Pass | Compiles; sends `Target` and prints status |
| Rust example | Minimal Rust UDP client | Pass | Compiles; sends `Target` and prints status |

---

## 8. Test status summary

| Area | Status | Meaning |
|---|---|---|
| Rust safety logic | **Green** | Target validity, kill switch, clamping, monitor counters, and status JSON are covered |
| UDP protocol | **Green** | JSON target/status exchange works locally and was observed against Pi 4 |
| Clock abstraction | **Green for PTP-file mode** | Offset file mode works, but real LinuxPTP setup is not yet integrated |
| ALSA/GPIO actuator | **Green** | Core ramp/edge behavior has unit tests and historical Pi 4 evidence |
| Pi 4 manual control | **Green for basic control** | C/Rust/GUI clients can control and read status |
| Physical e-stop | **Partially validated** | GPIO polarity/open-wire behavior is validated, physical switch is not wired yet |
| Full M3 integration | **Open** | Session id, setup revision, arming epoch, validity stamps, MonitorMessage, heartbeat/watchdog still missing |
| Long Pi 4 load timing | **Open** | No full 10-minute GalvoNode target-load soak/WCET run yet |

---

## 9. Recommended next test set

1. Re-run Pi 4 validation after reconnecting:
   - `cargo test --workspace`
   - `cargo build --release --workspace`
   - `scripts/install-galvo-service.sh`
   - `scripts/test-galvo-loopback.sh` on Pi 4

2. Wire and test physical GPIO17 e-stop:
   - pressed state blocks target
   - released state allows target
   - open/floating wire remains fail-safe

3. Restore the stricter target-age guard:
   - fix PC/Pi clock synchronization first, then remove the bench value `--target-age-ms 3000`
   - test with the intended value, normally 200 ms or less, and verify stale rejects appear when expected

4. Configure LinuxPTP:
   - control-node as grandmaster or time source
   - Pi 4 PTP client
   - PTP offset file or integrated PTP clock backend
   - verify `clock_valid: true` and offset within the 0.5 ms sync requirement

4. Run longer GalvoNode soak:
   - send targets at 10 Hz or 100 Hz for 10 minutes
   - monitor underruns, short writes, stale rejects, CPU, memory, and status sequence gaps
   - record WCET high-water marks

5. Add higher-level integration tests:
   - session handling
   - arming epoch
   - setup revision
   - MonitorMessage payloads
   - heartbeat/watchdog behavior
   - end-to-end status supervision
