# Camera node: open problems from the hardware debug session (2026-12-09)

Test setup: one Raspberry Pi 3 with an IMX219 camera (VLT-CAM-1, 640×480), the 400 mm marker cube with 12 hand-placed ArUco markers, and the monitor on a laptop over WLAN.

This branch (`debug/camera-exposure-gain`) was made **outside the build workflow** in `planning/`. Its code changes and the solutions below are proposals. Anything adopted has to go through the concept, ADRs and build workflow, not be merged as is.

Status: **fixed in branch** = code is on this branch (not pushed, not reviewed) · **open** = no change made.

## 1. Calibration misses the 0.5 px limit (open)

- **Observed:** all 12 markers are detected, but the reprojection RMS stays at 1.29–1.31 px against the 0.5 px limit (`calibration_max_reprojection_px`), so the node never calibrates. Debug runs used a launcher that raises the limit to 3 px (the config validator caps it at 0.5).
- **Cause:** the markers were placed by hand and are 1–4 mm away from their coordinates in the marker map. Camera motion added to this at first (2.4 px jitter) until the camera was re-mounted.
- **Possible solutions:**
  1. Print each side's markers on one A3 sheet with exact positions. The PDF and the matching marker map exist already (`markers_400mm_a3.pdf`, `marker_map_400mm_a3.json`, 400 × 280 mm area per side). Then mount the sheets and deploy the map.
  2. Measure the placed markers once (e.g. from several calibrated views) and write the measured positions into the marker map.
  3. If 1 and 2 still don't reach 0.5 px, review the limit in the concept, based on what it means for 3D accuracy.

## 2. Pose check reports a moved camera too easily (open)

- **Observed:** a false `camera_moved` at a median corner error of 2.09 px against the 2.0 px limit (`pose_check_max_error_px`). The real drift was 3.5 px/min at first, and about 1 px/min after the camera was re-mounted.
- **Cause:** the remaining calibration error (problem 1) plus slow mechanical creep of the mount leave little margin below 2.0 px.
- **Possible solutions:**
  1. Fix problem 1 first. A lower calibration residual leaves more margin.
  2. Mount the camera rigidly (the drift is mechanical).
  3. Require the limit to be exceeded over several consecutive checks before revoking the calibration.

## 3. No recalibration after a move until restart (open, spec question)

- **Observed:** after `camera_moved` the node stays uncalibrated until it is restarted, even once the camera is back in a stable position. This happened again today when the grid was moved.
- **Cause:** this is the specified behaviour. F-VLT-12 calls for calibration at start and excludes a moved camera; open question OQ-18 covers how a moved camera comes back.
- **Possible solutions:**
  1. Resolve OQ-18: recalibrate automatically once the markers have been stable for N seconds.
  2. Keep the spec and restart the node through a supervisor (systemd) or a monitor command.

## 4. Exposure clamp darkened the image (fixed in branch: `4c8dafb`)

- **Observed:** auto-exposure settled at 12.45 ms and gain 5.12 in the lab. The node clamped the exposure to the 2 ms maximum but kept the gain, so the image came out about 6× darker than auto-exposure intended.
- **Fix in branch:** `lock_exposure_gain()` in `src/camera/frame_source.py` moves the clamped-away factor into the gain, up to the gain limit of 8. Unit tests are in `src/tests/camera/test_frame_source_exposure.py`.
- **To do:** take the fix through the build workflow, or reject it there.

## 5. Ball too dark in room light (open, requirement at risk)

- **Observed:** with the lamp off (ADR-VLT-016 and ADR-VLT-020 allow room light only), the ball's luma has a median of 76 and a maximum of 103 at the allowed maximum of 2 ms exposure and gain 8. The target is 160–220 and the detector threshold is 150, so 0 % of frames detect the ball.
- **Threshold 70 test** (debug profile):

  | Run | Frames | Ball reported | Note |
  |---|---|---|---|
  | Ball present, running node | 3000 | 18.3 % | radius 9.7 px (true about 12–13), position ±0.3 px |
  | Ball present, running node | 3000 | 9.4 % | radius about 8.8 px |
  | Ball present, fresh start | 3000 | 33.5 % | radius about 9.5 px |
  | Ball removed, running node | 3000 | 0 | no false detections |
  | Ball removed, fresh start | 3000 | 0 | no false detections |

  A lower threshold doesn't cause false detections, but it finds the ball in too few frames, and the radius comes out too small because only the brightest core passes the threshold.
- **Cause:** about 2× too little light at the limits ADR-VLT-020 allows.
- **Possible solutions:**
  1. Brighter room lighting (about 2×) in the test room. This needs no spec change.
  2. A decision on ADR-VLT-020 / ADR-VLT-016: allow a lamp, a longer exposure (more motion blur) or a higher gain (more noise).
  3. Optics or target: a faster lens (larger aperture), or a brighter / more reflective ball.
  4. Detector redesign: set the threshold from the ball measured at startup (rest position), or detect by difference from a background reference across the whole image instead of an absolute luma threshold. That requires an ADR change (ADR-VLT-028 currently limits the reference to the marker regions).

- **Tried in this branch (solution 4, detector part):** the ball threshold is now relative. A candidate must stand out from the background (median luma) by `ball_min_contrast` (25), and each candidate is cut at half its own contrast (`ball_edge_fraction` 0.5, from its median luma, so a saturated laser spot on the ball doesn't raise the cut). `ball_luma_threshold` is no longer used. In simulated room light (ball 76–103 luma, darker rim, noise σ 4) the ball is found in ≥ 58 of 60 frames, radius within 1.5 px; nothing is found without a ball. Cost on the PC: 0.26 ms per frame instead of 0.17 ms, with OpenCV set to 1 thread (it was slower with more). Still to check on the rig: detection rate, false detections, `camera_action` time. Deviates from the concept (detector: "threshold on luma"); needs an ADR before main.
- **Rig run with that version:** camera0 found the resting ball, but uncalibrated cameras (no marker regions) took a white marker frame for the ball, and `camera_action` went to 17–149 ms (fps 18–38) because `cv2.setNumThreads(1)` slowed the whole camera process. Fixed: the thread setting is removed; coarse candidates must be solid, not elongated and fill their box like a disc (marker frames are hollow or broken into thin fragments), and each is searched separately (merging their regions joined the ball with nearby frames); a 5×5 opening cuts the pendulum string off the ball; fine shape tests: fill of its own outline ≥ 0.85, of its enclosing circle ≥ 0.75. On the rig images: camera0 ball found at its rest position (radius 17.5 px), no marker taken for the ball. camera2's ball is too dark (top 70, lower half 40 luma, background 23) and touches a marker frame in the image: it needs more light or another view.

- **Rig run, profile of camera1 (2026-12-16):** 10 fps, 90 ms per frame. cProfile: the detector checked about 37 candidate regions per frame in the dark image at gain 8 (noise clumps, marker frame fragments), each with smoothing, morphology and component labelling. Fixed: coarse candidates must be at least 70 % of the smallest ball diameter, and at most `ball_max_candidates` (3) are checked per frame: the one holding the last ball position first, then the most disc-like (empty box corners, fill near π/4). On a noisy copy of the rig image: 1.1 regions per frame instead of 32, ball found in 30 of 30 frames, 0.7–1.0 ms per frame on the PC instead of 6.75 ms.
- **Busy-waiting math threads:** NumPy's OpenBLAS worker threads spun between calls and took about a core of system time, which starved `ptp4l` (clock offset 0.4–0.6 ms, camera1 unsynced half the time). With `OPENBLAS_NUM_THREADS=1` and `OMP_NUM_THREADS=1` the offset went back below 0.1 ms. The camera node now sets both at start.

- **Ball painted blue (2026-12-17), `debug_ball_colour = "blue"`:** in room light the blue ball is as bright as the board (luma ~36) but stands out by colour: blue excess B − max(R, G) about 33 against ≤ 7 for board, marker frames and wood (preview JPEG; raw frames: ball 60–80 ×2 gain, board noise mostly < 30). The detector uses the blue-excess image (×2) with stronger smoothing (7×7), a 7×7 opening, a minimum level of 30 over the background, and instead of the enclosing-circle test the share of the blob inside its equal-area circle (≥ 0.8), with the centre taken from that circle (the string's lobe does not pull it). No marker-region reference is needed. On 40 raw frames per camera: camera1 40/40, camera0 33/40 (1 small noise blob once), centre stable within 0.3 px, about 1 ms per frame on the PC. **Update, room light on:** under the brighter, cooler light the board and white frames turned bluish (excess up to ~20), camera0 found the ball in 0/40 frames. Now the feature is the ratio 1 − 2R/(G+B) on a 3×3-smoothed image (pixels with (G+B)/2 < 15 count as 0), mapped 0.5…1 → 0…255: ball ≈ 0.99, everything else ≤ 0.71 (99.9th percentile) in dim and lit frames. Minimum level 100 over the background, 5×5 smoothing. camera0 dim 40/40, camera0 lit 36/40, camera1 40/40, no false detections. The ratio also gives the whole ball including its shaded side; the excess method found only the lit part (centre about 5 px off, radius 14 instead of 17.6). Exposure, gain and white balance are measured once at start and locked (frame_source), so after a lighting change the camera nodes need a restart. **Open:** a red laser spot on a blue ball is much dimmer than on white (blue paint absorbs red), so spot-on-ball detection (hit, F-VLT-7, aiming error F-VLT-6) has to be checked. A coloured ball deviates from NF-VLT-17 / ADR-VLT-016 (matte white ball): needs an ADR before main.

## 6. Frame rate below target and loop over its time budget (partly fixed in branch: `41c2463`)

- **Observed:**
  - With the sensor at 120 fps, the node reaches well under 80 fps. Any pass over 8.3 ms skips a frame (newest-frame-only capture), so the rate falls toward 60.
  - With the sensor at 100 fps: median 85.8 fps (F-VLT-43 asks for ≥ 80).
  - Pass log at 100 fps: median pass 4.93 ms, and 95.6 % of passes exceed the 4 ms camera action budget (T1 step 2). Detection takes 3.71 ms on average (5.0 ms at threshold 70).
  - The monitor image (JPEG) takes 12–14 ms in the loop at 5 Hz, and causes most passes over 10 ms. The first pass after calibration took 75 ms.
- **Fix in branch:** `capture.sensor_frame_rate_hz` in the camera profile sets the sensor rate within the profile's 80–120 fps (default unchanged at 120).
- **Monitor image moved out of the loop (in branch, not yet measured on the Pi):** `src/camera/monitor_image_worker.py` scales, annotates and JPEG-encodes the preview in a background thread. The loop only hands over the newest frame and never waits. The thread is created before the loop switches to SCHED_FIFO and stays off the loop's core 3, so it can't hold the GIL while the loop waits for it. It's used on the real camera; simulation and tests keep the inline path. The Windows test run shows the same results as without the change. The tests on the Pi and the frame-rate measurement are still to do.
- **Possible solutions:**
  1. Encode the monitor image outside the real-time loop (now in branch, see above; measure it).
  2. Use a region of interest around the last ball position, the scalability lever in the concept.
  3. Make the sensor rate an official profile value (100 fps) in ADR-VLT-020.
  4. Review the 4 ms budget against measured Pi 3 timings.
  5. Do the work that follows calibration outside the loop, to remove the 75 ms spike.

## 7. Thermal throttling on the Pi 3 (open, hardware)

- **Observed:** the SoC reaches the 60 °C soft limit and drops to 1.2 GHz (`vcgencmd get_throttled` 0x80000). That raises pass times.
- **Possible solutions:** a heatsink and a fan or a ventilated case. Report the throttle state in the node's health data so it shows on the monitor.

## 8. Node stopped without an error (open, cause unknown)

- **Observed:** once, after the Pi was moved, the node stopped without an error message. The dashboard kept showing the last fps and only marked the data as stale.
- **Possible solutions:** run the node under systemd with automatic restart. Make stale nodes obvious in the dashboard. Log the exit reason (and check power or the camera cable, since the Pi had just been moved).

## Debug-only changes on the Pi (not in the repo, to remove)

- `/tmp/vlt_debug_node.py`: launcher that raises the calibration limit to 3 px.
- `/tmp/vlt_debug_profile.json`: profile with `sensor_frame_rate_hz` 100 and `ball_luma_threshold` 70.
- Measurement scripts and logs in `/tmp`.
- Backups of the original files: `~/config.toml.bak`, `~/frame_source.py.bak`.
