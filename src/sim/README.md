# `sim` package

`sim/` supplies hardware-free test and demonstration models. Simulations use the same domain
messages, node interfaces and control logic as runtime code, with a controllable clock, synthetic
camera observations/images, simulated galvo and optional fault injection. The S1 world can use
in-memory or loopback UDP links; replay can run a scenario or a recorded control session.

## File guide

| File | Contents |
| --- | --- |
| `__init__.py` | Package marker. |
| `scenario.py` | Ground-truth `Scenario`, recorded-frame references, default compact camera calibrations and helper to create look-at calibration. |
| `camera_node_sim.py` | `CameraNodeSim` network-boundary camera sender and `MessageFaults` for dropped, duplicated, reordered, corrupted, unsynchronized or clock-shifted messages. |
| `galvo_node_sim.py` | `GalvoNodeSim` stand-in for the not-yet-integrated hardware galvo node; applies valid targets and emits status at the configured cadence. |
| `laser_rig.py` | `LaserRig` and `Spot`; traces the simulated galvo beam against the scene/ball to supply camera-visible laser spots. |
| `lockstep.py` | `Participant` protocol, `SlotDriver`, `Lockstep`, and `MemorySocket`/`MemoryNetwork`; deterministic participant scheduling and in-memory datagram transport. |
| `s1_world.py` | `World` composition and `build_world`; held/still/path scenarios, camera drivers/factory, simulated monitor and assembly of camera/control/galvo/rig/clock. |
| `replay.py` | `Replay`, slot records and reports for scenario replay; metric helpers and adapters for deterministic replay of a saved session recording. |
| `reference_dataset.py` | Exports synthetic reference frames/metadata and validates dataset structure and file hashes for camera regression. |

## World construction and execution

```mermaid
flowchart LR
    Sc[Scenario] --> Cam[CameraNodeSim or image simulator]
    Clock[SimClock] --> Lock[Lockstep]
    Cam -->|Observation / Calibration| Ctrl[ControlNode]
    Ctrl -->|Target| Galvo[GalvoNodeSim]
    Galvo -->|GalvoStatus| Ctrl
    Galvo --> Rig[LaserRig]
    Rig --> Cam
    Build[build_world] --> Clock
    Build --> Cam
    Build --> Ctrl
    Build --> Galvo
    Build --> Rig
    Lock -->|step participants in timestamp order| Cam
    Lock --> Ctrl
    Lock --> Galvo
```

`s1_world.build_world` is the high-level assembly API. `Lockstep` advances participants against
one `SimClock`; `Replay` is the analysis path for comparing observed and expected outcomes. The
camera image simulator and reference pack loader live in `camera/sim_camera.py` and
`sim/reference_dataset.py` respectively.
