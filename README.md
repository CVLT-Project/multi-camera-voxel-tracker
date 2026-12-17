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
(`--config` to use another). It keeps loopback addresses for the hardware-free runs. The static
addresses of the real installation are in [`deploy/network.toml`](deploy/network.toml); on a Pi,
`setup_pi.sh` writes the configuration with them to `/etc/vlt/config.toml`, which the services
read. Ports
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
synchronised by PTP on an isolated switch without internet. The control node is the PTP
grandmaster; the camera nodes are its slaves.

| Node | camera0 | camera1 | camera2 | control | galvo | monitoring laptop |
| --- | --- | --- | --- | --- | --- | --- |
| Address (`192.168.50.0/24`) | .10 | .11 | .12 | .20 | .30 | .100 |

Set up each Pi once in a network with internet whose devices can reach each other, e.g. a home
router (Wi-Fi is never used on a node), then move it to the switch:

1. Flash **Raspberry Pi OS Lite (64-bit), Trixie** with Raspberry Pi Imager: hostname (e.g.
   `vlt-camera0`), user, SSH with password authentication, no Wi-Fi. Before the acceptance runs
   every node must be key-only (NF-VLT-10): copy the laptop's key and run
   `sudo ./deploy/ssh_key_only.sh` on the node (`deployment.md`).
2. Connect the Pi by Ethernet cable to the router and power it on (first boot: 1–2 min).
3. From the laptop, in the same network, log in over SSH (if `.local` does not resolve, take the
   Pi's address from the router's device list):

```powershell
ssh <user>@vlt-camera0.local
```

4. In that SSH session (the commands run on the Pi and use its internet; `sudo` asks for the
   Pi user's password). The SSH session survives the setup, the static address applies only at the
   reboot; if the session breaks, log in again and rerun the script:

```bash
sudo apt-get update && sudo apt-get install -y git
sudo git clone --branch main https://github.com/CVLT-Project/multi-camera-voxel-tracker.git /opt/vlt/multi-camera-voxel-tracker
sudo /opt/vlt/multi-camera-voxel-tracker/deploy/setup_pi.sh <0|1|2|control>   # camera id or control
sudo reboot                                   # static address from deploy/network.toml; ends the session
```

5. After the reboot the Pi is no longer reachable in the home network. Connect it to the switch.
   The laptop needs `192.168.50.100` on its Ethernet adapter (admin PowerShell:
   `New-NetIPAddress -InterfaceAlias "Ethernet" -IPAddress 192.168.50.100 -PrefixLength 24`),
   then `ssh <user>@192.168.50.10` (camera0) and so on.

On the switch:

```bash
sudo systemctl start vlt-control              # or vlt-camera@<0|1|2>; both also start at boot
journalctl -u vlt-control -f                  # follow the log
sudo pmc -u -b 0 'GET PORT_DATA_SET'          # PTP port state: MASTER on the control node, SLAVE on the cameras
sudo pmc -u -b 0 'GET TIME_STATUS_NP'         # on a camera: master_offset (ns) to the grandmaster
```

`setup_pi.sh` installs the OS packages online with apt (OpenCV, NumPy, gpiozero, pip, setuptools,
linuxptp, git; picamera2 on camera nodes; or offline from `deploy/packages/`, see `deployment.md`), disables
NTP, automatic updates (apt timers masked), Wi-Fi and Bluetooth for good (firmware overlays `disable-wifi`/`disable-bt`, no Wi-Fi profiles), installs `ptp4l` as grandmaster (`control`) or slave (`0|1|2`), creates
the service user `vlt`, installs the `vlt` package, writes `/etc/vlt/config.toml`, enables
`vlt-control.service` or `vlt-camera@<id>.service` (logs in `/var/log/vlt`; the control node
keeps the galvo calibration in `/var/lib/vlt`) and sets the node's static address on `eth0`
(after the reboot; no gateway). Start the control node's `ptp4l` first or at the same time; the
cameras report *not synced* until it runs. The script can be run again, offline once the packages
are installed (rerun it after changing `config.toml` or `network.toml`); `systemctl disable`
reverts the service.

### Updating the code on the nodes

The nodes never reach the internet again after the setup. To bring code changes onto them, commit
on the laptop and run, from the repository, with the laptop on the switch (`192.168.50.100`):

```powershell
.\deploy\update_nodes.ps1                 # camera0, camera1, camera2; or e.g. camera0,control
```

It sends the current branch as a git bundle over SSH (`scp`, then `ssh`) and runs
`deploy/update_node.sh` on each node: checks the branch out exactly as on the laptop (local edits
on the node are discarded), reruns `setup_pi.sh` if `deploy/`, `src/pyproject.toml` or
`src/config/config.toml` changed, restarts the service and checks that it stays up. Uncommitted
changes are not sent. The SSH user defaults to the node name (`-User` to change it); with
password SSH each node asks twice, after the key-only switch not at all. A new OS package still
needs the node online (`setup_pi.sh` fails at step 1 and says so).

### Debug settings (branch `test/camera-integration` only)

The integration-test branch carries debug changes so the chain can run on the rig before the open
problems in [`debug-open-problems.md`](debug-open-problems.md) are solved. They make positions less
accurate and switch off protections: **not for acceptance runs, and all of them must be removed
before anything is merged to `main`**.

| Setting | Where | Effect |
| --- | --- | --- |
| `debug_calibration_max_reprojection_px = 5.0` in `src/config/config.toml` | cameras, control node, monitor | Calibration accepted up to 5 px rms instead of 0.5 px (F-VLT-12); pose check limit 2 + 5 = 7 px. Each node prints a `DEBUG: calibration limit …` line at start |
| `debug_pose_check_warn_only = true` in `src/config/config.toml` | cameras | A failed pose check only logs `camera_moved` with `ignored: true`; the camera stays calibrated. A camera that really moved gives wrong positions until it is restarted |
| `debug_observation_max_age_ms = 150.0` in `src/config/config.toml` | control node | Observations are used up to 150 ms old instead of 25 ms; the allowed skew between cameras and the prediction horizon rise with it. Needed while the cameras take 16–76 ms per frame; the laser lags the moving ball |
| `debug_ball_colour = "blue"` in `src/config/config.toml` | cameras | The painted blue ball is found by colour instead of brightness: it is the only thing with almost no red against green and blue (1 − 2R/(G+B)); marker frames, the board and warm-lit wood are ignored, also when the room light changes. After changing the light, restart the camera nodes (exposure, gain and white balance are measured at start and then locked). `"white"` (default) is the concept's matte white ball |
| `--debug-markers` (start option of `camera.camera_node`) | one camera | Draws the ArUco marker boxes into the monitor image and saves annotated frames; costs frame rate, off by default |
| `_REPROJ_MAX_PX = 5.0` in `src/common/messages.py` (code) | all nodes | The message codec lets calibrations up to 5 px through, so the control node can apply the debug limit |
| Monitor image worker thread, relative ball detector (code) | cameras | See `debug-open-problems.md` problems 5 and 6 |

**Switching a setting on or off for all cameras:** edit `src/config/config.toml` (comment the line
out or set `false`), commit, then update the cameras. `config.toml` changed, so the update also
rewrites `/etc/vlt/config.toml` on each node and restarts the service:

```powershell
.\deploy\update_nodes.ps1 -Nodes camera0,camera1   # only the cameras that are connected
```

Check on the node that the start-up line matches (`DEBUG: …` present or gone):

```bash
journalctl -u vlt-camera@0 -n 40 | grep DEBUG
```

**For one camera only, without a commit:** edit `/etc/vlt/config.toml` on that node and restart it
(the next update that changes `config.toml` overwrites the edit):

```bash
sudo nano /etc/vlt/config.toml                # e.g. debug_pose_check_warn_only = false
sudo systemctl restart vlt-camera@0
```

**Control node:** it was set up without `setup_pi.sh`, has no git and reads
`/opt/vlt/multi-camera-voxel-tracker/src/config/config.toml` directly, which holds its hand-edited
`192.168.50.x` addresses: never copy the repository's `config.toml` over it. Copy the changed source
files and set the debug line by hand (laptop, from the repository):

```powershell
scp src/common/config.py src/common/messages.py src/control/validity_gate.py src/control/target_builder.py src/control/control_node.py control@192.168.50.20:/tmp/
```

On the control node:

```bash
D=/opt/vlt/multi-camera-voxel-tracker/src
sudo cp /tmp/config.py /tmp/messages.py $D/common/ && sudo cp /tmp/validity_gate.py /tmp/target_builder.py /tmp/control_node.py $D/control/
grep -n "^debug_" $D/config/config.toml        # add or edit the debug lines above `profile = ...`
sudo systemctl restart vlt-control
journalctl -u vlt-control -n 30 | grep DEBUG    # [control] DEBUG: calibration limit 5 px …; observations used up to 150 ms old …
```

`debug_pose_check_warn_only` is not needed on the control node.

**Monitor (laptop):** it reads the repository's `src/config/config.toml`; restart it after a change
(`cd src && python3 -m monitor.monitor_server`).

**Marker drawing (`--debug-markers`) on one camera:** a systemd drop-in adds the option; removing
the drop-in switches it off again.

```bash
sudo mkdir -p /etc/systemd/system/vlt-camera@0.service.d
sudo tee /etc/systemd/system/vlt-camera@0.service.d/debug-markers.conf >/dev/null <<'EOF'
[Service]
ExecStart=
ExecStart=/usr/bin/python3 -m camera.camera_node --camera-id %i --config /etc/vlt/config.toml --marker-map /opt/vlt/multi-camera-voxel-tracker/src/config/marker_map_400mm.json --profile /opt/vlt/multi-camera-voxel-tracker/src/config/camera_profile.json --log-dir /var/log/vlt --debug-markers
EOF
sudo systemctl daemon-reload && sudo systemctl restart vlt-camera@0

# off again
sudo rm /etc/systemd/system/vlt-camera@0.service.d/debug-markers.conf
sudo systemctl daemon-reload && sudo systemctl restart vlt-camera@0
```

The physical setup (cube, camera mounts, printing and measuring the markers, trace pin) is described
in [`src/camera/README.md`](src/camera/README.md) §4. Provisioning of the galvo node is not
scripted yet; it needs `192.168.50.30` on its Ethernet port.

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
