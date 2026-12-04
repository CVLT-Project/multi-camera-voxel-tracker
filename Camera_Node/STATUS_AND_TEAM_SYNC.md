# Camera Node — Current State, `OQ-18`, and Team Synchronization

**Audience:** Camera, Control, and Laser teams  
**Baseline:** `20-concept.v2.md` rev 1 (`ADR-VLT-026` accepted `2026-12-03`, `ADR-VLT-027` rejected)  
**Branch:** `vlt/camera-synthesis` (isolated under `Camera_Node/`)

---

## 1. Current Implementation Status

### What Is Built & Tested Offline (`24 / 24` tests passing)
All camera-node logic, wire contracts, simulators, and offline verification tools run without Pi/camera hardware:

- **Core camera modules (`Camera_Node/camera/`):**
  - `FrameSource` (`picamera2` driver wrapper with `"BGR888"` -> RGB array fix, `CLOCK_BOOTTIME` -> `CLOCK_REALTIME` mapping, `≤ 5 s` AE/AWB lock, `row_time_ns()`).
  - `Detector` (vectorized NumPy/OpenCV ball + red-excess spot detection, spot-on-ball handling, circularity rejection of non-ball blobs, static ArUco marker masking, inter-frame rolling-shutter rectification).
  - `Calibrator` (startup `DICT_4X4_50` calibration `≤ 10 s`, `≥ 4` markers on `≥ 2` planes, `reprojection_error_px ≤ 0.5 px`, atomic disk persistence via `SetupIdentity.store()`).
  - `PoseChecker` + `PoseCheckWorker` (separate low-priority core-2 process, `> 2 px` median corner shift detection).
  - `CameraNode` (frame-paced loop, `SCHED_FIFO`/core-3/GC-slack via `RtLoop`, `Observation` every frame, `CameraCalibration` every `500 ms`, `MonitorMessage` `status` `≤ 20 Hz` / `image` `≤ 5 Hz` / `health` & `diagnostics` `1 Hz` / `event` + mirror stream, `TracePin` `10 µs` & `1 ms` pulses, `--sim`, `--save-images`, `--dump-obs`, and `--verbose` CLI flags).
- **Simulators & Tools (`Camera_Node/sim/`, `Camera_Node/tools/`):**
  - `CameraModel` (`Camera_Node/common/camera_model.py`), `Scenario` (including `Scenario.from_reference()`), `SimFrameSource` (2× supersampled ArUco + PNG playback + newest-frame skipping), `CameraNodeSim` (UDP `S1` peer simulator with `MessageFaults`), `reference_dataset.py` (NF-VLT-21 PNG+JSONL export/validator), `check_timing_offset.py` (`CN-T7` offline timing-offset fitter), and `generate_markers.py` (exact-scale A4 PDF `Camera_Node/config/markers_400mm_a4.pdf` + PNG sheets for `DICT_4X4_50` IDs `0..11`).
- **Pi 3 Hardware Support (`Camera_Node/common/clock_status.py`, `Camera_Node/deploy/`):**
  - Background `20 ms` `ptp4l` (`pmc`) poller, `TracePin` GPIO pulse timing, `setup_pi.sh`, `vlt-camera@.service`, `ptp4l-slave.conf`.

### What Awaits Physical Hardware (Pi 3 + IMX219 + `400 mm` Cube)
1. **Bench qualification (`S2`, `CN-I1`, `CN-I2`, `CN-T1`–`CN-T10`):** Verify `640 × 480` reaches `≥ 80 fps` with the full `400 mm` cube + `12` markers in view (`R-1 / A-5`), `camera_action` WCET `≤ 4 ms` on Pi 3 (`R-2 / A-6`), CPU `≤ 75%`, RAM `≤ 50%`, `ptp4l` offset `≤ 0.5 ms` (`CN-I6`), and `picamera2` `"BGR888"` / `CLOCK_BOOTTIME` metadata on live captures.
2. **Optical & lighting tuning (`CN-I4`):** Verify `ball_luma_threshold`, `spot_red_excess_threshold`, `spot_red_min` under room lighting, and check whether `Calibrator` needs `fit_distortion = true` for real IMX219 radial distortion.
3. **Physical calibration & reference dataset (`S4`, `CN-I3`):** Hand-measure the `12` marker corners (`≤ 2 mm` uncertainty) into `marker_map_400mm.json` and record lossless reference takes.

---

## 2. Open Question `OQ-18` — Moved-Camera Calibration Revocation (Needs Camera + Control Decision)

### Why This Is Open
`ADR-VLT-027` proposed using an all-zero `calibration_id` (`"0" * 64`) on `Observation` to signal an uncalibrated/moved camera, **and was rejected on `2026-12-03`**. As a result, `20-concept.v2.md` opened **`OQ-18`**:

1. `F-VLT-12` requires excluding a camera whose pose residual exceeds `2 px` **within `1 s`**.
2. `F-VLT-43` requires the camera node to **keep sending one `Observation` per captured frame** regardless of its calibration state.
3. `camera-observation.schema.json` currently has **no `calibration_valid` boolean** — `calibration_id` is a required 64-hex string.
4. `camera_moved` events go only to `MonitorLaptop` (`MonitorMessage`), **not** to `ControlNode`.
5. Therefore, once `ControlNode`'s `ValidityGate` has cached a `CameraCalibration`, **stopping `CameraCalibration` broadcasts alone does NOT revoke that cached calibration on `ControlNode`**, because subsequent `Observation` frames still carry the old `calibration_id`!

### What `CameraNode` Currently Does
When `PoseChecker` / `PoseCheckWorker` detects `> 2.0 px` error:
- Sets `self.calibrated = False` and `self.pose_ok = False`
- Logs and emits a `camera_moved` event
- Stops announcing `CameraCalibration`
- Emits `MonitorMessage` `status` with `"calibrated": false, "pose_ok": false`
- **Leaves `Observation.calibration_id` on the prior `calibration_id` until `OQ-18` is decided** (note: `Observation` still goes out every frame per `F-VLT-43`).

### Options for Camera + Control Teams to Settle Before `S2`
Remember per `20-concept.v2.md §11.8`, **any wire message change requires review by all three teams (Camera, Control, Laser) and a concept update**:

- **Option 1 (Cleanest explicit schema extension):** Add `"calibration_valid": bool` to `Observation` (and `MessageCodec`), set `False` whenever `not self.calibrated`. `ControlNode`'s `ValidityGate` checks `obs.calibration_valid` and drops/excludes the camera immediately on the next `10 ms` fusion slot.
- **Option 2 (Validity timeout on `CameraCalibration`):** `ControlNode` expires a cached `CameraCalibration` if no matching `CameraCalibration` announcement has been received within e.g. `> 600–750 ms` (normal announcement period is `500 ms`). *Trade-off:* `750 ms` expiry + `800–900 ms` pose-check interval could exceed the `1 s` `F-VLT-12` deadline unless `CameraCalibration` repeats faster (e.g. `200 ms`) or `PoseChecker` runs more often.
- **Option 3 (Revisit sentinel `calibration_id`):** Use a dedicated unvalidated `calibration_id` (e.g., `"0" * 64` or a fresh random hash never announced in `CameraCalibration`), which `ValidityGate` fails to match against its validated table. *Note:* This was part of rejected `ADR-VLT-027`, so Option 1 or Option 2 is preferred unless explicitly re-approved.

---

## 3. Synchronization Checklist With Other Teams

### With Control Team
1. **Resolve `OQ-18`** (above) before `S2` integration.
2. **Consume `CameraNodeSim` (`S1`):** `Camera_Node/sim/camera_node_sim.py` + `Camera_Node/sim/scenario.py` are ready to feed `ControlNode` over UDP with `400 mm` compact-setup calibrations and `MessageFaults`.
3. **Merge plan for `common/` into shared `src/`:**
   - `Camera_Node/common/` currently contains standalone copies of Control-owned modules (`messages.py`, `sequence.py`, `udp_link.py`, `clock_status.py`, `config.py`, `setup_identity.py`, `event_log.py`, `monitor_link.py`, `node_health.py`, `rt_loop.py`, `sim_clock.py`) so `Camera_Node/` can run and test today without blocking on `src/common/`.
   - Camera team owns **`CameraModel` (`common/camera_model.py`)**; when Control team creates `src/common/`, `Camera_Node/camera/` and `Camera_Node/common/camera_model.py` will move into `src/` and import Control's `src/common/`.
4. **`MonitorMessage` payload review (`rev 34`, before `S7`):**
   - Camera `status`, `image`, `health`, `diagnostics`, and `event` payloads are implemented per `20-concept.v2.md §11.1`.
   - Note open point `CAM-R05` (`diagnostics.recent` holds only the last `20` events, whereas `F-VLT-40` asks for diagnostics since node start if > 20 events happen before monitor connect).
5. **Schemas (`A-4` & `ADR-VLT-026` sync in `planning/build/VLT/`):**
   - `planning/build/VLT/camera-profile.json`, `camera-reference-plan.json`, and `camera-calibration.schema.json` (which still limits `marker_ids` `0..17` and lists `800 mm` coordinates) are not yet updated in `planning/build/VLT/` because `planning/build/reports/check_m4_camera.js` asserts against them. Coordinate cleanup of the superseded M4 report (`DRS_M4_Kamera_Team_CameraNode.pdf`) and update of those JSON files together with Control's `Target`/`GalvoStatus` schema updates (`A-4`).

### With Laser Team
1. **Confirm `ADR-VLT-026` galvo geometry (`§4`):** Galvo at `(−1600, −1600, 2000)` mm, `27` scan points on the `400 mm` cube (`u/v ∈ {20, 200, 380}`), `±6.2°` (`≥ 6.9°` with margin) within `±8.9°` DAC range.
2. **Confirm `TracePin` GPIO & wiring profile A:** Camera nodes currently default to `BCM22` (physical pin 15, ground pin 6) for logic-analyzer channels `4`/`5`/`6`.
3. **`FaultInjector` ownership (`S5`):** Per `20-concept.v2.md §11.7`, whichever node team finishes its Pi slice (`S2` vs `S3`) first builds `sim/fault_injector.py` for `S5` / `CN-I8` / `CN-T9`.

### Shared Integration (`S8`)
- **`deploy/` ownership:** Still unassigned in `20-concept.v2.md §11.8` (`00-build.md` open item). `Camera_Node/deploy/` currently provides the camera-node Pi provisioning script (`setup_pi.sh`), `systemd` unit, and `ptp4l-slave.conf` as a ready starting point.
