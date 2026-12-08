---
stage: synthesis
owner: build-synthesis
status: in_progress
revision: 7
created: 2026-12-05T10:03
updated: 2026-12-08T13:10
input: VLT/20-concept.v2.md@1 (version 0.2), VLT/20-concept.v3.md@1 (version 0.3), VLT/20-concept.v4.md@2 (version 0.4), VLT/20-concept.v5.md@2 (version 0.5), CONTEXT.md, decisions/, test_tooling.md@7, deployment.md@2
feature: VLT
git: yes
---

# VLT Synthesis — Test Concept, Slice Log, Gap Analysis

_Sections 13–16 of the MANIFEST document structure plus the slice log. Written before the first line of product code (Section 13), updated after every slice (slice log), closed by the gap analysis (Section 14)._

_Scope of this revision: the control team's share of S1. That is the shared package `src/common/` (§11.8: every `common/` module except `camera_model`, `galvo_model` and `trace_pin`), plus `common/geometry.py`, its unit and contract tests and the project file `src/pyproject.toml`. The rest of S1 (ControlNode, Replay, integration with `CameraNodeSim` and `GalvoNodeSim`) follows in later blocks of this file. The camera team's standalone copies under `Camera_Node/common/` (branch `vlt/camera-synthesis`, PR #27) were reviewed on 2026-12-05 and serve as a reference only. Modules that match the concept are taken over (`messages`, `sequence`, `sim_clock`). The rest are rebuilt against §11, see the review findings below._

_Scope of revision 3: the camera team's code (S1 camera part, S2 and S4 on `SimFrameSource`, branch `vlt/camera-synthesis`) moved into `src/` on this shared package, and two interface additions to `common/` approved by the control team (`ClockStatus.boottime()`, `RtLoop.run_paced()`). See *Camera code on the shared package* in §13 and the slice block *S1/S2/S4 camera part* below._

## 13. Test Concept & TDD Contract

### Design choices inside the concept (stated, not silently picked — RULES §10.1)

| # | Point the concept leaves open | Choice for synthesis | Why |
| --- | --- | --- | --- |
| D-1 | Several message types arriving at one receiver | One `StateLink` (one socket, one port) per expected message type. The control node binds one port for Observation and one for CameraCalibration. `drain(expected)` counts any other `type` as `Rejected('field')`. | §11 specifies `drain(expected)` on one socket. With two types on one port, every drain consumes and loses the other type (review finding #1). Port numbers are installation configuration. |
| D-2 | CameraCalibration has no sequence number | `StateLink` keeps the newest CameraCalibration per sender. It rejects one whose `session_id` differs from the sender's session as already adopted by the Observation link (shared `SequenceTracker` instance). Before the first Observation it accepts any session. | Partial answer to review finding #2. The complete rule (revocation of a moved camera) is OQ-18 → recorded as discovered, see *Requirements discovered*. |
| D-3 | How ClockStatus reads ptp4l | One long-lived `pmc` process in interactive mode (stdin/stdout, management socket kept open), driven by a helper `multiprocessing.Process`. The results go to the loop through shared memory (`multiprocessing.Array`, single writer, sequence counter for torn-read detection). | §11: "helper process, shared memory"; §12 NF-VLT-33: "no threads share state inside a loop process". One exec instead of 50 per second. |
| D-4 | Helper processes of EventLog and MonitorLink | `multiprocessing.Process` plus a bounded `multiprocessing.Queue` with `put_nowait`. No other threads in the loop process apart from the queue's own feeder thread. | §11 EventLog / MonitorLink text; §12 NF-VLT-33. |
| D-5 | Config defaults | A key with a default in §10 or a value in §11.2 gets that default. A key that §10 marks *open* or *measured by hand* (`cube_size_mm`, `rest_position_mm`, `ball_radius_mm`, `kill_switch_gpio` on the galvo node) is required, and a missing one raises `ConfigError`. Unknown keys raise `ConfigError`. | F-VLT-24: a missing file or value must produce a specific diagnostic, not a silent value. |
| D-6 | Per-node keys and `setup_revision` | A node section (`[camera0]` … `[galvo]`) may hold only keys from a fixed per-node list (addresses, ports, `camera_id`, `trace_pin`, `kill_switch_gpio`, `store_images`). Any other key there raises `ConfigError`. The hash covers only the shared keys, so every node computes the same `setup_revision`. | §12 F-VLT-24 row: "per-node keys excluded from the hash"; review finding #7. |
| D-7 | `monitor_host` format | `"host:port"` string, as in §10. | §10. |
| D-8 | CameraCalibration marker limits | `marker_count` 4–50, unique `marker_ids` 0–49 (DICT_4X4_50), `marker_count` = number of IDs. | F-VLT-12 (≥ 4 markers). The machine-readable schema (8–18, IDs 0–17) is from the 800 mm setup and stale (A-4, see *Requirements discovered*). |
| D-9 | Clock counters for F-VLT-37 | `NodeHealth` reads the frequency correction through `adjtimex` (ctypes, Linux) and counts shared-clock steps from the shared-minus-monotonic difference (step = change > 1 ms between two samples). | F-VLT-37 asks for "stepped or stopped since start"; §10 lists the clock counters. |
| D-10 | TracePin for `RtLoop` | `RtLoop` takes an optional `trace_pin` argument and calls `second_mark()` at the first slot of every full shared-clock second. `TracePin` belongs to the laser team; until it exists, tests pass a recording fake with the §11 interface. | §11 TracePin: "called by RtLoop". |
| D-11 | Test runner | Python standard library `unittest`, no installs. | No test runner exists yet (`test_tooling.md`). Same runner as the camera team, so the suites can merge. |
| D-12 | Python version | Code runs on Python ≥ 3.11 (Raspberry Pi OS Bookworm, `tomllib`). | Target OS from §6. |
| D-13 | Receiving several message types on one port (monitoring laptop) | `MessageCodec.decode(data, expected=None)` decodes by the `type` field; the node loops keep the strict `expected` form. | MonitorMessages and the mirror stream arrive on one port at the laptop (§11 MonitorLink); added 2026-12-05 after the user's question about the monitor. |
| D-14 | A late datagram from before a sender's restart | `SequenceTracker` remembers the last 8 sessions a sender has left; a datagram of such a session is `OLDER`, not a new session. | F-VLT-23: "messages from before the sender's restart" can't update the accepted state. Without it, a late old-session datagram replaced the newer one (found while writing `test_restart_is_reported`). |
| D-15 | Keys that are not part of `setup_revision` | Shared keys that change no measured or derived data are excluded from the hash: `dry_run`, `record_session`, `monitor_host`, `monitor_image_rate_hz`, `monitor_image_size`, `store_images`, `log_max_mb`, `addresses`, `ports`. | Otherwise a different laptop address or switching recording on would invalidate stored calibrations (galvo calibration file, F-VLT-24). |
| D-16 | Node addresses and ports | Shared tables `addresses` (all five nodes, IPv4, required) and `ports` (`observation`, `calibration`, `target`, `galvo_status`; defaults 5010, 5011, 5020, 5030; distinct). | NF-VLT-28 static addresses; D-1 needs one port per message type. The concept names no keys for them. |

### Unit tests per module

All tests live in `src/tests/common/`, one file per module.

| Module | Test | Input → expected | Requirement |
| --- | --- | --- | --- |
| `common/messages.py` | `test_roundtrip_all_types` | One valid message per type, built from the §11.1 examples → `encode` → `decode` gives an equal object; int64 fields are decimal strings on the wire | F-VLT-23, NF-VLT-27 |
| `common/messages.py` | `test_examples_from_concept_decode` | The §11.1 JSON examples verbatim → decoded without rejection | F-VLT-23, F-VLT-25 |
| `common/messages.py` | `test_rejections` | Malformed JSON, not an object, wrong `type`, `schema_version` 2, missing field, extra field, int64 as a number, NaN/∞, Observation > 1400 B, MonitorMessage > 60 000 B, `camera_id` 3 → `Rejected` with the matching reason; never raises | F-VLT-23 |
| `common/messages.py` | `test_calibration_marker_limits` | 3 markers → rejected; 4 markers on IDs 0–49 → accepted; duplicate ID or count ≠ len(ids) → rejected | F-VLT-12, F-VLT-23 |
| `common/messages.py` | `test_encode_size_limit_raises` | Oversized message → `ValueError` on `encode` | NF-VLT-27 |
| `common/sequence.py` | `test_order_with_wrap` | last = 2³²−3, then 2³²−1, 0, 5 → NEWER each; 5 again → DUPLICATE; 4 → OLDER; last + 2³¹ → INVALID | F-VLT-23 |
| `common/sequence.py` | `test_session_adoption` | New `session_id` → NEW_SESSION, order restarts from its seq; state unchanged on DUPLICATE/OLDER/INVALID | F-VLT-17, F-VLT-23 |
| `common/udp_link.py` | `test_drain_keeps_newest_per_sender` | 5 Observations of one camera in a burst + 1 of another → one message per sender, the newest | NF-VLT-27, F-VLT-23 |
| `common/udp_link.py` | `test_drain_rejects_and_counts` | Duplicate, older, malformed, wrong type → not in `latest`, each counted in `rejected` by reason | F-VLT-23 |
| `common/udp_link.py` | `test_two_links_two_types` (D-1) | Observation and CameraCalibration sent to their two ports → each link returns its type, nothing lost | F-VLT-23, F-VLT-44 |
| `common/udp_link.py` | `test_calibration_session_binding` (D-2) | Calibration from session A, then Observation adopts session B, then late calibration from A → rejected `session`; from B → kept | F-VLT-23, F-VLT-17 |
| `common/udp_link.py` | `test_send_never_blocks` | Unknown peer, oversized message → `send` returns False and counts; no exception | NF-VLT-27 |
| `common/udp_link.py` | `test_rcvbuf_set` | Socket `SO_RCVBUF` ≥ the requested size (kernel may double it) | NF-VLT-27 |
| `common/clock_status.py` | `test_parse_pmc` | Recorded `pmc` output (slave locked, uncalibrated, no grandmaster, garbage) → offset and lock state, or None | F-VLT-18, NF-VLT-24 |
| `common/clock_status.py` | `test_sync_rule` | Shared-memory sample: offset 0.4 ms age 50 ms → synced; offset 0.6 ms → not; age 120 ms → not; not locked → not | F-VLT-20, F-VLT-22, NF-VLT-24 |
| `common/clock_status.py` | `test_poller_process` | Helper process with a fake `pmc` script → `sync()` becomes synced within 100 ms; fake stops answering → unsynced after the age limit; `sync()` never blocks (< 1 ms) | F-VLT-22, NF-VLT-5 |
| `common/sim_clock.py` | `test_advance_step_sync` | `advance` moves both clocks; `step_shared` moves only shared; `set_sync(False)` → not synced; offset beyond limit → not synced | NF-VLT-22, F-VLT-20, F-VLT-22 |
| `common/config.py` | `test_load_valid` | Valid TOML for each node → values, defaults from §10/§11.2, `profile`, `dry_run`, `record_session` | F-VLT-24 |
| `common/config.py` | `test_range_and_type_errors` | Every key one step outside its range or wrong type → `ConfigError` naming the key | F-VLT-24, NF-VLT-10 |
| `common/config.py` | `test_required_keys` (D-5) | Missing `rest_position_mm`, `cube_size_mm`, `ball_radius_mm`, galvo `kill_switch_gpio` → `ConfigError` | F-VLT-24 |
| `common/config.py` | `test_cross_field_rules` | age + lead > horizon; expiry > `laser_timeout_ms`; start ≤ end amplitude; rest position outside the cube → `ConfigError` with the rule | F-VLT-24 |
| `common/config.py` | `test_demo_profile_fixed` | Demo profile with 80/50 thresholds, timeout ≠ 100 ms, or clock limit > 0.5 ms → `ConfigError`; test profile accepts them | F-VLT-24, F-VLT-33 |
| `common/config.py` | `test_node_sections` (D-6) | Shared key in a node section, unknown key → `ConfigError` | F-VLT-24 |
| `common/setup_identity.py` | `test_revision_same_on_every_node` | Same file loaded as camera0, control and galvo → identical 64-hex `setup_revision`; changing a shared key, the marker map or the camera profile changes it; a per-node key does not | F-VLT-24 |
| `common/setup_identity.py` | `test_store_and_load_calibration` | `store()` writes atomically and returns `calibration_id` = SHA-256 of the canonical content; `load_camera_calibration` gives the same object | F-VLT-24, F-VLT-44 |
| `common/setup_identity.py` | `test_load_rejects` | Missing file, corrupt JSON, wrong `camera_id`, other `setup_revision`, wrong `profile_id` (image mode), non-finite value, tampered content (`calibration_id` ≠ hash) → `SetupError` with file and reason | F-VLT-24 |
| `common/geometry.py` | `test_contains_clamp_distance` | Points inside, on the face, outside on one and three axes → `contains`, `clamp`, `outside_distance` exact | F-VLT-9, F-VLT-26 |
| `common/geometry.py` | `test_point_line_distance` | Known point/line pairs, point on the line, degenerate line → exact distance; degenerate line raises `ValueError` at the call | F-VLT-6 |
| `common/event_log.py` | `test_writes_jsonl` | 3 events → 3 JSON lines with shared time, monotonic time, kind and fields, written by the writer process | F-VLT-29 |
| `common/event_log.py` | `test_never_blocks_and_counts_drops` | Writer process stopped (SIGSTOP), 10 000 events → every `event()` < 1 ms, `dropped` > 0; after SIGCONT a `log_dropped` line with the count | F-VLT-29, NF-VLT-6 |
| `common/event_log.py` | `test_size_bound_keeps_safety_events` | `max_mb` reached → plain events not written, mode/safety events still written | F-VLT-29 |
| `common/monitor_link.py` | `test_push_sends_monitor_message` | `push('status', …)` → UDP datagram at `monitor_host`, valid MonitorMessage, `monitor_seq` +1 per message | F-VLT-34, NF-VLT-11 |
| `common/monitor_link.py` | `test_mirror_bytes_identical` | `push('mirror', encoded_target)` → the same bytes arrive | NF-VLT-29 (mirror stream, §11.7) |
| `common/monitor_link.py` | `test_never_blocks` | Sender process stopped (SIGSTOP), 10 000 pushes → each < 1 ms, drops counted, loop memory bounded | NF-VLT-6, NF-VLT-7 |
| `common/monitor_link.py` | `test_rate_limits` | 100 status pushes in 1 s → ≤ 20 sent; image pushes above `monitor_image_rate_hz` → dropped and counted; image > 40 kB base64 → dropped and counted | NF-VLT-8 |
| `common/monitor_link.py` | `test_diagnostics_summary` | Events and a latch pushed → every 1 s one `diagnostics` message with state, last 20 entries and counts since start | F-VLT-40 |
| `common/monitor_link.py` | `test_disabled_without_host` | No `monitor_host` → no process started, `push` returns at once | NF-VLT-7 |
| `common/node_health.py` | `test_sample_fields` | `sample()` → every `health` field of §11.1 present; CPU in % of the node; clock counters filled | F-VLT-37, NF-VLT-19 |
| `common/node_health.py` | `test_clock_step_detected` (D-9) | SimClock `step_shared(5 ms)` between two samples → `steps` +1 | F-VLT-37 |
| `common/rt_loop.py` | `test_slots_on_grid` | SimClock-driven loop, 10 ms period, 5 ms phase → `t_slot` on the grid, `slot_index` consecutive | NF-VLT-33 |
| `common/rt_loop.py` | `test_overrun_skips_not_queues` | Step that takes 25 ms once → `overruns` +1, next slot is the next grid point (2 slots skipped, none run late in a row) | NF-VLT-33, NF-VLT-18 |
| `common/rt_loop.py` | `test_stats_and_histogram` | Known step durations → `wcet_hwm_ns`, `late_hwm_ns`, histogram counts | NF-VLT-33 |
| `common/rt_loop.py` | `test_second_mark` (D-10) | Loop across 3 full seconds → `second_mark()` called 3 times, at the first slot of each second | NF-VLT-29, NF-VLT-5 |
| `common/rt_loop.py` | `test_gc_disabled_in_loop` | Inside `step` `gc.isenabled()` is False; restored after the loop | NF-VLT-33 |

### Integration tests (end to end)

| Scenario | Path through the system | Synthetic input | Expected | Requirements |
| --- | --- | --- | --- | --- |
| Contract test, camera → control | `MessageCodec.encode` → UDP loopback → `StateLink.drain` (Observation port, CameraCalibration port) | Three senders, bursts, duplicates, reordering, restart with a new session, malformed and oversized datagrams | Only the newest valid message per sender; every bad input counted by reason; memory bounded (`rcvbuf`) | F-VLT-23, F-VLT-17, NF-VLT-27 |
| Contract test, control ↔ galvo | Target and GalvoStatus over loopback `StateLink` | The same faults | The same | F-VLT-23, F-VLT-25 |
| Setup agreement | `Config.load` + `SetupIdentity` for all five nodes from one installation file | One file with node sections | Five identical `setup_revision` values | F-VLT-24 |

The S1 end-to-end run (CameraNodeSim × 3 → ControlNode → GalvoNodeSim) is planned in the next block, with the control node.

### Synthetic test data strategy

- **Messages:** builders in `src/tests/common/fixtures.py` produce one valid message per type, taken from the §11.1 examples. Each fault case is a small change to one of them. No random data. Where order matters (sequence wrap), the values are listed in the test.
- **Configuration:** `src/tests/common/data/config_valid.toml`, `marker_map_400mm.json` (12 markers on 3 planes, ADR-VLT-026 geometry) and `camera_profile.json` (VLT-CAM-1) are versioned in the repo. Invalid variants are made in the test by changing one key.
- **ptp4l:** recorded `pmc` answers as text files in `src/tests/common/data/pmc/`. A small fake `pmc` script (Python, reads stdin, answers from a file) stands in for the real one in the poller test.
- **Golden values:** the §11.1 examples are the golden wire format. `setup_revision` is not frozen as a golden value, since it changes with any data file. The test checks equality across nodes and a change on any input instead.

### CI constraints

- No LLM, no network beyond `127.0.0.1` loopback, no hardware, no root. SCHED_FIFO and core pinning are tried and their failure is reported in `LoopStats`, not raised.
- Run from the repository root: `python3 -m unittest discover -s src -t src -p "test_*.py"`.
- No time-based sleeps beyond 1 s per test. Clock-dependent logic runs on `SimClock`. The whole suite stays < 30 s.
- Only the Python standard library at runtime of `common/`; NumPy is not needed here.

### Test coverage matrix

Only the requirements this block touches. The full matrix grows with each block.

| Requirement | Test(s) | Untested — justification |
| --- | --- | --- |
| F-VLT-12 (marker limits on the wire) | `test_calibration_marker_limits` | Calibration itself: camera team, S4 |
| F-VLT-17 (session adoption) | `test_session_adoption`, `test_calibration_session_binding` | Rejoin of a real camera: S2 |
| F-VLT-18 / F-VLT-20 / F-VLT-22 / NF-VLT-24 (clock part) | `test_parse_pmc`, `test_sync_rule`, `test_poller_process`, `test_advance_step_sync` | Real ptp4l accuracy: S2 bench |
| F-VLT-23 | messages, sequence, udp_link tests, contract tests | — |
| F-VLT-24 | config and setup_identity tests, setup agreement | Arming refusal on mismatch: S4/S5 (ModeMachine) |
| F-VLT-25 (GalvoStatus format) | `test_roundtrip_all_types`, `test_examples_from_concept_decode` | Rates: laser team, S3 |
| F-VLT-29 | event_log tests | Which events each node logs: S5 |
| F-VLT-37 | node_health tests | Display: S7 |
| F-VLT-40 | `test_diagnostics_summary` | Late-connect display: S7 |
| F-VLT-6, F-VLT-9, F-VLT-26 (geometry part) | geometry tests | Use in EffectSupervisor/TargetGuard: S5/S6 |
| NF-VLT-6, NF-VLT-7, NF-VLT-8 | event_log and monitor_link tests | 10-min traffic measurement: S7/S8 |
| NF-VLT-19 | `test_sample_fields` | Limits on the Pi: S8 |
| NF-VLT-22 | SimClock tests | Replay: next block |
| NF-VLT-27 | udp_link tests | Load at peak: S8 |
| NF-VLT-33 | rt_loop tests | WCET on target: S8 |

### Test & debug tooling

→ project-wide register `../test_tooling.md` (read before writing any tool; register in the same commit). This block adds: the unittest runner command and the fake `pmc` script.

### Camera code on the shared package (revision 3)

Tests live in `src/tests/camera/`; they need `numpy` and `opencv-python` (extra `camera` of `src/pyproject.toml`). Shared fixtures: `src/tests/camera/helpers.py` (installation files of `src/config/`, the control node's two camera ports as loopback `StateLink`s sharing one `SequenceTracker`, and a recording stand-in with the `MonitorLink` interface).

| Module | Test | Input → expected | Requirement |
| --- | --- | --- | --- |
| `common/clock_status.py` | `test_clocks` (extended) | `boottime()` monotonic and ≥ `mono()` | F-VLT-43 (timestamp mapping), ADR-VLT-020 |
| `common/sim_clock.py` | `test_boottime_follows_mono` | `boottime()` = mono + fixed offset; `step_shared` never moves it | NF-VLT-22 |
| `common/rt_loop.py` | `RtLoopPacedTest` (5 tests) | one step per input, `None` skipped, `StopIteration` ends; execution time excludes the wait; step > period → overrun; second mark after the first step of each second (≤ one input period late); GC off inside | NF-VLT-33, NF-VLT-29 |
| camera sender contract | `test_camera_contracts.py` | Observation (with and without ball/spot) and CameraCalibration round-trip through the shared codec ≤ 1400 B; Scenario calibrations carry `SetupIdentity.calibration_id` | F-VLT-23, F-VLT-24 |
| `common/camera_model.py` | `test_camera_model.py` | project → ray round trip with distortion; sphere hit | F-VLT-3, F-VLT-6, F-VLT-12 |
| `camera/detector.py` | `test_detector.py` | rendered frames: ball/spot/faults, marker regions without ball, ball in front of a marker (ADR-VLT-028), rolling-shutter rectification | F-VLT-1, F-VLT-2, F-VLT-43, NF-VLT-17 |
| `camera/calibrator.py`, `pose_checker.py` | `test_calibrator_and_pose.py` | 3 cameras ≤ 0.5 px; too few markers / one plane / timeout; > 2 px shift; worker process | F-VLT-12 |
| `common/config.py` (v4) | `test_config.py` (extended) | the three camera keys default to 10 s / 0.5 px / 500 ms; out of range or wrong type → `ConfigError`; timeout and announce period outside `setup_items`, reprojection limit inside | F-VLT-12, F-VLT-24 |
| `tools/generate_markers.py` | `test_generate_markers.py` | PDF/PNG sheets detect upright, labels match planes | F-VLT-12 (S4 markers) |

| Scenario | Path | Expected | Requirements |
| --- | --- | --- | --- |
| CameraNode loop | `SimFrameSource` + `SimClock` → `CameraNode` → observation port and calibration port | CameraCalibration only on the calibration port, Observations only on the observation port (D-1); sync flag; missing timestamp dropped; `camera_moved` ≤ 1 s; images ≤ 320 × 240 and ≤ 40 kB; one mirror per sent message | F-VLT-1, F-VLT-2, F-VLT-12, F-VLT-20, F-VLT-23, F-VLT-43, NF-VLT-8 |
| Restart | two CameraNode instances, one control receiver | new session adopted; the new session's calibration accepted after its Observation (D-2) | F-VLT-17, F-VLT-23, F-VLT-44 |
| `--sim` CLI | `camera.camera_node.main` | runs; stored calibration passes `SetupIdentity.load_camera_calibration` | F-VLT-24, F-VLT-12 |
| Camera keys (v4) | `CameraNode` built from a `Config` with non-default camera keys | calibration timeout, Calibrator reprojection limit and announce period follow the keys | F-VLT-12, F-VLT-24 |
| Paced run | `CameraNode.run()` on `RtLoop.run_paced` | 20 frames → 20 steps, 20 Observations | NF-VLT-33 |
| Real MonitorLink | CameraNode → `MonitorLink` → loopback "laptop" socket | MonitorMessages `status`, `image` with node `camera0` and the node session; mirrored Observation | F-VLT-34, F-VLT-38, NF-VLT-11 |
| CameraNodeSim | `Scenario` → `CameraNodeSim` → both ports | duplicates/corrupt rejected; no type mix-up; calibration accepted | NF-VLT-31, F-VLT-23 |
| Setup invalid, reference data, CN-T7 | `main` with a broken marker map; export/validate/replay; offset fit | `setup_invalid` logged, exit 2; 18 records; 2 ms bias detected | F-VLT-24, NF-VLT-21, F-VLT-43 |

### Monitor, S7 part 1 (revision 6)

_Decided by the user on 2026-12-08: S7 is built in two parts, the same way S1 was. Part 1 is built now, before the rest of S1, against the camera side that exists: `MonitorServer`, the dashboard, the stale flag, the sequence check of the monitor's own input, the session file, and the `PlausibilityChecker` checks that need only one camera node's data. Part 2 follows the control node (rest of S1). It covers the views and checks that need `slot`, `target_record`, `run_result` or ChainStats: overlays of the fused position (F-VLT-38), chain statistics (F-VLT-39), sent vs received across nodes, the ball-track checks, SessionRecorder and the replay acceptance. Branch `vlt/monitor`._

**Design choices (stated, not silently picked — RULES §10.1)**

| # | Point the concept leaves open | Choice for synthesis | Why |
| --- | --- | --- | --- |
| D-17 | Testing `MonitorServer` without sockets and real time | Two methods besides the §11 signature: `feed(data: bytes, t_arrival: MonoNs)` takes one datagram, and `view(t_now: MonoNs) -> dict` returns what the dashboard shows. `serve_forever()` only moves datagrams from the UDP socket to `feed` and `view` to HTTP. The HTTP handler is a small nested class (stdlib `http.server` needs a subclass). | §11 gives only `__init__` and `serve_forever`; a test that needs a socket and real seconds for the 2 s stale rule would be slow and flaky. Interface addition → concept revision (document first). |
| D-18 | Clock of the laptop | Arrival times, stale (2 s) and the 1 s windows use the laptop's local monotonic clock. Node times (`t_ns`, `t_exposure_ns`, …) are only compared with each other, never with the laptop. | The laptop is not a PTP node (§11.3); NF-VLT-7 forbids anything in the loop depending on it. |
| D-19 | Gaps in the monitor's own input | Per node and session: `monitor_seq` of MonitorMessages; per sender and message type: `frame_seq` of mirrored Observations, `seq` of mirrored Target and GalvoStatus (CameraCalibration has none). A gap marks that sender "monitor data incomplete" for 1 s from the last gap. A new session starts a new count and is no gap. While a sender is incomplete, its data is not given to `PlausibilityChecker`. | §11 MonitorServer and PlausibilityChecker: incomplete input is marked, its checks are skipped. `frame_seq` counts sent Observations without holes (`CameraNode`), so a hole is a loss on the way to the laptop. |
| D-20 | Worst pairwise offset (F-VLT-18) | max − min of the latest `clock_offset_ns` over the synchronized, non-stale nodes. Flagged above π = 2 × `clock_sync_limit_ms` (1 ms with the default 0.5). | F-VLT-18: π = 1 ms; NF-VLT-24 gives the per-node limit π/2 as the config key. |
| D-21 | Which limits the overview highlights (F-VLT-37) in part 1 | Per camera: `frame_rate_fps` < 80 (F-VLT-43); clock offset > `clock_sync_limit_ms` (NF-VLT-24); not synchronized; `reprojection_px` > `pose_check_max_error_px` (F-VLT-12); camera action high-water mark > 4 ms (§11.2 T1 stage 2). Across nodes: different `software_version` or `setup_revision`; worst pairwise offset > π; a node whose clock `steps` or `stopped` changed since its first health message. Each highlighted value is shown with its limit. | The limits that exist for the data part 1 receives. Control and galvo limits come with part 2. |
| D-22 | Dashboard technology | One static page `monitor/dashboard/index.html` with plain JavaScript and CSS, no framework, no external files (the demo network is isolated). The server pushes the whole view as one server-sent event every 250 ms; images go in the same event. The browser draws the camera's own detection (ball circle, spot cross) on the image. **Layout (agreed with the user on 2026-12-08 on a clickable mockup):** dark theme; sized for the monitoring laptop's free area (1920 × 1200 panel minus bar, gaps and borders ≈ 1876 × 1010 in the browser); a top bar that is always visible (mode, not-armed reason, latch, kill switch, one badge per node: ok / highlighted / stale with its age / not seen, worst clock offset with π, "monitor data incomplete"); four tabs. **Live:** the three camera images at 480 × 360 with the facts under each (calibration, pose check, frame rate, ball and spot, clock offset, each with its limit), a side panel for tracking and galvo/laser, a strip with the latest events and incidents. **Health:** one row per node, each value with its limit, red outside, amber where a node differs from the others, grey rows for stale nodes; a click on a badge opens the node's row. **Incidents & events:** incident list with node and check filters; per node the state and events since its start. **Chain statistics:** placeholder. Areas that need the control or galvo node are shown greyed out ("no control node") until part 2, so the layout does not change. | §11: "HTTP + server-sent events, stdlib only". 4 updates/s meets "at least once per second" (F-VLT-34/37) with margin. |
| D-26 | Configuration on the laptop | `MonitorServer` reads the installation file with `Config.load(path, "control")` and uses only shared keys (`clock_sync_limit_ms`, `pose_check_max_error_px`, `store_images`, `monitor_host`). | The laptop is not a node and has no section; the monitor belongs to the control team (§11.8). One file for the whole installation stays true. |
| D-23 | Ports (confirmed by the user 2026-12-08) | UDP: the port part of `monitor_host`, bound on all interfaces of the laptop (5040 in `config.toml`). HTTP: `127.0.0.1:8080`, local browser only, so the dashboard is not served to the demo network. | port-map.md: 5040/8080 to be settled in S7. Loopback HTTP keeps the laptop from offering a service to the nodes' network (NF-VLT-10). |
| D-24 | Session file | One JSON-lines file per server start in a session folder (`--session-dir`, default `monitor_sessions/`): every received datagram except `image` with its arrival time, and every incident. Images are never written unless `store_images` is true (then as separate JPEG files next to it). | §11 MonitorServer: "saves the mirror stream, incidents and chain statistics per session as a file (no images)"; NF-VLT-11. Chain statistics: part 2. |
| D-25 | Part-1 plausibility checks (single camera node) | `timestamp_order` (`t_exposure ≤ t_readout ≤ t_detected ≤ t_sent`); `time_backwards` (`t_exposure_ns` earlier than the previous one of the same session); `camera_input` (`t_readout − t_exposure` > 6 ms, T1 stage 1 readout part); `camera_action` (`t_sent − t_readout` > 4 ms, T1 stage 2 WCET); `clock_offset` (\|`clock_offset_ns`\| > `clock_sync_limit_ms`); `frame_rate` (< 80 Observations in a 1 s arrival window, checked once per second per camera; a pause > 1 s between two arrivals starts a new window instead, because a sender that stops is the stale rule's case). Limits come from the `wcet` argument and `Config`. | §11 PlausibilityChecker lists these among its checks; the cross-node ones need part 2. |

**Unit tests** — `src/tests/monitor/`, standard library only (the laptop does not need NumPy or OpenCV in part 1).

| Module | Test | Input → expected | Requirement |
| --- | --- | --- | --- |
| `monitor/monitor_server.py` | `test_latest_per_node_and_kind` | status, health and image of `camera1` fed → `view` holds the newest of each under `camera1` | F-VLT-34 |
| | `test_decodes_mirror_and_counts_rejects` | mirrored Observation and CameraCalibration fed → shown under `camera<id>`; garbage, oversized and wrong-schema datagrams → counted by reason, never raise | F-VLT-23, D-13 |
| | `test_stale_after_2s` | last datagram at t → at t + 1.9 s not stale; at t + 2.0 s stale, last values still there and marked not current | F-VLT-40 (b) |
| | `test_late_connect_shows_state` | first datagram of a node is its `diagnostics` (latch with cause, not-armed reason, last 20 events) → all shown at once | F-VLT-40 (a) |
| | `test_monitor_seq_gap_marks_incomplete` | `monitor_seq` 1, 2, 4 → node incomplete; 1 s later without a gap → complete; new session starting at 0 → no gap | D-19 |
| | `test_mirror_gap_marks_incomplete` | Observation `frame_seq` 10, 11, 13 → sender incomplete, its Observations not given to the checker while incomplete | D-19 |
| | `test_worst_pairwise_offset` | offsets −0.3 ms, +0.4 ms, one unsynced node at 5 ms → 0.7 ms, not flagged; −0.3, +0.8 → 1.1 ms, flagged | F-VLT-18 |
| | `test_highlights_with_limits` | camera at 70 fps, offset 0.6 ms, reprojection 3 px, action high-water mark 5 ms → each flagged with its limit; good values not flagged | F-VLT-37, D-21 |
| | `test_version_and_setup_mismatch` | two cameras with different `software_version`, then different `setup_revision` → both highlighted, naming the odd node | F-VLT-37 |
| | `test_clock_step_highlighted` | health `clock.steps` 0 → 1 → node highlighted | F-VLT-37 |
| | `test_incidents_in_view` | Observation with `t_sent − t_readout` = 6 ms → incident in the view's list with node, check, value, limit | F-VLT-39 (incident list), D-25 |
| | `test_session_file_has_no_images` | status, image, mirror fed → session file holds status and mirror with arrival time, no `jpeg_b64`; no other file in the folder | NF-VLT-11, D-24 |
| | `test_store_images_writes_jpeg` | `store_images` true → the image as a JPEG file | NF-VLT-11 |
| | `test_http_page_and_events` | server on loopback with free ports: `GET /` → the dashboard page; a datagram sent to the UDP port → appears in the next `GET /events` server-sent event within 1 s | F-VLT-34, D-22 |
| `monitor/plausibility.py` | `test_good_observation_no_incident` | an Observation from the §11.1 example → no incident | D-25 |
| | `test_camera_stage_budgets` | `t_readout − t_exposure` 7 ms → `camera_input`; `t_sent − t_readout` 5 ms → `camera_action`, stage and transaction `T1`, limit from `wcet` | F-VLT-39, NF-VLT-18 |
| | `test_timestamp_order_and_backwards` | `t_detected < t_readout` → `timestamp_order`; next Observation with an earlier `t_exposure_ns`, same session → `time_backwards`; a new session → none | D-25 |
| | `test_clock_offset` | `clock_offset_ns` 0.6 ms with limit 0.5 → `clock_offset` | NF-VLT-24, F-VLT-18 |
| | `test_frame_rate` | 70 Observations in 1 s of arrival time → one `frame_rate` incident, value 70, limit 80; 100 → none | F-VLT-43 |

**Integration and manual checks**

| Scenario | Path | Expected | Requirements |
| --- | --- | --- | --- |
| Camera node to monitor, automated | `CameraNode` (`SimFrameSource`) → real `MonitorLink` → `MonitorServer.feed` via loopback UDP | camera shown with status, health, image; Observations checked without incident; no gap | F-VLT-34, F-VLT-37, F-VLT-40 | 
| Three sim cameras and the dashboard, by hand | three `camera_node --sim` processes and `monitor_server` on one PC, browser on `http://127.0.0.1:8080` | three cameras live, images with ball circle, offsets and pairwise offset, no highlight; stop one camera → stale within 2 s | F-VLT-34, F-VLT-37, F-VLT-40 |

The automated camera scenario needs `numpy` + `opencv-python` like the other camera tests and is skipped without them.

**Coverage (part 1)**

| Requirement | Test(s) | Untested in part 1 — justification |
| --- | --- | --- |
| F-VLT-18 (display) | `test_worst_pairwise_offset` | control and galvo offsets: part 2 |
| F-VLT-34 | server tests, HTTP test, manual check | mode, aiming error, hit rate, galvo status: control/galvo data, part 2 (S5/S6 views) |
| F-VLT-37 | highlight, mismatch, clock-step tests | fault-injection acceptance: S8 with the real nodes |
| F-VLT-38 | — | fused position, aim point and spot need `slot` and a laptop-side projection: part 2; part 1 draws only the camera's own detection |
| F-VLT-39 | incident tests | statistics, windows, histogram, saved file: part 2 (ChainStats) |
| F-VLT-40 | stale and late-connect tests | (c) local log: EventLog, already tested in S1 part 1 |
| NF-VLT-11 | session-file tests | — |
| NF-VLT-6, NF-VLT-7, NF-VLT-8 | node side tested in S1 part 1 | traffic and "laptop changes nothing" measurement: part 2 / S8 |
| F-VLT-32, F-VLT-33 | — | SessionRecorder and dry runs belong to the control and galvo nodes: part 2 |

"The monitor sends nothing to the nodes" (§11) has no test; the server never calls `sendto`, which is checked by review in the slice log.

## Slice log

<!-- One block per slice, in order. Written after the slice, never before. -->

### S1, part 1 — shared package `src/common/`

- **Traces to:** F-VLT-6, F-VLT-9, F-VLT-12 (wire limits), F-VLT-17, F-VLT-18, F-VLT-20, F-VLT-22, F-VLT-23, F-VLT-24, F-VLT-25, F-VLT-26, F-VLT-29, F-VLT-37, F-VLT-40, F-VLT-44, NF-VLT-6, NF-VLT-7, NF-VLT-8, NF-VLT-19, NF-VLT-22, NF-VLT-24, NF-VLT-27, NF-VLT-33 (each only in the part the modules below carry; see the coverage matrix)
- **Decisions by the user (2026-12-05):** the control team tells the camera team about D-1 and the review findings itself; the schema update (A-4) runs as a concept revision alongside the code, before the S1 merge; commit when the shared package is green.
- **Red:** the tests of §13 written per module before (or, for the three adopted modules, against) the code. Failing first and then fixed: `test_retired_session_is_older`, `test_restart_is_reported` (→ D-14). Two test expectations were wrong and were corrected, not the code (geometry distance, first RtLoop slot index). One code bug was found on review and got a test case first (`monitor_image_size` height checked against 320 instead of 240).
- **Green:** `src/pyproject.toml`, `src/.gitignore`, `src/common/` — `types.py`, `messages.py` (adopted from the camera team's copy + D-8, D-13, MonitorMessage sender and session checks), `sequence.py` (adopted + D-14), `sim_clock.py` (adopted, interface of §11: no `boottime`), `udp_link.py`, `clock_status.py`, `config.py`, `setup_identity.py`, `geometry.py`, `event_log.py`, `monitor_link.py`, `node_health.py`, `rt_loop.py` (rebuilt or new). Tests in `src/tests/common/` (13 files, test data in `data/`).
- **Refactor:** event-log writer loop simplified; the monitor kinds kept once (`messages.MONITOR_KINDS`) instead of twice.
- **Tests:** 75 passed / 75 total — `python3 -m unittest discover -s src -t src -p "test_*.py"` (Python 3.14 and 3.11, ≈ 1 s).
- **Interface additions to the §11 signatures** (each needed by a test of §13; to be written into the concept revision): `MessageCodec.decode(data, expected=None)` (D-13); `MonitorLink(config, node, clock, session_id, …)` — the MonitorMessage envelope needs the node session; `RtLoop(…, trace_pin=None, sleep=None)` and `run(step, max_slots=None)` (D-10, SimClock-driven tests); `ClockStatus.start()/stop()` for the helper process; `Config.parse()` and `Config.setup_items()`; `SetupIdentity.calibration_id()` and `profile_id`; `NodeHealth.sample()` adds `ram_percent` and `clock.freq_ppb`; `LoopStats` adds histograms and `rt_priority_set` / `cpu_pinned`.
- **Requirements discovered / concept changes requested** (→ concept revision alongside the code, before the S1 merge; message items need the review of all three teams, §11.8):
  1. D-1 one port per message type: state it in §11 StateLink and §11.1 transport; the camera node sends CameraCalibration to the calibration port.
  2. D-2 CameraCalibration bound to the sender's adopted session; the revocation of a moved camera stays OQ-18 (camera + control team).
  3. D-14 retired sessions are `OLDER`: add to the SequenceTracker responsibility.
  4. D-13 decode by `type` for the monitoring laptop.
  5. A-4: the machine-readable schemas are stale (`camera-calibration.schema.json` 8–18 markers, IDs 0–17, 800 mm geometry; no schema files for Target and GalvoStatus); update to §11.1 and F-VLT-12.
  6. §11 MonitorServer flags a node stale after 1 s, F-VLT-40 (b) says 2 s.
  7. §11.1 MonitorMessage examples use short session IDs (`c-5f2a91`); the code uses the node's 32-hex session (default decided 2026-12-05).
  8. Config keys: D-15 and D-16 to be written into §10; `camera_pose_check_px` (§10) and `pose_check_max_error_px` (§11 PoseChecker) name the same value; the camera team's own keys (calibration timeout, announce period, …) are not in the concept and `Config` rejects them until they are added.
- **Open, not a concept change:** the `pmc` answer format is [estimated] from linuxptp and is checked on a Pi in S2; `load_galvo_calibration` waits for `GalvoModel` (laser team, S3/S4); the camera team's code calls `clock.boottime()`, which §11 ClockStatus does not have — their change request if they need it.
- **Review of the camera team's copy (PR #27):** findings #1–#11 of 2026-12-05 are fixed here (#1 → D-1, #2 → D-2, #3/#4 → D-3/D-4, #5 bounded writer without in-memory records, #6 → D-5, #7 → D-6/D-15, #8 → calibration_id check, #9 → D-8, #10 → D-9, #11 → histograms, D-10, RT failures reported).
- **Scripts / tools added:** unittest runner command and `src/tests/common/data/fake_pmc.py` → `test_tooling.md` rev 5.
- **Commit:** see git log, `build(VLT): S1 part 1 shared package — synthesized from 20-concept.v2.md@1`
- **Minutes:** ≈ 25 (10:03–10:30), within the 45-min slice budget.

### S1/S2/S4 camera part — camera code on the shared package

- **Traces to:** F-VLT-1, F-VLT-2, F-VLT-12, F-VLT-17, F-VLT-20, F-VLT-23, F-VLT-24, F-VLT-43, F-VLT-44, NF-VLT-17, NF-VLT-21, NF-VLT-22, NF-VLT-29, NF-VLT-31, NF-VLT-33 (camera parts; hardware checks stay with S2/S4 on the Pi)
- **Decisions by the user (2026-12-05):** port the camera team's code (`vlt/camera-synthesis`, built and tested there against its own copies of `common/`) onto this shared package; the control team approved two additions to `common/`: `ClockStatus.boottime()` and a frame-paced `RtLoop`.
- **Red:** `RtLoopPacedTest` (5), `test_boottime_follows_mono`, `test_clocks` extension; camera tests rewritten against the shared interfaces (two control ports, `Config` without defaults, `MonitorLink(…, session_id)`, `EventLog(…, max_mb)`). One test expectation was wrong and was corrected, not the code (paced second-mark count; image period vs. test length).
- **Green:** `common/clock_status.py` + `common/sim_clock.py` (`boottime()`), `common/rt_loop.py` (`run_paced`, shared `_record`). Moved from `Camera_Node/`: `camera/*`, `common/camera_model.py`, `common/trace_pin.py` (interim copy, owner laser team), `sim/scenario.py`, `sim/camera_node_sim.py`, `sim/reference_dataset.py`, `tools/*`, `config/*` (to `src/config/`), `deploy/*` (to the repository root). New `camera/marker_map.py` (`MarkerMap` from the camera team's former `setup_identity`). `camera/camera_node.py`: Observation → peer `observation`, CameraCalibration → peer `calibration` (D-1); session created by `main` and given to `MonitorLink` and `CameraNode`; diagnostics left to `MonitorLink`; loop on `RtLoop.run_paced`. `calibrator.py`/`scenario.py`: `calibration_id` = `SetupIdentity.calibration_id` (was a camera-own hash including `session_id`). `Camera_Node/common/` copies deleted.
- **Refactor:** `RtLoop` stats update shared by `run` and `run_paced`; camera-side event ring and diagnostics removed (duplicated `MonitorLink`).
- **Tests:** 104 passed / 104 total — `python3 -m unittest discover -s src -t src -p "test_*.py"` (WSL Ubuntu, Python 3.12, numpy + opencv-python-headless 5.1.0 in a throw-away venv; ≈ 3 s). `src/tests/common` alone: 81, standard library only.
- **Interface additions / drift to write into the concept** (document first, code follows; the control team approved items 1–2 on 2026-12-05):
  1. §11 ClockStatus and SimClock: `boottime() -> int` (local `CLOCK_BOOTTIME`, the clock of libcamera's `SensorTimestamp`; FrameSource maps it to the shared clock).
  2. §11 RtLoop: `run_paced(wait, step, max_steps=None)`: frame-paced form for the camera node; no lateness; overrun = step > period; TracePin second mark after the first step of each full second, up to one frame late (the camera loop cannot wait for the second).
  3. §11 CameraNode signature: adds `profile`, `marker_map` and `session_id` (the MonitorLink envelope needs the session at construction) and the camera module `camera/marker_map.py` (MarkerMap), which §11 does not list; §11 SetupIdentity only hashes the marker map.
  4. **OQ-19** stays open: calibration timeout (10 s), maximum reprojection error (0.5 px) and announce period (500 ms) are module constants in `camera/camera_node.py` with the concept values until `Config` has camera keys.
- **Open, not changed here:** OQ-18 (moved-camera revocation; the node still sends the old `calibration_id`, and `"0" * 64` before the first calibration); replay of recorded frames does not advance `SimClock` (review 2026-12-05, can hang when calibration fails on recorded frames); `common/trace_pin.py` is a copy until the laser team delivers.
- **Scripts / tools:** `test_tooling.md` rev 6 (runner row covers the camera tests; `--sim` runner, reference/CN-T7 tools, marker generator registered with `src/` paths); `deployment.md` rev 3 (Pi setup script at `deploy/setup_pi.sh`, installs `src/`).
- **Commit:** see git log, `build(VLT): S1/S2/S4 camera part on the shared package — synthesized from 20-concept.v3.md@1`
- **Minutes:** ≈ 60.

### v4 sync — camera configuration keys (OQ-19)

- **Traces to:** F-VLT-12, F-VLT-24
- **Decisions:** concept v4 accepted 2026-12-05 (`20-concept.v4.md@2`); the three teams approved the v3 port and message items and the v4 changes. The synthesis `stale` after the concept redo is resolved here: the code already followed v4 except OQ-19.
- **Red:** `test_config.py` extended (defaults, ranges, `setup_items`) and `test_calibration_keys_come_from_config` added; written together with the code, not run red separately (the old `Config` rejects the keys as unknown).
- **Green:** `common/config.py`: keys `calibration_timeout_s` (float, 1–10, default 10), `calibration_max_reprojection_px` (float, 0.1–0.5, default 0.5), `calibration_announce_period_ms` (int, 100–1000, default 500); timeout and announce period are operational (left out of `setup_revision`, D-15), the reprojection limit is in it (it decides which calibrations are valid). `camera/camera_node.py` reads the keys; the three module constants are gone. `src/config/config.toml` comment updated (defaults used).
- **Refactor:** none.
- **Tests:** 105 passed / 105 total — same runner as above (WSL Ubuntu, Python 3.12).
- **Note:** `setup_revision` changes once for every installation, because `calibration_max_reprojection_px` is a new hashed key; stored calibrations of an older revision are rejected and recalibrated at start (F-VLT-12), as intended.
- **Open, not changed here:** A-9 (camera second mark, options a/b/c), OQ-18, replay hang on recorded frames.
- **Commit:** see git log, `build(VLT): v4 sync — camera configuration keys — synthesized from 20-concept.v4.md@2`
- **Minutes:** ≈ 20.

### S2c — Detector: ball in front of markers (ADR-VLT-028)

- **Traces to:** F-VLT-1, F-VLT-2, NF-VLT-17 (concept v5, `camera/detector.py` spec)
- **Origin:** the camera team's slice S2c on the former `Camera_Node/` layout (`vlt/camera-synthesis`, commits ebd5a2a concept and 70cd0d6 code, never merged), left out of the move onto the shared package and ported here. The shared interfaces needed no change: `Detector` and `CameraNode` are camera-team modules; `MarkerMap` gives the marker outlines as before.
- **Red:** `src/tests/camera/test_detector.py::test_ball_in_front_of_marker_keeps_full_disc` (new: camera 0, ball swinging past the middle-right marker, frames 30–99 found every frame, centre ≤ 3 px, radius spread < 2 px); `test_static_marker_mask_blocks_false_white_ball` → `test_marker_regions_block_false_white_ball` (new API, 3 frames without ball).
- **Green:** `camera/detector.py` (`set_static_mask` → `set_marker_regions(polygons, reference)`: luma difference against a reference inside the marker regions, unknown pixels around a ball in the reference frame, reference update outside the found ball; profile keys `ball_diff_threshold` 12 and `background_update_alpha` 0.05 read from the `image` block with these defaults); `camera/camera_node.py` (`_install_marker_masks` → `_install_marker_regions`, newest calibration frame passed as reference).
- **Refactor:** luma computation shared in `Detector._luma`.
- **Tests:** 106 passed / 106 total — `python -m unittest discover -s src -t src -p "test_*.py"` (WSL Ubuntu, Python 3.12, numpy + opencv). `--sim`, 100 frames (`python -m camera.camera_node --sim --camera-id N --frames 100 --inline-pose` from `src/`): ball found on camera 0 / 1 / 2 in 98 / 100 / 92 frames; `origin/main` before: 17 / 100 / 94. The misses are the start-up transient of ADR-VLT-028 (Consequences); the same numbers as on the former layout.
- **Requirements discovered:** none. Detector cost per frame rises (one difference and one masked update over the marker regions; 2.43 → 2.99 ms on the development PC, measured on the former layout); the Pi 3 detector WCET (A-6 / R-2, NF-VLT-18) is still to be measured on target and now includes this step.
- **Open, not changed here:** OQ-18, A-9, replay hang on recorded frames.
- **Scripts / tools:** none.
- **Commit:** see git log, `build(VLT): S2c Detector ball in front of markers — synthesized from 20-concept.v5.md@2` (after `concept(VLT): rev 5`).
- **Minutes:** ≈ 30.

### S7 part 1 — monitor against the camera side

- **Traces to:** F-VLT-18 (display), F-VLT-23 (laptop input), F-VLT-34, F-VLT-37, F-VLT-39 (incident list only), F-VLT-40, F-VLT-43 (frame-rate check), NF-VLT-11, NF-VLT-18 and NF-VLT-24 (camera stages and clock offset as incidents) — each only in the part §13 *Monitor, S7 part 1* lists.
- **Decisions by the user (2026-12-08):** S7 in two parts, part 1 now on branch `vlt/monitor` (option B); ports 5040 / `127.0.0.1:8080` (D-23); the interface additions go into a concept revision (document first, before the merge); the dashboard layout agreed on a clickable mockup (D-22): dark, tabs plus a top bar that is always visible, part-2 areas greyed out, sized for the monitoring laptop (1920 × 1200 panel with bar, gaps and borders).
- **Red:** `src/tests/monitor/` — `test_plausibility.py` (5), `test_monitor_server.py` (14), `test_camera_to_monitor.py` (1, needs numpy + opencv); all failed on the missing `monitor` package. Two expectations of the plan were sharpened while writing the tests, not the code: `time_backwards` fires on an *earlier* exposure (an equal one is no fault), and a pause > 1 s restarts the frame-rate window (D-25 text updated). Two test expectations were wrong and were corrected: the camera sends `health` once per second of its sim clock (30 frames are 0.3 s → 110 frames), and the integration test read its socket only after the run, so the kernel buffer dropped the last datagrams; it now runs `serve_forever` in a thread like the laptop.
- **Green:** `src/monitor/plausibility.py` (`PlausibilityChecker`, `Incident`, `WCET_MS`), `src/monitor/monitor_server.py` (`MonitorServer`: `feed`, `view`, `serve_forever`, `shutdown`, `close`, `flush`, CLI `main`), `src/monitor/dashboard/index.html` (one page, no external files, server-sent events every 250 ms); `src/pyproject.toml`: package `monitor`, script `vlt-monitor`, dashboard as package data.
- **Refactor:** none beyond the first version.
- **Tests:** 126 passed / 126 total — `.venv/bin/python -m unittest discover -s src -t src -p "test_*.py"` (Python 3.14, numpy 2.5.5, opencv-python 5.1.0 in `.venv` at the repository root); `src/tests/monitor` alone with the standard library: 20 tests, 19 run, 1 skipped (camera dependencies). Run three times in a row, green each time.
- **Smoke run (by hand, 2026-12-08):** `monitor_server` on port 5040 and three `camera_node --sim` processes on one PC: all three cameras shown with status, health, image, diagnostics, mirrored Observation and CameraCalibration; no gap, nothing rejected; all three stale ≥ 2 s after they stopped; session file without images. Incidents: `timestamp_order` on every simulated frame (finding S7-1) and one `frame_rate` per camera while the three simulators start (below 80 fps in real time on one PC: correct).
- **Review checks:** the server never calls `send`/`sendto` on its UDP socket (§11: sends nothing to the nodes); images reach the disk only with `store_images` (NF-VLT-11); HTTP is bound to loopback by default (D-23).
- **Findings (not changed here):**
  - **S7-1 — SimFrameSource delivers a frame before its readout time (camera team) — fixed 2026-12-08, see *S7-1 fix* below.** On the SimClock the frame comes back with `t_readout_ns` = exposure + ≈ 4.5 ms while the clock still stands at the exposure, so `CameraNode` stamps `t_detected_ns` and `t_sent_ns` before `t_readout_ns`. A real camera cannot do that. The monitor flags it correctly; the integration test excludes `timestamp_order` until the simulator advances the clock to the readout before returning the frame. Hardware simulator of the camera team (§11.8).
  - Incident flood: with S7-1 a camera produces ≈ 100 incidents/s; the list keeps the newest 200. Grouping repeated incidents is a part-2 question, not decided here.
- **Interface additions / drift to write into the concept** (concept v6, approved in principle by the user 2026-12-08, document first before the merge):
  1. §11 MonitorServer: signature `MonitorServer(config, bind_udp, bind_http, session_dir, stale_after_s=2.0)` (D-26) and the methods `feed(data, t_arrival)`, `view(t_now)`, `shutdown()`, `close()`, `flush()`, properties `udp_address`, `http_address`, `session_file` (D-17); the incomplete rule of D-19; the session-file format of D-24.
  2. §11 PlausibilityChecker: the part-1 checks and limits of D-25 (`WCET_MS` camera input 6 ms, camera action 4 ms; frame rate 80 fps); `Incident.t` is the node's shared-clock time of the message.
  3. §11 module tree: `monitor/dashboard/index.html` (one page, D-22) and the port decision of D-23 (port-map.md: 5040 and 8080 no longer proposals).
- **Scripts / tools:** `test_tooling.md` rev 7 (monitor server and dashboard row; runner row covers `src/tests/monitor/`).
- **Commit:** see git log, `build(VLT): S7 part 1 monitor against the camera side — synthesized from 20-concept.v5.md@2`
- **Minutes:** ≈ 75 including the mockup round (over the 45-min slice budget).

### S7-1 fix — SimFrameSource delivers the frame at its readout time

- **Traces to:** NF-VLT-22 (hardware simulator), F-VLT-39 (stage stamps the monitor checks)
- **Decision by the user (2026-12-08):** fix the camera team's simulator here instead of handing it over.
- **Red:** `tests/camera/test_camera_node_e2e.py::test_sim_stage_stamps_in_order_at_frame_rate` — 20 simulated frames: `t_exposure < t_readout ≤ t_detected ≤ t_sent`, exposures exactly 10 ms apart at 100 fps; failed with `t_detected` 4.5 ms before `t_readout`.
- **Green:** `camera/sim_camera.py`: after rendering, the SimClock is advanced to the frame's readout (as on the sensor, the frame reaches the node when the readout is complete); the next frame's advance subtracts that lead, so the exposure cadence stays one frame period. The recorded-frame path is unchanged (its clock does not advance at all — the known replay hang, still open). `tests/monitor/test_camera_to_monitor.py` asserts no incident at all again.
- **Tests:** 127 passed / 127 total — same runner (three runs). Live demo (three `--sim` cameras + `monitor_server`): no incident, 100 fps each.
- **Commit:** see git log, `build(VLT): S7-1 SimFrameSource frame at its readout time — synthesized from 20-concept.v5.md@2`

## 14. Synthesis Gap Analysis

_Runs once after the last slice._

## 15. Deployment & Operational Scripts

→ project-wide register `../deployment.md`

## 16. Test & Debug Tooling Register

→ project-wide register `../test_tooling.md`

## Notes (human)

<!-- Off limits for all skills. Copied verbatim on every rewrite. -->
