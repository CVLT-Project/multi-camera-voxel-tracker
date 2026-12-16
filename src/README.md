# VLT Python source tree

This directory is the `vlt` Python distribution. It contains the camera, control and monitoring
nodes, shared runtime/message code, simulation models, operator tools, configuration and the
hardware-free tests. The hardware-specific deployment scripts are at the repository root in
`deploy/`.

## Runtime shape

```mermaid
flowchart LR
    C0[camera0] -->|Observation, CameraCalibration| CT[control]
    C1[camera1] -->|Observation, CameraCalibration| CT
    C2[camera2] -->|Observation, CameraCalibration| CT
    CT -->|Target| G[galvo node]
    G -->|GalvoStatus| CT
    C0 -. MonitorMessage .-> M[monitor laptop]
    C1 -. MonitorMessage .-> M
    C2 -. MonitorMessage .-> M
    CT -. MonitorMessage .-> M
    G -. MonitorMessage .-> M
    M --> D[dashboard in monitor/dashboard/index.html]
```

The shared data contracts and node-independent runtime are in `common/`. Camera frames become
observations in `camera/`; the control node validates and fuses them, predicts motion, applies
operating/safety rules and emits targets from `control/`. `monitor/` receives telemetry and renders
the system state. `sim/` provides deterministic test worlds and replay. `tools/` contains command
line utilities.

## Directory and file guide

| Path | Contents |
| --- | --- |
| [pyproject.toml](pyproject.toml) | Package metadata, Python/dependency requirements, package discovery, dashboard package data and the `vlt-camera`, `vlt-control` and `vlt-monitor` entry points. |
| [.gitignore](.gitignore) | Ignores Python caches, generated package metadata, local logs and monitor-session output. |
| [camera/](camera/) | Camera capture, calibration, detection and camera-node orchestration. See [camera/README.md](camera/README.md) for all modules, simulation flags and setup notes. |
| [common/](common/) | Shared message schema/codec, UDP links, configuration validation, clocks, geometry and node services. See [common/README.md](common/README.md). |
| [control/](control/) | Control-node fusion and tracking, galvo calibration, state machine, target creation and recording. See [control/README.md](control/README.md). |
| [monitor/](monitor/) | Monitor UDP/HTTP service, dashboard data, cross-node checks, overlays and browser dashboard. See [monitor/README.md](monitor/README.md). |
| [sim/](sim/) | Synthetic scenarios, simulated network nodes, lockstep execution, world construction and replay. See [sim/README.md](sim/README.md). |
| [tools/](tools/) | Marker generation, camera timing analysis, monitor demo and installation network config rendering. See [tools/README.md](tools/README.md). |
| [config/](config/) | Installation TOML, camera profile, marker-to-cube coordinate map and print-ready marker sheets. See [config/README.md](config/README.md). |
| [tests/](tests/) | `unittest` suites and synthetic fixtures for shared code, camera, control and monitor behavior. See [tests/README.md](tests/README.md). |

## Main data path and call hierarchy

The following sketches show the principal runtime call paths, not every helper invocation.

```text
CameraNode.run
  -> start_and_calibrate
  -> RtLoop.run_paced(frame_source.next_frame, process_frame)
       -> Detector.detect
       -> construct and send Observation
       -> calibration retry / calibration announcement
       -> PoseChecker or PoseCheckWorker
       -> monitor status, health and image updates

ControlNode.run
  -> RtLoop.run(ControlNode.step)
       -> _drain incoming state links
       -> ValidityGate.evaluate
       -> Triangulator.fuse
       -> Predictor.update / Predictor.predict
       -> EffectSupervisor.evaluate
       -> GalvoCalibration.step
       -> ModeMachine.step
       -> TargetBuilder.track / static / idle
       -> send Target; update chain stats, run score, recording and monitor

MonitorServer.serve_forever
  -> UDP receive
       -> MonitorServer.feed
            -> MessageCodec.decode
            -> LaptopChain / PlausibilityChecker / FusedOverlay
            -> retain latest node state and append session events
  -> HTTP requests -> MonitorServer.view -> dashboard JSON or HTML
```

## Development and tests

Requires Python 3.11 or newer. The runtime base has no third-party dependency; camera, control,
simulation and their tests use NumPy and OpenCV:

```bash
python -m pip install -e ".[camera]"
python -m unittest discover -s tests -t . -p "test_*.py" -v
```

The package can also be run from this directory without installing it. For node options and the
hardware/simulation workflows see the repository-level [README](../README.md); the detailed camera
workflow remains in [camera/README.md](camera/README.md).
