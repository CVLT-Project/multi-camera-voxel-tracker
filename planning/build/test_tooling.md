---
stage: shared
owner: build-synthesis
status: in_progress
revision: 5
created: 2026-11-02T15:28
updated: 2026-12-04T22:15
input: VLT/20-concept.v2.md@1, synthesis S1/S2 camera test suite (2026-12-04)
---

# Test & Debug Tooling Register

_Single inventory of every test runner, fixture generator, debug helper, inspection script and diagnostic command in this project. Read it **before** writing any such tool and reuse if one fits; register every new or changed tool in the **same commit**; remove or mark `obsolete (reason)` in the same commit a tool is deleted. The gap analysis (MANIFEST Phase 9) checks both directions: orphans and ghosts._

| Name | Purpose | Invocation (copy-paste) | Key parameters | Environment & preconditions | Docs | Status |
| --- | --- | --- | --- | --- | --- | --- |
| M4 camera report generator | Export one self-contained CameraNode type report for the camera team, including all instance bindings and requirement coverage preflight | `node planning/build/reports/build_m4_camera.js` | `--html-only`, `--browser`, `--team` | Node.js and local Chromium/Edge; offline, no LLM, no target hardware | `reports/README.md` — M4 camera-team delivery | active |
| M4 PDF content verifier | Check single-report scope, signed instance geometry, full test content and requirement coverage, M3 transaction arithmetic, M4 periodic/WCET ledger, source hashes, PDF text/metadata/bounds and owned source ambiguities | `node planning/build/reports/check_m4_camera.js` | `--pdfjs <local pdf.js>` optional when auto-discovered | Node.js + local PDF.js; offline, no LLM, no target hardware. Does not execute node tests. | `reports/README.md` — M4 camera-team delivery | active |
| M4 PDF visual renderer | Render every delivered PDF page and six-page contact sheets for visual QA | `powershell -NoProfile -ExecutionPolicy Bypass -File planning/build/reports/render_m4_camera.ps1` | `-PageWidth`, `-LimitPages`, `-PdfDirectory`, `-RenderDirectory` | Windows.Data.Pdf + System.Drawing; offline, no LLM, no target hardware | `reports/README.md` — M4 camera-team delivery | active |
| M4 control report generator | Export the self-contained ControlNode report for the control team (copies requirement texts, messages, budgets from the concept; mechanical report-rule checks) | `python3 planning/build/reports/build_m4_control.py` | `--team`, `--browser`, `--html-only` | Python 3 stdlib + local Chrome/Chromium; offline, no LLM, no target hardware. Does not execute node tests. | `reports/README.md` — M4 control-team delivery | active |
| Hardware-free VLT camera test suite | Run unit, contract, synthetic rendering, calibration, detector, worker, `--sim` CLI, and loopback UDP camera-node tests without Pi/camera hardware | `python -m unittest discover -s Camera_Node/tests -p "test_*.py"` | `-v` (also compatible with `pytest Camera_Node/tests`) | Python 3.12+, `numpy`, `opencv-python`; offline, no LLM, no hardware (`PYTHONPATH=Camera_Node`) | `Camera_Node/README.md` | active |
| CameraNode standalone `--sim` runner | Run the full `CameraNode` loop (`Calibrator`, `Detector`, `PoseCheckWorker`, UDP output) without Pi/camera/PTP hardware | `python -m camera.camera_node --sim` | `--camera-id`, `--frames`, `--fps`, `--no-ball`, `--moved-after`, `--inline-pose` | Python 3.12+, `numpy`, `opencv-python`; `PYTHONPATH=Camera_Node`; offline, no hardware | `Camera_Node/README.md` | active |
| Reference dataset & CN-T7 offset tools | Export/validate NF-VLT-21 PNG+JSONL reference packs and estimate per-camera `t_exposure_ns` mapping residual (`CN-T7`) | `python -c "from sim.reference_dataset import validate_reference_dataset"` / `tools/check_timing_offset.py` | `Path` to reference dataset / 3-camera observations | Python 3.12+, `numpy`, `opencv-python`; `PYTHONPATH=Camera_Node`; offline, no hardware | `Camera_Node/README.md` | active |

**Column guide** — Invocation: the exact command line from the repo root. Environment & preconditions: target env (dev/stage/prod), LLM or network calls (yes/no), required mocks, test data location, env vars/secrets. Status: `active` | `obsolete (reason)`.

## Notes (human)

<!-- Off limits for all skills. Copied verbatim on every rewrite. -->
