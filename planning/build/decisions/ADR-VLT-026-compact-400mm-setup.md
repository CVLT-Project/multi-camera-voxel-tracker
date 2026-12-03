# ADR-VLT-026 — Compact setup: 400 mm cube, 40 mm ball, one camera mode

- **Status:** accepted · 2026-12-03 · sponsor (product owner, signs the build gates); applied in concept v2 rev 1 (NF-VLT-1, NF-VLT-35, reason of NF-VLT-18, OQ-3, OQ-14, §11.5). Proposed 2026-12-02 by the camera team as a change request against the requirements approved at Gate 2 (2026-11-19). The team chose the compact setup over a two-mode camera profile (see Alternatives). It changes the operating envelope of NF-VLT-1 and the error budget of NF-VLT-35, so it needs the sponsor's approval; the laser team reviews the galvo geometry before the concept is revised.
- **Feature:** VLT
- **Resolves:** risk R-1 / finding A-5 (field of view of the fast mode). Amends ADR-VLT-016 (whole geometry), ADR-VLT-020 (camera positions, markers, scan grid, arming check points), ADR-VLT-022 (error budget) and ADR-VLT-015 (galvo angle: no amplifier needed).
- **Machine-readable baseline:** ../VLT/camera-profile.json (to be updated after acceptance)

## Context

The camera is given: Raspberry Pi Camera Module v2.1 (Sony IMX219, 3.04 mm lens, 1.12 µm pixels, rolling shutter). Its 640 × 480 mode reaches ≈ 103 fps (≈ 100 fps with newer kernel drivers), but reads only the central 1280 × 960 sensor area, binned 2 × 2: field of view ≈ 26.5° × 20.1°. The full-area mode 1640 × 1232 keeps 62.2° × 48.8° but reaches only ≈ 42 fps, below F-VLT-43's ≥ 80 fps.

The layout of ADR-VLT-016/020 needs ≥ 45° in both directions, because every camera must see the whole 800 mm cube: 18 markers on floor and two far walls (F-VLT-12), 75 galvo scan points (F-VLT-13), 3 arming check points (F-VLT-31). In the 640 × 480 mode that would need cameras ≈ 3.2 m away.

A 400 mm cube fits the 640 × 480 mode from about the current camera distances (≈ 1.6–1.75 m). A 40 mm table-tennis ball is a standard size and easy to buy. All values below are ideal-geometry checks (pinhole model, no distortion); hardware measurements are pending.

## Decision

Shrink the installation to a 400 mm cube with a 40 mm ball, so every camera sees the whole cube in the 640 × 480 mode. Same three cameras, same camera mode for everything (calibration, galvo scan, arming check, tracking), same timing and interfaces as approved at Gate 2.

### 1. Installation

| Item | Approved (Gate 2) | Now |
| --- | --- | --- |
| Cube (floor + two far walls) | 800 mm | **400 mm** |
| Ball | 50 mm, matte white | **40 mm table-tennis ball**, white (standard size, ≈ 2.7 g) |
| Pendulum | 1000 mm, rest (400, 400, 300), pivot (400, 400, 1300) | 1000 mm, rest **(200, 200, 150)**, pivot **(200, 200, 1150)**; bridge cross-member along y at x = 200, ≤ 40 mm wide |
| Release (NF-VLT-1) | 100 … 300 mm | **100 … 150 mm** (≤ 155 mm keeps 25 mm clearance to the walls) |
| Peak speed / acceleration | ≈ 0.94 m/s / ≈ 2.9 m/s² | **≈ 0.49 m/s / ≈ 1.5 m/s²** |

### 2. Cameras: one mode, whole cube in view

| Camera | Position (x, y, z), mm | Aim, mm | Cube in image (u; v), px | Ball |
| --- | --- | --- | --- | --- |
| 0 | (−1440, 200, 810) | (200, 200, 200) | 138 … 502; 53 … 454 | 28–34 px |
| 1 | (200, −1440, 810) | (200, 200, 200) | 138 … 502; 53 … 454 | 28–34 px |
| 2 | (490, −240, 1760) | (200, 200, 200) | 93 … 512; 64 … 467 | 31–34 px |

All three use 640 × 480 at ≈ 103 fps (profile VLT-CAM-1 unchanged); ≈ 1.3 mm per pixel at 1.75 m; ball ≥ 14 px holds. Camera 2 looks from slightly −y so that the markers on the far y wall are not seen edge-on (directly above at y = 200 they shrink to 8 px). Its sight lines to the ball cross the bridge height (z = 1150 mm) at x ≥ 313 mm, clear of the bridge (ends at x = 220). Angles between camera pairs stay ≥ 54°. The ≥ 45° field-of-view rule of ADR-VLT-020 becomes: the whole cube lies in the 640 × 480 image with ≥ 10 px margin.

### 3. Markers, scan points, arming check

- **12 markers** (DICT_4X4_50), 4 per panel, coded square **90 mm** + 15 mm white margin (120 mm overall), local centres (100, 100), (300, 100), (100, 300), (300, 300) on floor, far x wall (x = 400) and far y wall (y = 400). Cameras 0 and 1 see 4 complete markers on each of the 3 planes, camera 2 on floor and far y wall; shortest marker side ≥ 19 px (≥ 12 px required). F-VLT-12's rule (≥ 4 on ≥ 2 planes) holds unchanged.
- **Galvo scan:** u/v ∈ {20, 200, 380} mm on each panel, 27 points, clear of the marker pads; all 27 seen by ≥ 2 cameras.
- **Arming check points:** (380, 200, 0), (400, 200, 380), (380, 400, 200) — scan-grid points on grey areas, each seen by ≥ 2 cameras.

### 4. Galvo (laser team)

Galvo at (−1600, −1600, 2000) mm, aim (200, 200, 200), same distance to the cube centre as today (≈ 3.1 m), entering from the upper-front corner on the cameras' side as before. The largest axis-to-corner angle is ≈ 6.2°; with the 10 % margin of NF-VLT-32 it needs ≥ 6.9° usable half-angle — **within the unamplified DAC range of ±8.9° (ADR-VLT-015)**, so the amplifier question of ADR-VLT-015 disappears. To be confirmed by the laser team.

### 5. Accuracy (NF-VLT-35, ADR-VLT-022)

The hit target shrinks from 25 mm to **20 mm** radius, so the joint aiming error must be ≈ 18 mm (p95) instead of 23 mm. Estimates, to be re-derived in ADR-VLT-022:

| Component (p99) | Approved | Now (estimate) | Why |
| --- | --- | --- | --- |
| Perception | 10 mm | ≈ 6 mm | ≈ 1.3 mm/px instead of ≈ 2.2 mm/px for a 45° view at 640 px |
| Prediction and timing | 8 mm | ≈ 4 mm | half the speed and acceleration over the same 45 ms |
| Galvo placement | 5 mm | 5 mm | angular error, same galvo distance |
| Reserve | 2 mm | 2 mm | |
| **Sum** | **25 mm** vs 25 mm radius | **≈ 17 mm** vs 20 mm radius | |

### 6. Unchanged

Camera profile VLT-CAM-1 (640 × 480, 80–120 fps), T1 budget (camera 19 + 4 + 1 ms, reserve 4 ms), T3, T6, fault reactions, all messages and interfaces, pose check every 1 s, the safety rules (F-VLT-26: spot > 20 mm outside the cube; the cameras see the whole cube as in the approved design), the node architecture and the module tree.

## Requirement changes requested

Wording to be finalised in the concept revision; IDs unchanged.

| Requirement | Change |
| --- | --- |
| **NF-VLT-1** | ball "≈ 4 cm (table-tennis ball) on a ≈ 1 m string"; release "100 … 150 mm"; speed ≤ 500 mm/s, acceleration ≤ 1500 mm/s². **Sponsor decision** (operating envelope of OQ-14). |
| **NF-VLT-35** | joint aiming error against the 20 mm ball radius; component values per §5. **Sponsor decision.** |
| **F-VLT-7** | unchanged text; runs start above 100 mm, so releases use 100 … 150 mm. |
| **F-VLT-12, F-VLT-13, F-VLT-31, NF-VLT-32** | unchanged text; geometry values per §3 and §4. |
| **NF-VLT-21** | unchanged text; the reference data set is recorded with the new setup (as it requires after a setup change). |

## Risks

- **Light ball (≈ 2.7 g):** air damping shortens runs, and drafts move the ball. The prediction does not assume a pendulum (F-VLT-4), but runs are shorter and noisier. Check with recorded swings.
- **Small releases by hand:** 100 … 150 mm leaves a narrow window above F-VLT-7's 100 mm start threshold.
- **Ball surface:** table-tennis balls are slightly glossy; check spot and ball contrast (OQ-7) with the real ball and the grey panels.
- **Smaller demo:** ±15 cm swing instead of ±30 cm.
- **Tighter error budget:** 17 of 18 mm is an estimate; ADR-VLT-022 must confirm it before acceptance.

## Alternatives considered

- **Two camera modes, 800 mm cube kept:** calibrate, galvo-scan and arm-check in the full-area mode (62.2° × 48.8°, ≈ 42 fps), track in the 640 × 480 crop, calibration transferred by a principal-point shift. Keeps the envelope, but adds a mode switch and calibration transfer on the camera node, a new CameraMode message, a spot-lost safety rule (the narrow view no longer sees a spot outside the cube), a 20 ms T1 input stage (reserve 3 ms) and camera 2 on a ≈ 2.4 m mount. Rejected: much more complexity and risk for the same tracking task.
- **640 × 480 for everything with the 800 mm cube and cameras ≈ 3.2 m away:** impractical in the room, ball ≈ 20 px.
- **Full-area mode for tracking** (≈ 42 fps): frame period ≈ 24 ms, T1 can't meet 45 ms.
- **Wider lens** (IMX219 M12 board, Camera Module 3 Wide): changes the given camera.
- **Two cameras and a 600 mm cube** (ADR-VLT-025 on branch `feature/hw4`): loses the one-camera fault tolerance of F-VLT-11/NF-VLT-23 and relies on a sensor mode (1536 × 864) the IMX219 does not have.

## Consequences

- **R-1 / A-5** is resolved by design if the bench check confirms the 640 × 480 mode and the whole cube with markers in view (CN-I1).
- **Camera team:** node design unchanged; new camera positions, marker map and reference data set; detector size limits for a 28–34 px ball.
- **Control team:** unchanged, except the error budget values (NF-VLT-35) and the geometry configuration.
- **Laser team:** new galvo position, 27 scan points and new arming check points; no amplifier needed if §4 is confirmed.
- **Integration:** a new 400 mm frame and bridge; all cameras ≤ 1.8 m high.
- **Documents to revise after acceptance:** concept §5 (NF-VLT-1, NF-VLT-35), §6 and §11 geometry values, camera-profile.json (positions, aim, markers, installation), ADR-VLT-015/016/020/022 status notes, M4 camera node report (instances, markers, R-1 row).

## Traces to

F-VLT-4/7/12/13/26/31/43, NF-VLT-1/21/32/35, ADR-VLT-015/016/020/022/025, OQ-7, OQ-14, R-1, A-5
