# `control` package

`control/` implements the control node's per-slot tracking and actuation decision path. Incoming
camera observations and calibration messages pass through validity checks; usable views are fused
into a 3D ball position, predicted to target placement time, evaluated against galvo feedback and
safety state, and converted into a `Target` for the galvo node.

## File guide

| File | Contents |
| --- | --- |
| `__init__.py` | Package marker and package-level description. |
| `control_node.py` | `ControlNode` composition root, input draining, per-fusion-slot processing, output/monitor/event recording, the start-up readiness checklist and diagnostics in its status, and the `vlt-control` CLI (including `--sim`). |
| `validity_gate.py` | `ValidityGate`, `GateResult` and camera status values; accepts valid calibration and classifies latest camera observations by age, session, setup, sync and calibration validity. |
| `triangulator.py` | `Triangulator` and `Fix`; motion-compensated multi-camera ray intersection, pair selection and reprojection-residual voting. |
| `plain_camera.py` | Float-only camera projection/ray implementations for the control hot path, plus wrappers/cache over shared `CameraModel` objects. |
| `predictor.py` | Constant-acceleration Kalman `Predictor` and `Kinematic` state, including transition/process-noise matrices and prediction at requested timestamps. |
| `galvo_calibration.py` | `GalvoCalibration`, scan/check phases and helpers (`grid_points`, `spiral`); searches for the beam, estimates a galvo model and checks selected aim points before arming. |
| `mode_machine.py` | `ModeMachine`, `Mode`, `Facts` and `Decision`; operating mode transitions, arming, faults, laser permission, fault history and latched-safe behavior. |
| `effect_supervisor.py` | `EffectSupervisor` and `Effect`; interprets measured laser-spot/ball relationships, hit and aiming error, off-laser spot checks, watchdog and safety effects. |
| `target_builder.py` | `TargetBuilder` creates sequenced, timestamped tracking, scan/check and idle target messages with placement/validity times and galvo command limits. |
| `chain_stats.py` | `ChainStats` stage attribution and rolling/run/session statistics for camera-to-mirror timing, deadline and histogram reporting. |
| `run_scorer.py` | `RunScorer` detects run start/end, held-ball release, rest position and hit rate; `RunResult` captures the completed/aborted result. |
| `session_recorder.py` | Bounded image-free binary session recorder, record framing/serialization, asynchronous writer and `read_records`/`payload_json` replay readers. |

## Per-slot function hierarchy

```mermaid
flowchart TD
    Run[ControlNode.run] --> Loop[RtLoop.run]
    Loop --> Step[ControlNode.step]
    Step --> Drain[_drain]
    Step --> Gate[ValidityGate.evaluate]
    Gate --> Fuse[Triangulator.fuse]
    Fuse --> Rays[PlainCameras / ray intersection / reprojection vote]
    Fuse --> PredUpdate[Predictor.update]
    Step --> Effect[EffectSupervisor.evaluate]
    Step --> Scan[GalvoCalibration.step]
    Step --> Predict[Predictor.predict at placement time]
    Step --> Modes[ModeMachine.step]
    Modes --> Faults[mode, arming, fault and laser decision]
    Step --> Build[TargetBuilder.track / static / idle]
    Build --> Send[StateLink.send Target]
    Step --> Stats[ChainStats / RunScorer]
    Step --> Side[session recorder / event log / MonitorLink]
```

`ControlNode.step` is the orchestration boundary: it drains first, evaluates one fusion slot, then
always emits a target (an idle target if no tracking/scan target is allowed). The pure/domain
components above it are separately unit-tested; cross-component lifecycle and safety behavior is
covered by `tests/control/`.

For the network protocol and shared clock/configuration behavior see [common/README.md](../common/README.md).
