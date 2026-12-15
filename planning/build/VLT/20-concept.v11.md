---
stage: concept
owner: build-concept
status: done
revision: 2
version: 0.11
created: 2026-12-15T19:00
updated: 2026-12-15T19:30
input: VLT/20-concept.v10.md@1, user decisions of 2026-12-15 (a test configuration *aiming measurement* so that the aiming error can be measured with the laser on although the first runs are expected to miss; scope: the T6 alarm of F-VLT-26 and the 5 mm tolerance of F-VLT-31 only, T3 and everything else unchanged; the galvo node is not changed), code finding of 2026-12-15 (EffectSupervisor uses constants instead of the v8 keys), acceptance of v11 by the sponsor (chat, 2026-12-15); history v10: VLT/20-concept.v9.md@2, user decision of 2026-12-10 (the measured end to end covers the whole T1 chain: measured frame interval before the exposure, 1 ms mirror settling after the apply, against the unchanged 45 ms), acceptance of v10 by the sponsor (chat, 2026-12-10); history v9: VLT/20-concept.v8.md@4, VLT/30-synthesis.md@20 (§13 *Monitor, S7 part 2*, D-59 … D-71, D-53 revised; slice log S7 part 2, slices 1–5; findings S7-2 and S7-3), user decisions of 2026-12-09 (chain statistics recomputed on the laptop, no new MonitorMessage kind; S7-2: reword the F-VLT-38 acceptance, no leave-one-out check), acceptance of v9 by the sponsor (chat, 2026-12-09); history v8: VLT/20-concept.v7.md@2, VLT/30-synthesis.md@11 (D-38 GalvoModel stand-in, D-40 values without keys), the laser team's node on branch `Laser_Galvo_Node` (`SET x y laser`, x/y in [-1, 1]), user decisions of 2026-12-09 (draft a proposal: mirror commands instead of 3D targets; galvo scan by search, response and closed-loop steering instead of an open-loop 27-point grid — the user's idea; an explicit F-VLT-42 exception for the search; mirror spacing fixed), acceptance of v8 by the sponsor (chat, 2026-12-09); history v7: VLT/20-concept.v6.md@2, VLT/30-synthesis.md@8 (§13 *Control node core, S1*, D-27 … D-37, slice log *S1 control core* and its revision), user decisions of 2026-12-09 (S1 core first, galvo node through its message interface only, OQ-18 option 1 with `calibration_valid` required and without default, CameraNodeSim unchanged, prediction tested against 4 mm with injected noise), sponsor acceptance of v7 (chat, 2026-12-09); history v6: VLT/20-concept.v5.md@2, VLT/30-synthesis.md@7 (slice log *S7 part 1* and *S7-1 fix*: monitor interface additions D-17 … D-26, SimFrameSource readout timing), user decisions of 2026-12-08 (S7 in two parts, ports 5040 and 127.0.0.1:8080, dashboard layout agreed on a mockup, concept revision approved in principle, S7-1 fixed in the simulator), sponsor acceptance of v6 (chat, 2026-12-08); history: see the input line of VLT/20-concept.v5.md
feature: VLT
---

# VLT Concept — Consolidated Requirements

_Sections 0–12 of the MANIFEST document structure. Together with `30-synthesis.md` (Sections 13–16) this is the source of truth for the feature's code: a fresh agent, given only these files and `CONTEXT.md`, must be able to regenerate the implementation. IDs carry the feature code (`F-VLT-1`) and never change after `done`; reruns append, never renumber._

## 0. Synthesis Context

- **Development path:** A — frontloaded (cold start from a problem statement).
- **Synthesis dependencies:** none.
- **Synthesis scope:** the complete software of all node types (camera, control, galvo), the calibration procedures, the node setup scripts and the monitoring server on the laptop. Hardware (converter board, kill switch, laser) is specified by its interface only; the hardware watchdog remains out of scope (§7).
- **Field of application:** distributed real-time system (+ embedded, hardware) — checklists: Cross-cutting, DRS, Embedded, Hardware, By Technology, General Robustness (Software).

### Register trace

not relevant — no register

### Requirements review — 2026-11-06

F-VLT-22 … F-VLT-24 and NF-VLT-22 are proposed additions from a review of the existing requirements, not sponsor-approved decisions. OQ-9 … OQ-14 identify implementation blockers and conflicting interpretations; their owners and affected requirements are listed in §8. Existing sponsor decisions remain in place. In particular, the measurement and recovery rules are not implementation-ready until OQ-9 … OQ-12 are settled. No architecture is introduced by this review.

### DRS completeness review — 2026-11-10

Review of the whole requirement set against the DRS checklist (coverage table in §9) and against itself. All items below are **proposals pending the PM review**, not sponsor-approved decisions.

- **Added (proposed):** F-VLT-25 (galvo status feedback), F-VLT-26 (actuator-effect monitoring), F-VLT-27 (fusion plausibility), F-VLT-28 (start-up, ground state, shutdown), F-VLT-29 (safety event log); NF-VLT-23 (fault hypothesis), NF-VLT-24 (global time base), NF-VLT-25 (fail-safe laser enable), NF-VLT-26 (real-time transaction classes), NF-VLT-27 (state-message semantics and load hypothesis), NF-VLT-28 (node platform and isolated network), NF-VLT-29 (independent timing measurement).
- **Inconsistencies corrected in place (confirm at PM review):** F-VLT-20 / `synced` / `clock_sync_limit_ms` used a per-node 1 ms limit, which allows 2 ms between two nodes and so breaks the pairwise bound of NF-VLT-5 — now π/2 = 0.5 ms per node. F-VLT-16 would alarm on every laser-off transition, because frames exposed before the switch-off took effect still show the spot — action-delay window added. F-VLT-8 narrowed to control/galvo restarts, in line with the sponsor's degraded-mode decision (F-VLT-11/17); the full recovery policy stays in OQ-11. F-VLT-18 now checks the pairwise bound.
- **Acceptance sharpened:** F-VLT-1 (spot on the ball as a separate case — the laser is a hidden channel into ball detection), F-VLT-4 (tail bound, not only median), F-VLT-11 (camera absent vs. ball not seen), F-VLT-15 (defined output at power-up).
- **Wrong or contradictory requirements exposed, decision needed:** the hit rule of F-VLT-7 is degenerate if read as a 3D distance (OQ-9, extended); F-VLT-14 cannot meet "resumes ≤ 1 s" in `button` mode, because the target timeout puts the system into the safe state, and re-arming then needs a button press (OQ-8, extended); the galvo calibration (F-VLT-13) and the F-VLT-5 acceptance need the laser on without a ball, which F-VLT-8 forbids (OQ-13, extended).
- **New open questions:** OQ-15 (activation and cadence of the loop), OQ-16 (on-chip watchdog as a no-hardware mitigation of the dropped NF-VLT-4), OQ-17 (prediction model without pendulum assumption).
- **Sponsor decision 2026-11-10:** the pendulum exists only for a reproducible setup; no plausibility check or rejection may rely on pendulum motion (F-VLT-27 revised accordingly).

### Sponsor decisions — 2026-11-10

- Also proposed: U-VLT-6 (chain delay statistics per stage and end to end).
- Later the same day: automatic calibration (ADR-VLT-012, superseding ADR-VLT-004, F-VLT-12/13/31). OQ-13 resolved by defining the cube frame and the rest position (§2); marker map and setup-revision contents move to the architecture. Proposed for integration and debugging: U-VLT-4 (system health overview incl. clock counters), U-VLT-5 (fused position drawn into camera images), F-VLT-32 (session recording and replay), F-VLT-33 (dry-run modes), NF-VLT-31 (nodes testable against simulated peers).
- Later the same day (requirements review, gap G1): no arming button. The kill switch is the only physical control; arming, disarming, galvo scan and arming check are decided by the control node software (ADR-VLT-013). Rewritten: U-VLT-2, F-VLT-8/11/13/21/30/31; arming-button integration point and `arm_mode` / `arm_button_*` keys obsolete; added `galvo_scan_max_attempts`. Proposed (PM review pending): latched safe state after alarms or repeated safety faults, cleared by pressing and releasing the kill switch (F-VLT-21).
- Later the same day (review gap G2): the monitoring laptop is required to operate the demo and is the only status display; no local indicators. Added U-VLT-7 (state shown on connect, stale nodes flagged, diagnostics also logged locally); F-VLT-29 log contents extended.
- Later the same day (review gap G3): admin access over key-only SSH is allowed, separate from control of the loop, which has no command interface (ADR-VLT-014, amends ADR-VLT-003). NF-VLT-10 rewritten; NF-VLT-28 allows a team machine for administration outside acceptance runs.

### Gate 1 preparation — 2026-11-10 (rev 13)

Checked against the report requirements and the lecture's own DRS checklist ([L] p. 287–288, 18 items; §9).

- **Requirements vs. architecture:** the rule of [L] p. 287 is applied: given items are requirements, items we choose belong in the architecture. Design detail removed from §3–§5 is listed in §10 (*Moved out of the requirements*) as input for the architecture; nothing was dropped.
- **Every requirement** now has a reason and, where it contains a time, a unit and a lecture page [L].
- **IDs:** U-VLT-1 … 7 became F-VLT-34 … 40 (mapping in §4).
- **Values set (proposed):** F-VLT-26 (20 mm outside the cube; 50 mm for 500 ms), F-VLT-27 (10 px), F-VLT-28 (60 s).
- **Review gaps closed (proposed):** G4 → NF-VLT-32 (layout); G5 → F-VLT-7 (rest position, release after a hold towards rest, frame-to-update mapping) and F-VLT-1 (image radius ± 2 px); NF-VLT-21 adds hand-carried ball frames.
- **Lecture checklist gaps closed (proposed):** item 2/10 → F-VLT-41 (modes and mode changes); item 6 → NF-VLT-33 (periods, WCET, phase sensitivity); item 15 → NF-VLT-34 (reaction matrix, coverage 100 %, ≥ 10 injections per row).
- **Open-question owners** are sub-team roles (§8).

### Hardware selection — 2026-11-10 (rev 14)

Galvo set, PCM5102A I2S DAC and Laserfuchs Class 2 laser selected (ADR-VLT-015); OQ-2 and OQ-5 resolved, OQ-4 extended by level matching. Team decision: converter link faults are detected by effect monitoring (F-VLT-26, ≈ 600 ms), no read-back. Rewritten: F-VLT-15, NF-VLT-16; adjusted: NF-VLT-2, F-VLT-21, NF-VLT-23, reaction matrix, §6.

Galvo specs from the listing (rev 15): ±5 V input at 0.33 V/°, ±15° optical standard (±30° max), small-step response ≤ 0.5 ms, ±12 V supply; no pattern board listed. The DAC covers ≈ 59 % of the input range, so NF-VLT-32 now requires the cube to fit the usable scan angle; F-VLT-19 is conditional; OQ-4 narrowed to wiring, supply, pattern board, level matching and measurement on delivery.

### Effect supervision and shutdown origins — 2026-11-12 (rev 16)

Taken from the camera-team review (requirement part only; the camera handoff, timing budget and reference plan move to the architecture). Changes in meaning: (1) new F-VLT-42 — optical-effect watchdog in every laser-on mode (ADR-VLT-019); (2) F-VLT-26 — a spot outside the cube shuts down without the 500 ms wait (T3), the 500 ms for a large aiming error count from the first qualifying exposure, a measurement ≤ 50 mm clears the episode, a missing measurement does not; (3) NF-VLT-26 — new transaction classes T6 (effect supervision, 500 ms + ≤ 100 ms) and T7 (galvo hang, ≤ 1 s total), each with a stated origin (ADR-VLT-018); (4) converter link faults — the blanket "detected within 600 ms" is withdrawn; a fault is covered only through an observable effect, a fault without one is a residual limitation (F-VLT-15/21, NF-VLT-23, reaction matrix, ADR-VLT-015); (5) F-VLT-13/31 — loss of the measurable spot fails the scan or check with the laser off; an unmeasurable check point never passes; (6) F-VLT-8, F-VLT-29, NF-VLT-29/30/34 — follow-ups of (1)–(4); (7) OQ-4 — a draft layout needs ≈ ±14.2° usable optical half-angle, the bare DAC gives ≈ ±8.9°. No other requirement wording is changed.


OQ-6, OQ-8, OQ-9, OQ-10, OQ-11, OQ-15, OQ-16, OQ-17 decided; OQ-12 decided for the deadline classes (numeric limits still open); OQ-14 decided for degraded mode (envelope and error budget still open); OQ-13 open for team discussion. New ADRs: ADR-VLT-005 … ADR-VLT-011. Rewritten: F-VLT-3/4/5/6/7/8/11/13/21, NF-VLT-1/2/18, NF-VLT-23 (hang), NF-VLT-26 (decided). F-VLT-14 deferred. Added: F-VLT-30 (kill-switch sense), NF-VLT-30 (on-chip watchdog). The other requirements proposed on 2026-11-10 remain proposals until the PM review.
### Camera hardware — 2026-11-12 (rev 19)

The camera is given: Raspberry Pi Camera Module v2.1 (Sony IMX219, rolling shutter, 62.2° × 48.8°) on Raspberry Pi 3 Model B+ (photos of the boards). OQ-1 resolved; §6 updated. OQ-3, OQ-7, OQ-12 and OQ-14 marked as deferred to the architecture, each with its proposal; The galvo output chain works on the bench without a pattern board (photos), so OQ-4 is deferred to the architecture as well; F-VLT-19 evidence → [evidenced]. No question that blocks a requirement remains open. No requirement wording changed. Consequence for the M3 proposals: the 640 × 480 high-rate mode is cropped (≈ 26.5° × 20°) — see §11.6.

### Report review — 2026-11-12 (rev 20)

Consistency fixes from a review of the M2 report; no requirement changes meaning. The galvo, DAC and laser are given hardware (ADR-VLT-015 reworded; "selected" → "given" in F-VLT-19, NF-VLT-2, NF-VLT-16). F-VLT-22: limit values are set in the architecture. F-VLT-42 cites ADR-VLT-018/019. NF-VLT-14 no longer names repository paths. NF-VLT-24 and NF-VLT-26 (T1) refer to NF-VLT-5 and NF-VLT-18 instead of restating them. Reaction matrix: one camera lost uses the observation-age limit, T3 only below two cameras. §8: F-VLT-14 row consistent with its deferral. Checklist row 18 deferred to the M3 test concept with its reason. Terms: sponsor, setup documentation. Review references (G2, G4) removed.
### Start-up and operating envelope — 2026-11-12 (rev 21)

F-VLT-28 now allows the galvo scan of F-VLT-13 during start-up (the two contradicted each other on a first start; F-VLT-8 already listed the exception): ready within 60 s with a stored galvo calibration, otherwise 60 s plus 60 s per scan attempt. NF-VLT-1 gets the operating envelope from the OQ-14 proposal (release from 100 … 300 mm, ≤ 1000 mm/s, ≤ 4000 mm/s², room lighting), decided 2026-11-12; F-VLT-4/22 and NF-VLT-32 refer to it; OQ-3 and OQ-14 keep only cube size and the error budget. New §8 *Known risks*: R-1 camera mode vs. the 30 ms deadline.

### Review follow-up — 2026-11-12 (rev 22)

NF-VLT-1: the lowest release in the acceptance runs is ≈ 120 mm, because F-VLT-7 starts a run only above 100 mm; "ordinary room lighting" is defined (normal ceiling lights, no extra lamps, no direct sunlight on the cube) and recorded with each run. F-VLT-28: both scans failing ends in the safe state within the same bound; acceptance adds success on the second scan (≤ 180 s) and two failed scans (safe state ≤ 180 s, no third scan).

### Gate 1 approved — 2026-11-17 (rev 23)

The sponsor approved the requirements of rev 22 at Gate 1 (2026-11-12). The "Proposed" markers were removed from the requirement rows of §3–§5 and from F-VLT-21; wording otherwise unchanged. OQ-3/4/7/12/14 and R-1 stay open into the architecture; the change requests under §11 are not approved with Gate 1.

Architecture start (same rev): the sponsor fixed the implementation language — Python 3 on every node (ADR-VLT-023); new risk R-2 (galvo output stream and camera detection timing in Python) in §8.

### Architecture — 2026-11-17 (rev 24)

§11 filled: module tree (Python, ADR-VLT-023), slices S1–S8, module specifications, pipeline flow, interfaces, state machine, testability, scaling strategy and traceability matrix; transactions T6, T7, kill switch, arming check and galvo scan budgeted; integration tests completed. §12 consistency review: 2 MISMATCH (A-1 target expiry, A-4 schema fields), 3 DANGLING (A-3 switch-off delay, A-5 = R-1, A-6 = R-2). No requirement changed.

### Simulators — 2026-11-17 (rev 25)

On user request: simulators named by the boundary they replace. Node simulators (`CameraNodeSim`, `GalvoNodeSim`, `ControlNodeSim`, was CameraSim/GalvoSim/ControlSim) stay in `sim/` with the new shared `Scenario` and `Replay`; hardware simulators live with the node that uses them: `camera/sim_camera.py` (SimFrameSource, camera team), `galvo/sim_galvo_hw.py` (SimOutputStream, SimGpio, SimWatchdog, laser team), `common/sim_clock.py` (SimClock). LaserGuard receives its pins as objects. No requirement and no §12 verdict changed.

### Transaction review — 2026-11-17 (rev 26)

The transactions were reviewed with the sponsor against the lecture's definition ([L] p. 36–40, 48–49, 52–53, 76–78, 292–299); all changes approved, including the requirement wording. T1 is measured from the physical change of the ball's motion, p99 ≤ 45 ms (NF-VLT-18; derived from the prediction error), with free-running cameras ≥ 80 fps and mandatory constant-acceleration prediction. Transactions are now only T1, T3 (physical conditions), T6 (F-VLT-26) and T8 (kill switch, firm); target loss, local galvo faults, galvo hang, no measurable spot and camera data loss are fault reactions, camera reintegration, arming check and galvo scan are mode activities, monitoring is no transaction (NF-VLT-26, NF-VLT-29; F-VLT-10/17/34/42, NF-VLT-23/30 wording). §11.2 shows each transaction as a complete chain with WCET per stage. Design fixes: laser-off Targets act on reception; F-VLT-26/42 decided at the first fusion step after expiry, F-VLT-42 counted from the exposure of the last good measurement; kill switch reacts on the first pressed edge; ptp4l polled every 20 ms; events pushed at once, diagnostics summary every 1 s (A-7), overlay matched by exposure time (A-8). Camera phase-locking was considered and not adopted.

### Monitoring image encoding — 2026-11-17 (rev 27)

On user request: the JPEG in a MonitorMessage `image` payload is carried base64-encoded in the JSON field `jpeg_b64` (§10, MessageCodec, MonitorLink); the network budget counts the encoded size (≤ 40 kB per image, ≈ 4.8 Mbit/s). All messages between nodes stay JSON; PTP (kernel, IEEE 1588) is the only non-JSON traffic between nodes. No requirement and no §12 verdict changed.

### Message examples — 2026-11-17 (rev 28)

On user request: §11.1 states that every message between the nodes is JSON (new rows "Encoding of all node messages" and "MonitorMessage") and gives one valid JSON example per message (Observation, CameraCalibration, Target, GalvoStatus, MonitorMessage status and image). The examples include the fields of finding A-4 and a `type` field in every message. `setup_revision` aligned to the schema: full SHA-256, 64 hex digits (SetupManifest said 16). No requirement and no §12 verdict changed.

### Integration test debugging — 2026-11-17 (rev 29)

On user request, discussed with the team: new §11.7 (test bench, trace points, debugging order, timing vs functional, reproduction, integration tools with owner and slice). The monitor is the main debugging tool: a mirror stream sends every loop message and the receive stamps to the laptop, which runs plausibility checks and keeps an incident list (MonitorLink, MonitorServer, new PlausibilityChecker; ADR-VLT-024). The laptop stays optional and nothing waits for it. Saleae Logic 8 with LED blinker, photodiode and trace pins (TracePin, BenchCapture, TraceMerge); FaultInjector runs a local schedule in the test profile only. S7 moves to right after S1 (S2 and S3 depend on it). Sub-team roles are the camera, control and laser team; the older role names in §6, §11.1 and §11.6 are replaced. No requirement and no §12 verdict changed.

### Bench without LED and photodiode — 2026-11-17 (rev 30)

On user request: the LED blinker and the photodiode are removed from the debugging bench (§11.7). Wiring profiles A "chain" and B "galvo" carry laser enable, kill switch and trace pins only; the independent measurement covers the electrical part of each chain, the input stage and the physical output are taken from the nodes' timestamps and the stage budgets. 
### No LED and no photodiode — 2026-11-17 (rev 31)

On user request, all requirement wording approved: LED and photodiode removed everywhere. NF-VLT-29 now names a logic analyzer with trace pins, laser-enable line and kill-switch contact and states that only the electrical part of each chain is measured independently; acceptance texts of F-VLT-42, NF-VLT-5, NF-VLT-16, NF-VLT-18, NF-VLT-25 and NF-VLT-30 use the enable line, trace pulses and camera images instead. §11.2 check column, §11.4 measurements, S2/S3 acceptance and FrameSource (row time from libcamera) follow. The laser switch-off delay is estimated from datasheets (finding A-3 stays open); the exposure-time mapping is only checked coarsely.

### Gate 2 approved — 2026-11-19 (rev 32)

The sponsor with the team approved the architecture (consistency review, MANIFEST Phase 6). Findings: A-1, A-2, A-3 (switch-off delay estimated from datasheets, default 8 ms) and A-4 (schema fields before S1) accepted as proposed; A-5 (R-1) and A-6 (R-2) stay tracked open items, settled by the S2/S3 bench checks. OQ-3, OQ-4, OQ-7, OQ-12 and OQ-14 resolved with their proposals. ADR-VLT-016/017/018/019/020/021/022 accepted. The requirement change requests were approved and applied: F-VLT-3 (two cameras 10 mm), F-VLT-4 (8 mm p99), F-VLT-8 (no emission at boot and in *Start*), F-VLT-12 (≥ 4 markers on ≥ 2 planes, ≤ 5 s exposure settling, pose check ≥ every 1 s), F-VLT-13 and F-VLT-28 (separate start and scan-attempt budgets), F-VLT-22 (numeric limits), F-VLT-31 (250 ms per check point), F-VLT-41 (*Start* defined); new F-VLT-43 (camera acquisition), F-VLT-44 (calibration handoff), NF-VLT-35 (combined error budget). Message layouts, camera positions and the camera profile stay in §11.

### Team contracts — 2026-11-19 (rev 33)

On user request: §11.8 assigns every module to one node team and states per team what it builds, what it provides to and expects from the others, its stage budgets, deliverables and acceptance. `common/` is split by main user: `camera_model` → camera team; `galvo_model`, `trace_pin` → laser team; the rest → control team; any message change needs the review of all three teams. One PDF per team is generated from §11.8. No requirement changed.

### Monitoring messages completed — 2026-11-19 (rev 34)

On user request: the MonitorMessage of §10 listed four kinds (`status`, `image`, `run_result`, `alarm`), while the design of MonitorLink, MonitorServer and PlausibilityChecker (rev 26, rev 29) also sends events, a diagnostics summary, slot records, target records and the mirror stream, without payload layouts. §11.1 now defines every kind, who sends it, when, and its payload, with an example for each new kind; §10 gets the kind list and two envelope fields (`session_id`, `monitor_seq`); `alarm` becomes the event `alarm`; CPU and RAM move from `status` to the new `health`. Each team contract (§11.8) gets a *Monitoring* row. **Proposed — needs the review of all three teams** (contract rule for message changes). No requirement changed.

### Concept done — 2026-11-19 (rev 35)

The numeric validity limits of §11.2 still said "oldest source to target use ≤ 30 ms"; corrected to 45 ms as approved in F-VLT-22 (follows from the target expiry accepted with A-1). The sponsor accepted the concept as it is; open into synthesis: A-5, A-6 (bench checks S2/S3), the team review of the MonitorMessage kinds (before S7), the owner of `deploy/` (before S8).

### Compact setup — 2026-12-03 (v2, rev 1)

The sponsor accepted ADR-VLT-026 and rejected ADR-VLT-027. ADR-VLT-026 resolves R-1 / A-5 by design: the installation shrinks to a 400 mm cube with a 40 mm table-tennis ball, so every camera sees the whole cube in the 640 × 480 mode; one camera mode for calibration, galvo scan, arming check and tracking; timing, messages, transactions and the module tree are unchanged. Requirement texts changed: NF-VLT-1 (ball ≈ 4 cm, release 100 … 150 mm, ≤ 500 mm/s, ≤ 1500 mm/s²), NF-VLT-35 (budget 6 / 4 / 5 + 2 mm against the 20 mm ball radius, joint aiming error ≤ 18 mm p95) and the reason of NF-VLT-18 (no longer the 8 mm / 25 mm figures). F-VLT-7/12/13/31 and NF-VLT-32 keep their text; their geometry values follow §11.5. Architecture values changed: OQ-3 and OQ-14 amended, galvo scan 27 points (≈ 9 s), reference installation (§11.5), message examples, the prediction derivation note (§11.2) and R-1. ADR-VLT-027 (offline full-field intrinsics with transfer into the cropped mode; an all-zero `calibration_id` to revoke a moved camera) is rejected: calibration stays automatic at every start in the runtime mode (ADR-VLT-012/020). The revocation of a moved camera's calibration at the control node, which ADR-VLT-027 tried to settle, is now open question OQ-18. ID rule: no ID renumbered.

### Shared package findings — 2026-12-05 (v3, rev 1)

v0.3: the control team's synthesis of the shared package (slice S1 part 1, `30-synthesis.md` rev 2) found points the concept left open or stated inconsistently; the code follows the answers below, and this version writes them into the document (document first, code follows). **Message and port items are proposed — the review of all three teams is pending (§11.8 contract rule).**

1. **One port per message type.** A `StateLink` receives one message type on one UDP port; the control node binds separate ports for Observation, CameraCalibration and GalvoStatus, the galvo node one for Target. Two types on one port made each `drain(expected)` discard the other type (review finding #1 on the camera team's copy). The camera node sends CameraCalibration to the calibration port. New configuration tables `addresses` and `ports` (§10), port table in §11.1. (synthesis D-1, D-16)
2. **CameraCalibration bound to the sender's session.** The control node accepts a CameraCalibration only with the `session_id` that the same camera's Observations adopted; before the first Observation any session is accepted. Partial answer to OQ-18; the revocation of a moved camera stays open there. (D-2)
3. **Retired sessions are older.** SequenceTracker remembers each sender's last 8 sessions; a late datagram from one of them is `OLDER`, not a new session (F-VLT-23: a datagram from before a restart must not overwrite newer state). (D-14)
4. **Decode by `type`.** `MessageCodec.decode(data, expected=None)` decodes by the `type` field for the monitoring laptop, where MonitorMessages and the mirror stream share one port; the node loops keep the strict `expected` form. (D-13)
5. **Schema files (A-4).** `camera-calibration.schema.json` allows 4–50 markers with IDs 0–49 (ArUco DICT_4X4_50, F-VLT-12: ≥ 4 markers); new `target.schema.json` and `galvo-status.schema.json`. `camera-observation.schema.json` already carried the A-4 fields.
6. **Stale node after 2 s.** MonitorServer flags a node stale after 2 s, as F-VLT-40 (b) requires (§11 said 1 s).
7. **Session IDs.** Every `session_id`, MonitorMessage included, is 32 lower-case hex digits; the §11.1 examples are corrected.
8. **Configuration.** The key named `camera_pose_check_px` in §10 and `pose_check_max_error_px` in §11 is one key, `pose_check_max_error_px`. The keys left out of `setup_revision` are listed (§10). Monitor port proposal 5040, dashboard 8080.
9. **Interface additions** to the §11 signatures that the S1 tests need: `MessageCodec.decode(…, expected=None)`, `SequenceTracker` retired sessions, `ClockStatus.start()/stop()`, `Config.parse()/setup_items()`, `SetupIdentity.calibration_id()/profile_id`, `MonitorLink(…, session_id)`, `NodeHealth.sample()` fields, `RtLoop(…, trace_pin, sleep)`, `run(…, max_slots)`, `LoopStats` fields.

New open question OQ-19 (the camera team's own configuration keys). No requirement text changed; no ID renumbered.

### Camera code on the shared package — 2026-12-05 (v4, accepted)

v0.4 (accepted by the sponsor 2026-12-05; the changes below approved by the camera, control and laser teams 2026-12-05): the camera team's code moved onto the control team's shared package (`30-synthesis.md` rev 3, slice block *S1/S2/S4 camera part*). The code is ahead of the document in the points below; this version writes them in (document first, code follows).

1. **`ClockStatus.boottime()`** and **`SimClock.boottime()`**: the local `CLOCK_BOOTTIME`, the clock of libcamera's `SensorTimestamp`; FrameSource reads it next to `now()` to map a sensor timestamp to the shared clock (§11 ClockStatus, SimClock, FrameSource). Approved by the control team (owner) on 2026-12-05.
2. **`RtLoop.run_paced(wait, step, max_steps)`**: the frame-paced form of RtLoop for the camera node (the frame sets the pace, no grid, no lateness; overrun = step longer than the period). Approved by the control team on 2026-12-05. Its TracePin second mark comes after the first step of each full second, so up to one frame late: finding A-9 in §12 (NF-VLT-5 measurement on camera nodes).
3. **`camera/marker_map.py` — MarkerMap** (new module, camera team): parses and checks the marker map. SetupIdentity only hashes the file into `setup_revision` and needs no marker geometry (§11 SetupIdentity, MarkerMap).
4. **CameraNode signature**: adds `profile`, `marker_map` and `session_id`; the node main creates the session (32 hex, v3 item 7) and gives it to MonitorLink and CameraNode, because the MonitorMessage envelope needs it at construction. Observation goes to the peer `observation`, CameraCalibration to the peer `calibration` (D-1); the loop runs on `RtLoop.run_paced`; `diagnostics` are sent by MonitorLink (§11 CameraNode).
5. **OQ-19 resolved**: three camera keys in §10 — `calibration_timeout_s` (10), `calibration_max_reprojection_px` (0.5), `calibration_announce_period_ms` (500) — the values F-VLT-12 and §11 already state. The control team adds them to `Config` (owner); the camera node reads them instead of its constants (follow-up in synthesis).

The v3 port and message items (D-1, D-2, D-13, D-14, D-16, `addresses` / `ports`) and the MonitorMessage kinds and payloads of rev 34 are approved by the camera, control and laser teams 2026-12-05 (§11.8); their *proposed* markers are removed. Leftover *proposed* markers of items approved at Gate 1 (2026-11-12) are removed from §10. OQ-18 and A-9 stay open. No requirement text changed; no ID renumbered.

### Detector in front of markers — 2026-12-05 (v5, accepted)

v0.5 (accepted by the sponsor 2026-12-05): the camera-node simulation lost the ball whenever it swung in front of a marker. The Detector discarded every pixel inside the enlarged marker outlines, so the ball shrank to a crescent and failed the circularity test (found in 17 of 100 frames on camera 0). ADR-VLT-028 (chosen by the camera team on 2026-12-05, on the former `Camera_Node/` layout, and not merged with the move onto the shared package) keeps the luma threshold outside the marker regions. Inside them, a bright pixel counts only where its luma differs from a reference image of the static scene, which is taken from the newest start-up calibration frame and updated outside the found ball. Changed: the `camera/detector.py` module specification (responsibility, traces, `set_marker_regions`) and the MarkerMap responsibility line. Requirement texts, IDs, messages, configuration keys and timing unchanged. ID rule: no ID renumbered.

### Monitor part 1 — 2026-12-08 (v6, accepted)

v0.6 (accepted by the sponsor 2026-12-08): S7 is built in two parts (user decision 2026-12-08). Part 1, the monitor against the camera side, is on branch `vlt/monitor` (`30-synthesis.md` rev 7, slice blocks *S7 part 1* and *S7-1 fix*). The code is ahead of the document in the points below; this version writes them in (document first, code follows, before the merge).

1. **MonitorServer interface** (§11): `MonitorServer(config, bind_udp, bind_http, session_dir, stale_after_s)`; `feed(data, t_arrival)` and `view(t_now)` so the server is tested without sockets and real time; `shutdown()`, `close()`, `flush()`; the laptop reads the installation file with the shared keys only (no node section).
2. **Monitor input and output rules** (§11 MonitorServer): arrival times on the laptop's monotonic clock; the "monitor data incomplete" rule (which sequence numbers, 1 s after the last gap, new session is no gap); the highlighted limits of part 1; the session file format (JSON lines, no images); the dashboard is one static page fed by a server-sent event every 250 ms.
3. **PlausibilityChecker, part 1** (§11): the single-camera checks with their limits (camera input 6 ms and camera action 4 ms from §11.2 T1, clock offset, frame rate 80 fps, timestamp order, time going backwards); `Incident.t` is the node's shared-clock time.
4. **Ports settled** (§11.1, `port-map.md`): monitor UDP 5040 (port part of `monitor_host`), dashboard HTTP `127.0.0.1:8080`, local browser only. No longer proposals.
5. **SimFrameSource timing** (§11): a simulated frame reaches the node at its readout time, as on the sensor, and the exposure cadence stays one frame period (finding S7-1, fixed 2026-12-08).

The dashboard layout (tabs, top bar, part-2 areas greyed out) is a design choice of synthesis (D-22), not concept content. Requirement texts, IDs, messages, configuration keys and timing budgets unchanged; no ID renumbered. Part 2 (overlays of the fused position, chain statistics, cross-node checks, SessionRecorder, replay acceptance) follows the rest of S1 under the existing S7 slice row.

### Control node core S1 — 2026-12-09 (v7, accepted)

v0.7 (accepted by the sponsor 2026-12-09): the control node core of S1 is on branch `vlt/initial_control_node_implementation` (`30-synthesis.md` rev 8, D-27 … D-37). The code is ahead of the document in the points below; this version writes them in (document first, code follows, before the merge). **Item 1 changes a message: the review of all three teams is pending (§11.8).**

1. **OQ-18 resolved — option 1** (§8, §10, §11 PoseChecker / CameraNode / ValidityGate, §11.1): Observation carries the required bool `calibration_valid`, without a default in any encoder. Definition and setting rule in §10. ValidityGate excludes a frame with `calibration_valid` false in the same slot (reason `calibration_invalid`), so a moved camera is excluded as soon as its camera node knows it. (D-27)
2. **ControlNode** (§11): `ControlNode(config, setup, clock, links: ControlLinks, log, monitor, session_id, health=None)`, `ControlLinks(observation, calibration, galvo)`; the two camera links share one SequenceTracker (D-2). (D-31)
3. **ValidityGate** (§11): `offer(obs)`, `latest()`, `evaluate(t_slot, latest=None)`; the gate keeps only the newest Observation per camera between slots. `accept_calibration` also checks the content hash and the reprojection limit.
4. **Triangulator** (§11): `set_camera(camera_id, model)`; rule D-37 (two disagreeing cameras → no fix; three → the best-agreeing pair within `plausibility_px` wins if the third is further out; none → no fix). Known limit: with two cameras a false ball along their epipolar line is not detectable; F-VLT-27 needs three cameras.
5. **Predictor** (§11): one 3-state (p, v, a) filter per axis, equivalent to the 9-state filter with a diagonal process model; tuning constants are a synthesis choice (D-34). Its share is NF-VLT-35's 4 mm (compact setup, v2), not the former 8 mm.
6. **TargetBuilder** (§11): constructor takes `clock`; `place_time(t_slot)`; `idle(t_slot, epoch=0)`.
7. **ModeMachine, interim rule set until S4/S5** (§11, *State machine*): `Facts.ball_state`; START → READY, READY → TRACKING after ≥ 2 cameras see the ball for 2 s (no galvo scan, no arming check), degraded, ball-loss grace, kill switch → SAFE, SAFE → READY when the cause is gone (no latch). Same signature; the full machine replaces it in S4/S5. (D-32)
8. **Simulation modules** (§11, module tree): new `sim/lockstep.py` (Participant, SlotDriver, Lockstep, MemoryNetwork) and `sim/s1_world.py` (`build_world`, `CameraNodeSimDriver`, S1 scenarios); Replay signature (D-36); GalvoNodeSim is a stand-in without TargetGuard / LaserPolicy until the laser team's (D-35). CameraNodeSim unchanged; three of them on one shared clock do not work yet (camera team, D-28).
9. **Prediction acceptance in S1** (§11.2, §11.8 A-1): replay with injected detection noise σ = 0.5 px and timestamp biases; swinging p99 ≤ 4 mm gated, release window reported (D-33). New risk **R-3** (§8).

Requirement texts, IDs, configuration keys, ports and timing budgets unchanged; no ID renumbered.

### Mirror commands — 2026-12-09 (v8, accepted)

v0.8 (accepted by the sponsor 2026-12-09; the laser team's review of the Target change follows the §11.8 contract rule): the control node sends mirror commands instead of cube points. The galvo model is fitted on the control node (F-VLT-13), but no message carried it to the galvo node, so both nodes would have needed the same model, implemented twice (Python and Rust) and kept identical. With this version the model lives on the control node only; the galvo node converts a command linearly into DAC codes, interpolates and clamps it, and keeps the timing, expiry, epoch and laser rules. The unit is the one the laser team's node already uses (`SET x y`, x and y in [-1, 1] of the DAC full scale).

1. **Requirement texts** (§3): F-VLT-5 (the control node converts the aim point; the galvo node sets the commanded mirror position), F-VLT-9 (clamp to the configured mirror limits), F-VLT-13 (the model stays on the control node; scan by search, response and steering, rev 3), F-VLT-42 (search-phase exception, rev 3). Acceptance criteria essentially unchanged; F-VLT-5's 9-point test becomes a test of the chain control + galvo.
2. **Target message** (§10, §11.1): `position` / `velocity` / `acceleration` (cube, mm) → `mirror` / `mirror_rate` / `mirror_accel` (`{x, y}`, fraction of full scale, 1/s, 1/s²). Other fields unchanged. `schema_version` stays 1: no node outside our own code has ever sent or received a Target (as A-4). GalvoStatus monitor field `aim_deg` → `mirror`. The new `target.schema.json` is printed in §10 under the Target table and replaces the schema file.
3. **Modules** (§11): `common/galvo_model.py` becomes a control-team module working in commands (`command(p)` replaces `angles(p)`, `samples()` dropped); TargetBuilder converts through it; OutputStream interpolates and clamps commands without a model; TargetGuard checks the new fields; the galvo node loads no galvo calibration; SimOutputStream records commands; GalvoNodeSim applies commands.
4. **Configuration** (§10): `galvo_limits`, `galvo_mirror_spacing_mm`, the search keys `galvo_search_max_s`, `galvo_search_step`, `galvo_settle_ms`; and the keys D-40 found missing: `aiming_error_max_mm`, `aiming_error_persist_ms`, `effect_watchdog_ms` (F-VLT-26/42 "configurable"). No hand-measured galvo pose, aim or full-scale angle is needed (item 6).
5. **Team contracts** (§11.8): GalvoModel moves from the laser team to the control team; the laser team's logic becomes "mirror command → DAC (linear), clamp to `galvo_limits`" plus the unchanged Target/GalvoStatus rules (expiry, 100 ms timeout, epochs, kill switch, status ≤ 50 ms).

6. **Galvo scan by search, response and steering** (rev 3; F-VLT-13, F-VLT-42, §11 GalvoCalibration, GalvoModel): the scan starts at the last calibration's command for the cube centre, or at (0, 0) without one. If no two cameras see the spot, it searches on an outward spiral within `galvo_limits`; once the spot is located it measures the local response to small command steps (direction, sign, scale), then steers closed-loop to 3 × 3 points on the floor and the two far walls. After ≥ 6 points on ≥ 2 planes a linear initialization (DLT: the galvo as a camera in reverse) gives a first model; it is refitted after every new point, and the final non-linear fit decides acceptance. The spot stays visible while it moves, so the laser stays on through the scan. Replaces the open-loop 27-point grid; no hand-measured starting model is needed. **F-VLT-42 gets an explicit exception for the search phase** — bounded by `galvo_limits` (F-VLT-9) and `galvo_search_max_s`; the watchdog starts at the first measurable spot. Mirror spacing is a setup value from the laser team, not fitted.

Timing budgets (T1, T3, T6, T8), other requirement texts, IDs, ports and the other messages unchanged; no ID renumbered.

### Monitor part 2 — 2026-12-09 (v9, accepted)

v0.9 (accepted by the sponsor 2026-12-09): S7 part 2, the monitor against the control node and the galvo node, is on branch `vlt/monitor-part2` (`30-synthesis.md` rev 20, D-59 … D-71, slice log *S7 part 2*, slices 1–5). The code is ahead of the document in the points below; this version writes them in (document first, code follows, before the merge). **No message, port or configuration key changes:** part 2 uses the §11.1 kinds as approved in rev 34.

1. **F-VLT-38 acceptance reworded** (finding S7-2, user decision 2026-12-09). The fused position comes from all cameras, so one camera's wrong calibration moves it for every camera: with camera 1 shifted by 5 px the median offsets between drawn and detected ball were 0.40 / 1.33 / 1.29 px — the faulty camera shows the largest, but the other two do not "match". The new acceptance asks for what the overlay can show: the faulty camera has the largest offset. A leave-one-out check that names the camera was rejected as a new requirement for a debugging aid.
2. **T1 stages on the laptop** (§11.2 T1, finding S7-3). The chain statistics and the plausibility checks group the eight T1 rows into the stages the nodes' timestamps can separate: `camera_input` (row 1 after exposure, 6 ms), `camera_action` (row 2, 4 ms), `to_control` (rows 3–4, 12 ms), `control_action` (row 5, 1 ms), `to_galvo` (rows 6–7 up to t_place, **5 ms**), end to end 45 ms. `to_galvo` is 5 ms, not 4: the galvo waits until t_place = fusion step + 5 ms, so control action and `to_galvo` add up to the placement lead by design. With 4 ms every healthy update was flagged. No budget of §11.2 changes.
3. **MonitorServer** (§11): `camera_profile` argument (sensor size for the overlay scale; the laptop now reads the camera profile besides the installation file); the shared keys it reads; the limits of the control and galvo values; history of runs and events; the overlay rule (frame match before time match); the chain statistics recomputed on the laptop and saved per run and session; incident counts and the stage drill-down.
4. **New modules** (§11, module tree): `monitor/overlay.py` (FusedOverlay, `project`: pinhole + Brown–Conrady in pure Python, so the laptop stays standard-library only) and `monitor/chain.py` (LaptopChain: the control node's ChainStats fed from the mirror stream and the slot records — same code, same numbers, no new MonitorMessage kind).
5. **PlausibilityChecker cross-node checks** (§11): the rev 29 list made concrete, with their limits, the loss rule for "newest wins" (a frame superseded inside one drain is not lost), the recomputed aiming alarm and camera status, and the signatures `chain_entry`, `tick`, `reset_session`.
6. **ChainStats** (§11): stage names and budgets as item 2; `applied` returns the completed update (the laptop checks it), `start_run`, `reset_session`.
7. **S7 acceptance without hardware** (§11 *Vertical slices*): on the simulated world with real MonitorLinks — decisions identical with the laptop absent, listening, unplugged or stalled; traffic 8.9 Mbit/s with images at their 40 kB maximum; both dry runs shown. The timing on the target and the 10-min traffic run on the demo switch stay with S8. **R-2** gets the PC numbers of the control step with the monitor on.

Requirement texts other than the F-VLT-38 acceptance, IDs, messages, configuration keys, ports and timing budgets unchanged; no ID renumbered. The dashboard layout of part 2 (tabs *Chain statistics* and *Incidents*, legend, drill-down line) is a design choice of synthesis (D-67, D-70).

### Whole T1 chain in the chain statistics — 2026-12-10 (v10, accepted)

v0.10 (accepted by the sponsor 2026-12-10). The measured `end_to_end` of v9 ran from mid-exposure to the apply at the galvo node and was compared with 45 ms, although row 1's wait for the next frame (13 ms) and row 8's mirror settling (1 ms) lie outside it: an update up to 14 ms over its deadline was not counted as a miss. The 45 ms deadline stays (user decision); the measured chain is extended instead:

1. **`frame_wait`** (T1 row 1, the wait part, budget 13 ms), new first stage: the measured interval between the exposure of the used frame and the previous exposure of the same camera — the longest time a change of motion can have waited for this frame. The control node keeps only the newest frame per camera, so ChainStats remembers per camera the last frame it counted (sequence number, exposure time, session) and takes `(t_exp(n) − t_exp(m)) / (n − m)`: exact for consecutive frames, the mean when frames in between were superseded (they were captured, so the wait was one period); frames the camera dropped carry no sequence number and lengthen it. A camera's first counted frame, or the first after a new camera session or a sequence number that did not grow, has no `frame_wait` and gives no `end_to_end`.
2. **`mirror_settle`** (T1 row 8, 1 ms), new last stage: a constant taken from the stage budget; the nodes cannot see it, only the independent measurement (NF-VLT-29).
3. **`end_to_end`** = `frame_wait` + (`t_applied` − `t_exposure`) + `mirror_settle`, compared with **45 ms** (NF-VLT-18) — the stages add up to it exactly, so the shares add up to 100 %. This is what NF-VLT-18's acceptance already asks for (the input stage before the first trace pulse and the mirror settling taken from the stage budgets).
4. **PlausibilityChecker:** new per-update check `frame_wait` > 13 ms (transaction T1, node camera) — a dropped or late frame of the camera that set t_source; `deadline` stays at end to end > 45 ms.

Requirement texts, IDs, messages, configuration keys, ports and the budgets of the T1 table unchanged; no ID renumbered.

### Aiming measurement configuration — 2026-12-15 (v11, accepted)

v0.11 (accepted by the sponsor 2026-12-15). The team wants to measure how far the spot lands from the ball on the real installation, with the laser on. The first runs are expected to miss by more than 50 mm, so the T6 alarm of F-VLT-26 would latch the safe state within 600 ms of every arming, and an arming check point more than 5 mm off (F-VLT-31) would refuse arming before tracking starts. No configuration allowed a measurement run (user, 2026-12-15).

1. **New configuration *aiming measurement*** (F-VLT-41, ADR-VLT-029): key `aiming_measurement` (§10), only with `profile = test` and `dry_run = none`, read at node start like every configuration.
2. **F-VLT-26:** in this configuration a persistent aiming error (T6) is logged as the diagnostic `aiming_error_exceeded` with the error and its duration, and is not an alarm: no laser-off, no safe state, no latch. T3 (spot outside the cube) is unchanged.
3. **F-VLT-31:** in this configuration a check point more than 5 mm from its commanded position does not refuse arming; each point's offset is logged (`check_point_offset`). A point that can't be measured, the 250 ms per point, and F-VLT-42 still fail the check.
4. **NF-VLT-2:** the configuration is used only under the team's laser-safety procedure, with the responsible team role present.
5. **Display and records:** `configuration` gets the value `aiming_measurement` (§11.1 control `status`), so the dashboard (F-VLT-34), the event log (F-VLT-29) and the session recording (F-VLT-32) show it. The PlausibilityChecker does not raise `missed_alarm` (T6) in this configuration.
6. **Unchanged:** kill switch and latch, ball loss (F-VLT-11), F-VLT-42 in every laser mode, T3, every other safety fault of F-VLT-21, the galvo scan (F-VLT-13; its fit limit `galvo_fit_max_residual_mm` is already a key), the galvo node and its rules (LaserPolicy, epoch blocking): the galvo node does not know this configuration.
7. **Code drift, no concept change:** the keys `aiming_error_max_mm`, `aiming_error_persist_ms` and `effect_watchdog_ms` exist since v8 (§10), but the EffectSupervisor still uses the constants 50 mm, 500 ms and 500 ms; the module spec now names the keys, and synthesis fixes the code with this version.

New: ADR-VLT-029, key `aiming_measurement`, configuration value `aiming_measurement`, events `aiming_error_exceeded` and `check_point_offset`. Changed: F-VLT-26, F-VLT-31, F-VLT-41, NF-VLT-2 (each marked *(v11)*). No ID renumbered; messages between the nodes, ports and budgets unchanged.

## 1. Purpose

A lab demo that shows multi-camera 3D tracking. Three Raspberry Pi cameras stand at right angles around a cube; a ball swings on a string through the cube. The system computes the 3D position of the ball and steers a laser through a galvo mirror pair so that the spot stays on the ball. The cameras also see the spot, so the system measures its own aiming error. Built and operated by a team of 11 students, presented once to other students.

## 2. Ubiquitous Language & Context

Full dictionary in `CONTEXT.md`. Delta introduced by this feature:

| Term | Meaning | Used in code as |
| --- | --- | --- |
| cube | the tracking volume and its coordinate system: right-handed, in mm; origin at the floor corner marked "0" on the frame, x and y along the floor edges marked "X" and "Y", z up. All positions in requirements and tests are given in it. | `Cube`, cube coordinates in mm |
| ball | the tracked object, ≈ 4 cm diameter (table-tennis ball, ADR-VLT-026), on a ≈ 1 m string | `ball` |
| spot | the laser spot as seen by the cameras | `spot` |
| camera node / control node / galvo node | the three node types (ADR-VLT-001) | `camera`, `control`, `galvo` |
| observation | one camera's detection result for one frame: ball and spot image positions plus exposure time | `Observation` |
| ball state | fused 3D ball position (and velocity) at a time | `BallState` |
| target | the cube point the galvo node shall aim at, with its validity time and laser flag | `Target` |
| aiming error | distance in mm from the fused ball centre to the laser beam line (galvo origin → spot in 3D); unmeasurable when the spot cannot be placed in 3D (ADR-VLT-005) | `aiming_error_mm` |
| hit | a fusion slot in which, in at least one camera that sees both, the spot lies inside the ball's image disc (ADR-VLT-005) | `hit` |
| run | from release (ball displaced > 100 mm starts moving) until the amplitude falls below 50 mm; aborted when the safe state ends it (ADR-VLT-006) | `Run` |
| hit rate | time with a hit ÷ run duration; gaps count as misses (ADR-VLT-006) | `hit_rate` |
| fusion slot | one period of the fixed-rate fusion, aligned to the shared clock (ADR-VLT-009) | `FusionSlot` |
| arming epoch | counter incremented at every arming; the galvo node needs a newer one after a safety fault (ADR-VLT-007) | `arm_epoch` |
| rest position | the ball centre while the ball hangs still | `rest_position_mm` |
| amplitude | the ball's maximum horizontal distance from its rest position over the last swing | `amplitude_mm` |
| armed | the state in which the system may switch the laser on | `armed` |
| safe state | laser off; galvo node ignores targets until re-armed | `SAFE` |
| degraded | tracking with exactly two camera nodes delivering the ball | `DEGRADED` |
| camera calibration / galvo calibration | stored results of the automatic calibrations (ADR-VLT-012) | `camera_calibration`, `galvo_calibration` |
| reference data set | recorded, annotated frames of all cameras used by the automated tests (NF-VLT-21) | `reference_data` |
| monitoring laptop | observe-only sink for monitoring data (ADR-VLT-003) | `monitor` |
| kill switch | physical switch cutting the laser supply independent of software | — |
| sponsor | the product-owner role of the project: sets the goal of the demo and decided the questions marked "sponsor"; for the team its decisions are given | — |
| setup documentation | the team's record of the built setup: hardware list, wiring, laser-safety procedure and responsible role; delivered with the demo | — |

## 3. Functional Requirements

_Rev 13 (cleanup for Gate 1): requirements state what is given and observable. Where we choose how something is done, it belongs in the architecture (lecture [L] p. 287). Design detail removed from these rows is kept in §10 as input for the architecture. Every row gives a reason; every requirement with a time names its unit and a lecture source [L] (slides "Distributed Real-Time Systems" WS26, PDF page numbers). The former user-interaction requirements U-VLT-1 … 7 are functional requirements F-VLT-34 … 40 (§4). Since rev 23 no row carries a "Proposed" marker: all requirements of §3–§5 were approved at Gate 1 (2026-11-12, concept rev 22)._

| ID | Requirement | Reason · lecture basis | Acceptance (falsifiable) | Origin | Evidence |
| --- | --- | --- | --- | --- | --- |
| F-VLT-1 | Each camera node detects the ball in every captured frame and sends the control node an observation. The observation contains the ball's image position and image radius (or "not seen") and the exposure time in the shared clock. | Fusion and prediction need the time of the measurement, not the arrival time. The hit decision (F-VLT-7) needs the ball's image disc. [L] p. 111–114 (observation, update delay). | On the reference data set (NF-VLT-21): the detected ball position lies within 3 px of the annotation in ≥ 95 % of the frames with an annotated ball, and the detected image radius lies within 2 px of the annotation in ≥ 95 % of them; frames without the ball report "not seen". The 3 px / 2 px / 95 % bounds also hold when evaluated only over frames with the spot on the ball. Automated test without hardware; the same test on a camera node gives identical results. | intake d-1 · team review · DRS review 2026-11-10 · review G5 (radius) | [evidenced] / radius bound [estimated] |
| F-VLT-2 | Each camera node detects the laser spot in every captured frame and reports its image position (or "not seen") in the same observation. | The effect of the actuator must be observed, not only commanded. [L] p. 206–207 (end-to-end protocol). | On the reference data set: the detected spot lies within 3 px of the annotation in ≥ 95 % of the frames with an annotated spot; frames recorded with the laser off report "not seen" in ≥ 99 %. Automated test without hardware; identical results on a camera node. | intake d-2 · team review | [evidenced] / thresholds [estimated] |
| F-VLT-3 | The control node computes the ball's 3D position in cube coordinates for one common instant from the observations of at least two camera nodes and the camera calibration. Observations taken at different times are first brought to that instant using their exposure times. New positions are produced at a fixed period aligned to the shared clock (ADR-VLT-009). | The 3D position is a real-time image of a moving entity: only observations that refer to the same instant may be combined. [L] p. 97–98 (timestamps across nodes), 113–116 (RT image, temporal accuracy), 185 (time-triggered). | On the reference data set: for the resting positions the computed position lies within 10 mm of the hand-measured position with 3 cameras and with any 2 cameras (automated, no hardware). Over a 10-min run the start times of the position updates deviate ≤ 1 ms from the configured period grid. | intake d-3 · team review · ADR-VLT-009 · ADR-VLT-022 (Gate 2) | [evidenced] / thresholds [estimated] |
| F-VLT-4 | The control node aims at the position the ball will have when the spot is placed (compensating the loop delay), not at the last measured position. The prediction must not assume a pendulum motion (ADR-VLT-011). | At 1 m/s the ball moves ≈ 45 mm during the 45 ms of T1 (NF-VLT-18), more than its radius of 25 mm. [L] p. 114 (update delay), 116–120 (temporal accuracy). | Replay of the recorded swings of the reference data set: the predicted position for the placement time deviates ≤ 8 mm (99th percentile) from the recorded position at that time, prediction and timing together (NF-VLT-35). Replay of a synthetic straight-line and circular motion within the operating envelope (NF-VLT-1) meets the same bounds. | intake d-4 · DRS review · ADR-VLT-011 · ADR-VLT-022 (Gate 2) | [estimated] |
| F-VLT-5 | The control node converts each aim point into a mirror command using the galvo calibration. The galvo node sets each commanded mirror position at the time requested by the control node. Between two targets it keeps following the command's predicted change. It never uses a target after the target's validity has expired (ADR-VLT-009). _(v8; was: "The galvo node points the beam at each commanded cube point using the galvo calibration and places the spot at the time requested by the control node. Between two targets it keeps following the motion predicted by the control node.")_ | A correct estimate has no value without a correct and timely physical aim; an expired target is an RT image that is no longer temporally accurate. [L] p. 116 (temporal accuracy), 146–148 (permanence, action delay). | Laser aimed by the control node through the galvo node at 9 known cube points: the spot lands within 5 mm of each. Replay of a target stream with known motion: between targets the output follows the predicted command within the equivalent of 0.5 mm at the cube (converted through the galvo model); the first output of each target is applied within 1 ms of its requested time; an expired target is never applied. | intake d-5 · ADR-VLT-009 | [evidenced] / thresholds [estimated] |
| F-VLT-6 | The control node computes the aiming error for every position update: the distance in mm from the fused ball centre to the laser beam line (galvo origin → spot in 3D). The spot in 3D is the near intersection of a camera's line of sight to the spot with the ball sphere (measured ball radius) when the spot lies inside the ball's image disc, or the triangulated spot when at least two cameras see it off the ball. Otherwise the aiming error is reported as unmeasurable, never as 0 (ADR-VLT-005). | The system must measure its own result to be self-checking; the metric is fixed by ADR-VLT-005. [L] p. 206–207 (end-to-end protocol). | On the reference data set: the computed aiming error lies within 5 mm of the error derived with the same geometry from the annotations and the hand-measured or fused 3D ball position; frames with a spot seen by one camera off the ball report unmeasurable. | intake d-6 · team review · ADR-VLT-005 | [evidenced] / threshold [estimated] |
| F-VLT-7 | The control node detects runs and reports their result. **Rest position:** part of the setup, measured once by hand. Whenever the ball hangs still (speed < 20 mm/s for ≥ 3 s) within 30 mm of the stored value, the control node updates it to the measured position. Without a known rest position no run starts. **Start (release):** the ball was held still (speed < 20 mm/s for ≥ 0.5 s) more than 100 mm from rest, then starts moving towards the rest position faster than 100 mm/s. Carrying the ball outward by hand doesn't start a run. **End:** the amplitude (largest horizontal distance from rest over the last swing period, ≈ 2 s) falls below 50 mm. **Hit:** in each position update, each camera's observation with the exposure time closest to the update time is used, if it is at most one frame period away. The update is a hit if, in at least one of these observations, ball and spot are both seen and the spot lies inside the ball's image disc (ADR-VLT-005). **Score:** hit rate = time with a hit ÷ run duration. Every update weighs the same. An update without valid ball state, without target or with the laser off is a miss. A run ended by the safe state is reported as aborted (ADR-VLT-006). The result reports duration, hit time, gap time and outcome. All thresholds are configurable; the values above are the defaults. | The demo goal (NF-VLT-1) needs a repeatable, unbiased evaluation that judges the measured effect, not the target. [L] p. 111–113 (observations), 206 (end-to-end protocol). | Replay of a recorded run of the reference data set, including holding the ball before release and gaps without valid position: start and end detected within one swing period (≈ 2 s) of the annotated moments; reported hit rate equals the hand count ± 1 %; gap time equals the injected gaps. Holding the ball at 150 mm for 5 s does not start a run. Carrying the ball outward by hand at 200 mm/s, with and without pauses of 1 s, does not start a run. A stored rest position 50 mm off: no run starts, and a diagnostic is shown. | intake d-7 · ADR-VLT-005/006 · review G5 | [evidenced] / thresholds [estimated] |
| F-VLT-8 | The laser is off at start-up, during the restart of the control node or the galvo node, whenever the system is not armed and whenever no valid ball state is available. The restart of a single camera node is governed by F-VLT-11/17 (ADR-VLT-007). Exceptions: the galvo calibration scan (F-VLT-13) and the arming check (F-VLT-31) (ADR-VLT-012/013). Whenever the laser is on, F-VLT-42 applies. The laser never emits during boot or in the *Start* mode (F-VLT-41, ADR-VLT-017). | Actuation is allowed only with valid prerequisites; every node starts in a safe ground state. [L] p. 79 (ground state), 217 (safety), 52–53 (hard deadline). | Power-up, control/galvo node restarts and covering the ball: the laser-enable line on the logic analyzer shows the laser off within 100 ms in every case, and no on-pulse occurs during start-up. A camera node restart with the other two tracking: behaviour per F-VLT-11. | intake d-10 · ADR-VLT-007/017/019 | [evidenced] |
| F-VLT-9 | The galvo node clamps every mirror command to the configured mirror limits, regardless of the target it receives. The limits are part of the setup and enclose the cube's angle envelope with the installed galvo. _(v8; was: "The galvo node clamps every aim to the cube volume, regardless of the target it receives.")_ | Received values must not bypass the local actuator limits. [L] p. 247 (fault-tolerant actuators). | Targets outside the cube (incl. NaN, ±∞, far out of range): the commanded mirror positions never leave the configured limits; NaN/∞ targets switch the laser off. | intake d-11 | [evidenced] |
| F-VLT-10 | The galvo node switches the laser off when it has not received a fresh valid target for 100 ms, measured with its local clock. | Loss of the commanding node or the network must not leave the laser on (fault reaction *target loss*, hard, NF-VLT-26). [L] p. 52–53 (deadlines), 163 (monitoring the message flow). | Stop the control node or unplug its cable while tracking: laser off ≤ 100 ms + 10 ms after the last target (laser-enable line on the logic analyzer). Invalid messages do not restart the timeout. | intake d-12 | [evidenced] / value [estimated] |
| F-VLT-11 | With exactly two camera nodes delivering the ball, tracking continues in degraded mode without re-arming. A camera "delivers" when its latest observation is valid (F-VLT-22/23) and sees the ball. The control node distinguishes and reports per camera (F-VLT-34): *absent* (no valid observation within the observation-age limit), *unsynced*, *present, ball not seen* and *present, ball seen*. If fewer than two cameras see the ball while at least two are present, the laser is off, and tracking resumes without re-arming if two see it again within 1 s. Otherwise, and whenever fewer than two cameras are present, the safe state is entered (ADR-VLT-007). | One camera fault is tolerated (k = 1, NF-VLT-23); the system needs to know which nodes are active to enter degraded mode. [L] p. 60 (fault hypothesis), 243 (membership, degraded mode). | Cover one camera, then stop one camera: tracking continues in both cases, mode = degraded naming that camera, and the reported camera status differs (ball not seen vs. absent). Cover the ball for two cameras for 0.5 s: laser off ≤ 100 ms, resumes without re-arming; for 2 s: safe state, re-arming needed. Stop two cameras: safe state. | intake d-15 · DRS review · ADR-VLT-007 | [evidenced] / 1 s [estimated] |
| F-VLT-12 | Camera calibration is automatic (ADR-VLT-012). The reference is a set of markers fixed to the cube frame at positions measured once by hand; each camera sees at least 4 of them on at least 2 planes of the frame. At every start each camera node calibrates itself without operator action; exposure settling takes ≤ 5 s and is part of the calibration time. While running, a check at least every 1 s detects a camera that has moved; it is treated as absent (F-VLT-11) and named in a diagnostic. A camera that can't confirm its calibration at start stays absent. | Repeated setup tests need calibration in seconds; a moved camera would corrupt the fusion without any visible sign. [L] p. 162 (error detection), 240 (reintegration). | After an automatic calibration the F-VLT-3 acceptance passes, with a marker reprojection error ≤ 0.5 px. Calibration at start, including ≤ 5 s exposure settling, completes in ≤ 10 s per camera. Turning one camera by a few degrees during tracking: that camera is excluded within 1 s, tracking continues degraded; after a restart in the new position it calibrates itself again and F-VLT-3 passes. | intake d-25 · ADR-VLT-012 · ADR-VLT-020 (Gate 2) | [estimated] |
| F-VLT-13 | Galvo calibration is an automatic scan (ADR-VLT-012). The scan starts at the mirror command of the last calibration for the cube centre, or at the mirror centre without one; while no two cameras see the spot it searches outward within the galvo limits (F-VLT-9) for at most a configured time. Once the spot is located, the control node measures how the spot responds to small command changes and steers it closed-loop to a spread of points on the cube's floor and at least two walls; the cameras measure every spot seen by at least two of them, and a model of the galvo is fitted to the commands sent and the spots measured. No hand-measured galvo position or aim is needed. _(v8; was: "The galvo steps a grid of spots onto the cube's floor and walls, the cameras measure every spot seen by at least two of them, and a model of the galvo is fitted to the measurements.")_ The control node starts the scan by itself when no valid galvo calibration exists or the arming check fails (F-VLT-31); there is no operator trigger (ADR-VLT-013). The laser is on only during the scan. Pressing the kill switch or any safety fault (F-VLT-21) aborts the scan with the laser off. Loss of the measurable spot (F-VLT-42) fails the scan; the laser is off before any further scan. After 2 consecutive failed scans (configurable), no further scan starts until the system is restarted, and a diagnostic names the reason. Mirror commands stay within the configured galvo limits (F-VLT-9). The fitted model is kept by the control node only; the galvo node needs no model (v8). The result is stored and used until the next scan. Each scan attempt, including the laser switching off and the change to *Ready*, the next attempt or *Safe*, takes ≤ 60 s (ADR-VLT-017). | The galvo must be calibrated without manual work and without uncontrolled laser use. [L] p. 217 (safety), 254 (reaction matrix). | Start without a galvo calibration: the scan starts by itself, completes in ≤ 60 s and reports the model residual; afterwards F-VLT-5 passes. Galvo turned so that the mirror centre points off the cube's floor: the search finds the spot and the scan passes; galvo covered: the search ends after `galvo_search_max_s` with the laser off and the scan failed (v8). Pressing the kill switch mid-scan: scan aborted, previous calibration kept. Spot covered so that every scan fails: each scan fails by F-VLT-42 with the laser off before the next one; after 2 attempts no further scan, laser off, diagnostic shown. After restart the same calibration is loaded. | intake d-26 · ADR-VLT-005/012/013/019 | [estimated] / spot visibility depends on OQ-7 |
| F-VLT-14 | deferred by the sponsor (2026-11-10, OQ-8) — was: optional redundant control node with takeover ≤ 1 s. | Conflicts with re-arming after the target timeout and needs a membership protocol and a second clock reference. [L] p. 231–234 (replication), 243. | — | intake d-29 | — |
| F-VLT-15 | The galvo node drives the galvo driver's X/Y inputs within the driver's input specification, through the converter board (PCM5102A I2S DAC, given hardware, ADR-VLT-015). From power-up, after a galvo node reset and whenever its output stops, the output holds the mirrors at the centre. If the output stream is interrupted (e.g. the output buffer runs empty), the galvo node switches the laser off within 100 ms. A broken link to the converter board isn't checked separately and can't be read back: it is detected only when it produces an effect that F-VLT-26 or F-VLT-42 detects; a fault without such an effect has no guaranteed detection time (ADR-VLT-015/018). | The actuator needs a defined output in the ground state; an interrupted output must not keep the laser on at an uncontrolled aim. [L] p. 79 (ground state), 202 (I/O error handling), 206 (end-to-end protocol). | Full-range X/Y sweep measured at the driver input stays within the driver's specified range and covers the cube's angle envelope. Power-cycling the galvo node keeps the driver input at the centre value throughout boot (scope trace); unplugging the I2S clock puts the mirrors at the centre. Starving the output stream (test profile): laser off within 100 ms (laser-enable line). Unplugging the I2S data line while armed, in a scene where this produces a persistent aiming error > 50 mm or loss of the measurable spot: laser off and alarm within 600 ms from the origin stated in F-VLT-26/42, with the time of the electrical fault recorded separately. A fault without such an effect is recorded as outside the detection guarantee. (open: OQ-4) | intake d-36 · DRS review · ADR-VLT-015/018 | [evidenced] / output facts from the TI datasheet |
| F-VLT-16 | If a camera sees the spot in a frame whose exposure started later than the actual laser-off time reported by the galvo node (F-VLT-25), plus the laser switch-off delay, plus one frame period, the system raises an alarm and enters the safe state (latched, F-VLT-21). Spots in frames exposed within that action-delay window after a switch-off don't raise the alarm. | The effect is monitored, not the target; a message may be acted on only after its action delay. [L] p. 146–148 (permanence, action delay), 206 (end-to-end protocol). | Inject a spot-like light (second pointer) while disarmed: alarm shown, safe state. Switch the laser off 20 × during tracking (kill switch, covering the ball): no alarm. | intake d-38 · DRS review | [estimated] |
| F-VLT-17 | A restarted camera node rejoins the running system without restarting other nodes. | A recoverable camera outage must not stop the demo. [L] p. 79 (h-state, ground state), 240 (reintegration). Mode activity, no deadline (NF-VLT-26). | Restart one camera node during tracking: it delivers observations again after its clock is synchronized; mode returns from degraded to normal. | intake d-39 | [estimated] |
| F-VLT-18 | Every node measures its clock offset to the shared clock and reports it. The monitoring display derives the worst pairwise offset (max − min over all synchronized nodes) and flags it when it exceeds π = 1 ms (NF-VLT-24). | The precision of the global time must be measured, not assumed. [L] p. 92 (precision), 100 (synchronization condition). | Values appear on the display for all 5 nodes, updated at least once per second, together with the worst pairwise offset. The independent cross-check of NF-VLT-5 (full-second trace pulses on the logic analyzer) is still required, because these are the nodes' own estimates. | intake d-17 · DRS review | [evidenced] |
| F-VLT-19 | If the galvo set contains its own pattern player, it is disabled or bypassed so that only the galvo node drives the mirrors. (The given set lists only galvo and driver, ADR-VLT-015; on the bench no pattern board is in the chain.) | No second, uncontrolled source may drive the actuator. [L] p. 247. | With the galvo node stopped, the mirrors don't move and no pattern is projected. | §9 galvo kit | [evidenced] |
| F-VLT-20 | A node's observations or targets are used only while its clock is synchronized within 0.5 ms (π/2) of the clock reference (NF-VLT-24); until then the laser stays off. | Timestamps of unsynchronized nodes can't be compared. [L] p. 92, 97 (reasonableness), 100. | Start the system with clock synchronization disabled on one camera: its observations are ignored. Disabled on all cameras or on the galvo node: the laser stays off. Offset forced to 0.6 ms on one camera (test profile): its observations are ignored. | §9 · DRS review | [estimated] |
| F-VLT-21 | After a safety fault, the laser stays off until the control node arms again per F-VLT-35. Safety faults are: kill switch pressed (F-VLT-30), target timeout, galvo or control restart, sync loss leaving fewer than two usable cameras or on the galvo node, alarm (F-VLT-16/26, or F-VLT-42 while tracking; a converter link fault counts through its observed effect, ADR-VLT-015/018), interrupted galvo output stream (F-VLT-15), fewer than two cameras present, and ball not seen by two cameras for > 1 s. Re-arming happens only after the fault has cleared and ≥ 2 cameras have seen the ball continuously for 2 s (configurable) (ADR-VLT-007/013). The galvo node itself refuses to switch the laser on after a safety fault until it has seen a new arming, even if status reports between the nodes were lost. (ADR-VLT-013) An alarm, or 3 safety faults within 60 s (configurable), latches the safe state; the latch clears only when the kill switch is pressed and released. Loss of the measurable spot during a galvo scan or arming check is not an alarm: it fails that scan or check (F-VLT-13/31/42). | Safety-relevant shutdowns need a deliberate resume; without an arming button, the kill switch provides the deliberate act. [L] p. 217 (safety), 254 (reaction matrix). | For each listed fault: the laser stays off after the fault clears until the 2 s hold-off has passed. Suppress all galvo status reports and inject a target timeout: the galvo node still keeps the laser off for targets from before the fault. Inject an alarm (including F-VLT-42 while tracking), or 3 target timeouts within 60 s: the system stays safe after the hold-off and re-arms only after the kill switch was pressed and released. Spot loss during a scan or check: that scan or check fails, no latch. | §9 · ADR-VLT-007/013/019 | [estimated] |
| F-VLT-22 | Data used for fusion and aiming must meet explicit limits: observation age, difference of exposure times between cameras, prediction horizon and target validity. A new target based on expired observations is not fresh. Clock synchronization is checked throughout operation, including the age of the sync status. Invalid data is excluded, and the laser-off rules apply when no valid input remains. A correction of the shared clock must not extend the local target timeout (F-VLT-10). The limits are derived from the process: tolerated position error ÷ maximum ball speed of the operating envelope (NF-VLT-1). Limits (Gate 2, ADR-VLT-021): observation age at fusion ≤ 25 ms, difference of exposure times between cameras ≤ 20 ms, prediction horizon ≤ 45 ms, target age from creation to receipt ≤ 5 ms, oldest source sample to target use ≤ 45 ms, age of the sync status ≤ 100 ms. | An RT image may only be used while it is temporally accurate. [L] p. 116–120 (temporal accuracy, phase sensitivity), 146–148 (permanence). | Replay delayed observations, a stream of targets based on old frames, expired targets, lost sync and a clock step: invalid inputs never drive the laser, a healthy pair of cameras can still track, and the local target timeout is not extended by a clock change. Boundary tests use these limits. | requirements review 2026-11-06 · ADR-VLT-021 (Gate 2) | [estimated] |
| F-VLT-23 | Receivers check every message between camera, control and galvo nodes. A message with the wrong format or version, an unknown sender, or non-finite values can't update the accepted state or refresh a timeout. The same holds for duplicates, out-of-order messages and messages from before the sender's restart. Under a burst, memory stays bounded, and old messages are dropped, not processed late. | Independently developed nodes must agree on what is current; a stale message must never look fresh. [L] p. 137 (communication errors), 146 (permanence), 237 (idempotent messages). | Contract tests inject wrong versions or senders, truncated messages, NaN/∞, duplicates, reordering and a sender restart; only current valid inputs update the state. A burst beyond capacity: memory bounded, expired messages discarded per F-VLT-22. | requirements review 2026-11-06 | [estimated] |
| F-VLT-24 | Before arming, configuration and calibration are validated together. Units and coordinate convention, camera identities and image modes, finite parameters and cross-field limits must agree, and all nodes must use the same setup. Missing, corrupt or incompatible files keep the laser off and produce a specific diagnostic (local log and monitoring, F-VLT-40). Nodes don't combine data or targets from different setups. | Wrong calibration looks like a valid measurement but produces a wrong aim. [L] p. 162 (error detection), 289 (information representation, units). | Remove or corrupt a file, swap camera calibrations, change the image mode or the setup on one node, set invalid limits: arming is refused with a diagnostic; incompatible peer data is rejected. A matching validated setup passes F-VLT-3/5 after restart. | requirements review 2026-11-06 | [estimated] |
| F-VLT-25 | The control node knows the actual laser state and the reason for laser-off, as reported by the galvo node, within 50 ms of every change and at least every 50 ms. It uses the actual state, not its own command, for F-VLT-16 and hit counting. When the galvo node restarts, the control node enters the safe state, so a restarted galvo node never switches the laser on without re-arming. | The effect at the actuator is the evidence, not the target; a reintegrated galvo node must not resume an old armed state. [L] p. 206–207 (end-to-end protocol), 240 (reintegration). | Restart the galvo node while armed and tracking: laser stays off until re-armed; the display shows the galvo restart. Force each laser-off reason: reported within 50 ms. Stop the status reports: control node enters the safe state within 100 ms + 10 ms. | DRS review | [estimated] |
| F-VLT-26 | While armed, the control node monitors the effect of the actuator. If the spot is seen more than 20 mm outside the cube volume, the system switches the laser off within 100 ms without waiting (T3), raises an alarm and enters the safe state (latched, F-VLT-21). If the aiming error stays above 50 mm for 500 ms while the ball is tracked and the laser is on, counted from the exposure of the first frame above 50 mm, the system does the same within a further 100 ms (T6, ≤ 600 ms in total). A measured aiming error ≤ 50 mm ends the episode; a missing or unmeasurable error does not end it and is handled by F-VLT-42. Both values are configurable; they are set so that normal tracking (NF-VLT-1) never trips them. _(v11)_ In the configuration *aiming measurement* (F-VLT-41, ADR-VLT-029) a persistent aiming error is logged as a diagnostic with the error and its duration instead: no alarm, no laser-off, no safe state; the spot outside the cube (T3) is handled as above. | A blocked or misaimed actuator must be detected by its effect. [L] p. 206–207 (end-to-end protocol), 247 (fault-tolerant actuators). | Block one mirror mechanically (or load a calibration with an offset in a test profile) while armed: laser off and alarm within 500 ms + 100 ms of the first frame above 50 mm. Spot projected outside the cube by a second pointer: alarm and laser off within 100 ms, without a 500 ms wait. An error ≤ 50 mm before 500 ms ends the episode; frames without a measurable error do not. Three normal runs: no false trip. _(v11)_ *Aiming measurement* with an offset calibration: the T6 condition is logged as a diagnostic, the laser stays on and the mode stays *Tracking*; a spot outside the cube still gives alarm and laser off within 100 ms. | DRS checklist (safety-relevant actuator) · ADR-VLT-018 | [estimated] |
| F-VLT-27 | Before an observation is used for the ball state, the control node checks its plausibility. With three cameras, a camera whose observation disagrees with the other two by more than 10 px (reprojection, configurable) is excluded for that update and counted as not delivering. A ball state outside the cube volume is not aimed at. No pendulum motion model is used. Rejected updates count as gaps, never silently as hits. | A value failure of one camera must not move the aim; with three cameras it can be outvoted. [L] p. 230–232 (TMR, voters). | Replay with one camera reporting a false ball (synthetic offset of 30 px): that camera is excluded and the 3D error stays within F-VLT-3 limits; a ball state outside the cube is not aimed at; rejection counts are reported per run. | DRS checklist (fault hypothesis) | [estimated] |
| F-VLT-28 | The nodes can be powered and started in any order. Each node starts in a defined ground state: laser off, mirrors at centre, unarmed, no ball state, no history from a previous session. Start-up has two budgets (ADR-VLT-017). *Start* (laser off: configuration, clock synchronization, camera calibration) ends within 60 s after the software of the last node has started; when a valid galvo calibration is stored, the system is then "ready to arm" without manual sequencing. Without one, the galvo scan (F-VLT-13) follows, and "ready to arm" is reached when a scan succeeds: within 60 s plus 60 s per scan attempt (at most 2 attempts). If both attempts fail, the system ends in the safe state with the laser off and a diagnostic (F-VLT-13) within the same bound. These bounds hold for a healthy start; while the kill switch is held or a fault prevents calibration, the system stays unarmed with a diagnostic instead. During start-up the laser is on only while that scan runs (F-VLT-8). A controlled shutdown switches the laser off and centres the mirrors before the galvo node stops. | Start and restart must be defined; the ground state is the safe point for start-up and reintegration. [L] p. 79 (ground state), 186 (mode changes), 240. | Power up the five nodes in three different orders with a valid galvo calibration stored: ready to arm in every case within 60 s after the last node is up; laser off throughout (laser-enable line). Power up without a galvo calibration: the laser is on only while the scan runs (laser-enable line against log), and ready to arm within 120 s after the last node is up when the first scan succeeds. First scan forced to fail, second succeeds: ready to arm within 180 s. Both scans forced to fail: safe state, laser off and diagnostic within 180 s, no third scan. Documented shutdown: laser off before the mirrors stop being driven. | DRS checklist (reintegration) · ADR-VLT-017 (Gate 2) | [estimated] |
| F-VLT-29 | The control node and the galvo node log every mode and safety transition with the shared time and the node's local time. Logged events: arm, disarm, safe state with reason, safety latch set or cleared, kill switch, degraded with camera, alarm, sync lost or regained, arming refused with reason, galvo scan started, failed or given up, setup invalid, and run start and end with result. Camera nodes log their own diagnostics (calibration failed, moved camera) the same way. For F-VLT-42 the log also holds the watchdog origin, the expiry and the time of the laser-off request. The log contains no images, is written without blocking the loop, and its size per session is bounded. | Every detected error must leave evidence for the fault-injection campaign and for faults without the laptop. [L] p. 254 (log column of the reaction matrix), 284 (fault injection). | After a fault-injection session every injected fault appears in the log with its reason, in the right order. Log writing throttled to the SD card's worst case does not change loop timing (NF-VLT-18). | DRS review · F-VLT-40 | [estimated] |
| F-VLT-30 | Software senses the kill switch (galvo node) and reports it; a broken sense wire reads as pressed. Pressing the kill switch puts the system into the safe state within 100 ms (ADR-VLT-007). The kill switch is the operator's only physical control: pressing it disarms, and releasing it allows re-arming per F-VLT-35 (ADR-VLT-013). The supply interruption itself stays independent of software (NF-VLT-3). | The software must not stay armed across a kill-switch press, and the operator needs one deliberate physical control. [L] p. 217 (safety), 52–53 (hard deadline). | Press the kill switch during tracking: laser off immediately (hardware), display shows it within 100 ms, safe state; release: laser stays off until the control node re-arms after the 2 s hold-off. Unplug the sense wire: reported as pressed. | sponsor 2026-11-10 · ADR-VLT-007/013 | [estimated] |
| F-VLT-31 | Before every arming the galvo node projects 3 check points onto floor or walls (points hidden by the ball are replaced) and the cameras measure them. If any lies more than 5 mm from its commanded position, a point can't be measured, or F-VLT-42 expires, arming is refused with the laser off, a diagnostic names the reason, and the control node starts a galvo scan by itself (F-VLT-13) (ADR-VLT-012/013). Each check point must be measured within 250 ms, otherwise the check fails. The check takes ≤ 1 s with the laser on inside the cube and runs without an operator. _(v11)_ In the configuration *aiming measurement* (F-VLT-41, ADR-VLT-029) a point more than 5 mm off does not refuse arming; the offset of every check point is logged. A point that can't be measured, the 250 ms per point and F-VLT-42 still fail the check. | A moved galvo would aim wrongly at the ball; the error must be detected before the laser is used. [L] p. 162 (error detection), 206. | Shift the galvo mounting slightly (or load a calibration with an offset): arming refused with the diagnostic, a scan starts by itself, afterwards the check passes and the system arms. Hide a check point so that it can't be measured: the check fails, the system does not arm. Correct calibration: arming succeeds and the check takes ≤ 1 s (laser-enable line, log). _(v11)_ *Aiming measurement* with the galvo shifted: arming succeeds, each point's offset is logged; a hidden point still fails the check. | sponsor 2026-11-10 · ADR-VLT-012/013/019 · ADR-VLT-020 (Gate 2) | [estimated] |
| F-VLT-32 | On request in the configuration, the control node records a session: every observation, target, galvo status report, mode event and timestamp the loop uses, no images. Recording never blocks the loop and its size per session is bounded. A recorded session can be fed into the hardware-free replay (NF-VLT-22) and yields the same decisions. | Faults seen on the real setup must be reproducible offline, without the probe effect of extra instrumentation. [L] p. 281 (cluster simulation), 282 (probe effect). | Record a 10-min session and replay it offline: mode changes, validity decisions and run results identical; NF-VLT-18 unchanged with recording on; recording stops at its size limit without affecting the loop. | sponsor 2026-11-10 | [estimated] |
| F-VLT-33 | Two dry-run modes are set in the configuration. In *laser disabled*, the whole loop runs and the mirrors move, but the laser stays off. In *galvo disabled*, only tracking and monitoring run, with no galvo output. The display shows the active mode. | The loop must be testable during integration without laser risk. [L] p. 267–269 (design for testability, test doubles). | In each mode a full run produces tracking and monitoring data; the laser-enable line stays low; in *galvo disabled* the galvo output stays at centre. | sponsor 2026-11-10 | [estimated] |
| F-VLT-34 | (was U-VLT-1) The monitoring laptop shows live: mode (F-VLT-41), current aiming error, hit rate of the current and last run, camera status per node (F-VLT-11), galvo status and laser-off reason (F-VLT-25), clock offset per node and worst pairwise offset (F-VLT-18), and the camera images with the detected ball and spot marked. | The operator's only status display (F-VLT-40). Monitoring is soft real-time and not a transaction (NF-VLT-26). [L] p. 52 (soft deadline), 128 (composability). | During a run every listed value is visible and updates at least once per second; images at ≥ 1 per second per camera. | intake d-18 | [evidenced] |
| F-VLT-35 | (was U-VLT-2) Arming and disarming are decided by the control node software (ADR-VLT-013). The only physical operator control is the kill switch (NF-VLT-3, F-VLT-30); there is no arming button. The control node arms when all of these hold: the kill switch is released, no safety fault is active or latched (F-VLT-21), the setup is valid (F-VLT-24), ≥ 2 cameras have seen the ball continuously for 2 s, and the arming check passes (F-VLT-31). The same rule applies at start and after a safety fault. The system disarms on every safety fault and when the kill switch is pressed. No network command or other control path arms, disarms or starts a calibration. | One defined, local control path; the laser comes on only with all prerequisites met. [L] p. 186 (mode changes), 217 (safety). | After start and after every safety fault: the laser switches on only after ≥ 2 cameras have seen the ball for 2 s and the arming check has passed; with the kill switch pressed or the setup invalid it never arms. Pressing the kill switch disarms. No network command arms or disarms (NF-VLT-10); the setup has no physical operator input other than the kill switch (inspection). | intake d-24 · ADR-VLT-013 | [evidenced] |
| F-VLT-36 | (was U-VLT-3) dropped by the sponsor at the PM review (2026-11-02) — was: "recalibration recommended" hint on a systematic aiming error. | Replaced by the arming check, which starts a galvo scan by itself (F-VLT-31). | — | intake d-27 | — |
| F-VLT-37 | (was U-VLT-4) A system health overview on the monitoring laptop shows per node: status, software version, setup identity, clock state (synchronized, offset, clock stepped or stopped since start), CPU and RAM, message rates in and out, dropped and rejected messages, and the latency per stage of the tracking chain (median and 99th percentile over the last second; full statistics in F-VLT-39). Every value that has a limit in these requirements is shown with that limit and highlighted when outside. Highlighted too: different versions or setups between nodes, and a clock that stops, jumps or runs at a different rate than the others. | Integration faults must point to the node and stage that cause them. [L] p. 163 (monitoring the message flow), 266 (monitor the budget in operation). | Inject one fault each — unsynced camera, clock step on one node, frozen node process, overloaded camera node, wrong software version, delayed messages: within 2 s the highlighted value names the faulty node and stage. All values update at least once per second; NF-VLT-6/8 still hold. | sponsor 2026-11-10 | [estimated] |
| F-VLT-38 | (was U-VLT-5) The fused 3D ball position, the predicted aim point and the measured spot are drawn into every camera image on the monitoring laptop, next to that camera's own detection. | A wrong calibration becomes visible at a glance. [L] p. 162 (error detection). | Shift one camera's calibration by 5 px: its image shows the largest offset between drawn and detected ball of all cameras, visibly off (median > 1 px; v9 — the others move too, because the fused position uses every camera); with a correct setup drawn and detected positions agree within the F-VLT-3 tolerance. | sponsor 2026-11-10 | [estimated] |
| F-VLT-39 | (was U-VLT-6) Chain delay statistics. For every position update the delay of each stage of the tracking chain is traced: capture and readout, detection, camera → control transmission, waiting for the position update, fusion and prediction, control → galvo transmission, waiting until placement, galvo output. Stages that run per camera are traced per camera. Mirror settling, which the nodes can't see, comes from the independent measurement (NF-VLT-29). For each stage and end to end, the monitoring laptop shows count, minimum, maximum, mean, standard deviation (jitter), median, 95th and 99th percentile. Three windows: last second, current run, whole session (resettable on the laptop). It also shows each stage's share of the end-to-end delay and a histogram with the 45 ms limit (NF-VLT-18) and each stage budget marked. Deadline misses and discarded targets are counted. At the end of each run and session the statistics are saved on the laptop as a file (numbers only) for the test report. | The deadline is met only if every stage stays in its budget; maxima and their distribution must be visible. [L] p. 39–40 (budget per stage), 68 (action duration statistics), 266 (testing the temporal domain). | 10-min run: statistics for all stages and windows shown and saved; the sum of stage means equals the end-to-end mean within 1 ms; adding a 5 ms delay in one stage (test profile) shows in that stage's statistics and share within 2 s, not in the others; values agree with the logged per-stage timestamps of NF-VLT-18. | sponsor 2026-11-10 | [estimated] |
| F-VLT-40 | (was U-VLT-7) Operating the demo requires the monitoring laptop: it is the operator's only status display, and no node has a local indicator (sponsor decision 2026-11-10). Without the laptop the system still tracks and stays safe (NF-VLT-7), but the operator sees only the laser. Therefore: (a) within 2 s of connecting or reconnecting, the laptop shows the current state of every node. That covers mode, armed or safe, an active safety latch with its cause, the kill switch, and the reason the system is not armed. It also shows the diagnostics and alarms since the node started, not only events after the connection. (b) A node from which no monitoring data has arrived for 2 s is shown as stale, and its last values are marked as not current. (c) Every diagnostic and alarm shown on the laptop is also written to the local log (F-VLT-29). | The only display must never show an old state as current. [L] p. 52 (soft deadline), 163 (monitoring the message flow). | Start without the laptop, inject an alarm and an invalid setup on one camera, then connect the laptop: within 2 s it shows the latch with its cause, the setup error naming the camera, and why the system is not armed. Stop one node's monitoring sender: shown as stale within 2 s. After a session without the laptop every injected fault is in the log. | sponsor 2026-11-10 (G2) | [estimated] |
| F-VLT-41 | The system has these operating modes, shown on the display (F-VLT-34) and logged (F-VLT-29). **Start** (ground state, laser off: configuration, calibrating cameras, synchronizing clocks; leads to *Ready* when a valid galvo calibration is stored, otherwise to *Calibrating galvo*). **Calibrating galvo** (F-VLT-13). **Ready** (not armed, all prerequisites met except the ball). **Arming check** (F-VLT-31). **Tracking**, normal or degraded (F-VLT-11). **Safe**, latched or not (F-VLT-21). The configurations are: normal, dry run *laser disabled*, dry run *galvo disabled* (F-VLT-33), _(v11)_ *aiming measurement* (test profile only, F-VLT-26/31, ADR-VLT-029), with or without session recording (F-VLT-32). Changes towards laser off take effect within the deadlines of NF-VLT-26. The laser can come on only through *arming check* → *tracking*, or in *calibrating galvo*. A configuration takes effect only at a node start. No other mode or transition exists. | Modes and mode changes must be listed so that every transition is tested; switching configuration at runtime is unsafe. [L] p. 186 (mode changes take effect at the ground state), 287 (modes of operation and configurations). | In the fault-injection campaign (NF-VLT-23) and three normal runs, the logged mode sequence contains only the listed transitions; the laser is never on in a mode other than *arming check*, *tracking* or *calibrating galvo* (laser-enable line against log); changing the configuration of a running node has no effect until restart. | lecture checklist p. 287 (modes, mode changes) · ADR-VLT-017 (Gate 2) | [estimated] |
| F-VLT-42 | Whenever the laser is on (galvo scan, arming check, tracking), the control node checks that the spot is measurable. From the first laser-on placement, a measurable spot must be seen within 500 ms and then at least every 500 ms while the laser stays on. While tracking, "measurable" means a valid aiming error (F-VLT-6); during a scan or check it means a spot located in 3D by at least two cameras, without a ball. A missing spot, a spot off the ball seen by one camera only, and stale or rejected observations do not count. The interval is measured on a local monotonic clock; clock corrections, new targets and mode changes with the laser on don't restart it. When it expires the laser is off within 100 ms (fault reaction *no measurable spot*, ≤ 600 ms in total), and a later measurement can't cancel this. Tracking: alarm and safe state (latched, F-VLT-21). Galvo scan: the scan fails (F-VLT-13). Arming check: the check fails (F-VLT-31). A faster shutdown (ball lost, sync loss, kill switch, output stop) always wins. The value 500 ms is configurable for test profiles only (ADR-VLT-018/019). **Exception (v8):** during the search phase of the galvo scan (F-VLT-13), before the spot has been located for the first time, the spot may be unmeasurable for at most `galvo_search_max_s`; the mirror commands stay within the galvo limits (F-VLT-9), so the beam stays aimed at the cube. The 500 ms interval starts at the first measurable spot; if none is found in time, the laser is off within 100 ms and the scan fails. The exception applies once per scan attempt, never in the arming check or in tracking. | The laser must not stay on when its effect can't be measured: F-VLT-26 only reacts to a measured error, so a spot that can't be measured had no time limit. [L] p. 206–207 (end-to-end protocol, effect monitoring), 254 (reaction matrix). | Replay and fault tests: no spot from the first emission, spot lost later, spot off the ball seen by one camera, stale or duplicate observations, a clock step and a target change during the interval, a valid measurement just before and just after expiry. Search phase (v8): with the spot covered, the laser is off ≤ `galvo_search_max_s` + 100 ms after the first laser-on placement; after the first measurable spot, covering it gives the normal ≤ 600 ms. In each case the laser is off ≤ 600 ms after the stated origin (laser-enable line on the logic analyzer, NF-VLT-29), with the outcome of the current mode; invalid data never extends the interval. No alarm while the laser is actually off. | review 2026-11-11 · ADR-VLT-019 | [estimated] / feasibility depends on the camera (OQ-1) |
| F-VLT-43 | **Camera acquisition.** Each camera node captures at least 80 frames/s and sends one observation per captured frame, including "not seen" (F-VLT-1). It always works on the newest frame; old frames are never queued behind it. The exposure time in each observation is accurate to ≤ 0.5 ms in the shared clock and comes from the sensor, not from the arrival time. Exposure, gain and white balance are set during the calibration at start (F-VLT-12) and stay fixed until restart. All of this holds under ordinary room lighting (NF-VLT-1) without extra lamps. | T1 (NF-VLT-18) and the validity limits (F-VLT-22) assume a frame period ≤ 12.5 ms and a correct measurement time; settings that change during a run would change detection between runs. [L] p. 111–114 (observation, update delay), 116–120 (temporal accuracy). | 10-min loaded run (NF-VLT-27) on each camera node: ≥ 80 observations/s; every frame accounted for by sequence number, "not seen" included; no observation older than one frame period when sent; exposure-time mapping error ≤ 0.5 ms, checked coarsely from the triangulation residual of the swinging ball (no optical stimulus, NF-VLT-29); exposure, gain and white balance unchanged in the log after calibration. | change request ADR-VLT-020 (Gate 2, 2026-11-19) | [estimated] |
| F-VLT-44 | **Calibration handoff.** Each camera node regularly reports its current calibration to the control node. The control node uses a camera's observations only after it has validated that camera's calibration; observations with an unknown or outdated calibration are discarded, never kept for later use. A restarted camera rejoins this way while the other two keep tracking (F-VLT-11, F-VLT-17). | Observations are meaningful only with the calibration they were measured with; a backlog of frames from an unknown calibration would be used late or wrongly. [L] p. 146 (permanence), 240 (reintegration). | Contract and node tests: observations with an unknown calibration, after a camera restart and after a changed setup are discarded until the matching calibration is validated. On the real setup, a camera restart during tracking: the other two keep tracking (degraded); the restarted camera's observations are used again only after its calibration is validated. | change request ADR-VLT-020 (Gate 2, 2026-11-19) | [estimated] |

## 4. User Interaction Requirements

Merged into §3 at rev 13 so that the report uses only F- and NF- IDs: U-VLT-1 → F-VLT-34, U-VLT-2 → F-VLT-35, U-VLT-3 → F-VLT-36 (dropped), U-VLT-4 → F-VLT-37, U-VLT-5 → F-VLT-38, U-VLT-6 → F-VLT-39, U-VLT-7 → F-VLT-40. Earlier history entries in §0 keep the old IDs.

## 5. Non-Functional Requirements

| ID | Requirement | Reason · lecture basis | Acceptance / measure | Origin | Evidence |
| --- | --- | --- | --- | --- | --- |
| NF-VLT-1 | Acceptance of the demo: in a run (F-VLT-7), the hit rate from release until the amplitude is below 50 mm is at least 80 %. This holds with all three cameras and with each of the three two-camera pairs (degraded mode; sponsor, OQ-14). **Operating envelope** (OQ-14, decided 2026-11-12): the ball (≈ 4 cm table-tennis ball on a ≈ 1 m string; compact setup, ADR-VLT-026, sponsor 2026-12-03) is released by hand from a horizontal deflection of 100 … 150 mm from its rest position; ball speed up to 500 mm/s and acceleration up to 1500 mm/s²; ordinary room lighting: the room's normal ceiling lights, no extra lamps and no direct sunlight on the cube. | The demo's purpose, stated as a measurable goal. [L] p. 20 (falsifiable acceptance). | System-reported hit rate ≥ 80 % in 3 of 3 consecutive runs with three cameras and in 3 of 3 consecutive runs for each camera pair (third camera stopped); each set of three runs is released from ≈ 110 mm, ≈ 130 mm and ≈ 150 mm (measured by the system at release; F-VLT-7 starts a run only above 100 mm); an aborted run counts as failed; the lighting (lights on, no extra lamps, no direct sunlight on the cube) is recorded with each run. | intake d-8 · sponsor (OQ-14) · ADR-VLT-006 · ADR-VLT-026 (sponsor, 2026-12-03) | [evidenced] |
| NF-VLT-2 | Laser safety (IEC 60825-1): the laser is visible and at most Class 2 (≤ 1 mW). The student team is responsible for laser safety in the lab (OQ-6). Before the first laser-on test it records a laser-safety procedure that also covers laser-on without an operator action (arming check, galvo scan, ADR-VLT-013). _(v11)_ The configuration *aiming measurement* (F-VLT-41, ADR-VLT-029) is used only under this procedure, with the responsible team role present. | Safety requirement of a lab demo with a laser. [L] p. 217 (safety). | Given laser: Laserfuchs LFD650-1-12, 650 nm, 1 mW, Class 2 per manufacturer (ADR-VLT-015). The label on the delivered module shows Class 2 or lower; recorded in the setup documentation together with the team's laser-safety procedure and the responsible team role; _(v11)_ the procedure names the configuration *aiming measurement* and its conditions. | intake d-9 · sponsor (OQ-6) | [evidenced] |
| NF-VLT-3 | A physical kill switch cuts the laser supply independent of all software. | When every electronic layer fails, a path that needs no computer remains. [L] p. 248. | Kill switch pressed during tracking: laser off immediately, with all nodes still running. | intake d-13 | [evidenced] |
| NF-VLT-4 | dropped by the sponsor at the PM review (2026-11-02) — was: external hardware watchdog; replaced by NF-VLT-30. | See NF-VLT-30. | — | intake d-14 | — |
| NF-VLT-5 | All nodes share one clock synchronized over Ethernet (software clock synchronization, ADR-VLT-002) with an offset ≤ 1 ms between any two nodes; every observation carries its exposure time in that clock. | Observations from different cameras must refer to comparable physical times. [L] p. 82 (why clock synchronization), 92 (precision π). | The worst pairwise offset per F-VLT-18 stays ≤ 1 ms during a 10-min run (each node ≤ 0.5 ms to the clock reference). Cross-check: the full-second trace pulses of all nodes, recorded by the logic analyzer, lie within 1 ms of each other. | intake d-16 | [evidenced] |
| NF-VLT-6 | Sending monitoring data never blocks the tracking loop; under back-pressure monitoring data is dropped, not queued. | Monitoring must not change the timing of the loop. [L] p. 128 (composability), 161 (non-blocking write). | Monitoring server paused (SIGSTOP) during a run: loop timing (NF-VLT-18) unchanged, node memory does not grow. | intake d-19 | [evidenced] |
| NF-VLT-7 | Tracking and safety behave identically with and without the monitoring laptop connected. | Safety must not depend on an observer. [L] p. 128 (composability). | NF-VLT-1 and F-VLT-8 … F-VLT-11 pass with the laptop absent. | intake d-20 | [evidenced] |
| NF-VLT-8 | Monitoring traffic of all nodes together stays ≤ 20 Mbit/s; camera images are sent at ≤ 5 per second, ≤ 320 × 240 px. | Monitoring shares the network with the loop and clock synchronization. [L] p. 60 (load hypothesis), 138 (thrashing). | Switch port counters or capture over a 10-min run: total monitoring traffic ≤ 20 Mbit/s. | intake d-21 | [estimated], confirmed by sponsor |
| NF-VLT-9 | Loop timing (NF-VLT-18) and the demo acceptance (NF-VLT-1) are verified both with monitoring on (at its maximum rate) and off. | Instrumentation can change what it measures. [L] p. 128, 282 (probe effect). | Both measurements recorded in the test report. | intake d-22 | [evidenced] |
| NF-VLT-10 | No network message controls the running loop. The loop processes on every node have no command interface, and nothing over the network arms, disarms, starts a calibration or changes running behaviour. The monitoring software is observe-only (ADR-VLT-003). Separately, admin access is allowed (ADR-VLT-014): authenticated SSH, key only with no password login, from devices on the demo network (NF-VLT-28). It covers installing and updating software, starting, stopping and restarting node software, reboot and shutdown, editing configuration and calibration files, and fetching logs, recordings and statistics. Configuration and calibration changes take effect only when the node software restarts, and that restart follows the existing rules (F-VLT-8/17/21). | Security: only the defined local path controls the laser; the team still needs to administer five headless nodes. [L] p. 218 (security). | Port scan of every node: listening ports only for SSH, clock synchronization and the loop's own messages, which accept only loop messages from their expected senders (F-VLT-23). SSH with a password is refused. Editing the configuration of a running node: behaviour unchanged until restart. Restarting the galvo software over SSH while armed: safe state, re-arming per F-VLT-35. | intake d-23 · ADR-VLT-003/014 | [evidenced] |
| NF-VLT-11 | Camera images are shown live only and are not stored by default (GDPR). | Personal data may appear in camera images. | After a run, no image files on any node or on the laptop unless storage was explicitly enabled in the configuration. Exception: the reference data set (NF-VLT-21). | intake d-28 | [evidenced] |
| NF-VLT-12 | The system runs continuously for 10 minutes (several runs) without a restart. | A presentation consists of several runs in one session. [L] p. 266 (high-water mark over long runs). | 10-min soak: no node restart, no memory growth > 10 %, NF-VLT-1 still met in the last run. | intake d-30, sponsor | [evidenced] |
| NF-VLT-13 | Every node can be set up reproducibly from the repository by a script. Code is version-controlled and reviewed before merge, and every node's code has automated tests. | Project standard: versioning, frozen tools. [L] p. 289. | A fresh SD card set up only with the documented script runs the node; the test suite runs with one target. | intake d-31 | [evidenced] |
| NF-VLT-14 | The source code has one module per node type (camera, control, galvo) and one for the monitoring server. | Project standard: well-structured project documents and sources. [L] p. 289. | Inspection of the source tree. | intake d-32, ADR-VLT-001 | [evidenced] |
| NF-VLT-15 | All nodes are Raspberry Pi 3 on one wired Ethernet switch (given hardware). | Given structure of the components. [L] p. 287 (given items are requirements). | Setup documentation lists the hardware; all tests run on it. | intake d-33, ADR-VLT-001 | [evidenced] |
| NF-VLT-16 | The galvo node switches the laser on and off in software by switching the laser's supply (the given module has no TTL input, ADR-VLT-015). The laser housing is at supply potential, so the laser is mounted electrically insulated. | The software laser-off rules need an actuator; a live housing must not short or energize the frame. [L] p. 247, 217 (safety). | Galvo node toggles the laser 10 × per second for 10 s; the logic analyzer on the enable line and the camera images confirm every transition. Insulation check: no continuity between the laser housing and the mounting frame. | intake d-34 · ADR-VLT-015 | [evidenced] |
| NF-VLT-17 | Laser colour, ball colour and background are chosen so that every camera can tell the spot apart on the ball and the ball against the background. | Observation quality bounds all later accuracy. [L] p. 111–112 (observations). | Proven by F-VLT-1 and F-VLT-2 passing on the reference data set, evaluated per camera. (laser fixed: red, ADR-VLT-015; matte white ball, matte grey background: OQ-7, ADR-VLT-016) | intake d-35 · team review | [evidenced] / threshold [estimated] |
| NF-VLT-18 | End-to-end tracking transaction T1 (firm, ADR-VLT-008): from the physical change of the ball's motion to the spot being placed at the corresponding aim, p99 ≤ 45 ms. The chain is: input (waiting for the next camera frame, exposure and readout), action on the camera node (detection), transmission to the control node, reception (waiting for the fusion step), action on the control node (fusion and prediction), transmission to the galvo node, reception (waiting until the placement time) and output (galvo output and mirror settling). Because the origin is the physical change, the camera's sampling interval and frame-rate jitter belong to the chain. The stage budgets are chosen in the architecture ([L] p. 287) and must sum to ≤ 45 ms. A target whose validity has expired on arrival is discarded and counts as a miss. | Every distributed transaction needs an end-to-end deadline, measured from the stimulus, with a budget per stage. The value comes from the process: with the prediction of F-VLT-4 the aiming error added over a 45 ms horizon stays within the prediction-and-timing share of NF-VLT-35 in the operating envelope (§11.2), inside the 20 mm ball radius. [L] p. 36–40 (transaction, budget), 52–53 (deadline from the stimulus, firm), 292–299 (stages). | Per-stage timestamps logged over a 10-min run plus the independent measurement of NF-VLT-29 for the electrical part of the chain; the input stage before the first trace pulse and the mirror settling are taken from the stage budgets: 99th percentile of the end-to-end time ≤ 45 ms; maximum and count of discarded targets reported; each stage within its budget. | intake d-37, sponsor · ADR-VLT-008 · transaction review 2026-11-17 | [evidenced] |
| NF-VLT-19 | Each node stays within ≤ 75 % average CPU and ≤ 50 % RAM on the Pi 3 during a run. | Resource requirements with headroom for peak load. [L] p. 55 (resource adequacy), 288 (resources). | Resource log during a 10-min run. | intake d-40 | [estimated], confirmed by sponsor |
| NF-VLT-20 | Clock precision (NF-VLT-5) holds with monitoring traffic at its maximum (NF-VLT-8). | Network load adds latency jitter to clock synchronization. [L] p. 105 (latency jitter). | Clock offsets ≤ 1 ms during a 10-min run with monitoring at maximum rate. | §9 (shared switch) | [estimated] |
| NF-VLT-21 | A reference data set is recorded once with the final setup. It contains time-synchronized frames of all three cameras covering: a resting ball at ≥ 10 positions spread over the cube, swinging runs (release until amplitude < 50 mm), the spot on and off the ball, laser off, frames without the ball, and the ball being carried outward by hand (F-VLT-7). Every frame is annotated with the image positions of ball (centre and radius) and spot, in the same pixel coordinates as the detection (origin top-left, v downward). For the resting positions the 3D ball position is measured by hand. The set and its annotations are stored in the repository and are the input of the automated detection, triangulation, aiming-error, prediction and run tests. It is an explicit exception to NF-VLT-11, on condition that no people appear in the frames. After a significant setup change (camera, background, ball, laser or lighting) it is recorded again. | Detection and evaluation must be testable repeatably without hardware. [L] p. 264–266 (unit tests), 283 (test selection). | The data set exists in the repository with an annotation file that passes a schema check, covers every listed case for all three cameras, and contains no people (reviewed). | team review | [evidenced] |
| NF-VLT-22 | The shared processing and decision logic can be tested without cameras, Pis or galvo hardware. Tests replay the reference data set and synthetic message and time events through the same logic used on the nodes, with a simulated clock and captured actuator output. Replay includes two-camera combinations, loss, delay and reordering, node restart and sync loss. It adds no live target path to the monitoring laptop. | Integration faults must be found before the real setup is available. [L] p. 269 (test doubles), 281 (cluster simulation). | One documented target runs the replay suite without hardware. The same input and event schedule always gives the same validity decisions, state transitions and run result; numeric outputs meet the existing tolerances. Fault cases check F-VLT-22 … 24. Physical timing and aiming acceptance still require the real setup. | requirements review 2026-11-06 | [estimated] |
| NF-VLT-23 | **Fault hypothesis.** Fault-containment regions: each of the five nodes, the Ethernet switch, converter board + galvo driver, the laser module. **Tolerated (k = 1, 2-of-3):** crash, omission or timing failure of one camera node, including its restart (F-VLT-11/17), and a detectable value failure of one camera while three deliver (F-VLT-27). **Detected and turned into the safe state (fail-safe):** crash or omission of the control node or the switch (F-VLT-10), loss of the clock reference or sync loss (F-VLT-20/22), galvo node restart (F-VLT-25), interrupted galvo output stream (F-VLT-15), converter link fault that produces an observable effect (spot outside the cube: T3; persistent aiming error: T6; no measurable spot: fault reaction of F-VLT-42; F-VLT-26/42, ADR-VLT-015/018), a second camera fault, actuator misbehaviour (F-VLT-16/26/42), galvo node software hang (NF-VLT-30, within 1 s). **Not covered — residual risk, kill switch only (NF-VLT-3):** a hang shorter than 1 s (laser frozen at its last clamped aim), undetected consistent value failures of two cameras, a laser stuck on in hardware, a converter link fault without an observable effect. **Fault frequency:** at most one fault at a time; a second fault no earlier than 10 s after recovery from the first. | Guarantees hold only for faults the hypothesis covers. [L] p. 60 (fault hypothesis), 229 (node as unit of failure), 234 (fail-silent), 284 (fault injection beyond the hypothesis). | Fault-injection campaign on the real setup per NF-VLT-34, plus at least two faults beyond the hypothesis (two cameras at once; camera fault during control restart): each tolerated fault keeps tracking, each detected fault ends in laser off within its deadline (NF-VLT-26), each beyond-hypothesis case ends in laser off or is recorded as residual. Converter faults are injected both with and without an observable effect; the latter are recorded as outside the detection guarantee. Results logged per F-VLT-29. | DRS checklist (fault hypothesis) · ADR-VLT-018 | [estimated] / inter-fault time [estimated] |
| NF-VLT-24 | **Global time base.** The precision π ≤ 1 ms of NF-VLT-5 means that every node within π/2 = 0.5 ms of the clock reference. The global granularity g for comparisons between nodes is fixed with g > π (reasonableness condition). Timestamps keep ns resolution, but the order or duration of events on different nodes is only claimed beyond ±2g. The fusion error budget (OQ-14) includes the timestamp uncertainty × maximum ball speed. Corrections of the shared clock never lengthen or shorten local timeouts (F-VLT-10, F-VLT-22). No other time service adjusts the node clocks. | Timestamps from different nodes are only comparable within the limits of time measurement. [L] p. 92 (precision), 97 (reasonableness g > π), 98 (±2g), 106 (clock correction). | Configuration check on every node: only the shared clock synchronization adjusts the clock. Stop the clock reference during tracking: nodes flag unsynced within the sync-status age (OQ-12) and the laser goes off. Step the shared clock by 50 ms on the galvo node: the target timeout still fires at 100 ms ± 10 ms. The value of g is recorded once OQ-1/OQ-12 fix the camera timestamp source. | DRS checklist (global time base) · ADR-VLT-002 | [estimated] |
| NF-VLT-25 | **Fail-safe laser enable.** The laser emits only while the galvo node actively drives its enable signal. An unpowered, booting, rebooting or crashed galvo node, a broken enable wire or a floating input all leave the laser off, by hardware design. | The ground state of the actuator must be safe without software. [L] p. 79 (ground state), 217 (safety). | With the laser supply on and the kill switch closed: power the galvo node off, reboot it, kill the galvo process, unplug the enable wire — the enable line on the logic analyzer stays low and no spot is seen in any camera image, in every case, including during the whole boot. | DRS review | [estimated] |
| NF-VLT-26 | **Real-time transactions, fault reactions and deadline classes** (sponsor, ADR-VLT-008). A transaction is a causal chain from a physical stimulus through input, action, transmission, reception and output to a physical effect; its deadline runs from the stimulus. The transactions are: **T1 tracking** (change of the ball's motion → spot placed), *firm*, deadline and expired targets per NF-VLT-18. **T3 unsafe-condition shutdown** (spot > 20 mm outside the cube, F-VLT-26; ball seen by fewer than two cameras, F-VLT-11; spot seen while the laser is off, F-VLT-16 → laser off, or alarm and safe state when the laser is already off), *hard* at 100 ms from the physical event, with no 500 ms qualification. **T6 effect supervision** (aiming error > 50 mm persisting 500 ms, F-VLT-26 → laser off), *hard* at 600 ms from the physical misaim. **T8 kill switch** (press → safe state at the control node, F-VLT-30), *firm* at 100 ms; the laser itself is cut by hardware (NF-VLT-3). The following are **fault reactions** on detected faults, each with its origin and deadline: **target loss** (last fresh valid target → laser off, *hard*, 100 ms + 10 ms, F-VLT-10); **local galvo faults** (output stream interrupted, galvo restart → laser off, *hard*, 100 ms from the local event, F-VLT-15/25); **galvo software hang** (output loop stops → laser off, *hard*, 1 s in total including reset, NF-VLT-30); **no measurable spot** (*hard*, 500 ms + 100 ms from the exposure of the last good measurement or the first laser-on placement, F-VLT-42); **camera data loss** (no valid observation within the age limit, or loss of synchronization → camera excluded; laser off when fewer than two usable cameras remain or the galvo node loses synchronization, *hard*, 100 ms from the last valid observation or the loss of synchronization, F-VLT-11/20/22). A faster applicable shutdown always wins. Monitoring is *soft*, best effort (NF-VLT-6). Camera reintegration (F-VLT-17), the arming check (F-VLT-31) and the galvo scan (F-VLT-13) are mode activities with their own time limits. The OS is not real-time, so hard deadlines are met by the software design, backed by the kill switch, and verified by measuring the maximum, not proven. | Deadlines are classified by the consequence of a miss; a transaction's deadline runs from the stimulus. [L] p. 36–40 and 292–299 (transaction), 52–53 (soft, firm, hard), 266 (maximum by measurement). | 10-min run with monitoring at maximum (NF-VLT-9) plus the fault campaign (NF-VLT-34): T1 p99 and maximum reported, late targets counted; T3, T6, T8 and every fault reaction: maximum ≤ its deadline in every injected case, measured from its stated origin and independently (NF-VLT-29). | DRS checklist (deadline) · ADR-VLT-008/018 · transaction review 2026-11-17 | [estimated] |
| NF-VLT-27 | **State semantics and load hypothesis.** Observations, targets and galvo status reports describe a state: only the newest valid one is used, older ones are skipped and never queued, and latency doesn't grow with load. Load hypothesis per channel at peak: camera → control: frame rate × observation size per camera; control → galvo: update rate × target size; galvo → control: status rate; clock synchronization: sync rate; monitoring ≤ 20 Mbit/s (NF-VLT-8). In total ≤ 50 % of each node's 100 Mbit/s link. The rates are fixed when OQ-1/OQ-12 fix the frame and update periods. | Response times can only be guaranteed below a peak load; a system must saturate, not thrash. [L] p. 60 (load hypothesis), 130 (state messages), 138 (thrashing). | Load test at 1.5 × the nominal camera frame rate (synthetic observations) with monitoring at maximum: end-to-end latency of the newest frame stays bounded (no growing backlog), skipped frames are counted, node memory constant. Port counters confirm each channel within its hypothesis. | DRS checklist (load hypothesis) | [estimated] |
| NF-VLT-28 | **Isolated network and minimal node platform.** The five nodes and the monitoring laptop are the only devices on a dedicated switch, with no uplink to the lab network or the internet. For administration (NF-VLT-10) a team machine may also be connected, but not during acceptance runs. The network is trusted, so senders are identified without cryptographic authentication. Each node runs a minimal OS image set up by the script of NF-VLT-13: no desktop, Wi-Fi and Bluetooth off, no automatic updates, no time service other than the shared clock synchronization. | Hidden channels through shared resources and outside traffic must be excluded; security by isolation. [L] p. 128 (composability), 218 (security). | During acceptance runs the switch port list shows only the six devices; no default route on any node. Setup-script check on a fresh SD card: listed services disabled. NF-VLT-18 measured with this image. | DRS review | [estimated] |
| NF-VLT-29 | **Independent timing measurement.** End-to-end timing (T1), the deadlines of T3, T6 and T8 and those of the fault reactions (target loss, local galvo faults, galvo hang, no measurable spot, camera data loss) are verified with an instrument independent of the node clocks, not only from the nodes' own timestamps. For example: a logic analyzer recording a GPIO trace pin of every node, the laser-enable line and the kill-switch contact. No optical stimulus or sensor is used: the independent measurement covers the electrical part of each chain (first trace pulse to laser-enable edge); the input stage (waiting for the frame, exposure, readout) and the physical output (mirror settling, laser switch-off) are taken from the node timestamps and the stage budgets. | Self-reported timestamps share the errors of the system they measure. [L] p. 266 (testing the temporal domain), 282 (probe effect). | The test report contains, for T1, T3 and target loss, the independent measurement (≥ 100 samples each) next to the self-reported values; their difference is stated. For T6, T8 and the other fault reactions, ≥ 10 injections per case, with fault injection, origin and laser off recorded separately. | DRS checklist (measurement on the target) · ADR-VLT-018 | [estimated] |
| NF-VLT-30 | If the galvo node's output loop stops (software hang), the laser goes off within 1 s in total (fault reaction *galvo hang*, including reset and laser disable), by the Pi's on-chip watchdog fed by the output loop (sponsor, ADR-VLT-010). The reset switches the laser off by NF-VLT-25, and the node reboots into the ground state (F-VLT-28). | A hung output task can keep the laser on; the heartbeat belongs at the end of the output task. [L] p. 167 (watchdog). | Freeze the galvo output loop (SIGSTOP) while the laser is on: the laser-enable line on the logic analyzer goes low within 1 s of the hang, including the reset; the node reboots into the ground state. | sponsor (OQ-16) · ADR-VLT-010/018 | [estimated] |
| NF-VLT-31 | Each node type can run on the real setup while any of its peers is replaced by a simulator sending the same messages. The simulators are: a camera simulator playing recorded data, a galvo simulator recording the targets it receives, and a control simulator sending scripted targets. Simulators never drive the laser. | Nodes are integrated one at a time against test doubles. [L] p. 269 (test doubles), 279–281 (integration testing). | Each node passes its node tests with all peers simulated and with any mix of real and simulated peers; the health overview (F-VLT-37) marks simulated nodes. | sponsor 2026-11-10 | [estimated] |
| NF-VLT-32 | **Physical layout for measurable hits**. The galvo is placed so that, throughout the operating envelope (NF-VLT-1), every pair of cameras includes at least one camera that sees the spot on the ball. The floor and walls used by the galvo scan and the arming check (F-VLT-13/31) are each visible to at least two cameras and don't block any camera's view of the tracking volume. Seen from the galvo, the whole cube lies within the usable optical scan angle with ≥ 10 % margin. The usable angle depends on the DAC level, the driver gain and any amplifier (ADR-VLT-015, OQ-4). | NF-VLT-1 must hold for every camera pair, and a hit can only be counted when a camera sees the lit side of the ball. Given hardware geometry is a requirement. [L] p. 287. | On the reference data set (NF-VLT-21): for every camera pair, at least one camera of the pair sees the spot in ≥ 95 % of the frames of the swinging runs with the spot on the ball. Every scan point of F-VLT-13 is seen by ≥ 2 cameras. Commanding the cube's corners: every corner is reached with the DAC output ≤ 90 % of its full scale. | review G4 · NF-VLT-1 | [estimated] |
| NF-VLT-33 | **Timing of actions.** Every periodic action has a specified minimum and maximum period and a worst-case execution time: frame capture and detection per camera, position update and prediction, galvo output, galvo status report, monitoring. The worst-case execution time is measured on the target under the load hypothesis (NF-VLT-27) as the high-water mark over a 10-min run. Each action meets execution time < period. Every RT image that is used meets the phase-sensitivity condition update delay + period + execution time < temporal accuracy (F-VLT-22). We choose the period values, so they are set in the architecture. | Deadlines can only be met if every action has a bounded period and execution time. [L] p. 65 (d_WCET, d_MINT), 72 (WCET), 120 (phase-sensitive RT images), 266 (high-water mark), 287 (timing of actions). | For every listed action: measured period minimum and maximum within the specified bounds and execution-time high-water mark below the period over a 10-min run with monitoring at maximum; the phase-sensitivity condition holds with the measured values. | lecture checklist p. 287 (timing of actions) | [estimated] |
| NF-VLT-34 | **Error detection coverage and reaction matrix.** Every error in the fault hypothesis (NF-VLT-23) is covered by the reaction matrix below: what detects it, how the system reacts, within which time, and what is logged (F-VLT-29). **Coverage target:** 100 % of the injected errors within the hypothesis are detected and handled within their time limit, with each matrix row injected at least 10 times on the real setup. Errors beyond the hypothesis, and faults without a guaranteed detection (NF-VLT-23), are injected and their outcome recorded separately; they don't count towards the coverage target. | Error detection needs numbers and mechanisms; every detectable error maps to a defined reaction. [L] p. 254 (reaction matrix), 284 (fault injection), 288 (error detection coverage). | Fault-injection report: per row the number of injections, detections and reactions within the time limit (target 10 of 10 for every row); beyond-hypothesis cases listed with their outcome. | lecture checklist p. 288 (error detection coverage) · ADR-VLT-018 | [estimated] |
| NF-VLT-35 | **Combined error budget.** The aiming chain is budgeted against the 20 mm radius of the 40 mm ball (ADR-VLT-026); all values are 99th percentiles over the same scenarios: perception (detection, calibration, triangulation) ≤ 6 mm, with three cameras and with every camera pair; prediction and timing together ≤ 4 mm; galvo placement ≤ 5 mm; reserve for reference uncertainty and integration 2 mm. If the delivered ball's radius differs, the budget is rechecked against the measured radius. | Limits per component don't show that the spot lands on the ball; only a budget that closes the ball radius does. [L] p. 116–120 (temporal accuracy), 287. | Each contribution measured against its allocation on the reference data set (NF-VLT-21) and the synthetic motions of F-VLT-4; joint aiming error ≤ 18 mm (95th percentile) in the acceptance runs. The 80 % hit-rate test (NF-VLT-1) stays decisive; the budget does not replace it, and missing or unmeasurable slots are never removed. | change request ADR-VLT-022 (Gate 2, 2026-11-19) · OQ-14 · ADR-VLT-026 (sponsor, 2026-12-03) | [estimated] |

**Reaction matrix (NF-VLT-34)**

| Error | Detected by | Reaction | Time limit | Requirement |
| --- | --- | --- | --- | --- |
| one camera crashed, silent or late | no valid observation within the age limit | camera absent, degraded; < 2 cameras → safe | observation-age limit (OQ-12); < 2 cameras: 100 ms (camera data loss) | F-VLT-11, F-VLT-22 |
| one camera reports a wrong ball (3 cameras) | plausibility against the other two | camera excluded for that update | next update | F-VLT-27 |
| camera moved | marker check against the calibration | camera absent, diagnostic | 1 s | F-VLT-12 |
| ball seen by < 2 cameras | camera status | laser off; > 1 s → safe | 100 ms / 1 s | F-VLT-11 |
| control node, switch or network down | target timeout at the galvo node | laser off, safe | 100 ms + 10 ms (target loss) | F-VLT-10 |
| galvo node restarted | restart reported by the galvo node | safe, re-arming needed | 100 ms (local galvo fault) | F-VLT-25 |
| galvo node software hang | on-chip watchdog | reset, laser off | 1 s in total (galvo hang) | NF-VLT-30 |
| clock unsynchronized or sync status too old | offset and sync-status age | data of that node excluded; galvo or < 2 cameras → safe | 100 ms (camera data loss) | F-VLT-20, F-VLT-22 |
| malformed, duplicate, out-of-order or pre-restart message | receiver checks | message dropped | immediately | F-VLT-23 |
| expired target or stale source data | validity check | target discarded, counted as miss | immediately | F-VLT-22, NF-VLT-26 |
| galvo output stream interrupted | galvo node output monitoring | laser off, safe | 100 ms (local galvo fault) | F-VLT-15 |
| converter link broken (I2S clock or data) with an observable effect | the effect: spot outside the cube, aiming error or no measurable spot (clock loss also centres the mirrors by hardware) | as for that effect (rows below) | as for that effect (T3, T6 or no measurable spot) | F-VLT-26/42, ADR-VLT-015/018 |
| converter link broken without an observable effect | none guaranteed | residual; kill switch | no guaranteed time | NF-VLT-23 |
| spot seen while the laser is off | camera observation vs. actual laser state | alarm, safe (latched) | 100 ms (T3) | F-VLT-16 |
| spot more than 20 mm outside the cube | spot position | alarm, safe (latched) | 100 ms (T3) | F-VLT-26 |
| mirror blocked or misaimed | aiming error > 50 mm | alarm, safe (latched) | 500 ms + 100 ms (T6) | F-VLT-26 |
| no measurable spot while tracking | optical-effect watchdog | alarm, safe (latched) | 500 ms + 100 ms (no measurable spot) | F-VLT-42 |
| no measurable spot during galvo scan or arming check | optical-effect watchdog | laser off, scan or check fails | 500 ms + 100 ms (no measurable spot) | F-VLT-13/31/42 |
| kill switch pressed or sense wire broken | sense contact | safe (laser cut by hardware) | 100 ms (T8) | F-VLT-30 |
| invalid or mismatched setup | validation before arming | arming refused, diagnostic | before arming | F-VLT-24 |
| galvo calibration off | arming check | arming refused, galvo scan | 1 s | F-VLT-31 |
| repeated safety faults | fault counter | safe state latched | 3 faults in 60 s | F-VLT-21 |
| monitoring laptop absent or stalled | — (not needed) | none; loop unchanged | — | NF-VLT-6, NF-VLT-7 |

### Load and growth model

| Quantity | At launch | 1 year | 3 years | Peak factor | Evidence |
| --- | --- | --- | --- | --- | --- |
| Users / concurrent at peak | 1 operating team (11 students), 1 monitoring laptop | — (project ended) | — | 1 | [evidenced] |
| Requests per second at peak | per camera node: one observation per frame (frame rate open, OQ-1/OQ-12); control → galvo: one target per fusion step (period open, OQ-12; time-triggered per ADR-VLT-009) | — | — | 1 | [unknown] |
| Data volume / largest table or collection | none stored; monitoring stream ≤ 20 Mbit/s live | — | — | — | [evidenced] |
| Calls to external services per minute vs. their limit | none; internal limit 100 Mbit/s Ethernet per Pi 3 | — | — | — | [evidenced] |

- **Scale decision:** single installation is enough — scale-out deferred, reason: one installation, one presentation, project ends afterwards. The relevant capacity limits are per-node CPU (NF-VLT-19), link bandwidth (NF-VLT-8) and the deadline (NF-VLT-18).

### Operating cost model

Fixed running cost only — no usage-dependent drivers (hardware bought once; no cloud or metered services).

- **Cost per typical action:** none.
- **Covered by:** not relevant — expected load n.a., heaviest user n.a.

## 6. Integration Points

| System / module | Direction | Contract (schema, protocol, version) | Owner |
| --- | --- | --- | --- |
| Raspberry Pi Camera Module v2.1 on each camera node (given hardware) | in | Sony IMX219, 8 MP (3280 × 2464), **rolling shutter**, fixed-focus lens 3.04 mm f/2.0, field of view 62.2° × 48.8° on the full sensor; 15-pin CSI-2 to a Raspberry Pi 3 Model B+; Linux camera stack (libcamera) on Raspberry Pi OS. Sensor modes [estimated, from the published mode list; confirm with `rpicam-hello --list-cameras`]: 640 × 480 up to ≈ 103 fps on a cropped 1280 × 960 sensor area; 1640 × 1232 up to ≈ 42 fps and 3280 × 2464 up to ≈ 21 fps on the full area; 1920 × 1080 up to ≈ 48 fps cropped. Exposure timestamp semantics and measured timing must support NF-VLT-18 and F-VLT-22. | camera team |
| Kernel PTP (software timestamping) | both | IEEE 1588 over UDP on the demo switch (ADR-VLT-002) | control team |
| Galvo scanner set with driver (AliExpress item 1005013402042428, "15Kpps Laser Galvo DIY SLA 3D", ADR-VLT-015) | out | analog X/Y input ±5 V, 200 kΩ, 0.33 V/°; optical scan angle ±15° standard, up to ±30°; small-step response ≤ 0.5 ms; linearity 99.9 %; mirror 11 × 7 mm, > 99 % at 400–700 nm; supply ±12 V DC, 0.5 A average, 1.2 A peak; output chain tested on the bench 2026-11-12: galvo node → PCM5102A → driver → mirrors steers the laser, no pattern board in use, power supply from the set [evidenced]; input wiring type, usable angle and measured response open (OQ-4) | laser team |
| Converter board galvo node → galvo driver | out | PCM5102A I2S stereo DAC module (ADR-VLT-015): I2S from the galvo node; L = X, R = Y; DC-coupled, ground-centred, ≈ ±2.97 V single-ended; mutes to 0 V on clock loss; one-way (no read-back) | laser team |
| Laser module | out | Laserfuchs LFD650-1-12 (ADR-VLT-015): 650 nm, 1 mW, Class 2, 3–12 V DC, 15–30 mA; two power wires, switched via its supply; housing at +V | laser team |
| Kill switch | out (hardware) + in | interrupts the laser supply; sense contact on a GPIO of the galvo node (F-VLT-30) | laser team |
| Arming button | — | removed 2026-11-10 (ADR-VLT-013): arming is done by software; the kill switch is the only physical control | — |
| Monitoring laptop | out (from nodes) | push-only monitoring messages (§10), observe-only (ADR-VLT-003) | control team |

## 7. Out of Scope

- Manual calibration procedures — replaced by automatic calibration (ADR-VLT-012, superseding ADR-VLT-004); only the marker map is measured by hand once, when the cube frame is built.
- Storing camera images by default — GDPR, not needed for the demo (NF-VLT-11).
- Long-term operation, OTA updates, flash-wear management — the project ends after one presentation.
- Certification (CE, EMC, electrical safety, functional safety / SIL) — one-off lab demo, not placed on the market; off-the-shelf boards and supplied power supplies used as delivered.
- Any control path from the monitoring laptop, any network control of the running loop, including over SSH — ADR-VLT-003, ADR-VLT-014, F-VLT-35. SSH for administration is in scope (NF-VLT-10).
- Redundancy of the galvo node and of camera nodes beyond "two of three" — failures lead to the safe state.
- Redundant control node (F-VLT-14) — deferred by the sponsor 2026-11-10 (OQ-8): conflicts with re-arming after the target timeout and needs a membership protocol and a second PTP grandmaster.
- External hardware watchdog for the laser (NF-VLT-4 dropped at the PM review) — replaced by the Pi's on-chip watchdog on the galvo node (NF-VLT-30, ADR-VLT-010). Residual risk: a hang shorter than the watchdog interval leaves the beam frozen at its last clamped aim inside the cube (Class ≤ 2) until the reset or the kill switch (NF-VLT-3).
- Recalibration hint (F-VLT-36, was U-VLT-3, dropped at the PM review) — replaced by the arming check, which starts a galvo scan by itself (F-VLT-31).
- Hardware camera trigger — clock-based fusion instead (ADR-VLT-002).
- Local status indicators on the nodes (LED, buzzer, display) — the monitoring laptop is required to operate the demo and is the only status display (F-VLT-40); safety does not depend on it (NF-VLT-7).
- Arming button and any physical operator control other than the kill switch — arming, disarming, galvo scan and arming check are decided by the control node software (ADR-VLT-013).
- Tracking more than one ball, or objects other than a ball on a string.

## 8. Resolved Questions & ADRs

| OQ | Question | Decision | ADR |
| --- | --- | --- | --- |
| — | Node topology and network | Five Pi 3 nodes (3 camera, control, galvo) on wired Ethernet | decisions/ADR-VLT-001-five-node-topology.md |
| — | Time base across nodes | Software PTP (kernel), ≤ 1 ms | decisions/ADR-VLT-002-software-ptp-clock.md |
| — | Where the display runs, laptop authority | Separate laptop, nodes push, observe only | decisions/ADR-VLT-003-observe-only-monitoring-laptop.md |
| — | Calibration method | Manual in v1, automatic galvo calibration later — superseded 2026-11-10 | decisions/ADR-VLT-004-manual-calibration-v1.md |
| OQ-13 (procedure part) | Calibration procedure | Automatic: cameras from frame markers at every start + continuous pose check; galvo scan on demand (since ADR-VLT-013 started by the control node, not by a button); 3-point check at arming | decisions/ADR-VLT-012-automatic-calibration.md |
| — (review gap G1) | Operator control: button semantics, disarm, calibration trigger in `auto` mode | No arming button; the kill switch is the only physical control; arming, disarming, galvo scan and arming check are decided by the control node software | decisions/ADR-VLT-013-software-control-kill-switch-only.md |
| — (review gap G3) | How is the system administered if no node accepts network commands? | Key-only SSH for administration; the loop has no command interface; configuration changes take effect at restart | decisions/ADR-VLT-014-admin-access-separate-from-loop-control.md |
| OQ-2, OQ-5 | Laser and converter hardware; converter link detection | Laserfuchs 650 nm 1 mW Class 2; PCM5102A I2S DAC; galvo set from AliExpress; link faults detected only through an observable effect (T3/T6, ADR-VLT-018) | decisions/ADR-VLT-015-galvo-dac-laser-hardware.md |
| — (review 2026-11-11) | Shutdown origins; no measurable spot | T3 without qualification, T6 effect supervision 500 ms + 100 ms, T7 hang 1 s; optical-effect watchdog F-VLT-42 (since 2026-11-17: T7 and F-VLT-42 are fault reactions, NF-VLT-26) | decisions/ADR-VLT-018-shutdown-deadline-origins.md; decisions/ADR-VLT-019-optical-effect-watchdog.md |
| — (review gap G2) | Operator feedback without the laptop | The laptop is required to operate; no local indicators; on connect it shows current state and recent diagnostics, flags stale nodes; everything is also logged locally | → F-VLT-40 (was U-VLT-7), F-VLT-29 |
| OQ-13 (conventions) | Coordinate conventions | Cube frame (marked floor corner, right-handed, mm, z up) and rest position defined in §2; image coordinates of annotations = detection; the rest goes to the architecture | → §2, NF-VLT-21 |
| — | Success criterion and test window | 80 % hit rate from release to amplitude < 50 mm | → NF-VLT-1, F-VLT-7 |
| — | Laser class | ≤ Class 2 | → NF-VLT-2 |
| — | Camera failure behaviour | Degraded mode with two cameras | → F-VLT-11 |
| — | End-to-end deadline | 30 ms (sponsor); since 2026-11-17 45 ms from the physical change of the ball's motion (transaction review) | → NF-VLT-18 |
| — | Continuous operation | 10 min (sponsor) | → NF-VLT-12 |
| — | Numeric defaults (laser timeout 100 ms, monitoring ≤ 20 Mbit/s, CPU ≤ 75 % / RAM ≤ 50 %, run start > 100 mm) | Accepted by the sponsor | → F-VLT-7, F-VLT-10, NF-VLT-8, NF-VLT-19 |
| — | How to verify detection and triangulation without hand-placed checks every time | Recorded, annotated reference data set; automated tests against it (team review) | → NF-VLT-21, F-VLT-1 … F-VLT-4, F-VLT-6, F-VLT-7, NF-VLT-17 |
| — | PM review: hardware watchdog, recalibration hint, redundant control node | NF-VLT-4 and U-VLT-3 (now F-VLT-36) dropped; F-VLT-14 first made optional, then deferred on 2026-11-10 (OQ-8) | → §7, F-VLT-14 |
| OQ-6 | Who is responsible for laser safety in the lab? | The student team | → NF-VLT-2 |
| OQ-8 | Build the redundant control node? | No — deferred | → F-VLT-14, §7 |
| OQ-9 | Hit and aiming-error metric | Hit = spot inside the ball's image disc in ≥ 1 camera; error = ball centre to beam line | decisions/ADR-VLT-005-hit-and-aiming-error.md |
| OQ-10 | Scoring and release | By time, gaps are misses, aborted runs fail; release = start of motion after > 100 mm | decisions/ADR-VLT-006-time-based-run-scoring.md |
| OQ-11 | Recovery and re-arming | Safety faults need re-arming, transient ball loss ≤ 1 s does not; kill-switch sense contact; arming epoch | decisions/ADR-VLT-007-recovery-and-rearm-policy.md |
| OQ-12 (deadline part) | Hard deadline or p99? | T1 firm p99 (≤ 45 ms since 2026-11-17), shutdowns hard | decisions/ADR-VLT-008-deadline-classes.md |
| OQ-14 (degraded part) | 80 % also with two cameras? | Yes, for every camera pair | → NF-VLT-1 |
| OQ-15 | Loop activation | Time-triggered fusion; galvo applies at `t_place_ns` and interpolates | decisions/ADR-VLT-009-time-triggered-loop.md |
| OQ-16 | Galvo hang | On-chip watchdog on the galvo node | decisions/ADR-VLT-010-onchip-watchdog-galvo.md |
| OQ-17 | Prediction model | Constant velocity / acceleration, no pendulum model | decisions/ADR-VLT-011-generic-motion-prediction.md |
| — (architecture, 2026-11-17) | Programming language of the nodes | Python 3 on every node and the monitoring server; NumPy, OpenCV, picamera2, ALSA; one shared package for schemas, decision logic, replay and simulators | decisions/ADR-VLT-023-python-on-all-nodes.md |
| — (transaction review, 2026-11-17) | Which chains are transactions, and from where is T1 measured? | Transactions per [L] p. 36–40, 292–299 only: T1 (from the physical change, p99 ≤ 45 ms, free-running cameras ≥ 80 fps, no phase-lock), T3 (physical conditions), T6 (F-VLT-26), T8 kill switch (firm); target loss, local galvo faults, galvo hang, no measurable spot and camera data loss are fault reactions; reintegration, arming check and galvo scan are mode activities; monitoring is no transaction. Approved by the sponsor. | → NF-VLT-18, NF-VLT-26, NF-VLT-29, §11.2 |
| OQ-3 (Gate 2, 2026-11-19) | Cube size and clamp envelope | Clear cube 800 × 800 × 800 mm, nominal rest centre (400, 400, 300) mm, clamp envelope 0 … 800 mm per axis; **since 2026-12-03 (ADR-VLT-026):** clear cube 400 × 400 × 400 mm, nominal rest centre (200, 200, 150) mm, clamp envelope 0 … 400 mm per axis | decisions/ADR-VLT-016-reference-setup-and-room-lighting.md, decisions/ADR-VLT-026-compact-400mm-setup.md |
| OQ-4 (Gate 2, 2026-11-19) | Facts of the galvo set | Output chain galvo node → PCM5102A → driver → mirrors without a pattern board, supplied power supply, gain set with the driver's trim potentiometers; wiring, usable angle (≥ 10 % margin, NF-VLT-32), angle per volt and step response measured on the bench in S3 | decisions/ADR-VLT-015-galvo-dac-laser-hardware.md |
| OQ-7 (Gate 2, 2026-11-19) | Ball and background colour | Matte white ball, matte medium-grey floor and far walls, ordinary room lighting; exposure and white balance set at start, then fixed (F-VLT-43) | decisions/ADR-VLT-016-reference-setup-and-room-lighting.md, decisions/ADR-VLT-020-camera-acquisition-and-handoff-profile.md |
| OQ-12 (Gate 2, 2026-11-19) | Validity limits and time base | Limits in F-VLT-22; fusion period 10 ms, g = 2 ms, timestamp mapping ≤ 0.5 ms (F-VLT-43), sync status polled every 20 ms | decisions/ADR-VLT-021-camera-timing-and-validity-budget.md |
| OQ-14 (Gate 2, 2026-11-19) | Combined error budget | 10 / 8 / 5 mm + 2 mm reserve against the 25 mm radius; **since 2026-12-03 (ADR-VLT-026):** 6 / 4 / 5 mm + 2 mm reserve against the 20 mm radius | → NF-VLT-35, decisions/ADR-VLT-022-camera-error-budget-and-reference-qualification.md, decisions/ADR-VLT-026-compact-400mm-setup.md |
| — (camera team, 2026-12-02) | Field of view of the 640 × 480 mode vs. the 800 mm cube (R-1 / A-5) | Compact setup: 400 mm cube, 40 mm ball, one camera mode; accepted by the sponsor 2026-12-03 | decisions/ADR-VLT-026-compact-400mm-setup.md |
| — (camera team, 2026-12-03) | Offline full-field intrinsics transferred into the cropped mode; all-zero `calibration_id` to revoke a moved camera | Rejected by the sponsor 2026-12-03: calibration stays automatic at every start in the runtime mode (ADR-VLT-012/020); revocation → OQ-18 | decisions/ADR-VLT-027-camera-calibration-cropped-runtime-fov.md |
| — (camera simulation, 2026-12-05) | Ball lost in front of the markers' white margins | Inside the enlarged marker outlines, compare with a reference of the static scene (newest calibration frame, updated outside the found ball) instead of discarding the pixels; chosen by the camera team, accepted by the sponsor with v5, 2026-12-05 | decisions/ADR-VLT-028-detector-marker-region-background.md |
| — (team, 2026-12-15, v11) | How can the aiming error be measured with the laser on while the aim is still expected to miss? | Test configuration *aiming measurement*: T6 (F-VLT-26) and the 5 mm check tolerance (F-VLT-31) are logged instead of acted on; T3, F-VLT-42 and all other faults unchanged; test profile only, under the laser-safety procedure (NF-VLT-2) | decisions/ADR-VLT-029-aiming-measurement-configuration.md |

### Open questions

_Owners of open and deferred questions are node teams (camera team, control team, laser team, or several of them); no names. Questions marked "deferred to the architecture" concern values we choose ([L] p. 287); they carry a proposal and are decided at Gate 2. Since rev 13 the open questions block only numeric values and hardware facts; every requirement already states what has to hold._

- **OQ-1** — resolved 2026-11-12 → Raspberry Pi Camera Module v2.1 (Sony IMX219, rolling shutter) on Raspberry Pi 3 Model B+, given hardware (§6). Mode selection and its measurement against the T1 budget (45 ms) are architecture (M3).
- **OQ-2** — resolved 2026-11-10 → ADR-VLT-015 (Laserfuchs LFD650-1-12, red, 1 mW, Class 2). The colour consequence (ball not red) moves to OQ-7.
- **OQ-3** — resolved 2026-11-19 at Gate 2: proposal accepted (see the table above); amended 2026-12-03 by ADR-VLT-026 (accepted): 400 mm cube, rest centre (200, 200, 150) mm, clamp envelope 0 … 400 mm. Question: cube size and clamp envelope (the starting deflection is fixed in NF-VLT-1). Proposal: clear cube 800 × 800 × 800 mm, nominal rest centre (400, 400, 300) mm, clamp envelope 0 … 800 mm per axis (ADR-VLT-016). — owner: Camera team, laser team — blocks: F-VLT-9 envelope values, the cube configuration.
- **OQ-4** — resolved 2026-11-19 at Gate 2: proposal accepted (see the table above). Question: facts of the galvo set (ADR-VLT-015) needed for the design: driver input wiring (single-ended or differential) and connector, usable optical scan angle after level matching (the DAC alone gives ≈ ±8.9°; a draft layout needs ≈ ±14.2°, NF-VLT-32), angle per volt and step response of the delivered unit. Proposal: the output chain galvo node → PCM5102A → driver → mirrors already works without a pattern board, with the supplied power supply; the driver's trim potentiometers set the gain for the full range; wiring type, usable angle with the ≥ 10 % margin of NF-VLT-32, angle per volt and step response are measured on the bench. — owner: Laser team — blocks: the galvo node design, the settling budget of NF-VLT-18.
- **OQ-5** — resolved 2026-11-10 → ADR-VLT-015 (PCM5102A I2S DAC; link faults detected by effect monitoring). Level matching stays in OQ-4.
- **OQ-6** — resolved 2026-11-10 → NF-VLT-2.
- **OQ-7** — resolved 2026-11-19 at Gate 2: proposal accepted (see the table above). Question: background and ball colour (the laser is red, so the ball must not be red); the spot must be visible on floor and walls for the galvo scan (F-VLT-13) and the arming check (F-VLT-31), and the frame markers (F-VLT-12) need contrast. Proposal: matte white ball, matte medium-grey floor and far walls, ordinary room lighting, exposure and white balance set at start and then locked (ADR-VLT-016/020). — owner: Camera team — blocks: NF-VLT-17, F-VLT-12/13/31.
- **OQ-8** — resolved 2026-11-10: F-VLT-14 deferred (§7).
- **OQ-9** — resolved 2026-11-10 → ADR-VLT-005.
- **OQ-10** — resolved 2026-11-10 → ADR-VLT-006.
- **OQ-11** — resolved 2026-11-10 → ADR-VLT-007.
- **OQ-12** — resolved 2026-11-19 at Gate 2: proposal accepted (see the table above). Deadline classes are resolved (ADR-VLT-008). Question: maximum observation age, exposure-time skew, prediction horizon, target age, sync-status age, fusion period, global granularity g (NF-VLT-24), and the conversion of the camera's exposure timestamp to the shared clock, including rolling-shutter row timing. Proposal: observation age ≤ 25 ms, skew ≤ 20 ms, prediction horizon ≤ 45 ms (since 2026-11-17), target age ≤ 5 ms, sync-status age ≤ 100 ms, fusion period 10 ms, g = 2 ms, timestamp mapping error ≤ 0.5 ms (ADR-VLT-021); to be checked against the modes of the given camera. — owner: Control team, camera team — blocks: F-VLT-3/4/20/22/23, NF-VLT-24/27.
- **OQ-13** — resolved 2026-11-10: calibration procedure → ADR-VLT-012; cube frame and rest position defined in §2. Marker count and positions and the contents of the setup revision are design and move to the architecture (§11).
- **OQ-15** — resolved 2026-11-10 → ADR-VLT-009.
- **OQ-16** — resolved 2026-11-10 → ADR-VLT-010.
- **OQ-17** — resolved 2026-11-10 → ADR-VLT-011.
- **OQ-14** — resolved 2026-11-19 at Gate 2: proposal accepted (see the table above); amended 2026-12-03 by ADR-VLT-026 (accepted): 6 / 4 / 5 mm + 2 mm reserve against the 20 mm ball radius, joint aiming error ≤ 18 mm p95. The degraded-mode part (every camera pair must reach 80 %) and the operating envelope (decided 2026-11-12) are resolved in NF-VLT-1. Question: one combined error budget for detection, calibration, triangulation, timing/prediction and galvo placement against the ball radius. Proposal: perception ≤ 10 mm, prediction and timing ≤ 8 mm, galvo placement ≤ 5 mm (all p99), reserve 2 mm against the 25 mm ball radius (ADR-VLT-022). — owner: Camera team, control team, laser team — blocks: the error budget of the architecture; it may tighten the limits of F-VLT-3/4 by a change request.
- **OQ-18** — resolved 2026-12-09 by the sponsor with v7 → **option 1**: Observation carries the required bool `calibration_valid` (definition and setting rule in §10); ValidityGate excludes a frame with it false in the same slot. Message change: the review of the camera, control and laser teams is pending (§11.8). Raised 2026-12-03, after ADR-VLT-027 was rejected. Question: how does the control node stop using a camera's validated calibration within the 1 s of F-VLT-12 when that camera's pose check finds it moved, while the camera keeps sending one Observation per frame (F-VLT-43)? PoseChecker makes the camera node report itself not calibrated, but no loop message carries that state: `camera_moved` goes only to the monitoring laptop, and a CameraCalibration already validated stays valid at the control node. To be agreed between the camera and the control team before S2; a message change needs the review of all three teams. — owner: camera team, control team — blocks: the moved-camera part of F-VLT-12, the reaction-matrix row *camera moved* (NF-VLT-34). Partial answer in v3: a CameraCalibration is accepted only with the session the camera's Observations adopted (§11 StateLink), so a restarted camera's old calibration is no longer used; a moved camera that keeps its session is still open.
- **OQ-19** — resolved 2026-12-05 with v4 (raised 2026-12-05, v3). Question: which configuration keys does the camera node need beyond §10 and §11.2 (the camera team's copy uses e.g. a calibration timeout and an announce period)? `Config` rejects unknown keys (F-VLT-24), so each key needs a row in §10 with type, default and range before the camera node can use it. — owner: camera team — blocks: S2 (camera node configuration). **Answer (v4, accepted):** the keys `calibration_timeout_s`, `calibration_max_reprojection_px` and `calibration_announce_period_ms` of §10, with the values of F-VLT-12 and §11 as defaults.

### Known risks

- **R-1** — The given camera may not meet the tracking deadline. Its high-rate 640 × 480 mode (≈ 103 fps) uses a cropped sensor area, so the field of view shrinks to ≈ 26.5° × 20°, below the ≥ 45° that the proposed layout needs. The full-view 1640 × 1232 mode keeps 62.2° × 48.8° but reaches only ≈ 42 fps (≈ 24 ms frame period), before readout, rolling-shutter correction and detection on a Pi 3. NF-VLT-18 (p99 ≤ 45 ms from the physical change since 2026-11-17; the free-running 80 fps design needs ≈ 41 ms, §11.2) stays the bound. Check: bench measurement of the camera mode, readout and detection time in S2; carried past Gate 2 (2026-11-19) as finding A-5, S2 is accepted only with the measurement. If it fails: a change request to NF-VLT-18 or to the layout (camera distance), decided by the team with the sponsor. **Resolved by design 2026-12-03 (ADR-VLT-026, accepted):** with the 400 mm cube every camera sees the whole cube in the 640 × 480 mode from ≈ 1.6–1.75 m; the S2 bench check (A-5) confirms the mode, ≥ 80 fps and the whole cube with all markers in view. — owner: Camera team — affects: NF-VLT-18, NF-VLT-1, NF-VLT-32.
- **R-2** — The galvo node runs in Python (ADR-VLT-023). Its output stream is written to the DAC in blocks of ≤ 0.5 ms; interpreter or garbage-collection pauses may delay a block, and an empty output buffer stops the mirrors (fault reaction *local galvo fault*, F-VLT-15). The detection stage of the camera nodes (4 ms in T1) carries the same risk and is checked with R-1. Check: block jitter and buffer underruns on the bench over a 10-min run in S3 (detection part in S2); carried past Gate 2 (2026-11-19) as finding A-6. If it fails: a change request (larger buffer within the T1 budget, or a compiled output kernel), decided by the team. — owner: Laser team — affects: F-VLT-5, F-VLT-15, NF-VLT-18, NF-VLT-33. **Data (v9, S7 part 2, PC not Pi):** the control step in Python with all monitor pushes on took p50 0.5, p99 0.9, max 1.7 ms against its 1 ms WCET (row 5 of T1); without MonitorLink p99 0.6, max 0.7 ms. The pushes cost ≈ 0.1–0.3 ms per step and are always on (probe effect, §11 MonitorLink). The Pi measurement in S8 decides.

- **R-3** — (v7, 2026-12-09) With the ball held still, detection noise alone gives a prediction error of ≈ 4 mm (σ 0.5 px) to ≈ 8 mm (σ 1 px) p99 at the 45 ms horizon, because the filter extrapolates its noisy velocity and acceleration; the release window at 45 ms sits at the 4 mm share (3.3–4.5 mm). Found in the S1 replay (D-33) with injected noise. Check: replay with the detection noise measured in S2. If it fails: a larger measurement noise or a still-ball rule that freezes v and a; the 2 mm reserve of NF-VLT-35 as fallback. — owner: Control team — affects: F-VLT-4, NF-VLT-35, A-1.

## 9. Artifact Interactions & Interferences

Embedded checklist (MANIFEST Phase 3) applied; no other features exist. Rows are the existing components the feature touches.

| Existing component / feature | Interaction (how we use it) | Interference (how we might break it) | Extension needed | Backward-compatible |
| --- | --- | --- | --- | --- |
| Galvo kit driver + "Programm Board" | drives the mirrors from our X/Y signals | the kit's own pattern player could drive the mirrors concurrently or at power-up → uncontrolled beam | disable/bypass the player → **F-VLT-19** (new) | n.a. |
| Kernel PTP / system clock on each node | exposure times and target validity in one clock | startup/ongoing sync loss or clock changes invalidate fusion and timeout assumptions | F-VLT-20/22; OQ-12 defines validity limits and clock handling | n.a. |
| Ethernet switch (shared by PTP, loop messages, monitoring) | carries all traffic | monitoring bursts (images) delay PTP packets and loop messages → precision and deadline degrade | **NF-VLT-20** (new); NF-VLT-6, NF-VLT-8 | n.a. |
| Kill switch / laser supply | hardware supply interruption | software may not observe the switch and may retain the armed state after release | F-VLT-21, F-VLT-30 (sense contact), ADR-VLT-007 | n.a. |
| Camera stack on Pi 3 (CPU, USB-attached Ethernet share the same SoC) | capture at high frame rate, on-node detection | high frame rate capture + detection + network on a Pi 3 may exceed CPU; Ethernet on the Pi 3 shares USB bandwidth | NF-VLT-19 budget; frame mode selection in architecture | n.a. |
| Raspberry Pi OS scheduling | all node processes | non-real-time scheduling → jitter in detection and galvo output | priorities / CPU pinning decided in architecture; measured via NF-VLT-18 | n.a. |
| Monitoring laptop | receives pushed data | none on the loop as long as NF-VLT-6/7/10 hold | — | n.a. |
| Calibration files / installation configuration | loaded by nodes using one coordinate convention | wrong camera assignment/image mode or mismatched setup revisions corrupt fusion and aiming | F-VLT-24 validates known metadata; a moved camera is detected by the continuous pose check (F-VLT-12), a moved galvo by the arming check (F-VLT-31) | n.a. |
| Camera/control/galvo message streams | connect independently developed nodes | delayed, duplicated or pre-restart messages can overwrite fresh state or keep an expired target alive | F-VLT-22/23; shared envelope and source time below | n.a. |
| Reference data set / evaluation | verifies detection, prediction and hit rate | 2D labels do not yet define all metric references; missing fusion output can bias a step-based score | ADR-VLT-005/006 define metric and scoring; repeatable replay per NF-VLT-22 | n.a. |
| Laser spot on the ball (physical hidden channel) | the spot is what we want on the ball | the spot changes the ball's colour/brightness in the image and can shift or break ball detection, which in turn moves the aim | F-VLT-1 acceptance evaluated on frames with the spot on the ball | n.a. |
| Galvo node GPIO / power / boot | switches the laser enable | GPIO pins float or default high during boot and after a crash; a power loss of the Pi with the laser supply on could leave the laser enabled | **NF-VLT-25** (new) | n.a. |
| OS time services (NTP, systemd-timesyncd) | none — must not be used | a second time service steps or slews the clock against PTP → invalid exposure times, extended timeouts | **NF-VLT-24**, **NF-VLT-28** (new) | n.a. |
| Galvo → control feedback (new channel) | actual laser state, galvo restart | without it the control node judges F-VLT-16 and hits by its own command and misses a galvo restart | **F-VLT-25** (new) | n.a. |

### Lecture checklist "Requirements for DRS" ([L] p. 287–288) — rev 13

_This is the checklist the report refers to. Rule ([L] p. 287): given items are requirements; items we choose belong in the architecture and are deferred there with that reason._

| # | Checklist item | Covered by | Deferred / still open (reason) |
| --- | --- | --- | --- |
| 1 | desired end-to-end functions at system level | F-VLT-1 … 7, NF-VLT-1 | — |
| 2 | modes of operation and possible configurations | F-VLT-41, F-VLT-33, F-VLT-35 | — |
| 3 | structure of all components — nodes, networks, gateways, I/O | NF-VLT-15, ADR-VLT-001, NF-VLT-28; no gateway (one cluster, the laptop is a sink) | — |
| 4 | interfaces — structure, timing, control mechanisms | given interfaces: camera, galvo driver, converter, laser, kill switch (§6, F-VLT-15/19/30, NF-VLT-16) | values open: OQ-4 (hardware facts; camera given in §6, laser and DAC fixed by ADR-VLT-015). Interfaces between our own nodes are chosen by us → architecture |
| 5 | messages and data elements — semantics, coding, size | semantics: F-VLT-1/2, F-VLT-23, NF-VLT-27 | coding and size are chosen by us → architecture (§10 is design input) |
| 6 | timing of actions — WCET, minimum and maximum period | NF-VLT-33, F-VLT-3 (fixed period), F-VLT-25 (50 ms) | period values are chosen by us → architecture, checked against NF-VLT-33 |
| 7 | end-to-end deadline of each transaction, and its budget per stage | NF-VLT-18, NF-VLT-26 (T1, T3, T6, T8; fault reactions), F-VLT-39 | stage budgets are chosen by us → architecture; their sum ≤ 45 ms is required (NF-VLT-18) |
| 8 | temporal accuracy — how old each value may be when it is used | F-VLT-22, F-VLT-5, NF-VLT-33 (phase sensitivity) | values: OQ-12 (derived from tolerated error ÷ maximum ball speed, NF-VLT-1) |
| 9 | time base — the required precision of the global time | NF-VLT-5, NF-VLT-24, F-VLT-18, F-VLT-20 | g: OQ-12 (camera timestamp source) |
| 10 | startup, restart and mode changes | F-VLT-8, F-VLT-17, F-VLT-25, F-VLT-28, F-VLT-41 | — |
| 11 | resource requirements — memory, CPU, I/O | NF-VLT-19, NF-VLT-8, NF-VLT-27, F-VLT-29/32 (bounded storage) | — |
| 12 | fault-tolerance requirements — the fault hypothesis | NF-VLT-23, F-VLT-11, F-VLT-27 | — |
| 13 | performance requirements — the load hypothesis | NF-VLT-27, NF-VLT-8, NF-VLT-1 (operating envelope of the process) | rates: OQ-12 |
| 14 | failure modes of the nodes | NF-VLT-23 (crash, omission, timing, value per region) | — |
| 15 | error detection coverage — numbers and mechanisms | NF-VLT-34 (reaction matrix, 100 %, ≥ 10 injections per row), F-VLT-42 | — |
| 16 | safety requirements | NF-VLT-2, NF-VLT-3, NF-VLT-25, NF-VLT-30, F-VLT-8 … 10, F-VLT-16, F-VLT-21, F-VLT-26, F-VLT-30 | — |
| 17 | security requirements | NF-VLT-10, NF-VLT-28, NF-VLT-11 | — |
| 18 | traceability — every item points to its check | every requirement has a falsifiable acceptance criterion and cites the decisions (ADR-VLT-n) and questions (OQ-n) it depends on | test cases with their own IDs, each pointing to the requirement it checks, are written in the test concept of M3 ([L] p. 20, phase 7) — the test phase follows the architecture |

### Suite DRS checklist coverage (review 2026-11-10, updated rev 13)

| DRS checklist row | Covered by | Still open |
| --- | --- | --- |
| Global time base: π, g > π | NF-VLT-5, NF-VLT-24, F-VLT-18, F-VLT-20 | value of g (OQ-1/OQ-12) |
| Timestamps across nodes: reasonableness, ±2g | NF-VLT-24, F-VLT-3, F-VLT-22 | exposure-timestamp source (OQ-12) |
| Temporal accuracy d_acc, phase sensitivity | F-VLT-4, F-VLT-22, NF-VLT-26 | limits (OQ-12), phase alignment (OQ-15) |
| Permanence / action delay, hidden channels | F-VLT-16 (action delay), F-VLT-22, F-VLT-23, NF-VLT-27, §9 spot row | — |
| End-to-end deadline, per-stage budget | NF-VLT-18, NF-VLT-26, NF-VLT-29 | stage budgets: chosen by us, so set in the architecture ([L] p. 287) |
| Fault hypothesis, k, redundancy degree, injection beyond | NF-VLT-23, F-VLT-11, F-VLT-27 | inter-fault time confirmation (hang resolved: NF-VLT-30) |
| Replica determinism / voting | deferred with F-VLT-14 (no replicated controller); inexact 2-of-3 camera fusion via F-VLT-27 | — (F-VLT-14 deferred, OQ-8 resolved) |
| Membership, clique detection, degraded mode | F-VLT-11 (camera states), F-VLT-17, F-VLT-25 (galvo session); clique detection not relevant — star topology, one switch, the control node is the only membership authority | — (recovery policy resolved: ADR-VLT-007/013) |
| Load hypothesis, freedom from thrashing | NF-VLT-27, NF-VLT-8, NF-VLT-19 | rates (OQ-1/OQ-12) |
| Composability | NF-VLT-6, NF-VLT-7, NF-VLT-9, NF-VLT-28 | — |
| Gateway between clusters | not relevant — one cluster on one switch, the laptop is a sink only | — |
| Safety-relevant actuator: effect monitored | F-VLT-16, F-VLT-25, F-VLT-26, NF-VLT-25 | — |
| Node reintegration: ground state, h-state, reintegration point | F-VLT-17, F-VLT-25, F-VLT-28, F-VLT-23 (session) | — (F-VLT-28 ground state; reintegration after sync, F-VLT-17/20) |

## 10. Schema Extensions

_Design input for the architecture (§11), **not part of the Gate 1 requirements**: these are things we choose, and per [L] p. 287 they belong in the architecture document. Kept here so that nothing is lost._

**Moved out of the requirements (rev 13)** — design choices that used to be written into §3–§5:

- F-VLT-3: fusion slots on a fixed grid of `fusion_period_ms`; cameras that are not phase-aligned are interpolated to the slot time (ADR-VLT-009).
- F-VLT-4/5: each `Target` carries `t_place_ns`, `t_valid_until_ns`, velocity and acceleration; the galvo node interpolates at its own output rate; constant-velocity / constant-acceleration prediction (ADR-VLT-011).
- F-VLT-6/7: configuration keys `ball_radius_mm`, `release_speed_mm_s`.
- F-VLT-12: ArUco markers; intrinsics, distortion and pose estimated at every start; pose check at least once per second against `pose_check_max_error_px` (2 px; named `camera_pose_check_px` up to v2) (ADR-VLT-012).
- F-VLT-13: physical galvo model (pivot = galvo origin, mirror spacing, scale and offset per axis); `galvo_scan_max_attempts`.
- F-VLT-15: ~~link check by read-back~~ — obsolete: the PCM5102A DAC is one-way, link faults are detected by effect (ADR-VLT-015). Design topics for the architecture: I2S output buffer depth against the T1 budget, low-latency filter (FLT high), behaviour when the output buffer runs empty, mapping of audio output time to the shared clock.
- F-VLT-21: `arm_epoch` counter in every `Target`; the galvo node accepts laser-on only for a higher epoch than at the fault (ADR-VLT-007); latch keys `safety_fault_latch_count`, `safety_fault_latch_window_s`; `auto_rearm_holdoff_ms`.
- F-VLT-23: one shared, versioned message contract; `schema_version`, `session_id`, sequence numbers with counter wrap.
- F-VLT-24: `setup_revision`.
- F-VLT-25: a `GalvoStatus` message with every applied target and at least every 50 ms (fields below).
- F-VLT-30: kill-switch sense on a GPIO of the galvo node, reported as `laser_off_reason = kill_switch`.
- F-VLT-37: clock counters (shared-clock time, local monotonic counter, frequency correction, step count) sampled together with a shared-clock timestamp.
- NF-VLT-24: the control node is the PTP grandmaster (shares the fate of the node that needs it); local timeouts use the monotonic clock.
- NF-VLT-25: external pull-down and a GPIO whose boot default is low.
- NF-VLT-27: state messages: update in place, no queue, no retransmission, no acknowledgement.
- NF-VLT-28: static addresses; loop processes at real-time priority, remaining load on other cores.
- NF-VLT-30: `galvo_watchdog_s` (1–15 s, SoC limit).

All distances in mm (cube coordinates), times in ns of the shared PTP clock (`int64`), image positions in px. Transport and encoding are decided in the architecture; the fields below are binding.

**Contract additions from the review** (F-VLT-22 … F-VLT-24; approved at Gate 1)

`Observation` and `Target` both carry:

| Field | Type | Range / meaning |
| --- | --- | --- |
| `type` | `string` | message name (`Observation`, `CameraCalibration`, `Target`, `GalvoStatus`, `MonitorMessage`); selects the decoder; also carried by MonitorMessage (rev 28) |
| `schema_version` | `uint16` | supported contract version; incompatible versions rejected |
| `session_id` | `string` | identifies one sender-process incarnation; changes on restart; sequence order is scoped to sender + session |
| `setup_revision` | `string` | identifies the validated installation configuration and calibration set; must match the receiver's expected setup |

Session adoption and counter-wrap comparison are specified once for all receivers before implementation; a changed session is not permission to re-arm (OQ-11). Message validation and bounded-buffer rules are shared by node tests and replay (F-VLT-23, NF-VLT-22).

**`Observation`** (camera node → control node, one per frame)

| Field | Type | Range / default |
| --- | --- | --- |
| `camera_id` | `uint8` | 0, 1, 2 |
| `frame_seq` | `uint32` | monotonic per camera, wraps |
| `t_exposure_ns` | `int64` | mid-exposure time, shared clock |
| `ball` | `{u: float32, v: float32, radius_px: float32}` or `null` | `null` = not seen |
| `spot` | `{u: float32, v: float32}` or `null` | `null` = not seen |
| `clock_offset_ns` | `int64` | last measured offset to the shared clock (F-VLT-18) |
| `synced` | `bool` | false until offset ≤ π/2 = 0.5 ms to the grandmaster (F-VLT-20, NF-VLT-24) |
| `calibration_valid` | `bool` | **required, no default** (v7, OQ-18). True only while the camera node holds a calibration it computed and accepted itself in this session, whose `calibration_id` this Observation carries, and that no pose check has found invalid. False in every other case: before the first calibration, while a calibration is retried, after a failed calibration, and from the first Observation built after a pose check reports `moved` until the node restarts (F-VLT-12: reintegration only by restart). True says nothing about the control node: it still uses the frame only with a matching validated CameraCalibration (F-VLT-44). (F-VLT-11, F-VLT-12) |

**`Target`** (control node → galvo node, one per fusion step)

| Field | Type | Range / default |
| --- | --- | --- |
| `seq` | `uint32` | monotonic, wraps |
| `control_id` | `uint8` | identifies the sending control node (F-VLT-14 deferred — field obsolete unless F-VLT-14 returns) |
| `t_source_ns` | `int64` | oldest contributing observation's exposure time; permits a source-age check even when targets keep arriving (F-VLT-22) |
| `t_place_ns` | `int64` | time at which the mirrors shall be at `mirror` (v8) |
| `t_valid_until_ns` | `int64` | expiry of this target in the shared clock; must not exceed the source-age/prediction limits of F-VLT-22 |
| `mirror` | `{x, y: float32}` | (v8, replaces `position`) commanded mirror position as a fraction of the DAC full scale, −1 … 1 (left channel = x, right = y, as the laser team's `SET`); the galvo node clamps it to `galvo_limits` (F-VLT-9) |
| `mirror_rate` | `{x, y: float32}` | (v8, replaces `velocity`) 1/s at `t_place_ns`, for interpolation (ADR-VLT-009/011) |
| `mirror_accel` | `{x, y: float32}` | (v8, replaces `acceleration`) 1/s², zero when not predicted |
| `arm_epoch` | `uint32` | incremented at every arming (ADR-VLT-007) |
| `laser_on` | `bool` | false in safe state, not armed or no valid ball state |

**`target.schema.json` (v8)** — replaces the schema file. Changed against v7: `position` / `velocity` / `acceleration` → `mirror` / `mirror_rate` / `mirror_accel` (one shared `xy` definition) and the description. `mirror` deliberately has no −1 … 1 range in the schema: F-VLT-9 requires the galvo node to *clamp* out-of-range values, and its acceptance test sends them on purpose — a range here would make the decoder reject them before the clamp is reached (as for the old `position`). NaN and ±∞ are not valid JSON; the decoder requires finite numbers.

```json
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "title": "VLT Target v1",
  "type": "object",
  "additionalProperties": false,
  "required": [
    "type", "schema_version", "session_id", "setup_revision", "seq", "purpose",
    "t_created_ns", "t_source_ns", "t_place_ns", "t_valid_until_ns",
    "mirror", "mirror_rate", "mirror_accel", "arm_epoch", "laser_on"
  ],
  "properties": {
    "type": { "const": "Target" },
    "schema_version": { "const": 1 },
    "session_id": { "type": "string", "pattern": "^[0-9a-f]{32}$" },
    "setup_revision": { "type": "string", "pattern": "^[0-9a-f]{64}$" },
    "seq": { "type": "integer", "minimum": 0, "maximum": 4294967295 },
    "purpose": { "enum": ["TRACK", "SCAN", "CHECK", "IDLE"] },
    "t_created_ns": { "$ref": "#/$defs/time" },
    "t_source_ns": { "$ref": "#/$defs/time" },
    "t_place_ns": { "$ref": "#/$defs/time" },
    "t_valid_until_ns": { "$ref": "#/$defs/time" },
    "mirror": {
      "$ref": "#/$defs/xy",
      "description": "commanded mirror position at t_place_ns, fraction of the DAC full scale; nominally -1 ... 1 (left channel = x, right = y, as the laser team's SET); the galvo node clamps to galvo_limits (F-VLT-9)"
    },
    "mirror_rate": { "$ref": "#/$defs/xy", "description": "1/s at t_place_ns, for interpolation (ADR-VLT-009/011)" },
    "mirror_accel": { "$ref": "#/$defs/xy", "description": "1/s^2 at t_place_ns; zero when not predicted" },
    "arm_epoch": { "type": "integer", "minimum": 0, "maximum": 4294967295 },
    "laser_on": { "type": "boolean" }
  },
  "$defs": {
    "time": { "type": "string", "pattern": "^-?(0|[1-9][0-9]{0,18})$" },
    "xy": {
      "type": "object",
      "additionalProperties": false,
      "required": ["x", "y"],
      "properties": { "x": { "type": "number" }, "y": { "type": "number" } }
    }
  },
  "description": "Control node -> galvo node, UDP to ports.target (default 5020), one per fusion slot in every mode (20-concept.v8.md §10, §11.1). int64 times as decimal strings in the shared clock (ns); mirror commands as a fraction of the DAC full scale (the galvo node clamps to galvo_limits, F-VLT-9, and maps linearly to DAC codes), rate 1/s, acceleration 1/s^2; all numbers finite. UTF-8 JSON <=1400 bytes."
}
```

**`GalvoStatus`** (galvo node → control node, with every applied target and at least every 50 ms; F-VLT-25; carries the shared envelope fields above)

| Field | Type | Range / default |
| --- | --- | --- |
| `seq` | `uint32` | monotonic, wraps |
| `applied_target_seq` | `uint32` or `null` | `seq` of the target currently on the output; `null` before the first |
| `t_applied_ns` | `int64` | shared-clock time the output was applied |
| `laser_on` | `bool` | actual state of the enable output |
| `laser_off_reason` | `enum` or `null` | `startup`, `not_armed`, `timeout`, `non_finite`, `clamped_invalid`, `link_error`, `kill_switch`, `safe`; `null` while on |
| `kill_switch_pressed` | `bool` | sense contact (F-VLT-30); wire open reads as pressed |
| `t_laser_change_ns` | `int64` | shared-clock time of the last laser on/off transition (F-VLT-16 action-delay window) |

**`MonitorMessage`** (any node → monitoring laptop, push only, best effort)

| Field | Type | Range / default |
| --- | --- | --- |
| `node` | `string` | `camera0..2`, `control`, `galvo` |
| `session_id` | `string` | sender's node session (rev 34) |
| `monitor_seq` | `uint32` | per sender session, +1 per MonitorMessage, wraps; gaps mark the monitor's own input incomplete (rev 34) |
| `t_ns` | `int64` | shared clock |
| `kind` | `enum` | `status`, `health`, `diagnostics`, `event`, `image`, `run_result`, `slot`, `target_record` (rev 34); `alarm` obsolete (now the event `alarm`) |
| `payload` | per kind | every kind and payload in §11.1 *MonitorMessage kinds and payloads* (rev 34); originally `status`: mode, aiming error, hit rate, clock offset, CPU, RAM; `image`: JPEG ≤ 320 × 240, base64-encoded (RFC 4648, standard alphabet, padded) in the string field `jpeg_b64`, plus `t_exposure_ns` and overlay data; `run_result`: start, end, duration, hit time, gap time, hit rate, outcome (ADR-VLT-006); `alarm`: text |

**Configuration keys** (one file per installation, read at start)

| Key | Type | Default | Valid range |
| --- | --- | --- | --- |
| `arm_mode` | — | obsolete (ADR-VLT-013: software arming only) | — |
| `arm_button_gpio` | — | obsolete (ADR-VLT-013: no arming button) | — |
| `arm_button_debounce_ms` | — | obsolete (ADR-VLT-013) | — |
| `galvo_scan_max_attempts` | `int` | 2 | 1–5 (F-VLT-13) |
| `galvo_limits` | table `{x_min, x_max, y_min, y_max}` of `float` | — (required, set at installation) | −1 … 1, min < max; enclose the cube's angle envelope with the installed galvo (F-VLT-9, v8) |
| `galvo_mirror_spacing_mm` | `float` | — (required, from the laser team's galvo set) | 1–50; fixed in the fit, not fitted (F-VLT-13, v8 rev 3) |
| `galvo_search_max_s` | `float` | 20 | 1–30; search phase limit of F-VLT-42's exception, part of the ≤ 60 s scan (F-VLT-13/42, v8 rev 3) |
| `galvo_search_step` | `float` | 0.05 [estimated] | 0.005–0.2, fraction of full scale between spiral rings and points (F-VLT-13, v8 rev 3) |
| `galvo_settle_ms` | `float` | 5 [estimated, OQ-4 step response] | 1–50; frames exposed earlier than t_place + this after a command change are not used (F-VLT-13/31, v8 rev 3) |
| `aiming_error_max_mm` | `float` | 50 | > 0 (F-VLT-26, v8) |
| `aiming_error_persist_ms` | `int` | 500 | 100–1000 (F-VLT-26, T6, v8) |
| `effect_watchdog_ms` | `int` | 500 | 100–500; other than 500 only with `profile = test` (F-VLT-42, v8) |
| `aiming_measurement` | `bool` | false | true only with `profile = test` and `dry_run = none`, else a configuration error at start; read by the control node only (F-VLT-26/31/41, ADR-VLT-029, v11) |
| `safety_fault_latch_count` | `int` | 3 | 2–10 (F-VLT-21) |
| `safety_fault_latch_window_s` | `float` | 60 | 10–600 (F-VLT-21) |
| `cube_size_mm` | `{x, y, z}` | open (OQ-3) | > 0 |
| `hit_radius_mm` | — | obsolete (ADR-VLT-005) | — |
| `rest_position_mm` | `{x, y, z}` | measured by hand once (F-VLT-7) | inside the cube |
| `ball_radius_mm` | `float` | 25 | 10–50 (measured ball) |
| `release_speed_mm_s` | `float` | 100 | 20–500 |
| `fusion_period_ms` | `float` | open (OQ-1/OQ-12) | > 0 |
| `auto_rearm_holdoff_ms` | `int` | 2000 | 500–10000 |
| `kill_switch_gpio` | `int` | open (wiring) | valid BCM pin, galvo node |
| `galvo_watchdog_s` | `float` | 1 | 1–15 (SoC limit) |
| `run_start_amplitude_mm` | `float` | 100 | > `run_end_amplitude_mm` |
| `run_end_amplitude_mm` | `float` | 50 | > 0 |
| `laser_timeout_ms` | `int` | 100 | 20–500 |
| `clock_sync_limit_ms` | `float` | 0.5 (per node, to the grandmaster) | 0.05–0.5 (rev 5: the old range up to 5 ms could relax NF-VLT-5) |
| `monitor_host` | `string` | — (absent = no monitoring) | `host:port`; port proposal 5040 (v3) |
| `monitor_image_rate_hz` | `float` | 5 | 0–5 |
| `monitor_image_size` | `{w, h}` | 320 × 240 | ≤ 320 × 240 |
| `store_images` | `bool` | false | — |
| `addresses` | table `{camera0, camera1, camera2, control, galvo}` of IPv4 strings | — (required) | all five nodes, static (NF-VLT-28) (v3) |
| `ports` | table `{observation, calibration, target, galvo_status}` of `int` | 5010, 5011, 5020, 5030 | 1024–65535, all distinct; one port per message type (§11 StateLink) (v3) |
| `calibration_timeout_s` | `float` | 10 | 1–10 (F-VLT-12: calibration at start ≤ 10 s) (v4, OQ-19) |
| `calibration_max_reprojection_px` | `float` | 0.5 | 0.1–0.5 (F-VLT-12) (v4, OQ-19) |
| `calibration_announce_period_ms` | `int` | 500 | 100–1000 (§11 interfaces: CameraCalibration every 500 ms) (v4, OQ-19) |

**File layout (v3).** One TOML file per installation, identical on every node. Shared keys stand at the top level; a node section (`[camera0]` … `[galvo]`) holds only that node's own keys: `trace_pin` (BCM pin, every node, optional) and `kill_switch_gpio` (galvo node, required). Any other key in a node section, and any unknown key, is a `ConfigError`. A key that this table marks *open* or *measured by hand* has no default and is required.

**Not part of `setup_revision` (v3).** The operational keys `dry_run`, `aiming_measurement` (v11), `record_session`, `monitor_host`, `monitor_image_rate_hz`, `monitor_image_size`, `store_images`, `log_max_mb`, `addresses`, `ports`, `calibration_timeout_s` and `calibration_announce_period_ms` (v4) and the node sections change no measured or derived data and are left out of the hash, so every node computes the same `setup_revision` and moving the laptop does not invalidate the calibrations.

F-VLT-22 requires explicit observation-age, fusion-skew, prediction-horizon, target-age and sync-status-age limits; their values and configuration keys remain open in OQ-12. F-VLT-24 checks these against one another and the configured timeout. Configurability does not relax acceptance: the demo profile must use the measured ball radius, 100/50 mm run thresholds, 100 ms target-loss timeout and ≤ 1 ms clock bound; other values are test profiles, not evidence of NF-VLT-1 compliance.

**Reference data set** (NF-VLT-21) — one folder in the repository

- frames per camera as lossless images, named by `camera_id` and `frame_seq`, with `t_exposure_ns`;
- `annotations` file: per frame `camera_id`, `frame_seq`, `t_exposure_ns`, `ball` `{u, v, radius_px}` or `null`, `spot` `{u, v}` or `null`, `laser_on` `bool`, `case` (`resting`, `swing`, `no_ball`, `laser_off`); per resting position `position_mm` `{x, y, z}` measured by hand; per swing the run boundaries;
- the camera calibration used during recording;
- recording date and setup description (camera model, ball, background, laser, lighting).

Additions from ADR-VLT-005/006: aiming-error and hit references derived with the ADR-VLT-005 geometry, moving-position reference times, explicit release/end markers and the scoring rule for gaps. Replay fault schedules record delivery order/times, restart sessions and clock/sync changes without changing the original annotations (NF-VLT-22).

**Calibration files**

- `marker_map`: marker dictionary, marker size, and per marker ID the cube coordinates of its corners (measured once when the frame is built; ADR-VLT-012).
- `camera_calibration` per camera (written automatically at start): intrinsic matrix (3 × 3), distortion coefficients, rotation (3 × 3) and translation (3) into cube coordinates, image size, number of markers used, date, residual error.
- `galvo_calibration` (written by the scan): parameters of the physical galvo model (galvo origin, mirror spacing, scale and offset per axis), the command envelope of the cube (checked against `galvo_limits`, F-VLT-9; v8: the limits themselves are configuration, the file is kept by the control node only), number of scan points, date, residual error.

Shared metadata (F-VLT-24): file schema version, `setup_revision`, coordinate convention and units; camera files additionally bind `camera_id` and calibrated image mode (resolution/crop). Configuration defines the expected metadata; the setup revision changes when calibration or a relevant setup parameter changes. Physical changes are detected by the pose check (F-VLT-12) and the arming check (F-VLT-31), not by the setup revision.

## 11. Architecture & Vertical Slices

_Written after Gate 1 (2026-11-12), rev 24; simulators reorganised in rev 25; transactions rebuilt in rev 26. Language: Python 3 on every node (ADR-VLT-023). Everything in this section is design we choose ([L] p. 287, architecture contents p. 290); it changes no requirement in §3–§10. Values marked **(Gate 2)** were proposals; the team approved them at Gate 2 (2026-11-19). The camera-team groundwork (ADR-VLT-016/017/020/021/022, accepted at Gate 2) is kept in §11.1–§11.6 below and is used by the module specifications. Its requirement change requests were approved at Gate 2 and applied to §3–§5 in rev 32 (*Requirement change requests* below)._

### Module overview & tree

Code root `src/` (project root, `00-build.md`), one subfolder per node type plus the shared package, the simulators and the tests (NF-VLT-14). One module = one file = one class = one responsibility; exception: `galvo/sim_galvo_hw.py` holds the three small galvo hardware simulators. **Simulator naming (rev 25):** a *node simulator* `<Node>NodeSim` replaces a whole node at the network boundary and lives in `sim/`; a *hardware simulator* `Sim<Driver>` replaces one hardware driver inside a real node, has the same interface as that driver and lives in the folder of the node that uses it (`camera/`, `galvo/`; `common/` for the clock). Production modules never import a simulator; the node main receives the driver or its simulator in its constructor. Every node runs the same repository version and imports `common`, so the replay tests (NF-VLT-22) run exactly the code the nodes run.

```
src/
  pyproject.toml                 one installable project, entry points per node
  common/                        shared by every node (no hardware access)
    messages.py        MessageCodec       schemas, encode/decode, field checks (F-VLT-23)
    sequence.py        SequenceTracker    sender session adoption, uint32 wrap order, duplicates (F-VLT-23)
    udp_link.py        StateLink          UDP state channel: send, drain-latest, no queue (NF-VLT-27)
    clock_status.py    ClockStatus        shared-clock reads, sync state and age from ptp4l (F-VLT-18/20, NF-VLT-24)
    config.py          Config             installation config: load, ranges, cross-field limits (F-VLT-24)
    setup_identity.py  SetupIdentity      setup_revision hash, calibration-file binding (F-VLT-24)
    geometry.py        CubeGeometry       cube volume, clamp, distance point ↔ line, outside-cube test (F-VLT-6/9/26)
    camera_model.py    CameraModel        projection, back-projection rays, distortion (F-VLT-3/6/12)
    galvo_model.py     GalvoModel         cube point ↔ mirror command, beam line, fit; control node only (F-VLT-5/6/13, v8)
    event_log.py       EventLog           bounded, non-blocking JSON-lines log in a writer process (F-VLT-29)
    monitor_link.py    MonitorLink        best-effort push to the laptop in a sender process, incl. the mirror stream (NF-VLT-6/7/8, rev 29)
    trace_pin.py       TracePin           GPIO trace pulses at stage boundaries and the PTP full-second mark for the logic analyzer (NF-VLT-29, NF-VLT-5, rev 29)
    node_health.py     NodeHealth         CPU, RAM, version, setup, clock values for the health overview (F-VLT-37, NF-VLT-19)
    rt_loop.py         RtLoop             periodic loop on the shared clock, or frame-paced (camera, v4): RT priority, core pinning, GC control, WCET high-water marks (NF-VLT-33, ADR-VLT-023)
    sim_clock.py       SimClock           hardware simulator for ClockStatus: settable shared/monotonic time, offset, sync loss, clock steps (NF-VLT-22)
  camera/                        camera node (one process for the loop, one for the pose check)
    frame_source.py    FrameSource        picamera2 capture, exposure lock, timestamp mapping, row timing (F-VLT-1, ADR-VLT-020)
    detector.py        Detector           ball disc and laser spot in one frame (F-VLT-1/2, NF-VLT-17)
    calibrator.py      Calibrator         start-up calibration from the frame markers (F-VLT-12)
    pose_checker.py    PoseChecker        pose check every 1 s in a low-priority process (F-VLT-12)
    marker_map.py      MarkerMap          marker map of the installation: ArUco IDs, planes, measured corners in cube mm (F-VLT-12, v4)
    camera_node.py     CameraNode         node main: ground state, loop, Observation and CameraCalibration out (F-VLT-1/17/28)
    sim_camera.py      SimFrameSource     hardware simulator for FrameSource: frames rendered from a Scenario or played from the reference data set, each delivered at its readout time (v6); image-level faults (NF-VLT-22)
  control/                       control node (one RT process)
    validity_gate.py   ValidityGate       per-camera latest observation, age/skew/sync/setup checks, camera status (F-VLT-11/20/22)
    triangulator.py    Triangulator       motion-compensated multi-ray triangulation and plausibility (F-VLT-3/27)
    predictor.py       Predictor          constant-acceleration Kalman filter, prediction to t_place (F-VLT-4, ADR-VLT-011)
    target_builder.py  TargetBuilder      Target with t_place, expiry, laser request, purpose, arm epoch (F-VLT-5/8/22)
    effect_supervisor.py EffectSupervisor spot 3D, aiming error, hit, outside-cube, spot-while-off, F-VLT-42 watchdog (F-VLT-6/16/26/42)
    run_scorer.py      RunScorer          rest position, release, end, hit rate, run result (F-VLT-7)
    mode_machine.py    ModeMachine        operating modes, arming rule, safety faults, latch, galvo-scan attempts (F-VLT-8/11/21/28/35/41)
    galvo_calibration.py GalvoCalibration galvo scan, model fit, arming check (F-VLT-13/31)
    session_recorder.py SessionRecorder   bounded image-free recording of loop inputs and decisions (F-VLT-32)
    chain_stats.py     ChainStats         per-stage and end-to-end delay statistics (F-VLT-39)
    control_node.py    ControlNode        node main: one fusion slot per period, wiring of the modules above
  galvo/                         galvo node (two RT processes: output loop and laser guard)
    target_guard.py    TargetGuard        target acceptance, expiry, 100 ms local timeout (F-VLT-10/22)
    laser_policy.py    LaserPolicy        laser request from target, epoch blocking, dry run (F-VLT-8/21/33)
    output_stream.py   OutputStream       ALSA/I2S block writer, interpolation, underrun detection (F-VLT-5/15)
    laser_guard.py     LaserGuard         sole owner of the laser-enable GPIO and the kill-switch sense (F-VLT-15/30, NF-VLT-16/25)
    hw_watchdog.py     HwWatchdog         on-chip watchdog, fed only while both galvo processes are alive (NF-VLT-30)
    galvo_node.py      GalvoNode          node main: output loop, GalvoStatus out (F-VLT-25/28)
    sim_galvo_hw.py    SimOutputStream, SimGpio, SimWatchdog   hardware simulators for OutputStream, the laser-enable / kill-switch pins and HwWatchdog (NF-VLT-22)
  monitor/                       monitoring laptop
    monitor_server.py  MonitorServer      receive pushes, keep latest per node, flag stale nodes, serve the dashboard (F-VLT-34/37/40, NF-VLT-11)
    plausibility.py    PlausibilityChecker  cross-node checks on the mirror stream → incidents (debugging only, no safety role, rev 29)
    overlay.py         FusedOverlay       control state per camera image: fused ball, aim point, spot projected into the image (F-VLT-38, v9)
    chain.py           LaptopChain        the control node's ChainStats fed from the mirror stream and slot records (F-VLT-39, v9)
    dashboard/index.html  static page     one page, no external files: live view, health overview, overlays, chain statistics, incident list (F-VLT-34/37/38/39, v6)
  sim/                           node simulators, shared scenario and replay
    scenario.py        Scenario           ground truth over time: ball, laser, spot, calibrations; synthetic or from the reference data set (NF-VLT-21/22)
    camera_node_sim.py CameraNodeSim      node simulator: Observation + CameraCalibration over UDP; message-level faults (NF-VLT-31)
    galvo_node_sim.py  GalvoNodeSim       node simulator: receives Targets, answers GalvoStatus, never drives a laser (NF-VLT-31)
    control_node_sim.py ControlNodeSim    node simulator: sends scripted Targets (NF-VLT-31)
    replay.py          Replay             feeds reference data / session recordings with a simulated clock and fault schedule (NF-VLT-21/22, F-VLT-32)
    lockstep.py        Lockstep           steps simulators and the control node on one SimClock; in-memory links (NF-VLT-22/31, v7)
    s1_world.py        build_world        S1 skeleton on one PC: cameras → control → galvo stand-in; S1 scenarios (v7)
    fault_injector.py  FaultInjector      test profile only: runs a local fault schedule on a node (SIGSTOP, netem, clock step, PTP stop, output starvation) and logs each injection (NF-VLT-23/29/34, rev 29)
  bench/                         test-bench tools on the laptop (rev 29)
    capture.py         BenchCapture       Saleae Logic 8 capture through the Logic 2 automation API, wiring profile A/B, CSV export (NF-VLT-29)
    trace_merge.py     TraceMerge         merges analyzer CSV, monitor session file and node logs into one timeline; end-to-end and per-stage times, π check (NF-VLT-29, NF-VLT-5, NF-VLT-18)
  tests/                         unit, contract and replay tests (registered in test_tooling.md by synthesis)
deploy/                          node image and setup scripts (NF-VLT-13/28, registered in deployment.md by synthesis)
```

### Vertical slices

| Slice | Name | Delivers (requirements) | Depends on | Acceptance |
| --- | --- | --- | --- | --- |
| S1 | Walking skeleton, hardware-free | F-VLT-3, F-VLT-4, F-VLT-23, NF-VLT-14, NF-VLT-22, NF-VLT-27; partial F-VLT-5 (GalvoNodeSim), NF-VLT-31 (camera and galvo node simulators) | — | Synthetic swing (Scenario) from three CameraNodeSims → ControlNode → GalvoNodeSim on one PC with SimClock: fused positions within the F-VLT-3 limits, predicted aim within the F-VLT-4 limits, every injected malformed/duplicate/old message rejected (contract tests). Proves the core loop end to end. |
| S2 | Camera node on hardware | F-VLT-1, F-VLT-2, F-VLT-17, F-VLT-18 (node side), F-VLT-43, NF-VLT-5, NF-VLT-17, NF-VLT-24 | S1, S7 | First the camera node on SimFrameSource (rendered and recorded frames, image-level faults) on a PC; then one real camera node with PTP feeds the S1 control node: Observations schema-valid at the profile frame rate, exposure-time mapping from the sensor timestamp checked coarsely (per-camera time offset estimated from the triangulation residual of the swinging ball; no optical test), detection stage high-water mark measured; bench checks R-1 and R-2 (camera part) reported. Camera restart rejoins without other restarts. |
| S3 | Galvo node, safe output chain | F-VLT-5, F-VLT-9, F-VLT-10, F-VLT-15, F-VLT-19, F-VLT-25, F-VLT-30, NF-VLT-3, NF-VLT-16, NF-VLT-25, NF-VLT-30; NF-VLT-31 (control node simulator) | S1, S7 | First the galvo node on ControlNodeSim with SimOutputStream, SimGpio and SimWatchdog (clamp, timeout, epoch, kill-switch and hang tests without hardware); then ControlNodeSim targets drive the real mirrors; logic-analyzer tests (laser-enable line) of F-VLT-10/15/30, NF-VLT-16/25/30 pass; clamp tests pass; GalvoStatus within 50 ms; bench check R-2 (galvo part) over 10 min reported. |
| S4 | Calibration and setup | F-VLT-12, F-VLT-13, F-VLT-24, F-VLT-31, F-VLT-44, NF-VLT-21, NF-VLT-32 | S2, S3 | Full installation: cameras calibrate at start ≤ 10 s with ≤ 0.5 px; galvo scan ≤ 60 s; arming check ≤ 1 s; setup mismatch refused with diagnostic; reference data set recorded and annotated. |
| S5 | Modes and safety | F-VLT-8, F-VLT-11, F-VLT-16, F-VLT-20, F-VLT-21, F-VLT-22, F-VLT-26, F-VLT-27, F-VLT-28, F-VLT-29, F-VLT-35, F-VLT-41, F-VLT-42 | S4 | FaultInjector (test profile) and the physical injection kit ready (§11.7). Every reaction-matrix row (NF-VLT-34) injected once on the real setup with the expected reaction and log; mode sequence only along the §11 state machine; replay tests for every boundary of §11.2. |
| S6 | Aiming error, runs and scoring | F-VLT-6, F-VLT-7 | S5 | Reference data set replay: aiming error within 5 mm of the reference; run start/end and hit rate per F-VLT-7 acceptance. |
| S7 | Monitoring and operation | F-VLT-18 (display), F-VLT-32, F-VLT-33, F-VLT-34, F-VLT-37, F-VLT-38, F-VLT-39, F-VLT-40, NF-VLT-6, NF-VLT-7, NF-VLT-8, NF-VLT-11 | S1 | **Built right after S1, before S2 (rev 29)**, against the node simulators, so the monitor is the debugging tool of every later integration step (§11.7); views of data that later slices deliver (modes and safety S5, run results S6) are accepted with those slices. Mirror stream, plausibility checks and incident list work against the simulators; SessionRecorder records. Dashboard shows every F-VLT-34/37 field; stale node flagged; laptop unplugged/stalled changes nothing in the loop (timing identical within measurement noise); traffic ≤ 20 Mbit/s; recorded session replays to the same decisions; both dry runs. |
| S8 | Deployment and acceptance | NF-VLT-1, NF-VLT-2, NF-VLT-9, NF-VLT-10, NF-VLT-12, NF-VLT-13, NF-VLT-15, NF-VLT-18, NF-VLT-19, NF-VLT-20, NF-VLT-23, NF-VLT-26, NF-VLT-28, NF-VLT-29, NF-VLT-33, NF-VLT-34, NF-VLT-35 | S6, S7 | Nodes set up from scratch by script; 10-min runs with monitoring off and at maximum; T1 p99 ≤ 45 ms and the maxima of T3, T6, T8 and all fault reactions measured independently; fault campaign with ≥ 10 injections per matrix row; 80 % hit rate with three cameras and every camera pair. |

### Module specifications

Pseudocode is Python with type hints. `Ns = int` (shared-clock nanoseconds, int64), `MonoNs = int` (local `CLOCK_MONOTONIC_RAW` nanoseconds, never corrected by the clock synchronization), `Mm = float`, `Px = float`. `Vec3 = tuple[Mm, Mm, Mm]`. Errors are exceptions only at start-up; inside a loop a rejected input is a return value, never an exception that leaves the loop.

#### common/messages.py — MessageCodec

- **Responsibility:** the binding wire format of every loop message: UTF-8 JSON, one message per UDP datagram, ≤ 1400 bytes (Observation, CameraCalibration, Target, GalvoStatus) or ≤ 60 000 bytes (MonitorMessage), int64 values as decimal strings, binary data (MonitorMessage images) as base64 strings, `schema_version` 1. Decoding checks type, version, required fields, ranges and finiteness; it never raises. A MonitorMessage from a `node` outside `camera0..2`, `control`, `galvo` is `Rejected('sender')`. Node loops decode with `expected` (any other type is `Rejected('field')`); the monitoring laptop, which receives MonitorMessages and the mirror stream on one port, decodes with `expected=None`, by the `type` field (v3).
- **Traces to:** F-VLT-23, F-VLT-24, F-VLT-25, NF-VLT-27

```python
class Purpose(Enum): TRACK; SCAN; CHECK; IDLE            # Target.purpose, schema addition (see §11.1)
@dataclass(frozen=True) class Observation: ...            # fields of §10 + camera-observation.schema.json + t_readout_ns, t_detected_ns, t_sent_ns (F-VLT-39)
@dataclass(frozen=True) class CameraCalibration: ...      # camera-calibration.schema.json
@dataclass(frozen=True) class Target: ...                 # fields of §10 + session_id, setup_revision, schema_version, purpose: Purpose, t_created_ns: Ns
@dataclass(frozen=True) class GalvoStatus: ...            # fields of §10 + session_id, setup_revision, schema_version, sync: SyncState
@dataclass(frozen=True) class MonitorMessage: ...         # §10
class Rejected(NamedTuple): reason: str                   # 'format' | 'version' | 'field' | 'non_finite' | 'size' | 'sender'
class MessageCodec:
    def encode(self, msg: Observation | CameraCalibration | Target | GalvoStatus | MonitorMessage) -> bytes  # raises ValueError if > size limit
    def decode(self, data: bytes, expected: type | None = None) -> Message | Rejected   # None = by `type` (laptop, v3)
```

#### common/sequence.py — SequenceTracker

- **Responsibility:** per sender: adopt a new `session_id`, order `uint32` sequence numbers with wrap (n newer than last iff 0 < (n − last) mod 2³² < 2³¹), reject duplicates, older and half-range values. A new session is reported, never treated as permission to re-arm. A session the sender has left is retired (the last 8 per sender are kept): a late datagram from a retired session is `OLDER`, never a new session, so a datagram from before a restart cannot overwrite newer state (v3).
- **Traces to:** F-VLT-17, F-VLT-23, F-VLT-25

```python
class Verdict(Enum): NEWER; NEW_SESSION; DUPLICATE; OLDER; INVALID
class SequenceTracker:
    def check(self, sender: str, session_id: str, seq: int) -> Verdict   # state updated only on NEWER / NEW_SESSION
    def session_of(self, sender: str) -> str | None
```

#### common/udp_link.py — StateLink

- **Responsibility:** state-message channel on one UDP socket: non-blocking send (a full socket buffer drops the message and counts it), and `drain()` that reads every pending datagram, decodes and sequence-checks it, and keeps only the newest valid one per sender. **One link carries one message type on its own port (v3):** a node that receives several types binds one link per type (control node: Observation, CameraCalibration, GalvoStatus; galvo node: Target; ports from `ports` in §10, table in §11.1), because a drain consumes every pending datagram and would otherwise discard the other type. The links of one node share one SequenceTracker; a CameraCalibration carries no sequence number and is accepted only if its `session_id` equals the session the same sender's Observations adopted (any session before the first Observation). Receivers identify the sender from the message (`camera_id`, the type, `node`), never from the source address or port. No queue grows across calls; the socket receive buffer is sized to ≤ 2 periods of traffic so a burst is dropped by the kernel, not processed late.
- **Traces to:** F-VLT-23, NF-VLT-27, NF-VLT-28

```python
class StateLink:
    def __init__(self, bind: tuple[str, int], peers: dict[str, tuple[str, int]], codec: MessageCodec, seq: SequenceTracker, rcvbuf_bytes: int)
    def send(self, peer: str, msg: Message) -> bool                     # False = dropped
    def drain(self, expected: type, now: Ns) -> DrainResult             # DrainResult(latest: dict[sender, Message], rejected: Counter[str], new_sessions: list[str])
    # rejected reasons: the codec's, plus 'duplicate', 'older', 'invalid_seq', 'session' (CameraCalibration of another session)
    def close(self) -> None
    local_addr: tuple[str, int]; send_drops: int
```

#### common/clock_status.py — ClockStatus

- **Responsibility:** read the shared clock (`CLOCK_REALTIME`, disciplined by `ptp4l` with software timestamping, grandmaster = control node, ADR-VLT-002) and the local monotonic clock; poll `ptp4l` over its management socket every 20 ms in a helper process and publish offset, state and poll time through shared memory. `synced` is true only if |offset| ≤ `clock_sync_limit_ms` (0.5 ms) and the status is younger than `sync_status_max_age_ms` (100 ms). No other time service runs (NF-VLT-28).
  It also reads the local `CLOCK_BOOTTIME`, the clock of libcamera's `SensorTimestamp`, so that FrameSource can map sensor timestamps to the shared clock (v4).
- **Traces to:** F-VLT-18, F-VLT-20, F-VLT-22, F-VLT-43, NF-VLT-5, NF-VLT-20, NF-VLT-24

```python
class SyncState(NamedTuple): synced: bool; offset_ns: int; status_age_ns: int
class ClockStatus:
    def now(self) -> Ns                       # shared clock
    def mono(self) -> MonoNs                  # local timeouts only
    def boottime(self) -> int                 # local CLOCK_BOOTTIME — sensor timestamps only, never timeouts (v4)
    def sync(self) -> SyncState               # read from shared memory, never blocks; never polled = not synced
    def start(self) -> None                   # starts the helper: one long-lived interactive `pmc` (v3)
    def stop(self) -> None
```

#### common/config.py — Config

- **Responsibility:** load the installation's configuration file (TOML, one per installation, read once at start; ADR-VLT-014), check each key's type and range (§10 table plus the keys of §11.2), and the cross-field rules: observation age + placement lead ≤ prediction horizon; target expiry ≤ `laser_timeout_ms`; `run_start_amplitude_mm` > `run_end_amplitude_mm`; demo profile values fixed (§10). Invalid configuration → `ConfigError` with the key and rule; the node stays in its ground state with the laser off and logs the diagnostic.
- **Traces to:** F-VLT-24, F-VLT-33, F-VLT-41, NF-VLT-10

```python
class ConfigError(Exception): key: str; rule: str
class Config:
    @staticmethod
    def load(path: Path, node: str) -> "Config"         # raises ConfigError
    @staticmethod
    def parse(data: dict, node: str) -> "Config"        # same checks on an already-read table (tests, v3)
    def get(self, key: str) -> Any                      # KeyError for a key that does not exist
    def setup_items(self) -> dict                       # the shared keys that enter setup_revision (§10, v3)
    node: str
    profile: Literal['demo', 'test']; dry_run: Literal['none', 'laser_disabled', 'galvo_disabled']; record_session: bool
    aiming_measurement: bool                                              # v11: only with profile 'test' and dry_run 'none'
```

#### common/setup_identity.py — SetupIdentity

- **Responsibility:** compute `setup_revision` = SHA-256 (64 hex digits, as in the schema) of the canonical manifest: configuration (without per-node keys), marker map, camera profile — the marker map and the profile enter only as content to hash; parsing the marker geometry is the camera node's MarkerMap (v4); load and check calibration files (schema version, `setup_revision`, units/convention, `camera_id`, image mode, finite values) and give each a `calibration_id` = hash of its content.
- **Traces to:** F-VLT-24

```python
class SetupError(Exception): file: str; reason: str
class SetupIdentity:
    def __init__(self, config: Config, marker_map: Path, camera_profile: Path)
    revision: str
    profile_id: str                                                                      # from the camera profile (v3)
    @classmethod
    def calibration_id(cls, cal: CameraCalibration) -> str                              # hash of the content without session_id and calibration_id (v3)
    def load_camera_calibration(self, path: Path, camera_id: int) -> CameraCalibration    # raises SetupError
    def load_galvo_calibration(self, path: Path) -> GalvoModel | None                    # None = missing; raises SetupError if corrupt; control node only (v8)
    def store(self, path: Path, data: CameraCalibration | GalvoModel) -> str              # writes atomically, returns calibration_id
```

#### common/geometry.py — CubeGeometry

- **Responsibility:** the cube volume in cube coordinates (§2): contains, clamp to the volume, signed distance outside the volume, distance from a point to a line.
- **Traces to:** F-VLT-6, F-VLT-9, F-VLT-26

```python
class CubeGeometry:
    def __init__(self, size: Vec3)                  # cube_size_mm (OQ-3, ADR-VLT-026: 400 × 400 × 400)
    def contains(self, p: Vec3) -> bool
    def clamp(self, p: Vec3) -> Vec3
    def outside_distance(self, p: Vec3) -> Mm        # 0 inside
    def point_line_distance(self, p: Vec3, origin: Vec3, through: Vec3) -> Mm
```

#### common/camera_model.py — CameraModel

- **Responsibility:** pinhole model with Brown distortion for one camera from a `CameraCalibration`: project a cube point to pixels, undistort a pixel and return the ray in cube coordinates, intersect a ray with a sphere.
- **Traces to:** F-VLT-3, F-VLT-6, F-VLT-12, F-VLT-27

```python
class Ray(NamedTuple): origin: Vec3; direction: Vec3       # unit direction
class CameraModel:
    def __init__(self, cal: CameraCalibration)
    def project(self, p: Vec3) -> tuple[Px, Px]
    def ray(self, u: Px, v: Px) -> Ray
    def near_sphere_hit(self, ray: Ray, centre: Vec3, radius: Mm) -> Vec3 | None
```

#### common/galvo_model.py — GalvoModel

- **Responsibility:** physical two-mirror model (galvo origin, mirror spacing, scale and offset per axis, ADR-VLT-012) in **mirror commands** (fraction of the DAC full scale, the unit of the Target, v8): cube point → command; beam line for a command pair; the command envelope of the cube (used to check `galvo_limits`, F-VLT-9); fit from scan points (Gauss–Newton, NumPy only). The fitted per-axis scale and sign replace a fixed full-scale angle. A linear initialization from ≥ 6 (command, spot) pairs on ≥ 2 planes (DLT, the galvo as a camera in reverse) gives the starting model of the fit, so no hand-measured pose is needed (rev 3). The mirror spacing is fixed from `galvo_mirror_spacing_mm`, not fitted. **Owner: control team; used by the control node only (v8)** — the galvo node converts commands to DAC codes linearly.
- **Traces to:** F-VLT-5, F-VLT-6, F-VLT-13, NF-VLT-32

```python
class GalvoModel:
    origin: Vec3; params: np.ndarray; envelope: tuple[float, float, float, float]   # x/y angle limits of the cube (rad)
    @staticmethod
    def initial(points: list[tuple[tuple[float, float], Vec3]], spacing_mm: Mm) -> "GalvoModel"   # v8 rev 3: DLT, ≥ 6 points on ≥ 2 planes
    def command(self, p: Vec3) -> tuple[float, float]             # v8: replaces angles(); clipped to the envelope
    def beam(self, cx: float, cy: float) -> Ray                   # v8: takes commands
    # v8: samples() dropped — the galvo node maps commands to DAC codes linearly (OutputStream)
    @staticmethod
    def fit(points: list[tuple[tuple[float, float], Vec3]], initial: "GalvoModel") -> tuple["GalvoModel", Mm]   # model, RMS residual
```

#### common/event_log.py — EventLog

- **Responsibility:** non-blocking local log: the loop puts an event (shared time, local time, kind, fields) into a bounded `multiprocessing` queue with `put_nowait`; a writer process appends JSON lines. Full queue → event dropped and a drop counter logged later. File size per session bounded (`log_max_mb`, default 50); at the bound only mode and safety events are still written.
- **Traces to:** F-VLT-29, F-VLT-40, NF-VLT-6

```python
class EventLog:
    def __init__(self, path: Path, clock: ClockStatus, max_mb: float, queue_len: int = 1024)
    def event(self, kind: str, **fields) -> None        # never blocks
    dropped: int
```

#### common/monitor_link.py — MonitorLink

- **Responsibility:** push monitoring data to the laptop: the loop calls `push()` (bounded queue, `put_nowait`, drop on full); a sender process encodes and sends UDP datagrams to `monitor_host`. Mode and safety events (mode change, safe state, latch, alarm, kill switch) are sent at once; every 1 s the node also sends a bounded diagnostics summary (active latch and cause, reason not armed, the last 20 diagnostics and alarms with counts since node start), so a laptop that connects late shows them within 2 s (F-VLT-40). **Mirror stream (rev 29, §11.7):** every loop message the node sends (Observation, CameraCalibration, Target, GalvoStatus) is sent a second time, as the same encoded bytes, to the laptop; the control node adds one slot record per fusion slot (receive stamps of the drained messages, discarded messages with reason, messages used, ball state, prediction, mode, laser request), the galvo node one record per received Target (receive stamp, accepted or rejected with reason, t_applied); events (fault reaction, injection, latch, mode change) go out at once. The mirror stream is always on while `monitor_host` is set, also in the demo, so that test and demo have the same timing (probe effect, [L] p. 282); the nodes never check whether the laptop is present and behave identically without it. Nothing waits: `put_nowait` into the bounded queue, drop and count when full; the sender process (cores 0–1) uses a non-blocking socket (MSG_DONTWAIT), ignores and counts send errors, never retries. The laptop's address is resolved by normal ARP (no static entry), so with the laptop absent the sender's kernel drops the datagrams instead of the switch flooding them to every port (NF-VLT-20). Periodic data is rate-limited (status ≤ 20 Hz per node, images ≤ `monitor_image_rate_hz` at ≤ 320 × 240 JPEG ≤ 30 kB, base64-encoded ≤ 40 kB, so the message stays ≤ 60 000 bytes; a larger image is re-encoded at lower quality or dropped and counted), so the total stays ≤ 20 Mbit/s. Without `monitor_host` the sender is not started. No message is received from the laptop. Kinds, rates and payloads: §11.1 *MonitorMessage kinds and payloads* (rev 34, proposed).
- **Traces to:** NF-VLT-6, NF-VLT-7, NF-VLT-8, NF-VLT-10, NF-VLT-11, F-VLT-30, F-VLT-40

```python
class MonitorLink:
    def __init__(self, config: Config, node: str, clock: ClockStatus, session_id: str,
                 queue_len: int = 256, diagnostics_period_s: float = 1.0)   # session_id: the node session, for the envelope (v3)
    def push(self, kind: str, payload: dict | bytes) -> None   # never blocks; bytes = mirror copy, sent unchanged
    dropped: Counter[str]     # 'kind' | 'rate' | 'size' | 'queue_full' (v3)
    send_errors: int
    def close(self) -> None
```

#### common/node_health.py — NodeHealth

- **Responsibility:** sample CPU (average over 1 s), RAM, software version (git commit of the deployed tree), setup revision, clock state, loop high-water marks and drop counters, once per second, outside the loop process.
- **Traces to:** F-VLT-37, NF-VLT-19, NF-VLT-33

```python
class NodeHealth:
    def __init__(self, clock: ClockStatus, setup_revision: str, version: str | None = None)   # None = git commit of the tree (v3)
    def sample(self) -> dict      # pushed as MonitorMessage kind='health' (§11.1); keys: software_version, setup_revision,
                                  # node_start_ns, clock {synced, offset_ns, steps, stopped, freq_ppb}, cpu_percent,
                                  # ram_percent, ram_mb; the node fills rates_hz, dropped, rejected, loops (v3)
```

#### common/rt_loop.py — RtLoop

- **Responsibility:** run a callback periodically, aligned to the shared clock (or, for the galvo output, paced by the ALSA buffer); set `SCHED_FIFO` priority and pin the process to one core; disable automatic garbage collection and run `gc.collect(0)` only in the slack after a callback; record per-callback execution time and wake-up lateness as high-water marks and histograms (ADR-VLT-023). A period overrun is counted, never queued: the next slot is the next grid point. With a TracePin the loop gives the 1 ms mark at every full shared-clock second, at that second (v3).
  **Frame-paced form (v4, camera node):** `run_paced` calls `wait()` for the next input (a camera frame; `None` = nothing yet, `StopIteration` = input ended) and runs `step` at once. There is no grid and no lateness; the execution time covers `step` only, not the wait; a step longer than `period_ns` (the profile's maximum frame period) counts as an overrun. The TracePin second mark comes after the first step of each full shared-clock second, so up to one frame late (finding A-9).
- **Traces to:** NF-VLT-18, NF-VLT-19, NF-VLT-33, ADR-VLT-009

```python
class RtLoop:
    def __init__(self, clock: ClockStatus, period_ns: int, phase_ns: int, priority: int, cpu: int | None,
                 trace_pin: TracePin | None = None, sleep: Callable[[int], None] | None = None)   # sleep: SimClock in tests (v3)
    def run(self, step: Callable[[int, Ns], None], max_slots: int | None = None) -> None   # step(slot_index, t_slot); forever unless max_slots
    def run_paced(self, wait: Callable[[], T | None], step: Callable[[int, T], None],
                  max_steps: int | None = None) -> None                                 # frame-paced form, camera node (v4)
    stats: LoopStats    # wcet_hwm_ns, late_hwm_ns, overruns, slots, exec_hist, late_hist (100 bins of period/100 + one ≥ period),
                        # rt_priority_set, cpu_pinned — a failure to get SCHED_FIFO or the core is reported here, not raised (v3)
```

#### camera/frame_source.py — FrameSource

- **Responsibility:** configure picamera2 for profile VLT-CAM-1 (ADR-VLT-020): low-resolution stream for detection, bounded auto exposure/gain/white balance for ≤ 5 s, then lock until restart; keep one frame buffer (newest complete frame, never a backlog). Map the sensor timestamp (`SensorTimestamp`, local `CLOCK_BOOTTIME`, start of exposure of the first row) to the shared clock through `ClockStatus.boottime()` read next to `now()` (v4): `t_exposure_ns` = shared(sensor_ts + exposure/2 + row_time × rows/2), with `row_time` from the sensor mode's line length and pixel rate reported by libcamera (ADR-VLT-020; no optical test). Provide per-row exposure time for rolling-shutter rectification.
- **Traces to:** F-VLT-1, F-VLT-12, F-VLT-39, F-VLT-43, NF-VLT-17, ADR-VLT-020

```python
class Frame(NamedTuple): seq: int; image: np.ndarray; t_exposure_ns: Ns; t_readout_ns: Ns; exposure_us: int; analogue_gain: float
class FrameSource:
    def __init__(self, profile: dict, clock: ClockStatus)
    def start(self) -> None                          # raises CameraError (no camera, wrong mode)
    def next_frame(self, timeout_ms: int) -> Frame | None
    def row_time_ns(self, v: Px) -> int              # exposure time offset of image row v vs. frame mid
    def full_frame(self) -> np.ndarray               # for calibration and pose check only
```

#### camera/detector.py — Detector

- **Responsibility:** find the ball disc (matte white, against grey background: threshold on luma, largest round component, centre and radius by moments; inside the enlarged marker outlines a bright pixel counts only where its luma differs from a reference image of the static scene, taken from the newest start-up calibration frame and updated outside the found ball, ADR-VLT-028) and the laser spot (red, small, saturated: red-channel excess, brightest compact blob; may lie inside the ball disc) in one frame, vectorised NumPy/OpenCV only. Return the sample time of each from its row. Rectify both positions to frame-mid time using the row time (rolling shutter).
- **Traces to:** F-VLT-1, F-VLT-2, NF-VLT-17, ADR-VLT-020, ADR-VLT-023, ADR-VLT-028

```python
class Detection(NamedTuple): ball: tuple[Px, Px, Px] | None; spot: tuple[Px, Px] | None; t_ball_sample_ns: Ns | None; t_spot_sample_ns: Ns | None
class Detector:
    def __init__(self, profile: dict)
    def set_marker_regions(self, polygons: list[np.ndarray], reference: np.ndarray) -> None   # after each start-up calibration (ADR-VLT-028)
    def detect(self, frame: Frame, row_time: Callable[[Px], int]) -> Detection
```

#### camera/calibrator.py — Calibrator

- **Responsibility:** at start: detect ArUco markers of the marker map on full frames, collect ≥ 4 markers on ≥ 2 planes (ADR-VLT-020 proposal), estimate intrinsics (initial guess from the profile) and pose with `cv2.calibrateCamera` / `solvePnP`, accept only reprojection error ≤ 0.5 px, within ≤ 10 s.
- **Traces to:** F-VLT-12, F-VLT-24

```python
class CalibrationFailed(Exception): reason: str        # 'too_few_markers' | 'residual' | 'timeout'
class Calibrator:
    def __init__(self, marker_map: MarkerMap, profile: dict, camera_id: int)
    def calibrate(self, frames: Iterator[np.ndarray], deadline: MonoNs) -> CameraCalibration    # raises CalibrationFailed
```

#### camera/pose_checker.py — PoseChecker

- **Responsibility:** in a separate low-priority process, once per `pose_check_period_s` (1 s): detect the visible markers and compute their reprojection error against the current calibration; > `pose_check_max_error_px` (2 px) → `moved`. The camera node then reports itself not calibrated — `calibration_valid` false in every following Observation (v7, OQ-18), so no Observation counts (F-VLT-11) — and logs the diagnostic until restart.
- **Traces to:** F-VLT-12

```python
class PoseChecker:
    def check(self, image: np.ndarray, cal: CameraCalibration) -> tuple[bool, Px]   # (ok, error)
```

#### camera/marker_map.py — MarkerMap

- **Responsibility (v4):** load and check the installation's marker map (JSON): dictionary `DICT_4X4_50`, coded-square size and white margin in mm, and per marker its ID, plane and the 4 corners in cube coordinates (mm, measured by hand ≤ 2 mm, S4). Checks: unique IDs, 4 finite corners each, ≥ 8 markers on ≥ 2 planes. Used by Calibrator (2D–3D correspondences), PoseChecker (reprojection), CameraNode (the marker regions of the ball detection, ADR-VLT-028), SimFrameSource (rendering) and the marker-sheet generator. An invalid file raises `SetupError` (F-VLT-24); SetupIdentity hashes the same file.
- **Traces to:** F-VLT-12, F-VLT-24

```python
@dataclass(frozen=True) class MarkerDef: marker_id: int; plane: str; corners_mm: tuple[Vec3, Vec3, Vec3, Vec3]   # TL, TR, BR, BL
@dataclass(frozen=True)
class MarkerMap:
    dictionary: str; coded_square_mm: Mm; white_margin_mm: Mm; markers: dict[int, MarkerDef]
    @staticmethod
    def load(path: Path) -> "MarkerMap"          # raises SetupError(file, reason)
```

#### camera/camera_node.py — CameraNode

- **Responsibility:** node main. Ground state → load config and setup → start FrameSource → calibrate → loop: per frame detect, build Observation (with `session_id` = random 128-bit at start as 32 hex digits — created by the node main and shared with MonitorLink (v4), `frame_seq`, `calibration_id`, `synced` from ClockStatus, `calibration_valid` (§10, v7), stage timestamps), send to the control node's observation port; send CameraCalibration to its calibration port every `calibration_announce_period_ms` (500 ms; D-1, v4); feed PoseChecker one frame per second; push an image ≤ 5/s to MonitorLink (MonitorLink also sends the `diagnostics` summary). The loop runs on `RtLoop.run_paced`, one step per frame (v4). A camera node never stops sending observations because of its own state: an unsynced or uncalibrated node sends with `synced` false or without a validated calibration, and the control node decides.
- **Traces to:** F-VLT-1, F-VLT-2, F-VLT-12, F-VLT-17, F-VLT-28, F-VLT-38, NF-VLT-10

```python
class CameraNode:
    def __init__(self, config: Config, setup: SetupIdentity, clock: ClockStatus, link: StateLink, log: EventLog, monitor: MonitorLink,
                 profile: dict, marker_map: MarkerMap, session_id: str,
                 frame_source: FrameSource | SimFrameSource | None = None, trace_pin: TracePin | None = None)   # v4
                 # link peers: 'observation' and 'calibration' (the control node's two ports, D-1)
    def run(self, max_frames: int | None = None) -> None    # calibrate, then RtLoop.run_paced; forever unless max_frames (tests, --frames)
    def process_frame(self, frame: Frame) -> Observation   # the camera action of one frame (T1 stage budget 4 ms)
```

#### control/validity_gate.py — ValidityGate

- **Responsibility:** at each fusion slot, from the drained latest Observation and CameraCalibration per camera: a camera's observation is *usable* if its schema, session and sequence are valid, its `setup_revision` equals ours, its `calibration_valid` is true (v7, OQ-18; otherwise excluded `calibration_invalid` in the same slot), its `calibration_id` matches a validated CameraCalibration of the camera's current session, it is synced with a fresh sync status, its age at the slot is ≤ `observation_max_age_ms` (25 ms) and not more than 2 ms in the future, and its exposure time is within `exposure_skew_max_ms` (20 ms) of the newest usable one. Reports per camera the status *absent / unsynced / present_no_ball / present_ball* (F-VLT-11). The gate keeps only the newest drained Observation per camera between slots, never a backlog (v7). A CameraCalibration is validated if its setup revision is ours, its `calibration_id` equals the hash of its content (SetupIdentity), its reprojection error is ≤ `calibration_max_reprojection_px`, and its session is the one the camera's Observations adopted; a validated one replaces the camera's previous one.
- **Traces to:** F-VLT-11, F-VLT-12, F-VLT-20, F-VLT-22, F-VLT-23, F-VLT-24, F-VLT-44

```python
class CamStatus(Enum): ABSENT; UNSYNCED; PRESENT_NO_BALL; PRESENT_BALL
class GateResult(NamedTuple): usable: dict[int, Observation]; status: dict[int, CamStatus]; excluded: dict[int, str]
class ValidityGate:
    def __init__(self, config: Config, setup_revision: str)
    def accept_calibration(self, cal: CameraCalibration) -> bool
    def offer(self, obs: Observation) -> None                                          # v7: keep the newest per camera
    def latest(self) -> dict[int, Observation]                                         # v7
    def evaluate(self, t_slot: Ns, latest: dict[int, Observation] | None = None) -> GateResult   # v7: kept observations unless `latest` is given
```

#### control/triangulator.py — Triangulator

- **Responsibility:** compute the ball centre at one instant `t_fuse` (newest usable exposure time) from the rays of ≥ 2 cameras that see the ball. Each ray is shifted by the predictor's current velocity × (t_fuse − t_ball_sample_i), so samples taken at different times meet (F-VLT-3). Least-squares intersection of the rays. With three cameras: reproject into each camera; if one camera's reprojection error > `plausibility_px` (10 px) while the other two agree within it, exclude that camera for this update (F-VLT-27). **Rule (v7, D-37):** with two cameras that disagree by more than `plausibility_px` → no fix (nothing can outvote); with three, the pair that agrees best is used if it agrees within `plausibility_px` and the third camera is further out, no such pair → no fix. Known limit: a false ball moved along the epipolar line of a camera pair leaves that pair's residual small, so with two cameras such a value failure is not detectable; k = 1 tolerance needs three cameras. Result outside the cube volume → no ball state.
- **Traces to:** F-VLT-3, F-VLT-11, F-VLT-27

```python
class Fix(NamedTuple): position: Vec3; t_fuse: Ns; cameras: frozenset[int]; residual_px: float; excluded: frozenset[int]
class Triangulator:
    def __init__(self, cameras: dict[int, CameraModel], cube: CubeGeometry, plausibility_px: float)
    def set_camera(self, camera_id: int, model: CameraModel) -> None     # v7: on each newly validated calibration
    def fuse(self, usable: dict[int, Observation], velocity: Vec3) -> Fix | None
```

#### control/predictor.py — Predictor

- **Responsibility:** 9-state constant-acceleration Kalman filter in cube coordinates (no pendulum model, ADR-VLT-011). Constant acceleration is mandatory: a constant-velocity model needs ≈ 7.8 mm of the 8 mm share at the 45 ms horizon of T1 (§11.2; since v2 the prediction share is NF-VLT-35's 4 mm); update with a Fix at `t_fuse`; predict position, velocity and acceleration to `t_place`. Reset after a gap > `ball_loss_grace_ms` (1 s) or on a new arming. May be implemented as one 3-state (p, v, a) filter per axis with white-jerk process noise, which equals the 9-state filter with a diagonal process model; process and measurement noise are synthesis constants (v7, D-34).
- **Traces to:** F-VLT-4, NF-VLT-35, ADR-VLT-011

```python
class Kinematic(NamedTuple): p: Vec3; v: Vec3; a: Vec3; t: Ns
class Predictor:
    def update(self, fix: Fix) -> None
    def predict(self, t: Ns) -> Kinematic | None      # None before 2 updates or after reset
    def velocity(self) -> Vec3                          # zero if unknown
    def reset(self) -> None
    def last_update_ns(self) -> Ns | None               # v7
```

#### control/target_builder.py — TargetBuilder

- **Responsibility:** build one Target per slot: `t_place` = t_slot + `placement_lead_ms` (5 ms); `t_source` = oldest exposure used; `t_valid_until` = min(t_place + fusion period + g, t_source + `prediction_horizon_max_ms`) — see finding A-1; `laser_on` only if the mode allows it (ModeMachine), a ball state exists and the target is valid at t_place; `purpose`, `arm_epoch`. A target whose t_place is already past its validity is not sent and counts as a miss (NF-VLT-18). **(v8)** The aim point and its predicted velocity and acceleration are converted through GalvoModel into `mirror`, `mirror_rate` and `mirror_accel` (command, first and second derivative through the model's Jacobian), for TRACK, SCAN, CHECK and IDLE alike.
- **Traces to:** F-VLT-5, F-VLT-8, F-VLT-22, NF-VLT-18, ADR-VLT-009

```python
class TargetBuilder:
    def __init__(self, config: Config, session_id: str, setup_revision: str, clock: ClockStatus)   # v7: clock for t_created_ns
    def place_time(self, t_slot: Ns) -> Ns                                                         # v7
    def track(self, k: Kinematic, t_slot: Ns, t_source: Ns, laser: bool, epoch: int) -> Target | None
    def static(self, command: tuple[float, float], t_slot: Ns, purpose: Purpose, laser: bool, epoch: int, dwell_ms: int) -> Target   # v8 rev 3: SCAN/CHECK send GalvoCalibration's command as is
    def idle(self, t_slot: Ns, epoch: int = 0) -> Target       # laser off, centre, keeps the galvo timeout fed while not armed
```

#### control/effect_supervisor.py — EffectSupervisor

- **Responsibility:** the effect of the actuator. Per slot: spot in 3D (near intersection of a camera's spot ray with the ball sphere when the spot is inside the ball disc, else triangulated from ≥ 2 cameras off the ball, ADR-VLT-005); aiming error = distance from the fused ball centre to the beam line (galvo origin → spot); hit per camera per F-VLT-7 (only the observation with the exposure time closest to the update time and at most one frame period away, which is stricter than the 25 ms gate); alarms: spot > `spot_outside_cube_mm` (20 mm) outside the cube while armed (T3); spot in a frame exposed after laser-off + `laser_switch_off_delay_ms` + one frame period (F-VLT-16); aiming error > 50 mm for 500 ms from the first such exposure (T6, F-VLT-26). Optical-effect watchdog (F-VLT-42, fault reaction *no measurable spot*): 500 ms on the local monotonic clock, counted from the first laser-on placement or from the **exposure time** of the last valid measurement (tracking: valid aiming error; scan/check: spot located by ≥ 2 cameras), converted from the shared clock at reception; expiry is sticky until the laser is off. F-VLT-26 and F-VLT-42 are decided at the first fusion step after expiry; a good measurement still in flight does not cancel the decision. **(v8 rev 3)** While `GalvoCalibration.searching()` is true (search phase of the scan, F-VLT-42 exception) the watchdog is not running; it starts at the first spot located by ≥ 2 cameras, and the search itself ends at `galvo_search_max_s`.
- **(v11)** The T6 limit and persistence come from `aiming_error_max_mm` and `aiming_error_persist_ms`, the watchdog interval from `effect_watchdog_ms` (keys since v8; the code used constants — fixed with v11). With `aiming_measurement` the T6 condition is not an alarm: `Effect.alarm` stays `None` for it and `Effect.aim_exceeded_ms` reports how long the error has been above the limit, so ControlNode logs `aiming_error_exceeded` (error, duration) once per episode. T3, F-VLT-16 and the watchdog are evaluated as without it.
- **Traces to:** F-VLT-6, F-VLT-7 (hit), F-VLT-16, F-VLT-26, F-VLT-42, ADR-VLT-005/018/019/029

```python
class Effect(NamedTuple): spot: Vec3 | None; aiming_error_mm: Mm | None; hit: bool; alarm: str | None; watchdog_expired: bool
                          aim_exceeded_ms: float | None                # v11: time above the T6 limit in the current episode, None outside one
class EffectSupervisor:
    def __init__(self, config: Config, cameras: dict[int, CameraModel], galvo: GalvoModel, cube: CubeGeometry, clock: ClockStatus)
    def laser_state(self, status: GalvoStatus) -> None                 # actual on/off, t_laser_change_ns (F-VLT-25)
    def evaluate(self, usable: dict[int, Observation], ball: Fix | None, mode: Mode) -> Effect
```

#### control/run_scorer.py — RunScorer

- **Responsibility:** F-VLT-7: rest position (stored, adapted when still for 3 s within 30 mm), release detection, end by amplitude < 50 mm over the last ≈ 2 s, per-update hit/miss/gap accounting, outcome (completed / aborted by safe state), RunResult to log and monitor.
- **Traces to:** F-VLT-7, NF-VLT-1, ADR-VLT-006

```python
class RunResult(NamedTuple): t_start: Ns; t_end: Ns; duration_s: float; hit_s: float; gap_s: float; hit_rate: float; outcome: Literal['completed', 'aborted']
class RunScorer:
    def __init__(self, config: Config)
    def update(self, t: Ns, ball: Kinematic | None, effect: Effect, laser_on: bool, safe: bool) -> RunResult | None
    rest_known: bool
```

#### control/mode_machine.py — ModeMachine

- **Responsibility:** the only owner of the operating mode (F-VLT-41), the arming rule (F-VLT-35), safety faults and the latch (F-VLT-21), the ball-loss grace (F-VLT-11), galvo-scan attempts (F-VLT-13) and `arm_epoch`. Inputs are facts per slot; output is the mode and what the laser may do. Every transition is logged (F-VLT-29) and pushed. Transitions: see *State machine*. **Interim rule set in S1 (v7, D-32)** until the full machine of S4/S5 replaces it with the same signature: START → READY with a valid setup and ≥ 2 cameras present; READY → TRACKING (`arm_epoch` + 1) when ≥ 2 cameras see the ball for 2 s and the kill switch is not pressed — no galvo scan and no arming check yet; TRACKING normal / degraded; laser off while < 2 cameras see the ball, SAFE after `ball_loss_grace_ms` or at once when < 2 cameras are present (F-VLT-11); kill switch → SAFE; SAFE → READY when the cause is gone (no latch yet); `dry_run = laser_disabled` → laser never allowed.
- **(v11)** No rule of its own for *aiming measurement*: it acts on `Effect.alarm` and `ScanOutcome.ok` as before, which EffectSupervisor and GalvoCalibration already set for that configuration. The `configuration` value of the control `status` is `aiming_measurement` when the key is set.
- **Traces to:** F-VLT-8, F-VLT-11, F-VLT-13, F-VLT-20, F-VLT-21, F-VLT-25, F-VLT-28, F-VLT-30, F-VLT-31, F-VLT-35, F-VLT-41, NF-VLT-10

```python
class Mode(Enum): START; CALIBRATING_GALVO; READY; ARMING_CHECK; TRACKING; SAFE
class Facts(NamedTuple): t: Ns; mono: MonoNs; setup_valid: bool; galvo_cal_valid: bool; cams: dict[int, CamStatus]; ball_state: bool   # v7: a predicted ball state exists for this slot
                         galvo: GalvoStatus | None; galvo_new_session: bool; galvo_synced: bool; kill_pressed: bool
                         effect: Effect; scan: ScanOutcome | None; check: ScanOutcome | None
class Decision(NamedTuple): mode: Mode; degraded: bool; latched: bool; laser_allowed: bool; purpose: Purpose; epoch: int; reason: str | None
class ModeMachine:
    def __init__(self, config: Config, log: EventLog)
    def step(self, f: Facts) -> Decision
```

#### control/galvo_calibration.py — GalvoCalibration

- **Responsibility (v8 rev 3):** produces the **mirror command** of every SCAN and CHECK target and decides the outcome. **Galvo scan** as phases: *search* — start at the stored model's command for the cube centre or at (0, 0); while no spot is located by ≥ 2 cameras, step outward on a square spiral (`galvo_search_step`) within `galvo_limits`, one step per located-or-not frame set after `galvo_settle_ms`; fail after `galvo_search_max_s` (F-VLT-42 exception); *response* — two small steps per axis around the found command give the local Jacobian (spot motion per command, sign included); *steer* — closed-loop to 3 × 3 targets on the floor and the far x and y walls (§11.5 grid), each reached when the measured spot lies within 10 mm of the target or after 6 iterations (the point is then used where it landed); a point whose beam would hit the ball (current model, fused ball, radius + 10 mm) or whose spot lies on the ball sphere is skipped; *fit* — `GalvoModel.initial` after ≥ 6 points on ≥ 2 planes, refit after every point, final fit at the end. Each measurement is the mean of 3 frames exposed after t_place + `galvo_settle_ms` with the laser reported on, located by ≥ 2 cameras, without a ball on it. Accept if residual ≤ `galvo_fit_max_residual_mm` (3 mm, Gate 2), ≥ 18 points, floor and both walls covered; ≤ 60 s per attempt. **Arming check**: 3 points of §11.5 commanded through the current model, laser on throughout, dwell ≤ 250 ms each, a point whose beam would hit the ball is replaced by the nearest grid point on the same panel, each spot within 5 mm of its intended point, ≤ 1 s. Driven by ModeMachine; the laser is requested only through Targets with purpose SCAN/CHECK.
- **(v11)** The arming check reports each check point's measured offset (`ScanOutcome.check_offsets_mm`, one per point, `None` for a point not measured). With `aiming_measurement`, an offset above `CHECK_TOLERANCE_MM` (5 mm) does not fail the check; a point not measured within 250 ms, the 1 s total and F-VLT-42 still do. ControlNode logs one `check_point_offset` event per check with the offsets.
- **Traces to:** F-VLT-13, F-VLT-31, F-VLT-42, NF-VLT-32, ADR-VLT-029

```python
class ScanOutcome(NamedTuple): ok: bool; reason: str | None; model: GalvoModel | None; residual_mm: Mm | None
                               check_offsets_mm: tuple[Mm | None, ...] = ()   # v11: arming check only
class GalvoCalibration:
class ScanPhase(Enum): SEARCH; RESPONSE; STEER; FIT; CHECK           # v8 rev 3
class GalvoCalibration:
    def __init__(self, config: Config, cube: CubeGeometry, current: GalvoModel | None)
    def start_scan(self, t: Ns) -> None
    def start_check(self, t: Ns, ball: Vec3 | None) -> None
    def step(self, t: Ns, spot3d: Vec3 | None, spot_cameras: int, ball: Vec3 | None, laser_on: bool
             ) -> tuple[tuple[float, float] | None, ScanOutcome | None]   # v8: next mirror command, outcome when finished
    def searching(self) -> bool                                           # v8 rev 3: EffectSupervisor suspends F-VLT-42 while True
    def abort(self) -> None
```

#### control/session_recorder.py — SessionRecorder

- **Responsibility:** if `record_session` is set, write every drained message, every Target, every Decision and Effect with timestamps to a bounded binary log via a writer process (same non-blocking pattern as EventLog). Replay reads it back.
- **Traces to:** F-VLT-32, NF-VLT-22

```python
class SessionRecorder:
    def record(self, kind: str, t: Ns, obj: object) -> None      # never blocks
```

#### control/chain_stats.py — ChainStats

- **Responsibility:** per position update the stage delays exposure → readout → detected → sent → received → fused → target sent → applied (from Observation, the control node and GalvoStatus timestamps); min/max/mean/jitter/p50/p95/p99 over the last second, the run and the session; stage shares and histogram; saved per run. Stages and budgets (v9, v10): `frame_wait` 13 (measured interval to the previous frame of the same camera, from the last frame counted per camera: sequence number, exposure time, session), `camera_input` 6, `camera_action` 4 (per camera), `to_control` 12, `control_action` 1, `to_galvo` 5, `mirror_settle` 1 ms (constant from the budget), end to end = their sum, 45 ms (§11.2 T1, grouping in §0 v9 item 2 and v10). No `end_to_end` without a `frame_wait`. The same class runs on the laptop (LaptopChain), standard library only.
- **Traces to:** F-VLT-39, NF-VLT-18, NF-VLT-33

```python
class ChainStats:
    def add(self, obs: dict[int, Observation], t_received: dict[int, Ns], t_fused: Ns, target: Target | None) -> None
    def applied(self, status: GalvoStatus) -> dict[str, float] | None   # the completed update's stage times (v9)
    def start_run(self) -> None
    def reset_session(self) -> None
    def snapshot(self, window: Literal['1s', 'run', 'session']) -> dict
```

#### control/control_node.py — ControlNode

- **Responsibility:** node main; PTP grandmaster. Ground state; load config, setup and calibrations; one RtLoop with period `fusion_period_ms` (10 ms), phase 0. Each slot, in this order: drain links → ValidityGate → Triangulator → Predictor → EffectSupervisor → GalvoCalibration (if scanning/checking) → ModeMachine → TargetBuilder → send Target → RunScorer, ChainStats, SessionRecorder, MonitorLink (non-blocking). A Target is sent every slot in every mode (idle target when the laser is not allowed), so the galvo timeout tells "control alive" apart from "control dead".
- **Traces to:** F-VLT-3, F-VLT-28, F-VLT-33, NF-VLT-10, ADR-VLT-009

```python
class ControlLinks(NamedTuple):            # v7 (D-31): one link per message type (D-1)
    observation: StateLink                 # binds ports.observation
    calibration: StateLink                 # binds ports.calibration; shares the SequenceTracker of `observation` (D-2)
    galvo: StateLink                       # binds ports.galvo_status; peer 'target' = the galvo node's ports.target
class ControlNode:
    def __init__(self, config: Config, setup: SetupIdentity, clock: ClockStatus, links: ControlLinks, log: EventLog, monitor: MonitorLink,
                 session_id: str, health: NodeHealth | None = None)     # v7
    def step(self, slot: int, t_slot: Ns) -> None
    def run(self) -> NoReturn
```

#### galvo/target_guard.py — TargetGuard

- **Responsibility:** accept a Target only if valid (schema, session/sequence, setup, finite — `mirror`, `mirror_rate`, `mirror_accel` in v8 —, transport age ≤ `target_transport_max_age_ms`, not expired); hold the current and next target; `current(t)` returns the target to use at shared time t (the newest with t_place ≤ t + one block, not expired) or None. Local timeout: no fresh valid target for `laser_timeout_ms` (100 ms, local monotonic clock) → `timed_out`. Invalid messages never refresh it. A valid Target with `laser_on` false takes effect **on reception**, in the next output block, not at its t_place (T3, T6).
- **Traces to:** F-VLT-5, F-VLT-10, F-VLT-22, F-VLT-23

```python
class TargetGuard:
    def __init__(self, config: Config, setup_revision: str, clock: ClockStatus)
    def offer(self, target: Target, mono_received: MonoNs) -> bool
    def current(self, t: Ns) -> Target | None
    def timed_out(self, mono: MonoNs) -> bool
    def control_session(self) -> str | None
```

#### galvo/laser_policy.py — LaserPolicy

- **Responsibility:** decide the laser request of the galvo node: on only if the current target says `laser_on`, its `arm_epoch` is newer than the blocked epoch of the current control session, the node is synced, the kill switch is released, the output stream is healthy and the dry run is not *laser disabled*. A laser-off request from the control node is applied on reception (TargetGuard). Every local safety fault (timeout, kill switch, underrun, non-finite, sync loss) blocks the current epoch; a new control session blocks its first seen epoch. Keeps `laser_off_reason`.
- **Traces to:** F-VLT-8, F-VLT-10, F-VLT-20, F-VLT-21, F-VLT-30, F-VLT-33

```python
class LaserPolicy:
    def decide(self, target: Target | None, synced: bool, kill: bool, stream_ok: bool, timed_out: bool) -> tuple[bool, str | None]
    def block(self, reason: str) -> None
```

#### galvo/output_stream.py — OutputStream

- **Responsibility:** write the DAC stream through ALSA (`pyalsaaudio`, 48 kHz stereo, period = `galvo_block_ms` 0.5 ms = 24 frames, buffer 4 periods): for each block compute its play time (now + ALSA delay) and the command for each sample by interpolating the current target (c + ċ·dt + ½c̈·dt², clamped to `galvo_limits`, F-VLT-9) and convert it linearly to DAC codes (c · full-scale code); no model, no cube geometry (v8). No valid target → centre. An underrun (xrun) or write error → `stream_ok` false for ≥ 1 block and the laser request off. Galvo disabled (dry run) → centre only.
- **Traces to:** F-VLT-5, F-VLT-9, F-VLT-15, F-VLT-33, ADR-VLT-023

```python
class OutputStream:
    def __init__(self, config: Config)                                      # v8: no model, no cube; limits from config
    def write_block(self, target: Target | None, t_play: Ns) -> bool        # False = underrun/error
    def delay_ns(self) -> int
    def centre(self) -> None
```

#### galvo/laser_guard.py — LaserGuard

- **Responsibility:** separate RT process, the only owner of the laser-enable GPIO and the kill-switch sense GPIO. Every 1 ms: read the kill switch (pull-up, open wire = pressed; the first "pressed" edge counts at once, only the release is debounced, 20 ms stable, so bounce can't fake a press-and-release); drive enable = request ∧ output-loop heartbeat age ≤ `laser_guard_heartbeat_ms` (20 ms) ∧ ¬kill. Publishes kill state and its own heartbeat via shared memory. Hardware (NF-VLT-25): enable pin with external pull-down, boot default low; kill switch in series with the laser supply (NF-VLT-3).
- **Traces to:** F-VLT-15, F-VLT-30, NF-VLT-3, NF-VLT-16, NF-VLT-25

```python
class LaserGuard:
    def __init__(self, enable: OutputPin, kill: InputPin, shm: SharedState)   # real pins (BCM numbers from Config) or SimGpio
    def run(self) -> NoReturn
```

#### galvo/hw_watchdog.py — HwWatchdog

- **Responsibility:** open `/dev/watchdog` with timeout `galvo_watchdog_s` (1 s); `feed()` is called by the output loop only while the LaserGuard heartbeat is fresh, so a hang of either process stops the feeding. Magic close is disabled.
- **Traces to:** NF-VLT-30, ADR-VLT-010

```python
class HwWatchdog:
    def __init__(self, timeout_s: int)
    def feed(self) -> None
```

#### galvo/galvo_node.py — GalvoNode

- **Responsibility:** node main. Ground state (enable low, DAC centre); load config and setup (v8: no galvo calibration); start LaserGuard; output loop paced by ALSA: drain targets (non-blocking) → TargetGuard → LaserPolicy → OutputStream.write_block → laser request and heartbeat to shared memory → watchdog feed → GalvoStatus on each newly applied target and at least every 50 ms. A `session_id` per start lets the control node see a restart (F-VLT-25). Controlled shutdown (SIGTERM): laser off, centre, then exit.
- **Traces to:** F-VLT-5, F-VLT-10, F-VLT-15, F-VLT-25, F-VLT-28, NF-VLT-10, NF-VLT-30

```python
class GalvoNode:
    def __init__(self, config: Config, setup: SetupIdentity, clock: ClockStatus, link: StateLink, log: EventLog, monitor: MonitorLink)
    def run(self) -> NoReturn
```

#### monitor/monitor_server.py — MonitorServer

- **Responsibility:** on the laptop: receive MonitorMessages (UDP), keep the latest per node and kind and a short history of diagnostics; flag a node stale when nothing arrived for 2 s (F-VLT-40 b; 1 s up to v2); serve the dashboard (HTTP + server-sent events, stdlib only) with live state, health overview, chain statistics, run results, the current camera images with overlays (drawn in the browser from overlay data). It keeps the control node's states of the last 1 s and draws into each camera image the state closest to that image's exposure time, so the overlay is not offset by the delay between the nodes (F-VLT-38). Images are kept in memory only (`store_images` false by default). Sends nothing to the nodes. **Debugging (rev 29, §11.7):** receives the mirror stream, tracks sequence numbers per sender and marks "monitor data incomplete" for gaps in its own input instead of raising incidents; runs PlausibilityChecker; keeps the incident list with a drill-down to the stage times of the affected position update; saves the mirror stream, incidents and chain statistics per session as a file (no images) for TraceMerge and the test report.
- **Rules (v6, from S7 part 1):**
  - *Clock.* Arrival times, the stale rule and every 1 s window use the laptop's local monotonic clock; the laptop is not a PTP node (§11.3). Node times are only compared with each other.
  - *Configuration.* The laptop reads the installation file and uses the shared keys only (`clock_sync_limit_ms`, `pose_check_max_error_px`, `store_images`, `monitor_host`); it has no section of its own.
  - *Incomplete input.* Per node and session the `monitor_seq` of MonitorMessages; per sender and message type the `frame_seq` of mirrored Observations and the `seq` of mirrored Target and GalvoStatus (CameraCalibration has none). A gap marks the sender incomplete for 1 s from the last gap; a new session is no gap; older and duplicate numbers are ignored. While a sender is incomplete its data is not given to PlausibilityChecker.
  - *Highlights (F-VLT-37).* Each value is shown with its limit: camera frame rate < 80 fps (F-VLT-43), clock offset > `clock_sync_limit_ms`, not synchronized (NF-VLT-24), pose-check residual > `pose_check_max_error_px` (F-VLT-12), camera action high-water mark > 4 ms (§11.2 T1); a `software_version` or `setup_revision` that differs from the majority of the non-stale nodes; a clock `steps` or `stopped` value that changed since the node's first health message of its session. Worst pairwise offset (F-VLT-18): max − min of the latest offsets of the synchronized, non-stale nodes, flagged above π = 2 × `clock_sync_limit_ms`. Limits of the control and galvo values come with S7 part 2.
  - *Session file.* One JSON-lines file per server start in the session folder: every received datagram except `image`, every rejected datagram's reason and every incident, each with its arrival time. Images go to disk only with `store_images` (as JPEG files next to it; NF-VLT-11).
  - *Dashboard.* One static page (`monitor/dashboard/index.html`, no external files: the demo network is isolated); the whole view goes to the browser as one server-sent event every 250 ms (`GET /events`), the page at `GET /`.
  - *Ports.* UDP: the port part of `monitor_host` (5040), bound on all interfaces. HTTP: `127.0.0.1:8080`, local browser only, so the laptop serves nothing to the nodes' network (NF-VLT-10).
- **Rules (v9, from S7 part 2):**
  - *Configuration.* Besides the keys of v6 the laptop reads the shared keys `aiming_error_max_mm`, `aiming_error_persist_ms`, `laser_timeout_ms`, `ball_radius_mm`, `cube_size_mm`, `plausibility_px` and `fusion_period_ms`, and the camera profile (`camera_profile.json`, sensor size only) to scale overlays to the image.
  - *Highlights (F-VLT-37), control and galvo.* Control: `aiming_error_mm` > `aiming_error_max_mm` (F-VLT-26); `galvo.age_ms` > 100 ms (F-VLT-25, status lost). Galvo: `target_age_ms` > `laser_timeout_ms` (F-VLT-10); `underruns` > 0 (F-VLT-15). Every node: loop overruns > 0 (NF-VLT-33).
  - *History.* The last 20 run results and the last 50 events of all nodes; the diagnostics summary stays the source for a late connect (F-VLT-40).
  - *Overlay (F-VLT-38).* FusedOverlay keeps the `slot` records of the last 1 s. An image gets the slot that fused this very frame (`used` holds its camera and `frame_seq`), otherwise the slot nearest to its exposure time (rev 26), otherwise nothing. Drawn: fused ball with its projected radius, predicted aim point, measured spot; shown with the match kind, the time difference and the offset between drawn and detected ball in pixels.
  - *Chain statistics (F-VLT-39).* Recomputed on the laptop by LaptopChain from the mirrored Observations, Targets and GalvoStatus and the `slot` records — the same ChainStats as on the control node, so the numbers are equal; the run window follows the control node's `run_start` event and `run_result`; a new control session starts afresh. Saved to the session file at each run end and at close. The view recomputes the snapshots at most once per second.
  - *Incidents.* The view counts incidents per check since the server start and keeps the newest 200; an incident of a position update carries that update's stage times (the drill-down).
- **Traces to:** F-VLT-18, F-VLT-34, F-VLT-37, F-VLT-38, F-VLT-39, F-VLT-40, NF-VLT-7, NF-VLT-10, NF-VLT-11

```python
class MonitorServer:
    def __init__(self, config: Config, bind_udp: tuple[str, int], bind_http: tuple[str, int],
                 session_dir: Path = Path("monitor_sessions"), stale_after_s: float = 2.0,
                 camera_profile: Path = Path("config/camera_profile.json"))   # UDP 5040 from monitor_host, HTTP 127.0.0.1:8080 (v6); profile: sensor size (v9)
    def feed(self, data: bytes, t_arrival: MonoNs) -> None     # one datagram as received (v6)
    def view(self, t_now: MonoNs) -> dict                      # what the dashboard shows, JSON data (v6)
    def serve_forever(self) -> None                            # until shutdown()
    def shutdown(self) -> None
    def flush(self) -> None                                    # session file to disk
    def close(self) -> None
    udp_address: tuple[str, int]; http_address: tuple[str, int]; session_file: Path
```

#### monitor/overlay.py — FusedOverlay (v9)

- **Responsibility:** keep the control node's `slot` records of the last 1 s and give each camera image the state that belongs to it (rule in MonitorServer, *Overlay*), projected with the camera's mirrored CameraCalibration: pinhole + 5-coefficient Brown–Conrady in pure Python (equal to `CameraModel.project` within 1e-6 px), scaled by image size ÷ sensor size. Points behind the camera are not drawn.
- **Traces to:** F-VLT-38

```python
def project(cal: dict, p: Sequence[float]) -> tuple[float, float, float] | None   # (u, v, depth) in sensor pixels; None behind the camera
class FusedOverlay:
    def __init__(self, sensor_px: tuple[int, int], ball_radius_mm: float, keep_ns: int = 1_000_000_000)
    def add_slot(self, payload: dict, t_arrival: MonoNs) -> None
    def for_image(self, cal: dict | None, camera_id: int, img: dict, t_now: MonoNs) -> dict | None
        # {slot_seq, match: 'frame' | 'time', dt_ms, ball: {u, v, radius_px}, aim, spot, offset_px}
```

#### monitor/chain.py — LaptopChain (v9)

- **Responsibility:** rebuild the inputs of ChainStats on the laptop: frames from mirrored Observations, drain times and fused frames from `slot` (`received`, `used`, `target_seq`), Targets from the mirror, the applied update from mirrored GalvoStatus (`applied_target_seq`, `t_applied_ns`). A frame or Target whose mirror is missing gives no entry. Keeps the last 2000 frames, drain times and Targets. Snapshots for the last second, the current or last run and the session.
- **Traces to:** F-VLT-39, NF-VLT-18

```python
class LaptopChain:
    def control_session(self, session_id: str) -> None          # a new control session starts afresh
    def observation(self, o: Observation) -> None
    def target(self, t: Target) -> None
    def galvo_status(self, s: GalvoStatus) -> dict[str, float] | None   # the completed update, for PlausibilityChecker.chain_entry
    def slot(self, payload: dict) -> None
    def run_start(self) -> None
    def run_end(self, run_id: int) -> dict                     # the run's snapshot, saved to the session file
    def view(self, t_now: MonoNs) -> dict                       # '1s', 'run', 'session', 'last_run'
```

#### monitor/plausibility.py — PlausibilityChecker

- **Responsibility (rev 29):** cross-node checks on the mirror stream, each producing an incident (time, transaction, stage, node, sequence numbers, measured vs limit): sent vs received per sender (network loss vs discarded by the receiver); Target sent vs received and applied at the galvo node; per-update stage delays vs the WCET tables of §11.2 and end to end (whole chain, v10) vs 45 ms (NF-VLT-18); clock offsets vs π/2, timestamps in the future or going backwards; frame, target and status rates per node; physical plausibility of the ball track (speed, acceleration, per-camera reprojection); commanded vs reported laser state, mode at control vs galvo; diverse recomputation of node decisions (aiming error > 50 mm for 500 ms, target expiry, camera status). Incidents only notify; the monitor never acts on the system (NF-VLT-6, NF-VLT-10). Checks are skipped while the input of a sender is marked incomplete. **Single-camera checks (v6, S7 part 1)** on each mirrored Observation: `timestamp_order` (`t_exposure ≤ t_readout ≤ t_detected ≤ t_sent`); `time_backwards` (`t_exposure_ns` earlier than the previous one of the same session); `camera_input` (`t_readout − t_exposure` > 6 ms, the readout part of T1 stage 1) and `camera_action` (`t_sent − t_readout` > 4 ms, T1 stage 2 WCET), transaction T1 with that stage; `clock_offset` (\|`clock_offset_ns`\| > `clock_sync_limit_ms`); `frame_rate` (< 80 Observations in a 1 s arrival window per camera, checked once per second; a pause > 1 s between two arrivals starts a new window, because a sender that stops is the stale rule's case). `Incident.t` is the node's shared-clock time of the message that shows it (`t_exposure_ns` for camera checks). **Cross-node checks (v9, S7 part 2):**
  - *Sent vs received:* `observation_lost` — the control node drains only the newest Observation per camera per step, so an Observation is lost only if neither it nor a newer one of that camera appears in a slot's `received` or `discarded` within 200 ms of laptop time; `target_lost` the same for Targets against `target_record`. Counted only while the receiver reports (a record ≤ 200 ms old, otherwise it is the stale rule's case) and while neither sender's monitor input is incomplete, so a gap in the monitor's own input is never taken for a loss.
  - *Galvo, per `target_record`:* `target_rejected` (with the reason), `target_not_applied` (`t_applied_ns` null, a miss), `applied_after_expiry` (F-VLT-22), `laser_without_request` (applied with the laser on while the Target asked for off, F-VLT-21 — this is the "commanded vs reported laser state" and, at the level of each Target, "mode at control vs galvo").
  - *Stages per position update* (`chain_entry`, from LaptopChain): `frame_wait` > 13 ms (node camera, v10), `to_control` > 12 ms, `control_action` > 1 ms, `to_galvo` > 5 ms, `deadline` (end to end > 45 ms, NF-VLT-18); transaction T1 with the stage.
  - *Order and clock:* `time_order` (received before sent; applied before created); the galvo's `clock_offset`.
  - *Rates* (1 s arrival windows, pause rule as for frames): `target_rate` < 95 % of the fusion rate; `galvo_status_rate` < 20/s (F-VLT-25). The `status` of camera and control nodes is rate-limited, not periodic, and is not rate-checked.
  - *Ball track,* per `slot`: `ball_speed` and `ball_accel` beyond 1.5 × the operating envelope of NF-VLT-1 (the factor keeps the filter settling after a re-arm out), `fusion_residual` > `plausibility_px`, `ball_outside_cube` by more than the ball radius.
  - *Recomputed decisions:* _(v11: not evaluated while the control `status` shows `configuration = aiming_measurement`)_ `missed_alarm` (T6) — the control node's own `status` shows `aiming_error_mm` > `aiming_error_max_mm` for `aiming_error_persist_ms` + 100 ms while TRACKING (an unmeasurable sample does not end the episode) and no `alarm` event with reason `aiming_error` came; `camera_status` — the control node counts a camera usable that the laptop has not heard from for 2 s. Target expiry is recomputed by `applied_after_expiry`.
- **Traces to:** F-VLT-39, F-VLT-40, NF-VLT-18, NF-VLT-5, NF-VLT-29, NF-VLT-34

```python
WCET_MS = {'T1': {'frame_wait': 13.0, 'camera_input': 6.0, 'camera_action': 4.0, 'to_control': 12.0, 'control_action': 1.0,
                  'to_galvo': 5.0, 'mirror_settle': 1.0, 'end_to_end': 45.0}}   # §11.2 T1 grouped as the nodes' timestamps allow (v6, v9, v10)
class Incident(NamedTuple): t: Ns; check: str; transaction: str | None; stage: str | None; node: str; seqs: tuple[int, ...]; value: float; limit: float
class PlausibilityChecker:
    def __init__(self, config: Config, wcet: dict[str, dict[str, float]])
    def feed(self, node: str, msg: object, t_arrival: MonoNs) -> list[Incident]
    def chain_entry(self, stages_ms: dict[str, float], t_applied: Ns, target_seq: int) -> list[Incident]   # one position update (v9)
    def tick(self, t_now: MonoNs, incomplete: set[str]) -> list[Incident]     # loss decisions, called after every datagram (v9)
    def reset_session(self) -> None                                           # new control session (v9)
```

#### common/trace_pin.py — TracePin

- **Responsibility (rev 29):** one GPIO output per node for the logic analyzer: a ≈ 10 µs pulse at each traced stage boundary (camera: Observation sent; control: slot start, Target sent; galvo: Target applied) and a 1 ms pulse at every full second of the shared clock, so π (NF-VLT-5) is measured in every capture. The galvo node has two more pins for wiring profile B: LaserGuard heartbeat and watchdog feed. Always on (probe effect); a write costs a few µs and is budgeted in the stage WCET.
- **Traces to:** NF-VLT-29, NF-VLT-5, F-VLT-39

```python
class TracePin:
    def __init__(self, pin: int | None)          # None = no pin (simulation)
    def pulse(self) -> None                      # stage boundary
    def second_mark(self) -> None                # called by RtLoop at each full shared-clock second
```

#### sim/fault_injector.py — FaultInjector

- **Responsibility (rev 29):** installed only by the test profile of `deploy/`, never in the demo image. At start reads a local fault schedule (shared-clock time or offset from start, fault, parameters) deployed before the run; injects SIGSTOP/SIGCONT of a named process, netem delay/loss/reorder/duplicate on the node's interface, a clock step, a PTP stop, output starvation (galvo) and malformed datagrams to a peer; logs every injection with its shared-clock time to EventLog and as a MonitorLink event. No network command during the run (NF-VLT-10, ADR-VLT-014). Physical faults (cable pull, ball cover, mirror blocker, second laser pointer, kill switch) stay manual; their origin comes from the analyzer or the log.
- **Traces to:** NF-VLT-23, NF-VLT-29, NF-VLT-34, NF-VLT-10

```python
class FaultInjector:
    def __init__(self, schedule: Path, clock: ClockStatus, log: EventLog, monitor: MonitorLink)
    def run(self) -> None                        # until the schedule is done
```

#### bench/capture.py, bench/trace_merge.py — BenchCapture, TraceMerge

- **Responsibility (rev 29):** on the laptop. BenchCapture starts a Saleae Logic 8 capture through the Logic 2 automation API with wiring profile A or B (§11.7) and exports the edges as CSV. TraceMerge aligns the analyzer timeline with the shared clock through the PTP full-second marks of the trace pins, merges it with the monitor's session file and the node logs, and reports per transaction the times from the first trace pulse to the laser-enable edge or the last trace pulse, the per-stage times, p99 and maximum, π, and the difference between the instrument and the self-reported times (NF-VLT-29).
- **Traces to:** NF-VLT-29, NF-VLT-18, NF-VLT-5, NF-VLT-33

```python
class BenchCapture:
    def capture(self, profile: Literal['A', 'B'], seconds: float, out: Path) -> Path
class TraceMerge:
    def merge(self, analyzer_csv: Path, monitor_session: Path, node_logs: list[Path]) -> dict
```

#### common/sim_clock.py — SimClock

- **Responsibility:** hardware simulator for `ClockStatus` (same interface): shared and monotonic time advanced by the test or by Replay; settable clock offset, sync loss, status age and clock steps (the shared clock may step, the monotonic clock never does).
- **Traces to:** NF-VLT-22, F-VLT-20, F-VLT-22

```python
class SimClock:                                  # interface of ClockStatus: now(), mono(), boottime(), sync()
    def __init__(self, t0: Ns = 0, boot_offset_ns: int = 0)   # boottime() = mono + boot_offset_ns, never stepped (v4)
    def advance(self, dt_ns: int) -> None
    def step_shared(self, dt_ns: int) -> None    # clock correction; mono unchanged
    def set_sync(self, synced: bool, offset_ns: int = 0) -> None
```

#### camera/sim_camera.py — SimFrameSource

- **Responsibility:** hardware simulator for `FrameSource` (same interface), for the camera team. Frames come from a `Scenario`: rendered (grey background, white ball disc, red spot, ArUco markers at the marker-map positions, through `CameraModel` with the profile resolution and row timing) or played from the reference data set's lossless frames with their `t_exposure_ns`. Image-level faults: no ball, second blob, spot only, moved camera (markers shifted), exposure change, dropped or late frames. **Timing (v6, finding S7-1):** on a `SimClock` a rendered frame is delivered when its readout is complete, as on the sensor: the clock is advanced to `t_readout_ns` before `next_frame()` returns, and the next exposure follows one frame period after the last, so `t_exposure < t_readout ≤ t_detected ≤ t_sent` holds for every simulated Observation.
- **Traces to:** NF-VLT-22, NF-VLT-21, F-VLT-1, F-VLT-2, F-VLT-12, F-VLT-39

```python
class SimFrameSource:                            # interface of FrameSource: start(), next_frame(), row_time_ns(), full_frame()
    def __init__(self, scenario: Scenario, camera_id: int, profile: dict, clock: ClockStatus | SimClock, faults: ImageFaults | None = None)
```

#### galvo/sim_galvo_hw.py — SimOutputStream, SimGpio, SimWatchdog

- **Responsibility:** hardware simulators for the galvo node, for the laser team. `SimOutputStream` (interface of `OutputStream`) records every block with its play time and commands (v8: tests convert commands to aim points through the control team's GalvoModel when they need them); it can inject underruns. `SimGpio` provides the laser-enable output and the kill-switch input that `LaserGuard` receives (press, release, open wire) and records every enable transition with its time. `SimWatchdog` (interface of `HwWatchdog`) records feeds and reports when the SoC would have reset.
- **Traces to:** NF-VLT-22, F-VLT-5, F-VLT-9, F-VLT-10, F-VLT-15, F-VLT-30, NF-VLT-30

```python
class SimOutputStream:                           # interface of OutputStream
    def __init__(self, config: Config, clock: ClockStatus | SimClock)        # v8
    def inject_underrun(self, blocks: int) -> None
    commands: list[tuple[Ns, tuple[float, float]]]  # v8: recorded play time and mirror command
class SimGpio:
    enable: OutputPin; kill: InputPin             # handed to LaserGuard instead of the real pins
    def press_kill(self) -> None; def release_kill(self) -> None; def open_kill_wire(self) -> None
    transitions: list[tuple[MonoNs, bool]]
class SimWatchdog:                               # interface of HwWatchdog
    def __init__(self, timeout_s: int, clock: ClockStatus | SimClock)
    def would_reset_at(self) -> MonoNs
```

#### sim/scenario.py — Scenario

- **Responsibility:** one ground truth for both camera simulators: ball trajectory (synthetic swing in the NF-VLT-1 envelope, or the reference data set), laser on/off and spot position, camera calibrations. Both `SimFrameSource` and `CameraNodeSim` read the same Scenario, so camera and control teams test against the same truth.
- **Traces to:** NF-VLT-21, NF-VLT-22

```python
class Scenario:
    @staticmethod
    def swing(release_mm: Mm, duration_s: float, seed: int) -> "Scenario"
    @staticmethod
    def from_reference(path: Path) -> "Scenario"
    def ball(self, t: Ns) -> Vec3 | None
    def spot(self, t: Ns) -> Vec3 | None
    def laser_on(self, t: Ns) -> bool
    calibrations: dict[int, CameraCalibration]
```

#### sim/camera_node_sim.py — CameraNodeSim

- **Responsibility:** node simulator for one camera node, for the control team: sends `Observation` per simulated frame and `CameraCalibration` every 500 ms over UDP, from a `Scenario` (projected through `CameraModel`, no images) or from a recording. Message-level faults: late, missing, malformed, duplicate or reordered messages, session restart, clock offset, sync loss. No camera-node code runs.
- **Traces to:** NF-VLT-31, NF-VLT-22, F-VLT-23

```python
class CameraNodeSim:
    def __init__(self, scenario: Scenario, camera_id: int, link: StateLink, clock: ClockStatus | SimClock, frame_rate_hz: float, faults: MessageFaults | None = None)
    def run(self, until: Ns) -> None
```

_v7 (D-28): the control tests drive it unchanged through `sim/s1_world.CameraNodeSimDriver`, one camera at a time on its own clock set to the shared time. Several CameraNodeSims on one shared clock run one after another and do not work together yet (camera team; documented by an expected-failure test). Multi-camera control tests use the control team's test double `tests/control/synthetic_cameras.py`._

#### sim/galvo_node_sim.py — GalvoNodeSim

- **Responsibility:** node simulator for the galvo node (v8: applies mirror commands): receives Targets through the real `TargetGuard` and `LaserPolicy`, **(v7) until the laser team delivers it, a control-team stand-in without TargetGuard / LaserPolicy is used: it accepts only a matching setup, a not expired target and a transport age ≤ `target_transport_max_age_ms`, applies the newest target with `t_place ≤ now`, turns the laser off after 100 ms without a target, blocks the first epoch of a new control session (D-35);** answers `GalvoStatus` on each applied target and at least every 50 ms, never drives hardware. Faults: restart (new session), silent status, kill switch pressed.
- **Traces to:** NF-VLT-31, F-VLT-25

```python
class GalvoNodeSim:
    def __init__(self, config: Config, link: StateLink, clock: ClockStatus | SimClock, setup_revision: str, monitor: MonitorLink | None = None)   # v7 stand-in
    def next_time(self) -> Ns; def step(self, now: Ns) -> None        # v7: Lockstep participant
    applied: list[Applied]
```

#### sim/control_node_sim.py — ControlNodeSim

- **Responsibility:** node simulator for the control node: sends scripted Targets (tracking paths, static scan points, laser on/off, epochs, expired or malformed targets, silence) and records GalvoStatus.
- **Traces to:** NF-VLT-31

```python
class ControlNodeSim:
    def __init__(self, script: Path, link: StateLink, clock: ClockStatus | SimClock)
    def run(self, until: Ns) -> None
    statuses: list[GalvoStatus]
```

#### sim/replay.py — Replay

- **Responsibility:** runs `ControlNode.step` offline on recorded inputs (reference data set via Scenario, or a session recording — recordings follow with SessionRecorder, S7 part 2) with `SimClock` and a fault schedule (delays, drops, duplicates, restarts, clock steps), without network, and compares decisions.
- **Traces to:** NF-VLT-21, NF-VLT-22, F-VLT-32

```python
class Replay:
    def __init__(self, config: Config, setup: SetupIdentity, scenario: Scenario, camera_factory: CameraFactory | None = None,
                 cameras: tuple[int, ...] = (0,), start_before_ns: int = 0)        # v7 (D-36): S1 source = Scenario + camera factory
    def run(self, until: Ns | None = None) -> ReplayReport          # one SlotRecord per slot: truth, fix, prediction, target, decision, gate result
```

#### sim/lockstep.py — Lockstep (v7)

- **Responsibility:** run node simulators and the control node on one SimClock without threads: every participant names its next event time and is stepped at it, senders before receivers; `MemoryNetwork` gives in-memory StateLinks with the real codec and SequenceTracker, so a Replay needs no network (NF-VLT-22). Optional real-time pacing for `control_node --sim`.
- **Traces to:** NF-VLT-22, NF-VLT-31

```python
class Participant(Protocol): def next_time(self) -> Ns; def step(self, now: Ns) -> None
class SlotDriver:                                # calls ControlNode.step on the grid phase + k · period, as RtLoop
    def __init__(self, step: Callable[[int, Ns], None], clock: SimClock, period_ns: int, phase_ns: int = 0)
class Lockstep:
    def __init__(self, clock: SimClock, participants: list[Participant], realtime: bool = False)
    def run(self, until: Ns) -> None
class MemoryNetwork:
    def link(self, addr: tuple[str, int], peers: dict[str, tuple[str, int]], ...) -> StateLink
```

#### sim/s1_world.py — S1 world (v7)

- **Responsibility:** assemble the S1 skeleton on one PC: camera participants (default: the camera team's CameraNodeSim through `CameraNodeSimDriver`, or a factory), ControlNode, GalvoNodeSim stand-in and SlotDriver on one SimClock, over loopback UDP or MemoryNetwork; the S1 scenarios (held-then-released swing, ball at rest, straight line / circle). Used by `control_node --sim` and Replay.
- **Traces to:** NF-VLT-22, NF-VLT-31

```python
def build_world(config: Config, setup: SetupIdentity, transport: str = "memory", scenario: Scenario | None = None,
                cameras: tuple[int, ...] = (0,), camera_factory: CameraFactory | None = None, start_before_ns: int = 0,
                monitor: MonitorLink | bool | None = None, log: EventLog | None = None, log_dir: Path | None = None) -> World
class CameraNodeSimDriver:       # one unchanged CameraNodeSim on its own clock, stepped one frame at a time
    def __init__(self, scenario: Scenario, camera_id: int, link: StateLink, world_clock: SimClock, setup_revision: str,
                 faults: MessageFaults | None = None, frame_rate_hz: float = 100.0, phase_ns: int = 0)
```

### Pipeline flow

```mermaid
flowchart LR
  subgraph CAM["camera node ×3"]
    FS[FrameSource] --> DET[Detector] --> CN[CameraNode]
    CAL[Calibrator] --> CN
    PC[PoseChecker] -. moved .-> CN
  end
  subgraph CTRL["control node (10 ms slot)"]
    VG[ValidityGate] --> TR[Triangulator] --> PR[Predictor] --> TB[TargetBuilder]
    VG --> ES[EffectSupervisor]
    TR --> ES
    ES --> MM[ModeMachine]
    GC[GalvoCalibration] <--> MM
    MM --> TB
    ES --> RS[RunScorer]
    TB --> CS[ChainStats]
  end
  subgraph GALVO["galvo node"]
    TG[TargetGuard] --> LP[LaserPolicy] --> OS[OutputStream]
    LP --> LG[LaserGuard]
    OS -- heartbeat --> LG
    OS --> WD[HwWatchdog]
  end
  CN -- "Observation / CameraCalibration (UDP)" --> VG
  TB -- "Target (UDP)" --> TG
  GALVO -- "GalvoStatus (UDP)" --> ES
  GALVO -- GalvoStatus --> MM
  OS -- "I2S" --> DAC[PCM5102A] --> DRV[galvo driver] --> MIR[mirrors]
  LG -- "enable GPIO" --> LAS[laser supply switch]
  KS[kill switch] -- "cuts supply" --> LAS
  KS -- "sense GPIO" --> LG
  CAM -. "MonitorMessage" .-> MON[MonitorServer]
  CTRL -. MonitorMessage .-> MON
  GALVO -. MonitorMessage .-> MON
```

### Inter-module interfaces

| From | To | Call / message | Types | Errors |
| --- | --- | --- | --- | --- |
| CameraNode | ControlNode (ValidityGate) | `Observation`, UDP to `ports.observation` (5010), one per frame | §10 + schema file + stage timestamps; int64 as strings | rejected → dropped, counted (F-VLT-23) |
| CameraNode | ControlNode (ValidityGate) | `CameraCalibration`, UDP to `ports.calibration` (5011, v3), every 500 ms | camera-calibration.schema.json | unknown/invalid → camera's frames unused |
| ControlNode (TargetBuilder) | GalvoNode (TargetGuard) | `Target`, UDP to `ports.target` (5020), one per slot (10 ms) | §10 + `session_id`, `setup_revision`, `schema_version`, `purpose`, `t_created_ns` | rejected → dropped, timeout not refreshed |
| GalvoNode | ControlNode (EffectSupervisor, ModeMachine, ChainStats) | `GalvoStatus`, UDP to `ports.galvo_status` (5030), on each newly applied target and ≥ every 50 ms | §10 + envelope fields + sync state | missing > 100 ms or new session → safety fault |
| every node | MonitorServer | `MonitorMessage` and the mirror stream, UDP to `monitor_host`, best effort | §10 | dropped silently, counted at sender |
| ptp4l | ClockStatus | management socket, 20 ms poll | offset ns, port state | no answer → status ages → not synced |
| GalvoNode output loop | LaserGuard | shared memory: request, heartbeat (MonoNs), kill state | `SharedState` (mmap, fixed layout, single writer per field) | stale heartbeat → enable low |
| GalvoNode | HwWatchdog | `feed()` | — | no feed for 1 s → SoC reset |
| ControlNode | ValidityGate → Triangulator → Predictor → EffectSupervisor → ModeMachine → TargetBuilder | in-process calls per slot | signatures above | none raised inside the loop |
| any loop | EventLog, MonitorLink, SessionRecorder | `put_nowait` into bounded queues | dict | full → dropped, counted |

### State machine

Owner: `control/mode_machine.py`. The galvo node keeps only the epoch block (LaserPolicy) and never changes the mode itself. Camera nodes have no mode beyond calibrated / not calibrated.

```mermaid
stateDiagram-v2
  [*] --> START
  START --> CALIBRATING_GALVO: setup valid, ≥2 cameras calibrated+synced, galvo synced, no valid galvo calibration, scan attempts left, kill released
  START --> READY: same, galvo calibration valid
  CALIBRATING_GALVO --> READY: scan ok (model stored)
  CALIBRATING_GALVO --> CALIBRATING_GALVO: scan failed, attempts left (laser off first)
  CALIBRATING_GALVO --> SAFE: safety fault / kill switch / attempts exhausted
  READY --> ARMING_CHECK: kill released, no active or latched fault, setup valid, ≥2 cameras see ball for 2 s
  ARMING_CHECK --> TRACKING: check passed (arm_epoch + 1)
  ARMING_CHECK --> CALIBRATING_GALVO: check failed, attempts left
  ARMING_CHECK --> SAFE: check failed, no attempts left / safety fault / kill switch
  TRACKING --> SAFE: safety fault (F-VLT-21) / kill switch
  READY --> SAFE: safety fault / kill switch
  SAFE --> READY: fault cleared, not latched
  SAFE --> READY: latched, kill switch pressed and released
  note right of TRACKING
    normal (3 cameras) / degraded (2 cameras);
    laser off while < 2 cameras see the ball, ≤ 1 s grace,
    then SAFE
  end note
```

Laser allowed only in ARMING_CHECK (purpose CHECK), CALIBRATING_GALVO (purpose SCAN) and TRACKING with a valid ball state (purpose TRACK) (F-VLT-41). A control-node restart starts in START with a new session; the galvo node blocks the new session's first epoch, so the laser comes on only after a new arming check (F-VLT-21/25). The arming-epoch counter and the scan-attempt counter live in ModeMachine and are reset only at a control-node start.

### Design for testability

- **Clock seam:** every module gets time from `ClockStatus` (shared and monotonic) or as an argument; tests and Replay inject `common/sim_clock.SimClock`. No module reads the system clock directly.
- **Pure per-slot core:** ValidityGate, Triangulator, Predictor, EffectSupervisor, ModeMachine, TargetBuilder, RunScorer, TargetGuard and LaserPolicy have no I/O; ControlNode.step is deterministic for given inputs, so a recorded session replays to identical decisions (F-VLT-32, NF-VLT-22).
- **Hardware seams:** FrameSource, OutputStream, LaserGuard, HwWatchdog and the ptp4l poller are the only modules touching hardware; each has a hardware simulator with the same interface in its node's folder: `camera/sim_camera.SimFrameSource`, `galvo/sim_galvo_hw.SimOutputStream`, `SimGpio`, `SimWatchdog`; the ptp4l poller is covered by `common/sim_clock.SimClock`. The node main receives the real driver or the simulator in its constructor.
- **Network seam:** StateLink over loopback or an in-memory pair; fault injection wraps it (drop, delay, duplicate, reorder, corrupt).
- **Deterministic IDs:** `session_id` comes from an injectable generator.
- **Node simulators (NF-VLT-31):** `sim/` CameraNodeSim, GalvoNodeSim, ControlNodeSim speak the real protocol, so any real node runs against simulated peers. CameraNodeSim and SimFrameSource read the same `sim/scenario.Scenario`, so the camera team (frames → observations) and the control team (observations → targets) test against the same ground truth.
- **Measurement hooks:** RtLoop high-water marks, ChainStats and drop counters are exposed through NodeHealth for NF-VLT-18/19/33 evidence; the mirror stream gives the monitor every loop message and every receive stamp; TracePin puts stage boundaries on the logic analyzer, the independent instrument of NF-VLT-29 (§11.7).

### Scaling strategy

- **Capacity budget:** one installation (§5). Network per peak (proposal): camera → control 3 × 120 /s × ≤ 1400 B ≈ 4 Mbit/s; CameraCalibration 3 × 2 /s × ≤ 1400 B, negligible; control → galvo 100 /s × ≤ 600 B ≈ 0.5 Mbit/s; GalvoStatus ≤ 100 /s × ≤ 400 B ≈ 0.3 Mbit/s; PTP < 0.1 Mbit/s; monitoring ≤ 20 Mbit/s total (images 3 × 5 /s × ≤ 40 kB base64 ≈ 4.8 Mbit/s, mirror stream ≈ 4 Mbit/s: observations ≈ 2, targets and status ≈ 0.8, slot and block records ≈ 0.8 (rev 29), plus status). Busiest link: the control node's port, ≤ 10 Mbit/s of 100 Mbit/s (≤ 50 %, NF-VLT-27). CPU: one core per loop process; camera node = capture + detection loop (core 3), pose check (core 2, 1/s), monitoring and logging (cores 0–1).
- **First bottleneck:** camera-node CPU — detection in Python at 80–120 fps on a Pi 3 (R-1, R-2, NF-VLT-19). **Lever:** lower detection resolution / region of interest around the predicted ball, then lower frame rate within the T1 budget, then a compiled detection kernel (change request). **Trigger:** detection high-water mark > 4 ms or CPU > 75 % in the S2 bench run.
- **Second bottleneck:** galvo output block jitter (R-2). **Lever:** larger ALSA buffer (output budget 2 ms → up to 3 ms from the reserve), isolated core (`isolcpus`). **Trigger:** any underrun in a 10-min S3 run.

### Requirement traceability matrix

| Requirement | Module(s) | Slice | Test (from 30-synthesis.md) |
| --- | --- | --- | --- |
| F-VLT-1 | camera/frame_source, camera/detector, camera/camera_node, common/messages | S2 | filled by synthesis |
| F-VLT-2 | camera/detector, camera/camera_node | S2 | filled by synthesis |
| F-VLT-3 | control/validity_gate, control/triangulator, common/camera_model | S1 | filled by synthesis |
| F-VLT-4 | control/predictor, control/target_builder | S1 | filled by synthesis |
| F-VLT-5 | control/target_builder, common/galvo_model, galvo/target_guard, galvo/output_stream (v8) | S3 | filled by synthesis |
| F-VLT-6 | control/effect_supervisor, common/geometry, common/camera_model, common/galvo_model | S6 | filled by synthesis |
| F-VLT-7 | control/run_scorer, control/effect_supervisor (hit) | S6 | filled by synthesis |
| F-VLT-8 | control/mode_machine, control/target_builder, galvo/laser_policy | S5 | filled by synthesis |
| F-VLT-9 | common/config, galvo/output_stream (v8) | S3 | filled by synthesis |
| F-VLT-10 | galvo/target_guard, galvo/laser_policy | S3 | filled by synthesis |
| F-VLT-11 | control/validity_gate, control/mode_machine | S5 | filled by synthesis |
| F-VLT-12 | camera/calibrator, camera/pose_checker, camera/marker_map, camera/camera_node | S4 | filled by synthesis |
| F-VLT-13 | control/galvo_calibration, control/mode_machine, common/galvo_model | S4 | filled by synthesis |
| F-VLT-14 | deferred (§7) — no module | — | — |
| F-VLT-15 | galvo/output_stream, galvo/laser_guard, common/galvo_model | S3 | filled by synthesis |
| F-VLT-16 | control/effect_supervisor | S5 | filled by synthesis |
| F-VLT-17 | camera/camera_node, common/sequence | S2 | filled by synthesis |
| F-VLT-18 | common/clock_status, common/node_health, monitor/monitor_server | S2 (nodes), S7 (display) | filled by synthesis |
| F-VLT-19 | hardware setup (inspection), deploy/ | S3 | filled by synthesis |
| F-VLT-20 | common/clock_status, control/validity_gate, galvo/laser_policy | S5 | filled by synthesis |
| F-VLT-21 | control/mode_machine, galvo/laser_policy | S5 | filled by synthesis |
| F-VLT-22 | control/validity_gate, control/target_builder, galvo/target_guard | S5 | filled by synthesis |
| F-VLT-23 | common/messages, common/sequence, common/udp_link | S1 | filled by synthesis |
| F-VLT-24 | common/config, common/setup_identity, camera/marker_map, control/validity_gate | S4 | filled by synthesis |
| F-VLT-25 | galvo/galvo_node, control/mode_machine, control/effect_supervisor | S3 | filled by synthesis |
| F-VLT-26 | control/effect_supervisor, control/mode_machine | S5 | filled by synthesis |
| F-VLT-27 | control/triangulator | S5 | filled by synthesis |
| F-VLT-28 | camera/camera_node, control/control_node, galvo/galvo_node, control/mode_machine | S5 | filled by synthesis |
| F-VLT-29 | common/event_log, control/mode_machine, galvo/galvo_node | S5 | filled by synthesis |
| F-VLT-30 | galvo/laser_guard, galvo/laser_policy, control/mode_machine | S3 | filled by synthesis |
| F-VLT-31 | control/galvo_calibration, control/mode_machine | S4 | filled by synthesis |
| F-VLT-32 | control/session_recorder, sim/replay | S7 (after S1) | filled by synthesis |
| F-VLT-33 | common/config, galvo/laser_policy, galvo/output_stream | S7 | filled by synthesis |
| F-VLT-34 | monitor/monitor_server, monitor/dashboard, common/monitor_link | S7 | filled by synthesis |
| F-VLT-35 | control/mode_machine | S5 | filled by synthesis |
| F-VLT-36 | dropped (§7) — no module | — | — |
| F-VLT-37 | common/node_health, monitor/monitor_server, monitor/dashboard | S7 | filled by synthesis |
| F-VLT-38 | camera/camera_node (images), monitor/overlay, monitor/dashboard | S7 | filled by synthesis |
| F-VLT-39 | control/chain_stats, common/monitor_link (mirror stream), monitor/chain, monitor/plausibility, monitor/dashboard | S7 (after S1) | filled by synthesis |
| F-VLT-40 | monitor/monitor_server, common/event_log | S7 | filled by synthesis |
| F-VLT-41 | control/mode_machine | S5 | filled by synthesis |
| F-VLT-42 | control/effect_supervisor, control/mode_machine, control/galvo_calibration | S5 | filled by synthesis |
| F-VLT-43 | camera/frame_source, camera/detector, camera/camera_node, common/clock_status | S2 | filled by synthesis |
| F-VLT-44 | camera/camera_node, control/validity_gate, common/sequence | S4 | filled by synthesis |
| NF-VLT-1 | whole loop; control/run_scorer | S8 | filled by synthesis |
| NF-VLT-2 | laser hardware (inspection) | S8 | filled by synthesis |
| NF-VLT-3 | kill switch hardware; galvo/laser_guard (sense) | S3 | filled by synthesis |
| NF-VLT-4 | dropped (§7) — no module | — | — |
| NF-VLT-5 | common/clock_status, deploy/ (ptp4l) | S2 | filled by synthesis |
| NF-VLT-6 | common/monitor_link, common/event_log | S7 | filled by synthesis |
| NF-VLT-7 | common/monitor_link | S7 | filled by synthesis |
| NF-VLT-8 | common/monitor_link | S7 | filled by synthesis |
| NF-VLT-9 | acceptance procedure | S8 | filled by synthesis |
| NF-VLT-10 | all node mains (no command interface), deploy/ (SSH keys) | S8 | filled by synthesis |
| NF-VLT-11 | monitor/monitor_server | S7 | filled by synthesis |
| NF-VLT-12 | acceptance procedure | S8 | filled by synthesis |
| NF-VLT-13 | deploy/ | S8 | filled by synthesis |
| NF-VLT-14 | module tree | S1 | filled by synthesis |
| NF-VLT-15 | hardware (given) | S8 | filled by synthesis |
| NF-VLT-16 | galvo/laser_guard | S3 | filled by synthesis |
| NF-VLT-17 | camera/detector, setup (ADR-VLT-016) | S2 | filled by synthesis |
| NF-VLT-18 | common/rt_loop, control/chain_stats, whole chain | S8 | filled by synthesis |
| NF-VLT-19 | common/node_health, common/rt_loop | S8 | filled by synthesis |
| NF-VLT-20 | common/clock_status | S8 | filled by synthesis |
| NF-VLT-21 | sim/scenario, camera/sim_camera, sim/replay, recording tool (test_tooling.md) | S4 | filled by synthesis |
| NF-VLT-22 | sim/replay, sim/scenario, common/sim_clock, camera/sim_camera (S2), galvo/sim_galvo_hw (S3), pure per-slot core | S1, S2, S3 | filled by synthesis |
| NF-VLT-23 | fault campaign over all modules | S8 | filled by synthesis |
| NF-VLT-24 | common/clock_status | S2 | filled by synthesis |
| NF-VLT-25 | galvo/laser_guard, enable hardware | S3 | filled by synthesis |
| NF-VLT-26 | §11.2 transactions, all loop modules | S8 | filled by synthesis |
| NF-VLT-27 | common/udp_link, camera/frame_source (one frame buffer) | S1 | filled by synthesis |
| NF-VLT-28 | deploy/ | S8 | filled by synthesis |
| NF-VLT-29 | Saleae Logic 8; common/trace_pin, bench/capture, bench/trace_merge, sim/fault_injector (§11.7) | S2, S5, S8 | filled by synthesis |
| NF-VLT-30 | galvo/hw_watchdog, galvo/galvo_node | S3 | filled by synthesis |
| NF-VLT-31 | sim/camera_node_sim, sim/galvo_node_sim (S1), sim/control_node_sim (S3) | S1, S3 | filled by synthesis |
| NF-VLT-32 | common/galvo_model (envelope), layout (ADR-VLT-016) | S4 | filled by synthesis |
| NF-VLT-33 | common/rt_loop, common/node_health | S8 | filled by synthesis |
| NF-VLT-34 | all detecting modules per reaction matrix | S5 (one each), S8 (campaign) | filled by synthesis |
| NF-VLT-35 | control/triangulator, control/predictor, common/galvo_model, control/effect_supervisor | S8 | filled by synthesis |

No orphan modules: every module above appears in at least one row; `sim/control_node_sim` serves NF-VLT-31, the hardware simulators NF-VLT-22, `common/rt_loop` NF-VLT-33.

### 11.1 Interfaces and messages — camera handoff (ADR-VLT-020)

| Item | Proposal | Machine-readable |
| --- | --- | --- |
| Acquisition profile VLT-CAM-1 | 640 × 480 px output, 80–120 observations/s (frame period ≤ 13 ms); one Observation per captured frame, including "not seen"; only the newest complete frame is processed (no growing queue). Startup auto exposure/gain/white balance ≤ 5 s, then locked until restart; exposure 250–2000 µs, analogue gain 1–8. Rolling shutter only with measured row timing and rectification to frame-mid exposure; timestamp mapping error ≤ 0.5 ms. | `VLT/camera-profile.json` |
| Encoding of all node messages | Every message between the nodes — Observation, CameraCalibration, Target, GalvoStatus and MonitorMessage — is one UTF-8 JSON object in one UDP datagram, with `type` and `schema_version`; int64 as decimal strings; binary data (images) as base64 strings. The only other traffic between the nodes is PTP (IEEE 1588, kernel). | — |
| Transport camera → control | UDP unicast, UTF-8 JSON, ≤ 1400 bytes per datagram, schema version 1; int64 clock values as decimal strings; never retransmitted or queued behind old frames | `VLT/camera-observation.schema.json` |
| Observation | camera ID, sender session, frame sequence, setup revision, profile ID, calibration ID; common frame-mid `t_exposure_ns`; raw `t_ball_sample_ns` / `t_spot_sample_ns` (null if not seen); exposure/gain; rectified ball centre/radius and spot or null; clock offset and sync state; `calibration_valid` (v7, OQ-18). Refines the Observation of §10. | same |
| CameraCalibration | state message every 500 ms: camera/session/profile/setup/calibration IDs, K (9), distortion (k1, k2, p1, p2, k3), rotation (9), translation (3, mm), fit residual, marker count. Control uses frames only after the matching calibration is validated; unknown-calibration frames are dropped. 4–50 markers, IDs 0–49 (DICT_4X4_50, v3). Sent to its own port, bound to the session of the camera's Observations (v3). | `VLT/camera-calibration.schema.json` |
| Identities | `setup_revision` = hash of the fixed installation/profile/marker-map manifest; `calibration_id` per camera result, so a camera restart doesn't change every peer's setup identity | — |
| Sequence numbers | uint32 per session; n is newer than last iff 0 < (n − last) mod 2³² < 2³¹; equal = duplicate; half range = rejected; a datagram from one of the sender's last 8 sessions is older, not a new session (v3). `session_id`: 32 lower-case hex digits, new at every node start | — |
| Ports (v3) | One UDP port per message type; receivers bind their own address from `addresses`; senders may use any source port, the sender is identified from the message. `ports.observation` 5010 (camera → control), `ports.calibration` 5011 (camera → control), `ports.target` 5020 (control → galvo), `ports.galvo_status` 5030 (galvo → control); laptop: `monitor_host` (port 5040, MonitorMessages and mirror stream, decoded by `type`), dashboard HTTP `127.0.0.1:8080`, local browser only (v6); PTP 319/320; SSH 22 (administration only). Camera nodes receive nothing. | `VLT/port-map.md` |
| MonitorMessage (architecture, rev 27) | UDP to the monitoring laptop, JSON, ≤ 60 000 bytes, schema version 1, best effort, never acknowledged | — |
| Target and GalvoStatus (architecture, rev 24) | Same transport rules as Observation (UDP, JSON, ≤ 1400 bytes, schema version 1). Target adds `session_id`, `setup_revision`, `schema_version`, `t_created_ns` and `purpose` (TRACK / SCAN / CHECK / IDLE) to §10; a Target is sent every fusion slot in every mode. GalvoStatus adds `session_id`, `setup_revision`, `schema_version` and the sync state. Observation adds the stage timestamps `t_readout_ns`, `t_detected_ns`, `t_sent_ns` for F-VLT-39. Finding A-4: the schema files are updated when Gate 2 accepts this; done in v3. | `VLT/camera-observation.schema.json`, `VLT/target.schema.json`, `VLT/galvo-status.schema.json` (v3) |

#### MonitorMessage kinds and payloads

_Rev 34, approved by the camera, control and laser teams 2026-12-05 (contract rule, §11.8). Every node pushes through MonitorLink; nothing is acknowledged, nothing waits, and no node checks whether the laptop is there (NF-VLT-6/7/10). All kinds share the MonitorMessage envelope of §10 (`type`, `schema_version`, `node`, `session_id`, `monitor_seq`, `t_ns`, `kind`, `payload`); int64 values are decimal strings. Enum values are lower case except the modes, which use the names of the state machine._

| Kind | Sent by | When / rate | Used for |
| --- | --- | --- | --- |
| `status` | every node | ≤ 20 Hz | live view: mode, camera, galvo and laser state (F-VLT-34) |
| `health` | every node | every 1 s (NodeHealth) | health overview: version, setup, clock, CPU, RAM, rates, drops, loop timing (F-VLT-18, F-VLT-37, NF-VLT-19, NF-VLT-33) |
| `diagnostics` | every node | every 1 s | state and diagnostics since node start for a late connect (F-VLT-40) |
| `event` | every node | at once | every logged event of F-VLT-29, the same entry as in the local log (F-VLT-40) |
| `image` | camera nodes | ≤ `monitor_image_rate_hz` (≤ 5/s) | camera image with the node's own detection (F-VLT-34, F-VLT-38) |
| `run_result` | control node | at each run end | run result (F-VLT-7, ADR-VLT-006) |
| `slot` | control node | every fusion slot (100/s) | what the loop received, discarded and used, ball state, prediction, decision (F-VLT-38, F-VLT-39, §11.7) |
| `target_record` | galvo node | per received Target (≈ 100/s) | accepted or rejected, applied when (F-VLT-39, §11.7) |
| mirror (no kind) | every node | per loop message sent | the sent Observation, CameraCalibration, Target or GalvoStatus, sent a second time unchanged to the laptop and decoded with the same codec; its own `seq` shows gaps (§11.7) |

**Payload `status` — camera node**

| Field | Type | Meaning |
| --- | --- | --- |
| `calibrated` | `bool` | start-up calibration valid and accepted (F-VLT-12) |
| `calibration_id` | `string` or `null` | current calibration |
| `pose_ok` | `bool` | last pose check passed (F-VLT-12) |
| `reprojection_px` | `float32` | residual of the last pose check |
| `frame_rate_fps` | `float32` | captured frames per second over the last 1 s (F-VLT-43) |
| `ball_seen`, `spot_seen` | `bool` | in the newest frame |
| `exposure_us`, `analogue_gain` | `uint32`, `float32` | locked settings (F-VLT-43) |
| `synced`, `clock_offset_ns` | `bool`, `int64` | clock state (F-VLT-18) |

**Payload `status` — control node**

| Field | Type | Meaning |
| --- | --- | --- |
| `mode` | `enum` | `START`, `CALIBRATING_GALVO`, `READY`, `ARMING_CHECK`, `TRACKING`, `SAFE` (F-VLT-41) |
| `degraded` | `bool` | tracking with two cameras (F-VLT-11) |
| `configuration` | `enum` | `normal`, `dry_run_laser`, `dry_run_galvo` (F-VLT-33), `aiming_measurement` (F-VLT-41, v11) |
| `recording` | `bool` | session recording on (F-VLT-32) |
| `armed`, `arm_epoch` | `bool`, `uint32` | arming state (F-VLT-35) |
| `laser_request` | `bool` | laser requested in the last Target |
| `not_armed_reason` | `string` or `null` | why the system is not armed (F-VLT-40) |
| `latch` | object or `null` | active safety latch: `cause`, `t_ns` (F-VLT-21) |
| `camera_status` | object | per camera ID: `usable`, `absent` or `excluded`, with `reason` (F-VLT-11) |
| `aiming_error_mm` | `float32` or `null` | latest aiming error (F-VLT-6) |
| `hit_rate_run`, `hit_rate_last_run` | `float32` or `null` | current and last run (F-VLT-7, F-VLT-34) |
| `galvo` | object | from the last GalvoStatus: `laser_on`, `laser_off_reason`, `age_ms` (F-VLT-25) |
| `synced`, `clock_offset_ns` | `bool`, `int64` | the grandmaster reports offset 0 |

**Payload `status` — galvo node**

| Field | Type | Meaning |
| --- | --- | --- |
| `laser_on` | `bool` | actual state of the enable output |
| `laser_off_reason` | `enum` or `null` | values as in GalvoStatus |
| `kill_switch_pressed` | `bool` | sense contact (F-VLT-30) |
| `blocked_epoch` | `uint32` or `null` | epoch blocked by LaserPolicy (F-VLT-21, F-VLT-25) |
| `target_age_ms` | `float32` | age of the last accepted Target on the local monotonic clock (F-VLT-10) |
| `mirror` | `[x, y]` `float32` | applied mirror command, fraction of full scale (v8, replaces `aim_deg`) |
| `underruns` | `uint32` | output underruns since node start (F-VLT-15) |
| `synced`, `clock_offset_ns` | `bool`, `int64` | clock state (F-VLT-18, F-VLT-20) |

**Payload `health` — every node**

| Field | Type | Meaning |
| --- | --- | --- |
| `software_version` | `string` | git commit of the deployed tree (F-VLT-37) |
| `setup_revision` | `string` | as in the loop messages (F-VLT-24) |
| `node_start_ns` | `int64` | shared-clock time of the node start |
| `clock` | object | `synced`, `offset_ns`, `steps` since start, `stopped` (F-VLT-18, F-VLT-37) |
| `cpu_percent`, `ram_mb` | `float32`, `uint32` | average over the last 1 s (NF-VLT-19) |
| `rates_hz` | object | per message type: `in`, `out` over the last 1 s |
| `dropped` | object | counters since start: `loop_queue`, `monitor_queue`, `socket` |
| `rejected` | object | counters since start per reject reason (F-VLT-23) |
| `loops` | object | per periodic action: `period_min_ms`, `period_max_ms`, `wcet_hwm_ms`, `overruns` (NF-VLT-33) |

**Payload `diagnostics` — every node**

| Field | Type | Meaning |
| --- | --- | --- |
| `state` | object | what a late connect needs: control `mode`, `armed`, `latch`, `kill_switch_pressed`, `not_armed_reason`; camera `calibrated`, `pose_ok`; galvo `laser_on`, `laser_off_reason`, `kill_switch_pressed` (F-VLT-40) |
| `recent` | list, ≤ 20 | last diagnostics and alarms: `t_ns`, `name`, `reason` |
| `counts` | object | per event name: count since node start |

**Payload `event` — every node**

| Field | Type | Meaning |
| --- | --- | --- |
| `name` | `enum` | `mode_change`, `armed`, `disarmed`, `safe`, `latch_set`, `latch_cleared`, `kill_switch`, `degraded`, `alarm`, `sync_lost`, `sync_regained`, `arming_refused`, `scan_started`, `scan_failed`, `scan_given_up`, `setup_invalid`, `run_start`, `run_end`, `calibration_failed`, `camera_moved`, `effect_watchdog_expired`, `fault_reaction`, `injection` (F-VLT-29, F-VLT-42, NF-VLT-29) |
| `t_mono_ns` | `int64` | node's local monotonic time (F-VLT-29) |
| `reason` | `string` or `null` | cause, e.g. the reason for `safe` or `arming_refused` |
| `details` | object | per event: `from`/`to` for `mode_change`; `origin_ns`, `expiry_ns`, `laser_off_request_ns` for `effect_watchdog_expired` (F-VLT-42); fault and stage for `fault_reaction`; schedule entry for `injection` |

**Payload `image` — camera node**

| Field | Type | Meaning |
| --- | --- | --- |
| `frame_seq` | `uint32` | `seq` of the Observation of the same frame |
| `t_exposure_ns` | `int64` | as in the Observation |
| `width`, `height` | `uint16` | ≤ 320 × 240 |
| `jpeg_b64` | `string` | JPEG, base64 (RFC 4648, standard alphabet, padded), ≤ 40 kB |
| `overlay` | object | the node's own detection in this image's pixels: `ball` (`u`, `v`, `radius_px`) or `null`, `spot` (`u`, `v`) or `null` (F-VLT-38) |

**Payload `run_result` — control node**

| Field | Type | Meaning |
| --- | --- | --- |
| `run_id` | `uint32` | per control session |
| `t_start_ns`, `t_end_ns` | `int64` | run start and end (F-VLT-7) |
| `duration_s`, `hit_s`, `gap_s` | `float32` | time-based scoring (ADR-VLT-006) |
| `hit_rate` | `float32` | hit time ÷ duration |
| `outcome` | `enum` | `completed`, `aborted` (aborted runs fail, ADR-VLT-006) |

**Payload `slot` — control node**

| Field | Type | Meaning |
| --- | --- | --- |
| `slot_seq` | `uint32` | per control session |
| `t_slot_ns` | `int64` | fusion step on the shared grid |
| `t_start_ns`, `t_end_ns` | `int64` | execution of the step (NF-VLT-33) |
| `received` | list | per drained Observation: `camera_id`, `session_id`, `seq`, `t_rx_ns` |
| `discarded` | list | `camera_id`, `seq`, `reason` (F-VLT-22, F-VLT-23) |
| `used` | list | `camera_id`, `seq` of the observations fused |
| `ball` | object or `null` | `pos_mm`, `vel_mm_s`, `acc_mm_s2` (each `[x, y, z]`), `residual_px` |
| `prediction` | object or `null` | `t_place_ns`, `aim_mm` `[x, y, z]`, `horizon_ms` |
| `spot_mm` | `[x, y, z]` or `null` | measured spot (F-VLT-38) |
| `mode`, `laser_request` | `enum`, `bool` | decision of the slot |
| `target_seq` | `uint32` or `null` | Target sent in this slot |
| `overrun` | `bool` | step skipped (NF-VLT-18) |

**Payload `target_record` — galvo node**

| Field | Type | Meaning |
| --- | --- | --- |
| `target_seq` | `uint32` | `seq` of the received Target |
| `control_session_id` | `string` | sender session of the Target |
| `t_rx_ns` | `int64` | receive time |
| `accepted` | `bool` | passed TargetGuard |
| `reject_reason` | `string` or `null` | e.g. `expired`, `old_session`, `duplicate`, `setup_mismatch` (F-VLT-22, F-VLT-23) |
| `t_place_ns` | `int64` | requested placement time |
| `t_applied_ns` | `int64` or `null` | start of the output block that first plays it; `null` = expired unused, a miss (F-VLT-39) |
| `laser_on` | `bool` | laser state when applied |

#### Message examples (schema version 1)

One valid example per message, as sent on the wire (UTF-8 JSON, one message per UDP datagram). All examples belong to the same moment: camera 1 sees ball and spot at `t_exposure_ns`; the control node builds a Target from it, the galvo node applies it. Hashes and session IDs are example values.

**`Observation` example**

```json
{
  "type": "Observation",
  "schema_version": 1,
  "profile_id": "VLT-CAM-1",
  "camera_id": 1,
  "session_id": "3f9c2a7e5b1d4c6f8a0e2d4b6c8f1a3e",
  "frame_seq": 48213,
  "setup_revision": "8fb6d5f37e8055ce720bd0b1d56587f88c0071f285966ba17e72b2b12672aa73",
  "calibration_id": "9c738956aad29c37be54c4346790d4f9ea44e8654c697b687dad4977aacb7f43",
  "t_exposure_ns": "1795432800123456789",
  "t_ball_sample_ns": "1795432800123318040",
  "t_spot_sample_ns": "1795432800123288039",
  "exposure_us": 800,
  "analogue_gain": 2.0,
  "ball": {"u": 312.4, "v": 228.9, "radius_px": 15.6},
  "spot": {"u": 314.1, "v": 226.5},
  "clock_offset_ns": "-41250",
  "synced": true,
  "calibration_valid": true,
  "t_readout_ns": "1795432800126856789",
  "t_detected_ns": "1795432800130606789",
  "t_sent_ns": "1795432800130766789"
}
```

**`CameraCalibration` example**

```json
{
  "type": "CameraCalibration",
  "schema_version": 1,
  "profile_id": "VLT-CAM-1",
  "camera_id": 1,
  "session_id": "3f9c2a7e5b1d4c6f8a0e2d4b6c8f1a3e",
  "setup_revision": "8fb6d5f37e8055ce720bd0b1d56587f88c0071f285966ba17e72b2b12672aa73",
  "calibration_id": "9c738956aad29c37be54c4346790d4f9ea44e8654c697b687dad4977aacb7f43",
  "K": [1362.5, 0.0, 321.8, 0.0, 1361.9, 238.4, 0.0, 0.0, 1.0],
  "distortion": [-0.081, 0.142, 0.0004, -0.0002, -0.051],
  "R": [1.0, 0.0, 0.0, 0.0, -0.349, 0.937, 0.0, -0.937, -0.349],
  "t_mm": [201.4, -1437.9, 812.6],
  "reprojection_error_px": 0.21,
  "marker_count": 12,
  "marker_ids": [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11]
}
```

**`Target` example**

```json
{
  "type": "Target",
  "schema_version": 1,
  "session_id": "a1b2c3d4e5f60718293a4b5c6d7e8f90",
  "setup_revision": "8fb6d5f37e8055ce720bd0b1d56587f88c0071f285966ba17e72b2b12672aa73",
  "seq": 120457,
  "purpose": "TRACK",
  "t_created_ns": "1795432800141656789",
  "t_source_ns": "1795432800123456789",
  "t_place_ns": "1795432800145656789",
  "t_valid_until_ns": "1795432800157656789",
  "mirror": {"x": 0.2134, "y": -0.0871},
  "mirror_rate": {"x": -1.92, "y": 0.41},
  "mirror_accel": {"x": 3.7, "y": -0.9},
  "arm_epoch": 7,
  "laser_on": true
}
```

**`GalvoStatus` example**

```json
{
  "type": "GalvoStatus",
  "schema_version": 1,
  "session_id": "0d1e2f30415263748596a7b8c9dae0f1",
  "setup_revision": "8fb6d5f37e8055ce720bd0b1d56587f88c0071f285966ba17e72b2b12672aa73",
  "seq": 88310,
  "applied_target_seq": 120457,
  "t_applied_ns": "1795432800145656789",
  "laser_on": true,
  "laser_off_reason": null,
  "kill_switch_pressed": false,
  "t_laser_change_ns": "1795432758250456789",
  "synced": true,
  "clock_offset_ns": "18730"
}
```

**`MonitorMessage` example** (kind `status`, control node)

```json
{
  "type": "MonitorMessage",
  "schema_version": 1,
  "node": "control",
  "session_id": "a1b2c3d4e5f60718293a4b5c6d7e8f90",
  "monitor_seq": 48211,
  "t_ns": "1795432800153456789",
  "kind": "status",
  "payload": {
    "mode": "TRACKING",
    "degraded": false,
    "configuration": "normal",
    "recording": true,
    "armed": true,
    "arm_epoch": 3,
    "laser_request": true,
    "not_armed_reason": null,
    "latch": null,
    "camera_status": {"0": {"state": "usable"}, "1": {"state": "usable"}, "2": {"state": "usable"}},
    "aiming_error_mm": 3.8,
    "hit_rate_run": 0.97,
    "hit_rate_last_run": 0.94,
    "galvo": {"laser_on": true, "laser_off_reason": null, "age_ms": 7.5},
    "synced": true,
    "clock_offset_ns": "0"
  }
}
```

**`MonitorMessage` example** (kind `image`; `jpeg_b64` shortened — a 320 × 240 JPEG is ≤ 30 kB, ≤ 40 kB as base64)

```json
{
  "type": "MonitorMessage",
  "schema_version": 1,
  "node": "camera1",
  "session_id": "3f9c2a7e5b1d4c6f8a0e2d4b6c8f1a3e",
  "monitor_seq": 20577,
  "t_ns": "1795432800133256789",
  "kind": "image",
  "payload": {
    "frame_seq": 912345,
    "t_exposure_ns": "1795432800123456789",
    "width": 320,
    "height": 240,
    "jpeg_b64": "/9j/4AAQSkZJRgABAQAAAQABAAD/2wBDAAgGBgcGBQgHBwcJCQgKDBQNDAsLDBkSEw8U…",
    "overlay": {
      "ball": {"u": 156.2, "v": 114.5, "radius_px": 7.8},
      "spot": {"u": 157.1, "v": 113.3}
    }
  }
}
```


**`MonitorMessage` example** (kind `health`, galvo node; `setup_revision` shortened)

```json
{
  "type": "MonitorMessage",
  "schema_version": 1,
  "node": "galvo",
  "session_id": "0d1e2f30415263748596a7b8c9dae0f1",
  "monitor_seq": 9120,
  "t_ns": "1795432801000000000",
  "kind": "health",
  "payload": {
    "software_version": "b6660bf",
    "setup_revision": "3f1c…e9",
    "node_start_ns": "1795432500000000000",
    "clock": {"synced": true, "offset_ns": "-41000", "steps": 0, "stopped": false},
    "cpu_percent": 38.0,
    "ram_mb": 141,
    "rates_hz": {"Target": {"in": 100.0, "out": 0.0}, "GalvoStatus": {"in": 0.0, "out": 100.0}},
    "dropped": {"loop_queue": 0, "monitor_queue": 2, "socket": 0},
    "rejected": {"expired": 1},
    "loops": {"output": {"period_min_ms": 0.49, "period_max_ms": 0.52, "wcet_hwm_ms": 0.21, "overruns": 0}}
  }
}
```

**`MonitorMessage` example** (kind `event`, control node)

```json
{
  "type": "MonitorMessage",
  "schema_version": 1,
  "node": "control",
  "session_id": "a1b2c3d4e5f60718293a4b5c6d7e8f90",
  "monitor_seq": 48212,
  "t_ns": "1795432800163456789",
  "kind": "event",
  "payload": {
    "name": "effect_watchdog_expired",
    "t_mono_ns": "912345678901",
    "reason": "no measurable spot for 500 ms",
    "details": {"origin_ns": "1795432799660000000", "expiry_ns": "1795432800160000000", "laser_off_request_ns": "1795432800161000000"}
  }
}
```

**`MonitorMessage` example** (kind `diagnostics`, control node; further entries shortened)

```json
{
  "type": "MonitorMessage",
  "schema_version": 1,
  "node": "control",
  "session_id": "a1b2c3d4e5f60718293a4b5c6d7e8f90",
  "monitor_seq": 48300,
  "t_ns": "1795432801000000000",
  "kind": "diagnostics",
  "payload": {
    "state": {"mode": "SAFE", "armed": false, "latch": {"cause": "effect_watchdog_expired", "t_ns": "1795432800160000000"}, "kill_switch_pressed": false, "not_armed_reason": "safety latch active"},
    "recent": [{"t_ns": "1795432800160000000", "name": "effect_watchdog_expired", "reason": "no measurable spot for 500 ms"}],
    "counts": {"effect_watchdog_expired": 1, "mode_change": 6}
  }
}
```

**`MonitorMessage` example** (kind `slot`, control node)

```json
{
  "type": "MonitorMessage",
  "schema_version": 1,
  "node": "control",
  "session_id": "a1b2c3d4e5f60718293a4b5c6d7e8f90",
  "monitor_seq": 48213,
  "t_ns": "1795432800151000000",
  "kind": "slot",
  "payload": {
    "slot_seq": 30117,
    "t_slot_ns": "1795432800150000000",
    "t_start_ns": "1795432800150210000",
    "t_end_ns": "1795432800150930000",
    "received": [{"camera_id": 0, "session_id": "91aa02c4e6f8a1b3d5c7e9f0a2b4c6d8", "seq": 912344, "t_rx_ns": "1795432800144100000"}, {"camera_id": 1, "session_id": "3f9c2a7e5b1d4c6f8a0e2d4b6c8f1a3e", "seq": 912345, "t_rx_ns": "1795432800146300000"}],
    "discarded": [{"camera_id": 2, "seq": 912001, "reason": "age"}],
    "used": [{"camera_id": 0, "seq": 912344}, {"camera_id": 1, "seq": 912345}],
    "ball": {"pos_mm": [212.3, 198.1, 151.7], "vel_mm_s": [312.0, -20.5, 44.1], "acc_mm_s2": [-1200.0, 60.0, 450.0], "residual_px": 0.8},
    "prediction": {"t_place_ns": "1795432800155000000", "aim_mm": [221.6, 197.5, 153.3], "horizon_ms": 31.6},
    "spot_mm": [209.9, 197.5, 152.4],
    "mode": "TRACKING",
    "laser_request": true,
    "target_seq": 30117,
    "overrun": false
  }
}
```

**`MonitorMessage` example** (kind `target_record`, galvo node)

```json
{
  "type": "MonitorMessage",
  "schema_version": 1,
  "node": "galvo",
  "session_id": "0d1e2f30415263748596a7b8c9dae0f1",
  "monitor_seq": 9121,
  "t_ns": "1795432800155600000",
  "kind": "target_record",
  "payload": {
    "target_seq": 30117,
    "control_session_id": "a1b2c3d4e5f60718293a4b5c6d7e8f90",
    "t_rx_ns": "1795432800151400000",
    "accepted": true,
    "reject_reason": null,
    "t_place_ns": "1795432800155000000",
    "t_applied_ns": "1795432800155000000",
    "laser_on": true
  }
}
```

Owner (role): camera team delivers settings, driver binding, calibration, schema-valid observations and the measured marker corners; control team checks time/validity integration and supplies replay (roles renamed in rev 29: the team has only camera, control and laser team).

### 11.2 Transactions, fault reactions and mode activities

_Rebuilt in rev 26 after the transaction review of 2026-11-17 against [L] p. 36–40, 48–49, 52–53, 76–78, 292–299._ A **transaction** is the causal chain from a physical stimulus through input → action → transmission → reception → output to a physical effect; its deadline runs from the stimulus and is set by the environment (p. 52). It crosses several nodes and has one owner (p. 49, 76). Every stage carries its period, its worst-case execution time (WCET, computation on a node) or worst-case duration (sensor, network, waiting, actuator), its jitter and its error handling, and names its check (p. 77, 294). Independent timers add up to one period each (p. 40, 48); with free-running cameras (no phase-lock, decided 2026-11-17) the control node's wait for its fusion step is such a wait. The worst cases add up to a safe upper bound (p. 76).

Only **T1, T3, T6 and T8** are transactions. Reactions to detected faults (target loss, local galvo faults, galvo hang, no measurable spot, camera data loss) are **fault reactions** (error handling at a stage, p. 295–299); camera reintegration, the arming check and the galvo scan are **mode activities** with a time limit. Monitoring is not a transaction (NF-VLT-26). Owner of every transaction: System design.

Column legend: **WCET** = worst-case execution time of the computation on the node, measured as high-water mark on the target (NF-VLT-33); **worst case** = the stage's total worst-case contribution including waiting, transport and physical delays.

#### T1 tracking — firm, p99 ≤ 45 ms from the physical change of the ball's motion (NF-VLT-18)

| # | Stage | Node / element | What happens | Period | WCET | Worst case | Error handling | Check |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | input | ball → camera sensor | the change of motion waits for the next frame's exposure (up to one frame period at ≥ 80 fps, incl. frame-rate jitter); mid-exposure → readout complete | frame 8.3–12.5 ms | — (sensor) | 13 + 6 = **19 ms** | frame dropped → next frame (inside the wait); no frame for the age limit → fault reaction *camera data loss* | sensor timestamps of the frames (S2); not measured independently |
| 2 | action | camera node: CameraNode, Detector | detect ball and spot, rectify rows, encode, send Observation | frame period | **4 ms** | **4 ms** | overrun → only the newest frame is processed, the late one is dropped and counted | RtLoop high-water mark, 10-min run (S2) |
| 3 | transmission | camera → control, UDP state message ≤ 1400 B | | per frame | — | **1 ms** | lost → next frame; no retransmission (NF-VLT-27) | integration test (S1/S2) |
| 4 | reception | control node: StateLink, ValidityGate | wait for the next fusion step (independent 10 ms timer) + grid jitter; newest valid observation per camera wins | 10 ms | — | 10 + 1 = **11 ms** | invalid, old, unsynced → dropped (F-VLT-22/23) | replay boundary tests; integration test |
| 5 | action | control node: ControlNode.step | gate, triangulate, predict (constant acceleration) to t_place, supervise, mode, build and send Target | 10 ms | **1 ms** | **1 ms** | overrun → step skipped and counted; targets expire, never late (NF-VLT-18) | RtLoop high-water mark (S1/S8) |
| 6 | transmission | control → galvo, UDP state message | | 10 ms | — | **1 ms** | lost → previous target until its expiry, then laser off; 100 ms → fault reaction *target loss* | integration test (S3) |
| 7 | reception | galvo node: TargetGuard, OutputStream | wait until t_place = fusion step + 5 ms; samples are written ahead by the ALSA delay so they play at t_place | output block 0.5 ms | **0.25 ms** per block | **3 ms** | expired → not used, counts as a miss | SimOutputStream (S3), chain stats |
| 8 | output | DAC → driver → mirrors | analog output, mirror step and settling to the aim ("spot placed") | — | — (hardware) | **1 ms** | — (actuator) | stage budget; galvo trace pulse at apply on the logic analyzer (NF-VLT-29, S8) |
| | **end to end** | | | | | **41 ms** of 45 ms, slack **4 ms** | | independent measurement, 10-min run (S8) |

**Stages the nodes can measure (v9).** The timestamps of Observation, slot, Target and GalvoStatus separate five stages; ChainStats and PlausibilityChecker use them with these budgets: `camera_input` (exposure → readout, the readout part of row 1) 6 ms, `camera_action` (row 2) 4 ms, `to_control` (rows 3–4) 1 + 11 = 12 ms, `control_action` (row 5) 1 ms, `to_galvo` (rows 6–7, Target created → applied at t_place) 5 ms. `to_galvo` takes the whole placement lead minus the control action, so `control_action` + `to_galvo` = 5 ms by design (finding S7-3). Row 8 is measured only by the independent measurement (NF-VLT-29). **v10:** the chain statistics add two stages so that `end_to_end` covers the whole chain and is compared with the 45 ms deadline: `frame_wait` (the wait part of row 1, the measured interval to the previous frame of the same camera) 13 ms before the exposure, and `mirror_settle` (row 8) 1 ms after the apply, a constant from this table. `end_to_end` = `frame_wait` + exposure → applied + `mirror_settle`.

Derivation of 45 ms (process, p. 52): with constant-acceleration prediction, the aiming error added over a 45 ms horizon in the operating envelope (≤ 1000 mm/s, ≤ 4000 mm/s²; 1 m pendulum) is ≈ 3.9 mm while swinging (jerk 0.14 + velocity noise 2.25 + time error 1.5 mm) and ≈ 6.9 mm at release (+ 3.0 mm for the unseen acceleration step), inside the 8 mm share of the error budget (ADR-VLT-022); the release term reaches 8 mm at ≈ 51 ms. A constant-velocity model alone would need 7.8 mm, so constant acceleration is **mandatory** (Predictor). The velocity noise (σ_v ≈ 50 mm/s) is an assumption: S1 proves the prediction error p99 ≤ 8 mm at a 45 ms horizon by replay, S2 measures the real detection noise.

**Compact setup (ADR-VLT-026, 2026-12-03):** envelope ≤ 500 mm/s, ≤ 1500 mm/s², prediction-and-timing share 4 mm (NF-VLT-35). Scaling the terms above [estimated]: ≈ 3.1 mm while swinging (jerk ≈ 0.07 + velocity noise 2.25 + time error 0.75 mm) and ≈ 4.2 mm at release (+ ≈ 1.1 mm for the acceleration step). The velocity-noise term does not shrink with the envelope, so the release case is ≈ 0.2 mm above the 4 mm share unless the measured noise is below the assumed σ_v. The derivation is redone in ADR-VLT-022 with the detection noise measured in S2; S1 proves p99 ≤ 4 mm at 45 ms by replay.

#### T3 unsafe-condition shutdown — hard, 100 ms from the physical event (NF-VLT-26)

Stimulus: the spot > 20 mm outside the cube (F-VLT-26), the ball seen by fewer than two cameras (F-VLT-11), or a spot seen while the laser is off (F-VLT-16). No qualification time.

| # | Stage | Node / element | What happens | Period | WCET | Worst case | Error handling | Check |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | input | condition → camera sensors | next frame of each camera that shows it, readout | frame period | — | **19 ms** | as T1 | condition injected, frame timestamps |
| 2 | action | camera node | detection | frame period | **4 ms** | **4 ms** | as T1 | high-water mark |
| 3 | transmission | camera → control | | per frame | — | **1 ms** | as T1 | integration test |
| 4 | reception | control node | wait for the next fusion step | 10 ms | — | **11 ms** | as T1 | replay |
| 5 | action | control node: EffectSupervisor, ModeMachine, TargetBuilder | condition check, alarm/safe decision, Target with laser off | 10 ms | **1 ms** | **1 ms** | — | replay, fault campaign |
| 6 | transmission | control → galvo | | 10 ms | — | **1 ms** | lost → fault reaction *target loss* | integration test |
| 7 | reception | galvo node: TargetGuard, LaserPolicy | a laser-off Target acts **on reception**, in the next output block (not at t_place) | 0.5 ms | **0.25 ms** | **0.5 ms** | — | SimGpio (S3) |
| 8 | output | LaserGuard → enable GPIO → laser supply | LaserGuard poll, enable low, supply switch-off and laser decay | 1 ms | **0.05 ms** | 1 + 8 = **9 ms** | — | laser-enable edge on the logic analyzer (S3/S8); switch-off delay estimated (A-3) |
| | **end to end** | | | | | **46.5 ms** of 100 ms, slack **53.5 ms** | | independent measurement (S8) |

For a spot seen while the laser is off (F-VLT-16) the laser is already off: the effect is the alarm and the latched safe state at stage 5 (≈ 36 ms). A laser stuck on in hardware is not reachable by software (kill switch residual, NF-VLT-23).

#### T6 effect supervision — hard, 600 ms from the physical misaim (NF-VLT-26, F-VLT-26)

Stimulus: the spot lands off the ball (mirror blocked or misaimed) so that the aiming error exceeds 50 mm.

| # | Stage | Node / element | What happens | Period | WCET | Worst case | Error handling | Check |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | input | misaim → camera sensors | next frame showing the aiming error > 50 mm (its exposure starts the 500 ms) | frame period | — | **13 ms** | — | exposure timestamps + log |
| 2 | action | control node: EffectSupervisor | persistence: error stays > 50 mm for 500 ms from that exposure (exposure timestamps); camera readout, detection, transmission and reception of later frames run inside this window | 10 ms | within T1 stage 5 | **500 ms** | a measured error ≤ 50 mm ends the episode; unmeasurable → F-VLT-42 | replay boundary tests |
| 3 | reception | control node | expiry noticed at the first fusion step after it; a good measurement still in flight does not cancel it | 10 ms | — | **11 ms** | — | replay |
| 4 | action | control node: ModeMachine, TargetBuilder | alarm, latched safe state, Target with laser off | 10 ms | **1 ms** | **1 ms** | — | fault campaign |
| 5 | transmission | control → galvo | | 10 ms | — | **1 ms** | lost → *target loss* | integration test |
| 6 | reception | galvo node | acts on reception | 0.5 ms | **0.25 ms** | **0.5 ms** | — | SimGpio |
| 7 | output | LaserGuard → laser supply | | 1 ms | **0.05 ms** | **9 ms** | — | laser-enable edge on the logic analyzer |
| | **end to end** | | | | | **535.5 ms** of 600 ms, slack **64.5 ms** | | independent measurement, ≥ 10 injections (S8) |

#### T8 kill switch — firm, 100 ms from the press to the safe state (NF-VLT-26, F-VLT-30)

The laser supply is cut by the switch itself (NF-VLT-3), outside the computer system. The transaction makes the system safe so that releasing the switch can't re-enable the laser. Firm: a late safe state is useless but harmless, because the laser is already off and the galvo node blocks the arming epoch on its own.

| # | Stage | Node / element | What happens | Period | WCET | Worst case | Error handling | Check |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | input | switch → sense GPIO → LaserGuard | poll every 1 ms; the first "pressed" edge counts at once (only the release is debounced, 20 ms stable); open wire = pressed | 1 ms | **0.05 ms** | **1 ms** | — | SimGpio (S3), scope |
| 2 | action | galvo node: LaserPolicy, GalvoNode | block the current epoch; GalvoStatus with `kill_switch_pressed` in the next block | 0.5 ms | **0.25 ms** | **0.5 ms** | — | SimGpio |
| 3 | transmission | galvo → control, GalvoStatus | | ≤ 50 ms or at once | — | **1 ms** | lost → the next status (≤ 50 ms) | integration test |
| 4 | reception | control node | wait for the next fusion step | 10 ms | — | **11 ms** | — | replay |
| 5 | action / output | control node: ModeMachine | SAFE (disarmed), logged; every following Target has the laser off | 10 ms | **1 ms** | **1 ms** | — | fault campaign |
| | **end to end** | | | | | **14.5 ms** of 100 ms, slack **85.5 ms** | | log against the press (S3/S8) |

The display of the safe state is monitoring, not part of T8; F-VLT-30's "shown within 100 ms" is met by the immediate event push (≈ 35 ms).

#### Fault reactions (not transactions)

| Fault reaction | Origin | Detection | Reaction | Worst case | Deadline (class) | Requirement |
| --- | --- | --- | --- | --- | --- | --- |
| target loss | last fresh valid target received by the galvo node | TargetGuard, local monotonic timeout 100 ms | laser off, epoch blocked | 100 + 0.5 + 1 + 8 = **109.5 ms** | 110 ms (hard) — slack 0.5 ms, depends on the switch-off delay (A-3) | F-VLT-10 |
| local galvo fault: output stream interrupted | ALSA underrun | next block write | laser off, epoch blocked | 0.5 + 1 + 8 = **9.5 ms** | 100 ms (hard) | F-VLT-15 |
| local galvo fault: galvo restart | reset of the galvo node | hardware: enable pin pulled down during reset and boot; control sees the new session | laser off at once (NF-VLT-25); control → SAFE ≤ 50 + 11 ms | **< 1 ms** (laser), 61 ms (safe state) | 100 ms (hard) | F-VLT-25, NF-VLT-25 |
| galvo hang | output loop stops | LaserGuard: heartbeat older than 20 ms; backstop: on-chip watchdog, no feed for 1 s | enable low; backstop: SoC reset | 20 + 1 + 8 = **29 ms**; backstop ≤ **1 s** | 1 s (hard) | NF-VLT-30 |
| no measurable spot | exposure time of the last good measurement, or the first laser-on placement (local monotonic) | EffectSupervisor watchdog 500 ms | tracking: alarm, latched safe state; scan or check: fails | 500 + 11 + 1 + 1 + 0.5 + 9 = **522.5 ms** | 600 ms (hard) | F-VLT-42 |
| camera data loss: camera absent | exposure of the camera's last valid observation | ValidityGate: age > 25 ms at a fusion step | camera excluded; < 2 usable → laser off | 25 + 11 + 1 + 1 + 0.5 + 9 = **47.5 ms** | 100 ms (hard) | F-VLT-11/22 |
| camera data loss: sync loss on a camera | the camera's offset crosses 0.5 ms | ClockStatus poll every 20 ms → `synced` false in the next Observation | camera excluded; < 2 usable → laser off | 20 + 24 + 11 + 11.5 = **66.5 ms** | 100 ms (hard) | F-VLT-20/22 |
| sync loss on the galvo node | the galvo node's offset crosses 0.5 ms | ClockStatus poll every 20 ms | LaserPolicy: laser off, epoch blocked | 20 + 0.5 + 9 = **29.5 ms** | 100 ms (hard) | F-VLT-20 |
| sync status stops (ptp4l dead) | last sync status | status age > 100 ms | as sync loss | 100 + reaction ≈ **110 ms** from the last status | the deadline counts from the offset leaving 0.5 ms: with a clock drift ≤ 50 ppm that takes ≥ 10 s after the last good status, so the reaction comes long before the safety condition | F-VLT-22 |

#### Mode activities (not transactions)

| Mode activity | Start → end | Composition | Worst case | Limit |
| --- | --- | --- | --- | --- |
| camera reintegration | camera node start → its observations count again | clock sync, start-up calibration ≤ 10 s (F-VLT-12), CameraCalibration every 500 ms, validation at the control node | ≈ 10.5 s after sync | none (F-VLT-17) |
| arming check | check start → armed or refused | 3 points × ≤ 250 ms (settle 5 ms, spot seen by ≥ 2 cameras in ≥ 2 frames, 5 mm check); laser off on failure 10 ms | **760 ms** | 1 s (F-VLT-31) |
| galvo scan | scan start → model stored or failed | 27 points (9 per plane: floor and two far walls, ADR-VLT-026) × ≤ 250 ms + fit ≤ 2 s; laser off 10 ms | **≈ 9 s** | 60 s per attempt (F-VLT-13) |

#### Numeric validity limits (with T1, ADR-VLT-021)

Fusion period 10 ms, placement 5 ms after the fusion step; frame rate ≥ 80 fps, free-running; observation age ≤ 25 ms; exposure skew ≤ 20 ms; prediction horizon ≤ 45 ms; target transport age ≤ 5 ms; oldest source to target use ≤ 45 ms (Gate 2, follows from the target expiry of A-1); target expiry min(t_place + fusion period + g, oldest source + prediction horizon), exclusive (finding A-1); sync-status age ≤ 100 ms, polled every 20 ms; future-timestamp tolerance 2 ms; galvo interpolation period ≤ 0.5 ms.

### 11.3 Global time

- **Precision** π ≤ 1 ms between any two nodes is given (NF-VLT-5, NF-VLT-24), so every node must stay within π/2 = 0.5 ms of the PTP reference ([L] p. 92).
- **Granularity** g = 2 ms. Derivation: the reasonableness condition requires g > π ([L] p. 92); the next value above π = 1 ms that divides the 10 ms fusion period evenly is 2 ms. Consequence: the temporal order of events on different nodes is only established when their timestamps differ by more than 2g = 4 ms ([L] p. 146–148); closer events are treated as simultaneous.
- **Camera timestamps** must map to the shared clock with ≤ 0.5 ms error, so π + mapping error stays below g.

### 11.4 Integration tests

Every transaction and fault reaction is measured with the logic analyzer (NF-VLT-29) from its first electrical point (a trace pulse, the kill-switch edge or the logged injection) to the laser-enable edge or the galvo trace pulse at apply. The input stage before the first trace pulse and the physical output after the enable edge are taken from the node timestamps and the stage budgets of §11.2 (no optical stimulus or sensor).

| Transaction / reaction | End-to-end measurement on the hardware | Faults injected (NF-VLT-23) |
| --- | --- | --- |
| T1 | exposure time (Observation) → camera trace pulse → control and galvo trace pulses on the logic analyzer (NF-VLT-29); 10-min loaded run, p99 and maximum, per-stage high-water marks against the T1 table | malformed observations: invalid JSON, unknown schema version, missing fields, datagram > 1400 bytes, NaN/±Inf coordinates → dropped and logged, no crash or memory growth (F-VLT-23); duplicate, out-of-order and wrapped sequence numbers → only newer frames used (11.1) |
| T1 degraded / camera data loss | laser-enable line and galvo trace pulses against the injection time | unplug one camera while tracking → excluded ≤ 100 ms, tracking continues with two cameras, no laser interruption (F-VLT-11); unplug a second camera → laser off ≤ 100 ms, safe state |
| camera data loss (sync) | as above | 50 ms clock step or suppressed PTP on a camera node → node not synced, its observations excluded ≤ 100 ms, diagnostic logged (F-VLT-20/22) |
| T3 | laser-enable edge against the exposure time of the first frame showing the condition (spot driven outside the cube; ball covered for two cameras; second pointer while disarmed) | spot > 20 mm outside the cube → laser off ≤ 100 ms, alarm, latched (F-VLT-26); ball covered for two cameras → laser off ≤ 100 ms (F-VLT-11); foreign spot while off → alarm, safe (F-VLT-16) |
| camera moved | log of the pose check | displace a calibrated camera while tracking → reprojection error > 2 px detected within 1 s, camera absent, degraded mode (F-VLT-12) |
| target loss | laser-enable edge against the last galvo trace pulse before the cable pull | unplug the control node's cable → laser off ≤ 110 ms (F-VLT-10) |
| T6 | laser-enable edge against the exposure time of the first frame with the misaim (mirror blocked, or calibration offset loaded) | block one mirror axis or load a galvo calibration with a 60 mm offset while tracking → laser off ≤ 600 ms, alarm, latched safe state (F-VLT-26); unplug the I2S data line with an observable effect (F-VLT-15) |
| no measurable spot | laser-enable edge against the last good measurement in the log | cover the ball so that the spot is unmeasurable while the laser is on → laser off ≤ 600 ms (F-VLT-42); same during scan and check → scan or check fails |
| local galvo faults | laser-enable line (profile B) | starve the output stream (test profile) → laser off ≤ 100 ms (F-VLT-15); reset the galvo node → laser off at once, control safe ≤ 100 ms (F-VLT-25) |
| galvo hang | laser-enable line against the logged SIGSTOP time (profile B) | SIGSTOP of the galvo output loop with the laser on → laser off ≤ 30 ms by LaserGuard; SIGSTOP of both galvo processes → laser off ≤ 1 s by the on-chip watchdog and the node reboots into the ground state (NF-VLT-30) |
| T8 kill switch | kill-switch edge on the logic analyzer against the safe-state event in the log | press during tracking → laser off at once, SAFE ≤ 100 ms in the log, shown on the display ≤ 100 ms; bouncing contact → no false release; release → laser stays off until a new arming check; unplug the sense wire → reported as pressed (F-VLT-30) |
| arming check | log and laser-enable line (laser-on time ≤ 1 s) | load a calibration with an offset → arming refused, scan starts by itself (F-VLT-31); hide one check point → check fails, no arming |
| galvo scan | log (≤ 60 s per attempt) | start without a galvo calibration → scan ≤ 60 s, residual reported; kill switch mid-scan → aborted, previous calibration kept; cover the spot for every scan → 2 failed attempts, no further scan, diagnostic (F-VLT-13) |

Accuracy reference plan (ADR-VLT-022, `VLT/camera-reference-plan.json`): ten independently measured static positions (uncertainty ≤ 2 mm), three reference swings (110/130/150 mm, ADR-VLT-026), laser on/off and no-ball cases, second review of ≥ 10 % of the annotations. Combined error budget against the 20 mm ball radius (NF-VLT-35, ADR-VLT-026): perception ≤ 6 mm, prediction and timing ≤ 4 mm, galvo placement ≤ 5 mm (all p99), reserve 2 mm. Fault injection per transaction and fault reaction ([L] p. 283–284) is the third column of the table above; each row is injected ≥ 10 times in the S8 campaign (NF-VLT-34).

### 11.5 Reference installation (ADR-VLT-016, amended by ADR-VLT-026)

400 mm cube (ADR-VLT-026, accepted 2026-12-03); nominal rest centre (200, 200, 150) mm, pendulum pivot (200, 200, 1150) mm on a bridge cross-member along y at x = 200 mm, ≤ 40 mm wide; white 40 mm table-tennis ball on a 1000 mm suspension; deflection 100–150 mm; speed ≤ 500 mm/s, acceleration ≤ 1500 mm/s²; matte grey floor and far walls; normal room lighting; cameras at (−1440, 200, 810), (200, −1440, 810), (490, −240, 1760) mm, all aimed at (200, 200, 200) mm; one camera mode (640 × 480) for calibration, galvo scan, arming check and tracking, with the whole cube in every image and ≥ 10 px margin; any two camera axes ≥ 54° apart; 12 ArUco markers (DICT_4X4_50, 90 mm coded square + 15 mm white margin), 4 per panel at local centres (100, 100), (300, 100), (100, 300), (300, 300) mm on the floor, the far x wall (x = 400) and the far y wall (y = 400), shortest marker side ≥ 19 px; galvo scan grid u/v ∈ {20, 200, 380} mm on each panel (27 points, each seen by ≥ 2 cameras); arming check points (380, 200, 0), (400, 200, 380), (380, 400, 200) mm; galvo at (−1600, −1600, 2000) mm aimed at (200, 200, 200) mm, needing ≥ 6.9° usable half-angle, within the unamplified DAC range of ±8.9° (OQ-4; to be confirmed by the laser team).

### 11.6 Open bench checks (carried past Gate 2)

- R-2 (ADR-VLT-023): Python galvo output loop — block jitter and ALSA underruns over a 10-min run (S3), and Python detection time per frame on the camera node (S2). Owner: laser team (galvo part), camera team (camera part).
- Laser switch-off delay (supply switch + module decay): no optical measurement (rev 31); estimated from the datasheets of the supply switch and the laser module; it sets `laser_switch_off_delay_ms` for F-VLT-16 and the 8 ms output budget of T3, T6 and the fault reactions; target loss has only 0.5 ms slack (finding A-3). Owner: laser team.

- Can a Pi 3 run 80–120 fps capture with detection and JSON output per camera within NF-VLT-19 (CPU ≤ 75 %, RAM ≤ 50 %)? Owner: camera team.
- Camera fixed: Camera Module v2.1 (IMX219, rolling shutter). Its 640 × 480 mode (≈ 103 fps) uses a cropped 1280 × 960 sensor area, so the field of view shrinks to ≈ 26.5° × 20°; the 800 mm layout of ADR-VLT-016/020 needed ≥ 45°; the compact setup (ADR-VLT-026, accepted 2026-12-03) fits the 400 mm cube into this field of view from ≈ 1.6–1.75 m. The full-area 1640 × 1232 mode keeps 62.2° × 48.8° but reaches only ≈ 42 fps, below the proposed 80–120 fps. Owner: camera team, with the control team (camera distance, frame rate vs. T1 budget). Rolling shutter needs the row-time rectification of ADR-VLT-020.

### 11.7 Integration test debugging (M3)

_Rev 29, decided with the team on 2026-11-17. Purpose: when an end-to-end test of §11.4 fails on the assembled system with live data, the team finds the cause quickly. Owners are the three node teams (camera, control, laser team); there is no separate integration team._

**Principle.** The monitor is the first and main debugging tool: it receives every loop message through the mirror stream and shows which transaction, stage and node fails (F-VLT-34, F-VLT-37, F-VLT-39, F-VLT-40). Further tools exist only where the monitor can't reach:

| Limit of the monitor | Consequence | Tool |
| --- | --- | --- |
| It is self-reported: all its times come from the node clocks | a wrong clock or a wrong timestamp gives plausible but wrong numbers | logic analyzer with trace pins (NF-VLT-29) |
| It doesn't see the electrical outputs | laser commanded off ≠ enable line low; kill switch pressed ≠ reported | logic analyzer on the laser-enable and kill-switch lines |
| It is best effort (NF-VLT-6) | its own input can have gaps | sequence check of its input, "monitor data incomplete" |
| It shows a failure once | the cause needs the same inputs again | SessionRecorder and Replay (F-VLT-32, NF-VLT-22) |
| It can't trigger rare faults | a fault seen once a day is debugged by provoking it | FaultInjector and the physical injection kit |

**Test bench.**

| Element | Setup |
| --- | --- |
| Nodes | the demo setup: 3 camera nodes, control node (PTP grandmaster), galvo node with DAC, galvo driver and laser supply switch; Raspberry Pi 3 B+ (NF-VLT-15); test profile of the node image with FaultInjector installed (never in the demo image) |
| Network | the isolated demo switch (NF-VLT-15/20); monitoring laptop on the same switch, optional: the nodes run identically without it |
| Monitor | MonitorServer and dashboard on the laptop; receives the mirror stream, runs the plausibility checks, keeps the incident list, saves a session file |
| Instrument | Saleae Logic 8 on the laptop (Logic 2 software and automation API), inputs at 3.3 V logic, sampled at ≥ 10 MS/s (≤ 0.1 µs resolution, far below every budget) |
| Trace pins | one GPIO per node (TracePin): ≈ 10 µs pulse at each traced stage boundary, 1 ms pulse at each full second of the shared clock |

Wiring profiles (8 channels):

| Ch | Profile A "chain" (T1, T3, T6, T8, target loss, camera data loss, no measurable spot) | Profile B "galvo" (local galvo faults, galvo hang) |
| --- | --- | --- |
| 0 | laser enable (GPIO side only; the laser housing is at supply potential, NF-VLT-16) | laser enable |
| 1 | kill-switch contact | kill-switch contact |
| 2 | control trace pin | control trace pin |
| 3 | galvo trace pin | galvo trace pin |
| 4 | camera 0 trace pin | LaserGuard heartbeat pin |
| 5 | camera 1 trace pin | watchdog feed pin |
| 6 | camera 2 trace pin | free |
| 7 | free | free |

No optical stimulus or sensor is used (team decision, rev 30). The analyzer therefore sees the system from the first camera trace pulse to the laser-enable edge: the input stage before it (waiting for the exposure, exposure and readout) and the physical output after it (mirror settling, laser supply switch-off and decay) are not measured independently. They are taken from the nodes' own timestamps (`t_exposure_ns`, `t_readout_ns`, checked against the exposure-time mapping, F-VLT-18) and from the stage budgets of §11.2; NF-VLT-29 is met for the electrical part of each chain.

**How events are timestamped.** Two independent timelines: (1) the shared PTP clock of the nodes: stage stamps in the messages (`t_exposure_ns`, `t_readout_ns`, `t_detected_ns`, `t_sent_ns`, `t_created_ns`, `t_applied_ns`) and receive stamps that the control and galvo nodes take on arrival and send in the mirror stream; (2) the analyzer's own crystal: laser enable, kill switch and trace pins. TraceMerge aligns (2) to (1) through the full-second marks; the spread of the marks of the five nodes is the clock precision π, measured independently in every capture (NF-VLT-5 ≤ 1 ms).

**Trace points per transaction.**

| Stage (T1 chain, §11.2) | Observed by | Collected in |
| --- | --- | --- |
| physical change of the ball | not observed independently; the earliest point is the exposure (`t_exposure_ns`, self-reported, mapping checked in S2, F-VLT-18) | mirror stream → monitor |
| input: exposure, readout | `t_exposure_ns`, `t_readout_ns` in the Observation | mirror stream → monitor |
| action camera: detection, encoding | `t_detected_ns`, `t_sent_ns`; camera trace pin at send | mirror stream; analyzer |
| transmission camera → control | `t_sent_ns` → control receive stamp | slot record in the mirror stream |
| reception control: waiting for the slot | receive stamp → slot start; control trace pin at slot start | slot record; analyzer |
| action control: fusion, prediction | slot start → `t_created_ns`; RtLoop high-water mark | slot record; health values |
| transmission control → galvo | `t_created_ns` → galvo receive stamp; control trace pin at send | galvo record in the mirror stream; analyzer |
| reception galvo: waiting until placement | receive stamp → `t_place_ns` | galvo record |
| output: DAC, mirrors | `t_applied_ns`; galvo trace pin at apply | GalvoStatus; analyzer |
| spot placed | not observed independently; the last electrical point is the galvo trace pulse at apply, mirror settling is budgeted (1 ms) | analyzer; stage budget |

T3 and T6 use the same points; their output stage ends at the laser-enable edge (supply switch-off and decay budgeted, 8 ms). T8 starts at the kill-switch edge and ends at the safe-state event in the mirror stream. The fault reactions start at the injection logged by FaultInjector (or, for physical faults, at the last valid message before the fault, e.g. the last "Target applied" pulse for target loss) and end at the laser-enable edge (profile B for galvo hang and local galvo faults). Every number is collected the same way: the monitor computes per-stage and end-to-end statistics live (ChainStats, F-VLT-39) and saves them per run; TraceMerge adds the analyzer times after the run.

**Debugging order.**

| Step | Question | Tool | Leads to |
| --- | --- | --- | --- |
| 1 Transaction | Which transaction or fault reaction failed, and how (deadline, wrong value, wrong reaction)? | monitor: alarms, latch cause, laser-off reason, incident list | the incident with its transaction and time |
| 2 Stage | Which stage exceeded its budget, or where did the value go wrong? | monitor: incident drill-down (stage times of that position update), ChainStats per stage vs the stage budgets of the transaction tables (§11.2) | one stage of one transaction |
| 3 Trust check | Is the monitor right? | analyzer capture (BenchCapture, TraceMerge): instrument vs self-reported times; π from the full-second marks | if they differ by > π: clock or timestamp mapping first (F-VLT-18, F-VLT-20) |
| 4 Node | Which node, and why? | monitor health (CPU, RAM, RtLoop high-water marks, drop counters, clock offset), EventLog of the node | one node and its state at that time |
| 5 Message | Which message was lost, late, rejected or wrong? | monitor plausibility checks: sent vs received per sequence number, rejection reasons in the slot and galvo records | one message |
| 6 Reproduce | Functional or timing? | Replay of the SessionRecorder recording (below) | a failing module test, or a timing fix |
| 7 Isolate | Does it persist with a peer replaced? | node simulator in place of the suspect peer (NF-VLT-31) | the node is cleared or confirmed |

**Timing violation or functional error.** The deterministic Replay (NF-VLT-22) is the referee: it runs the same logic on the same recorded inputs without real time.

1. **Value wrong?** If Replay reproduces the wrong decision → **functional error** → module test, offline, no hardware. If the value is wrong only live and Replay is correct → the live system used different inputs or a different order (stale observation, exposure skew, expired target) → **timing error that shows as a value error**.
2. **Value right but late?** Deadline miss on the instrument or a stage over its WCET in the monitor → **timing violation** → stage → node → message (steps 2–5).
3. **Instrument and monitor disagree by more than π?** → **measurement or clock error**; it is investigated first, because steps 1 and 2 depend on the timestamps.

**Reproducing a failure.**

- **Recording.** Every test configuration sets `record_session`: SessionRecorder writes everything the control loop used, lossless and bounded (F-VLT-32). The monitor saves its session file (mirror stream, incidents, statistics) and the analyzer capture is kept. The three files, the deployed git commit and `setup_revision` are stored together as one failure record.
- **Replay.** The recording replays offline to the same decisions; the failing step becomes a regression test. The reference data set (NF-VLT-21) gives known ground truth for detection, triangulation and aiming.
- **Fault injection.** FaultInjector runs a local schedule in the test profile (no network command, NF-VLT-10); physical faults use the injection kit by hand. Each case is repeated ≥ 10 times (NF-VLT-29, NF-VLT-34).
- **Isolation.** Node simulators (NF-VLT-31) and hardware simulators (NF-VLT-22) replay the failing input against one real node.

**Integration tools.** Ready dates are relative to the slices (§11); S7 is built right after S1.

| Tool | Purpose | Requirement / test | Owner | Ready |
| --- | --- | --- | --- | --- |
| Monitor debugging functions: mirror stream (MonitorLink), PlausibilityChecker, incident list with drill-down, session file | step 1–5 of the debugging order on live data | F-VLT-39, F-VLT-40, NF-VLT-18, NF-VLT-34; all integration tests (§11.4) | control team | S7, before S2 |
| SessionRecorder | lossless recording of the control loop's inputs and decisions | F-VLT-32 | control team | S7, before S2 |
| Replay with SimClock | deterministic re-run; referee functional vs timing | NF-VLT-22, F-VLT-32 | control team | S1 |
| Reference data set and annotation tool | known ground truth for replay tests | NF-VLT-21, F-VLT-3, F-VLT-6 | camera team | S4 |
| TracePin | stage boundaries and full-second marks on the analyzer | NF-VLT-29, NF-VLT-5 | laser team | S2 |
| Bench hardware: Saleae Logic 8 (available), probe wiring for profiles A/B | independent timeline of the electrical chain | NF-VLT-29; integration tests of T1, T3, T6, T8 (§11.4) | laser team | S2 |
| BenchCapture and TraceMerge | capture, alignment, end-to-end and per-stage evaluation | NF-VLT-29, NF-VLT-18, NF-VLT-5 | laser team | S2 |
| FaultInjector (test profile) | scheduled, repeatable software faults | NF-VLT-23, NF-VLT-29, NF-VLT-34; fault-injection integration tests (§11.4) | the node team that finishes its node slice first | before S5 |
| Physical injection kit: second laser pointer, mirror blocker, ball cover, cable-pull procedure | physical faults by hand | F-VLT-16, F-VLT-26, F-VLT-42, F-VLT-10 | same as FaultInjector | before S5 |
| Node simulators: CameraNodeSim, GalvoNodeSim, ControlNodeSim | replace a peer to isolate a node | NF-VLT-31 | camera, laser, control team | S1, S1, S3 |
| Hardware simulators: SimFrameSource, SimOutputStream/SimGpio/SimWatchdog | run one node without its hardware | NF-VLT-22 | camera team, laser team | S2, S3 |

### 11.8 Team contracts

_Rev 33, decided with the sponsor on 2026-11-19. One contract per node team: what it builds (modules and their logic), what it provides to and expects from the other teams (interfaces), its share of the timing budgets, what it delivers to the others and how it is accepted. The module specifications, the messages (§10, §11.1), the transactions (§11.2) and the slices above stay the binding detail; a contract assigns them and adds nothing new. One PDF per team is generated from this section with the referenced detail copied in._

**Rules for all teams**

- **Ownership.** Every module has exactly one owning team (tables below); only the owner changes it, the others request changes. `common/` is split by main user (sponsor, 2026-11-19).
- **Interfaces are the contract.** The messages Observation, CameraCalibration, Target, GalvoStatus and MonitorMessage (with its kinds and payloads of rev 34), and the public classes of `common/`. A change to `common/messages.py`, to a message field, a rate or a limit of §11.2 needs the review of all three teams and a concept update before the code (document first, code follows).
- **Contract tests.** Every sender tests its messages against the codec; every receiver tests the messages it consumes for malformed, duplicate, old and unknown-session input (F-VLT-23). Both run in S1 without hardware.
- **Isolation.** Each team integrates against the other teams' node simulators (NF-VLT-31) before real nodes meet; each team delivers its node simulator by the slice named below.
- **Timing.** Each team meets the stage budgets of its own stages in §11.2, measured as RtLoop high-water marks over a 10-min run (NF-VLT-33). The end-to-end chains are accepted jointly in S8.
- **Requirements.** A team is responsible for every requirement whose traceability row names one of its modules; a requirement in several teams' rows is shared, and each team delivers its part.
- **Requirements without a module.** Every team for its own modules: NF-VLT-10, NF-VLT-14, NF-VLT-23, NF-VLT-26, NF-VLT-34. Laser team: F-VLT-19 and the laser hardware of NF-VLT-2; the laser-safety procedure of NF-VLT-2 stays with the whole team (OQ-6). Joint in S8: NF-VLT-9, NF-VLT-12 (acceptance procedure), NF-VLT-15 (given hardware). With `deploy/`: NF-VLT-13, NF-VLT-28.
- **Not yet assigned.** `deploy/` (node image and setup scripts, S8) — owner to be named before S8; FaultInjector and the physical injection kit go to the team that finishes its node slice first (§11.7).

#### Camera team — three camera nodes

| Item | Contract |
| --- | --- |
| Builds | the camera node software on three Raspberry Pi 3 Model B+ with Camera Module v2.1 (one loop process, one pose-check process) |
| Modules | `camera/frame_source.py`, `camera/detector.py`, `camera/calibrator.py`, `camera/pose_checker.py`, `camera/marker_map.py` (v4), `camera/camera_node.py`, `camera/sim_camera.py`, `common/camera_model.py`, `sim/scenario.py`, `sim/camera_node_sim.py` |
| Logic | capture at ≥ 80 fps with exposure, gain and white balance locked after start; exposure time mapped to the shared clock ≤ 0.5 ms with rolling-shutter row timing (F-VLT-43); detect ball disc and laser spot in every frame, "not seen" included (F-VLT-1/2); calibrate from the frame markers at every start ≤ 10 s and check the pose every 1 s (F-VLT-12); ground state at start and rejoin after a restart through a new calibration (F-VLT-17/28/44) |
| Provides | `Observation` → control node, one per captured frame; `CameraCalibration` → control node, every 500 ms; `MonitorMessage` → laptop (status, images ≤ 5/s); `CameraModel` (projection, rays, distortion) → control team |
| Consumes | shared clock and sync state (`ClockStatus`), configuration, marker map and camera profile (`Config`, `SetupIdentity`), `MessageCodec`, `StateLink`, `RtLoop`, `MonitorLink`, `EventLog`, `NodeHealth` — all from the control team; no message from another node |
| Hardware | camera on CSI-2 per camera node; frame markers and the measured marker map on the cube frame |
| Stage budgets | T1 input (frame wait + readout) 19 ms, camera action 4 ms per frame; camera data loss is detected by the control node |
| Delivers to others | `CameraNodeSim` and `Scenario` (S1, to the control team); `SimFrameSource` (S2); reference data set and annotation tool (S4); measured marker corners (S4) |
| Monitoring | sends `status` ≤ 20 Hz, `health` and `diagnostics` every 1 s, `event` at once, `image` ≤ 5/s; mirrors every Observation and CameraCalibration it sends (§11.1 *MonitorMessage kinds and payloads*) |
| Acceptance | S1 (CameraNodeSim), S2, S4 |
| Also responsible for | NF-VLT-10, NF-VLT-14, NF-VLT-23, NF-VLT-26, NF-VLT-34 (for its own modules) |
| Open checks | A-5 / R-1 camera mode: whole 400 mm cube and all markers in the 640 × 480 view at ≥ 80 fps (S2, ADR-VLT-026); A-6 / R-2 detection time in Python (S2); CPU ≤ 75 % and RAM ≤ 50 % at 80–120 fps (NF-VLT-19) |

#### Control team — control node, monitoring laptop and shared package

| Item | Contract |
| --- | --- |
| Builds | the control node software (one RT process: fusion step every 10 ms; PTP grandmaster), the monitoring server and dashboard on the laptop, and the shared package `common/` except `camera_model`, `galvo_model` and `trace_pin` |
| Modules | `control/validity_gate.py`, `control/triangulator.py`, `control/predictor.py`, `control/target_builder.py`, `control/effect_supervisor.py`, `control/run_scorer.py`, `control/mode_machine.py`, `control/galvo_calibration.py`, `control/session_recorder.py`, `control/chain_stats.py`, `control/control_node.py`, `common/galvo_model.py` (v8), `monitor/monitor_server.py`, `monitor/plausibility.py`, `monitor/dashboard/`, `common/messages.py`, `common/sequence.py`, `common/udp_link.py`, `common/clock_status.py`, `common/config.py`, `common/setup_identity.py`, `common/geometry.py`, `common/event_log.py`, `common/monitor_link.py`, `common/node_health.py`, `common/rt_loop.py`, `common/sim_clock.py`, `sim/control_node_sim.py`, `sim/replay.py` |
| Logic | validity gate per camera: age, skew, sync, setup and calibration (F-VLT-11/20/22/44); motion-compensated triangulation (F-VLT-3/27); constant-acceleration prediction to the placement time (F-VLT-4); targets with expiry, laser request, purpose and arm epoch, aim converted into mirror commands through the galvo model (F-VLT-5/8/22, v8); effect supervision: aiming error, hit, spot outside the cube, no measurable spot (F-VLT-6/16/26/42); run scoring (F-VLT-7); the only owner of modes, arming, safety latch and scan attempts (F-VLT-8/21/35/41); galvo scan fit and arming check (F-VLT-13/31); session recording, chain statistics, monitoring and plausibility checks (F-VLT-32/34/37–40) |
| Provides | `Target` → galvo node, every 10 ms in every mode; `MonitorMessage` → laptop; the shared package (codec, sequence, UDP link, clock status, config, setup identity, geometry, event log, monitor link, node health, RT loop, SimClock) → all teams |
| Consumes | `Observation` and `CameraCalibration` (camera team); `GalvoStatus` (laser team); `MonitorMessage` and the mirror stream from every node (MonitorServer, PlausibilityChecker); `CameraModel` (camera team) for triangulation |
| Hardware | none besides the control node and the laptop |
| Stage budgets | T1 reception (wait for the fusion step) 11 ms and control action 1 ms; detection in the fault reactions *camera data loss* and *no measurable spot* |
| Delivers to others | `common/` package and contract tests (S1, schema fields of A-4 first); Replay with SimClock (S1); monitor debugging functions and SessionRecorder (S7, before S2); `ControlNodeSim` (S3, to the laser team) |
| Monitoring | sends `status` ≤ 20 Hz, `health` and `diagnostics` every 1 s, `event` at once, `run_result` per run, `slot` every fusion slot; mirrors every Target it sends; receives all kinds and the mirror stream of every node in MonitorServer and PlausibilityChecker (§11.1 *MonitorMessage kinds and payloads*) |
| Acceptance | S1, S4 (scan and check logic), S5, S6, S7 |
| Also responsible for | NF-VLT-10, NF-VLT-14, NF-VLT-23, NF-VLT-26, NF-VLT-34 (for its own modules) |
| Open checks | A-1: prediction error at the 45 ms horizon within the prediction share (4 mm since v2, NF-VLT-35), shown in S1 by replay with injected noise (v7: swinging passes; release window and the still-ball case go to S2 with the measured noise, R-3); A-4: machine-readable schemas updated before S1 |

#### Laser team — galvo node, laser and test bench

| Item | Contract |
| --- | --- |
| Builds | the galvo node software (two RT processes: output loop and laser guard; on-chip watchdog), the galvo/DAC/laser wiring, and the logic-analyzer bench |
| Modules | `galvo/target_guard.py`, `galvo/laser_policy.py`, `galvo/output_stream.py`, `galvo/laser_guard.py`, `galvo/hw_watchdog.py`, `galvo/galvo_node.py`, `galvo/sim_galvo_hw.py`, `common/trace_pin.py`, `sim/galvo_node_sim.py`, `bench/capture.py`, `bench/trace_merge.py` |
| Logic | accept targets and drop expired ones, 100 ms local target timeout on the monotonic clock (F-VLT-10/22); laser request from the target with epoch blocking and dry run (F-VLT-8/21/33); output blocks of 0.5 ms through ALSA/I2S with interpolation to the placement time and underrun detection (F-VLT-5/15); laser guard as the sole owner of the laser-enable and kill-switch GPIOs with a heartbeat from the output loop (F-VLT-30, NF-VLT-16/25); watchdog fed only while both processes live (NF-VLT-30); mirror command → DAC codes (linear), clamped to `galvo_limits` (F-VLT-5/9, v8); trace pulses for the analyzer (NF-VLT-29) |
| Provides | `GalvoStatus` → control node, with each newly applied target and at least every 50 ms; `MonitorMessage` → laptop; `TracePin` → all nodes |
| Consumes | `Target` (control team); shared clock (`ClockStatus`), `Config`, `SetupIdentity`, `MessageCodec`, `SequenceTracker`, `StateLink`, `RtLoop`, `MonitorLink`, `EventLog`, `NodeHealth` (control team) |
| Hardware | PCM5102A DAC on I2S, galvo driver and X/Y mirrors, laser supply switch on the enable GPIO, kill switch with sense contact, Saleae Logic 8 wiring profiles A/B |
| Stage budgets | T1 galvo reception 3 ms and output 1 ms; fault reactions *target loss* (110 ms), *local galvo fault* (100 ms), *galvo hang* (1 s), *sync loss on the galvo node* (100 ms) |
| Delivers to others | `GalvoNodeSim` (S1, to the control team); `TracePin`, bench hardware, `BenchCapture` and `TraceMerge` (S2); `SimOutputStream`, `SimGpio`, `SimWatchdog` (S3); measured galvo facts of OQ-4 (S3): mirror spacing (`galvo_mirror_spacing_mm`) and the step response (`galvo_settle_ms`); orientation and full scale are measured by the scan itself (v8 rev 3) |
| Monitoring | sends `status` ≤ 20 Hz, `health` and `diagnostics` every 1 s, `event` at once, `target_record` per received Target; mirrors every GalvoStatus it sends (§11.1 *MonitorMessage kinds and payloads*) |
| Acceptance | S1 (GalvoNodeSim), S3, S4 (galvo part) |
| Also responsible for | NF-VLT-10, NF-VLT-14, NF-VLT-23, NF-VLT-26, NF-VLT-34 (for its own modules); F-VLT-19; NF-VLT-2 (laser hardware) |
| Open checks | A-6 / R-2 output-loop jitter and underruns over 10 min (S3); OQ-4 bench values (wiring, usable angle, angle per volt, step response); A-3 laser switch-off delay estimated from the datasheets |

### Requirement change requests (after Gate 1)

The camera-team proposals change approved requirements. The team approved all of them at Gate 2 (2026-11-19); they are applied in rev 32:

| Proposal | Affected requirement | Change |
| --- | --- | --- |
| ADR-VLT-022 error budget | F-VLT-3 | static two-camera limit 15 mm → 10 mm |
| ADR-VLT-022 error budget | F-VLT-4 | 10 mm median / 20 mm p95 → 8 mm p99 (prediction and timing together) |
| ADR-VLT-022 error budget | NF-VLT-35 (new) | combined error budget closes the 25 mm ball radius; since ADR-VLT-026 the 20 mm radius of the 40 mm ball |
| ADR-VLT-017 startup budgets | F-VLT-8, F-VLT-13, F-VLT-28, F-VLT-41 | laser-off Start ≤ 60 s, then separate scan attempts ≤ 60 s each; Ready ≤ 60/120/180 s from the last node start. The conflict between F-VLT-28 and F-VLT-13 is already corrected in rev 21 (60 s + 60 s per attempt); what remains is the split into separate budgets |
| ADR-VLT-020 | F-VLT-12 | ≥ 4 markers on ≥ 2 planes, ≤ 5 s exposure warm-up within the 10 s calibration, pose check every 1 s |
| ADR-VLT-020 | F-VLT-31 | each check point measured within 250 ms |
| ADR-VLT-020 | F-VLT-43, F-VLT-44 (new) | testable part of the acquisition profile and of the camera/control handoff |
| ADR-VLT-021 | F-VLT-22 | numeric validity limits (11.2) instead of OQ-12; prediction horizon and source-to-use limit 45 ms per the amendment of 2026-11-17 |

## 12. Architecture Consistency Review

_Walked with `checklists/architecture-consistency.md` (general and DRS rows) over every requirement whose fulfilment spans modules, on the architecture of rev 24. Verdicts: OK = both endpoints agree; MISMATCH = endpoints disagree; DANGLING = an endpoint, value or budget contributor is missing or unverified. Findings are listed, not fixed silently; the human decides at Gate 2. **Gate 2 passed 2026-11-19** (decisions below)._

### Cross-module consistency matrix

| Requirement | Element | Chain (source → … → destination) | Modules | Verdict | Note |
| --- | --- | --- | --- | --- | --- |
| F-VLT-5, F-VLT-22, NF-VLT-18 | Data element `Target.t_valid_until_ns` | TargetBuilder → UDP → TargetGuard → OutputStream interpolation until the next target | control/target_builder, galvo/target_guard, galvo/output_stream | MISMATCH | **A-1.** The proposed expiry min(t_place + 1 ms, source + 30 ms) of ADR-VLT-021 ends each target 1 ms after placement, but the next target is placed 10 ms later (fusion period). The galvo would have no valid target for 9 ms of every 10 ms. Proposal: expiry min(t_place + fusion period + g, source + prediction horizon), horizon ≤ 45 ms (CA prediction error at 45 ms within the 8 ms budget of ADR-VLT-022 to be shown in S1). Changes a proposed ADR value, not a requirement. |
| NF-VLT-26, NF-VLT-30 | Fault reaction *galvo hang* | output-loop stall → LaserGuard heartbeat → enable low; LaserGuard/kernel stall → watchdog → SoC reset | galvo/output_stream, galvo/laser_guard, galvo/hw_watchdog | OK | **A-2.** The fast path meets the 1 s deadline with ≈ 970 ms reserve; the watchdog backstop has no guaranteed reserve (1 s timeout = 1 s deadline; it holds only because the last feed precedes the hang). The SoC does not allow a timeout below 1 s. |
| F-VLT-16 | Configuration `laser_switch_off_delay_ms` | estimated from datasheets → Config → EffectSupervisor action-delay window | common/config, control/effect_supervisor | DANGLING | **A-3.** No value or key exists yet; the switch-off delay also sets the 8 ms output budget of T3, T6 and the fault reactions (target loss keeps only 0.5 ms slack). Proposal: key with default 8 ms, estimated from the datasheets; no optical measurement exists (rev 31), so the value stays an estimate (§11.6). |
| F-VLT-39, F-VLT-25, F-VLT-23 | Interfaces Observation, Target, GalvoStatus | camera/galvo/control encoders → schema v1 → decoders | common/messages, all node mains | MISMATCH | **A-4.** The design needs fields that §10 and `camera-observation.schema.json` don't have: Observation stage timestamps (F-VLT-39), Target `session_id`/`setup_revision`/`schema_version`/`t_created_ns`/`purpose` (F-VLT-23/24, scan and check without arming), GalvoStatus envelope fields and sync state. Proposal: add them to schema version 1 before S1 (no message has shipped yet). |
| F-VLT-39, NF-VLT-6, NF-VLT-10, NF-VLT-20, NF-VLT-29 | Mirror stream and monitor debugging (rev 29) | node loop → MonitorLink queue (put_nowait) → sender process → UDP → MonitorServer → PlausibilityChecker → incident list | common/monitor_link, monitor/monitor_server, monitor/plausibility, common/trace_pin, bench/* | OK | Non-blocking end to end; laptop optional, no presence check; no path back to the nodes; ≈ 4 Mbit/s added, monitoring stays ≤ 20 Mbit/s; dynamic ARP avoids flooding when the laptop is absent; the monitor's own gaps are marked, not reported as incidents; electrical times from the analyzer; input stage and physical output not measured independently (§11.7, rev 30). |
| NF-VLT-18, NF-VLT-1, NF-VLT-32 | Timing budget T1, input and camera action | next frame + readout → detection (19 + 4 ms) | camera/frame_source, camera/detector | DANGLING | **A-5 (R-1).** Since ADR-VLT-026 the 640 × 480 mode covers the 400 mm cube by design; mode, field of view and input budget stay unverified until the S2 bench check. |
| NF-VLT-18, NF-VLT-19, F-VLT-15 | Timing budget T1 output phase; detection stage | Python output loop → ALSA → DAC; Python detection per frame | galvo/output_stream, camera/detector, common/rt_loop | DANGLING | **A-6 (R-2).** Python timing (ADR-VLT-023) unverified until the S2/S3 bench checks; levers in *Scaling strategy*. |
| F-VLT-3, F-VLT-22, NF-VLT-24 | Global time / temporal accuracy | ptp4l → ClockStatus → camera timestamp mapping → ValidityGate age/skew → Triangulator motion compensation | common/clock_status, camera/frame_source, control/validity_gate, control/triangulator | OK | π ≤ 1 ms, g = 2 ms > π; mapping error ≤ 0.5 ms; observations aligned to t_fuse with the filter velocity; age ≤ 25 ms + lead 5 ms ≤ 30 ms. |
| F-VLT-10, F-VLT-22 | Control signal: target timeout | TargetGuard local monotonic timer ← only valid targets | galvo/target_guard, galvo/laser_policy | OK | `CLOCK_MONOTONIC_RAW`, not corrected by PTP; invalid messages don't refresh it; Target sent every slot in every mode, so 100 ms means "control silent". |
| F-VLT-21, F-VLT-25, F-VLT-35 | Mechanism: arming epoch | ModeMachine epoch → Target.arm_epoch → LaserPolicy blocked epoch per control session | control/mode_machine, control/target_builder, galvo/laser_policy | OK | Galvo blocks the current epoch on every local fault and the first epoch of a new control session; a lost GalvoStatus can't re-enable the laser. |
| F-VLT-41, F-VLT-8 | State machine | ModeMachine → Decision.laser_allowed/purpose → TargetBuilder → LaserPolicy | control/mode_machine, control/target_builder, galvo/laser_policy | OK | Laser only in ARMING_CHECK, CALIBRATING_GALVO, TRACKING; galvo never decides a mode; no unreachable state; SAFE is left only via READY. |
| F-VLT-11, F-VLT-27 | Fault hypothesis (k = 1 of 3 cameras) | camera omission/value failure → ValidityGate status / Triangulator reprojection vote → ModeMachine degraded | control/validity_gate, control/triangulator, control/mode_machine | OK | Receiver expects omission and detectable value failures, which is what NF-VLT-23 assumes. |
| F-VLT-30, NF-VLT-3, NF-VLT-25 | Hardware peripheral: laser enable and kill sense | LaserGuard (sole owner of both GPIOs) ← request + heartbeat from the output loop | galvo/laser_guard, galvo/galvo_node | OK | Exclusive GPIO ownership; pull-down on enable, pull-up on sense (open = pressed); hardware cut independent of software. |
| F-VLT-15 | End-to-end: output stream stop | ALSA underrun → OutputStream → LaserPolicy → LaserGuard; silence = 0 V = centre | galvo/output_stream, galvo/laser_policy, galvo/laser_guard | OK | Stricter than NF-VLT-23 assumes: a loop stall < 1 s turns the laser off within ≈ 30 ms via the heartbeat; the "hang shorter than 1 s" residual shrinks to a LaserGuard-and-loop stall. |
| F-VLT-26, F-VLT-42 | Timing budget T6 and fault reaction *no measurable spot* | physical misaim / last good exposure → EffectSupervisor → ModeMachine → laser-off Target (acts on reception) → LaserGuard | control/effect_supervisor, control/mode_machine, galvo/* | OK | T6 ≤ 535.5 ms and no measurable spot ≤ 522.5 ms against 600 ms; both decided at the first fusion step after expiry; F-VLT-42 counted from the exposure of the last good measurement (rev 26). |
| NF-VLT-18, NF-VLT-26 | Transactions T1, T3, T8 | stimulus → every stage of §11.2 → effect | all loop modules | OK | Complete chains with WCET per stage (rev 26): T1 41 of 45 ms, T3 46.5 of 100 ms, T8 14.5 of 100 ms. T1 depends on A-5/A-6 (camera and Python timing). |
| F-VLT-10 | Fault reaction *target loss* | last valid target → TargetGuard timeout → LaserGuard → supply | galvo/target_guard, galvo/laser_guard | OK | 109.5 of 110 ms: only 0.5 ms slack, valid only if the switch-off delay is ≤ 8 ms (A-3). |
| F-VLT-40 | Diagnostics after a late laptop connect | node diagnostics → MonitorLink summary every 1 s → MonitorServer | common/monitor_link, monitor/monitor_server | OK | **A-7**, found in the transaction review: the server knew only what it had received; fixed in rev 26 by the periodic diagnostics summary. |
| F-VLT-38 | Overlay data vs. camera image | camera image (exposure time) + control states (fusion time) → MonitorServer match by frame, else by time | camera/camera_node, control/control_node, monitor/monitor_server, monitor/overlay | OK | **A-8**, found in the transaction review: without matching, the overlay lagged by up to ≈ 35 mm of ball motion; fixed in rev 26 (closest state to the exposure time). v9: the slot that fused the very frame first (exact), the nearest slot otherwise. |
| F-VLT-7 | Data element: hit observations | ValidityGate usable (≤ 25 ms) → EffectSupervisor hit rule (≤ one frame period) | control/validity_gate, control/effect_supervisor, control/run_scorer | OK | EffectSupervisor applies the stricter one-frame-period rule itself. |
| F-VLT-13, F-VLT-31 | Mechanism: scan and check | ModeMachine → GalvoCalibration → TargetBuilder.static (purpose SCAN/CHECK) → galvo; spot 3D → GalvoCalibration | control/mode_machine, control/galvo_calibration, control/target_builder, control/effect_supervisor | OK | Exactly one producer of scan points; attempts counted in ModeMachine; F-VLT-42 refresh = spot located by ≥ 2 cameras. |
| F-VLT-24 | Configuration and setup identity | Config + marker map + profile → SetupIdentity.revision → every message → ValidityGate / TargetGuard / ModeMachine | common/config, common/setup_identity, control/validity_gate, galvo/target_guard | OK | Single source of truth; per-node keys excluded from the hash; calibrations bound by `calibration_id`. |
| F-VLT-17, F-VLT-28 | Ground state / reintegration | node start → new session → SequenceTracker NEW_SESSION → CameraCalibration validated before frames count | camera/camera_node, common/sequence, control/validity_gate | OK | All nodes share the ground state (laser off, centre, unarmed, no history); reintegration only through validation. |
| NF-VLT-27, F-VLT-23 | Message semantics and flow control | sender → UDP → StateLink.drain keeps newest per sender | common/udp_link | OK | State messages on both sides; implicit flow control; bounded socket buffer drops a burst. |
| NF-VLT-6, NF-VLT-7, NF-VLT-8 | Shared resource: monitoring queues | loop → bounded queue → sender process → UDP → MonitorServer | common/monitor_link, common/event_log, monitor/monitor_server | OK | `put_nowait` only; no path from laptop to nodes; rate limits keep ≤ 20 Mbit/s. |
| NF-VLT-27 | Capacity budget | load model peak → per-link demand | all senders | OK | ≤ 10 Mbit/s on the busiest port (≤ 50 % of 100 Mbit/s). |
| F-VLT-29, F-VLT-32 | Memory and storage | EventLog / SessionRecorder writer processes → local files | common/event_log, control/session_recorder | OK | Bounded per session; never blocks the loop; drops counted. |
| NF-VLT-10 | Security / trust boundary | network → loop processes | all node mains | OK | No loop process opens a command port; administration only by key-only SSH (ADR-VLT-014); trusted isolated network (NF-VLT-28). |
| NF-VLT-33 | Concurrency / timing of actions | RtLoop per process, one core, GC in slack; helpers in separate processes | common/rt_loop, all nodes | OK | No threads share state inside a loop process; galvo shared memory has a single writer per field. |

**Count:** 2 MISMATCH (A-1, A-4), 3 DANGLING (A-3, A-5, A-6), all other rows OK. A-2 is an OK row with a note; A-7 and A-8 were gaps found in the transaction review of rev 26 and are fixed in the design.

### Findings & human-review decisions

| Finding | Decision | By | Date | Rationale |
| --- | --- | --- | --- | --- |
| A-1 target expiry vs. fusion period | accepted | sponsor with the team | 2026-11-19 | expiry min(t_place + fusion period + g, oldest source + 45 ms); CA prediction error at 45 ms shown in S1 |
| A-2 galvo-hang watchdog backstop without reserve | accepted | sponsor with the team | 2026-11-19 | fast path via LaserGuard meets the 1 s deadline with margin; the watchdog covers only a LaserGuard or kernel stall |
| A-3 laser switch-off delay value missing | accepted (estimate) | sponsor with the team | 2026-11-19 | key `laser_switch_off_delay_ms`, default 8 ms estimated from the datasheets; no optical measurement |
| A-4 schema fields missing (Observation, Target, GalvoStatus) | accepted | sponsor with the team | 2026-11-19 | fields in the §11.1 message specification; machine-readable schema v1 updated before S1 |
| A-5 camera mode vs. field of view (R-1) | deferred — tracked open item | sponsor with the team | 2026-11-19 | bench check in S2; S2 accepted only with the measurement; failure → change request to NF-VLT-18 or the layout |
| A-6 Python timing (R-2) | deferred — tracked open item | sponsor with the team | 2026-11-19 | bench checks in S2 (detection) and S3 (output loop); levers in *Scaling strategy* |
| A-7 F-VLT-40 diagnostics after late connect | fixed | sponsor | 2026-11-17 | periodic diagnostics summary (rev 26) |
| A-8 F-VLT-38 overlay timing | fixed | sponsor | 2026-11-17 | overlay matched by exposure time (rev 26) |
| Transaction model (T1, T3, T6, T8; fault reactions; mode activities) | accepted | sponsor | 2026-11-17 | transaction review against [L]; requirement wording NF-VLT-18/26/29 approved |
| Requirement change requests (ADR-VLT-017/020/021/022) | approved | sponsor with the team | 2026-11-19 | applied in rev 32: F-VLT-3/4/8/12/13/22/28/31/41 changed; F-VLT-43, F-VLT-44, NF-VLT-35 new |
| ADR-VLT-026 compact setup (400 mm cube, 40 mm ball); amends OQ-3, OQ-14, NF-VLT-1, NF-VLT-18 (reason), NF-VLT-35 | accepted | sponsor | 2026-12-03 | applied in v2 rev 1; R-1 / A-5 resolved by design, S2 bench check remains |
| ADR-VLT-027 cropped-field calibration and all-zero `calibration_id` | rejected | sponsor | 2026-12-03 | calibration stays automatic at every start in the runtime mode; moved-camera revocation → OQ-18 |
| v4 interface additions: `ClockStatus.boottime()`, `RtLoop.run_paced`, MarkerMap, CameraNode signature | accepted | sponsor with the three teams | 2026-12-05 | code already follows them (`30-synthesis.md` rev 3) |
| A-9 camera second mark up to one frame late (NF-VLT-5 measurement) | open — to decide | camera, control and laser team | — | `run_paced` cannot wait for the full second without delaying a frame, so the 1 ms mark on a camera node comes 0–13 ms after the second, and π is measured from these marks. Options: (a) TracePin gives the mark in its own helper process at the second; (b) the camera loop waits for the second when it falls before the next expected frame; (c) π measured on the control and galvo nodes only, the camera's offset taken from `ptp4l` (CN-I6) |
| OQ-19 camera configuration keys | accepted | sponsor with the three teams | 2026-12-05 | three keys in §10 with the values already in F-VLT-12 and §11; `Config` change by the control team (owner), then the camera node reads them |
| v3 port and message items (D-1, D-2, D-13, D-14, D-16) and MonitorMessage kinds and payloads (rev 34) | approved | camera, control and laser team | 2026-12-05 | team review of §11.8 done; *proposed* markers removed in v4 |
| OQ-3, OQ-4, OQ-7, OQ-12, OQ-14 | accepted | sponsor with the team | 2026-11-19 | proposals accepted (cube 800 mm, bench galvo facts, white ball/grey background, §11.2 limits, error budget); resolved in §8 |
| v11 configuration *aiming measurement* (ADR-VLT-029): F-VLT-26, F-VLT-31, F-VLT-41, NF-VLT-2 changed; EffectSupervisor keys (code drift since v8) | accepted | sponsor | 2026-12-15 | chain checked: Config (key, test profile only) → EffectSupervisor (T6 logged, not an alarm) and GalvoCalibration (offset logged, not a failure) → ModeMachine unchanged → control `status.configuration` → dashboard and PlausibilityChecker (`missed_alarm` off); galvo node untouched |

## Notes (human)

<!-- Off limits for all skills. Copied verbatim on every rewrite. -->
