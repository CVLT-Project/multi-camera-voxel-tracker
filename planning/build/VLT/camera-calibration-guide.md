# Camera Calibration Guide (`VLT`)

**Applies to:** `camera` nodes (`camera0`, `camera1`, `camera2`) and `control` (`ValidityGate`, `Triangulator`)  
**Related:** [ADR-VLT-012](../decisions/ADR-VLT-012-automatic-calibration.md), [ADR-VLT-020](../decisions/ADR-VLT-020-camera-acquisition-and-handoff-profile.md), [ADR-VLT-026](../decisions/ADR-VLT-026-compact-400mm-setup.md), [ADR-VLT-027](../decisions/ADR-VLT-027-camera-calibration-cropped-runtime-fov.md), [camera-profile.json](camera-profile.json), [camera-calibration.schema.json](camera-calibration.schema.json)

---

## 1. The Core Constraint: Runtime FOV ≠ Complete Sensor FOV

Each camera node uses a **Raspberry Pi Camera Module v2.1 (Sony IMX219, `3.04 mm` lens, `3280 × 2464` native sensor, `1.12 µm` pixel pitch, rolling shutter)** on a Raspberry Pi 3 Model B+.

| Sensor Mode | Active Sensor Area | Binning | Output Resolution | Approximate FOV | Max Frame Rate | Role |
|---|---|---|---|---|---|---|
| **Full-FOV mode** | `3280 × 2464` (full array) | `2 × 2` | `1640 × 1232` | `≈ 62.2° × 48.8°` | `≈ 42 fps` | **Too slow for tracking** (`< 80 fps`, breaks `T1 ≤ 45 ms`); ideal for full-lens intrinsic calibration (and wide-FOV startup if two-mode is used). |
| **Runtime fast mode (`VLT-CAM-1`)** | `1280 × 960` (central crop) | `2 × 2` | `640 × 480` | `≈ 26.5° × 20.1°` | `≈ 100–103 fps` | **Runtime tracking** (`F-VLT-43`: `≥ 80 fps`). Sees only the central portion of the lens/sensor! |

**Why this matters for calibration:**
1. **Do not solve full intrinsics (`K` + distortion) from scratch in the `640 × 480` runtime crop at boot.** In a `26.5° × 20.1°` cropped view of fixed cube markers (`≤ 2 mm` hand-measured corners), radial distortion (`k1..k3`) and focal length (`fx, fy`) are weakly observable and easily overfit to measurement noise.
2. **Intrinsics (`K_full`, `distortion`) belong to the physical lens/sensor and should be calibrated once across the full `1640 × 1232` sensor view**, then **mathematically shifted into the runtime `640 × 480` crop** using `libcamera`'s actual `ScalerCrop` metadata.
3. **Runtime pose monitoring (`PoseChecker`, `F-VLT-12`) cannot switch sensor modes** during tracking (switching would stall frames and break `T1`). Any markers used to verify pose during tracking **must lie inside the cropped `640 × 480` FOV**.

---

## 2. End-to-End Calibration Workflow

```text
[Once per camera / focus lock]
  Full-FOV 1640x1232 ChArUco capture (20-30 tilted views across whole frame)
        │
        ▼
  Intrinsic model: K_full (fx, fy, cx, cy) + distortion [k1, k2, p1, p2, k3]
  (stored locally per camera unit, focus locked)
        │
[Every camera boot, <= 10 s total]
        ├──► 1. Lock exposure (<= 5 s), gain, AWB in ordinary room light
        ├──► 2. Read libcamera ScalerCrop & SensorOutputSize -> compute K_crop
        │       (if 800 mm two-mode: solvePnP in 1640x1232, then switch to 640x480 & shift K)
        │       (if 400 mm compact ADR-VLT-026: solvePnP directly in 640x480 with K_crop)
        ├──► 3. Detect >= 4 ArUco markers (DICT_4X4_50) on >= 2 cube planes -> solvePnP
        ├──► 4. Convert (rvec, tvec) to VLT wire convention (R = R_cv^T, t_mm = -R_cv^T tvec)
        ├──► 5. Check reprojection <= 0.5 px, valid rotation, positive focal lengths
        └──► 6. Publish CameraCalibration (every 500 ms) + Observation (80-120 Hz)
```

---

## 3. Prerequisites: Physical Setup & Marker Map (`F-VLT-24`)

1. **Coordinate system (`CONTEXT.md`):** Right-handed cube coordinates in `mm`. Origin `(0, 0, 0)` at the floor corner marked `"0"`; `+x` and `+y` along the floor edges; `+z` up.
2. **ArUco targets:**
   - Dictionary: `cv2.aruco.DICT_4X4_50`.
   - Printed flat and matte (avoid specular glare under ceiling lights) on the grey cube floor (`z = 0`), far x-wall (`x = L`), and far y-wall (`y = L`), where `L = 400 mm` (`ADR-VLT-026`, 12 markers × `90 mm` + `15 mm` white margin) or `L = 800 mm` (Gate 2 baseline, 18 markers × `140 mm` + `20 mm` white margin).
   - **Cropped-FOV rule:** Verify on live `640 × 480` frames (`CN-I1`) that every camera sees at least `≥ 4` complete markers across `≥ 2` planes with shortest marker side `≥ 12 px` (for startup calibration in single-mode), OR (if two-mode `800 mm` is used) sees `≥ 4` markers on `≥ 2` planes in `1640 × 1232` and **at least 2–4 markers inside the `640 × 480` runtime crop** for continuous `PoseChecker`.
3. **Measuring `marker_map.json`:**
   - Measure all 4 outer corners of the coded black square (not the white margin!) of every marker in cube coordinates `(X, Y, Z)` mm to **`≤ 2 mm` uncertainty** (ideally `≤ 1 mm`).
   - Record corners in **OpenCV ArUco corner order**: `[top-left, top-right, bottom-right, bottom-left]` when looking directly at the marker face.
   - Hash `marker_map.json` together with installation config and `camera-profile.json` into `setup_revision` (64-hex SHA-256).

---

## 4. Step 1 — One-Time Full-FOV Intrinsic Calibration (`1640 × 1232`)

Because the IMX219 lens has unit-to-unit focal/principal-point tolerances and radial distortion (`k1, k2, p1, p2, k3`), calibrate each camera module **once** after fixing its focus ring:

1. **Configure `picamera2` in full-FOV `2 × 2`-binned mode:**
   - `size = (1640, 1232)` (ensure `sensor={'output_size': (1640, 1232)}` so `libcamera` uses the full `3280 × 2464` array binned `2 × 2`, NOT a crop).
   - Lock manual exposure/gain briefly so corners are crisp and motion-free.
2. **Capture 20–30 images of a flat ChArUco board** (preferred over plain checkerboard because partial corner visibility near image edges is still usable):
   - Cover the **entire `1640 × 1232` image** — especially corners and edges, where radial distortion `k1, k2` is strongest.
   - Include strong perspective tilts (`±30°–45°` pitch/yaw/roll) and varied distances so `fx, fy` decouple cleanly from board distance.
3. **Solve intrinsics with OpenCV (`cv2.calibrateCamera` / `cv2.aruco.calibrateCameraCharuco`):**
   - Start with standard 5-parameter Brown-Conrady distortion `[k1, k2, p1, p2, k3]` (or fix `k3 = 0` if residuals do not improve and `k3` is noisy; verify `reprojection < 0.3 px` across all images).
   - Sanity check against nominal IMX219 (`f = 3.04 mm`, `2 × 2` binned pixel pitch `= 2.24 µm`):
     - Expected focal length: `f_nominal ≈ 3.04 mm / 0.00224 mm/px ≈ 1357 px` (in `1640 × 1232` binned pixels).
     - Expected principal point `(cx, cy)` near `(820, 616)` within lens-mount tolerances.
4. **Save locally per camera unit** (e.g. `/etc/vlt/camera_<id>_intrinsics.json` with camera serial/sensor info, `calibration_mode_size: [1640, 1232]`, `sensor_binning: [2, 2]`, `K_full`, `distortion`). Do **not** include per-camera intrinsic files in the shared `setup_revision` if nodes carry unit-specific intrinsics, or keep an explicit per-camera manifest entry per `F-VLT-24`.

---

## 5. Step 2 — Transferring Intrinsics to the Cropped Runtime Mode (`640 × 480`)

When `FrameSource` opens the fast runtime stream (`640 × 480`, `80–120 fps`), `libcamera` crops the sensor array before output. **Never hardcode the crop offset** because Raspberry Pi kernel / `libcamera` updates can shift the crop origin by several pixels.

At runtime, query `picamera2` / `libcamera` metadata (`ScalerCrop`, `PixelArraySize`, and stream configuration):

Let:
- `(x_crop_raw, y_crop_raw, w_crop_raw, h_crop_raw)` = `ScalerCrop` rectangle in **native `3280 × 2464` sensor coordinates** for the `640 × 480` runtime mode.
- `(x_cal_raw, y_cal_raw, w_cal_raw, h_cal_raw)` = `ScalerCrop` of the `1640 × 1232` calibration mode (typically `(0, 0, 3280, 2464)`).
- Scale factors from full-FOV calibration pixels to runtime pixels:
  $$s_x = \frac{w_{\text{out,run}}}{w_{\text{crop,raw}}} \bigg/ \frac{w_{\text{out,cal}}}{w_{\text{cal,raw}}}, \qquad s_y = \frac{h_{\text{out,run}}}{h_{\text{crop,raw}}} \bigg/ \frac{h_{\text{out,cal}}}{h_{\text{cal,raw}}}$$
  *(For standard IMX219 `1640×1232` and `640×480`, both use `2 × 2` binning with no ISP rescaling, so $s_x = s_y = 1.0$, and `b_x = b_y = 2`.)*

Then the intrinsic matrix $K_{\text{run}}$ for the **`640 × 480` `Observation` pixel plane** is:

$$f_{x,\text{run}} = s_x \, f_{x,\text{full}}, \qquad f_{y,\text{run}} = s_y \, f_{y,\text{full}}$$

$$c_{x,\text{run}} = s_x \left(c_{x,\text{full}} - \frac{x_{\text{crop,raw}} - x_{\text{cal,raw}}}{b_{x,\text{cal}}}\right), \qquad c_{y,\text{run}} = s_y \left(c_{y,\text{full}} - \frac{y_{\text{crop,raw}} - y_{\text{cal,raw}}}{b_{y,\text{cal}}}\right)$$

And for standard `2 × 2` unscaled crop (`1000, 752` raw crop origin → `500, 376` binned offset):
$$c_{x,\text{run}} = c_{x,\text{full}} - 500, \qquad c_{y,\text{run}} = c_{y,\text{full}} - 376$$

**Distortion invariance:** Because OpenCV's Brown-Conrady coefficients `[k1, k2, p1, p2, k3]` act on **normalized pinhole coordinates** `((u - c_x) / f_x, (v - c_y) / f_y)`, they **stay identical** after shifting `(c_x, c_y)` (and/or scaling `f_x, f_y`).

> **Self-check:** Project a known 3D point with `(K_full, distortion)` and subtract `(500, 376)` from `(u, v)`. Projecting the same 3D point with `(K_run, distortion)` must match within floating-point precision (`< 1e-9 px`).

---

## 6. Step 3 — Startup Extrinsic Calibration (`Calibrator`, `≤ 10 s`)

At every camera node start (`F-VLT-12`, `F-VLT-17`):

1. **Exposure & gain lock (`≤ 5 s`, `ADR-VLT-020`):**
   - Run bounded AE/AGC/AWB (`exposure_us ∈ [250, 2000]`, `analogue_gain ∈ [1, 8]`, `digital_gain = 1`, white-ball luma target `160–220`).
   - Freeze exposure, gain, and AWB gains until process restart.
2. **Capture calibration frame(s):**
   - **Single-mode compact setup (`ADR-VLT-026`, `400 mm` cube):** capture directly in `640 × 480` using `K_run`.
   - **Two-mode wide setup (`800 mm` cube):** capture in `1640 × 1232` using `K_full` (if full cube does not fit in `640 × 480`), then switch `picamera2` to `640 × 480` and compute `K_run` via Step 2.
   - *(Tip: Averaging corner coordinates across 3–5 stationary frames at startup reduces pixel detection jitter before `solvePnP`.)*
3. **ArUco detection & validation:**
   - Detect `DICT_4X4_50` markers with `CORNER_REFINE_SUBPIX`.
   - Filter to marker IDs present in `marker_map.json`.
   - Check `F-VLT-12` coverage rule: **at least `4` complete markers on each of at least `2` distinct planes** (e.g., floor `z = 0` and far x/y wall). If fewer → abort and log `calibration_failed` (`too_few_markers`).
4. **Pose estimation (`solvePnP`):**
   - Match the `4 × N` detected 2D corners `(u, v)` to their 3D cube coordinates `(X, Y, Z)` in mm.
   - Run `cv2.solvePnPRansac` (or `SOLVEPNP_SQPNP`) followed by `cv2.solvePnP(..., flags=cv2.SOLVEPNP_ITERATIVE, useExtrinsicGuess=True)` on inliers using `(K_plane, distortion)`.
5. **Convert to VLT wire convention (`camera-calibration.schema.json`):**
   - OpenCV returns `rvec, tvec` mapping **cube → camera**:
     $$p_{\text{cam}} = R_{\text{cv}} \, p_{\text{cube}} + t_{\text{cv}}$$
   - The VLT contract defines `R` as **camera axes → cube axes** and `t_mm` as **camera optical origin in cube coordinates**:
     $$R_{\text{cv}}, \_ = \text{cv2.Rodrigues}(\text{rvec})$$
     $$R = R_{\text{cv}}^{T}, \qquad t_{\text{mm}} = -R_{\text{cv}}^{T} \, t_{\text{cv}}$$
   - Store `R` row-major (9 floats) and `t_mm` (3 floats) in `CameraCalibration`.
6. **Acceptance gates before publishing:**
   - **Reprojection error:** `reprojection_error_px ≤ 0.5 px` (RMS/mean Euclidean error across all `4 × N` corners, checked in the `640 × 480` observation plane; if two-mode, also re-verify markers visible inside `640 × 480` after switching modes).
   - **Matrix validity:** `f_x > 0`, `f_y > 0`, `|det(R) - 1.0| < 1e-6`, `||R^T R - I|| < 1e-6`, all numbers finite.
   - **Sanity check on `t_mm`:** Every visible marker has positive camera-frame depth `Z_cam > 0`, and `t_mm` lies within expected mounting bounds.
7. **Publish:**
   - Compute `calibration_id` = SHA-256 over canonical `(profile_id, camera_id, session_id, setup_revision, K_run, distortion, R, t_mm)`.
   - Send `CameraCalibration` (`≤ 1400 B` UTF-8 JSON over UDP) immediately and repeat every `500 ms`.

---

## 7. Step 4 — Runtime Pose Monitoring & Revocation (`PoseChecker`, `CAM-R09`)

1. **Runs in a separate low-priority process on core 2** (`camera/pose_checker.py`), reading snapshots of the active `640 × 480` runtime stream at an exposure gap of `800–900 ms` (`WCET ≤ 40 ms`) — **never** switching sensor mode and **never** blocking core 3 (`camera_action`).
2. **Project expected markers:** Using `(K_run, distortion, R, t_mm)`, project `marker_map.json` corners onto the `640 × 480` plane and keep only markers expected well inside `[0..639] × [0..479]` (with `≥ 10 px` border margin).
3. **Detect & compare:** Detect visible markers in small ROIs around expected corners (or full `640 × 480` frame in the separate process). Compute corner error `||u_detected - u_projected||_2`.
   - Ignore individual markers temporarily occluded by the swinging ball (`> 2` visible corners / marker outlier check).
   - If the **median corner residual across visible markers exceeds `2.0 px`**, trigger `camera_moved` (`≤ 1 s` end-to-end exclusion per `F-VLT-12`).
4. **Revocation protocol on the wire (`CAM-R09`):**
   - Stop broadcasting the old `CameraCalibration`.
   - Continue sending per-frame `Observation` messages (`F-VLT-43`) with **`calibration_id = "0" * 64`** (64 hex zeros) so `ControlNode`'s `ValidityGate` immediately drops the stale calibration and marks the camera invalid on the next fusion slot (`≤ 1 s` total).
   - Do not re-enable `calibration_id` without a fresh calibration pass and new `calibration_id`.

---

## 8. Downstream Coupling to Note

- **Rolling-shutter rectification (`F-VLT-43`):** In the cropped `640 × 480` runtime mode, the ISP reads `480` active rows (not `1232`). Rectify `t_ball_sample_ns` and `t_spot_sample_ns` to `t_exposure_ns` (frame-mid exposure) using the `640 × 480` row time (`≈ 18.9 µs/row`, verified via `libcamera` frame metadata).
- **Ball detector masking:** Project known markers inside the cropped `640 × 480` FOV and mask their white borders so stationary marker margins never cause false white-ball detections when the ball passes near/over them.
- **Galvo calibration (`F-VLT-13`) & Arming check (`F-VLT-31`):** `ControlNode` only starts galvo scan / arming check once `≥ 2` (normally 3) cameras have validated `CameraCalibration`. If a two-mode `800 mm` layout is used where scan points lie outside the `640 × 480` crop, `GalvoCalibration` must run in `1640 × 1232` before switching to `640 × 480` tracking; under the `400 mm` compact layout (`ADR-VLT-026`), all 27 scan points and 3 check points stay inside `640 × 480`.

---

## 9. Verification Checklist (before `S2` / `S4` acceptance)

| Check | What to verify | Pass criterion |
|---|---|---|
| **Offline intrinsics** | Full-FOV `1640 × 1232` ChArUco fit per camera | Mean reprojection error `< 0.3 px`, `fx, fy` consistent with `~1357 px` |
| **Crop transfer (`CN-L4`/`CN-L8`)** | `K_full → K_run` using live `ScalerCrop` metadata | Synthetic projection agreement `≤ 0.1 px`; live marker reprojection `≤ 0.5 px` in `640 × 480` |
| **Cropped FOV coverage (`CN-I1`)** | Live `640 × 480` capture at `≥ 80 fps` on Pi 3 | Whole target envelope + required `PoseChecker` markers in view (`≥ 10 px` margin) |
| **Startup calibration (`CN-I4`, `CN-T8`)** | Cold boot in normal room lighting | Exposure lock `≤ 5 s`, total calibration `≤ 10 s`, `reprojection_error_px ≤ 0.5 px`, `≥ 4` markers on `≥ 2` planes |
| **Moved camera exclusion (`CN-L10`, `CN-I5`)** | Physically rotate camera past `2 px` shift | `camera_moved` logged, `Observation.calibration_id == "0"*64`, `ControlNode` excludes camera within `≤ 1 s` |
| **Camera restart (`CN-I9`)** | Restart one camera node mid-run | New `session_id`, recalibration `≤ 10 s`, peer nodes undisturbed |
