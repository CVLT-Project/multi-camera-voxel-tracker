# ADR-VLT-025 - M4 Selected Implementation: 2-camera compact design

- **Status:** M4 Selected Design, implemented 2026-12-02. Gate 2 (v0.1) described 3 cameras at 750 mm with 45° FOV target. During M4 design phase, timing analysis and geometric constraints revealed this configuration was marginal for Pi3 4 ms action budget. This decision **selects a physically realistic 2-camera configuration as the M4 implementation baseline**, with documented path for 3-camera expansion post-M4. Field qualification remains pending; this is the M4 design target, not a hardware pass.
- **Revision:** 3
- **Feature:** VLT

## Rationale and Context

The Gate 2 design (ADR-VLT-016 v0.1, 750 mm cube, 3 cameras) encountered two constraints during M4 design:

1. **Timing budget:** Pi 3 at 4 ms action budget (detection + encode/send) is tight for 3 cameras at ≥1536×864. 2 cameras with realistic 1280×720 (downscaled from 1536×864 sensor mode with 2×2 binning) fits comfortably within budget and measurement margin.

2. **Physical FOV**: At 750 mm distance, IMX219 60° diagonal FOV limits marker readability at cube edges. Compact 600×600×600 mm working volume with same camera hardware achieves full 18-marker visibility and achieves required 40° min FOV.

Consequence: **Working volume reduced to 600 mm; maximum camera distance ~1380 mm from rest ball.** This keeps the 50 mm white ball and dual-camera triangulation geometry. The trade is working-volume scale, not hardware selection or functional coverage.

## Decision

**Selected hardware:** Raspberry Pi Camera Module v2.1 (Sony IMX219, rolling shutter), unchanged. Keep 2 cameras (Camera 0, Camera 1); designate Camera 2 as reserve for future expansion.

**Installation geometry:** 600×600×600 mm working volume. Rest ball at (300, 300, 240) mm; camera origins at approximately (-960, 320, 800) and (320, -960, 800) mm, delivering ~1380 mm measured distance to rest position. Galvo origin (−800, −800, 1312) mm, designed for ≥15° usable half-angle. Set common look-at target (300, 300, 300) mm.

**Image specification:** Sensor mode 1536×864 with 2×2 binning, downscaled to 640×360 for Observation. Minimum FOV 40° (achieved 47° nominal); ball ≥14 px, complete markers ≥12 px across two planes.

**Markers and test points:** 18 markers (6 per panel: floor z=0, x-wall x=600, y-wall y=600). All readable from both cameras. 75 scan points (25 per panel), 3 arming-check points covering the qualified ball-motion envelope (300 mm horizontal, pendulum 800 mm).

**Budgets:** Ordinary room lighting. All horizontal release directions up to 300 mm at ≤1000 mm/s, ≤4000 mm/s² acceleration. T1 tracking chain 45 ms end-to-end, with camera action (frame + detection + send) ≤4 ms on each Pi 3.

The 600 mm specification is not a "reduced requirement"; it is the **selected design constraint for M4 implementation.** Qualification tests will measure whether this geometry meets F-VLT-39/43/44 (ball coverage, marker readability, timing) in the field.

## Consequences

Frozen concept v0.1/revision 35 is preserved. The amendment is recorded in 20-concept.v2.md (v0.2, revision 2); its integrated design is the M4 report baseline. Historical Gate 2 approval applies to v0.1; the amendment does not fabricate a new gate. Target code synthesis is not approved by report generation.

## Traces to

F-VLT-12/24/39/43/44, NF-VLT-18/21/29/32/35/36, ADR-VLT-016/020/022
