#!/usr/bin/env python3
"""Generate the M4 node report of the camera node (DRS_M4_<team>_CameraNode.pdf).

M4 asks for one self-contained report per node, written by the sub-team that owns it.
This generator produces the report of the camera node (owner: camera team). It copies
the binding detail from the approved architecture in ../VLT/20-concept.md — requirement
texts with acceptance, message fields and JSON examples, monitoring payloads, the
camera node's stages of the transaction tables and its fault reactions — so the report
cannot drift from the concept. The node test specification, the platform and toolchain
description and the open points are written here, by the camera team, and use only
values that the concept already fixes.

Usage (from the repository root):
    python3 planning/build/reports/build_m4_node_reports.py
"""

import os
import pathlib
import re
import shutil
import subprocess
import sys

sys.dont_write_bytecode = True  # no __pycache__ next to the generators
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import build_m2_report as m2  # noqa: E402
import build_m3_report as m3  # noqa: E402

TEAM = m2.TEAM
MILESTONE = "M4"
REPORT_DATE = "3 December 2026"
# concept v2: rev 35 + the compact setup ADR-VLT-026 (accepted by the sponsor 2026-12-03); the M3 reports keep rev 35
CONCEPT = m3.CONCEPT.with_name("20-concept.v2.md")
ADR026_DATE = "3 December 2026"
OUT_DIR = m3.OUT_DIR
OWNER = "camera team"

esc, md, section = m2.esc, m2.md, m2.section
table_rows, tbl, clean = m3.table_rows, m3.tbl, m3.clean

CAMERA_WORDS = ["camera node", "camera sensor", "camera → control", "CameraNode", "Detector", "FrameSource"]


def p(s: str) -> str:
    """Paragraph from markdown text."""
    return md(clean(s)) + "\n\n"


def small(body: str, size: str = "7.6pt") -> str:
    return f"#block[#set text(size: {size})\n{body}]\n"


# --------------------------------------------------------------------------- requirements

# requirement IDs this node serves, grouped by how the camera node takes part
REQS_OWN = ["F-VLT-1", "F-VLT-2", "F-VLT-12", "F-VLT-17", "F-VLT-43", "F-VLT-44", "NF-VLT-17", "NF-VLT-21"]
REQS_SHARED = ["NF-VLT-1", "F-VLT-11", "F-VLT-18", "F-VLT-20", "F-VLT-22", "F-VLT-23", "F-VLT-24", "F-VLT-28", "F-VLT-38",
               "NF-VLT-5", "NF-VLT-6", "NF-VLT-8", "NF-VLT-10", "NF-VLT-11", "NF-VLT-13", "NF-VLT-14",
               "NF-VLT-15", "NF-VLT-18", "NF-VLT-19", "NF-VLT-22", "NF-VLT-23", "NF-VLT-24", "NF-VLT-26",
               "NF-VLT-27", "NF-VLT-29", "NF-VLT-31", "NF-VLT-33", "NF-VLT-34", "NF-VLT-35"]

# what the camera node contributes to each shared requirement
SHARE = {
    "NF-VLT-1": "detects ball and spot in every frame throughout the operating envelope of the compact setup (40 mm ball, ≤ 500 mm/s, ≤ 1500 mm/s², ADR-VLT-026)",
    "F-VLT-11": "sends an Observation for every frame, so that the control node can tell *absent* from *ball not seen*",
    "F-VLT-18": "measures and reports its own clock offset in every Observation and in `health`",
    "F-VLT-20": "marks every Observation with `synced` from its own sync state",
    "F-VLT-22": "stamps every Observation with exposure and stage times on the shared clock",
    "F-VLT-23": "sender side: only schema-valid, finite messages ≤ 1400 bytes, strictly increasing `frame_seq`",
    "F-VLT-24": "loads and checks configuration, marker map and camera profile; binds `setup_revision` and `calibration_id`",
    "F-VLT-28": "starts in its ground state in any power-up order",
    "F-VLT-38": "sends camera images with its own detection drawn in",
    "NF-VLT-5": "runs the clock-sync client (ptp4l, slave) and keeps ≤ 0.5 ms to the reference",
    "NF-VLT-6": "monitoring in a separate sender process, `put_nowait`, drop on full",
    "NF-VLT-8": "images ≤ 5/s, ≤ 320 × 240 px",
    "NF-VLT-10": "the loop process has no command interface and opens no listening port",
    "NF-VLT-11": "stores no camera image unless enabled in the configuration",
    "NF-VLT-13": "node set up by the setup script; node tests automated",
    "NF-VLT-14": "camera code in its own folder `camera/`",
    "NF-VLT-15": "Raspberry Pi 3 Model B+ on the demo switch",
    "NF-VLT-18": "T1 stages 1–3: input 19 ms, camera action 4 ms, transmission 1 ms",
    "NF-VLT-19": "CPU ≤ 75 %, RAM ≤ 50 % at 80–120 fps",
    "NF-VLT-22": "hardware-free node tests with SimFrameSource and SimClock",
    "NF-VLT-23": "fault-containment region *camera node*; its crash, omission or timing failure is tolerated (k = 1)",
    "NF-VLT-24": "own clock within π/2 = 0.5 ms; exposure-time mapping ≤ 0.5 ms",
    "NF-VLT-26": "input and camera-action stages of T1, T3 and T6",
    "NF-VLT-27": "one frame buffer, newest frame only, never a backlog",
    "NF-VLT-29": "trace pin pulse at Observation sent and at each full second",
    "NF-VLT-31": "runs its node tests against simulated peers; delivers CameraNodeSim to the others",
    "NF-VLT-33": "capture period 8.3–13 ms, detection WCET 4 ms, measured as high-water mark",
    "NF-VLT-34": "the camera rows of the reaction matrix (camera absent, sync loss, camera moved)",
    "NF-VLT-35": "detection share of the perception budget (≤ 6 mm p99 together with calibration and triangulation, against the 20 mm ball radius, ADR-VLT-026)",
}


def all_reqs(text: str) -> dict:
    out = {}
    for prefix, head in (("F", "## 3. Functional Requirements"), ("NF", "## 5. Non-Functional Requirements")):
        for r in m2.requirements(section(text, head), prefix):
            out[r["id"]] = r
    return out


def req_block(r: dict) -> str:
    c = lambda s: "[" + md(clean(m2.clean(s))) + "]"  # noqa: E731 — both cleaners: no section or revision references
    return f'#req("{r["id"]}", {c(r["text"])}, {c(r["reason"])}, {c(r["acc"])})\n'


# --------------------------------------------------------------------------- hand-written content (camera team)

INSTANCES = [
    ["camera0", "0", "side view, (−1440, 200, 810) mm", "(200, 200, 200) mm", "PTP slave; sends to the control node and the monitoring laptop"],
    ["camera1", "1", "side view, (200, −1440, 810) mm", "(200, 200, 200) mm", "PTP slave; sends to the control node and the monitoring laptop"],
    ["camera2", "2", "high view, (490, −240, 1760) mm", "(200, 200, 200) mm", "PTP slave; sends to the control node and the monitoring laptop"],
]

MODULES = [
    ["`camera/frame_source.py`", "FrameSource", "picamera2 capture in profile VLT-CAM-1; exposure, gain and white balance locked after ≤ 5 s; one frame buffer; sensor timestamp → shared clock incl. rolling-shutter row time (F-VLT-43)"],
    ["`camera/detector.py`", "Detector", "ball disc (matte white, luma threshold, moments) and laser spot (red excess, compact blob) in one frame; vectorised NumPy/OpenCV; rectified to frame-mid time (F-VLT-1/2)"],
    ["`camera/calibrator.py`", "Calibrator", "start-up calibration from ≥ 4 ArUco markers on ≥ 2 planes, reprojection ≤ 0.5 px, ≤ 10 s (F-VLT-12)"],
    ["`camera/pose_checker.py`", "PoseChecker", "pose check every 1 s in a low-priority process; > 2 px → camera moved (F-VLT-12)"],
    ["`camera/camera_node.py`", "CameraNode", "node main: ground state, loop per frame, Observation and CameraCalibration out, images to monitoring (F-VLT-1/17/28/44)"],
    ["`common/camera_model.py`", "CameraModel", "pinhole + Brown distortion, projection and rays; owned by the camera team, used by the control node"],
    ["`camera/sim_camera.py`", "SimFrameSource", "hardware simulator of FrameSource (test only)"],
]

USED = ["ClockStatus (shared clock, sync state)", "Config, SetupIdentity (configuration, `setup_revision`, `calibration_id`)",
        "MessageCodec, StateLink (encoding, UDP send)", "RtLoop (RT priority, core pinning, high-water marks)",
        "MonitorLink, EventLog, NodeHealth (monitoring, local log, health)", "TracePin (logic-analyzer pulses)"]

BUDGET_ROWS = [
    ["T1 tracking (firm, p99 ≤ 45 ms end to end)", "1 input: wait for the next exposure + readout", "**19 ms** (frame period 8.3–13 ms incl. jitter, + readout 6 ms)", "capture ≥ 80 fps free-running; never queue frames; exposure ≤ 2000 µs"],
    ["T1", "2 action: detect, rectify, encode, send", "**4 ms** WCET per frame", "detection on the 640 × 480 stream with vectorised calls only; RT priority, core 3, GC off in the loop; overrun → newest frame only, late frame dropped and counted"],
    ["T1", "3 transmission camera → control (UDP ≤ 1400 B)", "**1 ms**", "non-blocking send, no retransmission; datagram ≤ 1400 bytes"],
    ["T3 unsafe-condition shutdown (hard, 100 ms)", "1 input + 2 action + 3 transmission", "**19 ms + 4 ms + 1 ms**", "as T1: the condition (spot outside the cube, ball lost, foreign spot) reaches the control node with the next frame"],
    ["T6 effect supervision (hard, 600 ms)", "1 input: next frame showing the misaim", "**13 ms** (one frame period); its exposure starts the 500 ms persistence window", "correct `t_exposure_ns` (≤ 0.5 ms), spot reported in every frame"],
    ["fault reaction *camera data loss: camera absent* (100 ms)", "origin: exposure of the last valid Observation", "control node detects age > 25 ms", "send an Observation for every frame, also *not seen*, so a working camera is never aged out (frame period ≤ 13 ms + 10 ms to send < 25 ms)"],
    ["fault reaction *camera data loss: sync loss* (100 ms)", "detection on the camera node", "**20 ms** poll + **24 ms** to the next Observation with `synced` false (of 66.5 ms)", "ClockStatus polls ptp4l every 20 ms; the next Observation carries the new state"],
    ["mode activity *camera reintegration* (no limit)", "node start → Observations count again", "start-up calibration **≤ 10 s** (exposure warm-up ≤ 5 s), CameraCalibration every **500 ms**", "calibrate without operator action, then announce the calibration"],
    ["mode activity *arming check* (1 s) / *galvo scan* (60 s per attempt)", "spot measurement per point", "each check point measured within **250 ms**; galvo scan 27 points × ≤ **250 ms** + fit ≤ 2 s ≈ **9 s** per attempt", "report the spot in every frame while the laser is on"],
    ["pose check (F-VLT-12)", "detect a moved camera", "period **1 s**", "low-priority process on core 2; never delays the loop"],
]

PERIODIC = [
    ["capture", "8.33 ms", "13 ms", "1 ms (CPU) + 6 ms readout (device)", "loop process, core 3"],
    ["detection + Observation", "8.33 ms", "13 ms", "4 ms", "loop process, core 3"],
    ["CameraCalibration", "500 ms", "500 ms + 1 frame", "< 0.5 ms", "loop process (state message)"],
    ["pose check", "1 s", "1 s + 1 frame", "not budgeted (low priority)", "pose-check process, core 2"],
    ["monitoring enqueue (status ≤ 20 Hz, health, diagnostics)", "50 ms", "1 s", "0.5 ms", "sender process, cores 0–1"],
    ["image encoding (JPEG, base64)", "200 ms", "210 ms", "10 ms", "sender process, cores 0–1"],
]

SIGNALS = [
    ["Observation", "out → control node", "camera ID, session, frame sequence, setup, profile and calibration ID, `t_exposure_ns`, ball and spot (or null), sample times, exposure, gain, clock offset, `synced`, stage times", "one per captured frame, 80–120/s; UDP unicast, JSON ≤ 1400 B"],
    ["CameraCalibration", "out → control node", "camera, session, profile, setup and calibration IDs, K, distortion, rotation, translation, residual, markers", "every 500 ms; UDP, JSON ≤ 1400 B"],
    ["MonitorMessage", "out → monitoring laptop", "kinds `status`, `health`, `diagnostics`, `event`, `image`; plus the mirror copy of every Observation and CameraCalibration", "status ≤ 20 Hz, health and diagnostics 1/s, events at once, images ≤ 5/s; UDP ≤ 60 000 B, best effort"],
    ["PTP (IEEE 1588)", "in/out ↔ control node (grandmaster)", "sync, follow-up, delay request/response (kernel, ptp4l, software timestamps)", "ptp4l default intervals; status polled every 20 ms"],
    ["SSH (administration)", "in ← team machine", "install, start/stop, configuration, logs; key only, never the loop", "on demand, not during acceptance runs"],
    ["camera frames (CSI-2)", "in ← Camera Module v2.1", "640 × 480 stream, sensor timestamp, exposure, gain metadata", "80–120 fps"],
    ["trace pin (GPIO, 3.3 V)", "out → logic analyzer", "≈ 10 µs pulse at Observation sent; 1 ms pulse at every full second of the shared clock", "per frame + 1/s"],
]

HARDWARE = [
    ["Computer", "Raspberry Pi 3 Model B+ (BCM2837B0, 4 × Cortex-A53 1.4 GHz, 1 GB RAM), given hardware (NF-VLT-15)"],
    ["Sensor", "Raspberry Pi Camera Module v2.1 (Sony IMX219, rolling shutter, fixed focus) on the CSI-2 ribbon; mode 640 × 480 at ≈ 103 fps uses a cropped sensor area (≈ 26.5° × 20° field of view); at ≈ 1.75 m it covers the whole 400 mm cube (ball 28–34 px, ≈ 1.3 mm/px), one mode for calibration and tracking (ADR-VLT-026)"],
    ["Actuators", "none; the only output pin is the trace pin for the logic analyzer"],
    ["Passive reference", "12 ArUco markers (DICT_4X4_50, 90 mm coded square + 15 mm margin), 4 per panel on the three cube panels, shortest side ≥ 19 px in every camera; corners measured once by hand (marker map) (ADR-VLT-026)"],
    ["Network", "Ethernet (on the Pi 3 B+ attached over USB 2.0; budgeted as 100 Mbit/s) to the isolated demo switch; no Wi-Fi, no uplink (NF-VLT-28)"],
    ["Storage", "microSD card with the node image; logs bounded to 50 MB per session; no images stored (NF-VLT-11)"],
    ["Power", "5 V / 2.5 A supply per node; camera powered from the Pi"],
]

PLATFORM = [
    ["Operating system", "Raspberry Pi OS (the release pinned in the setup script), minimal: no desktop, Wi-Fi, Bluetooth, NTP or other time service (NF-VLT-28)"],
    ["Language", "Python 3 as shipped with the OS image (ADR-VLT-023); no compiled code of our own"],
    ["Libraries", "picamera2/libcamera (capture, sensor timestamps), NumPy (vector maths), OpenCV Python bindings incl. ArUco (detection, calibration), the shared package `common/` of the repository"],
    ["Clock", "linuxptp `ptp4l` as slave of the control node (grandmaster), software timestamping (ADR-VLT-002); ClockStatus polls it every 20 ms"],
    ["Real-time setup", "loop process `SCHED_FIFO`, pinned to core 3, garbage collection off inside the loop and run only in the slack (RtLoop); pose check on core 2 at low priority; monitoring, logging and the clock poller on cores 0–1"],
    ["Processes", "1 loop process (capture, detection, send), 1 pose-check process, 1 monitoring sender, 1 log writer, 1 clock poller; started by one systemd service"],
    ["Toolchain", "Git repository with review before merge (NF-VLT-13); pytest for unit, contract and replay tests on any PC (no hardware); the same tests run on the target; `ruff` for style; profiling with RtLoop high-water marks and `perf` on the target"],
    ["Build", "none: Python sources are installed as one package (`pyproject.toml`, entry point `vlt-camera`); the same repository version runs on every node"],
]

DEPLOY = [
    "**Fresh node:** the setup script (owner of the setup scripts still to be named, see open points) writes the pinned OS image to the microSD card, installs the packages from the OS repository, clones the repository at the reviewed commit, installs the package, the systemd service `vlt-camera@<id>` and the ptp4l configuration, disables the services NF-VLT-28 lists, and installs the team's SSH public keys (key only, password login off).",
    "**Update:** over SSH (key only, ADR-VLT-014) from a team machine on the isolated switch: `git fetch` + checkout of the reviewed commit, package reinstall, service restart. Configuration and calibration files change only by the same path and take effect only at the restart (no command interface, NF-VLT-10).",
    "**Profiles:** the *demo* image has no test tools; the *test* image adds FaultInjector and the logging needed for the node tests (never in the demo image).",
    "**Identity:** the node learns its camera ID (0, 1, 2) from the installation configuration on its card; the deployed git commit is reported in `health` (`software_version`, F-VLT-37).",
]

# test specification: ID, test (setup → stimulus), requirement, expected result, time measured by
LOGIC_TESTS = [
    ["CN-L1", "Ball detection on the reference data set: every frame of the three cameras through Detector (PC, no hardware)", "F-VLT-1, NF-VLT-17, NF-VLT-35", "ball position within 3 px of the annotation in ≥ 95 % of the frames with an annotated ball; radius within 2 px in ≥ 95 %; evaluated per camera", "—"],
    ["CN-L2", "Spot detection on the reference data set, incl. the spot inside the ball disc and the laser-off frames", "F-VLT-2, NF-VLT-17", "spot within 3 px of the annotation in ≥ 95 % of the frames with an annotated spot; laser-off frames report *not seen* in ≥ 99 %", "—"],
    ["CN-L3", "SimFrameSource image faults: no ball, second blob, spot only, exposure change", "F-VLT-1, F-VLT-43", "one Observation per frame; `ball`/`spot` null where not present; no exception leaves the loop; the second blob is not reported as the ball when its size or roundness is out of range", "—"],
    ["CN-L4", "Rolling-shutter rectification: rendered 40 mm ball moving at 1000 mm/s (2 × the 500 mm/s envelope) with a known row time", "F-VLT-43, F-VLT-1, NF-VLT-1", "`t_ball_sample_ns`/`t_spot_sample_ns` equal the row times of the rendered positions within 10 µs; rectified centre at frame-mid time within 0.5 px of the truth", "SimClock (exact)"],
    ["CN-L5", "Exposure-time mapping: SimClock with offset and drift; sensor timestamps from SimFrameSource; one frame without timestamp metadata", "F-VLT-43, NF-VLT-24", "`t_exposure_ns` = shared(sensor_ts + exposure/2 + row_time × rows/2) within 1 µs; the frame without metadata gets no invented time: dropped, counted, event logged", "SimClock (exact)"],
    ["CN-L6", "Sender contract test: 10 min simulated swing; every Observation and CameraCalibration decoded with MessageCodec", "F-VLT-23, NF-VLT-27", "100 % decode; ≤ 1400 bytes; `type`, `schema_version` 1; int64 as decimal strings; no NaN/±Inf; values in range", "—"],
    ["CN-L7", "Sequence and session: start `frame_seq` at 2³² − 5, run past the wrap; restart the node object", "F-VLT-17, F-VLT-23, F-VLT-44", "`frame_seq` +1 per captured frame, wraps to 0, newer by the modulo rule; a restart gives a new random `session_id`", "—"],
    ["CN-L8", "Sync flag: SimClock offset 0.6 ms; then sync status older than 100 ms; then back to 0.1 ms", "F-VLT-20, F-VLT-22, NF-VLT-24", "the next Observation after each change has `synced` false / false / true; the node never stops sending", "SimClock: change → first Observation with the new flag ≤ 20 ms + one frame period"],
    ["CN-L9", "Calibration on rendered frames with the marker map: known pose; then 3 markers only; then markers on one plane; then no markers until the deadline", "F-VLT-12, F-VLT-24", "reprojection ≤ 0.5 px and pose within the test tolerance; *too_few_markers* in both reduced cases; *timeout* at the deadline; no CameraCalibration sent on failure; event `calibration_failed` with reason", "SimClock: deadline 10 s"],
    ["CN-L10", "Pose check: markers shifted by 3 px, then by 1 px", "F-VLT-12", "3 px → `moved`, node reports not calibrated, event `camera_moved`; 1 px → pose ok", "SimClock: shift → event ≤ 1 s"],
    ["CN-L11", "CameraCalibration announcement over 60 s simulated time", "F-VLT-44, F-VLT-24", "one message every 500 ms (± one frame period); `calibration_id` = SHA-256 of the calibration; `setup_revision` = node's setup", "SimClock"],
    ["CN-L12", "Setup errors at start: config missing, corrupt marker map, wrong image mode, invalid limits", "F-VLT-24, F-VLT-28", "node stays in its ground state, no loop starts, event `setup_invalid` names the file and rule; nothing is sent with a wrong `setup_revision`", "—"],
    ["CN-L13", "Newest-frame rule: SimFrameSource delivers 3 frames during one slow detection (injected 20 ms delay)", "F-VLT-43, NF-VLT-27", "only the newest frame is processed; the skipped frames are counted; the Observations' `frame_seq` gaps equal the counter", "SimClock"],
    ["CN-L14", "Monitoring back-pressure: MonitorLink queue full, sender process stalled", "NF-VLT-6, NF-VLT-8, F-VLT-38, NF-VLT-11", "loop step time unchanged; drops counted; images ≤ 5/s, ≤ 320 × 240, `jpeg_b64` ≤ 40 kB, MonitorMessage ≤ 60 000 B; overlay equals the node's own detection; no image file written", "RtLoop high-water mark, SimClock"],
]

IO_TESTS = [
    ["CN-I1", "Camera mode on the target: start FrameSource with profile VLT-CAM-1 and log the mode libcamera reports", "F-VLT-43, F-VLT-12 (R-1)", "640 × 480 stream; reported frame rate ≥ 80 fps; the whole 400 mm cube and all 4 markers of each visible panel in the image with ≥ 10 px margin", "sensor timestamps of 10 000 frames: period min/max"],
    ["CN-I2", "Exposure lock in normal room light (reference installation)", "F-VLT-43, F-VLT-12", "after ≤ 5 s: exposure 250–2000 µs, gain 1–8, white-ball luma 160–220; afterwards identical `exposure_us` and `analogue_gain` in every Observation until restart", "EventLog: node start → lock event (local monotonic)"],
    ["CN-I3", "Recording for the reference data set from this node (lossless frames + `t_exposure_ns`), then CN-L1/L2 on it", "NF-VLT-21, F-VLT-1, F-VLT-2", "every listed case recorded for this camera; annotation file passes the schema check; no people in the frames (reviewed)", "—"],
    ["CN-I4", "Calibration on the real markers at power-up", "F-VLT-12", "≥ 4 markers on ≥ 2 planes; reprojection ≤ 0.5 px; calibration complete ≤ 10 s incl. warm-up; CameraCalibration sent", "EventLog: process start → first CameraCalibration (local monotonic)"],
    ["CN-I5", "Turn the camera by a few degrees while running", "F-VLT-12", "pose error > 2 px detected at the next check, node reports not calibrated, event `camera_moved`", "first recorded frame with shifted markers (`t_exposure_ns`) → `camera_moved` event (shared time), ≤ 1 s"],
    ["CN-I6", "Clock sync as PTP slave of the control node (or of a PC grandmaster when the control node is not there), 10 min, monitoring at maximum", "NF-VLT-5, NF-VLT-20, NF-VLT-24, F-VLT-18", "|offset| ≤ 0.5 ms in every sample; offset in every Observation and in `health`", "ClockStatus 20 ms samples; cross-check: full-second trace pulses of this node and the grandmaster on the logic analyzer, difference ≤ 1 ms"],
    ["CN-I7", "Trace pin: capture 1 min on the logic analyzer (profile A, channel 4/5/6 = camera 0/1/2)", "NF-VLT-29", "one ≈ 10 µs pulse per Observation sent (count = number of Observations); 1 ms pulse at each full second", "logic analyzer ≥ 10 MS/s"],
    ["CN-I8", "Sync loss on the target (test profile): FaultInjector stops ptp4l; then steps the clock by 50 ms", "F-VLT-20, F-VLT-22, NF-VLT-34", "Observations carry `synced` false; event `sync_lost`; node keeps sending; `sync_regained` after recovery", "FaultInjector log (local monotonic) → first Observation with `synced` false"],
    ["CN-I9", "Restart of the node service during a run with two other (real or simulated) cameras", "F-VLT-17, F-VLT-44, F-VLT-28", "new `session_id`, ground state, recalibration, CameraCalibration, then Observations; no other node restarted", "EventLog: restart → first CameraCalibration; ≤ 10 s after sync"],
    ["CN-I10", "Network surface: port scan of the node; SSH login with password", "NF-VLT-10, NF-VLT-28", "listening ports only SSH and PTP; the loop opens no listening socket; password login refused", "—"],
    ["CN-I11", "Images on the monitoring laptop with the laptop present, then unplugged; inspect the SD card after the run", "F-VLT-38, NF-VLT-7, NF-VLT-8, NF-VLT-11", "≤ 5 images/s, ≤ 320 × 240 with the overlay; with the laptop absent the loop timing is unchanged (CN-T1); no image file on the card", "monitor receive rate; RtLoop high-water mark"],
]

TIMING_TESTS = [
    ["CN-T1", "Camera action stage: 10-min loaded run at the profile frame rate, monitoring at maximum, pose check running", "NF-VLT-33, NF-VLT-18 (T1 stage 2), ADR-VLT-023 (R-2)", "WCET high-water mark of detect + encode + send ≤ 4 ms; overruns counted (target 0)", "RtLoop: `CLOCK_MONOTONIC_RAW` around each callback; per frame also `t_sent_ns − t_readout_ns` from the Observation"],
    ["CN-T2", "Input stage: same run", "NF-VLT-18 (T1 stage 1), NF-VLT-33", "frame period 8.33–13 ms (from consecutive `t_exposure_ns`); `t_readout_ns − t_exposure_ns` ≤ 6 ms; frame wait + readout ≤ 19 ms", "node timestamps (shared clock); not measured optically (no optical stimulus, team decision)"],
    ["CN-T3", "Observation age when sent: same run", "F-VLT-43", "`t_sent_ns − t_readout_ns` < one frame period, so every Observation leaves before the next frame is read out; `t_sent_ns − t_exposure_ns` ≤ 6 + 4 = 10 ms", "node timestamps"],
    ["CN-T4", "Transmission stage: same run with the receiver (control node, or the S1 control node on a PC) stamping every arrival", "NF-VLT-18 (T1 stage 3)", "receive stamp − `t_sent_ns` ≤ 1 ms in ≥ 99.9 % of the datagrams; no datagram > 1400 B", "receiver stamp on the shared clock; uncertainty ≤ π = 1 ms stated with the result; final check in the joint S8 run"],
    ["CN-T5", "Rate and completeness: same run", "F-VLT-43, F-VLT-44", "≥ 80 Observations/s per 1 s window; every `frame_seq` accounted for (sent or counted as skipped); CameraCalibration every 500 ms ± 13 ms", "receiver log + node counters"],
    ["CN-T6", "Resources: 10 min at 120 fps (worst case), monitoring at maximum", "NF-VLT-19", "CPU ≤ 75 % average, RAM ≤ 50 %; no memory growth > 10 %", "NodeHealth 1-s samples (`health`)"],
    ["CN-T7", "Exposure-time mapping on the target (coarse, no optical test): recorded swing of all three cameras; per-camera time offset estimated from the triangulation residual", "F-VLT-43, NF-VLT-24", "estimated offset of this camera ≤ 0.5 ms", "offline fit on the recorded Observations (replay), against the other two cameras"],
    ["CN-T8", "Calibration time: 10 power-ups in normal room light", "F-VLT-12", "calibration ≤ 10 s each, exposure warm-up ≤ 5 s each", "EventLog local monotonic stamps: process start → lock → first CameraCalibration"],
    ["CN-T9", "Sync-loss detection time (test profile): 10 injections of a 50 ms clock step / ptp4l stop", "F-VLT-20, NF-VLT-26, NF-VLT-34", "first Observation with `synced` false ≤ 20 ms poll + 24 ms = 44 ms after the injection (camera share of the 66.5 ms fault reaction)", "FaultInjector log → Observation `t_sent_ns`; trace pulse of that Observation on the logic analyzer"],
    ["CN-T10", "Monitoring off / on / stalled (SIGSTOP of the sender process): three 10-min runs", "NF-VLT-6, NF-VLT-9", "detection high-water mark and frame-period statistics identical within measurement noise in the three runs", "RtLoop high-water marks and histograms"],
]


STUBS = [
    ["SimFrameSource (`camera/sim_camera.py`)", "camera sensor and picamera2", "same interface as FrameSource; frames rendered from a Scenario (grey background, white ball, red spot, markers through CameraModel with the profile resolution and row time) or played from the reference data set with its `t_exposure_ns`; image faults: no ball, second blob, spot only, moved camera, exposure change, dropped or late frames", "CN-L1 … L14"],
    ["Scenario (`sim/scenario.py`)", "the physical world", "ball trajectory in the operating envelope (synthetic swing or reference data), laser on/off and spot position, camera calibrations; the same ground truth the control team uses", "CN-L3, L4, L9, L13"],
    ["SimClock (`common/sim_clock.py`)", "ptp4l and the shared clock", "same interface as ClockStatus; settable time, offset, sync loss, status age, clock steps; monotonic clock never steps", "CN-L4, L5, L8 … L13"],
    ["StateLink on loopback / in-memory pair, with a fault wrapper", "the network and the control node's socket", "captures every datagram the node sends; can drop, delay, duplicate, reorder, corrupt", "CN-L6, L7, L11"],
    ["Receiver-side contract checker (MessageCodec + SequenceTracker of `common/`)", "the control node", "decodes and sequence-checks every Observation and CameraCalibration exactly as the control node's input would", "CN-L6, L7, CN-T4, T5"],
    ["S1 control node on a PC, or MonitorServer on the laptop", "the real control node (on the target)", "receives and stamps the node's messages on the shared clock (mirror stream), shows calibration, sync and images", "CN-I6 … I11, CN-T4, T5"],
    ["PC as PTP grandmaster (ptp4l master)", "the control node as clock reference", "lets CN-I6/I8 run before the control node exists", "CN-I6, I8, T9"],
    ["TracePin(None)", "the trace GPIO", "no pin in simulation; on the target the real pin is used", "all logic tests"],
    ["MonitorLink without `monitor_host`, or with a captured queue", "the monitoring laptop", "no sender process; or the queue is read by the test to check rates and sizes", "CN-L14"],
    ["FaultInjector (test profile only)", "rare faults on the target", "local schedule: ptp4l stop, clock step, SIGSTOP of a process, CPU load; logs every injection", "CN-I8, CN-T9, T10"],
]

RISKS = [
    ["R-1 / A-5", "Camera mode: the 640 × 480 mode (≈ 103 fps) sees only ≈ 26.5° × 20°. Resolved by design with the compact setup accepted by the sponsor on 3 December 2026 (ADR-VLT-026): 400 mm cube, cameras at ≈ 1.6–1.75 m, one camera mode for calibration and tracking. Not yet measured on the delivered camera.", "CN-I1 on the bench in S2: 640 × 480 at ≥ 80 fps with the whole cube and all 12 markers in view (≥ 10 px margin); a failure needs a new change request", "camera team"],
    ["R-2 / A-6", "Detection in Python may exceed 4 ms per frame on the Pi 3.", "CN-T1 in S2; lever: region of interest around the last ball, lower detection resolution, then a compiled kernel (change request)", "camera team"],
    ["NF-VLT-19", "CPU ≤ 75 % and RAM ≤ 50 % at 80–120 fps with detection, JSON and image encoding not yet shown.", "CN-T6 in S2", "camera team"],
    ["Mapping check", "The exposure-time mapping (≤ 0.5 ms) is checked only coarsely, from the triangulation residual; no optical stimulus (team decision).", "CN-T7; a larger offset blocks S2 acceptance", "camera team"],
    ["Error budget (compact setup)", "NF-VLT-35 now budgets 6 / 4 / 5 mm + 2 mm reserve = 17 mm against the 20 mm ball radius, joint aiming error ≤ 18 mm p95. Perception is tightened from 10 to 6 mm. Scaled from the M3 derivation, the prediction term at release is ≈ 4.2 mm, above its 4 mm share unless the measured velocity noise is lower than assumed. A light ball is also damped faster and moved by drafts.", "CN-L1 per camera; prediction term re-derived with the detection noise measured in S2; joint p95 aiming error in the S8 run", "camera team, with the control team"],
    ["OQ-18 moved camera", "When the pose check finds the camera moved, the node reports itself not calibrated, but no loop message carries that state: the control node keeps using the calibration it already validated, so the 1 s exclusion of F-VLT-12 is not yet assured. The all-zero `calibration_id` proposal (ADR-VLT-027) was rejected by the sponsor.", "agree a mechanism with the control team before S2 (a message change needs the review of all three teams); then CN-L10 and CN-I5 also check the exclusion at the control node", "camera team, with the control team"],
    ["Calibration in the narrow view", "Intrinsics, distortion and pose are estimated at every start from the 12 markers seen in the 26.5° × 20° view; focal length and distortion are only weakly determined by such a view.", "CN-L9 with realistic corner noise; CN-I4 and CN-T8 on the bench in S4 (reprojection ≤ 0.5 px, perception share ≤ 6 mm); a failure needs a change request", "camera team"],
    ["MonitorMessage payloads", "The monitoring kinds and payloads are proposed; review of all three teams pending.", "camera team reviews its `status` and `image` payloads before S7 builds the monitor", "camera team"],
    ["Marker map", "Marker corners on the cube frame are measured by hand; their error enters every calibration.", "measure and record in S4 (≤ 2 mm reference uncertainty)", "camera team"],
    ["Software PTP on the Pi 3", "The Pi 3 B+ Ethernet has no hardware timestamping; ≤ 0.5 ms per node is expected but not measured.", "CN-I6 with monitoring at maximum", "control team (grandmaster), camera team (slave)"],
    ["Setup scripts", "The owner of the node image and setup scripts is not yet named; the camera node depends on it for NF-VLT-13 and NF-VLT-28.", "name the owner before S8", "system design"],
    ["FaultInjector", "Owned by the first node team that finishes its node slice; needed for CN-I8 and CN-T9.", "if the camera team finishes first, it builds the FaultInjector", "first node team done"],
]


# --------------------------------------------------------------------------- report

def stage_tables(text: str) -> str:
    out = []
    tx = section(text, "### 11.2 Transactions, fault reactions and mode activities")
    for h, body in m3.sub_tables(tx):
        rows = table_rows(body)
        if h.startswith("T"):
            mine = [r for r in rows if r[0] and any(w in " ".join(r[1:3]) for w in CAMERA_WORDS)]
            if not mine:
                continue
            total = [r for r in rows if "end to end" in r[1]]
            out.append(f"\n=== {md(clean(h))}\n")
            out.append(small(tbl("(4mm, 18mm, 25mm, 1.7fr, 14mm, 12mm, 17mm, 1.1fr, 0.9fr)",
                                 ["\\#", "Stage", "Node / element", "What happens", "Period", "WCET", "Worst case", "Error handling", "Check"],
                                 mine), "7.2pt"))
            if total:
                out.append(p("End to end, all nodes: " + total[0][6] + "."))
        elif h.startswith("Fault"):
            mine = [r for r in rows if "camera" in " ".join(r[:3])]
            out.append("\n=== Fault reactions with a camera-node part\n")
            out.append(small(tbl("(22mm, 1fr, 1fr, 0.9fr, 0.9fr, 0.8fr, 18mm)",
                                 ["Fault reaction", "Origin", "Detection", "Reaction", "Worst case", "Deadline (class)", "Requirement"], mine), "7.2pt"))
        elif h.startswith("Mode"):
            mine = rows
            out.append("\n=== Mode activities with a camera-node part\n")
            out.append(small(tbl("(24mm, 1fr, 1.4fr, 18mm, 20mm)", ["Mode activity", "Start → end", "Composition", "Worst case", "Limit"], mine)))
        elif h.startswith("Numeric"):
            out.append("\n=== Validity limits that the camera node's data must meet\n")
            out.append(p(body.strip().replace(" (Gate 2, follows from the target expiry of A-1)", "").replace(" (finding A-1)", "")))
    return "".join(out)


def build(text: str) -> str:
    reqs = all_reqs(text)
    a = []
    pre = m2.PREAMBLE.replace("__MS__ · Requirements", "__MS__ · Node report: camera node")
    a.append(pre.replace("__TEAM__", TEAM).replace("__MS__", MILESTONE).replace("__DATE__", REPORT_DATE))
    a.append(f"""
#v(55mm)
#text(size: 26pt, weight: "bold")[{esc(TEAM)}]
#v(4mm)
#text(size: 15pt)[Milestone {MILESTONE} — Node report: camera node (camera nodes 0, 1, 2)]
#v(10mm)
#text(size: 12pt)[Team: {esc(TEAM)} #linebreak() Milestone: {MILESTONE} — node design and node test specification #linebreak() Node: camera node #linebreak() Owner: {OWNER} #linebreak() Date: {REPORT_DATE}]
#v(25mm)
#block(width: 100%, inset: 8pt, stroke: 0.8pt)[*What this is.* The design of the camera node and how it is tested on its own: its role, its share of the timing budgets, its interfaces, its platform, the node test specification, the simulators that replace its hardware and its peers, and its open points. Written by the {esc(OWNER)} from the architecture approved at Gate 2 on {m3.GATE2_STATE} (milestone M3), with the compact setup accepted by the sponsor on {ADR026_DATE} (ADR-VLT-026). The three camera nodes run the same software; they differ only in camera ID and mounting position. The report is complete in itself: budgets, message descriptions and requirement texts it needs are repeated here. Other nodes are named only by node name and message.]
#v(1fr)
#text(size: 8.5pt, fill: luma(70))[{esc(m2.LECTURE)} Requirement IDs (F-VLT-n, NF-VLT-n) are the team's requirements approved at Gate 1 and amended at Gate 2 and on {ADR026_DATE} (ADR-VLT-026); decision IDs are ADR-VLT-n; T1, T3, T6, T8 are the transactions; test IDs CN-L (logic), CN-I (I/O), CN-T (timing) belong to this report.]
#pagebreak()
#outline(depth: 2, indent: auto)
#pagebreak()
""")

    # 1 role ------------------------------------------------------------------
    a.append("= The node and its role\n")
    a.append(p("The system tracks a ball swinging on a string through a 400 mm cube (40 mm table-tennis ball; compact setup ADR-VLT-026, accepted by the sponsor on 3 December 2026) and keeps a laser spot on it. Three **camera nodes** stand around the cube; each captures frames at ≥ 80 fps, finds the ball and the laser spot in every frame and sends one **Observation** per frame to the **control node**, stamped with the exposure time in the shared clock. The control node fuses the observations of at least two cameras into the 3D ball position, predicts it and sends a **Target** to the **galvo node**, which steers the mirrors and switches the laser. Because the cameras also see the spot, the system measures its own aiming error."))
    a.append(p("The camera node is the system's only sensor for the ball and the spot. It never decides anything about the laser: an unsynchronized or uncalibrated camera node keeps sending its observations with the corresponding flags, and the control node decides. A camera node has no mode beyond *calibrated* / *not calibrated*. Its own crash, omission or timing failure is a tolerated fault (one of three cameras, NF-VLT-23)."))
    a.append("== Tasks\n")
    a.append(tbl("(40mm, 1fr)", ["Task", "What the node does"], [
        ["Capture", "free-running capture at 80–120 fps in profile VLT-CAM-1 (640 × 480), exposure, gain and white balance locked after ≤ 5 s, newest frame only (F-VLT-43)"],
        ["Time-stamp", "maps the sensor timestamp to the shared clock at frame-mid exposure, ≤ 0.5 ms error, with rolling-shutter row timing (F-VLT-43, NF-VLT-24)"],
        ["Detect", "ball disc (centre, radius) and laser spot, or *not seen*, in every frame (F-VLT-1, F-VLT-2)"],
        ["Report", "one Observation per frame; CameraCalibration every 500 ms (F-VLT-44)"],
        ["Calibrate", "at every start from the frame markers, ≤ 10 s, reprojection ≤ 0.5 px; pose check every 1 s (F-VLT-12)"],
        ["Restart", "starts in its ground state in any order and rejoins without restarting other nodes (F-VLT-17, F-VLT-28)"],
        ["Monitor", "status, health, diagnostics, events and images to the monitoring laptop, best effort (F-VLT-38, NF-VLT-6)"],
    ]))
    a.append("\n== Instances\n")
    a.append(tbl("(18mm, 16mm, 44mm, 28mm, 1fr)", ["Node", "Camera ID", "Mounting (cube coordinates)", "Aimed at", "Network role"], INSTANCES))
    a.append(p("Cube coordinates: origin at a bottom corner of the 400 mm cube, z up, millimetres; ball at rest at (200, 200, 150), pivot of the 1000 mm pendulum at (200, 200, 1150). All three cameras see the whole cube in the 640 × 480 mode; any two camera axes are ≥ 54° apart. The node's addresses and its camera ID are entries of the installation configuration on its card."))
    a.append("\n== Modules\n")
    a.append(p("One module = one file = one class = one responsibility (NF-VLT-14). Owner of every module below: " + OWNER + "."))
    a.append(tbl("(40mm, 26mm, 1fr)", ["Module", "Class", "Responsibility"], MODULES))
    a.append(p("Used from the shared package (owner: control team, except TracePin: laser team): " + "; ".join(USED) + "."))
    a.append("\n== Transactions\n")
    a.append(tbl("(36mm, 50mm, 1fr)", ["Transaction / activity", "Class, deadline", "Part of the camera node"], [
        ["T1 tracking", "firm, p99 ≤ 45 ms from the physical change of the ball's motion", "stages 1–3: input, detection, transmission of the Observation"],
        ["T3 unsafe-condition shutdown", "hard, 100 ms from the physical event", "stages 1–3: the frame that shows the spot outside the cube, the ball lost by two cameras or a foreign spot"],
        ["T6 effect supervision", "hard, 600 ms from the physical misaim", "stage 1: the first frame showing the aiming error > 50 mm; later frames inside the 500 ms window"],
        ["T8 kill switch", "firm, 100 ms", "none"],
        ["Fault reaction *camera data loss*", "hard, 100 ms", "origin on the camera node (last valid Observation, sync loss)"],
        ["Fault reaction *no measurable spot*", "hard, 600 ms", "the camera node delivers the spot measurements whose absence is detected"],
        ["Mode activities", "camera reintegration, arming check (1 s), galvo scan (60 s per attempt)", "calibration, spot measurements"],
    ]))
    a.append("\n== Requirements served\n")
    a.append(p("Owned by the camera node: " + ", ".join(REQS_OWN) + ". Shared with other nodes (the camera node delivers its part): " + ", ".join(REQS_SHARED) + ". The full texts are in the appendix."))
    a.append(tbl("(18mm, 1fr)", ["ID", "Camera node's part"], [[k, v] for k, v in SHARE.items()]))

    # 2 timing ----------------------------------------------------------------
    a.append("\n= Timing budget\n")
    a.append(p("Budgets from the transaction tables approved at Gate 2 (unchanged by the compact setup, ADR-VLT-026). **WCET** = worst-case execution time measured on the target as high-water mark (NF-VLT-33); **worst case** = the stage's whole contribution including waiting, transport and physical delay. The camera node owns T1, T3 and T6 stages 1–3 (input, camera action, transmission); the remaining stages run on the control node and the galvo node."))
    a.append("== Summary per transaction\n")
    a.append(small(tbl("(36mm, 34mm, 36mm, 1fr)", ["Transaction / activity", "Camera-node stage", "Budget", "What the node must do to stay inside"], BUDGET_ROWS)))
    a.append("\n== Periodic actions (NF-VLT-33)\n")
    a.append(tbl("(42mm, 18mm, 22mm, 30mm, 1fr)", ["Action", "Period min", "Period max", "WCET", "Where it runs"], PERIODIC))
    a.append(p("Global time: precision π ≤ 1 ms between any two nodes, so every node stays within π/2 = 0.5 ms of the reference; granularity g = 2 ms; events on different nodes are ordered only when their timestamps differ by more than 2g = 4 ms. The camera timestamps must map to the shared clock with ≤ 0.5 ms error, so π plus the mapping error stays below g."))
    a.append("\n== Stage tables (copied from the architecture)\n")
    a.append(stage_tables(text))

    # 3 interfaces ------------------------------------------------------------
    a.append("\n= Interfaces\n")
    a.append("== Messages and signals\n")
    a.append(small(tbl("(26mm, 28mm, 1fr, 40mm)", ["Name", "Direction", "Content", "Rate / transport"], SIGNALS)))
    a.append(p("The camera node receives **no** loop message from any node: no Target, no GalvoStatus, no command. Every message between nodes is one UTF-8 JSON object per UDP datagram with `type` and `schema_version` (1); int64 values are decimal strings; images are base64 strings. Observations and CameraCalibrations are state messages: never retransmitted and never queued behind newer data (NF-VLT-27). A change of a message needs the review of all three node teams."))
    a.append("\n== Common fields\n")
    env = table_rows(text.split("`Observation` and `Target` both carry:", 1)[1].split("\n\n**")[0])
    a.append(tbl("(32mm, 18mm, 1fr)", ["Field", "Type", "Meaning"], env))
    a.append("\n== Observation (camera node → control node)\n")
    a.append(tbl("(40mm, 30mm, 1fr)", ["Field", "Type", "Range / meaning"],
                 m3.message_fields(text, "Observation") + m3.EXTRA_FIELDS["Observation"]))
    a.append(m3.example_block(text, "Observation"))
    a.append("\n== CameraCalibration (camera node → control node)\n")
    a.append(p("State message every 500 ms: `type`, `schema_version`, `profile_id`, `camera_id`, `session_id`, `setup_revision`, `calibration_id`; intrinsic matrix K (9 values), distortion (k1, k2, p1, p2, k3), rotation (9), translation (3, mm), reprojection residual (px), marker count and IDs. `calibration_id` = SHA-256 of the calibration plus camera, session and image mode, so a camera restart does not change the peers' `setup_revision`. The control node uses this camera's Observations only after it has validated the matching calibration; Observations with an unknown calibration are discarded (F-VLT-44)."))
    a.append(m3.example_block(text, "CameraCalibration"))
    a.append("\n== MonitorMessage (camera node → monitoring laptop)\n")
    a.append(tbl("(38mm, 26mm, 1fr)", ["Field", "Type", "Range / meaning"], m3.message_fields(text, "MonitorMessage")))
    a.append(m3.monitor_block(text, ["camera", "every node"]))
    a.append(p("Besides these kinds the node sends the **mirror stream**: every Observation and CameraCalibration a second time, as the same bytes, to the laptop. Nothing is acknowledged; the node never checks whether the laptop is there and behaves identically without it (NF-VLT-7)."))
    a.append("\n== Sensors, actuators and hardware\n")
    a.append(tbl("(30mm, 1fr)", ["Item", "Description"], HARDWARE))

    # 4 platform --------------------------------------------------------------
    a.append("\n= Hardware, software platform and toolchain\n")
    a.append(tbl("(30mm, 1fr)", ["Item", "Choice"], PLATFORM))
    a.append("\n== How the code gets onto the node\n")
    a.append("\n".join("- " + md(clean(x)) for x in DEPLOY) + "\n")

    # 5 tests -----------------------------------------------------------------
    a.append("\n= Node test specification\n")
    a.append(p("Every test names the requirement it checks, its expected result and how time is measured. **Logic tests** (CN-L) run on any PC without camera, Pi or network, with the simulators of the next chapter, as pytest cases in the hardware-free suite (NF-VLT-22). **I/O tests** (CN-I) run on one real camera node with the real camera, with its peers simulated. **Timing tests** (CN-T) run on the target under the load hypothesis: profile frame rate, monitoring at maximum, pose check running, 10-min runs unless stated. Node acceptance: build increment S2 (camera node on hardware) for CN-L and most CN-I/CN-T, S4 for calibration (CN-I3, CN-I4, CN-T8). The end-to-end chains are accepted jointly with the other nodes later and are not part of this node test."))
    a.append(p("Time measurement used below: *SimClock* = simulated time, exact; *RtLoop* = `CLOCK_MONOTONIC_RAW` read before and after each loop callback, high-water mark and histogram; *node timestamps* = `t_exposure_ns`, `t_readout_ns`, `t_detected_ns`, `t_sent_ns` on the shared clock; *logic analyzer* = Saleae Logic 8 at ≥ 10 MS/s on the node's trace pin, independent of the node clocks (NF-VLT-29); *EventLog* = local monotonic and shared time of each logged event."))
    hdr = ["ID", "Test (setup → stimulus)", "Requirement", "Expected result", "Time measured by"]
    cols = "(11mm, 1.3fr, 20mm, 1.5fr, 1fr)"
    a.append("== Logic tests (hardware-free)\n")
    a.append(small(tbl(cols, hdr, LOGIC_TESTS)))
    a.append("\n== I/O tests (sensor, clock, network)\n")
    a.append(small(tbl(cols, hdr, IO_TESTS)))
    a.append("\n== Timing tests on the target\n")
    a.append(small(tbl(cols, hdr, TIMING_TESTS)))
    a.append("\n== Coverage\n")
    covered = {}
    for row in LOGIC_TESTS + IO_TESTS + TIMING_TESTS:
        for rid in re.findall(r"(?:NF|F)-VLT-\d+", row[2]):
            covered.setdefault(rid, []).append(row[0])
    special = {"NF-VLT-22": "all CN-L tests (the hardware-free suite)", "NF-VLT-13": "setup-script check on a fresh card; all CN-L tests automated",
               "NF-VLT-14": "inspection of the source tree", "NF-VLT-15": "inspection of the hardware list",
               "F-VLT-11": "joint test with the control node (camera status absent / ball not seen)",
               "NF-VLT-23": "joint fault campaign with the other nodes", "NF-VLT-35": "CN-L1; joint error budget with the other nodes",
               "NF-VLT-1": "CN-L4; the 80 % hit rate is accepted jointly with the other nodes",
               "NF-VLT-31": "all CN-I and CN-T tests run with simulated peers"}
    rows = [[rid, special.get(rid) or ", ".join(covered.get(rid, []))] for rid in REQS_OWN + REQS_SHARED]
    a.append(p("Every requirement the camera node serves, with the node tests that check it. Parts that need the other nodes are accepted jointly later and are named as such."))
    a.append(small(tbl("(22mm, 1fr)", ["Requirement", "Node tests"], rows)))

    # 6 stubs -----------------------------------------------------------------
    a.append("\n= Stubs and simulators\n")
    a.append(p("The node main receives the real driver or its simulator in its constructor; production code never imports a simulator. With the simulators below the camera node runs completely without camera, Pi, network or other nodes (logic tests), and on the target without the control node, the galvo node and the laptop (I/O and timing tests)."))
    a.append(small(tbl("(36mm, 28mm, 1fr, 22mm)", ["Stub / simulator", "Replaces", "What it does", "Used in"], STUBS)))
    a.append(p("The camera team also delivers **CameraNodeSim** to the other teams: it replaces a whole camera node at the network boundary (Observation and CameraCalibration from the same Scenario, message-level faults), so the control node can be tested without cameras. It never drives a laser (NF-VLT-31)."))

    # 7 risks -----------------------------------------------------------------
    a.append("\n= Open points and risks\n")
    a.append(small(tbl("(20mm, 1.4fr, 1fr, 26mm)", ["ID", "Open point / risk", "How it is closed", "Owner (role)"], RISKS)))

    # appendix ----------------------------------------------------------------
    a.append("\n= Appendix: requirement texts\n")
    a.append(p(f"Copied unchanged from the requirements approved at Gate 1, amended at Gate 2 and on {ADR026_DATE}: the compact setup (ADR-VLT-026) gave NF-VLT-1 (40 mm ball, release 100 … 150 mm, ≤ 500 mm/s, ≤ 1500 mm/s²) and NF-VLT-35 (budget against the 20 mm ball radius) new texts and NF-VLT-18 a new reason."))
    a.append("== Owned by the camera node\n")
    for rid in REQS_OWN:
        a.append(req_block(reqs[rid]))
    a.append("\n== Shared with other nodes\n")
    for rid in REQS_SHARED:
        a.append(req_block(reqs[rid]))
    return "".join(a)


def typst_exe() -> str:
    exe = shutil.which("typst")
    if exe:
        return exe
    alt = pathlib.Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "WinGet" / "Links" / "typst.exe"
    return str(alt) if alt.exists() else "typst"


def main() -> int:
    text = CONCEPT.read_text(encoding="utf-8").replace("rev 34, proposed", "proposed")
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    stem = f"DRS_{MILESTONE}_{TEAM.replace(' ', '_')}_CameraNode"
    typ, pdf = OUT_DIR / f"{stem}.typ", OUT_DIR / f"{stem}.pdf"
    typ.write_text(build(text), encoding="utf-8")
    res = subprocess.run([typst_exe(), "compile", "--ignore-system-fonts",
                          "--creation-timestamp", "1796256000", str(typ), str(pdf)])
    if res.returncode == 0:
        typ.unlink()
        print(pdf)
    return res.returncode


if __name__ == "__main__":
    sys.exit(main())
