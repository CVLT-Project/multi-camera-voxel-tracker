# Integration test: camera nodes with control and galvo

**Branch:** `test/camera-integration` · **Hardware sessions:** up to 2026-12-17 · **State:** paused, next steps below

This branch was made outside the build workflow in `planning/`. Its debug changes are not for main. What should stay must go through the concept, ADRs and the build workflow (see [To-do](#to-do)).

## 1. Setup

| Node | Address | Role in the test |
|---|---|---|
| camera0, camera1, camera2 | 192.168.50.10 / .11 / .12 | Raspberry Pi 3 B+ with IMX219 (640×480), ball and laser-spot detection |
| control | 192.168.50.20 | PTP grandmaster, fusion, mode machine, galvo calibration |
| galvo | 192.168.50.30 | Laser team's galvo node (Rust) |
| laptop | 192.168.50.100 | Monitor (`http://127.0.0.1:8080`) |

Test object: the 400 mm marker cube with ArUco markers on the floor and two walls, and a ball hanging on a string. The ball was first matte white. Later it was painted blue.

## 2. Result in short

| Area | Result |
|---|---|
| Time sync (PTP) | Works: all nodes synced, offsets mostly under 0.1 ms. It took manual work after clock jumps (§3.1) |
| Camera calibration | All three cameras calibrate, but only with the debug limit of 5 px. Measured RMS: camera0 2.2–3.5 px, camera1 1.0–1.4 px, camera2 1.5–1.8 px (limit F-VLT-12: 0.5 px) |
| Ball detection | Works on all three cameras with the blue ball: 80 of 80 monitor updates per camera, in dim and lit rooms (§3.3) |
| Frame rate | 43–45 fps instead of the target. A camera's processing takes 14–16 ms per frame instead of the 4 ms budget (§3.4) |
| Control ↔ galvo | Bug found and fixed: starting the galvo scan delayed one target and caused `galvo_timeout` (§3.5) |
| Galvo calibration | **Fails** with `spot_lost`: too few cameras see the laser spot at the same time (§3.6) |
| Safety | False laser spot on camera1 (lit wooden post) latches SAFE with `spot_while_laser_off` (§3.7) |

End-to-end tracking with the laser was **not reached**. The test stops at the galvo calibration.

## 3. Findings

### 3.1 Time sync

- The Pis have no real-time clock. After a reboot, the clock comes back at the last saved time. Once the control node's clock was set by hand and jumped about 20 h; another time it came back about 43 h behind. The cameras then reported their observations as `too_old`.
- After its first sync, `ptp4l` steps the clock only after a restart. A later large offset needs `sudo systemctl restart ptp4l` on the affected node. camera2 was 1.4 h off until its `ptp4l` was restarted.
- OpenBLAS/OpenMP worker threads in the camera process kept the CPU busy and delayed `ptp4l`: offset 0.4–0.6 ms. With `OPENBLAS_NUM_THREADS=1` and `OMP_NUM_THREADS=1` it went under 0.1 ms.
- The galvo clock was off by 123 ms at first, later by days. The laser team fixed that on their node.

### 3.2 Camera calibration

- The cameras reach 1–3.5 px, not 0.5 px. For the test, the limit is 5 px (`debug_calibration_max_reprojection_px`).
- The pose check (every second) often reported a moved camera, which removed the calibration until restart. For the test it only reports (`debug_pose_check_warn_only`).
- camera2 needs at least 4 markers on each of two planes. With the ball in front of a marker it saw only 3 on one wall and failed until the ball moved.
- Calibration runs only at the start of a camera node. Exposure, gain and white balance are also measured once at the start and then locked. **After a lighting change, restart the camera nodes.**

### 3.3 Ball detection

The fixed luma threshold of the concept (matte white ball) didn't work in the room light. The ball was darker than the threshold, and white marker frames were taken for the ball.

![camera0: white ball found with the relative threshold](images/01_white_ball_camera0.png)

*camera0, white ball found by the threshold relative to the background (red circle).*

- **White ball:** the threshold became relative to the background and to the ball itself. Square, hollow or string-like candidates are rejected; at most 3 candidates are checked per frame.
- **Blue ball:** in the room light the blue ball is as bright as the board, so no brightness threshold finds it.

![camera0: blue ball in dim light](images/02_blue_ball_dim_camera0.png)

*camera0, blue ball in dim light: about as bright as the board.*

  - The first version took "bluer than red and green". It worked in dim light, but under the lamp the board and frames turned bluish too (camera0: 0 of 40 frames).
  - The current version uses the ratio 1 − 2R/(G + B). The blue paint reflects almost no red: the ball scores about 0.99, everything else at most 0.71. It also covers the shaded side of the ball, so the centre is no longer pulled to the lit side.

![blue ratio image and mask on camera0](images/03_blue_ratio_mask_camera0.png)

*Left to right: ball (brightened), ratio image, mask with the fitted circle. Top: dim light, bottom: lamp on.*

  - On saved frames: camera0 dim 40/40, camera0 with lamp 36/40, camera1 40/40, no false detections. Live: 80 of 80 monitor updates on each camera.

![blue ball on the three cameras](images/04_blue_ball_three_cameras.png)

*camera0, camera1 and camera2 with the lamp on; all three find the ball.*

### 3.4 Frame rate and CPU

- The first relative detector checked about 37 candidate regions per frame (90 ms per frame). The fix: at most 3 candidates, larger minimum size, tracked candidate first.
- The BLAS threads (§3.1) cost CPU as well.
- Now: 43–45 fps; the colour ratio cost about 10 fps compared with the brightness check. A camera's processing takes 14–16 ms per frame, the budget is 4 ms. Every frame over the budget is reported as an incident.
- camera1 ran at about 69 °C and had hit the soft temperature limit (`vcgencmd get_throttled` 0x80008).

### 3.5 Galvo timeout at the start of the galvo calibration (fixed)

Every start of the galvo scan ended in SAFE with `galvo_timeout`, within 15 ms.

- The cause was in the control node: `start_scan` built and filtered the whole search spiral (about 1600 cells) inside one 10 ms control step. On the control Pi that took 12 ms, 44 ms the first time.
- The target of that step reached the galvo 15–18 ms after its placement time. The galvo rejected it as expired and reported `laser_off_reason: "timeout"`; the control node treats that as a safety fault.
- Fix (`cca9053`): the spiral is built once when the node starts, and the points are taken one at a time, same points in the same order. `start_scan` now takes 0.04–0.15 ms on the control Pi. This is a real bug, not a debug change: **it belongs on main.**

### 3.6 Galvo calibration fails: `spot_lost`

After the fix, the scan runs and finds the laser spot on the wall x = 400 mm. It then fails with `spot_lost`. A measurement needs the spot seen by at least 2 cameras in 3 frames, within 150 ms of each mirror move.

| Camera | Spot seen | Angle to the wall x = 400 |
|---|---|---|
| camera0 | 0 of 325 frames | about 6°, almost edge-on |
| camera1 | 214 of 297 frames | about 79° |
| camera2 | 109 of 306 frames | about 34° |

![top view: camera angles to the scanned wall](images/07_camera_angles_top_view.png)

*Top view from the calibrated camera positions: camera0 looks along the wall, so it can't see the spot there.*

So only camera1 and camera2 can measure, and camera2 misses two of three frames. At about 44 fps the 150 ms window holds only about 4 frames. Each step from the found spot towards a grid target lost the spot, and the scan gave up.

![camera2 view](images/06_camera2_view.png)

*camera2's view: the x = 400 wall is on the right, seen at an angle.*

### 3.7 False laser spot

camera1 reported a red "spot" in about 10 % of frames at the lit wooden post left of the cube (green circle). With the laser off, that latches SAFE with `spot_while_laser_off`; clearing the latch needs a kill-switch press and release.

![camera1: false spot on the wooden post](images/05_false_spot_camera1.png)

*camera1, false spot on the orange-lit post (green circle).*

### 3.8 Deployment

- `deploy/update_nodes.ps1` updates the cameras. It fails on the control node, which has no git checkout; the control node was updated by copying files.
- With `-File`, PowerShell passes `-Nodes camera0,camera1` as one string. Run it with `-Command "& .\deploy\update_nodes.ps1 -Nodes camera0,camera1"`, or from a PowerShell prompt.
- Key login works on all nodes. `sudo` on the control node asks for a password unless the user logged in recently.

## 4. Debug settings in force

All of these are on `test/camera-integration` only. Details and how to change them: README, section "Debug settings".

| Setting | Effect |
|---|---|
| `debug_calibration_max_reprojection_px = 5.0` | Calibration accepted up to 5 px (F-VLT-12: 0.5 px) |
| `debug_pose_check_warn_only = true` | A failed pose check only reports; the camera stays calibrated |
| `debug_observation_max_age_ms = 150.0` | Control uses observations up to 150 ms old (25 ms by the concept) |
| `debug_ball_colour = "blue"` | Ball found by colour ratio, not as a matte white ball |
| `laser_safety_shutdown = false` (repo config, from main) | Automatic laser switch-off off. **Not** set on the control node |
| Detector changes (relative threshold, shape tests, candidate cap) | Deviate from the concept's detector |
| Monitor preview encoded in a background thread, codec bound for 5 px calibrations | Debug only |

## To-do

### Next steps

1. **Improve the laser-spot detection.** Find out why camera2 sees the spot in only a third of frames at 34°: a spot seen at an angle or a dim spot on the blue-grey board may be too weak for the red-excess test. Look at saved frames during a scan with the laser on. Check whether the spot on the blue ball is still detectable; blue paint absorbs red (hit detection F-VLT-6/7).
2. **Fix the camera positions.** Move camera0 so it sees the x = 400 wall at a steeper angle (like camera2, from the −x side). Every wall and the floor should be seen well by at least two cameras, so a galvo-calibration measurement works everywhere. Then recalibrate (camera node restart).
3. **Improve the detection frame rate.** Target: 4 ms per frame, sensor rate without skipped frames. Candidates:
   - track the ball in a small region once found, instead of searching the coarse image every frame;
   - compute the colour ratio in integers instead of floating point;
   - encode each observation once (it is encoded twice: for control and for the monitor);
   - one morphological opening instead of two; a red pre-check before the spot search;
   - sensor at 100 Hz as code default (`sensor_min_frame_us`), without changing `camera_profile.json` (setup revision).

### Further to-dos

4. **False spot on camera1:** cover the post or change the light for now. In software, search for the laser spot only inside the cube region. That changes the detector's behaviour and needs the concept.
5. **Bring the galvo-timeout fix (`cca9053`) to main**: it's a real bug, independent of the debug changes.
6. **ADR for the blue ball and the detector deviations:** the concept specifies a matte white ball with a luma threshold (NF-VLT-17, ADR-VLT-016, OQ-7).
7. **Calibration accuracy:** 1–3.5 px against 0.5 px (F-VLT-12). Better marker placement and flatness, more markers in view, camera intrinsics calibrated once with a checkerboard.
8. **Clock after reboot:** the Pis have no real-time clock. Consider `step_threshold 1.0` in `deploy/ptp4l-slave.conf` (slaves also step after the first sync), and setting the control node's time at its start (e.g. from the laptop) before the cameras sync.
9. **Lighting:** all cameras sit at the exposure cap (2 ms) and maximum gain (8) even with the lamp on. More light means less noise and a better spot/ball contrast. After every lighting change, restart the camera nodes.
10. **Deployment:** an update path for the control node without git (copy files, keep its hand-edited `config.toml`). Optionally a code-only update script (`deploy/push_files.ps1`). Passwordless `sudo` for the service restarts, if wanted.
11. **Tests on Windows:** 343 tests, 4 failures, 34 errors, most of them Linux-only. Check the new failure `test_rate_limits`.
12. **Before anything reaches main:** remove the debug settings of §4, especially `laser_safety_shutdown = false` in the repo config.
