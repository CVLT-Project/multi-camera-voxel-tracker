#!/usr/bin/env python3
"""Generate the M4 node report of the galvo node (DRS_M4_<team>_GalvoNode.pdf).

Sources: the architecture and transactions of the M3 concept (branch `main`,
planning/build/VLT/20-concept.md) and the node as it exists on this branch
(`src/main.rs`, `README.md`, `HOWTO.md`, `scripts/`). Requirement texts, message
fields, stage budgets and the integration tests of M3 are read from the concept
at build time, so the report cannot drift from it. The node-side texts (role,
implemented interfaces, platform, tests, open points) are written here.

Style helpers (esc / md / typ_str / section / rows) follow the house style of
planning/build/reports/build_m2_report.py so the PDF looks like the M2/M3 reports.

Usage (from the repository root):
    python3 Laser_Galvo_Node/report/build_m4_galvo_report.py
"""

import pathlib
import re
import subprocess
import sys

sys.dont_write_bytecode = True

TEAM = "Voxel Camera with Laser Tracking"
NODE = "GalvoNode"
MILESTONE = "M4"
REPORT_DATE = "3 December 2026"
OWNER = "laser team"
CONCEPT_REF = "main:planning/build/VLT/20-concept.md"

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent.parent
OUT_DIR = HERE / "output" / "pdf"
ASSETS = HERE / "assets"
STEM = f"DRS_{MILESTONE}_{TEAM.replace(' ', '_')}_{NODE}"

LECTURE = ('[L] = lecture slides "Distributed Real-Time Systems", winter term 2026, '
           "308 pages; \"p.\" is the PDF page number.")


# --------------------------------------------------------------------------- typst helpers

def esc(s: str) -> str:
    """Escape plain text for Typst markup."""
    s = s.replace("\\", "\\\\")
    for ch in "#$*_`<>@[]~=":
        s = s.replace(ch, "\\" + ch)
    s = s.replace("/", "\\/")
    s = s.replace("--", "-\u200b-")
    return s


ID = re.compile(r"\b(?:N?F|ADR)-VLT-\d+(?:/\d+)*(?: … (?:N?F|ADR)-VLT-\d+)?|\bOQ-\d+|\bA-\d+\b|\bR-\d+\b|\bT[1368]\b")


def plain(s: str) -> str:
    out, pos = [], 0
    for m in ID.finditer(s):
        out.append(esc(s[pos:m.start()]))
        out.append("#box[" + esc(m.group(0)) + "];")
        pos = m.end()
    out.append(esc(s[pos:]))
    return "".join(out)


INLINE = re.compile(r"\*\*(.+?)\*\*|`([^`]+)`|(?<![\w*])\*([^*\s][^*]*?)\*(?![\w*])")


def md(s: str) -> str:
    out, pos = [], 0
    for m in INLINE.finditer(s):
        out.append(plain(clean(s[pos:m.start()])))
        if m.group(1) is not None:
            out.append("#strong[" + md(m.group(1)) + "];")
        elif m.group(2) is not None:
            out.append("#raw(" + typ_str(m.group(2)) + ");")
        else:
            out.append("#emph[" + md(m.group(3)) + "];")
        pos = m.end()
    out.append(plain(clean(s[pos:])))
    return "".join(out)


def typ_str(s: str) -> str:
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'


def clean(s: str) -> str:
    """Make concept text self-contained: no section numbers, no repository jargon."""
    s = s.replace("(§11.2)", "").replace("§11.2", "the timing budget")
    s = s.replace("§11.1", "the message specification").replace("§10", "the message fields")
    s = s.replace("§11.7", "the debugging bench").replace("§11.4", "the integration tests")
    s = s.replace("§11.8", "the team contracts").replace("§11.6", "the open bench checks")
    s = s.replace("§11.5", "the reference installation").replace("§6", "given components")
    s = s.replace("§5", "the non-functional requirements")
    s = re.sub(r"^\(was U-VLT-\d+\)\s*", "", s)
    s = re.sub(r"\[estimated\]", "(estimate)", s)
    s = re.sub(r"\[evidenced\]", "(tested)", s)
    s = re.sub(r"\[estimated,?[^\]]*\]", "(estimate)", s)
    return s


def c(s: str) -> str:
    return "[" + md((s or "").strip()) + "]"


# --------------------------------------------------------------------------- concept access

def concept() -> str:
    r = subprocess.run(["git", "-C", str(ROOT), "show", CONCEPT_REF],
                       capture_output=True, text=True)
    if r.returncode:
        sys.exit(f"cannot read the M3 concept at {CONCEPT_REF}: {r.stderr.strip()}")
    return r.stdout


def sub_block(text: str, start: str, stops=("#", "##", "###", "####")) -> str:
    """Body from the line starting with `start` up to the next heading."""
    m = re.search(r"^" + re.escape(start) + r".*$", text, re.M)
    if not m:
        sys.exit(f"concept heading not found: {start!r}")
    begin = m.end()
    nxt = re.search(r"^#{1,4} ", text[begin:], re.M)
    return text[begin:begin + nxt.start()] if nxt else text[begin:]


def rows(block: str, header: bool = True):
    out = []
    for line in block.splitlines():
        line = line.strip()
        if not line.startswith("|") or re.match(r"^\|\s*-{3}", line):
            continue
        out.append([x.strip() for x in line.strip("|").split("|")])
    return out[1:] if header else out


def heading_line(text: str, start: str) -> str:
    m = re.search(r"^" + re.escape(start) + r".*$", text, re.M)
    if not m:
        sys.exit(f"concept heading not found: {start!r}")
    return m.group(0).lstrip("# ").strip()


def requirements(text: str, prefix: str):
    head = "## 3. Functional Requirements" if prefix == "F" else "## 5. Non-Functional Requirements"
    body = sub_block(text, head)
    out = {}
    for r in rows(body):
        if re.fullmatch(prefix + r"-VLT-\d+", r[0]):
            out[r[0]] = {"id": r[0], "text": r[1], "acc": r[3]}
    return out


def table_between(text: str, start_marker: str, end_marker: str):
    i = text.index(start_marker)
    j = text.index(end_marker, i)
    return rows(text[i:j])


# --------------------------------------------------------------------------- M3 data

def transactions(text: str):
    """{key: (title, stage_rows, end_row)} for the four transactions."""
    out = {}
    spec = {"T1": "#### T1 tracking", "T3": "#### T3 unsafe-condition shutdown",
            "T6": "#### T6 effect supervision", "T8": "#### T8 kill switch"}
    for key, head in spec.items():
        line = heading_line(text, head)
        body = sub_block(text, head)
        stages, end = [], []
        for r in rows(body):
            r = r + [""] * (9 - len(r))
            if r[0].strip().isdigit():
                stages.append(r)
            elif "end to end" in r[1]:
                end.append(r)
        out[key] = {"title": line[len(key):].strip(" —"), "stages": stages,
                    "end": end[0] if end else [""] * 9}
    return out


def fault_reactions(text: str):
    return rows(sub_block(text, "#### Fault reactions (not transactions)"))


def mode_activities(text: str):
    return rows(sub_block(text, "#### Mode activities (not transactions)"))


def validity_limits(text: str):
    body = sub_block(text, "#### Numeric validity limits").strip()
    return re.sub(r"\s+", " ", body).replace("\n", " ")


def node_stages(tx, keywords):
    """Stage rows of a transaction that belong to this node."""
    keep = []
    for r in tx["stages"]:
        who = r[2]
        if any(k.lower() in who.lower() for k in keywords):
            keep.append(r)
    return keep


GALVO_KEYS = ["galvo", "LaserGuard", "DAC", "mirrors", "kill", "enable"]


def messages(text: str):
    return {
        "Target": table_between(text, "**`Target`** (control node", "**`GalvoStatus`**"),
        "GalvoStatus": table_between(text, "**`GalvoStatus`** (galvo node", "**`MonitorMessage`**"),
    }


def monitor_kinds(text: str):
    body = sub_block(text, "#### MonitorMessage kinds and payloads")
    keep = ("status", "health", "diagnostics", "event", "target_record", "mirror")
    return [r for r in rows(body) if r[0].strip("`").split()[0] in keep]


def galvo_status_payload(text: str):
    return table_between(text, "**Payload `status` — galvo node**", "**Payload `health` — every node**")


def module_responsibility(text: str, path: str):
    body = sub_block(text, "#### " + path + " —")
    m = re.search(r"^- \*\*Responsibility:\*\* (.+?)(?=\n)", body, re.S)
    resp = re.sub(r"\s+", " ", m.group(1)) if m else ""
    tr = re.search(r"^- \*\*Traces to:\*\* (.+?)$", body, re.M)
    return resp, (tr.group(1).strip() if tr else "")


def laser_contract(text: str):
    return rows(sub_block(text, "#### Laser team — galvo node, laser and test bench"))


def integration_tests(text: str):
    body = sub_block(text, "### 11.4 Integration tests")
    keep = ("galvo", "target loss", "laser-enable", "kill switch", "T1", "T3", "T6")
    out = []
    for r in rows(body):
        if any(k.lower() in (r[0] + " " + r[1] + " " + r[2]).lower() for k in keep):
            out.append(r)
    return out


def findings(text: str):
    body = sub_block(text, "### Findings & human-review decisions")
    return {r[0].split(" ")[0]: r for r in rows(body)}


def oq(text: str, ident: str):
    body = sub_block(text, "## 8. Resolved Questions & ADRs")
    m = re.search(r"^- \*\*" + ident + r"\*\* — (.+)$", body, re.M)
    return re.sub(r"\s+", " ", m.group(1)) if m else ""


def risk(text: str, ident: str):
    body = sub_block(text, "## 8. Resolved Questions & ADRs")
    m = re.search(r"^- \*\*" + ident + r"\*\* — (.+?) — owner:", body, re.M)
    return re.sub(r"\s+", " ", m.group(1)) if m else ""


def adr_hardware(text: str):
    """Hardware facts of the given galvo chain, from ADR-VLT-015 (kept in the concept)."""
    body = sub_block(text, "### Hardware selection — 2026-11-10 (rev 14)")
    return re.sub(r"\s+", " ", body).strip()


# --------------------------------------------------------------------------- node-side content

# 1. role --------------------------------------------------------------------

ROLE = [
    "The galvo node is the actuator node of the system. It receives the commanded aim from the "
    "control node, turns the commanded cube point into mirror angles and DAC sample values through "
    "the galvo calibration, writes the analog X/Y signals to the galvo driver through a PCM5102A "
    "I2S stereo DAC, and switches the laser's supply. It is the only node that touches the actuator, "
    "so it owns the actuator's ground state (laser off, mirrors at centre), the local rules that "
    "switch the laser off without waiting for another node, and the reported evidence of what the "
    "actuator actually did.",

    "Transactions it takes part in (M3): T1 tracking (its stages are reception of the target until "
    "the placement time, and the analog output with mirror settling), T3 unsafe-condition shutdown "
    "and T6 effect supervision (a laser-off target acts on its reception, followed by the enable "
    "output), T8 kill switch (its part is sensing the switch, blocking the arming epoch and "
    "reporting the state; the supply cut itself is hardware). Fault reactions whose detection or "
    "reaction lives in this node: target loss, local galvo fault (output stream interrupted, galvo "
    "restart), galvo hang, sync loss on the galvo node. Mode activities it executes under the "
    "control node's orders: the arming check points and the galvo scan grid are projected by this "
    "node (message `Target` with purpose CHECK and SCAN).",

    "It never changes the operating mode and never arms itself: it accepts laser-on only for an "
    "arming epoch newer than the one it blocked after a local safety fault or a new control session "
    "(F-VLT-21).",
]

MY_REQS = ["F-VLT-5", "F-VLT-9", "F-VLT-10", "F-VLT-15", "F-VLT-19", "F-VLT-25", "F-VLT-28",
           "F-VLT-30", "F-VLT-33", "NF-VLT-16", "NF-VLT-25", "NF-VLT-30", "NF-VLT-32"]

SHARED_REQS = [
    ("F-VLT-8", "laser off at start-up, at a galvo-node restart, when not armed and without a valid "
                "ball state — the node enforces this locally (F-VLT-21 epoch block) and reports it (F-VLT-25)."),
    ("F-VLT-13", "the galvo scan: the node projects the grid points and keeps commanded angles inside "
                 "the cube; the scan logic and the model fit belong to the control node."),
    ("F-VLT-20", "the node uses targets and switches the laser on only while its own clock is "
                 "synchronized within 0.5 ms."),
    ("F-VLT-21", "the node refuses to switch the laser on after a local safety fault until it has "
                 "seen a newer arming epoch, even if status reports were lost."),
    ("F-VLT-22", "the node checks the target's validity, transport age and source age on reception."),
    ("F-VLT-23", "the node rejects malformed, duplicate, out-of-order and pre-restart messages and "
                 "does not refresh its target timeout with them."),
    ("F-VLT-24", "the node accepts only targets whose setup revision matches its own validated setup."),
    ("F-VLT-29", "the node logs every mode and safety transition with the shared and its local time."),
    ("F-VLT-31", "the arming-check points are projected by this node; the measurement and the decision "
                 "belong to the control node."),
    ("F-VLT-42", "the node's laser state is what the control node's spot watchdog is timed against; "
                 "the node must report the actual state and its change time."),
    ("NF-VLT-3", "physical kill switch cutting the laser supply independent of software (hardware)."),
    ("NF-VLT-5", "the node keeps within 0.5 ms of the shared clock; its trace pulses carry the "
                 "full-second marks that measure the precision independently."),
    ("NF-VLT-10", "no network command arms, disarms or changes the running loop; administration is "
                  "key-only SSH and configuration changes take effect at restart."),
    ("NF-VLT-13", "the node is set up reproducibly from the repository by a script; its code has "
                  "automated tests."),
     ("NF-VLT-15", "the current node host is a Raspberry Pi 4 on the wired demo switch; M3 names Pi 3, "
                   "and the Pi 3 is no longer used (open: O-16)."),
    ("NF-VLT-19", "the node stays within 75 % average CPU and 50 % RAM during a run."),
    ("NF-VLT-23", "fault hypothesis: this node is a fault-containment region; its restart, hung "
                  "output and interrupted stream are detected and turned into the safe state."),
    ("NF-VLT-26", "deadline classes of the transactions and fault reactions that end at the actuator."),
    ("NF-VLT-27", "state semantics: only the newest valid target is used, never queued; the node's "
                  "channel is 100 targets/s of ≤ 600 B."),
    ("NF-VLT-28", "minimal node image, no desktop, no Wi-Fi, no other time service than PTP."),
    ("NF-VLT-29", "independent timing measurement of every chain that ends at the laser-enable line, "
                  "with trace pins and the logic analyzer."),
    ("NF-VLT-33", "every periodic action of the node has a specified period and a measured WCET."),
    ("NF-VLT-34", "the reaction-matrix rows detected or executed by this node."),
    ("NF-VLT-35", "galvo placement ≤ 5 mm (p99) is this node's share of the combined error budget."),
]

# M3 behaviour the node must provide: (area, required behaviour, requirement IDs)
REQUIRED_BEHAVIOUR = [
    ("Target acceptance", "accept a target only if schema-, session-, sequence-, setup- and value-valid, "
     "transport age ≤ 5 ms and not expired; hold current and next; no fresh valid target for 100 ms on the "
     "local monotonic clock means timed out; a laser-off target acts on reception, not at its placement time.",
     "F-VLT-5, F-VLT-10, F-VLT-22, F-VLT-23"),
    ("Laser decision", "on only if the current target asks for it, its arm epoch is newer than the blocked "
     "epoch of the current control session, the node is synced, the kill switch is released, the output stream "
     "is healthy and the dry run is not laser-disabled; every local safety fault blocks the current epoch; the "
     "reason for laser-off is kept and reported.", "F-VLT-8, F-VLT-20, F-VLT-21, F-VLT-30, F-VLT-33"),
    ("Output stream", "write the DAC stream in blocks of 0.5 ms (24 frames at 48 kHz), compute each block's play "
     "time and interpolate the aim per sample (p + v·dt + ½a·dt²) clamped to the cube; no valid target means "
     "centre; an underrun or write error makes the stream unhealthy for at least one block and switches the laser "
     "off.", "F-VLT-5, F-VLT-9, F-VLT-15, ADR-VLT-023"),
    ("Laser guard", "a separate RT process that is the only owner of the laser-enable pin and the kill-switch "
     "sense: 1 ms poll, first pressed edge counts at once, release debounced 20 ms, open wire reads as pressed; "
     "enable = request and output-loop heartbeat not older than 20 ms and not killed.", "F-VLT-15, F-VLT-30"),
    ("Watchdog", "on-chip watchdog with 1 s timeout, fed by the output loop only while the laser guard heartbeat "
     "is fresh, so a hang of either process stops the feeding; magic close disabled.", "NF-VLT-30, ADR-VLT-010"),
    ("Status reporting", "GalvoStatus with each newly applied target and at least every 50 ms, carrying the actual "
     "laser state, its off-reason, the kill-switch state, the applied target sequence, the apply time and the last "
     "laser transition time; a new session id per start.", "F-VLT-25, F-VLT-16"),
    ("Ground state and shutdown", "start with enable low and the DAC at centre, unarmed, no history; controlled "
     "shutdown switches the laser off and centres the mirrors before the process stops.", "F-VLT-28, F-VLT-15"),
    ("Model", "cube point ↔ mirror angles ↔ DAC samples, the cube's angle envelope, the beam line, and the fit "
     "from scan points; the model is delivered to the control team.", "F-VLT-5, F-VLT-6, F-VLT-9, F-VLT-13, NF-VLT-32"),
    ("Trace pulses", "a pulse at the moment a target is applied, plus the full-second mark of the shared clock; "
     "for the safety wiring profile two more pins: laser guard heartbeat and watchdog feed.", "NF-VLT-29, NF-VLT-5"),
    ("Monitoring", "push status ≤ 20 Hz, health and diagnostics every 1 s, events at once, one target_record per "
     "received target, and the mirror copy of every GalvoStatus it sends.", "F-VLT-29, F-VLT-34, F-VLT-37, F-VLT-39"),
]

# implemented today: (area, what the code on this branch does, status, note)
STATUS = [
    ("Node host", "Raspberry Pi 4 Model B is the current bench/node host; the Raspberry Pi 3 named by "
     "NF-VLT-15 is off the table.", "partial", "the architecture names Pi 3 as given hardware, so the change "
     "to Pi 4 needs a recorded deviation or a requirement update (O-16)."),
    ("Output stream", "Continuous stereo S16_LE stream to the PCM5102A through ALSA at 384 kHz with 64-frame "
     "periods and a 2-period ring: 6000 setpoint slots/s, 0.33 ms setpoint-to-analog delay. Every period is an "
     "integer ramp from the last emitted sample to the current setpoint, so the DAC never sees a step; after a "
     "short write the ramp continues from the sample that actually went out. Card is chosen by name, not index.",
     "built", "exceeds the 0.5 ms block rate; the interpolation is a ramp to the setpoint, not p + v·dt + ½a·dt² "
     "against a placement time (F-VLT-5, stage 7 of T1)."),
     ("Aim mapping", "normalized field −1.0 … +1.0 scaled linearly to i16 on two channels; the `galvo-node` facade "
      "adds a linear `GalvoModel` and clamps cube targets before safety/actuation.", "partial",
      "a first model and cube clamp exist, but the full angle/beam-line calibration for F-VLT-9 and the "
      "field-to-mount script mapping are still separate (F-VLT-5)."),
    ("Laser output", "digital line on one GPIO driven by a single clock thread; an edge is dated when its command "
     "arrives and applied at that deadline, spaced by the ring delay so that light and position land together; "
     "edges expire in order, coalesced to the newest state, queue capped at 4096.", "partial",
     "the dated edge is the same mechanism M3 needs for placement-time accuracy, but there is no enable/kill "
     "logic, no heartbeat rule and no laser-off reason (F-VLT-15, F-VLT-30)."),
    ("Fail-safe", "the pin is parked low on Ctrl+C, SIGTERM, panic and normal exit; the stream holds the last "
     "setpoint when nothing arrives.", "missing", "no target timeout, no heartbeat, no on-chip watchdog, no "
     "pull-down on the enable line, and the node's own note 'no watchdog and no fail-safe path, by design' "
     "contradicts F-VLT-10, F-VLT-15, NF-VLT-25 and NF-VLT-30."),
     ("Safety inputs", "GPIO input for the kill switch; default pull-up wiring reads an open or floating line as "
      "pressed, the facade polls it, blocks targets and reports `GalvoStatus.kill_switch_pressed`.", "partial",
      "NF-VLT-3 remains a physical supply cut; debounce, arming epoch, heartbeat rule and watchdog remain missing "
      "(F-VLT-30, NF-VLT-25, NF-VLT-30)."),
     ("Node protocol", "`galvo-node` speaks UDP JSON: `Target` in, `GalvoStatus` out, with epoch, sequence, "
      "timestamps, clock state, laser off reason, kill state, metrics and decision counters; periodic status can be "
      "sent to a status peer or the last target peer; the old `laser-node` socket remains for calibration.", "partial",
      "not the full M3 contract: no session id, setup revision, arming epoch, validity stamps or MonitorMessage "
      "stream (F-VLT-22, F-VLT-23, F-VLT-24, F-VLT-25)."),
     ("Time base", "clock abstraction with simulated, system and PTP-file clocks; a JSON PTP offset file can make "
      "`GalvoStatus.clock_valid` and `clock_offset_ns` non-zero, while target age is measured from that clock.", "partial",
      "full LinuxPTP client, PTP master integration, sync gate at 0.5 ms and shared-clock placement remain "
      "missing (F-VLT-18, F-VLT-20, NF-VLT-5)."),
     ("Status and monitoring", "`GalvoStatus` reports the actual laser state, blocking reason, kill state, sequence, "
      "clock state and summed ALSA underrun/short-write counters; decision counters count applied, blocked, clamped, "
      "stale and invalid targets.", "partial",
      "periodic status is available via `--status-interval-ms`; health/diagnostics push, full target-record stream "
      "and trace pins are still missing (F-VLT-25, F-VLT-34, F-VLT-37, NF-VLT-29)."),
    ("Autostart and delivery", "rsync of the sources plus a release build on the target host, systemd user "
     "service enabled with linger, retried when the audio card appears late; survives reboot without a login.",
     "built", "no node image or one-script setup yet (NF-VLT-13, NF-VLT-28)."),
     ("Tests", "62 Rust workspace unit tests (ramp arithmetic, packing/clamping, edge scheduling, delay rules, "
      "safety, model, monitor, protocol, clock and estop), plus shell benches that need the hardware. A Pi 4 facade "
      "test opened the DAC, GPIO12 laser line, UDP status and PTP-file clock state.", "built",
      "covers the arithmetic and the facade decisions; the acceptance and timing tests of section 5 are still to be "
      "written."),
]

# 2. timing -----------------------------------------------------------------

NODE_DO = [
    "Serve every output block inside its 0.5 ms period and its 0.25 ms WCET: the writer is paced by the ALSA "
    "device itself (it blocks in the write and lets the kernel pace it), does no allocation, no parsing and no "
    "logging in the block path, and its threads run at real-time priority so ordinary load cannot hold it off "
    "its deadline (NF-VLT-33, R-2).",

    "Take only the newest valid target and never queue: the link is drained non-blocking once per block, invalid "
    "and expired targets are counted and dropped, so latency does not grow with load (NF-VLT-27, F-VLT-22).",

    "Write the samples ahead by the known ALSA delay so that the interpolated aim plays at `t_place_ns`, and "
    "measure that delay from the driver rather than assuming it (T1 stage 7; the node's laser edge spacing is "
    "set from the same measured number).",

    "Act on a laser-off target on reception, in the next block, not at its placement time - T3 and T6 spend only "
    "0.5 ms in this node (F-VLT-26, NF-VLT-26).",

    "Run the local timeouts on the monotonic clock so that a correction or a step of the shared clock can never "
    "lengthen them: target timeout 100 ms, laser guard heartbeat 20 ms, watchdog 1 s (F-VLT-10, NF-VLT-24, "
    "NF-VLT-30).",

    "Keep every safety reaction independent of the other nodes: the target timeout, the heartbeat rule and the "
    "watchdog each switch the laser off by themselves, and the enable line is pulled down so that an unpowered, "
    "booting or crashed node cannot light the laser (NF-VLT-25, F-VLT-10, F-VLT-15).",

    "Budget the measuring itself: a trace pulse costs a few microseconds and is counted inside the stage WCET; "
    "monitoring and logging go through bounded non-blocking queues that drop instead of waiting (NF-VLT-6, "
    "NF-VLT-29).",
]

MEASURED = [
    ("384 kHz, 64-frame period, 2-period ring, 1-period write, SCHED_FIFO 50 (the default)",
     "0.33 ms setpoint to analog; 6000 setpoint slots/s; 0.17 ms per-write deadline",
     "0 underruns and 0 short writes in 300 s with demo traffic, in a 60 s soak with ~3000 setpoints on one "
     "connection and in the same soak with one client process per setpoint; CPU 16 %"),
    ("same ring without real-time priority", "0.33 ms delay, 0.17 ms deadline",
     "8 underruns and 6 short writes in 300 s - the reason the node widens its own ring when priority is refused"),
    ("fallback the node chooses without real-time priority (256-frame period, 4 periods)",
     "2.7 ms delay; 1500 slots/s; 0.67 ms deadline", "0 underruns in 300 s; CPU 7 %"),
    ("192 kHz, 64-frame period, 2 periods, SCHED_FIFO 50", "0.67 ms delay; 0.33 ms deadline",
     "0 underruns in 300 s"),
    ("48 kHz build, kept for comparison (64-frame period, 4 periods)", "5.3 ms delay; ~750 slots/s",
     "0 underruns; CPU 2.9 % idle, 4.3 % while drawing"),
     ("60 s soak on the Raspberry Pi 4 node host (no DAC wired)", "holds the stream, ~3000 random setpoints",
     "no underruns and no ALSA errors; CPU 1.5 %, 2.9 MB resident"),
    ("laser edge spacing", "defaults to the ring delay the driver agreed to (0.333 ms at the default timing), "
     "pinned or zeroed by an option, answered and changed live on the socket",
     "verified at the bench: the pin goes high while a soak holds power and low after parking"),
    ("DAC output at full scale", "2.1 V RMS = 2.97 V peak single-ended, DC-coupled (datasheet value, "
     "measured check planned with a multimeter)",
     "the galvo driver input is ±5 V, so the unamplified chain covers ≈ 59 % of it (open point, OQ-4)"),
]

# 3. interfaces (node-side) --------------------------------------------------

SOCKET_IFACE = [
    ("SET x y laser", "client → node", "x and y in −1 … +1 (scaled to i16, left channel = X, right = Y), "
     "laser in 0 … 1 (above 0 lights the line); clamped, never rejected; the laser edge is dated by the node's "
     "edge spacing so it lands with the position in the same line", "up to 6000 lines/s at the default timing"),
    ("GET", "client → node → client", "answers SET x y laser with the values the node currently holds, laser as 0 or 1",
     "on request; also used by test clients to poll what is being commanded"),
    ("DELAY [µs]", "client → node → client", "answers the laser edge spacing the running node applies; with a "
     "number it changes it live, clamped to 0 … 1 000 000 µs", "on request"),
]

SIGNALS = [
    ("I2S to the DAC", "out", "BCK, LRCK, DIN on three BCM pins (the DAC's SCK is tied to ground: the chip runs "
     "in PLL mode, a 3-wire link); stereo S16_LE; ALSA card chosen by name", "384 kHz, 64-frame periods "
     "(measured floor of this driver: asking for less silently yields 64)"),
    ("Laser line", "out", "one GPIO as a digital output that switches the laser's supply through a driver stage; "
     "high while a command holds the laser above 0", "edges at the requested spacing; TTL, no modulation"),
    ("Kill switch", "in", "sense contact of the physical switch, pull-up, an open wire reads as pressed; the "
     "first pressed edge counts at once, the release is debounced 20 ms", "polled every 1 ms, 0.05 ms WCET - "
     "not implemented today"),
    ("Laser enable safety", "out", "external pull-down on the enable line so that boot, reset, a crash or a broken "
     "wire leave the laser off (NF-VLT-25); the node's GPIO is an input until the node drives it", "hardware, "
     "always"),
    ("Trace pins", "out", "pulse when a target is applied; 1 ms pulse at every full second of the shared clock; "
     "for wiring profile B: laser guard heartbeat and watchdog feed", "≈ 10 µs pulses, always on"),
    ("Watchdog", "out", "on-chip watchdog at /dev/watchdog with a 1 s timeout, fed by the output loop only while "
     "the guard heartbeat is fresh; magic close disabled", "once per block - not implemented today"),
    ("Shared memory", "internal", "fixed-layout mmap between the output loop and the laser guard carrying the laser "
     "request, both heartbeats and the kill state; single writer per field", "written every block, read every 1 ms"),
    ("Loop messages", "in/out", "UDP JSON: Target in, GalvoStatus out, MonitorMessage out; PTP (IEEE 1588) for "
     "the shared clock", "Target every 10 ms, GalvoStatus per applied target and ≥ every 50 ms - not implemented today"),
    ("Control socket (today)", "in/out", "line protocol SET, GET, DELAY on a Unix domain socket in /tmp", "up to "
     "6000 lines/s"),
    ("Sensors", "in", "none: the node measures nothing of its own effect; the cameras measure the spot and the "
     "logic analyzer measures the electrical outputs", "-"),
]

ACTUATORS = [
    ("Galvo set", "15Kpps laser galvo DIY SLA scanner with driver (given): analog input ±5 V, 200 kΩ, 0.33 V/°; "
     "optical scan angle ±15° at the standard setting, up to ±30°; small-step response ≤ 0.5 ms; mirrors 11 × 7 mm; "
     "supply ±12 V DC, 0.5 A average, 1.2 A peak; no pattern board in the chain", "F-VLT-15, F-VLT-19, OQ-4"),
    ("Converter", "PCM5102A I2S stereo DAC (given): DC-coupled ground-centred output, full scale 2.1 V RMS "
     "(≈ ±2.97 V peak), filter delay 20 samples or 3.5 with the low-latency filter (FLT high), 8-384 kHz; "
     "when the I2S clock stops the chip mutes to 0 V, which centres the mirrors", "F-VLT-15, ADR-VLT-015"),
    ("Laser", "Laserfuchs LFD650-1-12 dot laser (given): red 650 nm, 1 mW, Class 2, 3-12 V, 15-30 mA, two power "
     "wires only and no modulation input, housing at supply potential so it is mounted electrically insulated",
     "NF-VLT-2, NF-VLT-16"),
    ("Laser supply switch", "driver stage on the node's GPIO switching the module's supply, plus the physical kill "
     "switch in series with that supply", "NF-VLT-3, NF-VLT-16, F-VLT-30"),
    ("Bench instrument", "8-channel logic analyzer at ≥ 10 MS/s on the laptop: laser enable, kill switch, and the "
     "trace pins of this node (profile A chain, profile B galvo)", "NF-VLT-29"),
]

# 4. platform ---------------------------------------------------------------

PLATFORM = [
    ("Node hardware", "Raspberry Pi 4 Model B is the current node host at the bench; the Raspberry Pi 3 named by "
     "NF-VLT-15 is off the table. The timing measurements of this node were made on this Pi 4 bench with the DAC "
     "wired; the 10-minute full-node timing evidence has to be completed for the Pi 4 and the hardware deviation "
     "has to be recorded (O-16)."),
    ("Operating system", "stock 64-bit Linux on the target hosts, I2S codec overlay enabled in the firmware config "
     "and the SoC's own audio output disabled; the laser pin is kept a plain digital output with no PWM overlay. "
     "The minimal image required by NF-VLT-28 (no desktop, no Wi-Fi and Bluetooth, no automatic updates, no other "
     "time service) is not yet scripted."),
     ("Language and toolchain", "Rust Cargo workspace (stable 1.9x, rustup in the user account) with two binaries: "
      "`laser-node` as the ALSA/GPIO actuator library and socket node, `galvo-node` as the Target/GalvoStatus safety "
      "facade. Formatting, lint and `cargo test --workspace` run as one gate on a development machine; the release "
      "workspace build runs on the target host."),
    ("Real-time scheduling", "the ALSA writer and the laser clock ask for SCHED_FIFO priority 50; this needs a "
     "raised real-time priority limit, which is one persistent root step per host (a user-manager limit file and a "
     "login limits file). Where it is refused the node logs it and widens its ring so that its write deadline is "
     "0.67 ms instead of 0.17 ms instead of losing samples."),
     ("Service", "systemd user services for both binaries, enabled with linger so they start without a login, restart "
      "on failure with no start limit so a late ALSA card is retried. `galvo-node.service` can run the hardware "
      "backend with UDP listen; installing it disables the old `laser-node.service` because both need the same DAC "
      "and GPIO12 line."),
     ("Code delivery", "scripts rsync the sources to the node and build there with the user's own toolchain: the old "
      "`laser-node` deploy scripts remain, and new `deploy-galvo.sh`, `install-galvo-service.sh`, "
      "`test-galvo-loopback.sh`, `test-galvo-periodic.sh` and `galvo-control-gui.py` cover build, service install, "
      "UDP loopback/periodic status and a manual PC control/status GUI. Nothing system-wide is installed and no root "
      "is needed except the real-time limit and GPIO/audio group steps."),
    ("Administration", "SSH with keys only; nothing over the network arms, disarms or changes the running loop "
     "(NF-VLT-10); configuration changes take effect at the node's restart."),
]

PLATFORM_GAPS = [
    ("No reproducible node image or setup script yet", "NF-VLT-13, NF-VLT-28",
     "fresh-card setup, disabled services, package pinning"),
    ("Language of this node deviates from the architecture", "ADR-VLT-023 (Python 3 on every node)",
     "either the node is ported or the team records the compiled output kernel as the lever named in R-2"),
    ("Partial shared-clock participation", "NF-VLT-5, F-VLT-18, F-VLT-20",
     "PTP-file offset reader exists and reports offset in GalvoStatus; full LinuxPTP client and sync gate missing"),
    ("Partial loop messages", "F-VLT-22, F-VLT-23, F-VLT-24, F-VLT-25",
     "JSON Target and GalvoStatus over UDP exist, with optional periodic status; session, setup revision, arming "
     "epoch, validity stamps and MonitorMessage missing"),
    ("Partial status evidence for the other node", "F-VLT-25, F-VLT-34, F-VLT-37, NF-VLT-33",
     "GalvoStatus reports underrun/short-write counters and decision counters; health/target_record/mirror stream "
     "missing"),
    ("Partial safety inputs and outputs", "F-VLT-30, NF-VLT-25, NF-VLT-30",
     "GPIO kill-switch sense, target-age block and laser-off reason exist; enable pull-down, heartbeat rule, "
     "on-chip watchdog and 100 ms timeout missing"),
]

# 5. tests ------------------------------------------------------------------

def tests_logic(sim_note):
    return [
        ("G-01", "target accepted and applied at its placement time",
         "F-VLT-5, NF-VLT-18 (stage 7)", "the first output of a target is applied within 1 ms of t_place_ns; "
         "the aim lands within 5 mm of the commanded cube point in the model",
         "the simulator's recorded play time against t_place_ns on the simulated shared clock (no hardware)"),
        ("G-02", "interpolation between two targets follows the commanded motion",
         "F-VLT-5", "output follows the predicted path within 0.5 mm between targets",
         "recorded aim points of the output-stream simulator against the commanded p + v·dt + ½a·dt²"),
        ("G-03", "an expired target is never applied", "F-VLT-5, F-VLT-22",
         "target with t_valid_until in the past is dropped and counted as a miss",
         "apply record absent; drop counter incremented; simulated clock stamps"),
        ("G-04", "target timeout: 100 ms without a fresh valid target", "F-VLT-10, NF-VLT-26",
         "laser request off and epoch blocked 100 ms after the last fresh valid target",
         "recorded enable transition time minus the last accepted-target stamp on the monotonic simulated clock; "
         "on the target: last apply pulse to enable edge on the analyzer"),
        ("G-05", "a clock step does not lengthen the local timeout", "NF-VLT-24, F-VLT-22",
         "after a 50 ms step of the shared clock the timeout still fires at 100 ms ± 10 ms",
         "monotonic stamps in the simulator; on the target: injected clock step and the analyzer edge"),
        ("G-06", "laser-off target acts on reception", "F-VLT-26, NF-VLT-26 (T3, T6)",
         "enable off in the next block, not at the target's placement time",
         "reception stamp to recorded enable transition (≤ 0.5 ms + WCET)"),
        ("G-07", "arming epoch block", "F-VLT-21, ADR-VLT-007/013",
         "targets with an epoch not newer than the blocked epoch never light the laser; a new control session's "
         "first epoch is blocked", "laser-off reason and the enable record in the simulator"),
        ("G-08", "clamping and non-finite values", "F-VLT-9",
         "targets outside the cube produce angles inside the cube's angle envelope; NaN and ±∞ switch the laser off",
         "recorded samples against the model envelope; enable record"),
        ("G-09", "message battery: wrong version, unknown sender, truncated, oversized, NaN, duplicate, reordered, "
         "pre-restart", "F-VLT-23", "none of them updates the accepted state or refreshes the target timeout; "
         "memory stays bounded under a burst", "reject counters per reason; resident memory over the burst"),
        ("G-10", "kill switch semantics", "F-VLT-30",
         "pressed edge counts at once; release needs 20 ms stable; an open wire reads as pressed; bounce cannot "
         "fake a press and release", "enable and kill-state transition records with monotonic stamps"),
        ("G-11", "heartbeat rule of the laser guard", "NF-VLT-16, NF-VLT-30, finding A-2",
         "enable is low when the output-loop heartbeat is older than 20 ms even with a laser-on target",
         "simulated heartbeat staleness against the enable record; on the target: profile B pins"),
        ("G-12", "watchdog feeding rule", "NF-VLT-30",
         "feeding stops when either process is stalled; the simulated watchdog would reset within 1 s",
         "feed record timestamps and the simulated reset time"),
        ("G-13", "ground state and controlled shutdown", "F-VLT-28, F-VLT-15",
         "start with enable low and mirrors at centre, unarmed, no history; SIGTERM switches the laser off, then "
         "centres, then exits", "recorded transition order in the simulator; on the target: scope from power-on"),
        ("G-14", "dry-run configurations", "F-VLT-33",
         "laser disabled: mirrors move, enable stays low; galvo disabled: output stays at centre",
         "enable record in both configurations"),
        ("G-15", "status reporting rate and content", "F-VLT-25, F-VLT-16",
         "one GalvoStatus per newly applied target and at least every 50 ms, with the actual laser state, the "
         "off-reason and the transition time", "recorded status timestamps: gaps ≤ 50 ms"),
        ("G-16", "sync gate", "F-VLT-20",
         "with the simulated offset beyond 0.5 ms the laser stays off", "simulated clock offset against the enable record"),
        ("G-17", "ramp arithmetic (implemented, 62 workspace unit tests)", "F-VLT-5, F-VLT-9",
         "each ramp lands exactly on the setpoint on its last frame, never overshoots, never drifts across "
         "periods, and is flat on a held setpoint", "unit test on the arithmetic, no hardware"),
        ("G-18", "edge schedule (implemented)", "F-VLT-5",
         "an edge is not applied before its deadline, only the newest expired edge reaches the line, edges come "
         "out earliest-first whatever order they arrive in, a stalled clock thread drops the oldest intents",
         "unit tests on the queue with injected deadlines"),
        ("G-19", "input bounds and garbage (implemented)", "F-VLT-9, F-VLT-23",
         "values are clamped, never rejected on range; a non-numeric, NaN or wrong-arity line changes neither "
         "the position nor the line", "unit tests plus a socket test against the running node"),
        ("G-20", "drawing-to-field mapping (implemented, 34 and 28 checks)", "F-VLT-5",
         "one shared mapping from a picture to the field for every generator script; the sign of the commanded "
         "value says where the line landed", "script test suites without a Pi; confirmed at the beam"),
    ]


def tests_io():
    return [
        ("I-01", "full-range X/Y sweep measured at the driver input", "F-VLT-15",
         "the commanded sweep stays inside the driver's ±5 V input specification and covers the cube's angle envelope",
         "multimeter and scope at the driver input while the node sweeps; angles read at the wall"),
        ("I-02", "nine known cube points", "F-VLT-5, NF-VLT-35",
         "the spot lands within 5 mm of each point", "hand-measured points on the reference installation, spot "
         "position from the cameras; galvo placement share of the error budget"),
        ("I-03", "cube corners reachable within 90 % of full DAC scale", "NF-VLT-32, OQ-4",
         "every corner of the cube is reached with DAC output ≤ 90 % of full scale",
         "DAC codes commanded, spot position measured; driver trim or amplifier gain recorded"),
        ("I-04", "centre held through boot and power cycling", "F-VLT-15, NF-VLT-25",
         "the driver input stays at the centre value during the whole boot; the laser stays off",
         "scope trace on the driver input and the enable line from power-on until the service starts"),
        ("I-05", "I2S clock unplugged", "F-VLT-15, ADR-VLT-015",
         "the mirrors go to the centre (the DAC mutes when the clock stops)", "scope on the driver inputs"),
        ("I-06", "laser toggling", "NF-VLT-16",
         "10 on/off transitions per second for 10 s: the analyzer shows every transition and the cameras see the "
         "spot appear and disappear with it", "logic analyzer on the enable line, camera frames"),
        ("I-07", "fail-safe of the enable line", "NF-VLT-25",
         "with the laser supply on and the kill switch closed: node powered off, rebooted, process killed, enable "
         "wire unplugged - the line stays low and no spot appears in any camera image, in every case including "
         "the whole boot", "logic analyzer from power-on, camera images; needs the external pull-down"),
        ("I-08", "kill switch button", "NF-VLT-3, F-VLT-30",
         "pressing the button during tracking cuts the laser supply immediately with all nodes still running",
         "analyzer on the enable line against the switch contact; the reported state once sensing exists"),
        ("I-09", "electrical insulation of the laser housing", "NF-VLT-16",
         "no continuity between the laser housing and the mounting frame", "continuity check with the multimeter"),
        ("I-10", "laser switch-off delay", "finding A-3",
         "the switch-off delay used for the action-delay window of F-VLT-16 is measured at the driver stage or "
         "estimated from the datasheets and recorded as a named configuration value",
         "scope from the enable edge to the driver output; no optical measurement"),
        ("I-11", "no second source of motion", "F-VLT-19",
         "with the node stopped the mirrors do not move and no pattern is projected", "visual check plus the "
         "chain inspection: no pattern board in the chain"),
        ("I-12", "output stream starved on purpose", "F-VLT-15, NF-VLT-26",
         "laser off within 100 ms of the interruption", "injection record against the enable edge on the analyzer"),
        ("I-13", "analog DC check at the DAC outputs", "F-VLT-15",
         "full positive, full negative, zero and half-scale setpoints produce the expected DC levels",
         "multimeter at the DAC outputs; input impedance of the driver noted"),
        ("I-14", "orientation of the field at the beam", "F-VLT-5",
         "the asymmetric test figure comes out as the mapping says: the spot moves right for +x and down for +y on "
         "this mount", "the field values commanded while the figure is drawn, and the spot watched"),
        ("I-15", "laser edge spacing calibrated at the beam", "F-VLT-5",
         "with long blank moves the burn starts and stops where the drawn line starts and stops",
         "burn marks on the target surface against the commanded pattern; spacing changed live and re-measured"),
    ]


def tests_timing():
    return [
        ("M-01", "10-minute output run: block jitter, underruns, WCET", "NF-VLT-33, F-VLT-15, R-2 / finding A-6",
         "no underrun; every block period within its specified minimum and maximum; execution high-water mark "
         "below 0.25 ms per block", "high-water marks and underrun counters from the node's own loop, "
         "cross-checked by the apply pulses on the analyzer"),
        ("M-02", "T1 stages of this node", "NF-VLT-18",
         "reception stage ≤ 3 ms including waiting until the placement time, output stage ≤ 1 ms",
         "wiring profile A: galvo receive stamp to apply pulse, aligned to the shared clock by the full-second "
         "marks; merged with the monitor's stage statistics"),
        ("M-03", "target loss", "F-VLT-10, NF-VLT-26",
         "control node unplugged while tracking: laser off ≤ 110 ms after the last target",
         "last apply pulse before the cable pull to the enable edge, ≥ 10 injections"),
        ("M-04", "local galvo fault: stream interrupted", "F-VLT-15, NF-VLT-26",
         "laser off ≤ 100 ms", "injection log time to the enable edge on profile B"),
        ("M-05", "galvo hang", "NF-VLT-30",
         "output loop frozen with the laser on: enable low within 30 ms by the heartbeat rule; both processes "
         "frozen: laser off and node reset within 1 s, and the node comes back in the ground state",
         "SIGSTOP time in the injection log against the enable edge and the boot trace"),
        ("M-06", "T8 kill switch", "F-VLT-30, NF-VLT-26",
         "press edge: the supply cut is immediate (hardware); the safe state appears in the control node's log "
         "≤ 100 ms and the node's own part costs ≤ 1.5 ms of its 100 ms budget",
         "kill-switch contact edge against the enable line and against the safe-state event in the log"),
        ("M-07", "T3 and T6 output stages", "F-VLT-26, NF-VLT-26",
         "a laser-off target that arrives because of an unsafe condition or a persistent aiming error switches "
         "the enable line within its 0.5 ms reception allowance and the 9 ms output stage",
         "enable edge against the exposure time of the frame that shows the condition (the input stage comes from "
         "the stage budgets, not from an optical measurement)"),
        ("M-08", "status reporting deadline", "F-VLT-25",
         "every applied target is confirmed and at least one status per 50 ms arrives; the control node enters "
         "the safe state within 110 ms when the statuses stop", "status timestamps in the monitor's mirror stream"),
        ("M-09", "clock precision", "NF-VLT-5, F-VLT-18",
         "the full-second marks of all nodes lie within 1 ms of each other; this node stays within 0.5 ms of the "
         "reference", "analyzer capture of the trace pins of all nodes; the node's own offset reports"),
        ("M-10", "load: 100 targets per second with monitoring at maximum", "NF-VLT-27, NF-VLT-8",
         "no growing backlog, dropped messages counted, memory constant, timing unchanged with monitoring on and off",
         "10-minute run with the peer's rates raised 1.5×, node memory sampled, both variants measured"),
        ("M-11", "resources", "NF-VLT-19",
         "≤ 75 % average CPU and ≤ 50 % RAM over a 10-minute run", "resource log over the run"),
        ("M-12", "sync loss on this node", "F-VLT-20, NF-VLT-26",
         "offset forced beyond 0.5 ms: laser off within 100 ms of the detected loss",
         "injection time to the enable edge"),
        ("M-13", "start-up ground state", "F-VLT-28, F-VLT-8",
         "power-up in any order: laser off throughout, mirrors centred, ready to arm within the start budget; "
         "no on-pulse during start-up", "enable line from power-on against the log"),
        ("M-14", "instrument agreement", "NF-VLT-29",
         "the difference between the analyzer times and the node's own stage timestamps is stated for T1 and "
         "target loss, ≥ 100 samples each", "capture merged with the monitor session file and the node log"),
    ]


# 6. stubs ------------------------------------------------------------------

STUBS = [
    ("output-stream simulator", "the ALSA/DAC writer", "records every block with its play time and converts the "
     "samples back to aim points through the model; injects underruns", "NF-VLT-22, F-VLT-5, F-VLT-9, F-VLT-15",
     "to build - the ramp arithmetic and the ring fallback are already covered by unit tests"),
    ("pin simulator", "the laser-enable and kill-switch pins", "provides press, release and open-wire events and "
     "records every enable transition with its time", "NF-VLT-22, F-VLT-30, NF-VLT-16, NF-VLT-25", "to build"),
    ("watchdog simulator", "/dev/watchdog", "records feeds and reports when the processor would have reset",
     "NF-VLT-22, NF-VLT-30", "to build"),
    ("clock simulator", "the shared clock and the local monotonic clock", "settable offset, sync loss, status age "
     "and clock steps; the monotonic clock never steps", "NF-VLT-22, F-VLT-20, NF-VLT-24", "to build"),
    ("control-node simulator (from the control team)", "the control node", "sends scripted targets: tracking "
     "paths, scan and check points, laser on and off, epochs, expired and malformed targets, silence; records "
     "the statuses", "NF-VLT-31, F-VLT-10, F-VLT-21", "delivered by the control team for S3"),
    ("galvo-node simulator (this node's deliverable to others)", "this node for the other teams", "receives "
     "targets through the real acceptance and laser rules, answers status, never drives a laser; faults: restart "
     "with a new session, silent status, kill switch pressed", "NF-VLT-31, F-VLT-25", "to build"),
    ("replay harness", "time and the peer nodes", "replays a recorded session or the reference data set with the "
     "simulated clock and a fault schedule, deterministically, to the same decisions", "NF-VLT-22, F-VLT-32",
     "control team's tool; this node feeds it its receive and apply records"),
    ("fault injector (test profile only)", "the fault that must be detected", "scheduled process stop, network "
     "delay or loss, clock step, output starvation on this node; each injection logged with its shared-clock time",
     "NF-VLT-23, NF-VLT-29, NF-VLT-34", "owner: the node team that finishes its node slice first"),
    ("socket soak client (exists)", "a controlling peer", "3000 random setpoints on one connection, or one client "
     "process per setpoint in the harsh variant, while the underrun counters and the live stream state are read",
     "F-VLT-15, NF-VLT-19 (bench evidence)", "implemented"),
    ("loopback read-back (exists, limited)", "the DAC", "reads the exact i16 samples back through a loopback sound "
     "module and fails if a ramp overshoots, is not monotone, misses the setpoint or moves by more than one "
     "period's slope", "F-VLT-5 (signal shape)", "implemented; not usable as a health test with this driver pairing"),
    ("timing bench (exists)", "the measurement of the node's own deadline", "one run per rate, period, ring depth, "
     "write block and priority with the underrun and short-write counts and the CPU share",
     "NF-VLT-33, R-2", "implemented"),
    ("card probe (exists)", "the audio driver", "prints what the card accepts, what the node ended up with and the "
     "live underrun counters", "F-VLT-15", "implemented"),
    ("pattern generators (exist)", "the commanding node", "speed-driven patterns (circle, square, raster) and an SVG "
     "tracer that emit one setpoint per update slot, plus a mouse-driven pointer for calibration", "F-VLT-5 (aiming "
     "at the beam)", "implemented"),
]

# 7. open points ------------------------------------------------------------
def open_points(text):
    return [
        ("O-1", "Language of this node: Rust on this branch, Python 3 on every node by ADR-VLT-023. "
         "The architecture already names a compiled output kernel as the lever when the Python output loop misses "
         "its block budget (R-2, finding A-6), so the decision is a change request to record, not a defect. Until "
         "it is decided the node cannot share code with the other nodes and cannot be replayed by the common harness.",
         "laser team with the control team", "ADR-VLT-023, NF-VLT-14, NF-VLT-22, R-2"),
         ("O-2", "Loop protocol started but not complete: `galvo-node` exchanges JSON `Target` and `GalvoStatus` "
          "over UDP and can send periodic status, but session ids, setup revision, arming epoch, validity stamps and "
          "MonitorMessage are not implemented, so full T1/T3/T6/T8 integration is not complete.",
          "laser team (messages: all three teams must review)", "F-VLT-22, F-VLT-23, F-VLT-24, F-VLT-25"),
         ("O-3", "Partial fail-safe path: target age, kill-switch blocking, invalid-target blocking, laser-off reason "
          "and park on exit exist, but the 100 ms target timeout semantics, heartbeat rule, on-chip watchdog and "
          "enable pull-down are not implemented. The old eye-safe note must still be superseded by the requirement "
          "set before integration.",
          "laser team", "F-VLT-10, F-VLT-15, NF-VLT-25, NF-VLT-30, ADR-VLT-010"),
         ("O-4", "Kill switch: the physical supply cut and a GPIO17 input sense now exist, with default pull-up "
          "wiring reading an open/floating line as pressed and reporting it in `GalvoStatus`. The wiring has to be "
          "verified against the delivered button, and debounce, arming epoch, heartbeat and watchdog remain open.",
          "laser team", "F-VLT-30, NF-VLT-3, NF-VLT-26"),
         ("O-5", "Shared clock started as a clock abstraction: the facade can consume a JSON PTP offset file and "
          "reports clock validity/offset. Full LinuxPTP participation is not installed or configured on the bench, "
          "so the 0.5 ms sync gate, shared-clock placement and full-second marks are still missing.",
          "laser team (clock library: control team)", "NF-VLT-5, F-VLT-18, F-VLT-20, NF-VLT-29"),
         ("O-6", "First galvo model exists: cube clamping and a linear axis model project a cube target before "
          "safety/actuation. The measured angle limits, beam line, scan fit and calibration of the delivered unit "
          "are still missing, so the placement share of the error budget is not closed.",
          "laser team", "F-VLT-5, F-VLT-9, F-VLT-13, NF-VLT-32, NF-VLT-35"),
        ("O-7", "Level matching and the usable scan angle (open hardware fact): the DAC's ≈ ±2.97 V covers ≈ 59 % "
         "of the driver's ±5 V input, i.e. ≈ ±8.9° optical, while the reference installation needs ≈ ±14.2° with "
         "the 10 % margin. Wiring type, connector, gain setting, angle per volt and the step response of the "
         "delivered unit are still to be measured on the bench; the settling time feeds the output stage budget of "
         "T1.", "laser team", "OQ-4, F-VLT-15, NF-VLT-32, NF-VLT-18 stage 8"),
        ("O-8", "Laser switch-off delay has no measurement: 8 ms is an estimate from the datasheets and it sets "
         "the output stage of T3, T6 and the fault reactions; the target-loss reaction has only 0.5 ms slack left "
         "against its 110 ms limit because of it.", "laser team", "finding A-3, NF-VLT-16, F-VLT-16, F-VLT-10"),
          ("O-9", "Timing evidence is not yet complete for the current Pi 4 target: bench configuration, soak "
           "evidence and a short UDP facade test exist, but the 10-minute full-load run, WCET high-water marks, the "
           "0.33 ms ring under target traffic and the real-time priority behaviour still have to be recorded on the "
           "Pi 4 before the node slice is accepted.", "laser team", "NF-VLT-15, NF-VLT-33, R-2"),
        ("O-10", "Real-time priority needs a persistent root step on each host; without it the node's delay is "
         "2.7 ms instead of 0.33 ms. Whether the final node image grants it by capability instead of by login "
         "limits is undecided.", "laser team with integration support", "NF-VLT-28, NF-VLT-33, F-VLT-5"),
        ("O-11", "The enable pin is an input until the node starts, so what the laser driver sees during the few "
         "seconds between power-on and the service starting depends on the driver's own input bias. If the driver "
         "needs a defined off there, that is a pull-down resistor decision.",
         "laser team", "NF-VLT-25, F-VLT-8"),
        ("O-12", "Deployment is scripted for one host at a time (rsync plus a build on the target), not as the "
         "reproducible node image and setup script the requirements ask for; the owner of the deployment scripts "
         "is still unnamed in the team contracts.", "laser team with the integration support role",
         "NF-VLT-13, NF-VLT-28, NF-VLT-10"),
        ("O-13", "Monitoring payloads of every node were defined late in M3 and still need the review of all three "
         "teams; this node's status, health, diagnostics, event and target-record content is specified here on that "
         "proposal and may change.", "all three node teams", "F-VLT-34, F-VLT-37, F-VLT-39"),
        ("O-14", "The node's own measurement of its output delay is a driver answer, not a calibration: the ring "
         "delay used to space the laser edge has to be calibrated at the beam, because the driver stage and the "
         "laser module add their own time. Until that calibration is recorded, the start and end of a traced line "
         "land at an unmeasured offset.", "laser team", "F-VLT-5, finding A-3"),
         ("O-15", "Risk carried into this node: the 45 ms tracking budget assumes a 1 ms mirror settling stage and "
          "an 8 ms laser switch-off; if the measured galvo step response of the delivered unit is worse, the output "
          "stage and with it the T1 slack have to be renegotiated.", "laser team with the control team",
          "NF-VLT-18, NF-VLT-35, OQ-4"),
         ("O-16", "Node hardware target changed: the galvo node is now run on a Raspberry Pi 4, while the M3 "
          "requirement names Raspberry Pi 3 as the node hardware and the Pi 3 is no longer on the table. This "
          "needs a recorded architecture deviation or an update of the given-hardware and resource assumptions "
          "before the node slice can be accepted as compliant.",
          "laser team with the integration support role", "NF-VLT-15, NF-VLT-19, NF-VLT-28, R-2"),
    ]


# --------------------------------------------------------------------------- report

PREAMBLE = r"""
#set document(title: "DRS __MS__ — __TEAM__ — galvo node", author: "__TEAM__")
#set text(font: "Libertinus Serif", size: 8pt, lang: "en", hyphenate: false)
#set par(justify: true, leading: 0.4em)
#set heading(numbering: "1.")
#show heading.where(level: 1): it => block(above: 0.85em, below: 0.4em, text(size: 10.5pt, it))
#show heading.where(level: 2): it => block(above: 0.7em, below: 0.32em, text(size: 9.2pt, it))
#set table(stroke: 0.3pt + luma(180), inset: 2pt)
#show table.cell.where(y: 0): set text(weight: "bold")
#show table: it => { set text(size: 7.3pt); set par(justify: false); it }
#set page(paper: "a4", margin: (x: 12mm, top: 16mm, bottom: 15mm),
  header: context { if here().page() > 1 [
    #set text(size: 8pt, fill: luma(90))
    __TEAM__ #h(1fr) __MS__ · galvo node
    #v(-4pt) #line(length: 100%, stroke: 0.4pt + luma(180)) ] },
  footer: context { if here().page() > 1 [
    #set text(size: 8pt, fill: luma(90))
    __DATE__ #h(1fr) #counter(page).display("1 / 1", both: true) ] })

#let req(id, body, acc) = block(breakable: true, width: 100%, inset: (y: 3.5pt),
  stroke: (bottom: 0.4pt + luma(200)))[
  #grid(columns: (21mm, 1fr), column-gutter: 3mm,
    text(weight: "bold", id),
    [#body
     #block(above: 0.4em)[#text(fill: luma(70))[_Acceptance._ #acc]]])]

"""


def bench_image_block() -> str:
    images = sorted(ASSETS.glob("bench-*")) if ASSETS.exists() else []
    images = [p for p in images if p.suffix.lower() in {".png", ".jpg", ".jpeg"}]
    if not images:
        sample = pathlib.PurePosixPath("..", "..", "assets", "bench-01.png")
        return (
            "#figure(\n"
            "  block(width: 92%, height: 36mm, fill: luma(248), stroke: 0.5pt + luma(170), inset: 3mm)[\n"
            "    #align(center)[#text(fill: luma(100), size: 9pt)[Bench setup image placeholder]]\n"
            "    #v(1fr)\n"
            "    #align(center)[#text(fill: luma(120), size: 8pt)[replace with image file "
            "#raw(" + typ_str(str(sample)) + ") after the bench photos are added]]\n"
            "  ],\n"
            "  caption: [Placeholder for the galvo bench setup photo; real bench images will be supplied later.]\n"
            ")\n"
        )
    rels = [typ_str(str(pathlib.PurePosixPath("..", "..", "assets", img.name))) for img in images]
    if len(rels) == 1:
        return (
            "#figure(\n"
            f"  image({rels[0]}, width: 92%),\n"
            "  caption: [Bench setup.]\n"
            ")\n"
        )

    pair = ",\n    ".join(f"image({rel}, width: 100%)" for rel in rels[:2])
    return (
        "#figure(\n"
        "  grid(columns: (1fr, 1fr), column-gutter: 3mm,\n"
        f"    {pair}\n"
        "  ),\n"
        "  caption: [Bench setup. The left view shows the assembled node, DAC, driver and laser wiring; "
        "the right view shows the Pi 4 bench position used for the manual UDP status checks.]\n"
        ")\n"
    )


def build() -> str:
    text = concept()
    tx = transactions(text)
    f_reqs = requirements(text, "F")
    nf_reqs = requirements(text, "NF")
    msgs = messages(text)
    fr = fault_reactions(text)
    ma = mode_activities(text)
    limits = validity_limits(text)
    kinds = monitor_kinds(text)
    payload = galvo_status_payload(text)
    contract = laser_contract(text)
    integ = integration_tests(text)
    fin = findings(text)
    oq4 = oq(text, "OQ-4")
    r2 = risk(text, "R-2")

    p, a = [], None
    p = []
    a = p.append
    a(PREAMBLE.replace("__TEAM__", esc(TEAM)).replace("__MS__", MILESTONE).replace("__DATE__", REPORT_DATE))

    # ---- title page
    a(f"""
#v(50mm)
#text(size: 24pt, weight: "bold")[{esc(TEAM)}]
#v(4mm)
#text(size: 15pt)[Milestone {MILESTONE} — node report: the galvo node]
#v(9mm)
#text(size: 12pt)[Team: {esc(TEAM)} \\ Milestone: {MILESTONE} \\ Date: {REPORT_DATE}]
#v(6mm)
#text(size: 11pt)[Owner of this node: {esc(OWNER)}]
#v(20mm)
#block(width: 100%, inset: 8pt, stroke: 0.8pt)[
  *What this report is.* The specification and the test specification of one node of the architecture of
  milestone M3: what the node does, which transactions it takes part in, the timing budgets of its stages,
  every message and signal it sends or receives, its hardware and toolchain, the tests that prove it, the
  simulators that let it be tested alone, and its open points. It repeats the budgets, interface descriptions
  and requirement texts it needs, so it can be read on its own. Other nodes are named only by name and by
  message ID.
]
#v(1fr)
#text(size: 8.5pt, fill: luma(70))[{esc(LECTURE)} Requirement IDs (F-VLT-n, NF-VLT-n), decisions (ADR-VLT-n),
open questions (OQ-n), consistency findings (A-n) and known risks (R-n) are those of the approved M2 and M3
reports of this team. Transactions are T1, T3, T6 and T8 as defined there.]
#pagebreak()
""")

    # ---- 1 node and role
    a("= The node and its role\n")
    for para in ROLE:
        a(md(para) + "\n")
    a("\n== Transactions, fault reactions and mode activities with this node's part\n")
    rows_out = []
    for key in ("T1", "T3", "T6", "T8"):
        end = tx[key]["end"]
        stage_ids = ", ".join(f"stage {r[0]} ({r[1]})" for r in node_stages(tx[key], GALVO_KEYS))
        rows_out.append("  " + ", ".join((c(f"**{key}** — {clean(tx[key]['title'])}"), c(stage_ids),
                                          c(clean(end[6])), c(clean(end[8])))))
    a('#table(columns: (26%, 20%, 28%, 26%), table.header([Transaction and class], [This node\'s stages], [End to end], [Independent check]),\n')
    a(",\n".join(rows_out) + ")\n")

    rows_out = []
    for r in fr:
        if "galvo" in (r[0] + r[2] + r[6]).lower() or "target loss" in r[0].lower():
            rows_out.append("  " + ", ".join(c(x) for x in (r[0], r[2], r[4], r[6])))
    a("\nFault reactions that this node detects or executes:\n")
    a('#table(columns: (24%, 30%, 20%, 26%), table.header([Fault reaction], [Reaction in this node], [Worst case], [Requirement]),\n')
    a(",\n".join(rows_out) + ")\n")

    rows_out = []
    for r in ma:
        if "galvo" in (r[0] + r[1] + r[2]).lower() or "arming" in r[0].lower():
            rows_out.append("  " + ", ".join(c(x) for x in (r[0], r[2], r[3], r[4])))
    a("\nMode activities the node executes under the control node's orders:\n")
    a('#table(columns: (20%, 40%, 18%, 22%), table.header([Mode activity], [Composition here], [Worst case], [Limit]),\n')
    a(",\n".join(rows_out) + ")\n")

    a("\n== Behaviour the architecture requires of this node\n")
    a('#table(columns: (18%, 62%, 20%), table.header([Area], [Required behaviour], [Requirements]),\n')
    a(",\n".join("  " + ", ".join(c(x) for x in row) for row in REQUIRED_BEHAVIOUR) + ")\n")

    a("\n== Status on this branch\n")
    a(md("The node exists as working software on this branch: it drives the DAC and the laser on a real bench and "
         "measures its own timing. The table says what of the required behaviour it provides today. Every gap is "
         "listed with an owner in the last section."))
    a("\n")
    a('#table(columns: (14%, 40%, 10%, 36%), table.header([Area], [What the node does today], [Status], [Gap to the required behaviour]),\n')
    a(",\n".join("  " + ", ".join(c(x) for x in row) for row in STATUS) + ")\n")

    # requirements
    a("\n== Requirements this node serves\n")
    a(md("Texts and acceptance criteria are repeated here from the approved requirement set so that this report "
         "stands on its own. The first table holds the requirements whose acceptance depends on this node alone; "
         "the second lists the requirements this node shares with other nodes and what its part is."))
    a("\n")
    for ident in MY_REQS:
        r = f_reqs.get(ident) or nf_reqs.get(ident)
        if not r:
            sys.exit(f"requirement {ident} not found in the concept")
        a(f"#req({typ_str(ident)}, {c(r['text'])}, {c(r['acc'])})\n")
    a("\nShared requirements and this node's part:\n")
    a('#table(columns: (18%, 82%), table.header([Requirement], [This node contributes]),\n')
    a(",\n".join("  " + ", ".join(c(x) for x in row) for row in SHARED_REQS) + ")\n")

    # ---- 2 timing
    a("\n= Timing budget of the node\n")
    a(md("The budgets are the stage budgets of the M3 transactions. A stage carries its period, its worst-case "
         "execution time (WCET, computation on the node, measured as a high-water mark on the target) and its "
         "worst-case total contribution including waiting and physical delay. The node owns the stages below; the "
         "end-to-end rows are repeated so that the node's share is visible against the whole deadline."))
    a("\n")
    for key in ("T1", "T3", "T6", "T8"):
        end = tx[key]["end"]
        a(f"== {key} — {clean(tx[key]['title'])}\n")
        a(md("End to end " + clean(end[6]) + "; measured independently by " + clean(end[8]) +
             ". Stages of this node (period, worst-case execution time and worst-case total contribution):\n"))
        body = ["  " + ", ".join(c(x) for x in (f"**{r[0]}** {clean(r[1])}: {clean(r[2])}", clean(r[3]),
                                                clean(r[4]), clean(r[5]), clean(r[6]), clean(r[7]), clean(r[8])))
                for r in node_stages(tx[key], GALVO_KEYS)]
        a('#table(columns: (17%, 22%, 9%, 11%, 11%, 15%, 15%), table.header([Stage], [What happens], [Period], [WCET], [Worst case], [Error handling], [Check]),\n')
        a(",\n".join(body) + ")\n")

    a("== Fault reactions and mode activities: the numbers\n")
    body = ["  " + ", ".join(c(x) for x in (r[0], r[1], r[3], r[4], r[5], r[6]))
            for r in fr if "galvo" in (r[0] + r[2]).lower() or "target loss" in r[0].lower()]
    a('#table(columns: (16%, 22%, 24%, 14%, 12%, 12%), table.header([Fault reaction], [Origin], [Detection and reaction here], [Worst case], [Deadline], [Requirement]),\n')
    a(",\n".join(body) + ")\n")
    body = ["  " + ", ".join(c(x) for x in (r[0], r[3], r[4]))
            for r in ma if "galvo" in (r[0] + r[1] + r[2]).lower() or "arming" in r[0].lower()]
    a("\n")
    a('#table(columns: (26%, 38%, 36%), table.header([Mode activity], [Worst case], [Limit]),\n')
    a(",\n".join(body) + ")\n")
    a("\n" + md("Validity limits the node applies on reception: " + clean(limits)) + "\n")

    a("== Periods and execution times to be measured on this node (NF-VLT-33)\n")
    a('#table(columns: (24%, 20%, 20%, 36%), table.header([Periodic action], [Period], [Specified WCET], [How it is measured]),\n')
    actions = [
        ("output block (write the DAC samples)", "0.5 ms in the architecture; 0.17 ms per 64-frame period as built",
         "0.25 ms per block", "high-water mark over a 10-minute run under the load hypothesis"),
        ("laser guard poll (kill switch, enable)", "1 ms", "0.05 ms", "high-water mark; enable edge on the analyzer"),
        ("status report", "at least every 50 ms, otherwise per applied target", "0.25 ms", "timestamps in the mirror stream"),
        ("target receive and validation", "one drain per output block", "within the block's 0.25 ms", "receive stamp to accept or reject record"),
        ("clock status poll", "20 ms", "not in the block path", "offset and status age in the health record"),
        ("monitoring and logging push", "status ≤ 20 Hz, health and diagnostics 1/s, events at once, one target_record per target",
         "bounded queue, never waiting", "drop counters and queue depth"),
        ("trace pulse", "per traced boundary", "a few µs, counted inside the stage WCET", "analyzer capture of the pin"),
    ]
    a(",\n".join("  " + ", ".join(c(x) for x in row) for row in actions) + ")\n")

    a("\n== What the node must do to stay inside these budgets\n")
    for item in NODE_DO:
        a("- " + md(item) + "\n")

    a("\n== What the node already meets, measured\n")
    a('#table(columns: (30%, 26%, 44%), table.header([Configuration], [Delay, rate, deadline], [Measured result]),\n')
    a(",\n".join("  " + ", ".join(c(x) for x in row) for row in MEASURED) + ")\n")
    a(md("The known risk behind this table is R-2: " + clean(r2)))
    a("\n")

    # ---- 3 interfaces
    a("\n= Interfaces of the node\n")
    a("== Loop messages the node must speak\n")
    a(md("Transport for every loop message: one UTF-8 JSON object per UDP datagram, at most 1400 bytes, schema "
         "version 1, 64-bit integer clock values as decimal strings, state semantics (only the newest valid copy "
         "counts, no queue, no retransmission, no acknowledgement). Sequence numbers are 32-bit per sender "
         "session; a number is newer than the last if 0 < (n − last) mod 2^32 < 2^31; equal is a duplicate; the "
         "half range is rejected. Every message carries the sender's session id and the setup revision it was "
         "built with.\n"))
    for name in ("Target", "GalvoStatus"):
        rate = ("control node → this node, one per fusion step (every 10 ms) in every operating mode"
                if name == "Target" else
                "this node → control node, with each newly applied target and at least every 50 ms")
        a(f"== {name} — {rate}\n")
        body = ["  " + ", ".join(c(x) for x in r[:3]) for r in msgs[name]]
        a('#table(columns: (22%, 18%, 60%), table.header([Field], [Type], [Range and meaning]),\n')
        a(",\n".join(body) + ")\n")
    a(md("Rejection behaviour, both directions: a message with the wrong format or version, an unknown sender, a "
         "non-finite value, a duplicate, an out-of-order message or a message from before the sender's restart "
         "neither updates the accepted state nor refreshes the target timeout (F-VLT-23). An expired target is "
         "discarded and counted as a miss (F-VLT-22). A missing status for more than 100 ms, or a new session from "
         "this node, is a safety fault at the control node (F-VLT-25).\n"))

    a("== Control interface as implemented today\n")
    a('#table(columns: (20%, 15%, 45%, 20%), table.header([Command], [Direction], [Content], [Rate]),\n')
    a(",\n".join("  " + ", ".join(c(x) for x in row) for row in SOCKET_IFACE) + ")\n")

    a("== Monitoring messages this node pushes to the laptop\n")
    notes = {"status": "content of this node listed below", "health": "loop timing, underrun and drop counters here",
             "diagnostics": "laser state, off-reason and kill state here", "event": "the mode and safety events of F-VLT-29",
             "target_record": "this node's main debugging record: one per target it received",
             "mirror": "the mirror copy of every GalvoStatus this node sends"}
    body = []
    for r in kinds:
        key = r[0].strip("`").split()[0]
        body.append("  " + ", ".join(c(x) for x in (r[0], r[2], r[3], notes.get(key, ""))))
    a('#table(columns: (14%, 22%, 30%, 34%), table.header([Kind], [When and rate], [Used for], [This node]),\n')
    a(",\n".join(body) + ")\n")
    a("\nStatus content of this node:\n")
    body = ["  " + ", ".join(c(x) for x in r[:3]) for r in payload]
    a('#table(columns: (24%, 20%, 56%), table.header([Field], [Type], [Meaning]),\n')
    a(",\n".join(body) + ")\n")

    a("== Signals, pins and hardware seams\n")
    body = ["  " + ", ".join(c(x) for x in row) for row in SIGNALS]
    a('#table(columns: (18%, 8%, 48%, 26%), table.header([Signal], [Direction], [Content], [Rate and status]),\n')
    a(",\n".join(body) + ")\n")

    a("== Sensors and actuators this node is connected to\n")
    body = ["  " + ", ".join(c(x) for x in row) for row in ACTUATORS]
    a('#table(columns: (22%, 62%, 16%), table.header([Element], [Facts], [Requirements]),\n')
    a(",\n".join(body) + ")\n")
    a(md("Open hardware fact behind the angle numbers (OQ-4): " + clean(oq4)) + "\n")

    # ---- 4 platform
    a("\n= Hardware, software platform, toolchain, and how the code gets onto the node\n")
    for row in PLATFORM:
        a("- " + md(f"**{row[0]}.** {row[1]}") + "\n")
    a("\n== Bench setup images\n")
    a(bench_image_block())
    a("\n== Gaps to the deployment and platform requirements\n")
    body = ["  " + ", ".join(c(x) for x in row) for row in PLATFORM_GAPS]
    a('#table(columns: (40%, 28%, 32%), table.header([Gap], [Requirement], [What is needed]),\n')
    a(",\n".join(body) + ")\n")

    # ---- 5 tests
    a("\n= Node test specification\n")
    a(md("Three groups: tests of the node logic (no hardware, against simulators), tests of its inputs and outputs "
         "(on the bench with the real DAC, driver and laser), and timing tests on the target measured with an "
         "instrument that does not depend on the node's own clocks. Every test names the requirement it checks, the "
         "expected result, and how the time is measured. Times on the node are measured twice: from the node's own "
         "timestamps (available in operation) and from the logic analyzer's own crystal, which records the "
         "laser-enable line, the kill-switch contact and this node's trace pins at ≥ 10 MS/s; the analyzer timeline "
         "is aligned to the shared clock by the full-second pulses of all nodes, and the difference between the two "
         "timelines is reported (NF-VLT-29). Faults that must be detected are injected at least 10 times per case.\n"))

    def test_table(title, intro, tests, cols, head):
        a("== " + title + "\n")
        a(md(intro) + "\n")
        a("#table(columns: (" + cols + "), table.header(" + ", ".join("[" + h + "]" for h in head) + "),\n")
        a(",\n".join("  " + ", ".join(c(x) for x in row) for row in tests) + ")\n")

    test_table("Tests of the node logic (no hardware)",
               "Run against the hardware simulators and the control node's scripted targets, with a simulated "
               "shared clock and a simulated monotonic clock. This is the gate that must pass before the node "
               "touches hardware, and it is the gate that a failure found live is turned into (the replay of a "
               "recorded session reproduces the same decision).",
               tests_logic(None), "6%, 24%, 15%, 27%, 28%",
               ["Test", "What is tested", "Requirement", "Expected result", "How the time is measured"])

    test_table("Tests of the inputs and outputs (sensors and actuators)",
               "On the assembled galvo bench: the node, the DAC, the driver and the mirrors, the laser behind its "
               "supply switch, the kill switch, a multimeter and a scope. Times here are electrical times on the "
               "analyzer; positions are measured on the target surface or from the reference installation.",
               tests_io(), "6%, 24%, 15%, 30%, 25%",
               ["Test", "What is tested", "Requirement", "Expected result", "How it is measured"])

    test_table("Timing tests on the target",
               "On the node in its real role, with the load hypothesis applied and monitoring at its maximum, and "
               "with the analyzer on wiring profile A (chain: laser enable, kill switch, control and galvo trace "
               "pins) or profile B (galvo: laser enable, kill switch, control and galvo trace pins, heartbeat, "
               "watchdog feed).",
               tests_timing(), "6%, 22%, 16%, 30%, 26%",
               ["Test", "What is tested", "Requirement", "Expected result", "How the time is measured"])

    a("== Integration tests of the architecture that end at this node\n")
    a(md("Taken from the M3 integration-test plan so that this node's tests line up with the system tests. The "
         "first column is the transaction or fault reaction, the second how it is measured end to end, the third "
         "the faults injected and the expected outcome."))
    a("\n")
    body = ["  " + ", ".join(c(x) for x in r[:3]) for r in integ]
    a('#table(columns: (18%, 36%, 46%), table.header([Transaction or reaction], [End-to-end measurement], [Faults injected and expected outcome]),\n')
    a(",\n".join(body) + ")\n")

    # ---- 6 stubs
    a("\n= Stubs and simulators that let this node be tested alone\n")
    a(md("Two kinds, named by what they replace: a *hardware simulator* replaces one driver inside this node so "
         "the node runs on a machine with no DAC, no laser and no scope; a *node simulator* replaces a peer at the "
         "network boundary and speaks the real protocol. Simulators never drive a laser. Production code never "
         "imports a simulator: the node main is handed the real driver or its simulator.\n"))
    body = ["  " + ", ".join(c(x) for x in row) for row in STUBS]
    a('#table(columns: (20%, 16%, 34%, 18%, 12%), table.header([Stub or simulator], [Replaces], [What it does and records], [Requirement], [Status]),\n')
    a(",\n".join(body) + ")\n")
    a(md("With these, the node runs its full test specification with no galvo, no DAC, no laser and no peer node: "
         "scripted targets from the control node simulator, decisions and outputs recorded by the three hardware "
         "simulators, a simulated clock that can step or lose synchronization, and a fault schedule. The node's "
         "own deliverable to the other teams is its node simulator, so that the control node can be tested while "
         "this node is still being built (NF-VLT-31)."))
    a("\n")

    # ---- 7 open points
    a("\n= Open points and risks of this node\n")
    a(md("Owners are roles, never names. Every point names what it blocks."))
    a("\n")
    body = ["  " + ", ".join(c(x) for x in row) for row in open_points(text)]
    a('#table(columns: (6%, 46%, 20%, 28%), table.header([ID], [Open point or risk], [Owner], [Blocks]),\n')
    a(",\n".join(body) + ")\n")

    a("\n== The node team's contract, as agreed\n")
    body = ["  " + ", ".join(c(x) for x in r[:2]) for r in contract]
    a('#table(columns: (22%, 78%), table.header([Item], [Contract]),\n')
    a(",\n".join(body) + ")\n")

    if "A-3" in fin:
        a(md("Consistency findings that this node carries: " +
             "; ".join(clean(fin[k][0]) + " — " + clean(fin[k][4]) for k in ("A-2", "A-3", "A-6") if k in fin)) + "\n")
    return "".join(p)


def escape_quotes(doc: str) -> str:
    """Typst pairs typographic quotes; escape every apostrophe in the content so a lone one
    cannot open a quote group. String literals (#raw("..")) are left alone."""
    out = []
    for part in re.split(r'(#raw\("[^"]*"\))', doc):
        out.append(part if part.startswith("#raw(") else re.sub(r"[’‘']", lambda m: "\\’", part))
    return "".join(out)


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    typ = OUT_DIR / f"{STEM}.typ"
    typ.write_text(escape_quotes(build()), encoding="utf-8")
    pdf = OUT_DIR / f"{STEM}.pdf"
    res = subprocess.run(
        [
            "typst",
            "compile",
            "--ignore-system-fonts",
            "--root",
            str(HERE),
            str(typ),
            str(pdf),
        ]
    )
    if res.returncode == 0:
        print(pdf)
    return res.returncode


if __name__ == "__main__":
    sys.exit(main())
