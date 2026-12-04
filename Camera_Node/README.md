# VLT Camera Node (`Camera_Node/`) — Usage & Setup Guide

Self-contained implementation of the **Camera Node** (`camera0`, `camera1`, `camera2`) for the accepted **`400 mm` compact cube** setup (`ADR-VLT-026`, `20-concept.v2.md`), isolated in `Camera_Node/` so it can be developed and tested independently of `src/`.

> For current progress, `OQ-18` (moved-camera revocation), and cross-team sync items, see [`STATUS_AND_TEAM_SYNC.md`](STATUS_AND_TEAM_SYNC.md).

---

## 1. Directory Layout

```text
Camera_Node/
├── pyproject.toml                   # Package metadata & `vlt-camera` CLI entry point
├── README.md                        # This usage & setup guide
├── STATUS_AND_TEAM_SYNC.md          # Current state, OQ-18, and team sync notes
├── camera/
│   ├── frame_source.py              # picamera2 capture, AE/AWB lock, CLOCK_BOOTTIME->PTP mapping
│   ├── detector.py                  # Vectorized ball & spot detection + rolling-shutter rectification
│   ├── calibrator.py                # Automatic startup ArUco calibration (DICT_4X4_50, <= 0.5 px)
│   ├── pose_checker.py              # PoseChecker + PoseCheckWorker (core-2 process, > 2 px check)
│   ├── camera_node.py               # Main loop, Observation/CameraCalibration/MonitorMessage, --sim CLI
│   └── sim_camera.py                # SimFrameSource (synthetic 2x-AA ArUco/ball/spot + PNG replay)
├── common/                          # CameraModel (camera-owned) + standalone common/ contracts
│   ├── camera_model.py              # Pinhole + 5-param Brown distortion, rays, sphere hit
│   ├── clock_status.py              # CLOCK_REALTIME/MONOTONIC_RAW/BOOTTIME + 20 ms pmc poller
│   ├── sim_clock.py                 # Deterministic SimClock
│   ├── messages.py                  # MessageCodec (<= 1400 B UDP JSON, int64 decimal strings)
│   ├── sequence.py                  # SequenceTracker (session adoption, uint32 wrap)
│   ├── udp_link.py                  # StateLink (non-blocking UDP send + drain-latest)
│   ├── config.py                    # TOML loader & range/cross-field checks
│   ├── setup_identity.py            # setup_revision SHA-256, MarkerMap, atomic calibration store
│   ├── event_log.py                 # Non-blocking bounded JSONL event log
│   ├── monitor_link.py              # Non-blocking MonitorMessage + mirror UDP push
│   ├── node_health.py               # CPU, RAM, version, rates, counters
│   ├── rt_loop.py                   # SCHED_FIFO, core pinning, GC slack control, WCET HWM
│   └── trace_pin.py                 # GPIO 10 us / 1 ms pulse output (or spy when pin=None)
├── sim/
│   ├── scenario.py                  # Ground-truth pendulum swing & Scenario.from_reference()
│   ├── camera_node_sim.py           # UDP network-boundary CameraNodeSim (S1 deliverable)
│   └── reference_dataset.py         # Lossless PNG + JSONL exporter & NF-VLT-21 validator
├── tools/
│   └── check_timing_offset.py       # Offline CN-T7 triangulation-residual clock-offset checker
├── config/
│   ├── config.toml                  # Compact 400 mm installation config (demo defaults)
│   ├── marker_map_400mm.json        # 12 ArUco markers (90 mm + 15 mm margin) on floor/far_x/far_y
│   └── camera_profile.json          # VLT-CAM-1 compact profile (640x480, 80-120 fps)
├── deploy/
│   ├── setup_pi.sh                  # Pi 3 OS provisioning script (NF-VLT-13, NF-VLT-28)
│   ├── vlt-camera@.service          # systemd unit with RT priority limits
│   └── ptp4l-slave.conf             # IEEE 1588 software-timestamping slave config
└── tests/                           # 22 hardware-free unit, contract, and loopback-UDP tests
```

---

## 2. Requirements & Installation

### PC / Offline Development & Simulation
- Python **3.11+** (tested on Python 3.12)
- `numpy >= 1.24`
- `opencv-python >= 4.8` (with `cv2.aruco`, tested with OpenCV 5.0.0)

Optional editable install (or run directly with `PYTHONPATH=Camera_Node`):

```bash
pip install -e ./Camera_Node
```

### Raspberry Pi 3 Model B+ (Hardware Target)
- Raspberry Pi OS (minimal, no desktop/Wi-Fi/BT/NTP)
- OS packages installed by `deploy/setup_pi.sh`: `python3-picamera2`, `python3-opencv`, `python3-numpy`, `python3-gpiozero`, `linuxptp`

---

## 3. Running Offline (No Hardware Required)

### A. Run the Full Hardware-Free Test Suite (`22` tests)

PowerShell (Windows):
```powershell
$env:PYTHONPATH = "Camera_Node"
python -m unittest discover -s Camera_Node/tests -p "test_*.py" -v
```

Bash (Linux/macOS):
```bash
PYTHONPATH=Camera_Node python3 -m unittest discover -s Camera_Node/tests -p "test_*.py" -v
```

### B. Run `CameraNode` in Simulation Mode (`--sim`)

Exercises the real `CameraNode` startup, `Calibrator`, `Detector`, `PoseCheckWorker` (core-2 process), `MessageCodec`, UDP `StateLink`, `EventLog`, and `MonitorLink` using `SimFrameSource` and `SimClock`:

```powershell
$env:PYTHONPATH = "Camera_Node"
python -m camera.camera_node --sim --camera-id 0 --frames 100
```

Common `--sim` options:
- `--camera-id <0|1|2>` — select which of the 3 camera mounts to simulate
- `--frames <N>` — run `N` frames and exit cleanly (omit to run continuously)
- `--fps <rate>` — simulated frame rate in Hz (default `100.0`)
- `--no-ball` — inject missing-ball frames
- `--moved-after <N>` — shift camera markers by `4 px` after frame `N` to test `camera_moved` detection
- `--inline-pose` — run `PoseChecker` inline instead of spawning a separate `PoseCheckWorker` process
- `--save-images` — save raw + annotated (`*_detected.png` with ball/spot overlays) frames under `<log-dir>/frames/` and observations to `camera<id>_observations.jsonl`
- `--dump-obs` — write emitted `Observation` JSON lines to `<log-dir>/camera<id>_observations.jsonl`
- `--verbose` — print per-frame detected ball/spot coordinates to stdout
- `--log-dir <dir>` — directory for `startup.jsonl`, `camera<id>.jsonl`, and `camera<id>_calibration.json`

### C. Run `CameraNodeSim` (Network-Boundary UDP Simulator for Control Team)

`CameraNodeSim` in `sim/camera_node_sim.py` streams `Observation` and `CameraCalibration` datagrams directly from `Scenario` without image rendering or `Detector`, supporting `MessageFaults` (`drop_every_n`, `duplicate_every_n`, `reorder_swap`, `corrupt_every_n`, `force_unsynced`, `clock_offset_ns`). See `tests/test_camera_node_e2e.py::test_camera_node_sim_udp_with_faults` for usage.

### D. Reference Dataset, Printable Markers & `CN-T7` Tools

- **Print-ready ArUco markers (`DICT_4X4_50`, IDs `0..11`):** Already generated at [config/markers_400mm_a4.pdf](config/markers_400mm_a4.pdf) (`12` A4 pages, exact `90 × 90 mm` coded square + `15 mm` white quiet margin, `TOP`/`RIGHT` cube-axis arrows, and a `100.0 mm` print-scale verification bar). Regenerate PDF or PNG sheets with:
  ```bash
  PYTHONPATH=Camera_Node python3 -m tools.generate_markers --out-pdf Camera_Node/config/markers_400mm_a4.pdf
  ```
- **Export / Validate reference packs (`NF-VLT-21`):** `sim.reference_dataset.export_synthetic_reference()` and `validate_reference_dataset()`, loaded back via `Scenario.from_reference(path)` + `SimFrameSource`.
- **Estimate per-camera exposure timestamp offset (`CN-T7`):** `tools.check_timing_offset.estimate_camera_time_offset(target_cam_id, observations_by_cam, calibrations)` checks whether a camera's time offset relative to the peer pair stays within `±0.5 ms`.

---

## 4. Running on Raspberry Pi 3 + IMX219 Hardware

### Step 1 — Physical Setup (`ADR-VLT-026`)
- Cube: `400 × 400 × 400 mm` matte-grey floor and far walls (`x=400`, `y=400`), `40 mm` white table-tennis ball (`rest_position_mm = [200, 200, 150]`).
- Camera mounts (all aimed at `(200, 200, 200)` mm):
  - `camera0`: `(−1440, 200, 810)` mm
  - `camera1`: `(200, −1440, 810)` mm
  - `camera2`: `(490, −240, 1760)` mm (oriented with image top toward `+y` so all `8` floor/far-y markers sit well inside `640 × 480`)
- Markers: Print [config/markers_400mm_a4.pdf](config/markers_400mm_a4.pdf) at **100% scale ("Actual size")** — `12` ArUco `DICT_4X4_50` (`90 mm` coded square + `15 mm` white margin), following each sheet's `TOP`/`RIGHT` arrows and measuring mounted corners to `≤ 2 mm` into `config/marker_map_400mm.json`.
- Trace pin: `BCM22` (physical header pin 15, ground pin 6) → Logic Analyzer profile A channel `4`/`5`/`6`.

### Step 2 — Provision the Pi
On each Raspberry Pi 3 Model B+ (replace `0` with `0`, `1`, or `2`):

```bash
sudo ./Camera_Node/deploy/setup_pi.sh 0 /opt/vlt/multi-camera-voxel-tracker
```

This installs OS packages (`picamera2`, `opencv`, `numpy`, `gpiozero`, `linuxptp`), disables Wi-Fi/Bluetooth/`ntp`/`systemd-timesyncd`, installs `/etc/linuxptp/ptp4l.conf` (`slaveOnly`, software timestamping), installs `Camera_Node` offline, and enables `vlt-camera@0.service`.

### Step 3 — Configure Addresses & Run
Update `control_addr`, `camera_bind_addrs`, and `monitor_host` in `config/config.toml` for the isolated switch, then run:

```bash
sudo systemctl start vlt-camera@0
# or interactively:
PYTHONPATH=Camera_Node python3 -m camera.camera_node --camera-id 0
```
