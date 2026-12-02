---
stage: shared
owner: build-synthesis
status: in_progress
revision: 6
created: 2026-11-02T15:28
updated: 2026-12-02T11:02
input: VLT/20-concept.v2.md@2, compact M4 submission correction (chat, 2026-12-02)
---

# Test & Debug Tooling Register

_Single inventory of every test runner, fixture generator, debug helper, inspection script and diagnostic command in this project. Read it **before** writing any such tool and reuse if one fits; register every new or changed tool in the **same commit**; remove or mark `obsolete (reason)` in the same commit a tool is deleted. The gap analysis (MANIFEST Phase 9) checks both directions: orphans and ghosts._

| Name | Purpose | Invocation (copy-paste) | Key parameters | Environment & preconditions | Docs | Status |
| --- | --- | --- | --- | --- | --- | --- |
| M4 camera report generator | Export one self-contained CameraNode type report for the camera team, including all instance bindings and requirement coverage preflight | `node planning/build/reports/build_m4_camera.js` | `--html-only`, `--browser`, `--team` | Node.js and local Chromium/Edge; offline, no LLM, no target hardware | `reports/README.md` — M4 camera-team delivery | active |
| M4 PDF content verifier | Check single-report scope, signed instance geometry, full test content and requirement coverage, M3 transaction arithmetic, M4 periodic/WCET ledger, source hashes, PDF text/metadata/bounds and owned source ambiguities | `node planning/build/reports/check_m4_camera.js` | `--pdfjs <local pdf.js>` optional when auto-discovered | Node.js + local PDF.js; offline, no LLM, no target hardware. Does not execute node tests. | `reports/README.md` — M4 camera-team delivery | active |
| M4 PDF visual renderer | Render every delivered PDF page and six-page contact sheets for visual QA | `powershell -NoProfile -ExecutionPolicy Bypass -File planning/build/reports/render_m4_camera.ps1` | `-PageWidth`, `-LimitPages`, `-PdfDirectory`, `-RenderDirectory` | Windows.Data.Pdf + System.Drawing; offline, no LLM, no target hardware | `reports/README.md` — M4 camera-team delivery | active |
| M4 nominal camera geometry audit | Check <=750 mm camera distance, whole-ball envelope/pixel sizes, complete marker pads, scan/check/reference visibility and galvo angle reserve; not a physical test | Invoked by node planning/build/reports/check_m4_camera.js through reports/camera_geometry.js | Current VLT-CAM-2 profile and reference plan | Node.js; offline, no LLM or hardware | reports/README.md - compact M4 amendment | active |

**Column guide** — Invocation: the exact command line from the repo root. Environment & preconditions: target env (dev/stage/prod), LLM or network calls (yes/no), required mocks, test data location, env vars/secrets. Status: `active` | `obsolete (reason)`.

## Notes (human)

<!-- Off limits for all skills. Copied verbatim on every rewrite. -->
