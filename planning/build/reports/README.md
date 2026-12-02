# DRS reports

| Milestone | Report | Generator |
| --- | --- | --- |
| M2 — requirements and Gate 1 | `output/pdf/DRS_M2_Voxel_Camera_with_Laser_Tracking.pdf` | `build_m2_report.py` |
| M3 — architecture, transactions, integration tests, Gate 2 | `output/pdf/DRS_M3_Voxel_Camera_with_Laser_Tracking.pdf` | `build_m3_report.py` (state of Gate 2 in `GATE2_STATE`) |
| M3 — integration test debugging concept | `output/pdf/DRS_M3_Voxel_Camera_with_Laser_Tracking_Debugging.pdf` | `build_m3_debug_report.py` (separate file by team decision; reads the debugging section of the concept) |
| M3 — team contracts (camera, control, laser team) | `output/pdf/DRS_M3_Voxel_Camera_with_Laser_Tracking_Contract_<Team>.pdf` | `build_m3_contracts.py` (one PDF per team from the team contracts in the architecture; copies in module specifications, messages, stage budgets, requirements and increments) |
| M4 — camera-team node report | `output/pdf/DRS_M4_Kamera_Team_CameraNode.pdf` | `build_m4_camera.js` + `m4_camera_content.js`; one self-contained report for the camera node type |
| Class presentation — requirements and system design (2 × 7 slides, 16:9) | `output/pdf/Slides_Requirements_<team>.pdf`, `output/pdf/Slides_System_Design_<team>.pdf` | `build_class_slides.py` (hand-picked summary; uses the system font Noto Sans, embedded in the PDF) |
| Class presentation — debugging concept (5 slides, 16:9, German and English) | `output/pdf/Slides_Debugging_<team>.pdf`, `output/pdf/Slides_Debugging_<team>_EN.pdf` | `build_debug_slides.py` (follows the system-design deck; reuses the style of `build_class_slides.py`) |

The first M2 version (6 November 2026) was removed from the repository on 12 November 2026 to avoid confusion with the current report; it remains in the Git history (commit `172288b`, `planning/build/reports/reference/DRS_M2_Vocel_camera_2026-11-06.pdf`).

## Regenerate

From the repository root:

```sh
python3 planning/build/reports/build_m2_report.py
```

Dependencies: Python 3 (standard library only) and the [Typst](https://typst.app) CLI (tested with 0.15). The generator uses only Typst's embedded fonts (`--ignore-system-fonts`), so the PDF looks the same on every machine.

## Sources

- `../VLT/20-concept.md` — purpose, terms, requirements (§3, §5), reaction matrix, given components (§6), out of scope (§7), decisions and open questions (§8), the lecture checklist (§9).
- `../decisions/ADR-VLT-*.md` — title, state and rationale of each decision.

Team name, milestone, report date and Gate 1 date are constants at the top of the generator. `lecture-sources.md` lists the lecture pages ([L]) used as sources in the requirements.

## Report rules checked

- One PDF per team, named `DRS_<milestone>_<team>.pdf`; the title page shows team, milestone and date.
- No student names anywhere (text, headers, PDF metadata); owners are sub-team roles.
- Self-contained: no references to repository files or concept sections; tables and extracts are copied into the report.
- Requirement IDs (F-VLT-n, NF-VLT-n), decision IDs (ADR-VLT-n) and open-question IDs (OQ-n) are used throughout.
- Gate 1: the team's approval and its date, without approver names.

`build_m3_report.py` reuses the M2 helpers, takes its tables from the architecture, transaction, integration-test and consistency-review sections of the concept, and draws the architecture diagram as SVG. Set `GATE2_STATE` to the approval date once the team has approved the design.

`build_m3_contracts.py` checks that every module of the module tree has exactly one owning team (except the FaultInjector, which goes to the first team that finishes its node slice) and stops otherwise. The contracts name code paths under `src/`, because they are working documents for the teams, not graded reports.

## M4 camera-team delivery

Scope clarified by the user: **Kamera Team**, one report for the **CameraNode type**, which is this team's responsibility. The project title remains "Voxel Camera with Laser Tracking". Camera0, Camera1 and Camera2 are instances documented in one configuration table; their common design and tests appear once. No control-node or galvo-node report is part of this delivery. Submit `DRS_M4_Kamera_Team_CameraNode.pdf`. The optional ZIP contains this single PDF only.

The report includes the camera role and owned modules, M3 transaction IDs T1/T3/T6 and the explicit non-participation in T8, numerical stage budgets, complete camera message/payload fields and physical signals, platform/toolchain, code-transfer procedure, 27 node tests, hardware/peer test doubles, and role-owned risks. Every directly cited requirement is copied in full and mapped to local tests (51 requirements). Apply I/O and timing tests to each camera instance and keep the instance identity in every execution record. System-level tests clearly distinguish the camera contribution from downstream acceptance.

The frozen concept v0.1 at revision 35 preserves the approved M3 baseline. The current M4 uses 20-concept.v2.md (v0.2, revision 2), including the explicitly declared compact camera amendment ADR-VLT-025. This amendment is not a fabricated new sponsor sign-off or target qualification. Its source provides requirement texts, message fields and unchanged final M3 timing limits. The M4 supplement specifies test cases, the camera installation procedure, a BCM22 trace-pin assignment and a PTP qualification profile. These implementation selections are distinguished from measured hardware facts. Monitoring payload approval, delivered-camera mode/FOV, Python timing, sensor-time uncertainty and target qualification remain explicit owned points; no physical test is presented as passed.

The consistency review adds explicit local periodic-action/WCET targets, a 995 ms moved-camera exclusion allocation, and the requirement to transform calibration intrinsics into the Observation pixel plane. The whole camera action remains 4 ms including callback, encoding/send, mirror enqueue and trace; there is no separate extra capture millisecond. M4 proposes an always-unvalidated all-zero calibration ID while observations continue (CAM-R09); receiver review is required before implementation. The node-test toolchain is planned Python standard-library unittest/unittest.mock; the camera tests are specified, not implemented or executed here.

The review also exposes unresolved M3 source issues: a recent-20 diagnostics summary cannot establish complete startup-history reconstruction (CAM-R05); the compact amendment reconciles F-VLT-39 with the electrical-only scope of NF-VLT-29 (CAM-R10). The original frozen M3 remains unchanged; the M4 states physical settling as a separate hardware budget. The 1 ms transport test requires the measured interval plus uncertainty to fit the budget; current trace wiring alone does not isolate a receive edge. Reconstructed T1/T3/T6 formulas separate the measured electrical interval from unobserved budget portions without double counting.

Camera helper artifacts have been aligned to approved M3 values: 45 ms prediction/source horizon, 20 ms clock-status poll, the 41 ms chain plus 4 ms reserve, 250 ms scan-point dwell, required Observation stage stamps, and the bench without an optical stimulus/sensor. The frozen v0.1 concept is unchanged; the compact amendment is in v0.2.

Generate from the repository root on Windows, using Node.js and a local Chromium/Edge executable:

```powershell
node planning/build/reports/build_m4_camera.js
node planning/build/reports/check_m4_camera.js
powershell -NoProfile -ExecutionPolicy Bypass -File planning/build/reports/render_m4_camera.ps1
```

The generator discovers installed Edge/Chrome or accepts `--browser <executable>`. `--team <Moodle team name>` overrides the confirmed name; `--html-only` writes the complete source without rendering. No package installation or internet connection is required. Chromium runs headless on local HTML with background networking disabled. Its local process sandbox is disabled for compatibility with the restricted execution environment; only the generated trusted document is loaded.

The verifier uses an existing local PDF.js distribution (auto-discovered from the VS Code PDF extension, or supplied with `--pdfjs <pdf.js>`). It checks the **actual PDF**: exactly one camera-node-type report, all three signed camera origins, page count/identity, metadata and personal-data scan, full copied M3 requirements and complete current test content, requirement coverage and text bounds. It also recomputes M3 stage sums (41/46.5/535.5 ms), checks the 4 ms accounting and 995 ms pose allocation, compares periodic targets to the profile, and binds the generated PDF to hashes of its supporting source files. Open source issues are retained in the QA result and are not represented as hardware passes. The PowerShell renderer uses Windows.Data.Pdf and System.Drawing; `-LimitPages 1` is available for a smoke check. ExecutionPolicy Bypass applies only to that helper process and changes no machine policy.

Intermediate HTML, manifests, verification results, isolated browser profiles, rendered page PNGs and contact sheets are retained under `tmp/m4-camera/` according to the project's no-deletion rule. Earlier per-instance PDFs and the superseded ZIP are moved into `tmp/m4-camera/superseded-instance-reports/`; they are not current deliverables. Inspect the final rendered pages before delivery. Report verification is separate from target test execution.

Contact sheets include only pages up to the current PDF's page count, so retained PNGs from a longer earlier export do not appear in the final visual review.

If the submission accepts a ZIP, package only the final CameraNode PDF:

```powershell
Compress-Archive -LiteralPath planning/build/reports/output/pdf/DRS_M4_Kamera_Team_CameraNode.pdf -DestinationPath planning/build/reports/output/pdf/DRS_M4_Kamera_Team.zip -Force
```

## Compact camera amendment - 2 December 2026

Profile VLT-CAM-2 selects IMX708 Camera Module 3 Wide (rolling shutter), 1536x864 10-bit native mode/crop with 2x2 binning, downscaled to 640x360. Focus is locked before calibration. The three nominal lens-to-rest distances are 739.26, 739.26 and 739.02 mm; actual measured distance plus uncertainty must be <=750 mm (NF-VLT-36). Marker pads, 75 scan points, three arming points and 14 static reference positions are versioned together in the profile/reference plan and repeated in the self-contained PDF.

The existing PDF verifier now invokes camera_geometry.js. Its nominal pinhole audit checks the complete sphere envelope with 10% image reserve, pixel sizes, complete marker pads on multiple planes, two-camera scan/check/reference visibility and the galvo angle reserve. Four deliberately invalid fixtures exercise rejection of old long-distance positions, off-panel markers, invisible scan points and the too-close galvo position. These checks do not execute the 27 node tests, calibrate a camera or qualify hardware. Do not convert a report PASS into a target-test PASS.

The PDF generator reads the camera bindings from the profile and uses concept v0.2. The checker rejects obsolete sensors, old pixel planes/deadlines, profile/schema/source drift and stale generated artifacts. After every source correction regenerate, verify, render/inspect every page, then package the single final PDF into the existing team ZIP.
