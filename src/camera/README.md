# VLT Camera Node (`src/camera/`) — Usage & Setup Guide

Camera Node (`camera0`, `camera1`, `camera2`) for the accepted **`400 mm` compact cube** setup (`ADR-VLT-026`, `20-concept.v3.md`; current concept: the highest `planning/build/VLT/20-concept.v<N>.md`). It runs on the control team's shared package `src/common/` (§11.8 ownership); the camera team owns `camera/`, `common/camera_model.py`, `sim/scenario.py`, `sim/camera_node_sim.py` and the camera tools.

> For current progress, `OQ-18` (moved-camera revocation), `A-9` (camera second mark), and cross-team sync items, see [`STATUS_AND_TEAM_SYNC.md`](STATUS_AND_TEAM_SYNC.md).
> Setup, running the tests and the other programs (control node, monitor): see the top-level [`README.md`](../../README.md).

---

## 1. Directory Layout (camera team's files in `src/`)

```text
src/
├── pyproject.toml                   # `vlt` package; extra `camera` = numpy + opencv; `vlt-camera` CLI
├── camera/
│   ├── frame_source.py              # picamera2 capture, AE/AWB lock, CLOCK_BOOTTIME -> shared clock (ClockStatus.boottime)
│   ├── detector.py                  # Vectorized ball & spot detection + rolling-shutter rectification
│   ├── calibrator.py                # Automatic startup ArUco calibration (DICT_4X4_50, <= 0.5 px)
│   ├── pose_checker.py              # PoseChecker + PoseCheckWorker (core-2 process, > 2 px check)
│   ├── marker_map.py                # MarkerMap: parsed marker corners (SetupIdentity only hashes the file)
│   ├── camera_node.py               # Main loop on RtLoop.run_paced, Observation/CameraCalibration/MonitorMessage, --sim CLI
│   └── sim_camera.py                # SimFrameSource (synthetic 2x-AA ArUco/ball/spot + PNG replay)
├── common/                          # control team's shared package, plus:
│   ├── camera_model.py              # (camera team) pinhole + 5-param Brown distortion, rays, sphere hit
│   └── trace_pin.py                 # (laser team's module; interim camera copy until the laser team delivers)
├── sim/
│   ├── scenario.py                  # Ground-truth pendulum swing & Scenario.from_reference()
│   ├── camera_node_sim.py           # UDP network-boundary CameraNodeSim (S1 deliverable)
│   └── reference_dataset.py         # Lossless PNG + JSONL exporter & NF-VLT-21 validator
├── tools/
│   ├── check_timing_offset.py       # Offline CN-T7 triangulation-residual clock-offset checker
│   └── generate_markers.py          # Printable A4 ArUco sheets
├── config/
│   ├── config.toml                  # Installation config in the shared format (addresses, ports, node sections)
│   ├── marker_map_400mm.json        # 12 ArUco markers (90 mm + 15 mm margin) on floor/far_x/far_y
│   ├── camera_profile.json          # VLT-CAM-1 compact profile (640x480, 80-120 fps)
│   └── markers_400mm_a4.pdf         # print-ready markers
└── tests/camera/                    # hardware-free unit, contract, and loopback-UDP tests
deploy/                              # (repo root) setup_pi.sh, vlt-camera@.service, ptp4l-slave.conf
```

### Camera module guide

| File | Contents |
| --- | --- |
| `__init__.py` | Camera package marker. |
| `frame_source.py` | `FrameSource`, `Frame` and camera error type; Picamera2/libcamera capture, frame timing/exposure metadata and row-time information. |
| `marker_map.py` | Parses marker-map JSON into `MarkerMap`/`MarkerDef` and the marker corner coordinates used in calibration. |
| `calibrator.py` | ArUco marker detection helpers and `Calibrator`; estimates camera intrinsics/extrinsics, checks reprojection quality and emits camera calibration. |
| `detector.py` | `Detector` and `Detection`; ball/laser spot extraction, marker-region handling and rolling-shutter timestamp/position correction. |
| `pose_checker.py` | `PoseChecker` compares current marker pose to the accepted calibration; `PoseCheckWorker` runs periodic checking in a separate process. |
| `sim_camera.py` | `SimFrameSource` plus image-fault settings; creates rendered/synthetic RGB frames and can replay reference frames without hardware. |
| `camera_node.py` | `CameraNode` runtime and CLI; owns startup/calibration, frame loop, detection, observation transmission, pose supervision, monitoring and optional debug output. |
| `STATUS_AND_TEAM_SYNC.md` | Camera team status, open questions and cross-team coordination notes; project status rather than runtime instructions. |
| `README.md` | Camera setup, installation, simulator use, calibration and reference-data workflow, plus this module inventory. |

### Camera call hierarchy

```mermaid
flowchart TD
    Main[main] --> Setup[load_setup_or_log]
    Main --> Node[CameraNode]
    Node --> Start[start_and_calibrate]
    Start --> Cal[Calibrator]
    Node --> Run[CameraNode.run]
    Run --> Pacing[RtLoop.run_paced]
    Pacing --> Frame[FrameSource.next_frame]
    Pacing --> Process[CameraNode.process_frame]
    Process --> Detect[Detector.detect]
    Process --> Obs[build and send Observation]
    Process --> Announce[announce_calibration / retry calibration]
    Process --> Pose[PoseChecker or PoseCheckWorker]
    Process --> Monitor[MonitorLink status, health and image pushes]
```

`process_frame` is the ongoing frame-action boundary; `start_and_calibrate` establishes the camera
model before the paced stream begins. The complete package inventory, including shared and simulation
modules, is in [src/README.md](../README.md); test modules are listed in [tests/README.md](../tests/README.md).

---

## 2. Requirements & Installation

### PC / Offline Development & Simulation
- Python **3.11+** (tested on Python 3.12)
- `numpy >= 1.24`
- `opencv-python >= 4.8` (with `cv2.aruco`, tested with OpenCV 5.0.0)

Optional editable install (or run directly from `src/` as the working directory):

```bash
pip install -e "./src[camera]"
```

### Raspberry Pi 3 Model B+ (Hardware Target)
- Raspberry Pi OS (minimal, no desktop/Wi-Fi/BT/NTP)
- OS packages installed by `deploy/setup_pi.sh`: `python3-picamera2`, `python3-opencv`, `python3-numpy`, `python3-gpiozero`, `linuxptp`

---

## 3. Running Offline (No Hardware Required)

### A. Run the Hardware-Free Test Suite

From the repository root (Linux, WSL or the Pi; the shared package uses Linux clocks):

```bash
python3 -m unittest discover -s src -t src -p "test_*.py" -v           # everything (needs numpy + opencv)
python3 -m unittest discover -s src/tests/camera -t src -p "test_*.py"  # camera tests only
```

### B. Run `CameraNode` in Simulation Mode (`--sim`)

Exercises the real `CameraNode` startup, `Calibrator`, `Detector`, `PoseCheckWorker` (core-2 process), `MessageCodec`, UDP `StateLink`, `EventLog`, and `MonitorLink` using `SimFrameSource` and `SimClock`:

```bash
cd src && python3 -m camera.camera_node --sim --camera-id 0 --frames 100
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

`CameraNodeSim` in `sim/camera_node_sim.py` streams `Observation` and `CameraCalibration` datagrams directly from `Scenario` without image rendering or `Detector`, supporting `MessageFaults` (`drop_every_n`, `duplicate_every_n`, `reorder_swap`, `corrupt_every_n`, `force_unsynced`, `clock_offset_ns`). See `tests/camera/test_camera_node_e2e.py::test_camera_node_sim_udp_with_faults` (it needs the peers `observation` and `calibration`, the control node's two ports) for usage.

### D. Reference Dataset, Printable Markers & `CN-T7` Tools

- **Print-ready ArUco markers (`DICT_4X4_50`, IDs `0..11`):** Already generated at [config/markers_400mm_a4.pdf](../config/markers_400mm_a4.pdf) (`12` A4 pages, exact `90 × 90 mm` coded square + `15 mm` white quiet margin, `TOP`/`RIGHT` cube-axis arrows, and a `100.0 mm` print-scale verification bar). Regenerate PDF or PNG sheets with:
  ```bash
  cd src && python3 -m tools.generate_markers --out-pdf config/markers_400mm_a4.pdf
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
- Markers: Print [config/markers_400mm_a4.pdf](../config/markers_400mm_a4.pdf) at **100% scale ("Actual size")** — `12` ArUco `DICT_4X4_50` (`90 mm` coded square + `15 mm` white margin), following each sheet's `TOP`/`RIGHT` arrows and measuring mounted corners to `≤ 2 mm` into `src/config/marker_map_400mm.json`.
- Trace pin: `BCM22` (physical header pin 15, ground pin 6) → Logic Analyzer profile A channel `4`/`5`/`6`.

### Step 2 — Provision the Pi
On each Raspberry Pi 3 Model B+ (replace `0` with `0`, `1`, or `2`):

```bash
sudo ./deploy/setup_pi.sh 0 /opt/vlt/multi-camera-voxel-tracker
```

This installs OS packages (`picamera2`, `opencv`, `numpy`, `gpiozero`, `linuxptp`), disables Wi-Fi/Bluetooth/`ntp`/`systemd-timesyncd`, installs `/etc/linuxptp/ptp4l.conf` (`slaveOnly`, software timestamping), installs the `vlt` package from `src/` offline, and enables `vlt-camera@0.service`.

### Step 3 — Configure Addresses & Run
Set the static node addresses in `[addresses]` and `monitor_host` in `src/config/config.toml` for the isolated switch (ports default to `port-map.md`: Observation → control:5010, CameraCalibration → control:5011), then run:

```bash
sudo systemctl start vlt-camera@0
# or interactively:
cd src && python3 -m camera.camera_node --camera-id 0
```
