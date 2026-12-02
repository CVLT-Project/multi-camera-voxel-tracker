# ADR-VLT-026 — Camera field of view: two camera modes (option A) or a smaller setup (option B)

- **Status:** proposed · 2026-12-02 · camera team; change request against the requirements approved at Gate 2 (2026-11-19), with two options for the sponsor. **Option A** keeps the approved setup and adds a second camera mode; its open points (a) and (b) were settled 2026-12-02 on the recommendations (see "Decisions on the open points"). **Option B** shrinks the setup to a 400 mm cube with a 40 mm table-tennis ball and keeps one camera mode; it changes the operating envelope of NF-VLT-1. The sponsor chooses A or B; the team reviews the whole ADR before the concept is revised.
- **Feature:** VLT
- **Would resolve (if accepted):** risk R-1 / finding A-5 (field of view of the fast mode). Option A amends ADR-VLT-016 (camera 2 position, aim point), ADR-VLT-020 (camera profile, field-of-view rule, pose check), ADR-VLT-021 (T1 input stage) and ADR-VLT-017 (calibration time includes the mode switch). Option B amends ADR-VLT-016 (whole geometry), ADR-VLT-020 (markers, camera positions), ADR-VLT-022 (error budget) and ADR-VLT-015 (galvo angle; no amplifier needed).
- **Machine-readable baseline:** ../VLT/camera-profile.json (to be updated after acceptance)

## Context

The camera is given: Raspberry Pi Camera Module v2.1 (Sony IMX219, 3.04 mm lens, 1.12 µm pixels, rolling shutter). Its 640 × 480 mode reaches ≈ 103 fps (≈ 100 fps with newer kernel drivers, which raised the minimum line length), but reads only the central 1280 × 960 sensor area, binned 2 × 2: field of view ≈ 26.5° × 20.1°. The layout of ADR-VLT-016/020 needs ≥ 45° in both directions, because every camera must see the whole cube: 18 markers on floor and two far walls (F-VLT-12), 75 galvo scan points (F-VLT-13), 3 arming check points (F-VLT-31). The full-area mode 1640 × 1232 (also binned 2 × 2) keeps 62.2° × 48.8°, but reaches only ≈ 42 fps, below F-VLT-43's ≥ 80 fps.

Tracking itself needs far less: the ball (50 mm) within the operating envelope of NF-VLT-1, i.e. a horizontal deflection of up to 300 mm from rest (centre height 300 … 346 mm on the 1000 mm pendulum).

Ideal-geometry checks (pinhole model, no distortion, ball as a 25 mm sphere over the whole envelope in every direction) gave:

- Side cameras 0 and 1 at their current positions see the whole envelope in the narrow view with ≈ 60 px margin, once aimed at the envelope's centre.
- Camera 2 at (700, 400, 2000) does not: the envelope needs ≈ 517 rows of 480. Raising it alone moves its sight lines into the suspension bridge (cross-member at x = 400, ends at x = 420).
- In the wide mode, with the new aim and camera 2 position below, every camera sees its full marker set (cameras 0/1: 18 complete markers, 6 per plane; camera 2: 12, floor and far y wall), and every one of the 75 scan points is seen by ≥ 2 cameras (50 of them by all 3).

Both modes use the same sensor, lens and 2 × 2 binning, so a calibration made in the wide mode converts exactly to the narrow mode.

The other way out is a smaller setup that fits the narrow view as a whole: a 400 mm cube fits the 640 × 480 mode from about the current camera distances (≈ 1.6–1.75 m). Option B below works this out with a 40 mm table-tennis ball, which is standard and easy to buy.

## Option A — two camera modes (800 mm cube, 50 mm ball)

### 1. Two image modes per camera

| Mode | Use | Image | Field of view | Frame rate |
| --- | --- | --- | --- | --- |
| **calibration mode** | exposure lock, camera calibration, galvo scan (F-VLT-13), arming check (F-VLT-31), recalibration | 1640 × 1232, full sensor area, 2 × 2 binned | 62.2° × 48.8° | ≈ 42 fps |
| **tracking mode** | tracking (T1, T3, T6), pose check | 640 × 480, central 1280 × 960 area, 2 × 2 binned | ≈ 26.5° × 20.1° | ≈ 100–103 fps |

The ≥ 45° field-of-view rule of ADR-VLT-020 applies to the calibration mode. For the tracking mode the rule becomes: the ball envelope of NF-VLT-1 lies inside the image with ≥ 20 px margin on every side.

### 2. Calibration transfer

Calibrate in the calibration mode, then derive the tracking-mode calibration:

- rotation, translation, focal lengths f_x and f_y and the distortion coefficients (k1, k2, p1, p2, k3) are unchanged;
- the principal point shifts by the crop offset in binned pixels: c_x' = c_x − 500, c_y' = c_y − 376 (crop origin 1000, 752 sensor pixels).

The crop offset is read from the mode libcamera reports at runtime, logged, and never taken from this document; kernel versions differ. After the switch the camera detects the markers visible in the tracking mode and requires a reprojection error ≤ 0.5 px with the derived calibration; otherwise it stays absent with a diagnostic. Exposure, gain and white balance locked in the calibration mode are carried over unchanged.

### 3. Camera mounting

| Camera | Position (x, y, z), mm | Aim point, mm | Change |
| --- | --- | --- | --- |
| 0 | (−1200, 400, 1000) | (400, 400, 320) | aim only |
| 1 | (400, −1200, 1000) | (400, 400, 320) | aim only |
| 2 | **(850, 400, 2350)** | (400, 400, 320) | position and aim |

The aim point is the centre of the ball envelope; the tracking mode is the centred crop, so one aim serves both modes. Camera 2 rises 350 mm so the envelope fits (rows ≈ 27 … 446 of 480) and moves 150 mm further out in x so its sight lines to the ball stay at x ≥ 444 mm at the bridge height (bridge ends at 420 mm). The ball appears 33–48 px wide in every camera (≥ 14 px required). The 18 markers, the scan grid and the arming check points of ADR-VLT-016/020 are kept unchanged.

### 4. Mode coordination

The camera nodes switch modes on request of the control node, since the galvo scan and the arming check are control-node activities. New state message **CameraMode** (control → camera, UDP unicast, JSON ≤ 1400 B, repeated every 500 ms and on change, latest state wins): requested mode `calibration` or `tracking`, control session, sequence. Rules:

- A camera starts in the calibration mode and calibrates (F-VLT-12) without waiting for a request.
- The control node requests `calibration` for galvo scan and arming check, and `tracking` only after the arming check has passed, with the laser off. Modes switch only while the laser is off; a switch never happens while armed, except for the recalibration of one camera (below).
- A switching camera counts as absent. The control node expects this outside tracking and does not raise a fault for it; while tracking, the existing rules of F-VLT-11 apply.
- CameraCalibration always reports the calibration of the mode the camera is in, with its own `calibration_id`; the image mode is part of that identity (F-VLT-24, F-VLT-44). The control node uses tracking-mode calibrations only for tracking and calibration-mode calibrations only for scan and check.

### 5. Detecting a moved camera in the tracking mode

**Marker check on the camera node.** Reference = measured corner positions of the markers detected in the tracking mode right after the switch. Complete markers visible in the tracking mode, clear of the ball envelope (marker IDs per ADR-VLT-016): camera 0 — 2, 5, 13; camera 1 — 3, 5, 7; camera 2 — 12, 13. Markers behind the envelope (camera 0: 6, 7, 8, 14; camera 1: 4, 8, 12, 13, 14; camera 2: 0, 1, 3, 4) are used whenever the ball does not cover them.

- Check every **500 ms**, detection only in small windows around the reference markers, outside the tracking loop's core and budget.
- Moved = median corner shift ≥ 2 px with a common direction over all found markers, in 2 consecutive checks; then excluded within 1 s (F-VLT-12).
- Single markers off or missing → ignored. Fewer than 2 markers found for 5 consecutive checks → diagnostic `pose_unverified`, no recalibration.
- In the tracking mode 1 px ≈ 0.042°, so 2 px ≈ 0.08° rotation or ≈ 2.5 mm lateral shift at 1.7 m.

**Consistency check on the control node** (diagnostic, uses existing data): per camera, the median reprojection residual of the fused ball position over 1 s. A camera whose residual exceeds 2 px while the other two stay below is named in a diagnostic `camera_inconsistent` on the monitor; exclusion stays with F-VLT-27 (10 px). No new message.

**Reaction:** the moved camera reports not calibrated, logs `camera_moved`, switches to the calibration mode, recalibrates (≤ 10 s), switches back to the tracking mode, passes the 0.5 px check of §2 and announces a new CameraCalibration. Tracking continues with two cameras meanwhile (F-VLT-11); the camera rejoins per F-VLT-44. This happens automatically, without a restart (decision (b) below).

### 6. Timing (amends ADR-VLT-021, NF-VLT-18 stage 1)

| T1 stage 1 (input) | Before | Now |
| --- | --- | --- |
| wait for the next exposure | 13 ms (80 fps incl. jitter) | **10 ms** (tracking mode ≥ 100 fps) |
| mid-exposure → readout complete | 6 ms | **10 ms** (rolling readout 480 rows × 18.9 µs ≈ 9.1 ms, ≈ 9.4 ms with newer drivers, + ½ exposure ≤ 1 ms) |
| **stage total** | **19 ms** | **20 ms** |

T1 stages then sum to 42 ms of 45 ms; the reserve drops from 4 ms to 3 ms. Frame delivery through the ISP to the Python process is not yet measured and must fit in that reserve. The tracking budget requires ≥ 100 fps in the tracking mode; F-VLT-43's ≥ 80 fps stays the requirement floor. T3 stage 1 (19 ms → 20 ms) and the fault-reaction tables change accordingly; for the new spot-lost condition (decision (a)) T3 stage 1 is 20 + 2 × 10 = 40 ms, T3 end to end ≈ 67.5 ms of 100 ms (slack ≈ 32.5 ms).

Startup: exposure settling ≤ 5 s + calibration + mode switch (≈ 0.5–1 s, to be measured) ≤ 10 s per camera (F-VLT-12, ADR-VLT-017).

### 7. Ball detector

The ball detector masks the image areas of the known markers in the tracking mode, so a white marker margin is never taken for the ball and the ball in front of a margin does not produce a false blob. The masked area is subtracted from the visibility statistics of NF-VLT-32.

## Requirement changes requested (option A)

Wording to be finalised in the concept revision; IDs unchanged.

| Requirement | Change |
| --- | --- |
| **F-VLT-43** | "captures at least 80 frames/s **in the tracking mode**. Calibration, galvo scan and arming check may use a calibration image mode with a lower frame rate. Exposure, gain and white balance set during the calibration stay fixed until restart, in both modes." |
| **F-VLT-12** | Markers: "each camera sees at least 4 of them on at least 2 planes **in its calibration image mode**; the tracking-mode calibration is derived from it and confirmed with a reprojection error ≤ 0.5 px on the markers visible in that mode." Calibration time ≤ 10 s **includes the mode switch**. Moved camera: "it is treated as absent (F-VLT-11), named in a diagnostic, **recalibrates itself without operator action and rejoins per F-VLT-44**." Acceptance: "turning one camera by a few degrees during tracking: that camera is excluded within 1 s, tracking continues degraded, the camera recalibrates itself and rejoins without a restart, and F-VLT-3 passes." |
| **F-VLT-24** | "Camera identities and **both** image modes per camera must agree; a calibration is valid only for the image mode it was made or derived for." |
| **NF-VLT-32** | Scan and check surfaces "visible to at least two cameras **in the calibration image mode**". Spot-on-ball visibility unchanged; to be re-measured with the new camera 2 position. |
| **NF-VLT-21** | Resting positions "spread over the **tracking volume** (the ball envelope of NF-VLT-1)" instead of "over the cube"; frames in the tracking mode. |
| **F-VLT-3** | Acceptance follows NF-VLT-21 (resting positions within the tracking volume). |
| **F-VLT-26 / T3** | Add: "While armed, if at least two cameras see the ball but no camera has seen the spot for 3 consecutive frames (configurable), the system switches the laser off within 100 ms of the exposure of the first frame without the spot (T3), raises an alarm and enters the safe state (latched, F-VLT-21)." Acceptance adds: "Deflect the beam off the ball (calibration offset in a test profile, or block a mirror) so that the spot leaves the camera views: laser off and alarm within 100 ms. Three normal runs (NF-VLT-1): no false trip." The existing rule for a spot seen > 20 mm outside the cube stays for spots the cameras see. **Needs the sponsor's approval.** |

Unchanged: NF-VLT-1, NF-VLT-18 (only its stage budget changes in the architecture), F-VLT-1/2/7/11/13/31/42/44 (F-VLT-44 gains the image mode through F-VLT-24).

## Decisions on the open points of option A (2026-12-02)

**(a) Spot outside the cube (F-VLT-26, T3): fast "spot-lost" rule — chosen; sponsor approval pending.** In the tracking mode the cameras see little beyond the ball envelope; a spot more than 20 mm outside the cube is usually not seen at all and would be caught only by F-VLT-42 (no measurable spot) after ≤ 600 ms instead of ≤ 100 ms. F-VLT-9 (galvo clamps every aim to the cube) makes this a hardware fault, but the reaction time must not degrade.

Rule: while armed, if at least two cameras see the ball but no camera has seen the spot for 3 consecutive frames (configurable), the laser is off within 100 ms, with alarm and latched safe state, as for the other T3 conditions. Conditioning on "ball seen by ≥ 2 cameras" keeps ball occlusion with F-VLT-11 and avoids false trips when the ball itself is lost. The spot on the ball is seen by at least one camera of every pair in ≥ 95 % of frames (NF-VLT-32); with three cameras, 3 consecutive frames without any sighting are not expected in normal tracking. The false-trip test (three normal runs) confirms this; the frame count is configurable if it does not. Implemented in the control node's EffectSupervisor (control team).

Rejected: accepting F-VLT-42's ≤ 600 ms as the backstop (slower reaction to a misaimed beam); no change (same effect, undocumented).

**(b) Recalibration of a moved camera: automatic — chosen (team).** The moved camera recalibrates in the calibration mode and rejoins per F-VLT-44 without a restart (§5). Repeated movement is visible in the diagnostics (`camera_moved` per event); while it is absent, F-VLT-11 governs tracking. Rejected: recalibration only after a restart (needs an operator, the camera stays absent until then).

## Option B — smaller setup: 400 mm cube, 40 mm ball, one camera mode

The whole setup shrinks so that every camera sees the whole cube in the 640 × 480 mode. Same three cameras, same camera mode for everything, same timing; no mode switch, no CameraMode message, no spot-lost rule. Ideal-geometry checks (pinhole, no distortion) gave the values below.

### B1. Installation

| Item | Approved (Gate 2) | Option B |
| --- | --- | --- |
| Cube (floor + two far walls) | 800 mm | **400 mm** |
| Ball | 50 mm, matte white | **40 mm table-tennis ball**, matte white (standard size, ≈ 2.7 g, easy to buy) |
| Pendulum | 1000 mm, rest (400, 400, 300), pivot (400, 400, 1300) | 1000 mm, rest **(200, 200, 150)**, pivot **(200, 200, 1150)**; bridge cross-member along y at x = 200, ≤ 40 mm wide |
| Release (NF-VLT-1) | 100 … 300 mm | **100 … 150 mm** (≤ 155 mm keeps 25 mm clearance to the walls) |
| Peak speed / acceleration | ≈ 0.94 m/s / ≈ 2.9 m/s² | **≈ 0.49 m/s / ≈ 1.5 m/s²** |

### B2. Cameras: one mode, whole cube in view

| Camera | Position (x, y, z), mm | Aim, mm | Cube in image (u; v) | Ball |
| --- | --- | --- | --- | --- |
| 0 | (−1440, 200, 810) | (200, 200, 200) | 138 … 502; 53 … 454 | 28–34 px |
| 1 | (200, −1440, 810) | (200, 200, 200) | 138 … 502; 53 … 454 | 28–34 px |
| 2 | (490, −240, 1760) | (200, 200, 200) | 93 … 512; 64 … 467 | 31–34 px |

All three use 640 × 480 at ≈ 103 fps; ≈ 1.3 mm per pixel at 1.75 m. Camera 2 looks from slightly −y so that the markers on the far y wall are not seen edge-on (directly above at y = 200 they shrink to 8 px). Its sight lines to the ball cross the bridge height (z = 1150 mm) at x ≥ 313 mm, well clear of the bridge (ends at x = 220). Camera pair angles stay ≥ 54°.

### B3. Markers, scan points, arming check

- **12 markers** (DICT_4X4_50), 4 per panel, coded square **90 mm** + 15 mm white margin (120 mm overall), local centres (100, 100), (300, 100), (100, 300), (300, 300) on floor, far x wall and far y wall. Cameras 0 and 1 see 4 complete markers on each of the 3 planes, camera 2 on floor and far y wall; shortest marker side ≥ 19 px (≥ 12 px required). F-VLT-12's rule (≥ 4 on ≥ 2 planes) holds unchanged.
- **Galvo scan:** u/v ∈ {20, 200, 380} mm on each panel, 27 points, clear of the marker pads; all 27 seen by ≥ 2 cameras.
- **Arming check points:** (380, 200, 0), (400, 200, 380), (380, 400, 200) — scan-grid points on grey areas, each seen by ≥ 2 cameras.

### B4. Galvo (laser team)

Galvo at (−1600, −1600, 2000) mm, aim (200, 200, 200), same distance to the cube centre as today (≈ 3.1 m). The largest axis-to-corner angle is ≈ 6.2°; with the 10 % margin of NF-VLT-32 it needs ≥ 6.9° usable half-angle, **within the unamplified DAC range of ±8.9° (ADR-VLT-015)**, so the amplifier question of ADR-VLT-015 disappears. To be confirmed by the laser team.

### B5. Accuracy (NF-VLT-35, ADR-VLT-022)

The hit target shrinks from 25 mm to **20 mm** radius, so the joint aiming error must be ≈ 18 mm (p95) instead of 23 mm. Estimates, to be re-derived in ADR-VLT-022:

| Component (p99) | Approved | Option B (estimate) | Why |
| --- | --- | --- | --- |
| Perception | 10 mm | ≈ 6 mm | ≈ 1.3 mm/px instead of ≈ 2.2 mm/px for a 45° view at 640 px |
| Prediction and timing | 8 mm | ≈ 4 mm | half the speed and acceleration over the same 45 ms |
| Galvo placement | 5 mm | 5 mm | angular error, same galvo distance |
| Reserve | 2 mm | 2 mm | |
| **Sum** | **25 mm** vs 25 mm radius | **≈ 17 mm** vs 20 mm radius | |

### B6. Requirement changes (option B)

| Requirement | Change |
| --- | --- |
| **NF-VLT-1** | ball "≈ 4 cm (table-tennis ball)"; release "100 … 150 mm"; speed ≤ 500 mm/s, acceleration ≤ 1500 mm/s². **Sponsor decision** (operating envelope of OQ-14). |
| **NF-VLT-35** | joint aiming error against the 20 mm ball radius; component values per B5. **Sponsor decision.** |
| **F-VLT-7** | unchanged text; runs start above 100 mm, so releases use 100 … 150 mm. |
| **F-VLT-12, F-VLT-13, F-VLT-31, NF-VLT-32** | unchanged text; geometry values per B3. |
| **F-VLT-26** | unchanged (20 mm outside the cube); the cameras see the whole cube as in the approved design. |
| **NF-VLT-21** | unchanged text; re-record after the setup change (as it requires). |

### B7. Risks of option B

- **Light ball (≈ 2.7 g):** air damping shortens runs, and drafts move the ball; the prediction does not assume a pendulum (F-VLT-4), but runs are shorter and noisier. Check with recorded swings.
- **Small releases by hand:** 100 … 150 mm leaves a narrow window above F-VLT-7's 100 mm start threshold.
- **Ball surface:** table-tennis balls are slightly glossy; check spot and ball contrast (OQ-7) with the real ball.
- **Smaller demo:** ±15 cm swing instead of ±30 cm.

## Choosing between option A and option B

| | Option A: two camera modes | Option B: 400 mm cube, 40 mm ball |
| --- | --- | --- |
| Requirement meaning | kept; wording changes only | operating envelope halved, smaller hit target |
| Sponsor decides | F-VLT-26 spot-lost rule | NF-VLT-1 envelope, NF-VLT-35 budget |
| Camera node | two modes, calibration transfer, CameraMode, pose check 500 ms | unchanged: one mode, approved timing (19 + 4 + 1 ms) |
| Control node | CameraMode, per-mode calibrations, spot-lost rule | unchanged |
| Laser team | unchanged | new galvo position, 27 scan points, new check points; no amplifier needed |
| Mechanics | camera 2 at ≈ 2.4 m | new 400 mm frame and bridge; all cameras ≤ 1.8 m |
| T1 reserve | 3 ms | 4 ms (unchanged) |

**Team recommendation:** option B if the sponsor accepts the ±15 cm envelope — it removes a mode switch, a message, a safety rule and the amplifier question; otherwise option A.

## Alternatives considered

- **640 × 480 for everything with cameras ≈ 3 m away** so the whole cube fits: impractical in the room, and the ball shrinks to ≈ 20 px.
- **Full-area mode for tracking** (≈ 42 fps): frame period ≈ 24 ms, T1 can't meet 45 ms.
- **Wider lens** (IMX219 M12 board with ≈ 1.4 mm lens, or Camera Module 3 Wide): changes the given camera; not needed if this decision holds.
- **800 mm cube, markers and scan points moved into the narrow view** (60 mm markers around the envelope): camera 2 finds only floor-corner markers outside the envelope (one plane), so the calibration rule of F-VLT-12 fails without offline intrinsics; also changes the galvo scan and arming check. Rejected in favour of options A and B.
- **Two cameras and a 600 mm cube** (ADR-VLT-025 on branch `feature/hw4`): loses the one-camera fault tolerance of F-VLT-11/NF-VLT-23 and relies on a sensor mode (1536 × 864) the IMX219 does not have.

## Consequences

**Option B:** camera node and control node keep the approved design (one mode, 19 + 4 + 1 ms, pose check 1 s); the laser team re-does galvo position, scan grid and check points; integration builds a 400 mm frame and bridge; NF-VLT-21's reference data set is recorded with the new setup; ADR-VLT-022 re-derives the error budget. Documents to revise: concept §5 (NF-VLT-1, NF-VLT-35), §6/§11 geometry values, camera-profile.json, ADR-VLT-015/016/020/022 status notes, M4 camera node report (instances, markers, R-1 row).

**Option A:**

- R-1 / A-5 is resolved by design if the bench check confirms the reported modes, the crop offset and the 0.5 px transfer check (CN-I1, extended).
- **Camera team:** FrameSource handles both modes, the transfer and the mode switch; pose check every 500 ms; detector masks markers. Node tests change: CN-I1 (both modes, crop offset, transfer check), CN-T2 (readout ≤ 10 ms, input stage ≤ 20 ms), CN-T8 (≤ 10 s including the switch), new logic tests for the transfer and the CameraMode handling.
- **Control team:** sends CameraMode; keeps calibrations per mode; expects absent cameras during a switch outside tracking; consistency diagnostic; spot-lost rule in the EffectSupervisor (decision (a)) with its replay and fault tests; reintegration of a recalibrated camera while tracking (decision (b)).
- **Laser team:** no change to galvo, scan points, arming check points or messages.
- **Integration:** camera 2 needs a mount ≈ 2.4 m high; its clearance from the bridge (24 mm in the ideal geometry) is checked on the real bracket. The reference data set (NF-VLT-21) is recorded in the tracking mode.
- **Accuracy:** the tracking mode has ≈ 1357 px focal length instead of ≈ 770 px for a 45° view at 640 px, i.e. ≈ 1.25 mm/px at 1.7 m; perception (NF-VLT-35, 10 mm) gains margin, camera 2's larger distance (≈ 2.0 m) costs a little of it.
- **New risks:** frame delivery latency through the ISP (must fit the 3 ms T1 reserve); mode-switch time; driver-dependent crop offset and frame rate; ball detection near masked marker areas.
- Documents to revise after acceptance: concept §5 (requirements above), §11.1 (CameraMode message), §11.2 (T1/T3 input stage), camera-profile.json (two modes, aim, camera 2, pose check 500 ms, ≥ 100 fps tracking), ADR-VLT-016/020/021 status notes, M4 camera node report (R-1 row, CN-I1, CN-T2, CN-T8).

## Traces to

F-VLT-3/4/7/9/11/12/13/24/26/27/31/42/43/44, NF-VLT-1/18/21/32/35, ADR-VLT-015/016/017/020/021/022/025, OQ-7, OQ-14, R-1, A-5
