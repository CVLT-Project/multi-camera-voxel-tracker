# ADR-VLT-030 — Blue ball, found by a colour ratio; simpler Detector

- **Status:** proposed · 2026-12-22 · drafted from the camera integration test (`integration-test-camera/report.md` §3.3–§3.4, branch `test/camera-integration`, session 2026-12-17). Needs the sponsor: it changes NF-VLT-17. Accepted only after the measurements under *Acceptance* pass.
- **Feature:** VLT
- **Traces to:** F-VLT-1, F-VLT-2, F-VLT-43, NF-VLT-17, NF-VLT-18, OQ-7. Amends ADR-VLT-016 (ball colour), ADR-VLT-020 (white-ball luma target), ADR-VLT-026 §1 (ball). Supersedes ADR-VLT-028 once accepted.

## Context

The concept finds a matte white ball against grey panels with a luma threshold (Detector, concept §11; ADR-VLT-016, ADR-VLT-028). On the real installation in ordinary room light this did not work [evidenced, test 2026-12-17]:

- The white ball was darker than the fixed threshold, and the white marker margins passed it.
- A threshold relative to the background and to the ball found the white ball, but needed shape tests and a candidate cap, and the marker frames still competed with the ball.

The ball was then painted blue. In room light it is about as bright as the panels, so no brightness threshold finds it. A colour ratio does:

| Ratio | Result on saved frames | Live |
| --- | --- | --- |
| "bluer than red and green" | camera0 dim light 40/40, with the lamp on 0/40 (panels and frames turn bluish) | — |
| 1 − 2R/(G + B) | ball ≈ 0.99, everything else ≤ 0.71; camera0 dim 40/40, lamp 36/40, camera1 40/40, no false detections | 80/80 monitor updates per camera |

The ratio also covers the shaded side of the ball, so the centre is no longer pulled towards the lit side.

The detector of the test branch is slow: 14–16 ms per frame against the 4 ms budget, 43–45 fps against F-VLT-43's ≥ 80 fps. The ratio cost about 10 fps compared with the luma check; the rest is the white-ball machinery still in the code (relative threshold, shape tests, marker-region background) [evidenced].

## Decision

1. **Ball:** the 40 mm ball of ADR-VLT-026, painted matte blue. The paint must reflect almost no red, so that the ratio below separates the ball from the panels, the marker margins and wood.
2. **Ball image:** per pixel `b = 1 − 2R / (G + B)`, computed in integer arithmetic; pixels whose mean of G and B is below a floor (profile `ball_colour_floor`, 15 on the test branch) count as 0. The ball is the largest round component of `b ≥ ball_ratio_threshold` (new profile key). Its value is set from the recorded frames, between the ball (≈ 0.99) and the background (≤ 0.71) [estimated]; the test branch accepted a candidate from a median ratio of ≈ 0.70, which leaves no margin and is not taken over. Centre and radius by moments as before.
3. **Simpler Detector:** with the ratio, nothing else in the scene passes the threshold. These parts are removed:
   - the background difference inside the marker regions (ADR-VLT-028) and its reference image;
   - the luma threshold, absolute and relative;
   - shape tests beyond the existing circularity and size limits, and the candidate cap.
   Remaining cost reductions: one morphological opening, a red pre-check before the spot search, each Observation encoded once.
4. **White ball removed:** the Detector has one ball mode. The debug key `debug_ball_colour` is dropped.
5. **Exposure:** start-up auto exposure, gain and white balance stay as in ADR-VLT-020, bounded and locked until restart. The white-ball luma target 160–220 (`white_ball_luma_target`) is dropped; the start-up check is that the ball ratio clears the threshold in the calibration frames.
6. **Spot:** the laser spot detection (red excess, brightest compact blob) is unchanged.

## Acceptance (before this ADR is accepted)

Measured on a camera Pi with the real ball, panels and room light:

1. **Timing:** detection ≤ 4 ms per frame (p99) and ≥ 80 fps captured and sent (F-VLT-43, NF-VLT-18 camera action), with the monitor preview on.
2. **Spot on the ball:** with the laser aimed at the ball, the spot is detected inside the ball disc in ≥ 95 % of the frames of at least one camera. Blue paint absorbs red, so this is the main risk; without it no hit can be counted (ADR-VLT-005, F-VLT-6/7).
3. **Ball detection:** F-VLT-1's acceptance on frames of all three cameras, with and without the lamp.

If item 1 fails, a separate ADR decides searching only a small region around the last ball position. Only if that fails too does a change to F-VLT-43 or T1 come up. If item 2 fails, the ball colour is decided again (for example a lighter blue that still reflects some red); this ADR is then rejected.

## Alternatives

- **White ball with a relative luma threshold:** works on camera0, but needs the marker-region background (ADR-VLT-028), shape tests and a candidate cap, and the marker margins still compete with the ball. Not chosen.
- **"Bluer than red and green":** fails with the lamp on (camera0 0/40). Not chosen.
- **Keep both ball modes behind a key:** two detectors to test and keep in step (F-VLT-41). Not chosen.
- **Hue threshold in HSV:** one more colour conversion per frame, and hue is noisy at gain 8 on dark pixels. Not tried; the ratio is cheaper.

## Consequences

- **Requirements:** NF-VLT-17 reads "blue ball (matte, almost no red reflection), matte grey background" instead of "matte white ball"; the OQ-7 row in §8 follows. F-VLT-1/2 texts unchanged.
- **ADR-VLT-016, ADR-VLT-026 §1:** the ball colour changes; size and geometry unchanged.
- **ADR-VLT-020:** the white-ball luma target is dropped; the rest stays.
- **ADR-VLT-028:** superseded; marker regions are no longer needed by the Detector (the Calibrator and PoseChecker still detect markers).
- **Concept §11 Detector** and the camera profile (`ball_ratio_threshold`, `ball_colour_floor`; luma and background keys removed) are revised in the next concept version.
- **Reference data (NF-VLT-21):** recorded with the blue ball.

## Traces to

F-VLT-1/2/6/7/41/43, NF-VLT-17/18/21, OQ-7, ADR-VLT-005/016/020/023/026/028
