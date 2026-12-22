# ADR-VLT-032 — Camera placement by rules instead of fixed positions

- **Status:** proposed · 2026-12-22 · drafted from the camera integration test (`integration-test-camera/report.md` §3.2 and §3.6, session 2026-12-17). Requirement texts unchanged.
- **Feature:** VLT
- **Traces to:** F-VLT-11, F-VLT-12, F-VLT-13, F-VLT-26, F-VLT-31, NF-VLT-32. Amends ADR-VLT-026 §2 (camera positions) and ADR-VLT-016 (camera mounting).

## Context

ADR-VLT-026 §2 gives each camera a position and an aim point in mm, from an ideal pinhole calculation. Nothing in the system uses these numbers: each camera measures its own pose from the markers at every start (F-VLT-12). On the real installation the cameras could not be placed at those positions, and the as-built layout differed [evidenced, CameraCalibration messages of the session]:

| Camera | ADR-VLT-026 §2 | As built (mean over restarts) | Planes calibrated from |
|---|---|---|---|
| 0 | (−1440, 200, 810) | (280, −1149, 806) | floor + y wall |
| 1 | (200, −1440, 810) | (−1189, 113, 461) | floor + x wall |
| 2 | (490, −240, 1760) | (−398, −1044, 260) | x wall + y wall |

What went wrong was not the distance from the nominal positions but what the cameras could see:

- **Galvo scan:** the spot on the x = 400 wall was seen by camera0 in 0 of 325 frames (≈ 6° to the wall), camera2 in 109 of 306 (≈ 34°), camera1 in 214 of 297 (≈ 79°). With only one good camera on that wall the scan failed with `spot_lost` (F-VLT-13).
- **Calibration:** every failed calibration in the session was `too_few_markers`: a camera saw 4 markers on one plane and only 3 on the other, for example while the ball hung in front of a marker. ADR-VLT-026 §2 expected cameras 0 and 1 to see all three planes; as built, every camera saw two.

## Decision

1. **Rules, not positions:** cameras are placed so that all rules below hold. The example layout under Decision 2 is a starting point, not a requirement; it replaces the table of ADR-VLT-026 §2.

   | # | Rule | Needed by |
   |---|---|---|
   | P1 | Every camera sees the whole cube with ≥ 10 px margin to the image edge | F-VLT-26 (T3: spot outside the cube), F-VLT-13 |
   | P2 | Every camera sees ≥ 4 complete markers on each of ≥ 2 planes | F-VLT-12 |
   | P3 | Every panel (floor, x wall, y wall) is seen by ≥ 2 cameras whose line of sight to the panel centre meets the panel at ≥ 40° | F-VLT-13, F-VLT-31, NF-VLT-32 |
   | P4 | The lines of sight of any two cameras to the cube centre are ≥ 40° apart | triangulation accuracy (F-VLT-3) |
   | P5 | The ball is ≥ 14 px in diameter in every camera over the whole swing envelope | F-VLT-1, ADR-VLT-020 |

   **Target, not a rule:** a camera that sees markers on all three planes keeps calibrating when one marker is hidden. Where the room allows it, cameras are placed that way.

2. **Example layout:** three cameras must give six good views (three panels × two), so each camera covers two panels. Two cameras each look at the floor and one wall; the third looks diagonally at both walls. The galvo shines from roughly the third camera's direction.

   | Camera | Position (x, y, z), mm | Floor | x wall | y wall |
   |---|---|---|---|---|
   | A: floor + x wall | (−950, 200, 1350) | **50°** | **50°** | 7° |
   | B: floor + y wall | (200, −950, 1350) | **50°** | 7° | **50°** |
   | C: both walls | (−900, −900, 300) | 11° | **50°** | **50°** |

   All three aim at the cube centre (200, 200, 200). Every panel is seen by two cameras at ≈ 50°; the lines of sight are ≥ 57° apart; the whole cube lies in every image with ≥ 10 px margin [estimated: pinhole model with the fitted focal length of 1300 px, angles to the panel centres].

   ![Top view of the example layout, the same-height version and the cameras as tested](images/ADR-VLT-032-camera-layout-top-view.png)

   **With all three cameras at one height** (1250 mm): A (−1100, 200, 1250), B (200, −1100, 1250), C (−1600, −1600, 1250) gives ≥ 44° on every panel for two cameras, with A and C 42° apart. Either version meets P3 and P4.

   **Why the angles work:** at 1–2 m from a 400 mm cube, a camera looks at the floor centre and at a wall centre in directions about 10° apart, so one camera can meet two perpendicular panels at ≈ 50° each. (Seen from far away, one line of sight could meet two perpendicular panels at no more than 45° each.)

   **Galvo:** stays at ADR-VLT-026's position (−1600, −1600, 2000), which lies in camera C's corner, above and behind it. The spot on the ball lands on the side C sees (hit counting, ADR-VLT-005), and the beam doesn't shine straight into C's lens.

   **Markers:** A and B see 4 markers on the floor and on one wall, C on both walls. P2 holds, but no camera has a third plane as a spare (see the target above).

3. **Values:** 40° (P3) and 40° (P4) are first values [estimated]. They leave ≈ 10° below the example layout for imprecise mounting. In the test, camera2 at ≈ 33° saw the spot in only 36 % of frames; whether the spot detection is reliable at 40° is shown by issue #46 and the spot-detection work (report to-do 1). The values are revised from those measurements by a concept revision without a new ADR.
4. **Check at start:** the control node checks P1–P4 from the cameras' CameraCalibration poses, the marker map and the cube geometry once all cameras are calibrated, and again when a camera rejoins. A failed rule is a diagnostic naming the rule, the camera and the panel (e.g. "P3: x wall seen well by camera1 only"), shown on the monitor. It does not block arming: the galvo scan and the arming check already fail with the laser off when a panel can't be measured (F-VLT-13, F-VLT-42). P5 is checked by the camera node from the detected radius.
5. **Mounting:** mounts allow distance and aim adjustment (ADR-VLT-016, unchanged); after moving a camera the camera node is restarted, which recalibrates it and repeats the check.

## Alternatives

- **Mount the cameras at the ADR-VLT-026 positions:** hard to reach in the room, and the nominal layout fails P3 itself: the x wall is seen well by camera0 only, the y wall by camera1 only (camera2 22°). Not chosen.
- **Make the check block arming:** a stricter stop, but it duplicates the galvo scan's own failure, and a rule set with first values would block setups that work. Not chosen.
- **More markers per panel:** more spare against a hidden marker, but it moves the galvo scan points (ADR-VLT-026 §3). Not part of this decision; may follow if P2 still fails often after issue #47.

## Acceptance

1. The check run on the camera poses of the 2026-12-17 session reports P3 for the floor (camera0 31°, camera1 18°, camera2 11°) and the x wall (camera1 80°, camera2 33°), and P4 for cameras 0 and 2 (35°). The y wall passes (camera0 68°, camera2 67°). This matches the test: the galvo scan failed on the x wall.
2. The example layout (or another one that meets P1–P5) passes the check with no diagnostic, and the galvo scan measures every panel with two cameras.
3. A camera turned so that it misses a rule produces the diagnostic after its restart.

## Consequences

- **ADR-VLT-026 §2:** the position table is replaced by the example layout above; the rest of ADR-VLT-026 (cube, ball, markers, scan points, galvo position, error budget) is unchanged. In the example layout, camera C stays ≥ 630 mm from the beam to every one of the 27 scan points [estimated, ideal geometry]; the laser team confirms it on the installation.
- **Concept §11:** a layout check in the control node (rules P1–P4, one diagnostic per failed rule), a P5 check in the camera node. The diagnostic names go into §10.
- **Installation:** the team places the cameras by the rules; the as-built poses are recorded from the calibration, not measured by hand.
- **camera-profile.json:** the nominal positions are replaced by the example layout and marked as examples.

## Traces to

F-VLT-1/3/11/12/13/26/31/42, NF-VLT-32, ADR-VLT-016/020/026
