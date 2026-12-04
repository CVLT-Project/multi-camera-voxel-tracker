# Camera Node (`Camera_Node/`)

Self-contained camera-team implementation, hardware-free simulators, `400 mm` compact setup fixtures (`ADR-VLT-026`), and offline test suite, isolated from the shared `src/` tree so it does not interfere with other teams' work.

## Structure

- `camera/` — `FrameSource`, `Detector`, `Calibrator`, `PoseChecker`, `CameraNode`, `SimFrameSource`
- `common/` — `CameraModel` (camera-owned) plus local copies/contracts of the shared `common/` modules (`MessageCodec`, `SequenceTracker`, `StateLink`, `ClockStatus`, `SimClock`, `Config`, `SetupIdentity`, `EventLog`, `MonitorLink`, `NodeHealth`, `RtLoop`, `TracePin`) so the camera node runs and tests standalone without waiting for the control team's `src/common/`
- `sim/` — `Scenario`, `CameraNodeSim`
- `config/` — `config.toml`, `marker_map_400mm.json`, `camera_profile.json`
- `tests/` — hardware-free unit, calibration, detection, and loopback-UDP end-to-end tests

## Run Tests (No Hardware Required)

From the repository root:

```powershell
$env:PYTHONPATH = "Camera_Node"
python -m unittest discover -s Camera_Node/tests -p "test_*.py" -v
```

(Also compatible with `pytest Camera_Node/tests` when `PYTHONPATH=Camera_Node`.)
