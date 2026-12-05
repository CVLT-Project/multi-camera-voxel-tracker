# ADR-VLT-028 — Ball detection in front of markers: background difference inside marker regions

- **Status:** accepted · 2026-12-05 · sponsor (with concept v5); chosen by the camera team (option C) in the build session on the former `Camera_Node/` layout (camera-team concept v3, not merged); ported onto the shared package as concept v5 (§11 module spec `camera/detector.py`). Requirement texts unchanged. Revised 2026-12-05 during the Detector slice: start-up handling of a ball in the reference frame (Decision 2 and 4, Consequences).
- **Feature:** VLT
- **Traces to:** F-VLT-1, F-VLT-2, NF-VLT-17. Refines the Detector spec of concept v4 (threshold on luma, largest round component, centre and radius by moments); amends nothing else.

## Context

The ball is matte white and the floor and walls are medium grey (ADR-VLT-016), so the Detector finds the ball with a luma threshold. The white margins of the ArUco markers (ADR-VLT-026: 12 markers, 15 mm white margin) pass the same threshold. The camera code kept them out by masking each marker's projected outline, enlarged by a margin, after start-up calibration.

The camera-node simulation (`--sim`, camera 0, 2026-12-05; same result on the shared package) showed the cost: the ball swings in front of the markers. While it overlaps a masked area, the masked part is cut away. The radius (from the blob area) shrinks from 15.2 to 11.6 px within 5 frames, and the centre (from the moments) falls behind the true position. Then the remaining crescent fails the circularity test and the ball is lost: found in 17 of 100 frames. The same would happen on the real installation.

Measured in the rendered frames (luma 0–255): grey background 105, ball 220, marker white margin 245, marker black ≈ 0.

## Decision

Keep the luma threshold outside the marker regions. Inside them, do not discard pixels. Compare them with a reference image of the static scene instead:

1. **Marker regions:** the same enlarged marker outlines as before, installed after every successful start-up calibration.
2. **Reference:** the luma of the newest calibration frame. The ball may stand in it: it is searched there with the regions fully excluded, and region pixels within 2 × its radius + 6 px of it stay *unknown*; unknown pixels are excluded like before until they are learnt.
3. **Ball pixel inside a region:** luma ≥ `ball_luma_threshold` (150) **and** |luma − reference| ≥ `ball_diff_threshold` (default 12; the measured ball/margin gap is 25). Both values come from the camera profile's `image` block.
4. **Reference update:** after each frame in which a ball was found, every region pixel outside the found disc (radius + 6 px) moves towards the frame: `ref += α · (luma − ref)`, `α = background_update_alpha` (default 0.05); an unknown pixel takes the frame value directly and becomes known. This follows slow lighting drift. Without a ball, the reference stays unchanged, so a ball hidden by the threshold is never learnt into the background.

Contour selection, circularity and size limits, the radius by area and the centre by moments stay as they are.

## Alternatives

- **A. Background as the per-pixel median over the first N frames:** no operator step, but fails if the ball hangs still at start-up. Not chosen.
- **B. Background picture with the ball removed, taken by the operator:** cleanest, but adds a manual step to an automatic start-up (ADR-VLT-012). Not chosen.
- **Synthesising the marker image from the calibrated pose:** independent of the ball at start-up, but real lighting and blur make the drawn pattern differ from the image along every cell edge. Not chosen; the unknown pixels and the reference update cover the start-up case instead, at the price of the start-up transient below.

## Consequences

- The ball is found, with its full radius and an unbiased centre, while it passes in front of a marker.
- Start-up: while the ball still overlaps the spot where it stood in the reference frame, its part inside a marker region is excluded, as with the mask, and it can be lost. In the camera-node simulation (`--sim`, 100 frames, 2026-12-05, repeated on the shared package) this cost 2 frames on camera 0 and 8 on camera 2, all within the first 0.25 s; camera 1 found all 100. Before (static mask): 17 / 100 / 94 on camera 0 / 1 / 2. A ball at rest in front of a marker at start-up is found once it has swung away from its rest spot.
- Per frame cost: one absolute difference and one masked weighted update over the marker regions, both vectorised (ADR-VLT-023). Pi 3 timing is checked with the other Detector timing on target hardware (NF-VLT-18).
- If the camera moves, the reference is wrong until the pose check marks the node uncalibrated (F-VLT-12); the next calibration installs a new reference.
