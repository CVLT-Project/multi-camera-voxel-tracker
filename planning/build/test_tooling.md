---
stage: shared
owner: build-synthesis
status: in_progress
revision: 5
created: 2026-11-02T15:28
updated: 2026-12-05T10:30
input: VLT/20-concept.md@35, M4 camera-team report request (chat, 2026-12-01), VLT/20-concept.v2.md@1
---

# Test & Debug Tooling Register

_Single inventory of every test runner, fixture generator, debug helper, inspection script and diagnostic command in this project. Read it **before** writing any such tool and reuse if one fits; register every new or changed tool in the **same commit**; remove or mark `obsolete (reason)` in the same commit a tool is deleted. The gap analysis (MANIFEST Phase 9) checks both directions: orphans and ghosts._

| Name | Purpose | Invocation (copy-paste) | Key parameters | Environment & preconditions | Docs | Status |
| --- | --- | --- | --- | --- | --- | --- |
| M4 camera report generator | Export one self-contained CameraNode type report for the camera team, including all instance bindings and requirement coverage preflight | `node planning/build/reports/build_m4_camera.js` | `--html-only`, `--browser`, `--team` | Node.js and local Chromium/Edge; offline, no LLM, no target hardware | `reports/README.md` — M4 camera-team delivery | active |
| M4 PDF content verifier | Check single-report scope, signed instance geometry, full test content and requirement coverage, M3 transaction arithmetic, M4 periodic/WCET ledger, source hashes, PDF text/metadata/bounds and owned source ambiguities | `node planning/build/reports/check_m4_camera.js` | `--pdfjs <local pdf.js>` optional when auto-discovered | Node.js + local PDF.js; offline, no LLM, no target hardware. Does not execute node tests. | `reports/README.md` — M4 camera-team delivery | active |
| M4 PDF visual renderer | Render every delivered PDF page and six-page contact sheets for visual QA | `powershell -NoProfile -ExecutionPolicy Bypass -File planning/build/reports/render_m4_camera.ps1` | `-PageWidth`, `-LimitPages`, `-PdfDirectory`, `-RenderDirectory` | Windows.Data.Pdf + System.Drawing; offline, no LLM, no target hardware | `reports/README.md` — M4 camera-team delivery | active |
| M4 control report generator | Export the self-contained ControlNode report for the control team (copies requirement texts, messages, budgets from the concept; mechanical report-rule checks) | `python3 planning/build/reports/build_m4_control.py` | `--team`, `--browser`, `--html-only` | Python 3 stdlib + local Chrome/Chromium; offline, no LLM, no target hardware. Does not execute node tests. | `reports/README.md` — M4 control-team delivery | active |
| Unit and contract test runner | Run every product test (shared package so far) | `python3 -m unittest discover -s src -t src -p "test_*.py"` | `-p "test_<module>.py"` for one module, `-v` for names | Python ≥ 3.11 standard library only; loopback UDP on 127.0.0.1; no LLM, no network, no hardware, no root; ≈ 1 s | `VLT/30-synthesis.md` §13 | active |
| Fake `pmc` | Stand-in for linuxptp `pmc` in interactive mode for the ClockStatus tests; answers `GET <ID>` from recorded files | `python3 src/tests/common/data/fake_pmc.py <case-file>` (started by `test_clock_status.py`) | the case file names a folder under `src/tests/common/data/pmc/`; a missing folder = no answer | Python standard library; recorded answers are [estimated] format until checked on a Pi (S2) | `src/tests/common/data/pmc/README.md` | active |

**Column guide** — Invocation: the exact command line from the repo root. Environment & preconditions: target env (dev/stage/prod), LLM or network calls (yes/no), required mocks, test data location, env vars/secrets. Status: `active` | `obsolete (reason)`.

## Notes (human)

<!-- Off limits for all skills. Copied verbatim on every rewrite. -->
