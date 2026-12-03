# ADR-VLT-027 — Camera calibration procedure and cropped runtime FOV handling

- **Status:** rejected · 2026-12-03 · sponsor. Calibration stays automatic at every start in the runtime 640 × 480 mode (ADR-VLT-012/020), which the accepted compact setup (ADR-VLT-026) allows; no offline full-field intrinsics, no all-zero `calibration_id`. The moved-camera revocation it addressed is open question OQ-18 in concept v2. `../VLT/camera-calibration-guide.md` is obsolete with this decision. Originally proposed 2026-12-03 by camera/system integration; complements ADR-VLT-012, ADR-VLT-020, and ADR-VLT-026 (proposed).
- **Feature:** VLT
- **Resolves:** open ambiguity on *how* cameras are calibrated in practice, how intrinsics/extrinsics behave when the runtime tracking mode (`640 × 480`) crops the sensor FOV rather than using the complete sensor view, and how a moved camera revokes its calibration on the wire (`CAM-R09`).
- **Related baselines:** `../VLT/camera-calibration-guide.md`, `../VLT/camera-profile.json`, `../VLT/camera-calibration.schema.json`, `../VLT/camera-observation.schema.json`

## Context

1. **Runtime FOV is not the full sensor view:** The given camera (Raspberry Pi Camera Module v2.1, Sony IMX219, 3.04 mm fixed-focus lens) reaches `≈ 100–103 fps` in `640 × 480` only by cropping the central `1280 × 960` sensor region (`2 × 2` binned), giving a narrow field of view of **`≈ 26.5° × 20.1°`**. The full-sensor `2 × 2`-binned mode (`1640 × 1232`, `62.2° × 48.8°` FOV) runs at only `≈ 42 fps`, which is too slow for `F-VLT-43` (`≥ 80 fps`) and the `45 ms` T1 tracking deadline (`NF-VLT-18`).
2. **Calibration vulnerability in a cropped view:** `ADR-VLT-012` specifies automatic camera calibration at every startup from ArUco frame markers (`F-VLT-12`: `≥ 4` markers on `≥ 2` planes, `reprojection_error_px ≤ 0.5 px`). Even when markers fit inside the `640 × 480` FOV (e.g., under the proposed `400 mm` compact cube of `ADR-VLT-026`), fitting all 9 intrinsic parameters (`fx, fy, cx, cy, k1, k2, p1, p2, k3`) plus 6 extrinsic parameters (`R, t_mm`) from scratch in a single narrow `26.5° × 20.1°` view of fixed panel markers is poorly conditioned — radial distortion and focal length trade off with camera distance, especially with `≤ 2 mm` hand-measured marker corner uncertainty. Under an `800 mm` cube (`ADR-VLT-016`/`020`), outer markers do not even fit inside the `640 × 480` runtime FOV.
3. **Missing wire-level revocation (`CAM-R09`):** `F-VLT-12` requires excluding a moved camera (`> 2 px` reprojection error) within `1 s`, while `F-VLT-43`/`F-VLT-44` require emitting an `Observation` every frame. `camera-observation.schema.json` has no `calibration_valid` boolean, and `camera_moved` diagnostics only go to `MonitorLaptop`, not `ControlNode`. Without an explicit `Observation` revocation rule, `ControlNode`'s `ValidityGate` keeps using the cached `CameraCalibration`.

## Decision

### 1. Decouple intrinsic qualification from startup extrinsic calibration

- **Per-camera intrinsic calibration (full sensor FOV, offline once per camera/focus lock):**
  - Calibrate each camera module's intrinsic matrix `K_full` and Brown-Conrady distortion `[k1, k2, p1, p2, k3]` in the **full-sensor mode (`1640 × 1232`, `2 × 2` binned, `62.2° × 48.8°` FOV)** using multi-angle ChArUco/checkerboard images spanning the entire lens field (centre, corners, and `±30°–45°` tilts).
  - Lock focus physically and store the per-camera intrinsics locally on that node (camera-unit specific, therefore excluded from the shared `setup_revision` hash).
- **Exact intrinsic transfer to the cropped runtime mode (`640 × 480`):**
  - At runtime, read the actual `libcamera` / `picamera2` `ScalerCrop` `(x_crop_raw, y_crop_raw, w_raw, h_raw)` and sensor output size from driver metadata (never hardcode crop offsets, as kernel/libcamera versions differ).
  - When both the intrinsic calibration mode and the runtime mode use the same sensor binning (`2 × 2`, i.e. `b = 2` raw pixels per output pixel) and no extra rescaling:
    - `f_x`, `f_y` and distortion `[k1, k2, p1, p2, k3]` remain unchanged.
    - Principal point shifts by the binned crop offset:
      `c_x' = c_x - x_crop_raw / b_x`, `c_y' = c_y - y_crop_raw / b_y`.
  - If a calibration mode and runtime mode differ in binning or scale (`s_x, s_y`), scale `(f_x, c_x)` by `s_x` and `(f_y, c_y)` by `s_y` after subtracting the raw crop origin; normalized-plane distortion coefficients remain invariant.
- **Startup automatic extrinsic calibration (`Calibrator`, every boot, `≤ 10 s`):**
  - Lock exposure (`250–2000 µs`), analogue gain (`1–8`), and AWB (`digital_gain = 1`) in `≤ 5 s` (`ADR-VLT-020`).
  - Detect `DICT_4X4_50` ArUco markers (`≥ 4` complete markers on `≥ 2` distinct cube planes) with sub-pixel corner refinement (`CORNER_REFINE_SUBPIX`).
  - **If using single-mode compact geometry (`ADR-VLT-026`, `400 mm` cube):** solve extrinsics directly in `640 × 480` via `solvePnP` using the transferred `(K_crop, distortion)`.
  - **If using two-mode `800 mm` geometry (full-FOV startup):** capture startup frame(s) in `1640 × 1232` using `(K_full, distortion)`, solve `solvePnP`, switch to `640 × 480`, transfer `K_full → K_crop` via `ScalerCrop`, and verify `reprojection_error_px ≤ 0.5 px` on markers visible inside the runtime crop.
  - Convert OpenCV `solvePnP` output `(rvec, tvec)` (cube → camera) to the `CameraCalibration` wire convention (`R = R_cv^T`, `t_mm = -R_cv^T @ tvec`, so `t_mm` is the camera optical centre in cube mm and `R` maps camera right/down/forward axes into cube axes).
  - Reject calibration (`calibration_failed`, no `CameraCalibration` sent) if `reprojection_error_px > 0.5 px`, `det(R) ≠ +1`, `f_x, f_y ≤ 0`, or `< 4` markers on `< 2` planes.

### 2. Cropped runtime FOV rules for `PoseChecker` and `Detector`

- **No mode switching during tracking:** `PoseChecker` (`F-VLT-12`) runs exclusively on the active `640 × 480` runtime stream (separate low-priority process on core 2, checked-exposure gap `800–900 ms`, CPU WCET `≤ 40 ms`) so it never interrupts the `80–120 fps` tracking loop.
- **Marker visibility inside the runtime crop:** Every installation layout **must** place enough ArUco markers inside each camera's cropped `640 × 480` runtime FOV (`≥ 2` complete markers, ideally `≥ 3–4` markers on `≥ 2` planes clear of the nominal ball path) so `PoseChecker` can compute corner reprojection residuals without widening the FOV.
  - Under `ADR-VLT-026` (`400 mm` cube), all 12 markers are inside the `640 × 480` crop.
  - Under an `800 mm` setup, markers outside the `640 × 480` crop cannot participate in runtime pose checks; `PoseChecker` uses only the subset of markers falling inside the runtime crop.
- **Masking static markers in `Detector`:** Because stationary white marker margins (`15–20 mm`) inside the cropped `640 × 480` runtime FOV can mimic or merge with the white ball, `Detector` masks known projected marker rectangles (using the validated calibration) or rejects non-moving blobs matching marker coordinates.
- **Rolling-shutter readout timing:** Row timestamps (`t_ball_sample_ns`, `t_spot_sample_ns`) are rectified using the active `640 × 480` cropped readout timing (`480` active rows), not full-sensor `1232`-row readout timing.

### 3. Wire-level calibration invalidation (`CAM-R09`)

- When `PoseChecker` observes median marker corner shift `> 2.0 px` (or calibration has not yet succeeded at boot):
  1. `CameraNode` marks its local state **not calibrated**, logs `camera_moved` (or `calibration_failed`), and stops announcing valid `CameraCalibration` messages.
  2. `CameraNode` continues sending `Observation` messages every frame per `F-VLT-43` with `calibration_id` set to the **all-zero 64-hex sentinel (`"0000...0000"`)**.
  3. `ControlNode`'s `ValidityGate` (`F-VLT-44`) treats `"0" * 64` as **never valid** (never cached, never matched) and immediately transitions that camera's status away from usable tracking, excluding it within `≤ 1 s` (`900 + 6 + 40 + 13 + 25 + 11 = 995 ms ≤ 1000 ms` per `camera-profile.json`).
  4. Re-adoption requires a new valid `CameraCalibration` with a fresh SHA-256 `calibration_id` (after restart or — if two-mode recovery is enabled — recalibration). Delayed packets carrying the prior `calibration_id` remain rejected once superseded or invalidated.

## Alternatives considered

1. **Estimate full intrinsics + extrinsics from scratch on every boot in `640 × 480`:** Rejected because the `26.5° × 20.1°` cropped view of coplanar/orthogonal cube panels gives weak leverage on radial distortion (`k1..k3`) and focal length, increasing 3D triangulation error and failing `0.5 px` / `≤ 10 mm` perception budgets.
2. **Run runtime tracking in full-FOV `1640 × 1232`:** Rejected because IMX219 tops out at `≈ 42 fps` (`~24 ms` period), violating `F-VLT-43` (`≥ 80 fps`) and `NF-VLT-18` (`T1 p99 ≤ 45 ms`).
3. **Add a new `calibration_valid` field to `Observation` schema:** Deferred; using `"0" * 64` keeps `camera-observation.schema.json` v1 wire-compatible without breaking existing schema validators, though `ControlNode` team review (`CAM-R09`) is required before `S1`/`S2`.

## Consequences

- **Camera team:** Implements offline full-FOV ChArUco calibration script, `ScalerCrop` metadata reader & `K_full → K_crop` transform in `camera/calibrator.py`, runtime `PoseChecker` over markers visible inside the `640 × 480` crop, static marker masking in `Detector`, and `"0" * 64` invalidation in `CameraNode`.
- **Control team:** Confirms `ValidityGate` rejects `calibration_id == "0" * 64` immediately and drops any cached `CameraCalibration` when a camera switches to `"0" * 64` (`CAM-R09`).
- **Schema follow-up (after team/sponsor decision on `ADR-VLT-026`):** If `ADR-VLT-026` (`12` markers) is accepted, update `camera-calibration.schema.json` (`marker_count` / `marker_ids` bounds) and `camera-profile.json` together with the final `ADR-VLT-026` revision.
- **Handbook:** Step-by-step math and operational calibration instructions are documented in `../VLT/camera-calibration-guide.md`.

## Traces to

`F-VLT-12`, `F-VLT-13`, `F-VLT-17`, `F-VLT-24`, `F-VLT-28`, `F-VLT-31`, `F-VLT-43`, `F-VLT-44`, `NF-VLT-18`, `NF-VLT-21`, `NF-VLT-32`, `NF-VLT-35`, `ADR-VLT-012`, `ADR-VLT-020`, `ADR-VLT-026`
