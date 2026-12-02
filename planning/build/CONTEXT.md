---
stage: shared
owner: build-concept
status: in_progress
revision: 24
created: 2026-11-02T15:28
updated: 2026-12-02T11:02
input: VLT/10-intake.md@2, VLT/20-concept.v2.md@2, ADR-VLT-025
---

# CONTEXT — Ubiquitous Language

_The project's shared domain dictionary. Developers and agents use these terms — and only these — for the same things, in prose, identifiers, file names and tests. Seeded from the brief's shared vocabulary; every concept stage appends its delta. Entries are never deleted, only marked obsolete._

| Term | Meaning | In code | Introduced by | Status |
| --- | --- | --- | --- | --- |
| cube | the tracking volume and its coordinate system: right-handed, in mm; origin at the floor corner marked "0" on the frame, x and y along the floor edges marked "X" and "Y", z up | `Cube`, cube coordinates | VLT | active |
| ball | the tracked object (≈ 5 cm) swinging on a string (≈ 1 m) | `ball` | VLT | active |
| spot | the laser spot as seen by the cameras | `spot` | VLT | active |
| camera node | Pi 3 with one camera; detects ball and spot, sends observations | `camera` | VLT | active |
| control node | Pi 3 that fuses observations, predicts, computes targets, aiming error and hit rate; decides arming, disarming, galvo scan and arming check in software (ADR-VLT-013; the arming button was removed 2026-11-10) | `control` | VLT | active |
| galvo node | Pi 3 that turns targets into mirror angles, drives the converter board, switches the laser | `galvo` | VLT | active |
| converter board | hardware between galvo node and galvo driver producing the analog X/Y signals: a PCM5102A I2S stereo DAC (ADR-VLT-015) | `converter` | VLT | active |
| observation | one camera's result for one frame: ball and spot image positions plus exposure time | `Observation` | VLT | active |
| ball state | fused 3D ball position (and velocity) at a time | `BallState` | VLT | active |
| target | cube point the galvo node shall aim at, with placement time and laser flag | `Target` | VLT | active |
| aiming error | distance in mm from the fused ball centre to the laser beam line (galvo origin → spot in 3D); unmeasurable when the spot cannot be placed in 3D (ADR-VLT-005) | `aiming_error_mm` | VLT | active |
| hit | fusion slot in which, in at least one camera that sees both, the spot lies inside the ball's image disc (ADR-VLT-005) | `hit` | VLT | active |
| run | from release (ball displaced > 100 mm starts moving) until amplitude < 50 mm; aborted when the safe state ends it (ADR-VLT-006) | `Run` | VLT | active |
| hit rate | time with a hit ÷ run duration; gaps count as misses (ADR-VLT-006) | `hit_rate` | VLT | active |
| rest position | the ball centre while the ball hangs still; measured once by hand, updated by the system when the ball hangs still near it (F-VLT-7) | `rest_position_mm` | VLT | active |
| amplitude | maximum horizontal deflection from rest over the last swing | `amplitude_mm` | VLT | active |
| armed | state in which the system may switch the laser on | `armed` | VLT | active |
| safe state | laser off; targets ignored until re-armed | `SAFE` | VLT | active |
| degraded | tracking with exactly two camera nodes delivering the ball | `DEGRADED` | VLT | active |
| camera calibration / galvo calibration | stored results of the automatic calibrations: cameras from the frame markers at every start, galvo by an on-demand scan (ADR-VLT-012) | `camera_calibration`, `galvo_calibration` | VLT | active |
| reference data set | recorded, annotated frames of all cameras that the automated tests run against | `reference_data` | VLT | active |
| monitoring laptop | observe-only sink for monitoring data; required to operate the demo and the only status display (F-VLT-40) | `monitor` | VLT | active |
| kill switch | physical switch cutting the laser supply independent of software; the operator's only physical control: press = disarm, release = re-arming allowed (ADR-VLT-013) | — | VLT | active |
| restart session | one sender-process incarnation; sequence numbers are interpreted within it, preventing pre-restart messages from becoming current again (F-VLT-23) | `session_id` | VLT | active |
| setup revision | identity of the installation configuration and calibration set that communicating nodes must agree on (F-VLT-24) | `setup_revision` | VLT | active |
| galvo status | the galvo node's report to the control node: actual laser state with reason, applied target, galvo restart session (F-VLT-25) | `GalvoStatus` | VLT | active |
| grandmaster | the node whose clock all others follow by PTP; proposed: the control node (NF-VLT-24) | `grandmaster` | VLT | active |
| ground state | the defined state a node starts in: laser off, converter at centre, unarmed, no history (F-VLT-28) | `GROUND` | VLT | active |
| state message | a message whose newest valid copy replaces the previous one; never queued or retransmitted (NF-VLT-27) | — | VLT | active |
| transaction | a causal chain from a physical stimulus through input, action, transmission, reception and output to a physical effect, with an end-to-end deadline from the stimulus ([L] p. 36–40, 292–299): T1 tracking (firm, 45 ms), T3 unsafe-condition shutdown (hard, 100 ms), T6 effect supervision (hard, 600 ms), T8 kill switch (firm, 100 ms). Since 2026-11-17 T2, T4, T5 and T7 are no transactions (see fault reaction, mode activity) | `T1`, `T3`, `T6`, `T8` | VLT | active |
| camera status | per camera: absent, unsynced, ball not seen, ball seen (F-VLT-11) | `CameraStatus` | VLT | active |
| marker map | ArUco marker IDs on the cube frame with their measured cube coordinates; the reference for camera calibration (ADR-VLT-012) | `marker_map` | VLT | active |
| galvo scan | the automatic galvo calibration: grid projected onto floor and walls, measured by the cameras; started by the control node when no valid calibration exists or the arming check fails (F-VLT-13, ADR-VLT-013) | `galvo_scan` | VLT | active |
| arming check | 3 projected check points measured before every arming (F-VLT-31) | `arming_check` | VLT | active |
| health overview | the monitoring screen with per-node values, limits and highlighting (F-VLT-37) | `health` | VLT | active |
| chain delay statistics | per-stage and end-to-end delay of the tracking chain with min, max, mean, jitter, percentiles over last second, run and session (F-VLT-39) | `ChainStats` | VLT | active |
| session recording | bounded, image-free recording of the loop's inputs and decisions, replayable offline (F-VLT-32) | `session_recording` | VLT | active |
| dry run | configured mode with laser disabled or galvo disabled (F-VLT-33) | `dry_run` | VLT | active |
| fusion slot | one period of the fixed-rate fusion, aligned to the shared clock (ADR-VLT-009) | `FusionSlot` | VLT | active |
| arming epoch | counter incremented at every arming; after a safety fault the galvo node needs a newer one (ADR-VLT-007) | `arm_epoch` | VLT | active |
| safety latch | safe state that persists after an alarm or repeated safety faults until the kill switch is pressed and released (F-VLT-21) | `safety_latch` | VLT | active |
| arming button | obsolete 2026-11-10 — removed; arming is done by the control node software (ADR-VLT-013) | — | VLT | obsolete |
| release | start of a run: the ball, held still > 100 mm from rest, starts moving towards rest (F-VLT-7) | `release` | VLT | active |
| operating mode | start, calibrating galvo, ready, arming check, tracking (normal / degraded), safe (latched or not) (F-VLT-41) | `Mode` | VLT | active |
| optical-effect watchdog | while the laser is on, a measurable spot must be seen within 500 ms and then every 500 ms; on expiry the laser is off within 100 ms (F-VLT-42, ADR-VLT-019) | — | VLT | active |
| reference installation | proposed physical baseline: 800 mm cube, nominal rest centre (400, 400, 300) mm, white ball, grey floor and far walls, two elevated side views and an offset overhead view (ADR-VLT-016) | — | VLT | proposed — Gate 2 |
| camera profile | VLT-CAM-1: 640 × 480, 80–120 fps, startup exposure then locked, timestamp mapping and rectification (ADR-VLT-020); camera model not selected | `profile_id` | VLT | proposed — Gate 2 |
| calibration identity | per-camera hash of a validated calibration result, separate from the installation identity `setup_revision` (ADR-VLT-020) | `calibration_id` | VLT | proposed — Gate 2 |
| startup preparation | laser-off Start phase, separate from galvo scan attempts (ADR-VLT-017) | — | VLT | proposed — change request after Gate 1 |
| reaction matrix | per error: detection, reaction, time limit, log (NF-VLT-34) | — | VLT | active |
| hit radius | obsolete 2026-11-10 — replaced by the ball's image disc (ADR-VLT-005) | `hit_radius_mm` | VLT | obsolete |
| target purpose | what a Target is for: TRACK, SCAN (galvo scan), CHECK (arming check) or IDLE (laser off, keeps the galvo timeout fed) | `Purpose` | VLT (architecture, rev 24) | proposed — Gate 2 |
| laser guard | the galvo-node process that alone drives the laser-enable output and reads the kill switch; it switches the laser off when the output loop stops beating | `LaserGuard` | VLT (architecture, rev 24) | proposed — Gate 2 |
| blocked epoch | the newest arming epoch the galvo node refuses to switch the laser on for, after a local safety fault or a new control session | `blocked_epoch` | VLT (architecture, rev 24) | proposed — Gate 2 |
| camera status | per camera at each fusion slot: absent, unsynced, present without ball, present with ball (F-VLT-11) | `CamStatus` | VLT (architecture, rev 24) | proposed — Gate 2 |
| node simulator | a program that replaces a whole node at the network boundary and speaks the real protocol; the "camera simulator", "galvo simulator" and "control simulator" of NF-VLT-31 are node simulators | `CameraNodeSim`, `GalvoNodeSim`, `ControlNodeSim` (`sim/`) | VLT (architecture, rev 25) | proposed — Gate 2 |
| hardware simulator | a class with the interface of one hardware driver, used inside a real node instead of the hardware; lives in the folder of that node | `Sim<Driver>`: `SimFrameSource` (`camera/`), `SimOutputStream`, `SimGpio`, `SimWatchdog` (`galvo/`), `SimClock` (`common/`) | VLT (architecture, rev 25) | proposed — Gate 2 |
| scenario | the ground truth both camera simulators read: ball trajectory, laser state, spot, calibrations | `Scenario` (`sim/`) | VLT (architecture, rev 25) | proposed — Gate 2 |
| fault reaction | the detection of a fault and the system's reaction, with its own origin and deadline, but no physical stimulus-to-effect chain: target loss, local galvo faults, galvo hang, no measurable spot, camera data loss (NF-VLT-26) | — | VLT (transaction review, rev 26) | active |
| mode activity | a procedure inside an operating mode with a time limit: camera reintegration, arming check, galvo scan (NF-VLT-26) | — | VLT (transaction review, rev 26) | active |
| mirror stream | the copy of every loop message a node sends, plus the receive records of the control and galvo nodes, pushed best effort to the monitoring laptop for debugging; never waits, laptop optional | `MonitorLink` | VLT (debugging concept, rev 29) | active |
| incident | a single violation found by the monitor's plausibility checks (deadline, stage budget, lost or rejected message, inconsistency between nodes), with time, transaction, stage, node and sequence numbers; notifies only | `Incident` | VLT (debugging concept, rev 29) | active |
| trace pin | a GPIO output per node that pulses at traced stage boundaries and at each full second of the shared clock, recorded by the logic analyzer | `TracePin` | VLT (debugging concept, rev 29) | active |
| wiring profile | one of two fixed assignments of the 8 logic-analyzer channels: A "chain" (transactions T1, T3, T6) and B "safety" (T8, galvo fault reactions) | — | VLT (debugging concept, rev 29) | active |
| test profile | the node image variant for integration tests; it adds the fault injector and is never used for the demo | `FaultInjector` | VLT (debugging concept, rev 29) | active |
| failure record | the files kept for one failed test: session recording, monitor session file, analyzer capture, deployed commit and setup revision | — | VLT (debugging concept, rev 29) | active |

## Naming rules

- Units: distances in mm, times in ns of the shared PTP clock (`int64`), image positions in px — suffixes `_mm`, `_ns`, `_px` in identifiers.
- Node types are lower-case nouns (`camera`, `control`, `galvo`) and name the `src/` subfolders.
- Messages and data structures are nouns in PascalCase (`Observation`, `Target`); functions are verbs.

## Compact installation vocabulary - 2026-12-02

| Term | Meaning | In code | Introduced by | Status |
| --- | --- | --- | --- | --- |
| camera-to-rest distance | Euclidean lens optical-centre to resting ball-centre distance; maximum 750 mm including measurement uncertainty | maximum_camera_to_rest_ball_mm | VLT / ADR-VLT-025 | active |
| qualified ball-motion volume | Complete permitted pendulum envelope including ball radius and the explicitly checked reference placements inside the cube; does not imply full-cube camera coverage | installation qualification | VLT / ADR-VLT-025 | active |
| compact camera profile | VLT-CAM-2, IMX708 Wide rolling shutter, 1536x864 native sensor mode downscaled to 640x360 with locked focus | profile_id | VLT / ADR-VLT-025 | active |

## Notes (human)

<!-- Off limits for all skills. Copied verbatim on every rewrite. -->
