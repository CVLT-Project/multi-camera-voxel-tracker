# DRS reports

| Milestone | Report | Generator |
| --- | --- | --- |
| M2 — requirements and Gate 1 | `output/pdf/DRS_M2_Voxel_Camera_with_Laser_Tracking.pdf` | `build_m2_report.py` |
| M3 — architecture, transactions, integration tests, Gate 2 | `output/pdf/DRS_M3_Voxel_Camera_with_Laser_Tracking.pdf` | `build_m3_report.py` (state of Gate 2 in `GATE2_STATE`) |
| M3 — integration test debugging concept | `output/pdf/DRS_M3_Voxel_Camera_with_Laser_Tracking_Debugging.pdf` | `build_m3_debug_report.py` (separate file by team decision; reads the debugging section of the concept) |
| M3 — team contracts (camera, control, laser team) | `output/pdf/DRS_M3_Voxel_Camera_with_Laser_Tracking_Contract_<Team>.pdf` | `build_m3_contracts.py` (one PDF per team from the team contracts in the architecture; copies in module specifications, messages, stage budgets, requirements and increments) |
| M4 — camera-team node report | `output/pdf/DRS_M4_Kamera_Team_CameraNode.pdf` | `build_m4_camera.js` + `m4_camera_content.js`; one self-contained report for the camera node type |
| M4 — control-team node report | `output/pdf/DRS_M4_<team>_ControlNode.pdf` | `build_m4_control.py`; one self-contained report for the control node |
| M4 — node report of the camera node (camera team); **current camera report** since the compact setup (ADR-VLT-026, accepted 2026-12-03) | `output/pdf/DRS_M4_<team>_CameraNode.pdf` | `build_m4_node_reports.py`, reads concept v2 `../VLT/20-concept.v2.md` (role, timing budget, interfaces, platform, node test specification, stubs, open points; requirement texts, messages and stage budgets copied from the concept) |
| Control-node test report — results of all control-node tests, functional tests in detail | `output/pdf/TestReport_ControlNode.pdf` | `build_control_test_report.py`; runs `src/tests/control/` itself (venv with numpy + opencv, Typst). Texts of the functional and short tables are in the generator; it stops when they no longer match the tests |
| Class presentation — M4 camera node (8 slides + title, 16:9), incl. the proposed change ADR-VLT-026 (compact 400 mm setup) | `output/pdf/Slides_M4_CameraNode_<team>.pdf` | `build_m4_camera_slides.py` (hand-picked summary of the M4 camera node report; style of `build_class_slides.py`, falls back to Segoe UI where Noto Sans is missing) |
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

The report includes the camera role and owned modules, M3 transaction IDs T1/T3/T6 and the explicit non-participation in T8, numerical stage budgets, complete camera message/payload fields and physical signals, platform/toolchain, code-transfer procedure, 27 node tests, hardware/peer test doubles, and role-owned risks. Every directly cited requirement is copied in full and mapped to local tests (48 requirements). Apply I/O and timing tests to each camera instance and keep the instance identity in every execution record. System-level tests clearly distinguish the camera contribution from downstream acceptance.

The immutable concept at revision 35 is the source for requirement texts, message fields and final M3 limits. The M4 supplement specifies test cases, the camera installation procedure, a BCM22 trace-pin assignment and a PTP qualification profile. These implementation selections are distinguished from measured hardware facts. Monitoring payload approval, delivered-camera mode/FOV, Python timing, sensor-time uncertainty and target qualification remain explicit owned points; no physical test is presented as passed.

The consistency review adds explicit local periodic-action/WCET targets, a 995 ms moved-camera exclusion allocation, and the requirement to transform calibration intrinsics into the Observation pixel plane. The whole camera action remains 4 ms including callback, encoding/send, mirror enqueue and trace; there is no separate extra capture millisecond. M4 proposes an always-unvalidated all-zero calibration ID while observations continue (CAM-R09); receiver review is required before implementation. The node-test toolchain is planned Python standard-library unittest/unittest.mock; the camera tests are specified, not implemented or executed here.

The review also exposes unresolved M3 source issues: a recent-20 diagnostics summary cannot establish complete startup-history reconstruction (CAM-R05); F-VLT-39's physical-output measurement wording conflicts with the explicit electrical-only scope of NF-VLT-29 (CAM-R10). The frozen M3 texts remain unchanged and are repeated with these limitations visible. The 1 ms transport test requires the measured interval plus uncertainty to fit the budget; current trace wiring alone does not isolate a receive edge. Reconstructed T1/T3/T6 formulas separate the measured electrical interval from unobserved budget portions without double counting.

Camera helper artifacts have been aligned to approved M3 values: 45 ms prediction/source horizon, 20 ms clock-status poll, the 41 ms chain plus 4 ms reserve, 250 ms scan-point dwell, required Observation stage stamps, and the bench without an optical stimulus/sensor. The frozen concept is unchanged.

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

## M4 control-team delivery

One self-contained report for the **control node** (owner: control team): role and owned modules, M3 transactions T1/T3/T6/T8 with the control stages highlighted in the complete chains, fault reactions and mode activities with a control stage, what the node must do per stage, periodic actions, all messages and signals with fields, rates and JSON examples, platform, toolchain and deployment procedure, 50 node tests (25 logic, 11 I/O, 14 timing on the target; each with requirements, expected result and time measurement), stubs and simulators, open points CTL-R01 … CTL-R11 with role owners, and the full texts of every referenced requirement (Appendix A) with a requirement-to-test coverage table (Appendix B).

Requirement texts, message fields, JSON examples, monitor payloads, stage tables, fault reactions, mode activities and validity limits are copied from the frozen concept (rev 35) at generation time, so the report can't drift from M3. Values the control team chooses for M4 (PTP sync interval, helper WCETs, systemd unit name, TracePin recording fake) are marked "M4 selection". No test is reported as passed.

```sh
python3 planning/build/reports/build_m4_control.py                      # PDF via local Chrome/Chromium
python3 planning/build/reports/build_m4_control.py --team "<Moodle team name>"
python3 planning/build/reports/build_m4_control.py --html-only          # HTML only
```

Python 3 standard library only; the PDF is printed by a local headless Chrome/Chromium (`--browser <executable>` if not on PATH), offline, with a throw-away profile. The generator stops if a requirement it names is missing from the concept, if a `§` reference or a personal name/student ID is left in the text, if a test lacks requirement, expected result or time measurement, or if an "own" requirement has no node test. The intermediate HTML goes to `tmp/m4-control/` (not versioned). The team name defaults to the M2/M3 report team name; pass the Moodle team name with `--team` if it differs.
