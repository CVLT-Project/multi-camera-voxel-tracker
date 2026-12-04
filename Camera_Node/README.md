# Camera Node (`Camera_Node/`)

Self-contained camera-team implementation, hardware-free simulators, `400 mm` compact setup fixtures (`ADR-VLT-026`), Pi 3 deployment scripts, and offline test suite, isolated from `src/` so it does not interfere with other teams' work.

## Structure

- `camera/` — `FrameSource` (`picamera2`), `Detector`, `Calibrator`, `PoseChecker` + `PoseCheckWorker` (core 2 process), `CameraNode`, `SimFrameSource`
- `common/` — `CameraModel` (camera-owned) plus local copies/contracts of shared `common/` modules (`MessageCodec`, `SequenceTracker`, `StateLink`, `ClockStatus` + `pmc` poller, `SimClock`, `Config`, `SetupIdentity`, `EventLog`, `MonitorLink`, `NodeHealth`, `RtLoop`, `TracePin`)
- `sim/` — `Scenario`, `CameraNodeSim`
- `config/` — `config.toml`, `marker_map_400mm.json`, `camera_profile.json`
- `deploy/` — `setup_pi.sh`, `vlt-camera@.service`, `ptp4l-slave.conf`
- `tests/` — hardware-free unit, calibration, detection, worker, CLI, and loopback-UDP end-to-end tests

## Run Without Hardware (`--sim` flag)

Run the test suite:

```powershell
$env:PYTHONPATH = "Camera_Node"
python -m unittest discover -s Camera_Node/tests -p "test_*.py" -v
```

Run the full `CameraNode` executable standalone without Pi/camera/PTP hardware:

```powershell
$env:PYTHONPATH = "Camera_Node"
python -m camera.camera_node --sim --camera-id 0 --frames 100
```

Useful `--sim` flags: `--moved-after 50` (inject `> 2 px` camera shift), `--no-ball`, `--fps 100`, `--inline-pose`.

## Run On Raspberry Pi 3 + IMX219 Hardware

1. Provision the Pi OS (installs `picamera2`, `linuxptp`, disables Wi-Fi/BT/NTP, sets up `vlt-camera@<id>.service`):
   `sudo ./Camera_Node/deploy/setup_pi.sh 0`
2. Run directly in hardware mode (uses `FrameSource`, `ptp4l`/`pmc` poller, core-2 `PoseCheckWorker`, and GPIO `TracePin` BCM22):
   ```bash
   PYTHONPATH=Camera_Node python3 -m camera.camera_node --camera-id 0
   ```
