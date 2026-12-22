# ADR-VLT-031 — Camera calibration limit 4 px and a pose check relative to the fit

- **Status:** proposed · 2026-12-22 · drafted from the camera integration test (`integration-test-camera/report.md` §3.2, session 2026-12-17) and an offline analysis of that session. Needs the sponsor: it changes the F-VLT-12 acceptance value.
- **Feature:** VLT
- **Traces to:** F-VLT-3, F-VLT-11, F-VLT-12, NF-VLT-35, OQ-19. Amends ADR-VLT-012 (camera calibration), ADR-VLT-020 (calibration acceptance) and ADR-VLT-022 (perception budget, to be re-derived).

## Context

F-VLT-12 accepts a camera calibration only with a marker reprojection error ≤ 0.5 px; the key `calibration_max_reprojection_px` allows 0.1–0.5. In the test no camera reached it; the test branch used a debug limit of 5 px [evidenced]:

| | camera0 | camera1 | camera2 |
|---|---|---|---|
| Planes seen | floor + y wall | floor + x wall | x wall + y wall |
| Accepted error (session) | 2.1–3.0 px (report: up to 3.5 px) | 1.1–1.4 px | 1.5–2.4 px |
| Fitted focal length (profile 1357 px) | 1196–1330 px | 1244–1280 px | 1246–1301 px |
| Spread of the fitted position over restarts | 141 mm | 47 mm | 129 mm |

No calibration in the session failed on the error limit; every failure was `too_few_markers`.

**Analysis** (2026-12-22, offline; same OpenCV fit as the Calibrator, as-built camera poses, 200 trials per case) [estimated]:

- The error is set by how accurately the marker corners are known: 0.5 mm of corner error gives ≈ 0.7 px, 1 mm ≈ 1.1 px, 2 mm ≈ 2.2 px, 3 mm ≈ 3.3 px. 0.5 px needs the corners within ≈ 0.5 mm. The marker map holds design values; the real corners were never measured (ADR-VLT-016).
- Fitting radial distortion (k1) does not lower the error, and k1 varies by ±0.12–0.2 between fits. It is not a fix.
- Focal length and camera distance trade off (camera0: correlation +1.00 over 14 restarts), because the intrinsics are fitted from one view.
- With 1.1 px marker error, the error at the ball's positions was 0.5–1.2 px median, ≈ 1–1.5 mm at 1.3 mm/px.

The pose check (F-VLT-12, `pose_check_max_error_px` = 2 px, median corner error against the current calibration) reported moved cameras all the time, because a camera calibrated at 2–3 px already starts above 2 px. The test branch only reported it (`debug_pose_check_warn_only`).

## Decision

1. **Markers first:** the marker placement is corrected and the real corners are measured and entered in the marker map (issue #47). This is the expected main gain.
2. **Calibration limit 4 px:** `calibration_max_reprojection_px` default **4.0**, allowed 0.1–4.0. It may be lowered in the configuration, never raised above 4 without a new decision. 4 px covers the highest error measured (3.5 px) with a margin.
3. **Lowering:** after issue #47 the default is set to the highest error the cameras then reach plus a margin, by a concept revision without a new ADR.
4. **Pose check relative to the fit:** a camera counts as moved when the median corner error exceeds its own calibration's reprojection error plus `pose_check_max_error_px` (2 px, unchanged). The 1 s period and the reaction (treated as absent, F-VLT-11) stay. The debug key `debug_pose_check_warn_only` is dropped.
5. **Checkerboard intrinsics:** not now. If the fit is still unstable after issue #47 (position spread above the error budget over restarts), calibrating the intrinsics once per camera with a checkerboard comes back as its own decision; it would reopen ADR-VLT-027 (rejected 2026-12-03).

## Error budget

ADR-VLT-022, as amended by ADR-VLT-026 §5, allows 6 mm (p99) for perception. With the analysis above, ≈ 1.1 px marker error costs ≈ 1–1.5 mm at the ball; if that grows about in proportion, 4 px costs ≈ 3–5 mm [estimated]. 4 px is therefore a starting value, not a final one. Acceptance of the full budget still follows F-VLT-3 and NF-VLT-35 with measured data.

## Alternatives

- **Keep 0.5 px:** no camera calibrates on the installation. Not chosen.
- **Limit 2 px:** rejects every camera0 calibration and half of camera2's in the test. Not chosen.
- **Limit 5 px (test value):** more than needed. Not chosen.
- **Fit lens distortion (`fit_distortion`):** no gain in the analysis. Not chosen.
- **Checkerboard intrinsics now:** fixes the focal-length/distance trade-off, but adds a manual step per camera and reopens a rejected decision before the cheaper marker fix is tried. Deferred (Decision 5).

## Acceptance

1. With the 4 px default, every camera of the installation calibrates at start within 10 s (F-VLT-12).
2. Pose check: a camera calibrated at e.g. 3 px is not reported as moved while it stands still for 10 min; turned by a few degrees, it is excluded within 1 s (F-VLT-12).
3. F-VLT-3's accuracy test with the calibration as accepted.
4. After issue #47: the per-camera errors are recorded, and the default is lowered as in Decision 3.

## Consequences

- **F-VLT-12:** the acceptance reads "a marker reprojection error ≤ `calibration_max_reprojection_px` (default 4 px)" instead of "≤ 0.5 px"; the pose check text names the relative limit.
- **Concept §10:** `calibration_max_reprojection_px` range 0.1–4.0, default 4.0. The debug keys `debug_calibration_max_reprojection_px` and `debug_pose_check_warn_only` are removed.
- **PoseChecker (§11):** compares with the calibration's own error plus the margin.
- **ADR-VLT-022:** the perception allocation is re-derived with the measured errors.

## Traces to

F-VLT-3/11/12, NF-VLT-35, OQ-19, ADR-VLT-012/016/020/022/026/027
