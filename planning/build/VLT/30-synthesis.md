---
stage: synthesis
owner: build-synthesis
status: in_progress
revision: 4
created: 2026-12-04T22:15
updated: 2026-12-04T22:36
input: VLT/20-concept.v2.md@1 (version 0.2)
feature: VLT
git: yes
---

# VLT Synthesis — Test Concept, Slice Log, Gap Analysis

_Sections 13–16 of the MANIFEST document structure plus the slice log. Written before the first line of product code (Section 13), updated after every slice (slice log), closed by the gap analysis (Section 14). Scope so far: hardware-free implementation and independent testability of the camera stack and its shared `common/` contracts, isolated under `Camera_Node/` (matching `Laser_Galvo_Node/` isolation) so it does not interfere with other teams' work in `src/` (S1 camera simulator/contracts, S2 camera node on `SimFrameSource`, S4 calibration/pose-check on synthetic rendered frames)._

## 13. Test Concept & TDD Contract

### Unit tests per module

| Module | Test | Input → expected | Requirement |
| --- | --- | --- | --- |
| `common/messages.py` | `test_encode_decode_roundtrip` | Valid `Observation`, `CameraCalibration`, `Target`, `GalvoStatus`, `MonitorMessage` → UTF-8 JSON ≤ 1400 B (≤ 60 000 B monitor), int64 as decimal strings, lossless decode | F-VLT-23, F-VLT-24, NF-VLT-27 |
| `common/messages.py` | `test_reject_invalid_messages` | `NaN`/`Inf`, malformed JSON, wrong `schema_version`, missing required field, oversized payload → `Rejected(reason=...)`, never raises | F-VLT-23 |
| `common/sequence.py` | `test_wrap_and_session_adoption` | `seq` wrapping `2^32 - 5` → `0`, duplicate, older, half-range (`+2^31`), new `session_id` → exact `Verdict` (`NEWER`, `DUPLICATE`, `OLDER`, `INVALID`, `NEW_SESSION`) | F-VLT-17, F-VLT-23 |
| `common/udp_link.py` | `test_drain_keeps_latest_per_sender` | Burst of 5 UDP datagrams from one sender → `drain()` returns newest valid message only, drops older without queueing | NF-VLT-27, F-VLT-23 |
| `common/config.py` & `setup_identity.py` | `test_config_validation_and_setup_hash` | Valid TOML + marker map → deterministic 64-hex `setup_revision`; out-of-range or cross-field violation → `ConfigError` | F-VLT-24, NF-VLT-10 |
| `common/camera_model.py` | `test_project_ray_roundtrip_and_sphere` | 3D cube points → `project()` → `ray()` with 5-param Brown distortion → ray distance `≤ 1e-4 mm`; `near_sphere_hit()` inside/outside sphere | F-VLT-3, F-VLT-6, F-VLT-12 |
| `camera/detector.py` | `test_ball_and_spot_detection` | Rendered `640×480` frames (ball, spot off ball, spot on ball, no ball, second invalid blob, laser off) → ball ≤ 3 px / radius ≤ 2 px, spot ≤ 3 px, negatives `None` | F-VLT-1, F-VLT-2, NF-VLT-17 |
| `camera/detector.py` | `test_rolling_shutter_rectification` | Moving ball rendered with per-row rolling-shutter time → `t_ball_sample_ns` matches row time; rectified centre at `t_exposure_ns` within `0.5 px` of ground truth | F-VLT-43, F-VLT-1 |
| `camera/calibrator.py` | `test_aruco_calibration_and_failures` | Rendered 12-marker `400 mm` cube frames → `reprojection_error_px ≤ 0.5`, valid `R, t_mm`; `< 4` markers or 1 plane → `CalibrationFailed('too_few_markers')`; expired deadline → `CalibrationFailed('timeout')` | F-VLT-12, F-VLT-24 |
| `camera/pose_checker.py` | `test_pose_check_threshold` | Markers shifted `1 px` → `(True, <= 2.0)`; shifted `3 px` → `(False, > 2.0)` | F-VLT-12 |

### Integration tests (end to end)

| Scenario | Path through the system | Synthetic input | Expected | Requirements |
| --- | --- | --- | --- | --- |
| `CameraNode` hardware-free loop (`CN-L5`–`L8`, `L11`–`L14`) | `SimFrameSource` + `SimClock` → `CameraNode` (`Calibrator`, `Detector`, `PoseChecker`, `MonitorLink`, `TracePin(None)`) → loopback UDP `StateLink` checking receiver | 3-camera `Scenario` swing (`100–150 mm`), sync loss/recovery, restart, monitoring back-pressure, missing timestamp | Valid `CameraCalibration` every `500 ms`; valid `Observation` every frame; missing-timestamp frame dropped; sync flag updates; new `session_id` on restart; `MonitorLink` non-blocking | F-VLT-1, F-VLT-2, F-VLT-12, F-VLT-17, F-VLT-20, F-VLT-23, F-VLT-24, F-VLT-28, F-VLT-38, F-VLT-43, F-VLT-44, NF-VLT-6, NF-VLT-8, NF-VLT-22, NF-VLT-27 |
| `CameraNode` moved-camera detection (`CN-L10`) | `SimFrameSource(moved_camera_px=3.5)` → `CameraNode.run_pose_check()` | Shifted markers (`> 2 px`) | `camera_moved` event logged within `≤ 1 s` (`SimClock`), node transitions to uncalibrated | F-VLT-12, F-VLT-29 |
| `CameraNodeSim` UDP contract (`S1`) | `Scenario` → `CameraNodeSim` → loopback UDP `StateLink` | Synthetic swing + injected drop/duplicate/reorder/restart | Checking receiver adopts session, drops invalid/stale packets, receives valid observations & calibrations | NF-VLT-31, NF-VLT-22, F-VLT-23 |

### Synthetic test data strategy

- Deterministic `Scenario` (`Camera_Node/sim/scenario.py`) generates ground-truth 3D ball swings within the `ADR-VLT-026` compact envelope (`400 mm` cube, `40 mm` ball, `100–150 mm` deflection), laser spot positions, and exact camera calibrations for `camera0..2`.
- `SimFrameSource` (`Camera_Node/camera/sim_camera.py`) renders `640 × 480` RGB8 frames on the fly using `CameraModel`, `cv2.aruco.generateImageMarker` (`DICT_4X4_50`), perspective warp (`cv2.warpPerspective`), rolling-shutter row time evaluation, and deterministic image-fault injection (`ImageFaults`).
- Golden compact-setup `marker_map.json` (12 markers, `90 mm` coded square) and installation `config.toml` stored under `Camera_Node/config/`.

### CI constraints

- No LLM calls, no internet access, no target Pi/camera hardware required (`picamera2` imported lazily inside `FrameSource.start()`).
- Runs offline via `python -m unittest discover -s Camera_Node/tests -p "test_*.py"` (and compatible with `pytest Camera_Node/tests`) using Python 3.12+, `numpy`, and `opencv-python`.
- Total suite runtime target: `< 30 s`.

### Test coverage matrix

| Requirement | Test(s) | Untested — justification |
| --- | --- | --- |
| F-VLT-1, F-VLT-2 | `test_detector.py`, `test_camera_node_e2e.py` | Physical IMX219 lens/lighting accuracy (`CN-I1`, `CN-I3`) pending Pi hardware |
| F-VLT-3, F-VLT-6 | `test_camera_model.py` (`CameraModel`) | Control-node `Triangulator` / `EffectSupervisor` not yet implemented |
| F-VLT-12 | `test_calibrator_and_pose.py`, `test_camera_node_e2e.py` | Physical markers (`CN-I4`, `CN-I5`) pending hardware; moved-camera control revocation (`OQ-18`) open |
| F-VLT-17, F-VLT-20, F-VLT-22, F-VLT-23, F-VLT-24, F-VLT-28, F-VLT-43, F-VLT-44 | `test_common_contracts.py`, `test_camera_node_e2e.py` | Real `ptp4l` & `picamera2` target timing (`CN-T1`–`CN-T10`) pending Pi 3 |
| F-VLT-29, F-VLT-37, F-VLT-38, F-VLT-40 | `test_camera_node_e2e.py` | Monitor laptop dashboard (`S7`) not yet implemented |
| NF-VLT-6, NF-VLT-8, NF-VLT-10, NF-VLT-11, NF-VLT-14, NF-VLT-17, NF-VLT-22, NF-VLT-27, NF-VLT-31 | `test_common_contracts.py`, `test_detector.py`, `test_camera_node_e2e.py` | Target CPU/RAM/network (`NF-VLT-18/19/20/28/29/33`) pending Pi 3 bench |

### Test & debug tooling

→ project-wide register `../test_tooling.md` (read before writing any tool; register in the same commit)

## Slice log

<!-- One block per slice, in order. Written after the slice, never before. -->

### S1 (camera boundary & shared `common/` contracts, partial) — hardware-free

- **Traces to:** F-VLT-3, F-VLT-6, F-VLT-12, F-VLT-17, F-VLT-20, F-VLT-22, F-VLT-23, F-VLT-24, NF-VLT-14, NF-VLT-22, NF-VLT-27, NF-VLT-31
- **Red:** `Camera_Node/tests/test_common_contracts.py`, `Camera_Node/tests/test_camera_model.py`, `Camera_Node/tests/test_camera_node_e2e.py::test_camera_node_sim_udp_with_faults`
- **Green:** `Camera_Node/pyproject.toml`, `Camera_Node/common/*` (`types.py`, `messages.py`, `sequence.py`, `udp_link.py`, `clock_status.py`, `sim_clock.py`, `config.py`, `setup_identity.py`, `camera_model.py`, `event_log.py`, `monitor_link.py`, `node_health.py`, `rt_loop.py`, `trace_pin.py`), `Camera_Node/sim/` (`scenario.py`, `camera_node_sim.py`), `Camera_Node/config/` (`config.toml`, `marker_map_400mm.json`, `camera_profile.json`)
- **Refactor:** Verified `Camera 2` look-at roll orientation (`up_hint=(0, 1, 0)`) so all 8 floor/far-y markers fit inside the `640×480` view.
- **Tests:** 17 passed / 17 total (`PYTHONPATH=Camera_Node python -m unittest discover -s Camera_Node/tests -p "test_*.py" -v`)
- **Requirements discovered:** none (`OQ-18` moved-camera wire revocation remains open from `20-concept.v2.md`; `CameraNode` currently stops `CameraCalibration` broadcasts and marks local state uncalibrated on `> 2 px` shift)
- **Scripts / tools added:** registered `Hardware-free VLT camera test suite` in `planning/build/test_tooling.md`
- **Minutes:** ~15

### S2 & S4 (camera node, detector, calibrator, pose checker — hardware-free + hardware hooks)

- **Traces to:** F-VLT-1, F-VLT-2, F-VLT-12, F-VLT-17, F-VLT-24, F-VLT-28, F-VLT-38, F-VLT-43, F-VLT-44, NF-VLT-5, NF-VLT-6, NF-VLT-8, NF-VLT-13, NF-VLT-17, NF-VLT-22, NF-VLT-27, NF-VLT-28, NF-VLT-29
- **Red:** `Camera_Node/tests/test_detector.py`, `Camera_Node/tests/test_calibrator_and_pose.py`, `Camera_Node/tests/test_camera_node_e2e.py`, `Camera_Node/tests/test_common_contracts.py` (`pmc` poller, `PoseCheckWorker`, `--sim` CLI, `CN-L7/L9/L12/L13/L14`, reference dataset replay, `CN-T7`)
- **Green:** `Camera_Node/camera/` (`frame_source.py` `BGR888`/`CLOCK_BOOTTIME` fix, `detector.py`, `calibrator.py` optional distortion fit, `pose_checker.py` + `PoseCheckWorker` core-2 process, `camera_node.py` frame-paced loop + `"status"` telemetry + calibration store + `setup_invalid` handling + `--sim` CLI, `sim_camera.py` PNG replay + newest-frame skipping), `Camera_Node/common/clock_status.py` (`pmc` 20 ms poller), `Camera_Node/common/trace_pin.py` (10 µs / 1 ms pulses), `Camera_Node/sim/reference_dataset.py`, `Camera_Node/tools/check_timing_offset.py`, `Camera_Node/deploy/` (`setup_pi.sh`, `vlt-camera@.service`, `ptp4l-slave.conf`), `Camera_Node/README.md`, `Camera_Node/STATUS_AND_TEAM_SYNC.md`
- **Refactor:** 2× supersampled ArUco perspective rendering in `SimFrameSource` (`0.24–0.34 px` RMS), constrained distortion flags (`CALIB_FIX_K1/K2/K3` default) in `Calibrator`, and isolated package under `Camera_Node/`.
- **Tests:** 22 passed / 22 total (`PYTHONPATH=Camera_Node python -m unittest discover -s Camera_Node/tests -p "test_*.py" -v`, 8.02 s)
- **Requirements discovered:** none (`FrameSource` live `picamera2` execution, `ptp4l` on Pi 3, Pi 3 WCET `≤ 4 ms`, physical `marker_map` measurements, and `OQ-18` remain pending target hardware/team review)
- **Scripts / tools added:** registered `Camera Pi setup script` in `planning/build/deployment.md`, and `CameraNode standalone --sim runner` + `Reference dataset & CN-T7 offset tools` in `planning/build/test_tooling.md`
- **Minutes:** ~30

## 14. Synthesis Gap Analysis

_Pending completion of all slices (`S1`–`S8`)._

## 15. Deployment & Operational Scripts

→ project-wide register `../deployment.md`

## 16. Test & Debug Tooling Register

→ project-wide register `../test_tooling.md`

## Notes (human)

<!-- Off limits for all skills. Copied verbatim on every rewrite. -->
