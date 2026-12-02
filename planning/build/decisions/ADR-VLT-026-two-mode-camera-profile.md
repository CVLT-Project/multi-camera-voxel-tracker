# ADR-VLT-025 — Two camera modes: wide calibration mode, narrow tracking mode

- **Status:** proposed · 2026-12-02 · camera team; change request against the requirements approved at Gate 2 (2026-11-19). Open points (a) and (b) settled 2026-12-02 on the recommendations (see "Decisions on the open points"); the F-VLT-26 change still needs the sponsor's approval, the whole ADR the team's review, before the concept is revised.
- **Feature:** VLT
- **Would resolve (if accepted):** risk R-1 / finding A-5 (field of view of the fast mode). Amends ADR-VLT-016 (camera 2 position, aim point), ADR-VLT-020 (camera profile, field-of-view rule, pose check), ADR-VLT-021 (T1 input stage) and ADR-VLT-017 (calibration time includes the mode switch).
- **Machine-readable baseline:** ../VLT/camera-profile.json (to be updated after acceptance)

## Context

The camera is given: Raspberry Pi Camera Module v2.1 (Sony IMX219, 3.04 mm lens, 1.12 µm pixels, rolling shutter). Its 640 × 480 mode reaches ≈ 103 fps (≈ 100 fps with newer kernel drivers, which raised the minimum line length), but reads only the central 1280 × 960 sensor area, binned 2 × 2: field of view ≈ 26.5° × 20.1°. The layout of ADR-VLT-016/020 needs ≥ 45° in both directions, because every camera must see the whole cube: 18 markers on floor and two far walls (F-VLT-12), 75 galvo scan points (F-VLT-13), 3 arming check points (F-VLT-31). The full-area mode 1640 × 1232 (also binned 2 × 2) keeps 62.2° × 48.8°, but reaches only ≈ 42 fps, below F-VLT-43's ≥ 80 fps.

Tracking itself needs far less: the ball (50 mm) within the operating envelope of NF-VLT-1, i.e. a horizontal deflection of up to 300 mm from rest (centre height 300 … 346 mm on the 1000 mm pendulum).

Ideal-geometry checks (pinhole model, no distortion, ball as a 25 mm sphere over the whole envelope in every direction) gave:

- Side cameras 0 and 1 at their current positions see the whole envelope in the narrow view with ≈ 60 px margin, once aimed at the envelope's centre.
- Camera 2 at (700, 400, 2000) does not: the envelope needs ≈ 517 rows of 480. Raising it alone moves its sight lines into the suspension bridge (cross-member at x = 400, ends at x = 420).
- In the wide mode, with the new aim and camera 2 position below, every camera sees its full marker set (cameras 0/1: 18 complete markers, 6 per plane; camera 2: 12, floor and far y wall), and every one of the 75 scan points is seen by ≥ 2 cameras (50 of them by all 3).

Both modes use the same sensor, lens and 2 × 2 binning, so a calibration made in the wide mode converts exactly to the narrow mode.

## Decision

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

## Requirement changes requested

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

## Decisions on the open points (2026-12-02)

**(a) Spot outside the cube (F-VLT-26, T3): fast "spot-lost" rule — chosen; sponsor approval pending.** In the tracking mode the cameras see little beyond the ball envelope; a spot more than 20 mm outside the cube is usually not seen at all and would be caught only by F-VLT-42 (no measurable spot) after ≤ 600 ms instead of ≤ 100 ms. F-VLT-9 (galvo clamps every aim to the cube) makes this a hardware fault, but the reaction time must not degrade.

Rule: while armed, if at least two cameras see the ball but no camera has seen the spot for 3 consecutive frames (configurable), the laser is off within 100 ms, with alarm and latched safe state, as for the other T3 conditions. Conditioning on "ball seen by ≥ 2 cameras" keeps ball occlusion with F-VLT-11 and avoids false trips when the ball itself is lost. The spot on the ball is seen by at least one camera of every pair in ≥ 95 % of frames (NF-VLT-32); with three cameras, 3 consecutive frames without any sighting are not expected in normal tracking. The false-trip test (three normal runs) confirms this; the frame count is configurable if it does not. Implemented in the control node's EffectSupervisor (control team).

Rejected: accepting F-VLT-42's ≤ 600 ms as the backstop (slower reaction to a misaimed beam); no change (same effect, undocumented).

**(b) Recalibration of a moved camera: automatic — chosen (team).** The moved camera recalibrates in the calibration mode and rejoins per F-VLT-44 without a restart (§5). Repeated movement is visible in the diagnostics (`camera_moved` per event); while it is absent, F-VLT-11 governs tracking. Rejected: recalibration only after a restart (needs an operator, the camera stays absent until then).

## Alternatives considered

- **640 × 480 for everything with cameras ≈ 3 m away** so the whole cube fits: impractical in the room, and the ball shrinks to ≈ 20 px.
- **Full-area mode for tracking** (≈ 42 fps): frame period ≈ 24 ms, T1 can't meet 45 ms.
- **Wider lens** (IMX219 M12 board with ≈ 1.4 mm lens, or Camera Module 3 Wide): changes the given camera; not needed if this decision holds.
- **Smaller layout: markers and scan points moved into the narrow view** (60 mm markers around the envelope): camera 2 finds only floor-corner markers outside the envelope (one plane), so the calibration rule of F-VLT-12 fails without offline intrinsics; also changes the galvo scan and arming check. Rejected in favour of this decision, which keeps the laser-team interfaces unchanged.

## Consequences

- R-1 / A-5 is resolved by design if the bench check confirms the reported modes, the crop offset and the 0.5 px transfer check (CN-I1, extended).
- **Camera team:** FrameSource handles both modes, the transfer and the mode switch; pose check every 500 ms; detector masks markers. Node tests change: CN-I1 (both modes, crop offset, transfer check), CN-T2 (readout ≤ 10 ms, input stage ≤ 20 ms), CN-T8 (≤ 10 s including the switch), new logic tests for the transfer and the CameraMode handling.
- **Control team:** sends CameraMode; keeps calibrations per mode; expects absent cameras during a switch outside tracking; consistency diagnostic; spot-lost rule in the EffectSupervisor (decision (a)) with its replay and fault tests; reintegration of a recalibrated camera while tracking (decision (b)).
- **Laser team:** no change to galvo, scan points, arming check points or messages.
- **Integration:** camera 2 needs a mount ≈ 2.4 m high; its clearance from the bridge (24 mm in the ideal geometry) is checked on the real bracket. The reference data set (NF-VLT-21) is recorded in the tracking mode.
- **Accuracy:** the tracking mode has ≈ 1357 px focal length instead of ≈ 770 px for a 45° view at 640 px, i.e. ≈ 1.25 mm/px at 1.7 m; perception (NF-VLT-35, 10 mm) gains margin, camera 2's larger distance (≈ 2.0 m) costs a little of it.
- **New risks:** frame delivery latency through the ISP (must fit the 3 ms T1 reserve); mode-switch time; driver-dependent crop offset and frame rate; ball detection near masked marker areas.
- Documents to revise after acceptance: concept §5 (requirements above), §11.1 (CameraMode message), §11.2 (T1/T3 input stage), camera-profile.json (two modes, aim, camera 2, pose check 500 ms, ≥ 100 fps tracking), ADR-VLT-016/020/021 status notes, M4 camera node report (R-1 row, CN-I1, CN-T2, CN-T8).

## Traces to

F-VLT-3/9/11/12/13/24/26/27/31/42/43/44, NF-VLT-1/18/21/32/35, ADR-VLT-016/017/020/021, R-1, A-5
