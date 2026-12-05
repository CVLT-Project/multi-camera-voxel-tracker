---
stage: control
owner: build
status: in_progress
revision: 51
created: 2026-11-02T15:27
updated: 2026-12-05T17:10
input: problem statement (chat)
title: Voxel Camera with Laser Tracking
code_root: ../../src
git: yes
language: en
budget_min: {intake: 60, concept: 120, synthesis_per_slice: 45, rescue: 60}
profile: profile/
contract_in: none
register: —
---

# Build: Voxel Camera with Laser Tracking

## Starting point

- **Input:** problem statement in prose (chat, 2026-11-02): "Voxel Camera with Laser Tracking. Three Raspberry Pi cameras stand at right angles around a cube. A ball swings on a string through the cube. A master node computes the 3D position of the ball. It steers a laser through a galvo mirror pair so that the spot stays on the ball. The cameras also see the spot, so the system measures its own aiming error."
- **Sponsor / product owner:** Ralf Hintersteininger (signs all build gates — profile)
- **Decision date:** open
- **Purpose of this build:** a working system in which three camera nodes and a master node track a swinging ball in 3D and keep a galvo-steered laser spot on it, measuring their own aiming error.

## Features

| Code | Title | Path | Field of application | Concept version | Status |
| --- | --- | --- | --- | --- | --- |
| VLT | Voxel Camera with Laser Tracking | A | distributed real-time system (+ embedded, hardware) | 0.4 | in_progress |

## Feature VLT — Voxel Camera with Laser Tracking

| Stage | Skill | File | Status | Current revision | Started | Finished | Minutes |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | intake | VLT/10-intake.md | done | 2 | 2026-11-02T15:28 | 2026-11-02T16:03 | 31 |
| 2 | concept | VLT/20-concept.v4.md (v3: VLT/20-concept.v3.md@1, v2: VLT/20-concept.v2.md@1, v1: VLT/20-concept.md@35) | done | 2 | 2026-11-02T16:03 | 2026-11-19T12:30 | many sessions (see Open items) |
| 3 | synthesis | VLT/30-synthesis.md | in_progress | 4 | 2026-12-05T10:03 | | |
| 4 | rescue | VLT/40-rescue.md | open | — | | | on demand |

### Gates VLT

| Gate | MANIFEST | When | Decision | By | Date | Rationale / accepted items |
| --- | --- | --- | --- | --- | --- | --- |
| PM review | Phase 4 | after concept §3–§10, before architecture | approved | Ralf Hintersteininger (sponsor), with the team | 2026-11-12 | requirements of concept rev 22 approved as written (Gate 1), incl. all requirements marked "proposed — PM review pending" / "Gate 1 pending". Accepted as open into the architecture (decided at Gate 2): OQ-3, OQ-4, OQ-7, OQ-12, OQ-14 (each with a proposal) and risk R-1 (camera mode vs. NF-VLT-18). Not part of this approval: the requirement change requests in §11 (ADR-VLT-017/020/021/022) — each needs its own team decision |
| Consistency review | Phase 6 | after architecture, before synthesis | approved | Ralf Hintersteininger (sponsor), with the team | 2026-11-19 | architecture of concept rev 31 approved. A-1, A-2, A-3 (switch-off delay 8 ms from datasheets), A-4 (schema fields before S1) accepted as proposed; A-5 (R-1) and A-6 (R-2) deferred as tracked open items, settled by the S2/S3 bench checks; OQ-3/4/7/12/14 resolved with their proposals; requirement change requests ADR-VLT-017/020/021/022 approved and applied in concept rev 32 (F-VLT-3/4/8/12/13/22/28/31/41 changed; F-VLT-43, F-VLT-44, NF-VLT-35 new); ADR-VLT-016 … 022 accepted |
| Gap analysis | Phase 9 | after the last slice | pending | | | |

## Cross-feature interactions

| Feature | Depends on | Touches | Interference risk | Where documented |
| --- | --- | --- | --- | --- |
| — | — | — | — | — |

## Decision log

| Time | Feature | Stage | Decision | Note |
| --- | --- | --- | --- | --- |
| 15:27 | VLT | — | start | path A (cold start), git yes, code root `src/` (project root) with one subfolder per node — user constraint |
| 15:28 | VLT | intake | next | intake started |
| 16:03 | VLT | intake | next | intake done (rev 2): 40 draft requirements, 8 open questions (OQ-1 … OQ-8); concept started |
| 16:13 | VLT | concept | — | §0–§10 written (rev 1): 21 F, 3 U, 20 NF; ADR-VLT-001 … 004; PM review pending |
| 16:16 | VLT | concept | — | sponsor decisions applied (concept rev 2): NF-VLT-4, U-VLT-3 dropped; F-VLT-14 optional. Logged as approval in error — corrected 16:20 |
| 16:20 | VLT | concept | stop | PM review still pending; requirements not approved; no architecture started; nothing of the concept committed |
| 16:24 | VLT | concept | wip_commit | user request: commit the requirements draft (concept rev 2, status in_progress) as work in progress for team discussion — a deliberate exception to RULES §6 (commits mark frozen states); on resume: ask the PM review question first |
| 16:31 | VLT | concept | — | team feedback applied (concept rev 3): NF-VLT-21 reference data set added; acceptance of F-VLT-1, 2, 3, 4, 6, 7, NF-VLT-11, NF-VLT-17 rewritten against it; still PM review pending; wip commit on user request |
| 2026-11-06 15:24 | VLT | concept | requirements review | user requested only useful additions/clarifications: proposed F-VLT-22 … F-VLT-24, NF-VLT-22; metric/release acceptance gaps exposed, OQ-9 … OQ-14 added; ≈ 90 fps reclassified as an unverified estimate; concept rev 4 and shared vocabulary updated; PM review pending, no architecture or commit |
| 2026-11-10 | VLT | concept | requirements review | user requested a DRS completeness and consistency check: proposed F-VLT-25 … F-VLT-29, NF-VLT-23 … NF-VLT-29; corrected F-VLT-8 (camera restart), F-VLT-16 (action delay), F-VLT-18/20 + `clock_sync_limit_ms` (pairwise π); sharpened F-VLT-1/4/11/15, U-VLT-1; exposed hit-rule degeneracy (OQ-9), F-VLT-14 vs. re-arm (OQ-8), calibration vs. F-VLT-8 (OQ-13); added OQ-15/16 and a DRS coverage table (§9); concept rev 5, CONTEXT rev 5; PM review pending, no commit |
| 2026-11-10 | VLT | concept | sponsor decisions | OQ-6/8/9/10/11/15/16/17 decided, OQ-12 (deadline classes) and OQ-14 (every camera pair ≥ 80 %) partly; ADR-VLT-005 … 011; F-VLT-14 deferred; F-VLT-30, NF-VLT-30 added; F-VLT-27 without pendulum model; OQ-13 kept for team discussion; concept rev 6, CONTEXT rev 6; PM review pending, no commit |
| 2026-11-10 | VLT | concept | sponsor decision | automatic calibration (ADR-VLT-012 supersedes ADR-VLT-004): cameras incl. lens from frame markers at every start + continuous pose check; galvo scan on demand with button held; 3-point check at arming (F-VLT-31); background stays with OQ-7; OQ-13 reduced to conventions and marker map; concept rev 7, CONTEXT rev 7 |
| 2026-11-10 | VLT | concept | sponsor decision | OQ-13 resolved: cube frame and rest position in §2, annotation pixel coordinates in NF-VLT-21, design details to the architecture; proposed U-VLT-4 (health overview incl. clock counters), U-VLT-5, F-VLT-32, F-VLT-33, NF-VLT-31 for integration and debugging; concept rev 8, CONTEXT rev 8; wip commit on user request |
| 2026-11-10 | VLT | concept | requirement added | proposed U-VLT-6 chain delay statistics (per stage and end to end, min/max/mean/jitter/percentiles, stage shares, histogram, saved per run); concept rev 9, CONTEXT rev 9 |
| 2026-11-10 | VLT | concept | sponsor decision | review gap G1 resolved: no arming button, the kill switch is the only physical control, arming/disarming/galvo scan/arming check decided by the control node software (ADR-VLT-013, amends ADR-VLT-001/003/007/012); U-VLT-2, F-VLT-8/11/13/21/30/31 rewritten; proposed safety latch cleared by kill-switch press and release; concept rev 10, CONTEXT rev 10; wip commit on user request |
| 2026-11-10 | VLT | concept | sponsor decision | review gap G2 resolved: monitoring laptop required to operate, no local indicators; U-VLT-7 added (state on connect, stale nodes, diagnostics logged locally), F-VLT-29 log contents extended; concept rev 11, CONTEXT rev 11 |
| 2026-11-10 | VLT | concept | sponsor decision | review gap G3 resolved: key-only SSH for administration, separate from control of the loop, which has no command interface; config changes take effect at restart (ADR-VLT-014, amends ADR-VLT-003); NF-VLT-10 rewritten, NF-VLT-28 adjusted; concept rev 12; wip commit on user request |
| 2026-11-10 | VLT | concept | Gate 1 preparation | checked against the report requirements and the lecture checklist [L] p. 287–288: design moved from §3–§5 to §10 (p. 287 rule); reason and lecture page per requirement; U-VLT-1 … 7 → F-VLT-34 … 40; G4 → NF-VLT-32, G5 → F-VLT-7/1; new F-VLT-41 (modes), NF-VLT-33 (timing of actions), NF-VLT-34 (reaction matrix, coverage); values for F-VLT-26/27/28; OQ owners as sub-team roles; lecture checklist table in §9; concept rev 13, CONTEXT rev 12 |
| 2026-11-10 | VLT | concept | hardware decision | galvo set (AliExpress), PCM5102A I2S DAC, Laserfuchs 650 nm 1 mW Class 2 laser (ADR-VLT-015); OQ-2, OQ-5 resolved; link faults detected by effect monitoring (team choice, ≈ 600 ms); F-VLT-15, NF-VLT-16 rewritten; galvo specs still open (OQ-4); concept rev 14, CONTEXT rev 13 |
| 2026-11-10 | VLT | concept | hardware data | galvo specs from the listing (±5 V, 0.33 V/°, ±15°/±30° optical, ≤ 0.5 ms step, ±12 V) added to ADR-VLT-015 and §6; NF-VLT-32 requires the cube within the usable scan angle; F-VLT-19 conditional; OQ-4 narrowed (wiring, supply, pattern board, level matching); concept rev 15 |
| 2026-11-12 | VLT | concept | effect supervision | requirement part of the camera-team review (PR review 2026-11-11): F-VLT-42 optical-effect watchdog (ADR-VLT-019); T3/T6/T7 origins and bounds (ADR-VLT-018); converter link faults detected only through an observable effect, blanket 600 ms withdrawn (ADR-VLT-015); F-VLT-8/13/15/21/26/29/31, NF-VLT-23/26/29/30/34, reaction matrix and OQ-4 adjusted. Camera handoff, timing budget and reference plan deferred to the architecture (M3). |
| 2026-11-12 | VLT | concept | M3 groundwork | camera-team handoff recast as proposed §11 content: interfaces and messages, T1 budget in five phases, g = 2 ms with derivation, reference plan; ADR-VLT-016/017/020/021/022 proposed for the M3 consistency review (Gate 2); requirement changes listed as change requests, not applied. Remaining transactions, integration tests and fault injection are M3 to-dos. |
| 2026-11-12 | VLT | concept | M3 groundwork | from the camera-team PR #6 (not merged): T2, T3 (frame-evidenced and local) and T5 budgets in §11.2, camera fault-injection tests in §11.4; T3 corrected (kill switch separate, budget consistent with T1). Requirements unchanged. |
| 2026-11-12 | VLT | concept | hardware fact | camera given: Raspberry Pi Camera Module v2.1 (IMX219, rolling shutter) on Pi 3 Model B+; OQ-1 resolved, §6 updated; the cropped 640 × 480 mode (≈ 26.5° × 20°) conflicts with the proposed layout (≥ 45°) — open check in §11.6. |
| 2026-11-12 | VLT | concept | report review | consistency fixes for the M2 report (rev 20): galvo, DAC and laser recorded as given hardware (ADR-VLT-015); open-question limits marked as architecture values with the requirements that need them; F-VLT-42 → ADR-VLT-018/019; F-VLT-14 row, reaction-matrix camera row, checklist row 18 and duplicate T1/π wording corrected; no requirement changes meaning. |
| 2026-11-12 | VLT | concept | start-up and envelope | rev 21, on user instruction: F-VLT-28 allows the start-up galvo scan (conflict with F-VLT-13 resolved); operating envelope from the OQ-14 proposal fixed in NF-VLT-1 (release 100 … 300 mm, ≤ 1000 mm/s, ≤ 4000 mm/s²); risk R-1 (camera mode vs. 30 ms) recorded in §8. |
| 2026-11-12 | VLT | concept | review follow-up | NF-VLT-1 lowest release ≈ 120 mm (F-VLT-7 threshold), room lighting defined and recorded; F-VLT-28 failure path and second-scan case; ADR-VLT-016 no longer claims the operating envelope (now NF-VLT-1). |
| 2026-11-12 20:15 | VLT | concept | Gate 1 approved | PM review (MANIFEST Phase 4) passed on concept rev 22: requirements approved by the sponsor with the team; open questions OQ-3/4/7/12/14 and risk R-1 carried into the architecture; §11 change requests not approved with it. Architecture (second half of the concept) may start. |
| 2026-11-17 10:00 | VLT | concept | next | architecture started (concept rev 23): "Proposed" markers removed from the approved requirements, CONTEXT rev 18 terms active |
| 2026-11-17 10:15 | VLT | concept | sponsor decision | programming language: Python 3 on every node (ADR-VLT-023); new risk R-2 (Python timing on the galvo output stream and camera detection) |
| 2026-11-17 12:00 | VLT | concept | architecture written | concept rev 24: §11 module tree, slices S1–S8, module specs, flow, interfaces, state machine, testability, scaling, traceability (76/76 requirements); T6/T7/kill switch/arming check/scan budgets and tests; §12 consistency review: 2 MISMATCH (A-1, A-4), 3 DANGLING (A-3, A-5 = R-1, A-6 = R-2); handed back for Gate 2 |
| 2026-11-17 14:00 | VLT | concept | user request | concept rev 25: simulators named by boundary — node simulators (`*NodeSim`) in `sim/` with shared `Scenario`; hardware simulators with the node that uses them (`camera/sim_camera.py`, `galvo/sim_galvo_hw.py`, `common/sim_clock.py`); CONTEXT rev 20; no requirement or §12 verdict changed |
| 2026-11-17 14:10 | VLT | concept | wip_commit | user request: commit concept rev 25 (architecture + consistency review, Gate 2 pending) as work in progress for team review — exception to RULES §6 as before Gate 1 |
| 2026-11-17 17:00 | VLT | concept | sponsor decisions | transaction review against [L] (concept rev 26, approved incl. requirement wording): T1 from the physical change, p99 ≤ 45 ms (NF-VLT-18), free-running cameras ≥ 80 fps, no phase-lock, constant-acceleration prediction mandatory; transactions only T1/T3/T6/T8, the rest fault reactions or mode activities, monitoring no transaction (NF-VLT-26/29, F-VLT-10/17/34/42, NF-VLT-23/30); §11.2 complete chains with WCET per stage; design fixes A-7/A-8; ADR-VLT-008/011/018/019/021 amended; CONTEXT rev 21 |
| 2026-11-17 17:05 | VLT | concept | wip_commit | user request: commit concept rev 26 as work in progress |
| 2026-11-17 18:00 | VLT | concept | design detail | user request: MonitorMessage images base64-encoded in JSON (`jpeg_b64`, ≤ 40 kB encoded); network budget updated; concept rev 27 |
| 2026-11-17 18:30 | VLT | concept | design detail | user request: §11.1 states that all node messages are JSON and gives one JSON example per message (shown in the M3 report under each field table); `type` field in every message; `setup_revision` = full SHA-256 as in the schema; concept rev 28 |
| 2026-11-17 18:40 | VLT | concept | wip_commit | user request: commit concept rev 28 and the M3 report, push and merge into main |
| 2026-11-17 20:00 | VLT | concept | team decisions | integration test debugging concept (M3), §11.7: monitor as main tool with mirror stream, plausibility checks and incident list (laptop optional, nothing waits); Saleae Logic 8 with wiring profiles A/B, LED blinker, photodiode, trace pins; Replay as referee for timing vs functional; FaultInjector in the test profile only; S7 right after S1; owners: control team (monitor, recorder, replay), laser team (bench), camera team (reference data), fault injection to the first team done; roles = camera/control/laser team; ADR-VLT-024; concept rev 29, CONTEXT rev 22 |
| 2026-11-17 20:30 | VLT | concept | user decision | LED blinker and photodiode removed from the debugging bench (§11.7): wiring profiles carry laser enable, kill switch and trace pins only; input stage and physical output not measured independently; §11.2/§11.4/§11.6 still name them (open); concept rev 30 |
| 2026-11-17 21:00 | VLT | concept | user decision | LED and photodiode removed everywhere (requirement wording approved): NF-VLT-29 example, acceptance of F-VLT-42, NF-VLT-5/16/18/25/30, §11.2 check column, §11.4 measurements, S2/S3 acceptance, FrameSource row time; switch-off delay estimated from datasheets (A-3 open); concept rev 31 |
| 2026-11-17 21:15 | VLT | concept | wip_commit | user request: commit concept rev 31, ADR-VLT-024 and both M3 reports (architecture, debugging concept), push and merge into main |
| 2026-11-19 10:20 | VLT | concept | Gate 2 approved | consistency review (MANIFEST Phase 6) passed; decisions as in the Gates table. Concept rev 32 applies them (requirement wording shown to and approved by the user); M3 report regenerated with Gate 2 approved (19 November 2026) and the changed requirements |
| 2026-11-19 11:30 | VLT | concept | user request | team contracts (concept rev 33, §11.8): every module owned by one team; `common/` split by main user (camera_model → camera team; galvo_model, trace_pin → laser team; rest → control team); message changes reviewed by all three teams; requirements without a module assigned; `deploy/` owner still to be named before S8. One PDF per team generated (`reports/build_m3_contracts.py`) |
| 2026-11-19 12:15 | VLT | concept | user request | MonitorMessage completed (concept rev 34, §11.1): kinds `status`, `health`, `diagnostics`, `event`, `image`, `run_result`, `slot`, `target_record` plus the mirror stream, sender and rate per kind, payload table per kind and node, JSON examples; envelope adds `session_id`, `monitor_seq`; `alarm` → event; *Monitoring* row per team contract. Proposed — review of all three teams pending. M3 report and contracts regenerated; report generator now names §11.x subsections instead of printing "the architecture.N" |
| 2026-11-19 12:30 | VLT | concept | next (done) | user: "fix it to 45 ms and commit" — §11.2 source-to-use limit corrected to 45 ms; concept rev 35 set `done`; committed with ADRs, reports and contracts (`build(VLT): concept done`); synthesis next |
| 2026-12-01 | VLT | M4 reporting | user request | Submission reports prepared for the camera team only; user identifies the team as "Kamera Team". One self-contained PDF each for Camera0/1/2, generated from the frozen concept rev 35 plus a camera-specific test/deployment supplement. 27 specified tests, 48 copied requirement texts per report; report QA checks actual PDF content and layout. Camera helper profile/reference plan/Observation schema aligned with approved M3 values. Target tests, hardware/FOV qualification and monitoring-payload review remain open; no implementation or hardware pass is claimed. Product synthesis remains open. |
| 2026-12-01 | VLT | M4 reporting | scope correction by user | The preceding per-instance PDF split was an incorrect interpretation. There are three responsible teams (camera, laser, control); this delivery is one CameraNode-type report for Kamera Team. Camera0/1/2 are instance configurations inside the same report. Generator, verifier, renderer and ZIP corrected; previous instance PDFs and ZIP retained outside the delivery folder under reports/tmp/m4-camera/superseded-instance-reports/. The single report retains 27 test specifications and 48 full requirement texts; no laser/control report is produced. |
| 2026-12-01 | VLT | M4 reporting | consistency review requested | Checked against the final M3 contract. Clarified the shared 4 ms camera action, explicit M4 periodic-action allocations and 995 ms moved-camera response allocation, calibration pixel-plane transform, uncertainty-aware 1 ms transport test, and reconstructed T1/T3/T6 bounds without double counting. Proposed unknown-calibration marker remains subject to receiver review (CAM-R09). Source ambiguities in monitoring history (CAM-R05) and physical-output wording F-VLT-39 versus NF-VLT-29 (CAM-R10) are explicit owned open points. Frozen concept/requirements unchanged; hardware feasibility and target execution still unqualified. |
| 2026-12-02 | VLT | M4 reporting | user request | Control-team node report: one self-contained ControlNode PDF generated by `reports/build_m4_control.py` from the frozen concept rev 35 plus the control team's M4 content (stage duties, periodic actions, platform/deployment, 50 node tests CTL-L/I/T, stubs, open points CTL-R01 … R11). 60 requirements copied in full, coverage table included. No test executed, no hardware pass claimed; Moodle team name to be confirmed (default = M2/M3 team name). Frozen concept unchanged. |
| 2026-12-03 | VLT | concept | sponsor decision | ADR-VLT-026 (compact setup: 400 mm cube, 40 mm ball, one camera mode) accepted, ADR-VLT-027 (cropped-field calibration, all-zero calibration_id) rejected. Concept redo → `VLT/20-concept.v2.md` rev 1 (current version): NF-VLT-1 and NF-VLT-35 new texts, NF-VLT-18 new reason, OQ-3/OQ-14 amended, new OQ-18 (moved-camera revocation, camera + control team), §11.5 geometry, galvo scan 27 points, message examples; R-1/A-5 resolved by design, S2 bench check remains. `camera-calibration-guide.md` obsolete. M4 camera node report regenerated from v2 (`build_m4_node_reports.py`). Not yet aligned: control node report (still rev 35), `camera-profile.json`, `camera-reference-plan.json`, `camera-calibration.schema.json`, the superseded `DRS_M4_Kamera_Team_CameraNode.pdf`. |
| 2026-12-05 10:05 | VLT | synthesis | next | control team starts synthesis on branch `vlt/control-common`: test concept (§13) for the shared package `src/common/` written (synthesis rev 1). The camera team's standalone `Camera_Node/common/` (PR #27) was reviewed against §11: `messages`, `sequence`, `sim_clock` are taken over; `udp_link`, `clock_status`, `config`, `setup_identity`, `event_log`, `monitor_link`, `node_health`, `rt_loop` are rebuilt; `geometry` is new. Design choices D-1 … D-12 stated in §13. The camera team's `30-synthesis.md` on its unmerged branch will need merging with this one. |
| 2026-12-05 10:15 | VLT | synthesis | user decisions | the control team tells the camera team about D-1 (one port per message type) and the review findings itself; schema update (A-4) as a concept revision alongside the code, before the S1 merge; commit when the shared package is green |
| 2026-12-05 10:30 | VLT | synthesis | slice done | S1 part 1, shared package `src/common/`: 75/75 tests green (Python 3.11 and 3.14); design choices D-1 … D-16; eight concept changes requested (synthesis slice log), to go into the concept revision before the S1 merge |
| 2026-12-05 11:00 | VLT | concept | redo | concept v3 (version 0.3, rev 1) written from the synthesis findings of S1 part 1: one port per message type, CameraCalibration bound to the camera's session, retired sessions older, decode by `type`, schema files (A-4: calibration 4–50 markers, new Target and GalvoStatus schemas), stale node 2 s, 32-hex session IDs, config `addresses`/`ports`/setup-revision exclusions, `pose_check_max_error_px`, §11 interface additions; new OQ-19; port map `VLT/port-map.md` |
| 2026-12-05 11:30 | VLT | concept | accepted | v3 accepted by the sponsor (chat); status done, current concept version 0.3. Port and message items stay *proposed — review of all three teams pending* before the S1 merge (§11.8) |
| 2026-12-05 15:55 | VLT | synthesis | slice done | S1/S2/S4 camera part: camera code from `vlt/camera-synthesis` ported onto `src/common/` (branch `vlt/camera-on-control-common`); control team approved `ClockStatus.boottime()` and `RtLoop.run_paced()`; 104/104 tests green (synthesis rev 3) |
| 2026-12-05 16:15 | VLT | concept | redo (draft) | concept v4 (version 0.4, rev 1, `status: in_progress`) drafted from synthesis rev 3: boottime, run_paced, MarkerMap module, CameraNode signature, proposed answer to OQ-19; new finding A-9 (camera second mark up to one frame late, NF-VLT-5). Current concept stays v3@1 until the sponsor accepts v4; not committed (RULES §6: commit on acceptance) |
| 2026-12-05 16:45 | VLT | concept | accepted | the camera, control and laser teams approved the v3 port and message items (D-1, D-2, D-13, D-14, D-16, `addresses` / `ports`), the MonitorMessage kinds and payloads (rev 34) and the v4 changes; the sponsor accepted v4 (chat). `VLT/20-concept.v4.md` rev 2, status done, current concept version 0.4; OQ-19 resolved (three camera keys in §10); *proposed* markers removed. A-9 and OQ-18 stay open. Synthesis marked `stale` (document first, code follows): the code already follows v4 except the OQ-19 keys in `Config` |
| 2026-12-05 17:10 | VLT | synthesis | redo (v4 sync) | synthesis rev 4 cites `20-concept.v4.md@2`: OQ-19 keys `calibration_timeout_s`, `calibration_max_reprojection_px`, `calibration_announce_period_ms` in `common/config.py` (reprojection limit hashed into `setup_revision`, the other two operational); camera node reads them; 105/105 tests green. Stale cleared |

## Open items for the Director

- Concept done 2026-11-19 (rev 35). Next: synthesis, starting with S1 (walking skeleton, hardware-free), S7 right after.
- ~~Concept revision needed before the S1 merge~~ — done: `VLT/20-concept.v3.md` accepted 2026-12-05. The v3 port and message items were approved by all three teams on 2026-12-05.
- Concept v4 accepted 2026-12-05 (current, version 0.4); synthesis synced to v4 (rev 4, OQ-19 keys in `Config`). Still open: A-9 (camera second mark, options a/b/c, before the NF-VLT-5 measurement) and OQ-18 (moved-camera calibration revocation, before S2; for v5).
- Tracked open items from Gate 2: A-5 / R-1 (camera mode: field of view vs. ≥ 80 fps, bench check in S2 — S2 accepted only with it) and A-6 / R-2 (Python timing, bench checks in S2 and S3). A failure leads to a change request (NF-VLT-18, layout or compiled kernel).
- Name the owner of `deploy/` (node image and setup scripts; NF-VLT-13, NF-VLT-28) before S8.
- A-4: camera Observation schema now includes the approved stage stamps (M4 reporting, 2026-12-01); camera timing profile and reference bench plan are aligned too. Target/GalvoStatus schema alignment remains open before S1; runtime camera contract/adoption tests remain to be implemented.
- M4 camera-team delivery is one CameraNode-type PDF covering all camera instances, separate from synthesis progress. Camera team owns its camera provision recipe and release/wiring qualification; shared `deploy/` ownership and physical target results are not resolved by producing the report.
- Concept stage is far beyond its 120-min budget (running since 2026-11-02) — note for the retro.

## Notes (human)

<!-- Off limits for all skills. The human corrects, adds and comments here. Copied verbatim on every rewrite. -->
