---
stage: synthesis
owner: build-synthesis
status: in_progress
revision: 5
created: 2026-12-05T10:03
updated: 2026-12-05T17:50
input: VLT/20-concept.v2.md@1 (version 0.2), VLT/20-concept.v3.md@1 (version 0.3), VLT/20-concept.v4.md@2 (version 0.4), VLT/20-concept.v5.md@2 (version 0.5), CONTEXT.md, decisions/, test_tooling.md@5, deployment.md@2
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

## 14. Synthesis Gap Analysis

_Runs once after the last slice._

## 15. Deployment & Operational Scripts

→ project-wide register `../deployment.md`

## 16. Test & Debug Tooling Register

→ project-wide register `../test_tooling.md`

## Notes (human)

<!-- Off limits for all skills. Copied verbatim on every rewrite. -->
