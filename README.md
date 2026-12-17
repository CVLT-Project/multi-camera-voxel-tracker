# VLT — Voxel Camera with Laser Tracking

Three cameras look at a 400 mm cube with a swinging ball, a control node triangulates and predicts
the ball, and a galvo node aims a laser spot at it. A monitoring laptop watches every node.

```text
camera0 ─┐  Observation / CameraCalibration      Target
camera1 ─┼──────────────────────────────▶ control ──────────▶ galvo
camera2 ─┘                                   ▲    ◀────────── GalvoStatus
             all nodes ── MonitorMessage ──▶ monitor laptop (dashboard in the browser)
```

This page tells you how to set up, run the tests and start each program. The full reference is in
the [planning registers](#reference); the design is in `planning/build/VLT/`.

## Repository layout

| Path | What it is |
| --- | --- |
| `src/` | The Python package `vlt` (`pyproject.toml` lives here) |
| `src/common/` | Shared code of all nodes: messages, UDP links, clocks, config, event log, geometry |
| `src/camera/` | Camera node (Raspberry Pi 3 + IMX219) — see [`src/camera/README.md`](src/camera/README.md) |
| `src/control/` | Control node: triangulation, prediction, modes, galvo calibration, run scoring |
| `src/monitor/` | Monitor server and browser dashboard for the monitoring laptop |
| `src/sim/` | Simulated world: scenarios, simulated camera/galvo nodes, lockstep, replay |
| `src/tools/` | Helper programs: monitor demo, marker sheets, timing-offset check |
| `src/tests/` | Hardware-free tests (`common`, `camera`, `control`, `monitor`) |
| `src/config/` | Installation config, marker map, camera profile, printable markers |
| `deploy/` | Raspberry Pi provisioning: setup script, systemd units, PTP configs (grandmaster, slave) |
| `planning/` | Planning and design documents (skill suite) — not needed to run anything |

## Setup (PC, no hardware)

Requirements: **Linux** (or WSL) — the shared package uses Linux clocks — and **Python ≥ 3.11**.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e "./src[camera]"       # numpy + opencv; also installs vlt-camera, vlt-control, vlt-monitor
```

`common/` and `monitor/` need only the standard library; the camera, the control node, the
simulators and their tests need numpy and opencv.

All commands below are run with the venv active. Commands that start with `cd src` run the
modules directly from the source tree; after `pip install -e` the short names `vlt-camera`,
`vlt-control` and `vlt-monitor` work from anywhere.

## Run the tests

From the repository root:

```bash
python3 -m unittest discover -s src -t src -p "test_*.py"                    # everything (≈ 1 min)
python3 -m unittest discover -s src/tests/control -t src -p "test_*.py"      # one part: common | camera | control | monitor
python3 -m unittest discover -s src -t src -p "test_fusion.py" -v            # one module, with test names
```

A PDF test report of the control node (results, the functional tests in detail, all tests in a few
words): `python3 planning/build/reports/build_control_test_report.py` (needs the Typst CLI).

Always keep `-t src`: the tests import the package from `src/`. The tests need no hardware, no
network (loopback UDP on 127.0.0.1 only) and no root. One test is marked *expected failure*; the
run ends with `OK (expected failures=1)`.

## Quick start: watch the simulated system

The fastest way to see everything working: the monitor dashboard fed by a simulated world (three
cameras → control node → galvo), in real time.

```bash
# terminal 1 — the monitor (dashboard on http://127.0.0.1:8080)
cd src && python3 -m monitor.monitor_server

# terminal 2 — the simulated system, pushing to the monitor
cd src && python3 -m tools.monitor_demo
```

Open <http://127.0.0.1:8080/> in a browser. The ball is held for 3 s, then swings for 60 s; the
control node goes to `TRACKING`. The camera images are rendered by the camera simulator (markers on
the cube walls, the ball, the laser spot); the overlays (fused ball, aim point, spot) are real.

Try a fault:

| Option of `tools.monitor_demo` | Effect |
| --- | --- |
| `--seconds 120` | longer swing |
| `--misaim 10` | knocks the galvo ≈ 80 mm off 10 s into tracking → alarm, latch |
| `--cx-shift 5` | camera 1 announces a wrong calibration (cx + 5 px) |
| `--monitor host:port` | push to a monitor elsewhere (default `127.0.0.1:5040`) |
| `--no-render` | grey placeholder images instead of rendered frames (less CPU) |

The monitor writes one session file per run into `monitor_sessions/` (no images).

**When the system does not start**, open the dashboard's **Diagnostics** tab (the red chip
"→ READY blocked: …" in the top bar leads there). It shows:

- the control node's start-up checklist: every condition its mode machine checks, which ones block
  the next mode, and how long it has been in the current mode
- hints that compare what the control node receives with what the laptop hears from each node.
  For example, a camera that the laptop hears but the control node does not points to addresses,
  ports or a firewall.
- per camera: the observations and calibration as the control node sees them, including the reason a
  calibration was refused
- the galvo status at the control node, the galvo calibration and scan, and the reject counters per
  link
- the control node's addresses and ports, and a timeline of its mode changes and blockers

The control node also logs every change of its blockers as a `readiness` event, at most once a
second.

## The programs

| Program | Start | Runs where |
| --- | --- | --- |
| Monitor server + dashboard | `cd src && python3 -m monitor.monitor_server` · `vlt-monitor` | monitoring laptop |
| Control node | `cd src && python3 -m control.control_node` · `vlt-control` | control node |
| Control node, simulated world | `cd src && python3 -m control.control_node --sim` | any PC |
| Camera node | `cd src && python3 -m camera.camera_node --camera-id <0\|1\|2>` · `vlt-camera` | camera Pi |
| Camera node, simulated camera | `cd src && python3 -m camera.camera_node --sim --camera-id 0 --frames 500` | any PC |
| Monitor demo (above) | `cd src && python3 -m tools.monitor_demo` | any PC |
| Marker sheets (A4 PDF) | `cd src && python3 -m tools.generate_markers --out-pdf config/markers_400mm_a4.pdf` | any PC |

Every program prints all its options with `--help`. The most useful ones:

- **Monitor server:** `--http` (dashboard address, default `127.0.0.1:8080`), `--session-dir`
  (default `monitor_sessions/`), `--config`. It listens for nodes on the port of `monitor_host`
  in the config.
- **Control node:** `--sim` runs the S1 world on one PC (one simulated camera, so the node stays
  in `START`; use the monitor demo to see tracking), `--seconds` (default 60), `--fast` (no
  real-time pacing), `--log-dir` (default `logs/`), `--galvo-calibration` (stored galvo model).
- **Camera node:** `--sim`, `--frames N`, `--fps`, `--no-ball`, `--moved-after N`,
  `--inline-pose`, `--save-images`, `--dump-obs`, `--verbose`, `--log-dir`. Details in
  [`src/camera/README.md`](src/camera/README.md) §3.

All nodes read one installation file, [`src/config/config.toml`](src/config/config.toml)
(`--config` to use another). It ships with loopback addresses for the hardware-free runs; for the
real installation set the static node addresses under `[addresses]` and `monitor_host`. Ports
default to `planning/build/VLT/port-map.md` (observation 5010, calibration 5011, target 5020,
galvo status 5030, monitor 5040).

Test configurations (set in `config.toml`, read at node start, shown on the dashboard):

- `dry_run = "laser_disabled"` — the whole loop runs and the mirrors move, the laser stays off;
  `dry_run = "galvo_disabled"` — tracking and monitoring only, mirrors at centre.
- `aiming_measurement = true` (needs `profile = "test"` and `dry_run = "none"`) — measure the
  aiming error with the laser on: an aiming error above `aiming_error_max_mm` for
  `aiming_error_persist_ms` is logged (`aiming_error_exceeded`) instead of switching the laser off,
  and an arming-check point more than 5 mm off is logged (`check_point_offset`) instead of refusing
  arming. Spot outside the cube, lost spot, ball loss and the kill switch act as always. Use it only
  under the team's laser-safety procedure (ADR-VLT-029). The aiming error of every update is in the
  control node's `status` and, with `record_session = true`, in the session recording.

To watch a single program on the dashboard, start the monitor first, then the program — every node
pushes to `monitor_host`.

## Running on the hardware

Camera nodes and the control node are Raspberry Pi 3 Model B+ (cameras with the IMX219),
synchronised by PTP on an isolated switch. The control node is the PTP grandmaster; the camera
nodes are its slaves.

```bash
# on each Pi, as root, with the repo cloned to /opt/vlt/multi-camera-voxel-tracker
sudo ./deploy/setup_pi.sh control             # control node; optional 2nd argument: repo directory
sudo ./deploy/setup_pi.sh <0|1|2>             # camera node
sudo systemctl start vlt-control              # or vlt-camera@<0|1|2>
journalctl -u vlt-control -f                  # follow the log
sudo pmc -u -b 0 'GET PORT_DATA_SET'          # PTP port state: MASTER on the control node, SLAVE on the cameras
sudo pmc -u -b 0 'GET TIME_STATUS_NP'         # on a camera: master_offset (ns) to the grandmaster
```

`setup_pi.sh` installs the OS packages (OpenCV, NumPy, gpiozero, linuxptp; picamera2 on camera
nodes), disables NTP, Wi-Fi and Bluetooth, installs `ptp4l` as grandmaster (`control`) or slave
(`0|1|2`), creates the service user `vlt`, installs the `vlt` package and enables
`vlt-control.service` or `vlt-camera@<id>.service` (logs in `/var/log/vlt`; the control node
keeps the galvo calibration in `/var/lib/vlt`). Start the control node's `ptp4l` first or at the
same time; the cameras report *not synced* until it runs. The script can be run again;
`systemctl disable` reverts the service.

The physical setup (cube, camera mounts, printing and measuring the markers, trace pin) is described
in [`src/camera/README.md`](src/camera/README.md) §4. Provisioning of the galvo node is not
scripted yet.

## Reference

| Document | Contents |
| --- | --- |
| [`planning/build/test_tooling.md`](planning/build/test_tooling.md) | Every test runner, simulator and debug tool, with all parameters — the complete list |
| [`planning/build/deployment.md`](planning/build/deployment.md) | Every setup and deploy script |
| [`src/camera/README.md`](src/camera/README.md) | Camera node in depth: sim options, reference datasets, hardware setup |
| `planning/build/VLT/20-concept.v<N>.md` (highest N) | Requirements and architecture |
| [`planning/build/VLT/30-synthesis.md`](planning/build/VLT/30-synthesis.md) | Test concept (§13) and the build log per slice |
| [`planning/build/VLT/port-map.md`](planning/build/VLT/port-map.md) | Addresses and UDP ports |

This README covers day-to-day use. When a program, option or script changes, update it together
with the registers above.
