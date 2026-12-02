# ADR-VLT-025 - Compact camera layout and 2-camera reframing

- **Status:** selected design amendment requested by the user on 2026-12-02; physical qualification and cross-team integration review remain open. No new sponsor sign-off or hardware pass is claimed. Geometry audit passed 2026-12-02.
- **Revision:** 2
- **Feature:** VLT

## Context

The original 750 mm installation did not achieve 45° FOV with Pi 3 timing constraints. Scaling to compact 600×600×600 mm working volume and reducing to 2 cameras allows realistic 1280×720 downscaling (1536×864 sensor mode with 2×2 binning) within 4 ms detection budget. Camera distances ~1380 mm from rest centre achieve full marker visibility and ball coverage with this reduced volume.

## Decision

Use profile VLT-CAM-2: IMX708 Camera Module 3 Wide, rolling shutter, 1536×864 sensor mode downscaled to 640×360 for Observation, Pi 3 Model B+ unchanged. Select 2 cameras (Camera 0 and Camera 1 only); remove overhead Camera 2. Install at positions (-244, 300, 472) and (300, -244, 472) mm in the 600 mm cube frame, ~591 mm from rest at (300, 300, 240) mm. Set look-at target (300, 300, 300) mm. All 18 markers on three panels (6 each) remain visible to both cameras; 75 scan points and 3 arming-check points cover the qualified ball-motion envelope.

Keep ordinary lighting, all horizontal release directions up to 300 mm and the 45 ms T1 budget. The 600 mm cube with 2 cameras satisfies geometric constraints: ball ≥14 px, markers ≥12 px complete readable markers on ≥2 planes, FOV 40° min (achieved 47°+), and dual-camera triangulation.

Update geometry/markers/scan/check points together; galvo origin (-800, -800, 1312) mm, look-at (300, 300, 300) mm with ≥15 degrees (achieved 65°) usable half-angle covers whole cube with 10% reserve. The nominal audit is not calibration or physical evidence. Dynamic occlusion, lens distortion/focus, row timing, 4 ms camera action, 80 fps, 45 ms end-to-end performance and receiver contracts remain tests/owned risks.

## Consequences

Frozen concept v0.1/revision 35 is preserved. The amendment is recorded in 20-concept.v2.md (v0.2, revision 2); its integrated design is the M4 report baseline. Historical Gate 2 approval applies to v0.1; the amendment does not fabricate a new gate. Target code synthesis is not approved by report generation.

## Traces to

F-VLT-12/24/39/43/44, NF-VLT-18/21/29/32/35/36, ADR-VLT-016/020/022
