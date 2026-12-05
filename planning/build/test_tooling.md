---
stage: shared
owner: build-synthesis
status: in_progress
revision: 6
created: 2026-11-02T15:28
updated: 2026-12-05T15:55
input: VLT/20-concept.md@35, M4 camera-team report request (chat, 2026-12-01), VLT/20-concept.v2.md@1, VLT/20-concept.v3.md@1, camera port onto src/common (2026-12-05)
---

# Test & Debug Tooling Register

_Single inventory of every test runner, fixture generator, debug helper, inspection script and diagnostic command in this project. Read it **before** writing any such tool and reuse if one fits; register every new or changed tool in the **same commit**; remove or mark `obsolete (reason)` in the same commit a tool is deleted. The gap analysis (MANIFEST Phase 9) checks both directions: orphans and ghosts._

| Name | Purpose | Invocation (copy-paste) | Key parameters | Environment & preconditions | Docs | Status |
| --- | --- | --- | --- | --- | --- | --- |
| M4 camera report generator | Export one self-contained CameraNode type report for the camera team, including all instance bindings and requirement coverage preflight | `node planning/build/reports/build_m4_camera.js` | `--html-only`, `--browser`, `--team` | Node.js and local Chromium/Edge; offline, no LLM, no target hardware | `reports/README.md` — M4 camera-team delivery | active |
| M4 PDF content verifier | Check single-report scope, signed instance geometry, full test content and requirement coverage, M3 transaction arithmetic, M4 periodic/WCET ledger, source hashes, PDF text/metadata/bounds and owned source ambiguities | `node planning/build/reports/check_m4_camera.js` | `--pdfjs <local pdf.js>` optional when auto-discovered | Node.js + local PDF.js; offline, no LLM, no target hardware. Does not execute node tests. | `reports/README.md` — M4 camera-team delivery | active |
| M4 PDF visual renderer | Render every delivered PDF page and six-page contact sheets for visual QA | `powershell -NoProfile -ExecutionPolicy Bypass -File planning/build/reports/render_m4_camera.ps1` | `-PageWidth`, `-LimitPages`, `-PdfDirectory`, `-RenderDirectory` | Windows.Data.Pdf + System.Drawing; offline, no LLM, no target hardware | `reports/README.md` — M4 camera-team delivery | active |
| M4 control report generator | Export the self-contained ControlNode report for the control team (copies requirement texts, messages, budgets from the concept; mechanical report-rule checks) | `python3 planning/build/reports/build_m4_control.py` | `--team`, `--browser`, `--html-only` | Python 3 stdlib + local Chrome/Chromium; offline, no LLM, no target hardware. Does not execute node tests. | `reports/README.md` — M4 control-team delivery | active |
| Unit and contract test runner | Run every product test: shared package (`src/tests/common/`) and camera (`src/tests/camera/`) | `python3 -m unittest discover -s src -t src -p "test_*.py"` | `-s src/tests/common` or `-s src/tests/camera` (keep `-t src`) for one part, `-p "test_<module>.py"` for one module, `-v` for names | Linux (or WSL, the Pi): the shared package uses `CLOCK_MONOTONIC_RAW`/`CLOCK_BOOTTIME`. `src/tests/common` needs the standard library only; `src/tests/camera` needs `numpy` + `opencv-python` (`pip install -e "./src[camera]"`). Loopback UDP on 127.0.0.1; no LLM, no network, no hardware, no root; ≈ 4 s | `VLT/30-synthesis.md` §13, `src/camera/README.md` | active |
| Fake `pmc` | Stand-in for linuxptp `pmc` in interactive mode for the ClockStatus tests; answers `GET <ID>` from recorded files | `python3 src/tests/common/data/fake_pmc.py <case-file>` (started by `test_clock_status.py`) | the case file names a folder under `src/tests/common/data/pmc/`; a missing folder = no answer | Python standard library; recorded answers are [estimated] format until checked on a Pi (S2) | `src/tests/common/data/pmc/README.md` | active |
| CameraNode standalone `--sim` runner | Run the full `CameraNode` loop (`Calibrator`, `Detector`, `PoseCheckWorker`, UDP output to the control ports, `MonitorLink`) without Pi/camera/PTP hardware | `cd src && python3 -m camera.camera_node --sim` | `--camera-id`, `--frames`, `--fps`, `--no-ball`, `--moved-after`, `--inline-pose`, `--save-images`, `--dump-obs`, `--verbose`, `--log-dir` | Python ≥ 3.11 on Linux/WSL, `numpy`, `opencv-python`; offline, no hardware | `src/camera/README.md` | active |
| Reference dataset & CN-T7 offset tools | Export/validate NF-VLT-21 PNG+JSONL reference packs and estimate the per-camera `t_exposure_ns` offset from the triangulation residual (`CN-T7`) | `cd src && python3 -c "from sim.reference_dataset import validate_reference_dataset"` / `tools/check_timing_offset.py` | `Path` to reference dataset / 3-camera observations | Python ≥ 3.11, `numpy`, `opencv-python`; offline, no hardware | `src/camera/README.md` | active |
| ArUco marker sheet generator | Print-ready A4 PDF / PNG sheets of the 12 `DICT_4X4_50` markers at exact scale | `cd src && python3 -m tools.generate_markers --out-pdf config/markers_400mm_a4.pdf` | `--out-pdf`, PNG output options | Python ≥ 3.11, `numpy`, `opencv-python`; offline | `src/camera/README.md` | active |

**Column guide** — Invocation: the exact command line from the repo root. Environment & preconditions: target env (dev/stage/prod), LLM or network calls (yes/no), required mocks, test data location, env vars/secrets. Status: `active` | `obsolete (reason)`.

## Notes (human)

<!-- Off limits for all skills. Copied verbatim on every rewrite. -->
