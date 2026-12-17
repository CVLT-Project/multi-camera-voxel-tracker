# `tests` package

All tests use Python `unittest` and synthetic data; they are organized by the runtime package they
exercise. The suites cover contracts and algorithmic behavior as well as end-to-end UDP/lockstep
flows. They do not require camera or galvo hardware.

Run all tests from `src/`:

```bash
python -m unittest discover -s tests -t . -p "test_*.py" -v
```

Run one domain by changing `-s tests/<domain>` to `common`, `camera`, `control` or `monitor`.
Tests needing image processing require the optional `camera` dependencies (`numpy` and
`opencv-python`). `tests/control/test_deploy_ptp_master.py` checks deployment artifacts in the
repository root; it does not operate a PTP network.

## Test modules

| File | Coverage |
| --- | --- |
| `__init__.py` | Root test package marker. |

### `tests/common/`

| File | Coverage |
| --- | --- |
| `__init__.py` | Test package marker. |
| `fixtures.py` | Shared camera calibration, setup revision, message and configuration fixtures used across suites. |
| `test_clock_status.py` | PTP `pmc` parsing, command/socket selection, synchronization rules, shared clock reads and poller process behavior. |
| `test_config.py` | Valid config loading plus malformed files, required/unknown keys, value ranges/types, cross-field rules and setup-item selection. |
| `test_contracts.py` | Camera-to-control, control-to-galvo and galvo-to-control message contract round trips. |
| `test_event_log.py` | JSONL event output, non-blocking/drop behavior and bounded-log preservation of safety events. |
| `test_geometry.py` | Cube containment, clamping and line-distance calculations, including invalid dimensions. |
| `test_messages.py` | Message encode/decode round trips, schema and size limits, integer/string handling, non-finite rejection and invalid payload handling. |
| `test_monitor_link.py` | Monitor push payloads, rate limiting, non-blocking behavior, disabled mode, diagnostics and image policy. |
| `test_node_config.py` | Deployment network-plan validation and safe TOML address/monitor-host substitution. |
| `test_node_health.py` | Health sample fields, software revision and clock step/stall reporting. |
| `test_rt_loop.py` | Slot pacing, overrun behavior, execution-time statistics, second marks, GC handling and real/sim clock execution. |
| `test_sequence.py` | Sequence wraparound, session adoption/retirement and malformed sequence inputs. |
| `test_setup_identity.py` | Setup-revision reproducibility/change detection and validation/storage of camera and galvo calibration. |
| `test_sim_clock.py` | Deterministic time advance, monotonic/boottime relation and sync thresholds. |
| `test_udp_link.py` | Latest-message draining, send/receive, sequence/session rejection, socket buffering and bounded bursts. |
| `common/data/` | Valid configuration/profile/marker fixtures and recorded PTP response fixtures; see below. |

### `tests/camera/`

| File | Coverage |
| --- | --- |
| `__init__.py` | Test package marker. |
| `helpers.py` | Camera profile/map/config/setup builders, ephemeral UDP peers and a recording monitor double. |
| `test_calibrator_and_pose.py` | ArUco startup calibration success/failure, pose drift detection, worker-process behavior and retry until markers appear. |
| `test_camera_contracts.py` | Camera observation/calibration contracts and shared calibration identity in synthetic scenarios. |
| `test_camera_model.py` | Distorted camera projection/ray round trip and sphere intersection. |
| `test_camera_node_e2e.py` | Simulated camera node startup, calibration/stream/sync/movement, UDP faults/restarts, runtime stamps, monitoring and reference-data workflow. |
| `test_detector.py` | Ball/spot detection, distractors/marker regions, rolling-shutter rectification and image fault cases. |
| `test_generate_markers.py` | Marker orientation labeling and generated PDF/PNG marker detection/print layout. |

### `tests/control/`

| File | Coverage |
| --- | --- |
| `__init__.py` | Test package marker. |
| `helpers.py` | Control configuration/setup/calibration, fake camera observations, event log and simulated clock builders. |
| `synthetic_cameras.py` | Three-camera synthetic camera participants used to drive control tests on a shared clock. |
| `test_chain_and_recording.py` | Stage-delay attribution/windows and deterministic decision replay from the session recorder. |
| `test_control_node.py` | Control targets per slot, UDP node simulations, three-view tracking, replay determinism, path/rest-position behavior and camera faults. |
| `test_deploy_ptp_master.py` | Control-master/camera-slave PTP and systemd configuration consistency and CLI compatibility. |
| `test_effect_end_to_end.py` | Spot/ball aiming, hit/run scoring, aiming alarm/measurement mode and watchdog behavior end to end. |
| `test_effect_supervisor.py` | Spot geometry, hit timing, off-laser checks, aiming-error persistence, watchdog and calibration scan cases. |
| `test_fusion.py` | Multi-view triangulation and reprojection vote, motion compensation, outlier/no-fix cases and predictor response. |
| `test_galvo_calibration.py` | Scan geometry/search success/failure, stored-model bypass, check points, aborts and aiming-measurement behavior. |
| `test_galvo_model.py` | Mirror-command beam geometry, limits, initial model fitting and minimum calibration data. |
| `test_galvo_node_sim.py` | Simulated target application timing, clamping/rate, timeout/epoch behavior and status messages. |
| `test_modes_end_to_end.py` | Startup scan/arming, kill-switch abort and repeated scan failures transitioning to safe state. |
| `test_plain_camera.py` | Float-only ray/projection equivalence with the shared camera model and parallel-ray handling. |
| `test_run_scorer.py` | Run start/end, hit rate, laser-off miss, abort, release conditions and rest-position tracking. |
| `test_targets_and_modes.py` | Target timestamps/commands and mode readiness, scanning, degraded views, dry-run, kill-switch, latch and fault rules. |
| `test_validity_gate.py` | Calibration acceptance and per-camera observation validity, timestamp boundaries and status. |

### `tests/monitor/`

| File | Coverage |
| --- | --- |
| `__init__.py` | Test package marker. |
| `helpers.py` | Encoded monitor messages, status/health/image fixtures, fake server feeder and shared configs. |
| `test_acceptance.py` | Monitor isolation from control decisions, traffic budget and dry-run visibility. |
| `test_camera_to_monitor.py` | Camera status/image feed and presentation on the monitor. |
| `test_control_galvo_view.py` | Control/galvo view composition, run/event ordering and highlight behavior. |
| `test_cross_node.py` | Cross-node protocol/timing plausibility, message loss/supersession, camera freshness and target/galvo rates. |
| `test_laptop_chain.py` | Laptop-side stage reconstruction, run windows, session reset, refresh cadence and incident attribution. |
| `test_monitor_server.py` | UDP decoding, latest state, stale/incomplete nodes, clock/setup/version highlights, incidents, images, session-file policy and HTTP view. |
| `test_overlay.py` | Camera projection, calibration/frame matching, slot-time selection and stale/missing-state behavior. |
| `test_plausibility.py` | Healthy and faulty observations, stage budgets, timestamp ordering, clock offset and frame rate checks. |
| `test_world_to_monitor.py` | Simulated world/dashboard integration, fused overlays, recomputed chain and incident agreement. |

## Test data and helpers

| Path | Contents |
| --- | --- |
| `common/data/camera_profile.json` | Test copy of the camera profile. |
| `common/data/config_valid.toml` | Minimal valid installation config used by config, setup and node tests. |
| `common/data/marker_map_400mm.json` | Test copy of the measured 400 mm marker map. |
| `common/data/fake_pmc.py` | Tiny fixture process that responds to requested `pmc` object queries using a selected case directory. |
| `common/data/pmc/README.md` | Explains fixture provenance, linuxptp query format and how `fake_pmc.py` selects a case. |
| `common/data/pmc/grandmaster/PORT_DATA_SET` | `PORT_DATA_SET` response fixture for a grandmaster. |
| `common/data/pmc/grandmaster/TIME_STATUS_NP` | `TIME_STATUS_NP` response fixture for a grandmaster. |
| `common/data/pmc/no_gm/PORT_DATA_SET` | `PORT_DATA_SET` response fixture when no grandmaster is present. |
| `common/data/pmc/no_gm/TIME_STATUS_NP` | `TIME_STATUS_NP` response fixture when no grandmaster is present. |
| `common/data/pmc/slave_locked/PORT_DATA_SET` | `PORT_DATA_SET` response fixture for a synchronized slave. |
| `common/data/pmc/slave_locked/TIME_STATUS_NP` | `TIME_STATUS_NP` response fixture for a synchronized slave. |
| `common/data/pmc/uncalibrated/PORT_DATA_SET` | `PORT_DATA_SET` response fixture for an uncalibrated slave. |
| `common/data/pmc/uncalibrated/TIME_STATUS_NP` | `TIME_STATUS_NP` response fixture for an uncalibrated slave. |

The general architecture and package entry points are in [../README.md](../README.md). Individual
runtime implementation guides are adjacent to their packages.
