#!/usr/bin/env python3
"""Generate the M4 node report of the control node (DRS_M4_<team>_ControlNode.pdf).

M4 asks for one self-contained report per node, written by the sub-team that owns it.
This generator produces the report of the control node (owner: control team). The binding
detail is copied from the approved M3 architecture in ../VLT/20-concept.md: requirement
texts with reason and acceptance, message fields and JSON examples, the control node's
MonitorMessage payloads, the stages of the transaction tables, the fault reactions and the
mode activities. The control team's own M4 content (what the node must do per stage, the
periodic actions, platform, deployment, node test specification, stubs and open points)
is written in this file and uses only values the concept fixes; values the control team
selects for M4 are marked as "M4 selection".

The PDF is printed by a local headless Chrome/Chromium from generated HTML. Python 3
standard library only; no network access, no package installation.

Usage (from the repository root):
    python3 planning/build/reports/build_m4_control.py [--team <Moodle team name>]
                                                       [--browser <chrome>] [--html-only]
"""

import argparse
import html
import json
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True  # no __pycache__ next to the generators
HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import build_m2_report as m2  # noqa: E402  (concept parsing helpers only)
import build_m3_report as m3  # noqa: E402

TEAM_DEFAULT = m2.TEAM            # team name as on the M2/M3 reports
MILESTONE = "M4"
REPORT_DATE = "2 December 2026"
NODE = "ControlNode"
OWNER = "control team"
CONCEPT = m3.CONCEPT
OUT_DIR = HERE / "output" / "pdf"
HTML_DIR = HERE / "tmp" / "m4-control"

# --------------------------------------------------------------------------- text helpers

INLINE = re.compile(r"\*\*(.+?)\*\*|`([^`]+)`|(?<![\w*])\*([^*\s][^*]*?)\*(?![\w*])")


def e(s: str) -> str:
    return html.escape(s, quote=False)


def md(s: str) -> str:
    """Inline markdown of the concept (bold, code, italic) → HTML."""
    out, pos = [], 0
    for m in INLINE.finditer(s):
        out.append(e(s[pos:m.start()]))
        if m.group(1) is not None:
            out.append("<b>" + md(m.group(1)) + "</b>")
        elif m.group(2) is not None:
            out.append("<code>" + e(m.group(2)) + "</code>")
        else:
            out.append("<i>" + e(m.group(3)) + "</i>")
        pos = m.end()
    out.append(e(s[pos:]))
    return "".join(out)


def cc(s: str) -> str:
    """Concept text made self-contained (no section or revision references), as HTML."""
    s = m2.clean(m3.clean(s))
    s = re.sub(r"\s*\(rev \d+(?:, [^)]*)?\)", "", s)
    s = s.replace("(proposed)", "").replace(", proposed)", ")")
    s = re.sub(r"\(open: OQ-\d+\)", "", s)
    return md(s.strip())


def table(header, rows, cls="", widths=None, raw=False) -> str:
    """HTML table. Cells are markdown text unless raw=True (cells already HTML)."""
    cg = ""
    if widths:
        cg = "<colgroup>" + "".join(f'<col style="width:{w}%">' for w in widths) + "</colgroup>"
    th = "".join(f"<th>{md(h)}</th>" for h in header)
    body = []
    for r in rows:
        tds = "".join(f"<td>{c if raw else md(c)}</td>" for c in r)
        body.append(f"<tr>{tds}</tr>")
    return f'<table class="{cls}">{cg}<thead><tr>{th}</tr></thead><tbody>{"".join(body)}</tbody></table>\n'


def p(s: str) -> str:
    return f"<p>{md(s)}</p>\n"


def refs(ids) -> str:
    return '<span class="refs">[' + ", ".join(ids) + "]</span>"


# --------------------------------------------------------------------------- concept extraction

def concept_text() -> str:
    return CONCEPT.read_text(encoding="utf-8")


def all_reqs(text: str) -> dict:
    out = {}
    for prefix, head in (("F", "## 3. Functional Requirements"), ("NF", "## 5. Non-Functional Requirements")):
        for r in m2.requirements(m2.section(text, head), prefix):
            out[r["id"]] = r
    return out


def tx_tables(text: str) -> dict:
    """The stage tables of T1, T3, T6, T8 and the fault-reaction / mode-activity tables."""
    sec = m2.section(text, "### 11.2 Transactions, fault reactions and mode activities")
    out = {}
    for head, body in m3.sub_tables(sec):
        key = head.split(" ")[0] if head.startswith("T") else head
        out[key] = (head, m3.table_rows(body), body)
    return out


def payload_rows(text: str, kind: str, who: str):
    block = text.split(f"**Payload `{kind}` — {who}**", 1)[1]
    return m3.table_rows(block.split("\n\n**")[0].split("\n\n####")[0])


def example(text: str, name: str, note_contains: str = "") -> str:
    for note, js in m3.message_examples(text, name):
        if note_contains in note:
            return js
    raise KeyError(f"no example {name} {note_contains}")


def envelope_rows(text: str):
    block = text.split("`Observation` and `Target` both carry:", 1)[1]
    return m3.table_rows(block.split("\n\n", 2)[1])


# --------------------------------------------------------------------------- requirements of this node

# How the control node serves each requirement. "own": a control-node module is the main
# implementer; "share": the control node delivers one part (named here), peers the rest.
REQS = {
    "F-VLT-3": ("own", "ValidityGate + Triangulator: 3D ball centre at one instant from ≥ 2 cameras, motion-compensated; fusion step on the 10 ms grid of the shared clock"),
    "F-VLT-4": ("own", "Predictor (constant acceleration, no pendulum model) predicts to t_place = slot + 5 ms"),
    "F-VLT-5": ("share", "TargetBuilder supplies t_place, t_valid_until, velocity and acceleration; the galvo node places the spot"),
    "F-VLT-6": ("own", "EffectSupervisor: spot in 3D, aiming error = distance ball centre ↔ beam line; unmeasurable, never 0"),
    "F-VLT-7": ("own", "RunScorer + EffectSupervisor: rest position, release, end, hit rule, hit rate, run result"),
    "F-VLT-8": ("share", "ModeMachine + TargetBuilder request the laser only when armed with a valid ball state; ground state laser off"),
    "F-VLT-10": ("share", "a Target is sent every 10 ms in every mode, so the galvo node's 100 ms timeout means 'control silent'"),
    "F-VLT-11": ("own", "ValidityGate camera status, degraded mode and 1 s ball-loss grace in ModeMachine"),
    "F-VLT-13": ("own", "GalvoCalibration: scan points, model fit, attempts counted in ModeMachine"),
    "F-VLT-16": ("own", "EffectSupervisor: spot in a frame exposed after laser-off + switch-off delay + one frame period → alarm, latched safe state"),
    "F-VLT-17": ("share", "receiver side of a camera restart: new session adopted, frames used only after the new calibration is validated"),
    "F-VLT-18": ("share", "PTP grandmaster; reports its clock values (offset 0) in health and status"),
    "F-VLT-20": ("share", "unsynced observations are excluded; galvo sync state checked from GalvoStatus"),
    "F-VLT-21": ("share", "ModeMachine: safety faults, latch, arm_epoch; the galvo node blocks epochs"),
    "F-VLT-22": ("own", "ValidityGate limits (age 25 ms, skew 20 ms, sync age 100 ms, future 2 ms) and the target expiry rule"),
    "F-VLT-23": ("share", "receiver of Observation, CameraCalibration, GalvoStatus; sender of Target (MessageCodec, SequenceTracker, StateLink)"),
    "F-VLT-24": ("share", "checks configuration and setup identity at start; rejects messages with another setup_revision"),
    "F-VLT-25": ("share", "consumes GalvoStatus: actual laser state, new galvo session, missing status > 100 ms → safety fault"),
    "F-VLT-26": ("own", "EffectSupervisor: spot > 20 mm outside the cube (T3) and aiming error > 50 mm for 500 ms (T6)"),
    "F-VLT-27": ("own", "Triangulator: reprojection vote excludes one inconsistent camera"),
    "F-VLT-28": ("share", "control node starts in its ground state: START, laser off, unarmed, no history"),
    "F-VLT-29": ("share", "every mode change and safety event logged locally with shared and monotonic time (EventLog)"),
    "F-VLT-30": ("share", "ModeMachine: kill_switch_pressed in GalvoStatus → SAFE, re-arming only after release and a new check"),
    "F-VLT-31": ("own", "GalvoCalibration: arming check with 3 points, ≤ 1 s"),
    "F-VLT-32": ("own", "SessionRecorder writes the loop's inputs and decisions; Replay re-runs them"),
    "F-VLT-33": ("share", "reads the dry-run configuration and reports it in status; the galvo node executes it"),
    "F-VLT-34": ("share", "pushes mode, camera status, aiming error, hit rate, galvo state (status kind)"),
    "F-VLT-35": ("own", "ModeMachine arming rule"),
    "F-VLT-37": ("share", "pushes health values of the control node (NodeHealth)"),
    "F-VLT-38": ("share", "pushes slot records (ball state, prediction, spot) that the monitor draws into the camera images"),
    "F-VLT-39": ("own", "ChainStats: per-stage and end-to-end delay statistics; stage stamps in slot records"),
    "F-VLT-40": ("share", "diagnostics summary every 1 s and events at once, so a late laptop shows the state"),
    "F-VLT-41": ("own", "ModeMachine is the only owner of the operating mode"),
    "F-VLT-42": ("own", "EffectSupervisor optical-effect watchdog, 500 ms on the local monotonic clock"),
    "F-VLT-44": ("share", "receiver side of the camera handoff: calibration validated before frames count"),
    "NF-VLT-1": ("share", "RunScorer evaluates runs in the operating envelope; the whole loop meets the hit rate"),
    "NF-VLT-5": ("share", "runs ptp4l as the grandmaster of the shared clock"),
    "NF-VLT-6": ("share", "monitoring and logging in separate processes, put_nowait, drop on full"),
    "NF-VLT-7": ("share", "the control node never waits for the laptop and receives nothing from it"),
    "NF-VLT-8": ("share", "control-node share of the monitoring traffic stays within the rate limits"),
    "NF-VLT-10": ("share", "the loop process has no command interface; administration only by key-only SSH"),
    "NF-VLT-13": ("share", "control node set up by script; node tests automated"),
    "NF-VLT-14": ("share", "control code in its own folder control/"),
    "NF-VLT-15": ("share", "Raspberry Pi 3 Model B+ on the demo switch"),
    "NF-VLT-18": ("share", "T1 stages 4–5: reception 11 ms, control action 1 ms"),
    "NF-VLT-19": ("share", "CPU ≤ 75 %, RAM ≤ 50 % on the control node"),
    "NF-VLT-20": ("share", "the grandmaster keeps sync with monitoring at maximum"),
    "NF-VLT-21": ("share", "replay tests of the control logic run on the reference data set"),
    "NF-VLT-22": ("own", "pure per-slot core, SimClock and Replay: control logic testable without hardware"),
    "NF-VLT-23": ("share", "fault-containment region 'control node'; tolerates k = 1 camera fault"),
    "NF-VLT-24": ("share", "grandmaster of π ≤ 1 ms; local timeouts on the monotonic clock"),
    "NF-VLT-26": ("share", "control stages of T1, T3, T6, T8 and the detecting fault reactions"),
    "NF-VLT-27": ("share", "state messages: newest valid per sender, no queue, bounded receive buffer"),
    "NF-VLT-28": ("share", "static address, minimal image, no time service besides PTP"),
    "NF-VLT-29": ("share", "control trace pin: slot start, Target sent, full second"),
    "NF-VLT-31": ("share", "runs against CameraNodeSim and GalvoNodeSim; delivers ControlNodeSim"),
    "NF-VLT-33": ("share", "fusion step period 10 ms, WCET 1 ms as high-water mark; helper actions specified"),
    "NF-VLT-34": ("share", "control rows of the reaction matrix (camera data loss, no measurable spot, galvo status, effect alarms)"),
    "NF-VLT-35": ("share", "perception (triangulation) and prediction/timing shares of the error budget"),
}

# --------------------------------------------------------------------------- hand-written content (control team)

MODULES = [
    ["ValidityGate", "`control/validity_gate.py`", "latest Observation and CameraCalibration per camera; age, skew, sync, setup and calibration checks; camera status", "F-VLT-11, F-VLT-20, F-VLT-22, F-VLT-24, F-VLT-44"],
    ["Triangulator", "`control/triangulator.py`", "motion-compensated least-squares ray intersection at t_fuse; reprojection vote; outside the cube → no ball state", "F-VLT-3, F-VLT-27"],
    ["Predictor", "`control/predictor.py`", "9-state constant-acceleration Kalman filter; prediction to t_place; reset after 1 s gap or new arming", "F-VLT-4"],
    ["TargetBuilder", "`control/target_builder.py`", "one Target per slot: t_place, t_source, expiry, laser request, purpose, arm_epoch; idle target when the laser is not allowed", "F-VLT-5, F-VLT-8, F-VLT-22"],
    ["EffectSupervisor", "`control/effect_supervisor.py`", "spot in 3D, aiming error, hit, outside-cube and spot-while-off alarms, aiming-error persistence, optical-effect watchdog", "F-VLT-6, F-VLT-7, F-VLT-16, F-VLT-26, F-VLT-42"],
    ["RunScorer", "`control/run_scorer.py`", "rest position, release, run end, hit/miss/gap accounting, run result", "F-VLT-7, NF-VLT-1"],
    ["ModeMachine", "`control/mode_machine.py`", "the only owner of mode, arming rule, safety faults, latch, ball-loss grace, scan attempts and arm_epoch", "F-VLT-8, F-VLT-11, F-VLT-13, F-VLT-21, F-VLT-25, F-VLT-28, F-VLT-30, F-VLT-35, F-VLT-41"],
    ["GalvoCalibration", "`control/galvo_calibration.py`", "galvo scan (grid, dwell, model fit ≤ 3 mm residual) and arming check (3 points)", "F-VLT-13, F-VLT-31, F-VLT-42"],
    ["SessionRecorder", "`control/session_recorder.py`", "bounded, image-free recording of every input and decision (writer process)", "F-VLT-32"],
    ["ChainStats", "`control/chain_stats.py`", "per-stage and end-to-end delays: min, max, mean, jitter, p50/p95/p99 over 1 s, run, session", "F-VLT-39, NF-VLT-18"],
    ["ControlNode", "`control/control_node.py`", "node main, PTP grandmaster host; ground state; one RtLoop with a 10 ms fusion step; wiring of the modules", "F-VLT-3, F-VLT-28, F-VLT-33, NF-VLT-10"],
]

COMMON = [
    ["MessageCodec, SequenceTracker, StateLink", "JSON wire format and field checks; session adoption and uint32 wrap order; UDP state channel with drain-latest", "F-VLT-23, NF-VLT-27"],
    ["ClockStatus", "shared clock (CLOCK_REALTIME disciplined by ptp4l) and local CLOCK_MONOTONIC_RAW; ptp4l poll every 20 ms in a helper process", "F-VLT-18, F-VLT-20, NF-VLT-24"],
    ["Config, SetupIdentity", "TOML configuration with ranges and cross-field rules; setup_revision (SHA-256) and calibration binding", "F-VLT-24, F-VLT-33"],
    ["CubeGeometry", "cube volume, clamp, outside distance, point–line distance", "F-VLT-6, F-VLT-26"],
    ["EventLog, MonitorLink, NodeHealth", "non-blocking local log; best-effort push to the laptop incl. mirror stream; CPU/RAM/clock/loop values", "F-VLT-29, F-VLT-37, F-VLT-40, NF-VLT-6"],
    ["RtLoop", "periodic loop on the shared clock: SCHED_FIFO, core pinning, GC only in the slack, WCET high-water marks", "NF-VLT-33"],
    ["CameraModel (camera team), GalvoModel and TracePin (laser team)", "used by the control node for rays and reprojection, beam line and scan fit, and trace pulses", "F-VLT-3, F-VLT-6, F-VLT-13, NF-VLT-29"],
]

# what the control node must do in each of its stages: (transaction, stage number) → text
MUST = {
    ("T1", "4"): "Wake on the 10 ms grid of the shared clock (phase 0) with ≤ 1 ms lateness; drain every pending datagram at the step start and keep only the newest valid Observation per camera; a burst beyond the socket buffer (≤ 2 periods of traffic) is dropped by the kernel, never processed late.",
    ("T1", "5"): "Gate → triangulate → predict → supervise → mode → build and send the Target within 1 ms (high-water mark over a 10-min run). The Target is sent before the non-blocking bookkeeping (RunScorer, ChainStats, recorder, monitor). An overrun skips the step and is counted; a target whose t_place is past its validity is not sent.",
    ("T3", "4"): "As T1 stage 4: the evidence (spot outside the cube, < 2 cameras with the ball, spot while off) is evaluated in the first fusion step after it arrives.",
    ("T3", "5"): "Detect the condition in that step, decide alarm / laser off / SAFE (latched where F-VLT-16/21/26 say so), and send the laser-off Target in the same step, within 1 ms. No qualification time.",
    ("T6", "2"): "Compute the aiming error in every step; start the 500 ms persistence at the exposure time of the first frame with error > 50 mm; end the episode only on a measured error ≤ 50 mm; an unmeasurable error hands over to the F-VLT-42 watchdog.",
    ("T6", "3"): "Evaluate the expiry in every step and decide at the first fusion step after it (≤ 11 ms); a good measurement still in flight does not cancel the decision.",
    ("T6", "4"): "Alarm, latched safe state and a laser-off Target in the same step, within 1 ms.",
    ("T8", "4"): "Drain the GalvoStatus with kill_switch_pressed in the next fusion step (≤ 11 ms after arrival).",
    ("T8", "5"): "Enter SAFE (disarmed), log and push the event at once; every following Target has laser_on = false; re-arming only after release and a new arming check. Within 1 ms.",
}

FAULT_ROWS = ["camera data loss: camera absent", "camera data loss: sync loss on a camera",
              "no measurable spot", "local galvo fault: galvo restart", "sync status stops (ptp4l dead)"]
FAULT_MUST = {
    "camera data loss: camera absent": "ValidityGate marks a camera absent at the first step where its newest valid observation is older than 25 ms; with < 2 usable cameras the same step sends a laser-off Target.",
    "camera data loss: sync loss on a camera": "observations with `synced` = false or a sync status older than 100 ms are excluded in the step that receives them.",
    "no measurable spot": "EffectSupervisor watchdog: 500 ms on the local monotonic clock from the first laser-on placement or the exposure of the last good measurement; expiry is sticky until the laser is off.",
    "local galvo fault: galvo restart": "a GalvoStatus with a new galvo session, or no GalvoStatus for 100 ms, is a safety fault: SAFE in the next step (≤ 50 + 11 ms).",
    "sync status stops (ptp4l dead)": "on the control node itself: ClockStatus age > 100 ms → the grandmaster reports `synced` = false in health and status; the peers lose sync and react as in F-VLT-20/22.",
}

PERIODIC = [
    ["fusion step (ControlNode.step in RtLoop)", "10 ms grid, phase 0; period 9–11 ms (≤ 1 ms wake-up lateness)", "1 ms", "core 3, SCHED_FIFO; GC disabled, gc.collect(0) only in the slack", "F-VLT-3, NF-VLT-18, NF-VLT-33"],
    ["ptp4l poll (ClockStatus helper)", "20 ms", "≤ 2 ms (M4 selection)", "helper process, cores 0–2, normal priority; result in shared memory", "F-VLT-20, NF-VLT-24"],
    ["ptp4l grandmaster: Sync / Follow_Up", "250 ms (logSyncInterval −2, M4 selection)", "kernel / ptp4l", "cores 0–2", "NF-VLT-5, NF-VLT-20"],
    ["NodeHealth sample", "1 s", "≤ 20 ms (M4 selection)", "outside the loop process", "F-VLT-37, NF-VLT-19"],
    ["MonitorLink sender (status ≤ 20 Hz, slot 100/s, mirror of each Target, health and diagnostics 1 s)", "event driven from the bounded queue", "non-blocking; drops counted", "sender process, cores 0–1", "NF-VLT-6, NF-VLT-8"],
    ["EventLog / SessionRecorder writers", "event driven", "non-blocking for the loop", "writer processes, cores 0–1", "F-VLT-29, F-VLT-32"],
]

CONFIG = [
    ["`fusion_period_ms`", "10", "fusion step period"], ["`placement_lead_ms`", "5", "t_place after the fusion step"],
    ["`observation_max_age_ms`", "25", "usable observation age at the step"], ["`exposure_skew_max_ms`", "20", "skew to the newest usable exposure"],
    ["`prediction_horizon_max_ms`", "45", "oldest source to target use"], ["`sync_status_max_age_ms`", "100", "age of the ptp4l status"],
    ["`clock_sync_limit_ms`", "0.5", "offset bound per node (π/2)"], ["`plausibility_px`", "10", "reprojection vote"],
    ["`ball_loss_grace_ms`", "1000", "< 2 cameras see the ball: laser off, then SAFE"], ["`spot_outside_cube_mm`", "20", "T3 condition"],
    ["`laser_switch_off_delay_ms`", "8 (estimate)", "F-VLT-16 action-delay window"], ["`galvo_fit_max_residual_mm`", "3", "scan accepted"],
    ["`galvo_scan_max_attempts`", "2", "1–5"], ["`safety_fault_latch_count` / `_window_s`", "3 / 60", "latch rule"],
    ["`run_start_amplitude_mm` / `run_end_amplitude_mm`", "100 / 50", "run detection"], ["`ball_radius_mm`", "25", "measured ball"],
    ["`cube_size_mm`", "800 × 800 × 800", "cube volume"], ["`record_session`, `dry_run`, `monitor_host`, `log_max_mb`", "test: on / none / laptop / 50", "recording, dry run, monitoring, log bound"],
]

# --------------------------------------------------------------------------- node test specification

# (id, title, requirements, where, procedure / stimulus, expected result, how time is measured)
TESTS_L = [
    ("CTL-L-01", "Observation usable rules", ["F-VLT-22", "F-VLT-20", "F-VLT-24", "F-VLT-44"], "PC",
     "ValidityGate with SimClock; one Observation per case at the boundaries: age 25.0 / 25.001 ms, future 2.0 / 2.001 ms, skew 20.0 / 20.001 ms, `synced` false, sync status 100 / 101 ms old, foreign `setup_revision`, unknown `calibration_id`.",
     "Usable exactly up to and including each limit, excluded beyond it; every exclusion names its reason.",
     "Timestamps set by the test on SimClock; no wall clock."),
    ("CTL-L-02", "Camera status classification", ["F-VLT-11"], "PC",
     "Four cameras' worth of cases: no valid observation within 25 ms, unsynced, present without ball, present with ball.",
     "Status absent / unsynced / present_no_ball / present_ball as specified; reported per camera ID.", "SimClock."),
    ("CTL-L-03", "Receiver contract tests", ["F-VLT-23", "F-VLT-17", "NF-VLT-27"], "PC",
     "Feed Observation, CameraCalibration and GalvoStatus decoders with invalid JSON, unknown `schema_version`, missing fields, datagram > 1400 bytes, NaN/±Inf, duplicate, older, wrapped and half-range sequence numbers, a new session; then 10⁶ invalid datagrams.",
     "Never an exception in the loop; each rejected with its reason and counted; only newer messages used; a new session is adopted but never re-arms; memory constant (±1 MB) over the 10⁶ datagrams.",
     "Not timed (functional)."),
    ("CTL-L-04", "Static triangulation accuracy", ["F-VLT-3", "NF-VLT-35", "NF-VLT-21"], "PC",
     "Replay the resting positions of the reference data set with all 3 cameras and with each 2-camera pair.",
     "Computed centre within 10 mm of the hand-measured position for every resting position and every combination.", "Not timed."),
    ("CTL-L-05", "Motion compensation", ["F-VLT-3", "NF-VLT-35"], "PC",
     "Scenario swing (release 300 mm, ≤ 1000 mm/s) seen by three CameraNodeSim streams with free-running exposures 0–20 ms apart.",
     "Fused position error p99 ≤ 10 mm against the scenario truth (perception share); the same run without compensation exceeds it (control check).",
     "Exposure times from the Scenario on SimClock."),
    ("CTL-L-06", "Plausibility vote and cube check", ["F-VLT-27", "F-VLT-3"], "PC",
     "One camera's ball offset by 30 px while the other two agree; separately, a fix outside the cube volume.",
     "The offset camera is excluded for that update and named; a fix outside the cube gives no ball state.", "Not timed."),
    ("CTL-L-07", "Prediction error at the 45 ms horizon", ["F-VLT-4", "NF-VLT-35"], "PC",
     "Replay the recorded reference swings and synthetic straight-line and circular motion in the operating envelope; predict every update to t + 45 ms; repeat with a constant-velocity model.",
     "Constant-acceleration prediction error p99 ≤ 8 mm in every data set (finding A-1); reset after a 1 s gap and on new arming; the constant-velocity model is reported for comparison.",
     "Horizon set on SimClock; prediction error against the recorded position at t_place."),
    ("CTL-L-08", "Target construction", ["F-VLT-5", "F-VLT-8", "F-VLT-22", "F-VLT-10"], "PC",
     "TargetBuilder over all modes and purposes, with and without ball state, at slot times on the grid.",
     "t_place = slot + 5 ms; t_source = oldest exposure used; t_valid_until = min(t_place + 10 ms + 2 ms, t_source + 45 ms), exclusive; laser_on only in TRACKING with a valid ball state, SCAN, CHECK; a Target (idle when needed) in every slot; a target past its validity at t_place is not sent and counted as a miss.",
     "Times compared as integers on SimClock (ns)."),
    ("CTL-L-09", "Aiming error", ["F-VLT-6"], "PC",
     "Reference data set frames with spot on and off the ball; one case with the spot seen by one camera only off the ball.",
     "Aiming error within 5 mm of the reference geometry; unmeasurable (never 0) when the spot can't be placed in 3D.", "Not timed."),
    ("CTL-L-10", "Hit rule", ["F-VLT-7"], "PC",
     "Observations at 0, 0.5 and 1.5 frame periods from the update; spot inside / outside the ball disc.",
     "Only the closest observation within one frame period counts; a hit if the spot lies in the disc in ≥ 1 camera.", "SimClock."),
    ("CTL-L-11", "Spot outside the cube (T3 logic)", ["F-VLT-26", "F-VLT-21"], "PC",
     "Spot 19 mm and 21 mm outside the cube while armed.",
     "19 mm: no alarm. 21 mm: alarm, latched SAFE and a laser-off Target in the same step.", "Step count on SimClock."),
    ("CTL-L-12", "Aiming-error persistence (T6 logic)", ["F-VLT-26"], "PC",
     "Aiming error > 50 mm for 499 ms and for 500 ms from the first exposure; a good measurement in between; a good measurement arriving after expiry.",
     "499 ms: no alarm; 500 ms: alarm at the first step after expiry; a measured error ≤ 50 mm ends the episode; an in-flight good measurement does not cancel the decision.",
     "Exposure times on SimClock."),
    ("CTL-L-13", "Optical-effect watchdog", ["F-VLT-42", "F-VLT-13", "F-VLT-31"], "PC",
     "Laser on, no measurable spot from the first placement; separately after the last valid measurement; during scan and check.",
     "Expiry after 500 ms on the monotonic clock, sticky until the laser is off; tracking: alarm, latched SAFE; scan/check: the attempt fails.",
     "SimClock monotonic time; a shared-clock step does not shift the expiry."),
    ("CTL-L-14", "Spot while laser off", ["F-VLT-16"], "PC",
     "GalvoStatus with t_laser_change; frames exposed inside and after laser-off + 8 ms + one frame period; 20 regular switch-offs.",
     "Inside the window: no alarm (all 20); after it: alarm, latched SAFE.", "SimClock."),
    ("CTL-L-15", "Mode machine transitions", ["F-VLT-41", "F-VLT-8", "F-VLT-28"], "PC",
     "Every edge of the state machine with its guard; then 10⁵ random fact sequences.",
     "Only the specified transitions occur; start in START; laser allowed only in ARMING_CHECK (CHECK), CALIBRATING_GALVO (SCAN) and TRACKING with a ball state (TRACK); SAFE is left only via READY.",
     "Not timed."),
    ("CTL-L-16", "Arming rule", ["F-VLT-35", "F-VLT-31"], "PC",
     "Kill released, no active or latched fault, setup valid, ≥ 2 cameras see the ball for 1.9 s / 2.0 s.",
     "ARMING_CHECK only after 2 s with all conditions; arm_epoch + 1 when the check passes, unchanged otherwise.", "SimClock."),
    ("CTL-L-17", "Degraded mode and ball-loss grace", ["F-VLT-11"], "PC",
     "One camera absent; ball seen by < 2 cameras for 0.5 s and for 2 s; two cameras absent.",
     "One absent: degraded, no re-arming. 0.5 s: laser off, tracking resumes without re-arming. 2 s: SAFE, re-arming needed. Two absent: SAFE.",
     "SimClock."),
    ("CTL-L-18", "Safety latch, galvo status and kill switch", ["F-VLT-21", "F-VLT-25", "F-VLT-30"], "PC",
     "3 safety faults within 60 s; GalvoStatus with a new galvo session; GalvoStatus with kill_switch_pressed, then released.",
     "Third fault latches; the latch clears only after kill press and release; new galvo session → SAFE and a new arming check; kill pressed → SAFE, re-arming only after release and a new check.",
     "SimClock."),
    ("CTL-L-19", "Galvo scan", ["F-VLT-13", "NF-VLT-32"], "PC",
     "GalvoCalibration with simulated spot measurements from a known GalvoModel plus 1 mm noise; then all points hidden; kill switch mid-scan.",
     "Model fitted with residual ≤ 3 mm and accepted, simulated attempt ≤ 60 s; hidden: attempt fails, after 2 failed attempts no further scan and a diagnostic; kill: aborted, previous calibration kept.",
     "Simulated time on SimClock."),
    ("CTL-L-20", "Arming check", ["F-VLT-31"], "PC",
     "3 check points with a correct model, with a 6 mm offset model, with one point hidden by the ball.",
     "Correct: passes ≤ 1 s, each point ≤ 250 ms, within 5 mm. Offset: refused and the scan starts. Hidden: point replaced or check fails, no arming.",
     "SimClock."),
    ("CTL-L-21", "Run scoring", ["F-VLT-7", "NF-VLT-1"], "PC",
     "Recorded reference run incl. holding before release and injected gaps; holding at 150 mm for 5 s; carrying outward at 200 mm/s; rest position 50 mm off.",
     "Start and end within one swing period of the annotation; hit rate = hand count ± 1 %; gap time = injected gaps; no run in the holding and carrying cases; no run and a diagnostic for the wrong rest position.",
     "Recorded exposure times."),
    ("CTL-L-22", "Configuration and setup identity", ["F-VLT-24", "F-VLT-33", "F-VLT-28"], "PC",
     "Configuration files with a value out of range, a broken cross-field rule (age + lead > horizon), a corrupt galvo calibration, a peer with another setup_revision; dry-run values.",
     "ConfigError / SetupError names key and rule; node stays in its ground state with laser off; foreign setup refused with a diagnostic; dry-run configuration reported in status.",
     "Not timed."),
    ("CTL-L-23", "Chain statistics", ["F-VLT-39", "NF-VLT-18"], "PC",
     "Synthetic stage stamps with known delays, incl. one outlier.",
     "Per-stage and end-to-end min, max, mean, jitter, p50/p95/p99 equal the reference computation; windows 1 s, run, session.",
     "Stamps set by the test."),
    ("CTL-L-24", "Deterministic replay", ["NF-VLT-22", "F-VLT-32", "NF-VLT-21"], "PC",
     "Run Replay twice on the same reference data with the same fault schedule (loss, delay, reordering, camera restart, sync loss); then replay a SessionRecorder recording of a live run.",
     "Identical validity decisions, transitions, targets and run results in both runs; the recording replays to the recorded decisions.",
     "SimClock."),
    ("CTL-L-25", "Event logging", ["F-VLT-29", "F-VLT-40"], "PC",
     "Drive every mode change and safety event; fill the log to `log_max_mb`; fill the log queue.",
     "Every event written with shared and monotonic time and reason; at the bound only mode and safety events are written; a full queue drops and counts, the loop never blocks.",
     "Shared and monotonic stamps on SimClock."),
]

TESTS_I = [
    ("CTL-I-01", "Observation and calibration input", ["F-VLT-23", "NF-VLT-27", "NF-VLT-31", "F-VLT-44"], "Pi + sims",
     "Control node on its Pi; three CameraNodeSim at 120 fps (each sending CameraCalibration every 500 ms) on the demo switch; then bursts of 100 datagrams.",
     "Frames count only after the matching calibration is validated; per step the newest valid Observation per camera is used; burst beyond the receive buffer dropped by the kernel, counters in health; no backlog.",
     "Slot records: t_rx_ns vs t_slot_ns."),
    ("CTL-I-02", "Target output", ["F-VLT-10", "F-VLT-5", "F-VLT-23"], "Pi + sims",
     "GalvoNodeSim records all Targets for 10 min while the control node passes START → READY → ARMING_CHECK → TRACKING → SAFE.",
     "One schema-valid Target per slot in every mode (≤ 1400 bytes), no gap > 10 ms + 1 ms, purpose and laser_on as the mode allows.",
     "GalvoNodeSim receive stamps; gaps between consecutive Targets."),
    ("CTL-I-03", "GalvoStatus input", ["F-VLT-25", "F-VLT-30", "F-VLT-21"], "Pi + sims",
     "GalvoNodeSim faults: silent status, restart (new session), kill switch pressed and released.",
     "Silent > 100 ms or new session → SAFE and a new arming check needed; kill → SAFE, no re-arming before release and a new check.",
     "Event log against the GalvoNodeSim fault log (shared clock)."),
    ("CTL-I-04", "PTP grandmaster", ["NF-VLT-5", "NF-VLT-20", "NF-VLT-24", "F-VLT-18"], "system",
     "ptp4l as grandmaster on the control node, the four other Pis as slaves, monitoring traffic at maximum, 10 min.",
     "Every slave offset ≤ 0.5 ms; spread of the full-second trace marks of all nodes ≤ 1 ms in every second; control reports offset 0 and synced.",
     "Logic analyzer: full-second pulses of all trace pins (independent of the node clocks); ptp4l offsets in health."),
    ("CTL-I-05", "Own clock status", ["F-VLT-18", "F-VLT-20"], "Pi + sims",
     "Stop ptp4l on the control node for 1 s.",
     "Status age > 100 ms → `synced` false reported in health and status; event `sync_lost`, then `sync_regained` after restart.",
     "Event log timestamps (monotonic)."),
    ("CTL-I-06", "Monitoring output and observe-only", ["NF-VLT-6", "NF-VLT-7", "NF-VLT-8", "F-VLT-34", "F-VLT-37", "F-VLT-38", "F-VLT-40"], "Pi + sims",
     "MonitorServer receives for 10 min; then the laptop is unplugged, stalled (SIGSTOP) and connected late.",
     "Kinds status (≤ 20 Hz), health and diagnostics (1 s), event (at once), slot (100/s), run_result and the Target mirror arrive with every specified field; late connect shows the state within 2 s; with the laptop absent or stalled the loop never blocks and nothing is received from the laptop.",
     "Monitor arrival rate per kind; loop timing compared in CTL-T-12."),
    ("CTL-I-07", "No command interface", ["NF-VLT-10", "NF-VLT-28"], "Pi + sims",
     "List listening sockets (`ss -lntup`); send random and well-formed but foreign-sender datagrams to every open UDP port.",
     "TCP: only sshd (key only). UDP: only the state channels and PTP. No datagram changes mode, arming or configuration; foreign senders rejected and counted.",
     "Not timed."),
    ("CTL-I-08", "Trace pin", ["NF-VLT-29"], "system",
     "Logic analyzer on the control trace pin, 10 min.",
     "≈ 10 µs pulse at every slot start and every Target send, 1 ms pulse at every full second of the shared clock; pulse times agree with the slot records within π.",
     "Logic analyzer at ≥ 10 MS/s, aligned by the full-second marks."),
    ("CTL-I-09", "Local storage bounds", ["F-VLT-29", "F-VLT-32"], "Pi + sims",
     "Session recording and event log on for a 30-min run; then the SD-card partition almost full.",
     "Files stay within their bounds; a full disk drops and counts entries; the loop timing is unchanged.",
     "RtLoop high-water mark before / after."),
    ("CTL-I-10", "Ground state and restart", ["F-VLT-28", "F-VLT-8"], "Pi + sims",
     "Start the nodes in every order; restart the control node while tracking.",
     "Control starts in START with a new session and idle Targets (laser off); after a restart the galvo side blocks the new session's first epoch, the laser comes on only after a new arming check.",
     "GalvoNodeSim record of laser_on per Target."),
    ("CTL-I-11", "Camera reintegration", ["F-VLT-17", "F-VLT-44", "F-VLT-11"], "Pi + sims",
     "Restart one CameraNodeSim (new session, new calibration) during tracking.",
     "Degraded while it is away; its frames count again after the new calibration is validated; mode back to normal without restarting another node.",
     "Event log."),
]

TESTS_T = [
    ("CTL-T-01", "Fusion step WCET", ["NF-VLT-33", "NF-VLT-18"], "target",
     "10-min run on the control Pi: three cameras at 120 fps, monitoring at maximum, session recording on; one run in TRACKING, one with galvo scan and arming check.",
     "Step execution time high-water mark ≤ 1 ms; overruns = 0.",
     "RtLoop: CLOCK_MONOTONIC_RAW before and after each step (high-water mark and histogram); cross-checked on the logic analyzer from the slot-start pulse to the Target-send pulse."),
    ("CTL-T-02", "Slot grid and period", ["F-VLT-3", "NF-VLT-33"], "target",
     "Same 10-min run.",
     "Step start ≤ 1 ms after its grid point every time; measured period between 9 and 11 ms.",
     "t_start_ns − t_slot_ns from the slot records; independently: slot-start pulses against the full-second marks on the analyzer."),
    ("CTL-T-03", "Reception wait (T1 stage 4)", ["NF-VLT-18", "NF-VLT-26"], "target",
     "Same 10-min run, real camera nodes or CameraNodeSim on Pis.",
     "Observation arrival → use in a step ≤ 11 ms (max).",
     "t_rx_ns → t_start_ns in the slot records (shared clock); analyzer: camera send pulse → control slot-start pulse."),
    ("CTL-T-04", "Control share of T1", ["NF-VLT-18"], "target",
     "Same run.",
     "Camera send → Target sent ≤ 1 + 11 + 1 = 13 ms (p99 and max), so the control node keeps its stages of the 41 ms chain.",
     "Logic analyzer: camera trace pulse at send → control trace pulse at Target send."),
    ("CTL-T-05", "T3 control share", ["F-VLT-26", "F-VLT-11", "NF-VLT-26"], "target",
     "CameraNodeSim inject (10× each): spot 30 mm outside the cube; ball not seen by two cameras.",
     "Arrival of the first evidencing Observation → laser-off Target sent ≤ 12 ms; together with the budgeted camera and galvo stages the chain stays ≤ 46.5 ms of 100 ms.",
     "Slot record t_rx_ns → Target t_created_ns; analyzer: control Target-send pulse; end to end on the real system in S8."),
    ("CTL-T-06", "T6 decision time", ["F-VLT-26", "NF-VLT-26"], "target",
     "CameraNodeSim scenario with aiming error 60 mm from a known exposure, 10×.",
     "Laser-off Target ≤ 500 + 11 + 1 = 512 ms after that exposure.",
     "Exposure time (scenario) → Target t_created_ns; analyzer: Target-send pulse vs full-second marks."),
    ("CTL-T-07", "Optical-effect watchdog time", ["F-VLT-42"], "target",
     "Spot made unmeasurable while the laser is on, 10× in tracking, 3× in scan and check.",
     "Laser-off Target ≤ 512 ms after the last good measurement's exposure; scan/check attempt fails.",
     "Event `effect_watchdog_expired` details (origin, expiry, laser-off request) checked against the slot records."),
    ("CTL-T-08", "T8 control share", ["F-VLT-30", "NF-VLT-26"], "target",
     "GalvoNodeSim (then the real galvo node in S3) reports kill_switch_pressed, 10×.",
     "GalvoStatus arrival → SAFE event and first laser-off Target ≤ 12 ms; with the real galvo node: press → SAFE in the log ≤ 100 ms (chain budget 14.5 ms).",
     "Shared-clock stamps of the GalvoStatus receive and the SAFE event; analyzer: kill-switch edge → control Target-send pulse."),
    ("CTL-T-09", "Camera data loss detection", ["F-VLT-11", "F-VLT-22"], "target",
     "Stop one CameraNodeSim, then a second one, 10× each.",
     "First camera excluded ≤ 25 + 11 ms after its last valid exposure, no laser interruption; second: laser-off Target ≤ 37 ms after the last valid exposure.",
     "Exposure time of the last valid Observation → slot record of the exclusion / Target t_created_ns."),
    ("CTL-T-10", "Galvo status loss", ["F-VLT-25"], "target",
     "GalvoNodeSim stops sending GalvoStatus while tracking, 10×.",
     "SAFE ≤ 100 + 11 ms after the last GalvoStatus.",
     "Last GalvoStatus receive stamp → SAFE event (monotonic and shared clock)."),
    ("CTL-T-11", "Mode activities", ["F-VLT-31", "F-VLT-13"], "target",
     "Arming check and galvo scan with GalvoNodeSim and the camera simulators (spot from the Scenario), then on the real setup (S4).",
     "Arming check ≤ 1 s (budget 760 ms); scan attempt ≤ 60 s (budget ≈ 21 s).",
     "Events `mode_change` / `scan_started` / result in the log (shared clock)."),
    ("CTL-T-12", "Probe effect of monitoring", ["NF-VLT-6", "NF-VLT-7", "NF-VLT-20"], "target",
     "Repeat CTL-T-01 with the laptop absent, present, and stalled.",
     "Step high-water mark and p99 differ by less than the measurement noise (≤ 0.1 ms); PTP offsets stay ≤ 0.5 ms.",
     "RtLoop histograms of the three runs; ptp4l offsets."),
    ("CTL-T-13", "Overrun handling", ["NF-VLT-18", "NF-VLT-33"], "target",
     "Test profile: a fault schedule makes three steps take 3 ms (FaultInjector busy hook).",
     "Each overrun counted, next step starts on the next grid point, no queued step, no Target sent after its validity.",
     "RtLoop overrun counter, slot records, GalvoNodeSim receive stamps."),
    ("CTL-T-14", "Resource use", ["NF-VLT-19"], "target",
     "10-min run at maximum load (as CTL-T-01).",
     "Average CPU ≤ 75 %, RAM ≤ 50 % of 1 GB.",
     "NodeHealth every 1 s, logged."),
]

STUBS = [
    ["CameraNodeSim ×3 with Scenario", "the three camera nodes", "Observation per simulated frame and CameraCalibration every 500 ms over UDP, from a scenario or a recording; faults: late, missing, malformed, duplicate, reordered, session restart, clock offset, sync loss", "camera team (S1)", "CTL-L-05, CTL-I-01, CTL-I-11, CTL-T-03 … 09"],
    ["GalvoNodeSim", "the galvo node", "receives Targets through the galvo node's own target-acceptance and laser logic, records them, answers GalvoStatus on each applied target and ≥ every 50 ms; never drives a laser; faults: restart, silent status, kill switch pressed", "laser team (S1)", "CTL-I-02, CTL-I-03, CTL-I-10, CTL-T-08, CTL-T-10, CTL-T-13"],
    ["SimClock", "ptp4l and the clocks", "settable shared and monotonic time, offset, sync loss, status age, clock steps (monotonic never steps)", "control team (S1)", "all CTL-L tests"],
    ["In-memory StateLink pair with fault wrapper", "UDP and the network", "loopback or in-process channel; drop, delay, duplicate, reorder, corrupt", "control team (S1)", "CTL-L-03, CTL-L-24"],
    ["Replay", "the whole environment of the step", "runs ControlNode.step offline on the reference data set or a session recording with SimClock and a fault schedule; compares decisions", "control team (S1)", "CTL-L-04, -07, -21, -24"],
    ["Reference data set", "real camera images and hand measurements", "annotated frames, resting positions, swings, laser on/off and no-ball cases", "camera team (S4)", "CTL-L-04, -07, -09, -21"],
    ["TracePin recording fake (M4 selection)", "the GPIO of the trace pin", "same interface as TracePin; records pulse times instead of driving a pin on a PC", "laser team owns TracePin; fake by the control team", "CTL-L tests on the PC"],
    ["FaultInjector (test profile only)", "rare faults", "local fault schedule: SIGSTOP/SIGCONT, netem, clock step, PTP stop, busy step; logs each injection", "first node team to finish its slice", "CTL-I-05, CTL-T-13"],
]

RISKS = [
    ["CTL-R01", "The 1 ms WCET of the fusion step (Python, NumPy small-matrix calls, 9-state Kalman filter, up to 3 rays) is not yet measured on a Pi 3. An overrun skips a step and costs a target.", "CTL-T-01 on the target in S1; levers: preallocated arrays, no per-step object creation, ChainStats and recording strictly after the send, then a change request (1 ms from the 4 ms T1 slack).", "control team"],
    ["CTL-R02", "Finding A-1: the prediction error p99 ≤ 8 mm at the 45 ms horizon rests on an assumed velocity noise of 50 mm/s.", "CTL-L-07 in S1 by replay; real detection noise from the camera team in S2.", "control team (with camera team for the noise)"],
    ["CTL-R03", "Finding A-4: the machine-readable schemas of Target and GalvoStatus are not yet updated with the envelope fields, purpose, t_created_ns and sync state.", "Update before S1; contract tests CTL-L-03 against them.", "control team"],
    ["CTL-R04", "The MonitorMessage kinds and payloads are proposed; the review of all three teams is pending.", "Review before S7; this report uses the proposed fields.", "control team (owner of the monitor)"],
    ["CTL-R05", "Software-timestamped PTP over the USB-attached Ethernet of the Pi 3 may exceed 0.5 ms offset under maximum monitoring load (NF-VLT-20).", "CTL-I-04 in S2; lever: lower monitoring rates, shorter sync interval.", "control team"],
    ["CTL-R06", "The owner of `deploy/` (node image and setup scripts) is not yet named; the procedure in this report is the control team's part only.", "The control team brings the decision on the owner to the team before S8; until then it keeps the control-node part.", "control team"],
    ["CTL-R07", "Finding A-3: `laser_switch_off_delay_ms` = 8 ms is an estimate from datasheets. It sets the F-VLT-16 window used by the control node.", "Value supplied by the laser team; CTL-L-14 runs with the delivered value.", "laser team (value), control team (use)"],
    ["CTL-R08", "The control node is a single point of failure (redundant control node deferred). A crash ends tracking: laser off by the galvo node's target timeout ≤ 110 ms; restart and re-arming needed.", "Accepted residual; CTL-I-10 shows the safe restart.", "control team"],
    ["CTL-R09", "Upstream risk R-1/A-5: if the camera mode delivers < 80 fps, the 19 ms input stage and the 25 ms observation-age limit no longer fit.", "Camera bench check in S2; a failure is a change request that also changes the ValidityGate limits.", "camera team (control team affected)"],
    ["CTL-R10", "GPIO of the control trace pin and its wiring to the analyzer are not fixed.", "Fix with the laser team before S2 (wiring profile A, channel 2).", "control team (with laser team)"],
    ["CTL-R11", "SD-card write stalls can fill the log and recording queues.", "Bounded queues drop and count; CTL-I-09 shows the loop is not affected.", "control team"],
]


# --------------------------------------------------------------------------- referenced IDs

def ids_in(text: str, prefix: str) -> set:
    """IDs like F-VLT-22, F-VLT-22/23 or ADR-VLT-005/018 in plain text, expanded."""
    out = set()
    for m in re.finditer(r"(?<![\w-])(" + prefix + r")-VLT-(\d+)((?:/\d+)*)", text):
        for n in [m.group(2)] + [x for x in m.group(3).split("/") if x]:
            out.add(f"{m.group(1)}-VLT-{int(n)}" if prefix != "ADR" else f"ADR-VLT-{int(n):03d}")
    return out


def plain_text(html_text: str) -> str:
    return html.unescape(re.sub(r"<[^>]+>", " ", html_text))


def req_key(rid: str):
    return (rid.startswith("NF"), int(rid.split("-")[-1]))


def referenced_reqs(html_text: str, reqs: dict) -> list:
    """Every requirement the report cites, closed over the requirement texts it copies."""
    text = plain_text(html_text)
    todo = ids_in(text, "F") | ids_in(text, "NF")
    done = set()
    while todo:
        rid = todo.pop()
        if rid in done:
            continue
        if rid not in reqs:
            raise SystemExit(f"report cites {rid}, which is not in the concept")
        done.add(rid)
        r = reqs[rid]
        cited = " ".join((r["text"], r["reason"], r["acc"]))
        todo |= (ids_in(cited, "F") | ids_in(cited, "NF")) - done
    return sorted(done, key=req_key)


FINDINGS = {
    "A-1": "target expiry vs. fusion period: expiry = min(t_place + fusion period + g, oldest source + 45 ms); the prediction error at the 45 ms horizon must be shown ≤ 8 mm in S1 (accepted at Gate 2)",
    "A-2": "galvo-hang watchdog backstop has no reserve; the fast path meets the 1 s deadline (accepted)",
    "A-3": "laser switch-off delay: key `laser_switch_off_delay_ms`, 8 ms estimated from datasheets, no optical measurement (accepted as estimate)",
    "A-4": "message fields missing in the machine-readable schemas (Observation stage stamps, Target and GalvoStatus envelope, purpose, t_created_ns, sync state); to be added before S1 (accepted)",
    "A-5": "camera mode: field of view vs. ≥ 80 fps not confirmed; bench check in S2 (tracked open item, same as R-1)",
    "A-6": "Python timing of detection and galvo output not yet measured; bench checks in S2/S3 (tracked open item, same as R-2)",
    "A-7": "diagnostics after a late laptop connect: periodic diagnostics summary every 1 s (fixed)",
    "A-8": "overlay timing: overlay matched to the image by exposure time (fixed)",
}
RISKS_M3 = {
    "R-1": "M3 risk: the given camera may not reach ≥ 80 fps with the needed field of view, so T1 input may exceed its budget (owner: camera team)",
    "R-2": "M3 risk: Python timing of the galvo output stream and of camera detection (owner: laser team)",
}
OQS = {
    "OQ-1": "camera hardware — resolved: Raspberry Pi Camera Module v2.1 on Raspberry Pi 3 Model B+",
    "OQ-3": "cube size and clamp envelope — resolved: 800 × 800 × 800 mm cube",
    "OQ-4": "facts of the galvo set (wiring, usable angle, angle per volt, step response) — resolved: measured on the bench by the laser team",
    "OQ-6": "laser safety — resolved by NF-VLT-2",
    "OQ-7": "ball and background colour — resolved: matte white ball, matte grey floor and walls",
    "OQ-8": "redundant control node — resolved: deferred",
    "OQ-11": "re-arming after faults — resolved by ADR-VLT-007",
    "OQ-12": "numeric validity limits (age, skew, horizon, sync age, fusion period, g) — resolved: the limits of section 2.7",
    "OQ-13": "calibration procedure and conventions — resolved by ADR-VLT-012",
    "OQ-14": "combined error budget — resolved: perception 10 mm, prediction and timing 8 mm, galvo 5 mm, reserve 2 mm (p99)",
}


def abbreviations(body: str) -> str:
    """Explain every slice, finding, risk, open-question and decision ID the report uses."""
    text = plain_text(body)
    concept = concept_text()
    rows = [["CTL-L-nn, CTL-I-nn, CTL-T-nn", "node tests of this report: logic, I/O, timing on the target (section 5)"],
            ["CTL-Rnn", "open points and risks of this node (section 7)"]]
    slices = {r[0]: r for r in m3.table_rows(m2.section(concept, "### Vertical slices"))}
    for sid in sorted(set(re.findall(r"\bS[1-8]\b", text))):
        r = slices[sid]
        rows.append([sid, f"implementation step (vertical slice) “{r[1]}”" + (f", built after {r[3]}" if r[3] != "—" else "")])
    for fid in sorted(set(re.findall(r"\bA-\d\b", text)), key=lambda x: int(x[2:])):
        rows.append([fid, "finding of the M3 consistency review: " + FINDINGS[fid]])
    for rid in sorted(set(re.findall(r"\bR-\d\b", text))):
        rows.append([rid, RISKS_M3[rid]])
    for oq in sorted(set(re.findall(r"\bOQ-\d+\b", text)), key=lambda x: int(x[3:])):
        if oq not in OQS:
            raise SystemExit(f"no explanation for {oq}")
        rows.append([oq, "open question of the requirements phase: " + OQS[oq]])
    titles = {}
    for fpath in sorted((HERE.parent / "decisions").glob("ADR-VLT-*.md")):
        ident, _, name = fpath.read_text(encoding="utf-8").splitlines()[0].lstrip("# ").partition(" — ")
        titles[ident.strip()] = name.strip()
    for adr in sorted(ids_in(text, "ADR")):
        note = {"ADR-VLT-008": " (the T1 bound was changed to p99 ≤ 45 ms from the physical change in the transaction review, NF-VLT-18)"}.get(adr, "")
        rows.append([adr, "architecture decision: " + titles[adr] + note])
    return ("<h2>IDs and abbreviations</h2>" + p("Every ID used in this report besides the requirement IDs (requirement texts in Appendix A).")
            + table(["ID", "Meaning"], rows, cls="small", widths=[22, 78]))


# --------------------------------------------------------------------------- document

CSS = r"""
@page { size: A4; margin: 20mm 16mm 18mm 16mm;
  @top-left { content: "__TEAM__ | ControlNode"; font: 8pt 'Noto Sans', 'DejaVu Sans', sans-serif; color: #555; }
  @top-right { content: "M4 | Node design and tests"; font: 8pt 'Noto Sans', 'DejaVu Sans', sans-serif; color: #555; }
  @bottom-left { content: "Owner: control team | __DATE__"; font: 8pt 'Noto Sans', 'DejaVu Sans', sans-serif; color: #555; }
  @bottom-right { content: "Page " counter(page) " / " counter(pages); font: 8pt 'Noto Sans', 'DejaVu Sans', sans-serif; color: #555; }
}
@page :first { @top-left { content: none; } @top-right { content: none; } }
html { font-family: 'Noto Sans', 'DejaVu Sans', sans-serif; font-size: 9.4pt; line-height: 1.38; color: #111; }
h1 { font-size: 15pt; margin: 0 0 6pt; color: #0b3a66; break-after: avoid; }
h2 { font-size: 12pt; margin: 14pt 0 5pt; color: #0b3a66; break-after: avoid; }
h3 { font-size: 10pt; margin: 10pt 0 4pt; break-after: avoid; }
p { margin: 0 0 6pt; text-align: left; }
.chapter { break-before: page; }
table { border-collapse: collapse; width: 100%; margin: 3pt 0 9pt; font-size: 7.6pt; line-height: 1.3; }
thead { display: table-header-group; }
tr { break-inside: avoid; }
th { background: #e6eef6; text-align: left; font-weight: 600; }
th, td { border: 0.5pt solid #9aa9b8; padding: 2.2pt 3.5pt; vertical-align: top; overflow-wrap: anywhere; }
table.small { font-size: 7pt; }
td b { color: #0b3a66; }
tr.mine td { background: #fff7dd; }
code { font-family: 'DejaVu Sans Mono', monospace; font-size: 0.92em; }
pre { font-family: 'DejaVu Sans Mono', monospace; font-size: 6.9pt; background: #f4f6f8; border: 0.5pt solid #ccd;
      padding: 4pt 6pt; white-space: pre-wrap; overflow-wrap: anywhere; break-inside: avoid; margin: 2pt 0 8pt; }
.refs { color: #335; font-size: 0.9em; }
.note { border-left: 2.5pt solid #0b3a66; padding: 2pt 7pt; background: #f3f7fb; margin: 4pt 0 8pt; }
.title { height: 245mm; display: flex; flex-direction: column; }
.title .course { letter-spacing: 2pt; font-size: 10pt; color: #0b3a66; margin-top: 18mm; }
.title h1 { font-size: 26pt; margin: 14mm 0 2mm; }
.title .sub { font-size: 13pt; color: #333; margin-bottom: 14mm; }
.title table { font-size: 10.5pt; width: 70%; }
.title td { border: none; border-bottom: 0.5pt solid #ccd; padding: 4pt 2pt; }
.title .foot { margin-top: auto; font-size: 8.5pt; color: #444; }
.tc { font-size: 9pt; }
.tc li { margin: 1pt 0; }
.test { border: 0.6pt solid #9aa9b8; margin: 0 0 6pt; break-inside: avoid; font-size: 7.8pt; }
.test .hd { background: #e6eef6; padding: 2pt 5pt; font-weight: 600; }
.test .bd { display: grid; grid-template-columns: 24mm 1fr; }
.test .bd div { padding: 1.6pt 5pt; border-top: 0.4pt solid #d6dde5; }
.test .k { color: #334; font-weight: 600; }
"""


def other_node(s: str) -> str:
    """Other nodes are named only by node name: drop their module names from a stage cell."""
    if ":" in s:
        return s.split(":", 1)[0]
    for mod, node in (("LaserGuard", "galvo node"), ("DAC → driver → mirrors", "galvo node: DAC → driver → mirrors")):
        s = s.replace(mod, node)
    return s


def chain_table(name: str, rows: list, end_row: list) -> str:
    out = []
    for r in rows:
        if not r[0].strip():
            continue
        mine = "control node" in r[2]
        cells = [r[0], r[1], r[2] if mine else other_node(r[2]), r[4], r[5], r[6]]
        tds = "".join(f"<td>{cc(c)}</td>" for c in cells)
        out.append(f'<tr class="{"mine" if mine else ""}">{tds}</tr>')
    end = f'<tr><td></td><td colspan="4"><b>end to end</b></td><td>{cc(end_row[6])}</td></tr>'
    head = "".join(f"<th>{h}</th>" for h in ["#", "Stage", "Node / element", "Period", "WCET", "Worst case"])
    cg = "".join(f'<col style="width:{w}%">' for w in (4, 12, 38, 13, 11, 22))
    return f'<table><colgroup>{cg}</colgroup><thead><tr>{head}</tr></thead><tbody>{"".join(out)}{end}</tbody></table>\n'


def test_block(t) -> str:
    tid, title, reqs, where, proc, exp, timing = t
    where_txt = {"PC": "development PC, no hardware (unittest + SimClock)",
                 "Pi + sims": "control node Pi on the demo switch; peers replaced by node simulators",
                 "system": "control node Pi with the other Pis on the demo switch, logic analyzer",
                 "target": "control node Pi (target) under the load hypothesis; peers simulated unless stated"}[where]
    rows = [("Checks", ", ".join(reqs)), ("Setup", where_txt), ("Procedure", proc), ("Expected", exp), ("Time measured", timing)]
    body = "".join(f'<div class="k">{k}</div><div>{md(v)}</div>' for k, v in rows)
    return f'<div class="test"><div class="hd">{tid} — {md(title)}</div><div class="bd">{body}</div></div>\n'


def build(team: str) -> tuple[str, dict]:
    text = concept_text()
    reqs = all_reqs(text)
    missing = [r for r in REQS if r not in reqs]
    if missing:
        raise SystemExit(f"requirement(s) not in the concept: {missing}")
    txs = tx_tables(text)
    tests = TESTS_L + TESTS_I + TESTS_T

    h = []
    # ---------------------------------------------------------------- title page
    h.append(f"""<section class="title">
<div class="course">DISTRIBUTED REAL-TIME SYSTEMS</div>
<h1>Control node<br>design &amp; node tests</h1>
<div class="sub">Milestone {MILESTONE} — node report of the {NODE}</div>
<table>
<tr><td>Team</td><td><b>{e(team)}</b></td></tr>
<tr><td>Milestone</td><td>{MILESTONE} — node design and node test specification</td></tr>
<tr><td>Date</td><td>{REPORT_DATE}</td></tr>
<tr><td>Node</td><td>{NODE} (one instance, host name <code>control</code>)</td></tr>
<tr><td>Owner</td><td>owner: {OWNER}</td></tr>
<tr><td>Project</td><td>Voxel Camera with Laser Tracking</td></tr>
</table>
<div class="foot"><p>This report is complete in itself: the requirement texts, budgets, message fields and limits
it relies on are copied from the approved M3 architecture (Gate 2, 19 November 2026). Other nodes are named only by
node name and message ID. Requirement IDs are F-VLT-n (functional) and NF-VLT-n (non-functional); every statement
carries the IDs it traces to. The tests are specified here; none of them is reported as passed.</p></div>
</section>
""")

    # ---------------------------------------------------------------- contents
    h.append("""<section class="chapter"><h1>Contents</h1><ol class="tc">
<li>The node and its role</li><li>Timing budget of the node</li><li>Interfaces</li>
<li>Hardware, software platform, toolchain and deployment</li><li>Node test specification</li>
<li>Stubs and simulators</li><li>Open points and risks</li>
<li>Appendix A — requirement texts</li><li>Appendix B — requirement-to-test coverage</li>
<li>Appendix C — message examples</li></ol>
""")
    h.append("__ABBREV__")
    h.append("<h2>Terms used in this report</h2>")
    terms = [
        ["shared clock", "the PTP time all nodes follow; the control node is its grandmaster; int64 ns"],
        ["fusion step / slot", "one period (10 ms) of the control node's time-triggered loop on the shared-clock grid"],
        ["Observation, CameraCalibration", "messages of each camera node (camera0, camera1, camera2) to the control node"],
        ["Target", "message of the control node to the galvo node: where and when the spot shall be, laser request, purpose, arm epoch"],
        ["GalvoStatus", "message of the galvo node to the control node: actual laser state with reason, applied target, kill switch"],
        ["MonitorMessage", "best-effort push of every node to the monitoring laptop; never acknowledged, nothing waits"],
        ["T1, T3, T6, T8", "the transactions of M3: tracking, unsafe-condition shutdown, effect supervision, kill switch"],
        ["WCET / worst case", "worst-case execution time of a computation, measured as high-water mark / worst-case contribution of a stage including waiting and transport"],
        ["M4 selection", "a value the control team selects in this report for implementation; it changes no M3 requirement or budget"],
    ]
    h.append(table(["Term", "Meaning"], terms, widths=[24, 76]))
    h.append("</section>")

    # ---------------------------------------------------------------- 1 role
    h.append('<section class="chapter"><h1>1. The node and its role</h1>')
    h.append(p("The control node is the master of the tracking loop and its only decision maker. Every 10 ms, aligned to the shared clock, it takes the newest valid Observation of each camera node, computes the 3D ball position at one instant, predicts where the ball will be when the spot is placed, supervises the measured effect of the laser (aiming error, hit, spot outside the cube, spot while off, no measurable spot), decides the operating mode and whether the laser may be on, and sends one Target to the galvo node. It is also the grandmaster of the shared clock, scores the runs and pushes its state to the monitoring laptop. It has no sensor or actuator of its own: it sees the world only through the Observations of the camera nodes and acts only through Targets to the galvo node.") + refs(["F-VLT-3", "F-VLT-4", "F-VLT-6", "F-VLT-7", "F-VLT-41", "NF-VLT-24"]))
    h.append(p("Per fusion step the modules run in this fixed order: drain links → ValidityGate → Triangulator → Predictor → EffectSupervisor → GalvoCalibration (only while scanning or checking) → ModeMachine → TargetBuilder → send Target → RunScorer, ChainStats, SessionRecorder, MonitorLink (all non-blocking). A Target is sent in every step and every mode (an idle Target with the laser off when the laser is not allowed), so the galvo node's 100 ms target timeout distinguishes \"control alive\" from \"control dead\".") + refs(["F-VLT-10", "F-VLT-28", "NF-VLT-22", "ADR-VLT-009"]))
    h.append("<h2>1.1 Owned modules on the node</h2>")
    h.append(table(["Module", "Code", "Responsibility", "Requirements"], MODULES, widths=[14, 22, 44, 20]))
    h.append(p("Shared package modules that run inside the control node process (the control team owns them unless noted):"))
    h.append(table(["Modules", "Use on the control node", "Requirements"], COMMON, widths=[26, 52, 22]))

    h.append("<h2>1.2 Operating modes</h2>")
    modes = [
        ["START", "ground state after power-up: laser off, unarmed, no history; waits for valid setup, ≥ 2 calibrated and synced cameras, galvo synced, kill switch released", "IDLE, laser off"],
        ["CALIBRATING_GALVO", "galvo scan when no valid galvo calibration exists or the arming check failed; ≤ 60 s per attempt, ≤ 2 attempts", "SCAN"],
        ["READY", "calibrated, waiting for the arming rule: kill switch released, no active or latched fault, setup valid, ≥ 2 cameras see the ball for 2 s", "IDLE, laser off"],
        ["ARMING_CHECK", "3 check points, each within 5 mm, ≤ 1 s; pass → TRACKING with arm_epoch + 1", "CHECK"],
        ["TRACKING", "normal (3 cameras) or degraded (2 cameras); laser on only with a valid ball state; < 2 cameras see the ball → laser off, ≤ 1 s grace, then SAFE", "TRACK"],
        ["SAFE", "laser off; after a safety fault, the kill switch or exhausted scan attempts; latched after an alarm or 3 faults in 60 s; latch cleared only by kill switch press and release; left only via READY", "IDLE, laser off"],
    ]
    h.append(table(["Mode", "Meaning on the control node", "Target purpose"], modes, widths=[17, 65, 18]))
    h.append(p("The galvo node keeps only the epoch block and never changes the mode. A restart of the control node starts in START with a new session; the galvo node blocks the first epoch of a new control session, so the laser comes on only after a new arming check.") + refs(["F-VLT-8", "F-VLT-21", "F-VLT-25", "F-VLT-35", "F-VLT-41"]))

    h.append("<h2>1.3 Transactions and other timed activities</h2>")
    tx_part = [
        ["T1 tracking (firm, p99 ≤ 45 ms)", "stage 4 reception (wait for the fusion step), stage 5 action (fusion, prediction, Target)", "NF-VLT-18, F-VLT-3, F-VLT-4"],
        ["T3 unsafe-condition shutdown (hard, 100 ms)", "stage 4 reception, stage 5 action (condition check, safe decision, laser-off Target)", "NF-VLT-26, F-VLT-11, F-VLT-16, F-VLT-26"],
        ["T6 effect supervision (hard, 600 ms)", "stage 2 persistence of the aiming error, stage 3 reception of the expiry, stage 4 action (alarm, latched safe, laser-off Target)", "NF-VLT-26, F-VLT-26"],
        ["T8 kill switch (firm, 100 ms)", "stage 4 reception of GalvoStatus, stage 5 action/output (SAFE, laser off in every following Target)", "NF-VLT-26, F-VLT-30"],
        ["fault reactions", "detects camera data loss (absent, sync loss), no measurable spot (F-VLT-42), galvo restart / missing GalvoStatus; target loss is detected by the galvo node when the control node is silent", "NF-VLT-34, F-VLT-11, F-VLT-22, F-VLT-25, F-VLT-42"],
        ["mode activities", "arming check (≤ 1 s), galvo scan (≤ 60 s per attempt), validation of a rejoining camera", "F-VLT-13, F-VLT-17, F-VLT-31"],
    ]
    h.append(table(["Transaction (M3 ID)", "Part of the control node", "Requirements"], tx_part, widths=[28, 50, 22]))
    h.append("<h2>1.4 Requirements served</h2>")
    h.append(p("“own” = a control-node module is the main implementer; “share” = the control node delivers the part named, the other nodes the rest. The full texts with reason and acceptance are in Appendix A; the tests that check them are in Appendix B."))
    rows = [[rid, kind, how] for rid, (kind, how) in REQS.items()]
    h.append(table(["ID", "Role", "What the control node does"], rows, cls="small", widths=[11, 7, 82]))
    h.append("</section>")

    # ---------------------------------------------------------------- 2 timing
    h.append('<section class="chapter"><h1>2. Timing budget of the node</h1>')
    h.append(p("The stage budgets below are copied from the M3 transaction tables. Each transaction is shown as a complete chain so that the control node's share can be read in context; the control node's stages are highlighted. **WCET** = worst-case execution time of the computation on the node, measured as high-water mark on the target; **worst case** = the stage's total contribution including waiting, transport and physical delays. The values are budgets, not measurements.") + refs(["NF-VLT-18", "NF-VLT-26", "NF-VLT-33"]))
    tx_names = {"T1": "T1 tracking — firm, p99 ≤ 45 ms from the physical change of the ball's motion",
                "T3": "T3 unsafe-condition shutdown — hard, 100 ms from the physical event",
                "T6": "T6 effect supervision — hard, 600 ms from the physical misaim (aiming error > 50 mm)",
                "T8": "T8 kill switch — firm, 100 ms from the press to the safe state"}
    for key in ("T1", "T3", "T6", "T8"):
        head, rows, body = txs[key]
        stages = [r for r in rows if r[0].strip()]
        end = [r for r in rows if not r[0].strip()][0]
        h.append(f"<h2>2.{['T1','T3','T6','T8'].index(key) + 1} {e(tx_names[key])}</h2>")
        h.append(chain_table(key, stages, end))
        mine = [r for r in stages if "control node" in r[2]]
        mrows = []
        for r in mine:
            mrows.append([f"{key} stage {r[0]} ({cc(r[1])})", cc(r[3]), f"period {cc(r[4])}<br>WCET {cc(r[5])}<br>worst case {cc(r[6])}",
                          md(MUST[(key, r[0])]), cc(r[7]) + "<br><i>check:</i> " + cc(r[8])])
        h.append(table(["Stage", "What happens (M3)", "Budget", "What the control node must do to stay inside it", "Error handling / check"],
                       mrows, raw=True, widths=[11, 20, 13, 36, 20]))
    h.append(p("For a spot seen while the laser is off (F-VLT-16) the laser is already off: the effect of T3 is the alarm and the latched safe state at the control node's stage 5 (≈ 36 ms). The display of the safe state after T8 is monitoring, not part of T8; it is met by the immediate event push.") + refs(["F-VLT-16", "F-VLT-30"]))

    h.append("<h2>2.5 Fault reactions with a control-node stage</h2>")
    _, frows, _ = txs["Fault reactions (not transactions)"]
    frs = []
    for r in frows:
        if r[0] in FAULT_ROWS:
            frs.append([cc(r[0]), cc(r[1]), cc(r[2]), cc(r[4]), cc(r[5]), md(FAULT_MUST[r[0]]), e(r[6])])
    h.append(table(["Fault reaction", "Origin", "Detection", "Worst case", "Deadline (class)", "Control node must", "Req."],
                   frs, raw=True, cls="small", widths=[11, 13, 13, 13, 14, 27, 9]))
    h.append(p("Target loss (F-VLT-10) is the galvo node's reaction to a silent control node: ≤ 110 ms from the last fresh valid Target. The control node's duty is to send a Target in every step, so that silence means a dead control node.") + refs(["F-VLT-10"]))
    h.append("<h2>2.6 Mode activities</h2>")
    _, mrows, _ = txs["Mode activities (not transactions)"]
    h.append(table(["Mode activity", "Start → end", "Composition", "Worst case", "Limit"], [[cc(x) for x in r] for r in mrows], raw=True, widths=[14, 20, 40, 12, 14]))

    h.append("<h2>2.7 Validity limits and global time</h2>")
    lim = m2.section(text, "#### Numeric validity limits (with T1, ADR-VLT-021)").strip()
    h.append(f"<p>{cc(lim)}</p>")
    h.append(p("Global time: precision π ≤ 1 ms between any two nodes, so every node stays within π/2 = 0.5 ms of the grandmaster (the control node); granularity g = 2 ms (> π, divides the 10 ms fusion period). Events on different nodes are ordered only when their timestamps differ by more than 2g = 4 ms. Camera exposure timestamps map to the shared clock with ≤ 0.5 ms error. Local timeouts (ball-loss grace, optical-effect watchdog, GalvoStatus silence) run on the local monotonic clock, which PTP never steps.") + refs(["NF-VLT-5", "NF-VLT-24", "F-VLT-22", "F-VLT-42"]))
    h.append("<h2>2.8 Periodic actions of the node</h2>")
    h.append(p("Every periodic action has a period, a WCET and a place; only the fusion step runs at real-time priority. Values marked “M4 selection” are chosen by the control team for implementation.") + refs(["NF-VLT-33", "NF-VLT-6", "NF-VLT-19"]))
    h.append(table(["Action", "Period", "WCET (budget)", "Process / core", "Requirements"], PERIODIC, widths=[30, 22, 14, 22, 12]))
    h.append(p("Phase sensitivity (NF-VLT-33): the newest usable Observation is at most 25 ms old at the step, plus the 5 ms placement lead gives ≤ 30 ms, inside the 45 ms prediction horizon; the target expiry min(t_place + 10 ms + g, oldest source + 45 ms) bounds the age of every RT image used by the galvo node.") + refs(["F-VLT-22", "NF-VLT-33"]))
    h.append("</section>")

    # ---------------------------------------------------------------- 3 interfaces
    h.append('<section class="chapter"><h1>3. Interfaces</h1>')
    h.append(p("Every message between the nodes is one UTF-8 JSON object in one UDP datagram, with `type` and `schema_version` = 1; int64 values (times in ns of the shared clock) are decimal strings; images are base64 strings. Loop messages are ≤ 1400 bytes, MonitorMessages ≤ 60 000 bytes. All loop messages are state messages: the newest valid copy replaces the previous one; they are never queued, retransmitted or acknowledged. Addresses are static on the isolated demo switch. Besides PTP no other traffic runs between the nodes.") + refs(["F-VLT-23", "NF-VLT-27", "NF-VLT-28"]))
    h.append("<h2>3.1 Messages and signals</h2>")
    msgs = [
        ["Observation", "in", "camera0, camera1, camera2 (UDP)", "one per captured frame: ball and spot image positions or null, exposure time, stage stamps, sync state, session, setup and calibration IDs", "80–120 /s per camera (≤ 360 /s), ≤ 1400 B"],
        ["CameraCalibration", "in", "camera0, camera1, camera2 (UDP)", "K, distortion, R, t of one camera with its calibration_id; frames count only after it is validated", "every 500 ms per camera, ≤ 1400 B"],
        ["Target", "out", "galvo node (UDP)", "where and when the spot shall be, how it moves, until when it is valid, laser request, purpose, arm epoch", "every fusion step: 100 /s, ≈ 600 B"],
        ["GalvoStatus", "in", "galvo node (UDP)", "actual laser state and reason, applied target, kill switch, laser-change time, sync state", "on each newly applied target and ≥ every 50 ms (≤ 100 /s), ≈ 400 B"],
        ["MonitorMessage", "out", "monitoring laptop (UDP, best effort)", "kinds status, health, diagnostics, event, run_result, slot; mirror copy of every Target sent", "status ≤ 20 Hz; health, diagnostics 1 s; slot and mirror 100 /s; events at once; ≤ 60 000 B"],
        ["PTP (IEEE 1588)", "out / in", "all nodes (UDP 319/320, ptp4l)", "control node is grandmaster: Announce, Sync, Follow_Up out; Delay_Req in, Delay_Resp out; software timestamping", "Sync every 250 ms (M4 selection); < 0.1 Mbit/s"],
        ["SSH (administration)", "in", "team machine (TCP 22)", "key-only login to install, start/stop, change configuration, fetch logs; never controls the running loop", "on demand, not during acceptance runs"],
        ["control trace pin", "out (GPIO)", "logic analyzer, channel 2", "≈ 10 µs pulse at slot start and at Target send; 1 ms pulse at each full second of the shared clock", "200 /s + 1 /s"],
    ]
    h.append(table(["Message / signal", "Dir.", "Peer (transport)", "Content", "Rate, size"], msgs, widths=[14, 7, 18, 39, 22]))
    h.append(p("**Sensors and actuators.** The control node has none: no camera, no DAC, no laser or kill-switch wiring. Its only electrical signal is the trace pin for the independent timing measurement. The physical effects it controls (laser on/off and the aim) are produced by the galvo node from the Target; the effects it observes come from the camera nodes as Observations. Local resources: the microSD card (configuration, marker map, camera profile, galvo calibration file; event log and session recording, both bounded).") + refs(["NF-VLT-29", "F-VLT-29", "F-VLT-32"]))
    h.append("<h2>3.2 Envelope fields of every loop message</h2>")
    h.append(table(["Field", "Type", "Range / meaning"], [[md(r[0]), md(r[1]), cc(r[2])] for r in envelope_rows(text)], raw=True, widths=[18, 12, 70]))
    h.append(p("Sequence numbers are uint32 per sender session: n is newer than last iff 0 < (n − last) mod 2³² < 2³¹; equal is a duplicate; the half range is rejected. A new `session_id` is adopted and reported, never treated as permission to re-arm.") + refs(["F-VLT-23", "F-VLT-17"]))

    h.append("<h2>3.3 Target (sent)</h2>")
    trows = [[r[0], r[1], r[2]] for r in m3.message_fields(text, "Target")]
    # the concept row still says "zero for the constant-velocity model"; the approved
    # Predictor is constant-acceleration (F-VLT-4, ADR-VLT-011), so state what is sent
    trows = [[a, b, "mm/s² at `t_place_ns` from the constant-acceleration prediction (F-VLT-4)"] if a == "`acceleration`" else [a, b, c]
             for a, b, c in trows]
    trows += [["`purpose`", "`enum`", "TRACK, SCAN (galvo scan), CHECK (arming check), IDLE (laser off, keeps the galvo timeout fed)"],
              ["`t_created_ns`", "`int64`", "shared-clock time the Target was built (stage stamp, F-VLT-39)"]]
    h.append(table(["Field", "Type", "Range / meaning"], [[a, b, m3.clean(c)] for a, b, c in trows], widths=[20, 22, 58]))
    h.append(p("Sending rules: `t_place_ns` = fusion step + 5 ms; `t_source_ns` = oldest exposure used; `t_valid_until_ns` = min(t_place + fusion period + g, t_source + 45 ms), exclusive; `laser_on` only if the mode allows it, a ball state exists and the target is valid at t_place. A target whose t_place is already past its validity is not sent and counts as a miss.") + refs(["F-VLT-5", "F-VLT-8", "F-VLT-22", "NF-VLT-18"]))
    h.append("<h2>3.4 Observation and CameraCalibration (received)</h2>")
    orows = [[r[0], r[1], r[2]] for r in m3.message_fields(text, "Observation")]
    orows += [["`profile_id`, `calibration_id`", "`string`", "acquisition profile; hash of the camera's validated calibration"],
              ["`t_ball_sample_ns`, `t_spot_sample_ns`", "`int64` or `null`", "rolling-shutter row times of ball and spot"],
              ["`exposure_us`, `analogue_gain`", "`uint32`, `float32`", "locked camera settings"],
              ["`t_readout_ns`, `t_detected_ns`, `t_sent_ns`", "`int64`", "stage stamps for the chain statistics (F-VLT-39)"]]
    h.append(table(["Field", "Type", "Range / meaning"], [[a, b, m3.clean(c)] for a, b, c in orows], widths=[30, 22, 48]))
    h.append(p("CameraCalibration carries camera, session, profile, setup and calibration IDs, K (9 values), distortion (k1, k2, p1, p2, k3), rotation R (9), translation t (3, mm), reprojection error, marker count and IDs. The control node uses a camera's frames only after the matching calibration is validated; frames with an unknown calibration are dropped.") + refs(["F-VLT-44", "F-VLT-24"]))
    gate = [
        ["schema, session, sequence", "decodes with schema version 1, newer sequence within the sender session", "F-VLT-23"],
        ["setup", "`setup_revision` equals the control node's", "F-VLT-24"],
        ["calibration", "`calibration_id` matches a validated CameraCalibration", "F-VLT-44"],
        ["sync", "`synced` true and its sync status fresh", "F-VLT-20"],
        ["age", "exposure ≤ 25 ms before the fusion step and not more than 2 ms in the future", "F-VLT-22"],
        ["skew", "exposure within 20 ms of the newest usable one", "F-VLT-22"],
    ]
    h.append(p("An Observation is **usable** in a fusion step only if all these hold:"))
    h.append(table(["Check", "Condition", "Req."], gate, widths=[20, 66, 14]))
    h.append("<h2>3.5 GalvoStatus (received)</h2>")
    grows = [[r[0], r[1], r[2]] for r in m3.message_fields(text, "GalvoStatus")]
    grows += [["`synced`, `clock_offset_ns`", "`bool`, `int64`", "the galvo node's sync state"]]
    h.append(table(["Field", "Type", "Range / meaning"], [[a, b, m3.clean(c)] for a, b, c in grows], widths=[22, 20, 58]))
    h.append(p("Use: actual laser state and `t_laser_change_ns` for the F-VLT-16 window and the F-VLT-42 watchdog; `kill_switch_pressed` → SAFE (T8); a new galvo session or no GalvoStatus for 100 ms → safety fault; `t_applied_ns` closes the chain statistics.") + refs(["F-VLT-25", "F-VLT-30", "F-VLT-16", "F-VLT-39"]))

    h.append("<h2>3.6 MonitorMessage kinds sent by the control node</h2>")
    h.append(p("Envelope: `type`, `schema_version`, `node` = control, `session_id`, `monitor_seq` (+1 per message, gaps mark the monitor's input incomplete), `t_ns`, `kind`, `payload`. Pushed through a bounded queue with put_nowait and a separate sender process with a non-blocking socket: drop and count when full, never retry, nothing is received from the laptop. The fields are the M3 proposal; the review of all three teams is pending (open point CTL-R04).") + refs(["NF-VLT-6", "NF-VLT-7", "NF-VLT-8", "F-VLT-40"]))
    for kind, who in (("status", "control node"), ("slot", "control node"), ("run_result", "control node"),
                      ("event", "every node"), ("diagnostics", "every node"), ("health", "every node")):
        h.append(f"<h3>Payload <code>{kind}</code></h3>")
        h.append(table(["Field", "Type", "Meaning"], [[r[0], r[1], m3.clean(r[2])] for r in payload_rows(text, kind, who)], widths=[24, 20, 56]))
    h.append(p("The mirror stream: every Target the node sends is sent a second time, as the same bytes, to the laptop; together with the slot record (receive stamps, discarded messages with reason, messages used) it lets the monitor check every stage of the chain.") + refs(["F-VLT-39", "NF-VLT-29"]))
    h.append("</section>")

    # ---------------------------------------------------------------- 4 platform
    h.append('<section class="chapter"><h1>4. Hardware, software platform, toolchain and deployment</h1>')
    hw = [
        ["Computer", "Raspberry Pi 3 Model B+ (BCM2837B0, 4 × Cortex-A53 at 1.4 GHz, 1 GB RAM), given hardware", "NF-VLT-15"],
        ["Network", "on-board Ethernet (USB-attached LAN chip, no hardware timestamping) on the isolated demo switch, static address; Wi-Fi and Bluetooth off", "NF-VLT-15, NF-VLT-28"],
        ["Storage", "microSD card with the node image; configuration, calibration files, bounded event log and session recording", "NF-VLT-13, F-VLT-29, F-VLT-32"],
        ["GPIO", "one output: control trace pin to channel 2 of the logic analyzer (pin assignment open, CTL-R10); no other wiring", "NF-VLT-29"],
        ["Power", "official 5 V / 2.5 A supply; no peripheral attached", "NF-VLT-15"],
    ]
    h.append("<h2>4.1 Hardware</h2>")
    h.append(table(["Item", "Control node", "Req."], hw, widths=[14, 70, 16]))
    sw = [
        ["Operating system", "minimal Raspberry Pi OS Lite image set up by the setup script: no desktop, no automatic updates, no time service other than PTP (systemd-timesyncd disabled)", "NF-VLT-13, NF-VLT-28"],
        ["Language and libraries", "Python 3 of the OS image; NumPy (OS package) for the numerics; everything else Python standard library", "ADR-VLT-023"],
        ["Clock", "linuxptp `ptp4l` as grandmaster with software timestamping (lowest priority1 of the installation); ClockStatus polls it over its management socket every 20 ms", "NF-VLT-5, NF-VLT-24"],
        ["Real-time set-up", "loop process SCHED_FIFO, pinned to core 3, automatic garbage collection disabled and run only in the slack; helpers (ptp4l poll, monitor sender, log and recording writers, health) on cores 0–2", "NF-VLT-33, NF-VLT-6"],
        ["Process start", "systemd unit `vlt-control` (M4 selection) runs the node entry point after the network and ptp4l are up; restart on exit = new session, START", "F-VLT-28"],
        ["Configuration", "one TOML file per installation, read once at start; changes take effect only at restart", "F-VLT-24, NF-VLT-10"],
    ]
    h.append("<h2>4.2 Software platform</h2>")
    h.append(table(["Item", "Control node", "Req."], sw, widths=[16, 68, 16]))
    h.append("<h3>Configuration keys used by the control node (demo values)</h3>")
    h.append(table(["Key", "Value", "Meaning"], CONFIG, cls="small", widths=[38, 20, 42]))
    tc = [
        ["Repository", "one Git repository; code under `src/` with the folders `common/`, `control/`, `sim/`, `tests/`; changes by pull request with review before merge into main", "NF-VLT-13, NF-VLT-14"],
        ["Build", "one installable Python project (`pyproject.toml`) with an entry point per node; no compiled extension", "ADR-VLT-023"],
        ["Tests", "Python standard library `unittest` and `unittest.mock`; one command runs every hardware-free test on a PC; the node tests on the Pi use the same runner with a test profile", "NF-VLT-13, NF-VLT-22"],
        ["Measurement", "RtLoop high-water marks and NodeHealth on the node; Saleae Logic 8 with the Logic 2 automation API, BenchCapture and TraceMerge on the laptop", "NF-VLT-29, NF-VLT-33"],
    ]
    h.append("<h2>4.3 Toolchain</h2>")
    h.append(table(["Item", "Control node", "Req."], tc, widths=[14, 70, 16]))
    h.append("<h2>4.4 How the code gets onto the node</h2>")
    h.append(p("The demo network has no uplink, so code is never pulled from the internet on the node. The procedure (control-team part; the shared `deploy/` scripts are not yet assigned, CTL-R06):") + refs(["NF-VLT-10", "NF-VLT-13", "NF-VLT-28"]))
    h.append("""<ol>
<li>Prepare the microSD card with the setup script: minimal OS image, static address, SSH with the team's public keys only (no password login), ptp4l as grandmaster, services of NF-VLT-28 disabled.</li>
<li>On the team machine, export the reviewed commit of main as an archive (<code>git archive</code>) and copy it to the node over SSH.</li>
<li>Install it into the node's Python environment without network access (<code>pip install --no-index</code>; NumPy comes from the OS image) and copy the installation's configuration and calibration files.</li>
<li>Restart the <code>vlt-control</code> unit. The node starts in its ground state (START, laser off) with a new session; a restart while armed is a safety fault on the galvo side and needs a new arming check.</li>
<li>Check in the health overview that <code>software_version</code> shows the deployed commit and <code>setup_revision</code> matches the other nodes; record both in the test log.</li>
</ol>""")
    h.append(p("The test profile of the image adds the FaultInjector and is never used for the demo. The loop process opens no command port; SSH is a separate administration channel and never controls the running loop.") + refs(["NF-VLT-10", "F-VLT-37", "F-VLT-24"]))
    h.append("</section>")

    # ---------------------------------------------------------------- 5 tests
    h.append('<section class="chapter"><h1>5. Node test specification</h1>')
    h.append(p(f"{len(tests)} node tests in three groups: logic (CTL-L, {len(TESTS_L)} tests, on a PC without hardware), I/O ({len(TESTS_I)} tests, on the control node Pi with its peers replaced by simulators) and timing on the target ({len(TESTS_T)} tests). Every test names the requirements it checks, the expected result and how the time is measured. The control node has no sensor or actuator, so its I/O tests cover its network interfaces, the shared clock, the trace pin and local storage. Timing tests use two independent timelines: the node's own stamps (shared clock and CLOCK_MONOTONIC_RAW) and the logic analyzer, aligned by the full-second marks of the trace pins.") + refs(["NF-VLT-13", "NF-VLT-22", "NF-VLT-29", "NF-VLT-31"]))
    h.append(p("Pass rule for timing tests: a measured maximum (or p99 where stated) plus the measurement uncertainty must fit the budget. Uncertainty: ≤ 0.1 µs for the logic analyzer, ≤ π = 1 ms between node clocks; stamps of the same node have no clock error. Each fault-injection case is repeated ≥ 10 times.") + refs(["NF-VLT-29", "NF-VLT-34"]))
    h.append("<h2>5.1 Logic tests (no hardware)</h2>")
    h.extend(test_block(t) for t in TESTS_L)
    h.append("<h2>5.2 I/O tests (network, clock, trace pin, storage)</h2>")
    h.extend(test_block(t) for t in TESTS_I)
    h.append("<h2>5.3 Timing tests on the target</h2>")
    h.extend(test_block(t) for t in TESTS_T)
    h.append("</section>")

    # ---------------------------------------------------------------- 6 stubs
    h.append('<section class="chapter"><h1>6. Stubs and simulators</h1>')
    h.append(p("The control node is tested without hardware and without the other nodes on three levels: (1) on a PC, the pure per-slot core with SimClock, in-memory links and Replay — no Pi, no network; (2) on the control node Pi, the real node with every peer replaced by a node simulator that speaks the real protocol over UDP; (3) on the real setup with any mix of real and simulated peers. Production modules never import a simulator; the node main receives the real driver or the simulator in its constructor. The health overview marks simulated nodes.") + refs(["NF-VLT-22", "NF-VLT-31"]))
    h.append(table(["Stub / simulator", "Replaces", "Behaviour and faults", "Provided by", "Used in"], STUBS, cls="small", widths=[16, 14, 40, 14, 16]))
    h.append(p("**Delivered by the control team to the others:** ControlNodeSim (S3, to the laser team) sends scripted Targets (tracking paths, static scan points, laser on/off, epochs, expired or malformed targets, silence) and records GalvoStatus; the shared package with its contract tests and SimClock (S1); Replay (S1); the monitor debugging functions and the SessionRecorder (S7, before S2).") + refs(["NF-VLT-31", "NF-VLT-22", "F-VLT-32"]))
    seams = [
        ["clock", "ClockStatus ↔ SimClock", "every module gets time from ClockStatus or as an argument; no module reads the system clock"],
        ["network", "StateLink over UDP ↔ loopback / in-memory pair with fault wrapper", "drop, delay, duplicate, reorder, corrupt"],
        ["peers", "real camera / galvo nodes ↔ CameraNodeSim / GalvoNodeSim", "same messages, same ports"],
        ["IDs", "session_id generator injectable", "deterministic replays"],
        ["trace pin", "TracePin ↔ recording fake", "pulse times recorded on a PC"],
    ]
    h.append("<h2>Test seams of the node</h2>")
    h.append(table(["Seam", "Real ↔ test double", "Note"], seams, widths=[12, 44, 44]))
    h.append("</section>")

    # ---------------------------------------------------------------- 7 risks
    h.append('<section class="chapter"><h1>7. Open points and risks</h1>')
    h.append(p("Each open point has one owner, named by role. M3 findings keep their IDs (A-n); the risks of this node are numbered CTL-Rnn."))
    h.append(table(["ID", "Open point / risk", "Check or next step", "Owner"], RISKS, widths=[8, 46, 32, 14]))
    h.append("</section>")

    # ---------------------------------------------------------------- appendix C
    tail = []
    tail.append('<section class="chapter"><h1>Appendix C — message examples</h1>')
    tail.append(p("Schema version 1, as sent on the wire. Hashes and session IDs are example values."))
    for name, note, title in (("Target", "", "Target (sent)"), ("GalvoStatus", "", "GalvoStatus (received)"),
                              ("Observation", "", "Observation (received)"),
                              ("MonitorMessage", "kind `status`, control node", "MonitorMessage, kind status"),
                              ("MonitorMessage", "kind `slot`", "MonitorMessage, kind slot"),
                              ("MonitorMessage", "kind `event`, control node", "MonitorMessage, kind event")):
        tail.append(f"<h3>{e(title)}</h3><pre>{e(example(text, name, note))}</pre>")
    tail.append("</section>")

    # ---------------------------------------------------------------- appendix A
    h.append('<section class="chapter"><h1>Appendix A — requirement texts</h1>')
    h.append(p("Copied unchanged in meaning from the approved requirements (Gate 1, changed at Gate 2). Every requirement this report refers to is listed, including those cited inside the copied texts."))
    used = referenced_reqs("".join(h) + "".join(tail), reqs)
    arows = []
    for rid in used:
        r = reqs[rid]
        arows.append([f"<b>{rid}</b>", cc(r["text"]), cc(r["reason"]), cc(r["acc"])])
    h.append(table(["ID", "Requirement", "Reason · lecture basis", "Acceptance"], arows, raw=True, cls="small", widths=[8, 37, 20, 35]))
    h.append("</section>")

    # ---------------------------------------------------------------- appendix B
    h.append('<section class="chapter"><h1>Appendix B — requirement-to-test coverage</h1>')
    cov = {rid: [t[0] for t in tests if rid in t[2]] for rid in used}
    brows = [[rid, ", ".join(cov[rid]) if cov[rid] else "—", REQS.get(rid, ("", ""))[0] or ("test only" if cov[rid] else "context")] for rid in used]
    h.append(table(["Requirement", "Node tests", "Role"], brows, widths=[14, 72, 14]))
    uncovered = [rid for rid in used if not cov[rid]]
    if uncovered:
        mine_unc = [r for r in uncovered if r in REQS]
        ctx = [r for r in uncovered if r not in REQS]
        if mine_unc:
            h.append(p("Served by the control node but not checked by a control-node test (checked by inspection or jointly in S8): " + "; ".join(f"{rid}: {INSPECT.get(rid, 'joint system acceptance in S8')}" for rid in mine_unc) + "."))
        if ctx:
            h.append(p("Cited for context only (requirements of other nodes, tested by their owners): " + ", ".join(ctx) + "."))
    h.append("</section>")

    h.extend(tail)
    body = "".join(h)
    body = body.replace("__ABBREV__", abbreviations(body), 1)
    css = CSS.replace("__TEAM__", team.replace('"', "'")).replace("__DATE__", REPORT_DATE)
    doc = (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><title>{e(team)} - {MILESTONE} - {NODE}</title>'
           f"<style>{css}</style></head><body>{body}</body></html>")
    info = {"tests": len(tests), "requirements": len(used), "uncovered": uncovered, "listed": set(used)}
    return doc, info


INSPECT = {
    "NF-VLT-14": "inspection of the module tree (control code in `control/`)",
    "NF-VLT-15": "inspection of the setup documentation",
    "NF-VLT-13": "setup from a fresh SD card with the script (S8, owner of `deploy/`)",
    "NF-VLT-23": "fault campaign over all nodes (S8)",
    "NF-VLT-34": "fault campaign, ≥ 10 injections per reaction-matrix row (S8)",
    "NF-VLT-1": "80 % hit-rate acceptance runs (S8)",
}


# --------------------------------------------------------------------------- checks and rendering

def check(doc: str, info: dict) -> None:
    """Report rules that can be checked mechanically."""
    problems = []
    if "§" in doc:
        problems.append("section reference '§' left in the text")
    text = re.sub(r"<[^>]+>", " ", doc)
    for word in ("Hintersteininger", "Peppler", "Meindl", "Ebert", "Nikolas", "@fhooe", "s2210", "s2510"):
        if word.lower() in text.lower():
            problems.append(f"personal name or ID found: {word}")
    for t in TESTS_L + TESTS_I + TESTS_T:
        if not (t[2] and t[5] and t[6]):
            problems.append(f"{t[0]}: requirement, expected result and time measurement are all required")
    ids = [t[0] for t in TESTS_L + TESTS_I + TESTS_T]
    if len(ids) != len(set(ids)):
        problems.append("duplicate test IDs")
    txt = plain_text(doc)
    cited = ids_in(txt, "F") | ids_in(txt, "NF")
    if cited - info["listed"]:
        problems.append(f"requirements cited but not in Appendix A: {sorted(cited - info['listed'])}")
    for word in ("TargetGuard", "LaserPolicy", "LaserGuard", "OutputStream", "FrameSource", "Detector"):
        if word in txt:
            problems.append(f"module of another node named: {word}")
    own_untested = [r for r, (k, _) in REQS.items() if k == "own" and r in info["uncovered"]]
    if own_untested:
        problems.append(f"own requirements without a node test: {own_untested}")
    if problems:
        raise SystemExit("report check failed:\n  " + "\n  ".join(problems))


def find_browser(given: str | None) -> str:
    for cand in ([given] if given else []) + ["google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "msedge"]:
        path = shutil.which(cand) if cand and not pathlib.Path(cand).exists() else cand
        if path:
            return path
    raise SystemExit("no Chrome/Chromium found; pass --browser <executable> or use --html-only")


def render(html_path: pathlib.Path, pdf_path: pathlib.Path, browser: str) -> None:
    with tempfile.TemporaryDirectory(prefix="m4-control-profile-") as prof:
        cmd = [browser, "--headless=new", "--disable-gpu", "--no-first-run", "--disable-extensions",
               "--disable-background-networking", "--disable-sync", f"--user-data-dir={prof}",
               "--no-pdf-header-footer", f"--print-to-pdf={pdf_path}", html_path.as_uri()]
        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=180)
    if not pdf_path.exists() or pdf_path.stat().st_size < 10_000:
        raise SystemExit("PDF was not written")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--team", default=TEAM_DEFAULT, help="team name from Moodle (title page, header, file name)")
    ap.add_argument("--browser", help="Chrome/Chromium executable")
    ap.add_argument("--html-only", action="store_true")
    a = ap.parse_args()

    doc, info = build(a.team)
    check(doc, info)
    stem = f"DRS_{MILESTONE}_{a.team.replace(' ', '_')}_{NODE}"
    HTML_DIR.mkdir(parents=True, exist_ok=True)
    html_path = HTML_DIR / f"{stem}.html"
    html_path.write_text(doc, encoding="utf-8")
    print(f"{html_path.relative_to(HERE)}: {info['tests']} tests, {info['requirements']} requirements")
    if a.html_only:
        return 0
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    pdf_path = OUT_DIR / f"{stem}.pdf"
    render(html_path, pdf_path, find_browser(a.browser))
    print(f"{pdf_path.relative_to(HERE)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
