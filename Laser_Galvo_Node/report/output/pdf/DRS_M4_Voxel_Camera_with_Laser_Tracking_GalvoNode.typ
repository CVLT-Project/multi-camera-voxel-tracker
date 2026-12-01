
#set document(title: "DRS M4 — Voxel Camera with Laser Tracking — galvo node", author: "Voxel Camera with Laser Tracking")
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
    Voxel Camera with Laser Tracking #h(1fr) M4 · galvo node
    #v(-4pt) #line(length: 100%, stroke: 0.4pt + luma(180)) ] },
  footer: context { if here().page() > 1 [
    #set text(size: 8pt, fill: luma(90))
    1 December 2026 #h(1fr) #counter(page).display("1 / 1", both: true) ] })

#let req(id, body, acc) = block(breakable: true, width: 100%, inset: (y: 3.5pt),
  stroke: (bottom: 0.4pt + luma(200)))[
  #grid(columns: (21mm, 1fr), column-gutter: 3mm,
    text(weight: "bold", id),
    [#body
     #block(above: 0.4em)[#text(fill: luma(70))[_Acceptance._ #acc]]])]


#v(50mm)
#text(size: 24pt, weight: "bold")[Voxel Camera with Laser Tracking]
#v(4mm)
#text(size: 15pt)[Milestone M4 — node report: the galvo node]
#v(9mm)
#text(size: 12pt)[Team: Voxel Camera with Laser Tracking \ Milestone: M4 \ Date: 1 December 2026]
#v(6mm)
#text(size: 11pt)[Owner of this node: laser team]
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
#text(size: 8.5pt, fill: luma(70))[\[L\] \= lecture slides "Distributed Real-Time Systems", winter term 2026, 308 pages; "p." is the PDF page number. Requirement IDs (F-VLT-n, NF-VLT-n), decisions (ADR-VLT-n),
open questions (OQ-n), consistency findings (A-n) and known risks (R-n) are those of the approved M2 and M3
reports of this team. Transactions are T1, T3, T6 and T8 as defined there.]
#pagebreak()
= The node and its role
The galvo node is the actuator node of the system. It receives the commanded aim from the control node, turns the commanded cube point into mirror angles and DAC sample values through the galvo calibration, writes the analog X\/Y signals to the galvo driver through a PCM5102A I2S stereo DAC, and switches the laser\’s supply. It is the only node that touches the actuator, so it owns the actuator\’s ground state (laser off, mirrors at centre), the local rules that switch the laser off without waiting for another node, and the reported evidence of what the actuator actually did.
Transactions it takes part in (M3): #box[T1]; tracking (its stages are reception of the target until the placement time, and the analog output with mirror settling), #box[T3]; unsafe-condition shutdown and #box[T6]; effect supervision (a laser-off target acts on its reception, followed by the enable output), #box[T8]; kill switch (its part is sensing the switch, blocking the arming epoch and reporting the state; the supply cut itself is hardware). Fault reactions whose detection or reaction lives in this node: target loss, local galvo fault (output stream interrupted, galvo restart), galvo hang, sync loss on the galvo node. Mode activities it executes under the control node\’s orders: the arming check points and the galvo scan grid are projected by this node (message #raw("Target"); with purpose CHECK and SCAN).
It never changes the operating mode and never arms itself: it accepts laser-on only for an arming epoch newer than the one it blocked after a local safety fault or a new control session (#box[F-VLT-21];).

== Transactions, fault reactions and mode activities with this node\’s part
#table(columns: (26%, 20%, 28%, 26%), table.header([Transaction and class], [This node\’s stages], [End to end], [Independent check]),
  [#strong[#box[T1];]; — tracking — firm, p99 ≤ 45 ms from the physical change of the ball\’s motion (#box[NF-VLT-18];)], [stage 6 (transmission), stage 7 (reception), stage 8 (output)], [#strong[41 ms]; of 45 ms, slack #strong[4 ms];], [independent measurement, 10-min run (S8)],
  [#strong[#box[T3];]; — unsafe-condition shutdown — hard, 100 ms from the physical event (#box[NF-VLT-26];)], [stage 6 (transmission), stage 7 (reception), stage 8 (output)], [#strong[46.5 ms]; of 100 ms, slack #strong[53.5 ms];], [independent measurement (S8)],
  [#strong[#box[T6];]; — effect supervision — hard, 600 ms from the physical misaim (#box[NF-VLT-26];, #box[F-VLT-26];)], [stage 5 (transmission), stage 6 (reception), stage 7 (output)], [#strong[535.5 ms]; of 600 ms, slack #strong[64.5 ms];], [independent measurement, ≥ 10 injections (S8)],
  [#strong[#box[T8];]; — kill switch — firm, 100 ms from the press to the safe state (#box[NF-VLT-26];, #box[F-VLT-30];)], [stage 1 (input), stage 2 (action), stage 3 (transmission)], [#strong[14.5 ms]; of 100 ms, slack #strong[85.5 ms];], [log against the press (S3\/S8)])

Fault reactions that this node detects or executes:
#table(columns: (24%, 30%, 20%, 26%), table.header([Fault reaction], [Reaction in this node], [Worst case], [Requirement]),
  [target loss], [TargetGuard, local monotonic timeout 100 ms], [100 + 0.5 + 1 + 8 \= #strong[109.5 ms];], [#box[F-VLT-10];],
  [local galvo fault: output stream interrupted], [next block write], [0.5 + 1 + 8 \= #strong[9.5 ms];], [#box[F-VLT-15];],
  [local galvo fault: galvo restart], [hardware: enable pin pulled down during reset and boot; control sees the new session], [#strong[\< 1 ms]; (laser), 61 ms (safe state)], [#box[F-VLT-25];, #box[NF-VLT-25];],
  [galvo hang], [LaserGuard: heartbeat older than 20 ms; backstop: on-chip watchdog, no feed for 1 s], [20 + 1 + 8 \= #strong[29 ms];; backstop ≤ #strong[1 s];], [#box[NF-VLT-30];],
  [sync loss on the galvo node], [ClockStatus poll every 20 ms], [20 + 0.5 + 9 \= #strong[29.5 ms];], [#box[F-VLT-20];])

Mode activities the node executes under the control node\’s orders:
#table(columns: (20%, 40%, 18%, 22%), table.header([Mode activity], [Composition here], [Worst case], [Limit]),
  [arming check], [3 points × ≤ 250 ms (settle 5 ms, spot seen by ≥ 2 cameras in ≥ 2 frames, 5 mm check); laser off on failure 10 ms], [#strong[760 ms];], [1 s (#box[F-VLT-31];)],
  [galvo scan], [75 points (25 per plane: floor and two far walls) × ≤ 250 ms + fit ≤ 2 s; laser off 10 ms], [#strong[≈ 21 s];], [60 s per attempt (#box[F-VLT-13];)])

== Behaviour the architecture requires of this node
#table(columns: (18%, 62%, 20%), table.header([Area], [Required behaviour], [Requirements]),
  [Target acceptance], [accept a target only if schema-, session-, sequence-, setup- and value-valid, transport age ≤ 5 ms and not expired; hold current and next; no fresh valid target for 100 ms on the local monotonic clock means timed out; a laser-off target acts on reception, not at its placement time.], [#box[F-VLT-5];, #box[F-VLT-10];, #box[F-VLT-22];, #box[F-VLT-23];],
  [Laser decision], [on only if the current target asks for it, its arm epoch is newer than the blocked epoch of the current control session, the node is synced, the kill switch is released, the output stream is healthy and the dry run is not laser-disabled; every local safety fault blocks the current epoch; the reason for laser-off is kept and reported.], [#box[F-VLT-8];, #box[F-VLT-20];, #box[F-VLT-21];, #box[F-VLT-30];, #box[F-VLT-33];],
  [Output stream], [write the DAC stream in blocks of 0.5 ms (24 frames at 48 kHz), compute each block\’s play time and interpolate the aim per sample (p + v·dt + ½a·dt²) clamped to the cube; no valid target means centre; an underrun or write error makes the stream unhealthy for at least one block and switches the laser off.], [#box[F-VLT-5];, #box[F-VLT-9];, #box[F-VLT-15];, #box[ADR-VLT-023];],
  [Laser guard], [a separate RT process that is the only owner of the laser-enable pin and the kill-switch sense: 1 ms poll, first pressed edge counts at once, release debounced 20 ms, open wire reads as pressed; enable \= request and output-loop heartbeat not older than 20 ms and not killed.], [#box[F-VLT-15];, #box[F-VLT-30];],
  [Watchdog], [on-chip watchdog with 1 s timeout, fed by the output loop only while the laser guard heartbeat is fresh, so a hang of either process stops the feeding; magic close disabled.], [#box[NF-VLT-30];, #box[ADR-VLT-010];],
  [Status reporting], [GalvoStatus with each newly applied target and at least every 50 ms, carrying the actual laser state, its off-reason, the kill-switch state, the applied target sequence, the apply time and the last laser transition time; a new session id per start.], [#box[F-VLT-25];, #box[F-VLT-16];],
  [Ground state and shutdown], [start with enable low and the DAC at centre, unarmed, no history; controlled shutdown switches the laser off and centres the mirrors before the process stops.], [#box[F-VLT-28];, #box[F-VLT-15];],
  [Model], [cube point ↔ mirror angles ↔ DAC samples, the cube\’s angle envelope, the beam line, and the fit from scan points; the model is delivered to the control team.], [#box[F-VLT-5];, #box[F-VLT-6];, #box[F-VLT-9];, #box[F-VLT-13];, #box[NF-VLT-32];],
  [Trace pulses], [a pulse at the moment a target is applied, plus the full-second mark of the shared clock; for the safety wiring profile two more pins: laser guard heartbeat and watchdog feed.], [#box[NF-VLT-29];, #box[NF-VLT-5];],
  [Monitoring], [push status ≤ 20 Hz, health and diagnostics every 1 s, events at once, one target\_record per received target, and the mirror copy of every GalvoStatus it sends.], [#box[F-VLT-29];, #box[F-VLT-34];, #box[F-VLT-37];, #box[F-VLT-39];])

== Status on this branch
The node exists as working software on this branch: it drives the DAC and the laser on a real bench and measures its own timing. The table says what of the required behaviour it provides today. Every gap is listed with an owner in the last section.
#table(columns: (14%, 40%, 10%, 36%), table.header([Area], [What the node does today], [Status], [Gap to the required behaviour]),
  [Node host], [Raspberry Pi 4 Model B is the current bench\/node host; the Raspberry Pi 3 named by #box[NF-VLT-15]; is off the table.], [partial], [the architecture names Pi 3 as given hardware, so the change to Pi 4 needs a recorded deviation or a requirement update (O-16).],
  [Output stream], [Continuous stereo S16\_LE stream to the PCM5102A through ALSA at 384 kHz with 64-frame periods and a 2-period ring: 6000 setpoint slots\/s, 0.33 ms setpoint-to-analog delay. Every period is an integer ramp from the last emitted sample to the current setpoint, so the DAC never sees a step; after a short write the ramp continues from the sample that actually went out. Card is chosen by name, not index.], [built], [exceeds the 0.5 ms block rate; the interpolation is a ramp to the setpoint, not p + v·dt + ½a·dt² against a placement time (#box[F-VLT-5];, stage 7 of #box[T1];).],
  [Aim mapping], [normalized field −1.0 … +1.0 scaled linearly to i16 on two channels; no cube coordinates, no galvo model, no clamping to the cube volume.], [partial], [GalvoModel and the cube envelope of #box[F-VLT-9]; are missing; the field-to-mount orientation is measured and fixed in the scripts (#box[F-VLT-5];).],
  [Laser output], [digital line on one GPIO driven by a single clock thread; an edge is dated when its command arrives and applied at that deadline, spaced by the ring delay so that light and position land together; edges expire in order, coalesced to the newest state, queue capped at 4096.], [partial], [the dated edge is the same mechanism M3 needs for placement-time accuracy, but there is no enable\/kill logic, no heartbeat rule and no laser-off reason (#box[F-VLT-15];, #box[F-VLT-30];).],
  [Fail-safe], [the pin is parked low on Ctrl+C, SIGTERM, panic and normal exit; the stream holds the last setpoint when nothing arrives.], [missing], [no target timeout, no heartbeat, no on-chip watchdog, no pull-down on the enable line, and the node\’s own note \’no watchdog and no fail-safe path, by design\’ contradicts #box[F-VLT-10];, #box[F-VLT-15];, #box[NF-VLT-25]; and #box[NF-VLT-30];.],
  [Safety inputs], [none: the kill switch is a physical button in the laser supply.], [partial], [#box[NF-VLT-3]; is met by hardware; #box[F-VLT-30]; (sense, report, broken-wire-reads-as-pressed) and #box[T8]; stages 1-2 are not implemented.],
  [Node protocol], [line protocol on a Unix domain socket: SET, GET, DELAY; values clamped, malformed lines dropped; one thread per connection.], [partial], [not the M3 contract: no Target, no GalvoStatus, no UDP, no session, sequence, setup revision, arming epoch or validity stamps (#box[F-VLT-22];, #box[F-VLT-23];, #box[F-VLT-24];, #box[F-VLT-25];).],
  [Time base], [local wall-clock and monotonic timers only; laser edge spacing is read from the ring the driver agreed to.], [missing], [no PTP participation, so the node has no shared clock and cannot place a spot at a shared-clock time (#box[F-VLT-18];, #box[F-VLT-20];, #box[NF-VLT-5];).],
  [Status and monitoring], [GET answers the held setpoint; DELAY answers and sets the edge spacing live; the startup log reports the card, rate, period, ring and scheduling actually obtained.], [partial], [no GalvoStatus, no health or diagnostics push, no mirror stream, no trace pins (#box[F-VLT-25];, #box[F-VLT-34];, #box[F-VLT-37];, #box[NF-VLT-29];).],
  [Autostart and delivery], [rsync of the sources plus a release build on the target host, systemd user service enabled with linger, retried when the audio card appears late; survives reboot without a login.], [built], [no node image or one-script setup yet (#box[NF-VLT-13];, #box[NF-VLT-28];).],
  [Tests], [17 unit tests in the source file (ramp arithmetic, packing and clamping, edge scheduling, delay rules), three Python suites (57, 34 and 28 checks) for the drawing-to-field mapping and the mouse driver, plus shell benches that need the hardware.], [built], [covers the arithmetic that cannot be seen on a multimeter; the acceptance and timing tests of section 5 are still to be written.])

== Requirements this node serves
Texts and acceptance criteria are repeated here from the approved requirement set so that this report stands on its own. The first table holds the requirements whose acceptance depends on this node alone; the second lists the requirements this node shares with other nodes and what its part is.
#req("F-VLT-5", [The galvo node points the beam at each commanded cube point using the galvo calibration and places the spot at the time requested by the control node. Between two targets it keeps following the motion predicted by the control node. It never uses a target after the target\’s validity has expired (#box[ADR-VLT-009];).], [Laser aimed at 9 known cube points: the spot lands within 5 mm of each. Replay of a target stream with known motion: between targets the output follows the predicted motion within 0.5 mm; the first output of each target is applied within 1 ms of its requested time; an expired target is never applied.])
#req("F-VLT-9", [The galvo node clamps every aim to the cube volume, regardless of the target it receives.], [Targets outside the cube (incl. NaN, ±∞, far out of range): the commanded mirror angles never leave the cube\’s angle envelope; NaN\/∞ targets switch the laser off.])
#req("F-VLT-10", [The galvo node switches the laser off when it has not received a fresh valid target for 100 ms, measured with its local clock.], [Stop the control node or unplug its cable while tracking: laser off ≤ 100 ms + 10 ms after the last target (laser-enable line on the logic analyzer). Invalid messages do not restart the timeout.])
#req("F-VLT-15", [The galvo node drives the galvo driver\’s X\/Y inputs within the driver\’s input specification, through the converter board (PCM5102A I2S DAC, given hardware, #box[ADR-VLT-015];). From power-up, after a galvo node reset and whenever its output stops, the output holds the mirrors at the centre. If the output stream is interrupted (e.g. the output buffer runs empty), the galvo node switches the laser off within 100 ms. A broken link to the converter board isn\’t checked separately and can\’t be read back: it is detected only when it produces an effect that #box[F-VLT-26]; or #box[F-VLT-42]; detects; a fault without such an effect has no guaranteed detection time (#box[ADR-VLT-015\/018];).], [Full-range X\/Y sweep measured at the driver input stays within the driver\’s specified range and covers the cube\’s angle envelope. Power-cycling the galvo node keeps the driver input at the centre value throughout boot (scope trace); unplugging the I2S clock puts the mirrors at the centre. Starving the output stream (test profile): laser off within 100 ms (laser-enable line). Unplugging the I2S data line while armed, in a scene where this produces a persistent aiming error \> 50 mm or loss of the measurable spot: laser off and alarm within 600 ms from the origin stated in #box[F-VLT-26\/42];, with the time of the electrical fault recorded separately. A fault without such an effect is recorded as outside the detection guarantee. (open: #box[OQ-4];)])
#req("F-VLT-19", [If the galvo set contains its own pattern player, it is disabled or bypassed so that only the galvo node drives the mirrors. (The given set lists only galvo and driver, #box[ADR-VLT-015];; on the bench no pattern board is in the chain.)], [With the galvo node stopped, the mirrors don\’t move and no pattern is projected.])
#req("F-VLT-25", [The control node knows the actual laser state and the reason for laser-off, as reported by the galvo node, within 50 ms of every change and at least every 50 ms. It uses the actual state, not its own command, for #box[F-VLT-16]; and hit counting. When the galvo node restarts, the control node enters the safe state, so a restarted galvo node never switches the laser on without re-arming.], [Restart the galvo node while armed and tracking: laser stays off until re-armed; the display shows the galvo restart. Force each laser-off reason: reported within 50 ms. Stop the status reports: control node enters the safe state within 100 ms + 10 ms.])
#req("F-VLT-28", [The nodes can be powered and started in any order. Each node starts in a defined ground state: laser off, mirrors at centre, unarmed, no ball state, no history from a previous session. Start-up has two budgets (#box[ADR-VLT-017];). #emph[Start]; (laser off: configuration, clock synchronization, camera calibration) ends within 60 s after the software of the last node has started; when a valid galvo calibration is stored, the system is then "ready to arm" without manual sequencing. Without one, the galvo scan (#box[F-VLT-13];) follows, and "ready to arm" is reached when a scan succeeds: within 60 s plus 60 s per scan attempt (at most 2 attempts). If both attempts fail, the system ends in the safe state with the laser off and a diagnostic (#box[F-VLT-13];) within the same bound. These bounds hold for a healthy start; while the kill switch is held or a fault prevents calibration, the system stays unarmed with a diagnostic instead. During start-up the laser is on only while that scan runs (#box[F-VLT-8];). A controlled shutdown switches the laser off and centres the mirrors before the galvo node stops.], [Power up the five nodes in three different orders with a valid galvo calibration stored: ready to arm in every case within 60 s after the last node is up; laser off throughout (laser-enable line). Power up without a galvo calibration: the laser is on only while the scan runs (laser-enable line against log), and ready to arm within 120 s after the last node is up when the first scan succeeds. First scan forced to fail, second succeeds: ready to arm within 180 s. Both scans forced to fail: safe state, laser off and diagnostic within 180 s, no third scan. Documented shutdown: laser off before the mirrors stop being driven.])
#req("F-VLT-30", [Software senses the kill switch (galvo node) and reports it; a broken sense wire reads as pressed. Pressing the kill switch puts the system into the safe state within 100 ms (#box[ADR-VLT-007];). The kill switch is the operator\’s only physical control: pressing it disarms, and releasing it allows re-arming per #box[F-VLT-35]; (#box[ADR-VLT-013];). The supply interruption itself stays independent of software (#box[NF-VLT-3];).], [Press the kill switch during tracking: laser off immediately (hardware), display shows it within 100 ms, safe state; release: laser stays off until the control node re-arms after the 2 s hold-off. Unplug the sense wire: reported as pressed.])
#req("F-VLT-33", [Two dry-run modes are set in the configuration. In #emph[laser disabled];, the whole loop runs and the mirrors move, but the laser stays off. In #emph[galvo disabled];, only tracking and monitoring run, with no galvo output. The display shows the active mode.], [In each mode a full run produces tracking and monitoring data; the laser-enable line stays low; in #emph[galvo disabled]; the galvo output stays at centre.])
#req("NF-VLT-16", [The galvo node switches the laser on and off in software by switching the laser\’s supply (the given module has no TTL input, #box[ADR-VLT-015];). The laser housing is at supply potential, so the laser is mounted electrically insulated.], [Galvo node toggles the laser 10 × per second for 10 s; the logic analyzer on the enable line and the camera images confirm every transition. Insulation check: no continuity between the laser housing and the mounting frame.])
#req("NF-VLT-25", [#strong[Fail-safe laser enable.]; The laser emits only while the galvo node actively drives its enable signal. An unpowered, booting, rebooting or crashed galvo node, a broken enable wire or a floating input all leave the laser off, by hardware design.], [With the laser supply on and the kill switch closed: power the galvo node off, reboot it, kill the galvo process, unplug the enable wire — the enable line on the logic analyzer stays low and no spot is seen in any camera image, in every case, including during the whole boot.])
#req("NF-VLT-30", [If the galvo node\’s output loop stops (software hang), the laser goes off within 1 s in total (fault reaction #emph[galvo hang];, including reset and laser disable), by the Pi\’s on-chip watchdog fed by the output loop (sponsor, #box[ADR-VLT-010];). The reset switches the laser off by #box[NF-VLT-25];, and the node reboots into the ground state (#box[F-VLT-28];).], [Freeze the galvo output loop (SIGSTOP) while the laser is on: the laser-enable line on the logic analyzer goes low within 1 s of the hang, including the reset; the node reboots into the ground state.])
#req("NF-VLT-32", [#strong[Physical layout for measurable hits];. The galvo is placed so that, throughout the operating envelope (#box[NF-VLT-1];), every pair of cameras includes at least one camera that sees the spot on the ball. The floor and walls used by the galvo scan and the arming check (#box[F-VLT-13\/31];) are each visible to at least two cameras and don\’t block any camera\’s view of the tracking volume. Seen from the galvo, the whole cube lies within the usable optical scan angle with ≥ 10 % margin. The usable angle depends on the DAC level, the driver gain and any amplifier (#box[ADR-VLT-015];, #box[OQ-4];).], [On the reference data set (#box[NF-VLT-21];): for every camera pair, at least one camera of the pair sees the spot in ≥ 95 % of the frames of the swinging runs with the spot on the ball. Every scan point of #box[F-VLT-13]; is seen by ≥ 2 cameras. Commanding the cube\’s corners: every corner is reached with the DAC output ≤ 90 % of its full scale.])

Shared requirements and this node\’s part:
#table(columns: (18%, 82%), table.header([Requirement], [This node contributes]),
  [#box[F-VLT-8];], [laser off at start-up, at a galvo-node restart, when not armed and without a valid ball state — the node enforces this locally (#box[F-VLT-21]; epoch block) and reports it (#box[F-VLT-25];).],
  [#box[F-VLT-13];], [the galvo scan: the node projects the grid points and keeps commanded angles inside the cube; the scan logic and the model fit belong to the control node.],
  [#box[F-VLT-20];], [the node uses targets and switches the laser on only while its own clock is synchronized within 0.5 ms.],
  [#box[F-VLT-21];], [the node refuses to switch the laser on after a local safety fault until it has seen a newer arming epoch, even if status reports were lost.],
  [#box[F-VLT-22];], [the node checks the target\’s validity, transport age and source age on reception.],
  [#box[F-VLT-23];], [the node rejects malformed, duplicate, out-of-order and pre-restart messages and does not refresh its target timeout with them.],
  [#box[F-VLT-24];], [the node accepts only targets whose setup revision matches its own validated setup.],
  [#box[F-VLT-29];], [the node logs every mode and safety transition with the shared and its local time.],
  [#box[F-VLT-31];], [the arming-check points are projected by this node; the measurement and the decision belong to the control node.],
  [#box[F-VLT-42];], [the node\’s laser state is what the control node\’s spot watchdog is timed against; the node must report the actual state and its change time.],
  [#box[NF-VLT-3];], [physical kill switch cutting the laser supply independent of software (hardware).],
  [#box[NF-VLT-5];], [the node keeps within 0.5 ms of the shared clock; its trace pulses carry the full-second marks that measure the precision independently.],
  [#box[NF-VLT-10];], [no network command arms, disarms or changes the running loop; administration is key-only SSH and configuration changes take effect at restart.],
  [#box[NF-VLT-13];], [the node is set up reproducibly from the repository by a script; its code has automated tests.],
  [#box[NF-VLT-15];], [the current node host is a Raspberry Pi 4 on the wired demo switch; M3 names Pi 3, and the Pi 3 is no longer used (open: O-16).],
  [#box[NF-VLT-19];], [the node stays within 75 % average CPU and 50 % RAM during a run.],
  [#box[NF-VLT-23];], [fault hypothesis: this node is a fault-containment region; its restart, hung output and interrupted stream are detected and turned into the safe state.],
  [#box[NF-VLT-26];], [deadline classes of the transactions and fault reactions that end at the actuator.],
  [#box[NF-VLT-27];], [state semantics: only the newest valid target is used, never queued; the node\’s channel is 100 targets\/s of ≤ 600 B.],
  [#box[NF-VLT-28];], [minimal node image, no desktop, no Wi-Fi, no other time service than PTP.],
  [#box[NF-VLT-29];], [independent timing measurement of every chain that ends at the laser-enable line, with trace pins and the logic analyzer.],
  [#box[NF-VLT-33];], [every periodic action of the node has a specified period and a measured WCET.],
  [#box[NF-VLT-34];], [the reaction-matrix rows detected or executed by this node.],
  [#box[NF-VLT-35];], [galvo placement ≤ 5 mm (p99) is this node\’s share of the combined error budget.])

= Timing budget of the node
The budgets are the stage budgets of the M3 transactions. A stage carries its period, its worst-case execution time (WCET, computation on the node, measured as a high-water mark on the target) and its worst-case total contribution including waiting and physical delay. The node owns the stages below; the end-to-end rows are repeated so that the node\’s share is visible against the whole deadline.
== T1 — tracking — firm, p99 ≤ 45 ms from the physical change of the ball\’s motion (NF-VLT-18)
End to end #strong[41 ms]; of 45 ms, slack #strong[4 ms];; measured independently by independent measurement, 10-min run (S8). Stages of this node (period, worst-case execution time and worst-case total contribution):
#table(columns: (17%, 22%, 9%, 11%, 11%, 15%, 15%), table.header([Stage], [What happens], [Period], [WCET], [Worst case], [Error handling], [Check]),
  [#strong[6]; transmission: control → galvo, UDP state message], [], [10 ms], [—], [#strong[1 ms];], [lost → previous target until its expiry, then laser off; 100 ms → fault reaction #emph[target loss];], [integration test (S3)],
  [#strong[7]; reception: galvo node: TargetGuard, OutputStream], [wait until t\_place \= fusion step + 5 ms; samples are written ahead by the ALSA delay so they play at t\_place], [output block 0.5 ms], [#strong[0.25 ms]; per block], [#strong[3 ms];], [expired → not used, counts as a miss], [SimOutputStream (S3), chain stats],
  [#strong[8]; output: DAC → driver → mirrors], [analog output, mirror step and settling to the aim ("spot placed")], [—], [— (hardware)], [#strong[1 ms];], [— (actuator)], [stage budget; galvo trace pulse at apply on the logic analyzer (#box[NF-VLT-29];, S8)])
== T3 — unsafe-condition shutdown — hard, 100 ms from the physical event (NF-VLT-26)
End to end #strong[46.5 ms]; of 100 ms, slack #strong[53.5 ms];; measured independently by independent measurement (S8). Stages of this node (period, worst-case execution time and worst-case total contribution):
#table(columns: (17%, 22%, 9%, 11%, 11%, 15%, 15%), table.header([Stage], [What happens], [Period], [WCET], [Worst case], [Error handling], [Check]),
  [#strong[6]; transmission: control → galvo], [], [10 ms], [—], [#strong[1 ms];], [lost → fault reaction #emph[target loss];], [integration test],
  [#strong[7]; reception: galvo node: TargetGuard, LaserPolicy], [a laser-off Target acts #strong[on reception];, in the next output block (not at t\_place)], [0.5 ms], [#strong[0.25 ms];], [#strong[0.5 ms];], [—], [SimGpio (S3)],
  [#strong[8]; output: LaserGuard → enable GPIO → laser supply], [LaserGuard poll, enable low, supply switch-off and laser decay], [1 ms], [#strong[0.05 ms];], [1 + 8 \= #strong[9 ms];], [—], [laser-enable edge on the logic analyzer (S3\/S8); switch-off delay estimated (#box[A-3];)])
== T6 — effect supervision — hard, 600 ms from the physical misaim (NF-VLT-26, F-VLT-26)
End to end #strong[535.5 ms]; of 600 ms, slack #strong[64.5 ms];; measured independently by independent measurement, ≥ 10 injections (S8). Stages of this node (period, worst-case execution time and worst-case total contribution):
#table(columns: (17%, 22%, 9%, 11%, 11%, 15%, 15%), table.header([Stage], [What happens], [Period], [WCET], [Worst case], [Error handling], [Check]),
  [#strong[5]; transmission: control → galvo], [], [10 ms], [—], [#strong[1 ms];], [lost → #emph[target loss];], [integration test],
  [#strong[6]; reception: galvo node], [acts on reception], [0.5 ms], [#strong[0.25 ms];], [#strong[0.5 ms];], [—], [SimGpio],
  [#strong[7]; output: LaserGuard → laser supply], [], [1 ms], [#strong[0.05 ms];], [#strong[9 ms];], [—], [laser-enable edge on the logic analyzer])
== T8 — kill switch — firm, 100 ms from the press to the safe state (NF-VLT-26, F-VLT-30)
End to end #strong[14.5 ms]; of 100 ms, slack #strong[85.5 ms];; measured independently by log against the press (S3\/S8). Stages of this node (period, worst-case execution time and worst-case total contribution):
#table(columns: (17%, 22%, 9%, 11%, 11%, 15%, 15%), table.header([Stage], [What happens], [Period], [WCET], [Worst case], [Error handling], [Check]),
  [#strong[1]; input: switch → sense GPIO → LaserGuard], [poll every 1 ms; the first "pressed" edge counts at once (only the release is debounced, 20 ms stable); open wire \= pressed], [1 ms], [#strong[0.05 ms];], [#strong[1 ms];], [—], [SimGpio (S3), scope],
  [#strong[2]; action: galvo node: LaserPolicy, GalvoNode], [block the current epoch; GalvoStatus with #raw("kill_switch_pressed"); in the next block], [0.5 ms], [#strong[0.25 ms];], [#strong[0.5 ms];], [—], [SimGpio],
  [#strong[3]; transmission: galvo → control, GalvoStatus], [], [≤ 50 ms or at once], [—], [#strong[1 ms];], [lost → the next status (≤ 50 ms)], [integration test])
== Fault reactions and mode activities: the numbers
#table(columns: (16%, 22%, 24%, 14%, 12%, 12%), table.header([Fault reaction], [Origin], [Detection and reaction here], [Worst case], [Deadline], [Requirement]),
  [target loss], [last fresh valid target received by the galvo node], [laser off, epoch blocked], [100 + 0.5 + 1 + 8 \= #strong[109.5 ms];], [110 ms (hard) — slack 0.5 ms, depends on the switch-off delay (#box[A-3];)], [#box[F-VLT-10];],
  [local galvo fault: output stream interrupted], [ALSA underrun], [laser off, epoch blocked], [0.5 + 1 + 8 \= #strong[9.5 ms];], [100 ms (hard)], [#box[F-VLT-15];],
  [local galvo fault: galvo restart], [reset of the galvo node], [laser off at once (#box[NF-VLT-25];); control → SAFE ≤ 50 + 11 ms], [#strong[\< 1 ms]; (laser), 61 ms (safe state)], [100 ms (hard)], [#box[F-VLT-25];, #box[NF-VLT-25];],
  [galvo hang], [output loop stops], [enable low; backstop: SoC reset], [20 + 1 + 8 \= #strong[29 ms];; backstop ≤ #strong[1 s];], [1 s (hard)], [#box[NF-VLT-30];],
  [sync loss on the galvo node], [the galvo node\’s offset crosses 0.5 ms], [LaserPolicy: laser off, epoch blocked], [20 + 0.5 + 9 \= #strong[29.5 ms];], [100 ms (hard)], [#box[F-VLT-20];])

#table(columns: (26%, 38%, 36%), table.header([Mode activity], [Worst case], [Limit]),
  [arming check], [#strong[760 ms];], [1 s (#box[F-VLT-31];)],
  [galvo scan], [#strong[≈ 21 s];], [60 s per attempt (#box[F-VLT-13];)])

Validity limits the node applies on reception: Fusion period 10 ms, placement 5 ms after the fusion step; frame rate ≥ 80 fps, free-running; observation age ≤ 25 ms; exposure skew ≤ 20 ms; prediction horizon ≤ 45 ms; target transport age ≤ 5 ms; oldest source to target use ≤ 45 ms (Gate 2, follows from the target expiry of #box[A-1];); target expiry min(t\_place + fusion period + g, oldest source + prediction horizon), exclusive (finding #box[A-1];); sync-status age ≤ 100 ms, polled every 20 ms; future-timestamp tolerance 2 ms; galvo interpolation period ≤ 0.5 ms.
== Periods and execution times to be measured on this node (NF-VLT-33)
#table(columns: (24%, 20%, 20%, 36%), table.header([Periodic action], [Period], [Specified WCET], [How it is measured]),
  [output block (write the DAC samples)], [0.5 ms in the architecture; 0.17 ms per 64-frame period as built], [0.25 ms per block], [high-water mark over a 10-minute run under the load hypothesis],
  [laser guard poll (kill switch, enable)], [1 ms], [0.05 ms], [high-water mark; enable edge on the analyzer],
  [status report], [at least every 50 ms, otherwise per applied target], [0.25 ms], [timestamps in the mirror stream],
  [target receive and validation], [one drain per output block], [within the block\’s 0.25 ms], [receive stamp to accept or reject record],
  [clock status poll], [20 ms], [not in the block path], [offset and status age in the health record],
  [monitoring and logging push], [status ≤ 20 Hz, health and diagnostics 1\/s, events at once, one target\_record per target], [bounded queue, never waiting], [drop counters and queue depth],
  [trace pulse], [per traced boundary], [a few µs, counted inside the stage WCET], [analyzer capture of the pin])

== What the node must do to stay inside these budgets
- Serve every output block inside its 0.5 ms period and its 0.25 ms WCET: the writer is paced by the ALSA device itself (it blocks in the write and lets the kernel pace it), does no allocation, no parsing and no logging in the block path, and its threads run at real-time priority so ordinary load cannot hold it off its deadline (#box[NF-VLT-33];, #box[R-2];).
- Take only the newest valid target and never queue: the link is drained non-blocking once per block, invalid and expired targets are counted and dropped, so latency does not grow with load (#box[NF-VLT-27];, #box[F-VLT-22];).
- Write the samples ahead by the known ALSA delay so that the interpolated aim plays at #raw("t_place_ns");, and measure that delay from the driver rather than assuming it (#box[T1]; stage 7; the node\’s laser edge spacing is set from the same measured number).
- Act on a laser-off target on reception, in the next block, not at its placement time - #box[T3]; and #box[T6]; spend only 0.5 ms in this node (#box[F-VLT-26];, #box[NF-VLT-26];).
- Run the local timeouts on the monotonic clock so that a correction or a step of the shared clock can never lengthen them: target timeout 100 ms, laser guard heartbeat 20 ms, watchdog 1 s (#box[F-VLT-10];, #box[NF-VLT-24];, #box[NF-VLT-30];).
- Keep every safety reaction independent of the other nodes: the target timeout, the heartbeat rule and the watchdog each switch the laser off by themselves, and the enable line is pulled down so that an unpowered, booting or crashed node cannot light the laser (#box[NF-VLT-25];, #box[F-VLT-10];, #box[F-VLT-15];).
- Budget the measuring itself: a trace pulse costs a few microseconds and is counted inside the stage WCET; monitoring and logging go through bounded non-blocking queues that drop instead of waiting (#box[NF-VLT-6];, #box[NF-VLT-29];).

== What the node already meets, measured
#table(columns: (30%, 26%, 44%), table.header([Configuration], [Delay, rate, deadline], [Measured result]),
  [384 kHz, 64-frame period, 2-period ring, 1-period write, SCHED\_FIFO 50 (the default)], [0.33 ms setpoint to analog; 6000 setpoint slots\/s; 0.17 ms per-write deadline], [0 underruns and 0 short writes in 300 s with demo traffic, in a 60 s soak with \~3000 setpoints on one connection and in the same soak with one client process per setpoint; CPU 16 %],
  [same ring without real-time priority], [0.33 ms delay, 0.17 ms deadline], [8 underruns and 6 short writes in 300 s - the reason the node widens its own ring when priority is refused],
  [fallback the node chooses without real-time priority (256-frame period, 4 periods)], [2.7 ms delay; 1500 slots\/s; 0.67 ms deadline], [0 underruns in 300 s; CPU 7 %],
  [192 kHz, 64-frame period, 2 periods, SCHED\_FIFO 50], [0.67 ms delay; 0.33 ms deadline], [0 underruns in 300 s],
  [48 kHz build, kept for comparison (64-frame period, 4 periods)], [5.3 ms delay; \~750 slots\/s], [0 underruns; CPU 2.9 % idle, 4.3 % while drawing],
  [60 s soak on the Raspberry Pi 4 node host (no DAC wired)], [holds the stream, \~3000 random setpoints], [no underruns and no ALSA errors; CPU 1.5 %, 2.9 MB resident],
  [laser edge spacing], [defaults to the ring delay the driver agreed to (0.333 ms at the default timing), pinned or zeroed by an option, answered and changed live on the socket], [verified at the bench: the pin goes high while a soak holds power and low after parking],
  [DAC output at full scale], [2.1 V RMS \= 2.97 V peak single-ended, DC-coupled (datasheet value, measured check planned with a multimeter)], [the galvo driver input is ±5 V, so the unamplified chain covers ≈ 59 % of it (open point, #box[OQ-4];)])
The known risk behind this table is #box[R-2];: 

= Interfaces of the node
== Loop messages the node must speak
Transport for every loop message: one UTF-8 JSON object per UDP datagram, at most 1400 bytes, schema version 1, 64-bit integer clock values as decimal strings, state semantics (only the newest valid copy counts, no queue, no retransmission, no acknowledgement). Sequence numbers are 32-bit per sender session; a number is newer than the last if 0 \< (n − last) mod 2^32 \< 2^31; equal is a duplicate; the half range is rejected. Every message carries the sender\’s session id and the setup revision it was built with.
== Target — control node → this node, one per fusion step (every 10 ms) in every operating mode
#table(columns: (22%, 18%, 60%), table.header([Field], [Type], [Range and meaning]),
  [#raw("seq");], [#raw("uint32");], [monotonic, wraps],
  [#raw("control_id");], [#raw("uint8");], [identifies the sending control node (#box[F-VLT-14]; deferred — field obsolete unless #box[F-VLT-14]; returns)],
  [#raw("t_source_ns");], [#raw("int64");], [oldest contributing observation\’s exposure time; permits a source-age check even when targets keep arriving (#box[F-VLT-22];)],
  [#raw("t_place_ns");], [#raw("int64");], [time at which the spot shall be at #raw("position");],
  [#raw("t_valid_until_ns");], [#raw("int64");], [expiry of this target in the shared clock; must not exceed the source-age\/prediction limits of #box[F-VLT-22];],
  [#raw("position");], [#raw("{x, y, z: float32}");], [cube coordinates; galvo node clamps (#box[F-VLT-9];)],
  [#raw("velocity");], [#raw("{vx, vy, vz: float32}");], [mm\/s at #raw("t_place_ns");, for interpolation (#box[ADR-VLT-009\/011];)],
  [#raw("acceleration");], [#raw("{ax, ay, az: float32}");], [mm\/s², zero for the constant-velocity model],
  [#raw("arm_epoch");], [#raw("uint32");], [incremented at every arming (#box[ADR-VLT-007];)],
  [#raw("laser_on");], [#raw("bool");], [false in safe state, not armed or no valid ball state])
== GalvoStatus — this node → control node, with each newly applied target and at least every 50 ms
#table(columns: (22%, 18%, 60%), table.header([Field], [Type], [Range and meaning]),
  [#raw("seq");], [#raw("uint32");], [monotonic, wraps],
  [#raw("applied_target_seq");], [#raw("uint32"); or #raw("null");], [#raw("seq"); of the target currently on the output; #raw("null"); before the first],
  [#raw("t_applied_ns");], [#raw("int64");], [shared-clock time the output was applied],
  [#raw("laser_on");], [#raw("bool");], [actual state of the enable output],
  [#raw("laser_off_reason");], [#raw("enum"); or #raw("null");], [#raw("startup");, #raw("not_armed");, #raw("timeout");, #raw("non_finite");, #raw("clamped_invalid");, #raw("link_error");, #raw("kill_switch");, #raw("safe");; #raw("null"); while on],
  [#raw("kill_switch_pressed");], [#raw("bool");], [sense contact (#box[F-VLT-30];); wire open reads as pressed],
  [#raw("t_laser_change_ns");], [#raw("int64");], [shared-clock time of the last laser on\/off transition (#box[F-VLT-16]; action-delay window)])
Rejection behaviour, both directions: a message with the wrong format or version, an unknown sender, a non-finite value, a duplicate, an out-of-order message or a message from before the sender\’s restart neither updates the accepted state nor refreshes the target timeout (#box[F-VLT-23];). An expired target is discarded and counted as a miss (#box[F-VLT-22];). A missing status for more than 100 ms, or a new session from this node, is a safety fault at the control node (#box[F-VLT-25];).
== Control interface as implemented today
#table(columns: (20%, 15%, 45%, 20%), table.header([Command], [Direction], [Content], [Rate]),
  [SET x y laser], [client → node], [x and y in −1 … +1 (scaled to i16, left channel \= X, right \= Y), laser in 0 … 1 (above 0 lights the line); clamped, never rejected; the laser edge is dated by the node\’s edge spacing so it lands with the position in the same line], [up to 6000 lines\/s at the default timing],
  [GET], [client → node → client], [answers SET x y laser with the values the node currently holds, laser as 0 or 1], [on request; also used by test clients to poll what is being commanded],
  [DELAY \[µs\]], [client → node → client], [answers the laser edge spacing the running node applies; with a number it changes it live, clamped to 0 … 1 000 000 µs], [on request])
== Monitoring messages this node pushes to the laptop
#table(columns: (14%, 22%, 30%, 34%), table.header([Kind], [When and rate], [Used for], [This node]),
  [#raw("status");], [≤ 20 Hz], [live view: mode, camera, galvo and laser state (#box[F-VLT-34];)], [content of this node listed below],
  [#raw("health");], [every 1 s (NodeHealth)], [health overview: version, setup, clock, CPU, RAM, rates, drops, loop timing (#box[F-VLT-18];, #box[F-VLT-37];, #box[NF-VLT-19];, #box[NF-VLT-33];)], [loop timing, underrun and drop counters here],
  [#raw("diagnostics");], [every 1 s], [state and diagnostics since node start for a late connect (#box[F-VLT-40];)], [laser state, off-reason and kill state here],
  [#raw("event");], [at once], [every logged event of #box[F-VLT-29];, the same entry as in the local log (#box[F-VLT-40];)], [the mode and safety events of #box[F-VLT-29];],
  [#raw("target_record");], [per received Target (≈ 100\/s)], [accepted or rejected, applied when (#box[F-VLT-39];, the debugging bench)], [this node\’s main debugging record: one per target it received],
  [mirror (no kind)], [per loop message sent], [the sent Observation, CameraCalibration, Target or GalvoStatus, sent a second time unchanged to the laptop and decoded with the same codec; its own #raw("seq"); shows gaps (the debugging bench)], [the mirror copy of every GalvoStatus this node sends])

Status content of this node:
#table(columns: (24%, 20%, 56%), table.header([Field], [Type], [Meaning]),
  [#raw("laser_on");], [#raw("bool");], [actual state of the enable output],
  [#raw("laser_off_reason");], [#raw("enum"); or #raw("null");], [values as in GalvoStatus],
  [#raw("kill_switch_pressed");], [#raw("bool");], [sense contact (#box[F-VLT-30];)],
  [#raw("blocked_epoch");], [#raw("uint32"); or #raw("null");], [epoch blocked by LaserPolicy (#box[F-VLT-21];, #box[F-VLT-25];)],
  [#raw("target_age_ms");], [#raw("float32");], [age of the last accepted Target on the local monotonic clock (#box[F-VLT-10];)],
  [#raw("aim_deg");], [#raw("[x, y]"); #raw("float32");], [applied optical mirror angles],
  [#raw("underruns");], [#raw("uint32");], [output underruns since node start (#box[F-VLT-15];)],
  [#raw("synced");, #raw("clock_offset_ns");], [#raw("bool");, #raw("int64");], [clock state (#box[F-VLT-18];, #box[F-VLT-20];)])
== Signals, pins and hardware seams
#table(columns: (18%, 8%, 48%, 26%), table.header([Signal], [Direction], [Content], [Rate and status]),
  [I2S to the DAC], [out], [BCK, LRCK, DIN on three BCM pins (the DAC\’s SCK is tied to ground: the chip runs in PLL mode, a 3-wire link); stereo S16\_LE; ALSA card chosen by name], [384 kHz, 64-frame periods (measured floor of this driver: asking for less silently yields 64)],
  [Laser line], [out], [one GPIO as a digital output that switches the laser\’s supply through a driver stage; high while a command holds the laser above 0], [edges at the requested spacing; TTL, no modulation],
  [Kill switch], [in], [sense contact of the physical switch, pull-up, an open wire reads as pressed; the first pressed edge counts at once, the release is debounced 20 ms], [polled every 1 ms, 0.05 ms WCET - not implemented today],
  [Laser enable safety], [out], [external pull-down on the enable line so that boot, reset, a crash or a broken wire leave the laser off (#box[NF-VLT-25];); the node\’s GPIO is an input until the node drives it], [hardware, always],
  [Trace pins], [out], [pulse when a target is applied; 1 ms pulse at every full second of the shared clock; for wiring profile B: laser guard heartbeat and watchdog feed], [≈ 10 µs pulses, always on],
  [Watchdog], [out], [on-chip watchdog at \/dev\/watchdog with a 1 s timeout, fed by the output loop only while the guard heartbeat is fresh; magic close disabled], [once per block - not implemented today],
  [Shared memory], [internal], [fixed-layout mmap between the output loop and the laser guard carrying the laser request, both heartbeats and the kill state; single writer per field], [written every block, read every 1 ms],
  [Loop messages], [in\/out], [UDP JSON: Target in, GalvoStatus out, MonitorMessage out; PTP (IEEE 1588) for the shared clock], [Target every 10 ms, GalvoStatus per applied target and ≥ every 50 ms - not implemented today],
  [Control socket (today)], [in\/out], [line protocol SET, GET, DELAY on a Unix domain socket in \/tmp], [up to 6000 lines\/s],
  [Sensors], [in], [none: the node measures nothing of its own effect; the cameras measure the spot and the logic analyzer measures the electrical outputs], [-])
== Sensors and actuators this node is connected to
#table(columns: (22%, 62%, 16%), table.header([Element], [Facts], [Requirements]),
  [Galvo set], [15Kpps laser galvo DIY SLA scanner with driver (given): analog input ±5 V, 200 kΩ, 0.33 V\/°; optical scan angle ±15° at the standard setting, up to ±30°; small-step response ≤ 0.5 ms; mirrors 11 × 7 mm; supply ±12 V DC, 0.5 A average, 1.2 A peak; no pattern board in the chain], [#box[F-VLT-15];, #box[F-VLT-19];, #box[OQ-4];],
  [Converter], [PCM5102A I2S stereo DAC (given): DC-coupled ground-centred output, full scale 2.1 V RMS (≈ ±2.97 V peak), filter delay 20 samples or 3.5 with the low-latency filter (FLT high), 8-384 kHz; when the I2S clock stops the chip mutes to 0 V, which centres the mirrors], [#box[F-VLT-15];, #box[ADR-VLT-015];],
  [Laser], [Laserfuchs LFD650-1-12 dot laser (given): red 650 nm, 1 mW, Class 2, 3-12 V, 15-30 mA, two power wires only and no modulation input, housing at supply potential so it is mounted electrically insulated], [#box[NF-VLT-2];, #box[NF-VLT-16];],
  [Laser supply switch], [driver stage on the node\’s GPIO switching the module\’s supply, plus the physical kill switch in series with that supply], [#box[NF-VLT-3];, #box[NF-VLT-16];, #box[F-VLT-30];],
  [Bench instrument], [8-channel logic analyzer at ≥ 10 MS\/s on the laptop: laser enable, kill switch, and the trace pins of this node (profile A chain, profile B galvo)], [#box[NF-VLT-29];])
Open hardware fact behind the angle numbers (#box[OQ-4];): 

= Hardware, software platform, toolchain, and how the code gets onto the node
- #strong[Node hardware.]; Raspberry Pi 4 Model B is the current node host at the bench; the Raspberry Pi 3 named by #box[NF-VLT-15]; is off the table. The timing measurements of this node were made on this Pi 4 bench with the DAC wired; the 10-minute full-node timing evidence has to be completed for the Pi 4 and the hardware deviation has to be recorded (O-16).
- #strong[Operating system.]; stock 64-bit Linux on the target hosts, I2S codec overlay enabled in the firmware config and the SoC\’s own audio output disabled; the laser pin is kept a plain digital output with no PWM overlay. The minimal image required by #box[NF-VLT-28]; (no desktop, no Wi-Fi and Bluetooth, no automatic updates, no other time service) is not yet scripted.
- #strong[Language and toolchain.]; Rust (stable 1.9x, rustup in the user account), one binary, one source file with its unit tests inside it, three threads: the ALSA writer, the laser edge clock and the socket loop; two external crates (ALSA bindings, GPIO bindings) plus libc for scheduling. Formatting, lint and unit tests run as one gate on a development machine; the release build runs on the target host in 17-33 s.
- #strong[Real-time scheduling.]; the ALSA writer and the laser clock ask for SCHED\_FIFO priority 50; this needs a raised real-time priority limit, which is one persistent root step per host (a user-manager limit file and a login limits file). Where it is refused the node logs it and widens its ring so that its write deadline is 0.67 ms instead of 0.17 ms instead of losing samples.
- #strong[Service.]; systemd user service, enabled with linger so it starts without a login, restart on failure with no start limit so a card that appears late at boot is retried. Started within \~5 s after power-on in the verified reboot test, with no restarts.
- #strong[Code delivery.]; a deploy script rsyncs the sources to the node and builds there with the user\’s own toolchain, and offers run, start, stop, send, get and delay subcommands; an autostart script installs and refreshes the service. Nothing system-wide is installed and no root is needed except the one real-time limit step and, where the GPIO groups are missing, the group and firmware-config edits, which are done by hand.
- #strong[Administration.]; SSH with keys only; nothing over the network arms, disarms or changes the running loop (#box[NF-VLT-10];); configuration changes take effect at the node\’s restart.

== Bench setup images
#figure(
  block(width: 92%, height: 36mm, fill: luma(248), stroke: 0.5pt + luma(170), inset: 3mm)[
    #align(center)[#text(fill: luma(100), size: 9pt)[Bench setup image placeholder]]
    #v(1fr)
    #align(center)[#text(fill: luma(120), size: 8pt)[replace with image file #raw("../../assets/bench-01.png") after the bench photos are added]]
  ],
  caption: [Placeholder for the galvo bench setup photo; real bench images will be supplied later.]
)

== Gaps to the deployment and platform requirements
#table(columns: (40%, 28%, 32%), table.header([Gap], [Requirement], [What is needed]),
  [No reproducible node image or setup script yet], [#box[NF-VLT-13];, #box[NF-VLT-28];], [fresh-card setup, disabled services, package pinning],
  [Language of this node deviates from the architecture], [#box[ADR-VLT-023]; (Python 3 on every node)], [either the node is ported or the team records the compiled output kernel as the lever named in #box[R-2];],
  [No shared clock participation], [#box[NF-VLT-5];, #box[F-VLT-18];, #box[F-VLT-20];], [PTP client on the node, offset and sync state reported in GalvoStatus],
  [No loop messages], [#box[F-VLT-22];, #box[F-VLT-23];, #box[F-VLT-24];, #box[F-VLT-25];], [Target in, GalvoStatus and MonitorMessage out],
  [No status evidence for the other node], [#box[F-VLT-25];, #box[F-VLT-34];, #box[F-VLT-37];, #box[NF-VLT-33];], [health, target\_record and the mirror stream; WCET and underrun counters],
  [No safety inputs or outputs], [#box[F-VLT-30];, #box[NF-VLT-25];, #box[NF-VLT-30];], [kill-switch sense, enable pull-down, heartbeat rule, on-chip watchdog, target timeout])

= Node test specification
Three groups: tests of the node logic (no hardware, against simulators), tests of its inputs and outputs (on the bench with the real DAC, driver and laser), and timing tests on the target measured with an instrument that does not depend on the node\’s own clocks. Every test names the requirement it checks, the expected result, and how the time is measured. Times on the node are measured twice: from the node\’s own timestamps (available in operation) and from the logic analyzer\’s own crystal, which records the laser-enable line, the kill-switch contact and this node\’s trace pins at ≥ 10 MS\/s; the analyzer timeline is aligned to the shared clock by the full-second pulses of all nodes, and the difference between the two timelines is reported (#box[NF-VLT-29];). Faults that must be detected are injected at least 10 times per case.
== Tests of the node logic (no hardware)
Run against the hardware simulators and the control node\’s scripted targets, with a simulated shared clock and a simulated monotonic clock. This is the gate that must pass before the node touches hardware, and it is the gate that a failure found live is turned into (the replay of a recorded session reproduces the same decision).
#table(columns: (6%, 24%, 15%, 27%, 28%), table.header([Test], [What is tested], [Requirement], [Expected result], [How the time is measured]),
  [G-01], [target accepted and applied at its placement time], [#box[F-VLT-5];, #box[NF-VLT-18]; (stage 7)], [the first output of a target is applied within 1 ms of t\_place\_ns; the aim lands within 5 mm of the commanded cube point in the model], [the simulator\’s recorded play time against t\_place\_ns on the simulated shared clock (no hardware)],
  [G-02], [interpolation between two targets follows the commanded motion], [#box[F-VLT-5];], [output follows the predicted path within 0.5 mm between targets], [recorded aim points of the output-stream simulator against the commanded p + v·dt + ½a·dt²],
  [G-03], [an expired target is never applied], [#box[F-VLT-5];, #box[F-VLT-22];], [target with t\_valid\_until in the past is dropped and counted as a miss], [apply record absent; drop counter incremented; simulated clock stamps],
  [G-04], [target timeout: 100 ms without a fresh valid target], [#box[F-VLT-10];, #box[NF-VLT-26];], [laser request off and epoch blocked 100 ms after the last fresh valid target], [recorded enable transition time minus the last accepted-target stamp on the monotonic simulated clock; on the target: last apply pulse to enable edge on the analyzer],
  [G-05], [a clock step does not lengthen the local timeout], [#box[NF-VLT-24];, #box[F-VLT-22];], [after a 50 ms step of the shared clock the timeout still fires at 100 ms ± 10 ms], [monotonic stamps in the simulator; on the target: injected clock step and the analyzer edge],
  [G-06], [laser-off target acts on reception], [#box[F-VLT-26];, #box[NF-VLT-26]; (#box[T3];, #box[T6];)], [enable off in the next block, not at the target\’s placement time], [reception stamp to recorded enable transition (≤ 0.5 ms + WCET)],
  [G-07], [arming epoch block], [#box[F-VLT-21];, #box[ADR-VLT-007\/013];], [targets with an epoch not newer than the blocked epoch never light the laser; a new control session\’s first epoch is blocked], [laser-off reason and the enable record in the simulator],
  [G-08], [clamping and non-finite values], [#box[F-VLT-9];], [targets outside the cube produce angles inside the cube\’s angle envelope; NaN and ±∞ switch the laser off], [recorded samples against the model envelope; enable record],
  [G-09], [message battery: wrong version, unknown sender, truncated, oversized, NaN, duplicate, reordered, pre-restart], [#box[F-VLT-23];], [none of them updates the accepted state or refreshes the target timeout; memory stays bounded under a burst], [reject counters per reason; resident memory over the burst],
  [G-10], [kill switch semantics], [#box[F-VLT-30];], [pressed edge counts at once; release needs 20 ms stable; an open wire reads as pressed; bounce cannot fake a press and release], [enable and kill-state transition records with monotonic stamps],
  [G-11], [heartbeat rule of the laser guard], [#box[NF-VLT-16];, #box[NF-VLT-30];, finding #box[A-2];], [enable is low when the output-loop heartbeat is older than 20 ms even with a laser-on target], [simulated heartbeat staleness against the enable record; on the target: profile B pins],
  [G-12], [watchdog feeding rule], [#box[NF-VLT-30];], [feeding stops when either process is stalled; the simulated watchdog would reset within 1 s], [feed record timestamps and the simulated reset time],
  [G-13], [ground state and controlled shutdown], [#box[F-VLT-28];, #box[F-VLT-15];], [start with enable low and mirrors at centre, unarmed, no history; SIGTERM switches the laser off, then centres, then exits], [recorded transition order in the simulator; on the target: scope from power-on],
  [G-14], [dry-run configurations], [#box[F-VLT-33];], [laser disabled: mirrors move, enable stays low; galvo disabled: output stays at centre], [enable record in both configurations],
  [G-15], [status reporting rate and content], [#box[F-VLT-25];, #box[F-VLT-16];], [one GalvoStatus per newly applied target and at least every 50 ms, with the actual laser state, the off-reason and the transition time], [recorded status timestamps: gaps ≤ 50 ms],
  [G-16], [sync gate], [#box[F-VLT-20];], [with the simulated offset beyond 0.5 ms the laser stays off], [simulated clock offset against the enable record],
  [G-17], [ramp arithmetic (implemented, 17 unit tests)], [#box[F-VLT-5];, #box[F-VLT-9];], [each ramp lands exactly on the setpoint on its last frame, never overshoots, never drifts across periods, and is flat on a held setpoint], [unit test on the arithmetic, no hardware],
  [G-18], [edge schedule (implemented)], [#box[F-VLT-5];], [an edge is not applied before its deadline, only the newest expired edge reaches the line, edges come out earliest-first whatever order they arrive in, a stalled clock thread drops the oldest intents], [unit tests on the queue with injected deadlines],
  [G-19], [input bounds and garbage (implemented)], [#box[F-VLT-9];, #box[F-VLT-23];], [values are clamped, never rejected on range; a non-numeric, NaN or wrong-arity line changes neither the position nor the line], [unit tests plus a socket test against the running node],
  [G-20], [drawing-to-field mapping (implemented, 34 and 28 checks)], [#box[F-VLT-5];], [one shared mapping from a picture to the field for every generator script; the sign of the commanded value says where the line landed], [script test suites without a Pi; confirmed at the beam])
== Tests of the inputs and outputs (sensors and actuators)
On the assembled galvo bench: the node, the DAC, the driver and the mirrors, the laser behind its supply switch, the kill switch, a multimeter and a scope. Times here are electrical times on the analyzer; positions are measured on the target surface or from the reference installation.
#table(columns: (6%, 24%, 15%, 30%, 25%), table.header([Test], [What is tested], [Requirement], [Expected result], [How it is measured]),
  [I-01], [full-range X\/Y sweep measured at the driver input], [#box[F-VLT-15];], [the commanded sweep stays inside the driver\’s ±5 V input specification and covers the cube\’s angle envelope], [multimeter and scope at the driver input while the node sweeps; angles read at the wall],
  [I-02], [nine known cube points], [#box[F-VLT-5];, #box[NF-VLT-35];], [the spot lands within 5 mm of each point], [hand-measured points on the reference installation, spot position from the cameras; galvo placement share of the error budget],
  [I-03], [cube corners reachable within 90 % of full DAC scale], [#box[NF-VLT-32];, #box[OQ-4];], [every corner of the cube is reached with DAC output ≤ 90 % of full scale], [DAC codes commanded, spot position measured; driver trim or amplifier gain recorded],
  [I-04], [centre held through boot and power cycling], [#box[F-VLT-15];, #box[NF-VLT-25];], [the driver input stays at the centre value during the whole boot; the laser stays off], [scope trace on the driver input and the enable line from power-on until the service starts],
  [I-05], [I2S clock unplugged], [#box[F-VLT-15];, #box[ADR-VLT-015];], [the mirrors go to the centre (the DAC mutes when the clock stops)], [scope on the driver inputs],
  [I-06], [laser toggling], [#box[NF-VLT-16];], [10 on\/off transitions per second for 10 s: the analyzer shows every transition and the cameras see the spot appear and disappear with it], [logic analyzer on the enable line, camera frames],
  [I-07], [fail-safe of the enable line], [#box[NF-VLT-25];], [with the laser supply on and the kill switch closed: node powered off, rebooted, process killed, enable wire unplugged - the line stays low and no spot appears in any camera image, in every case including the whole boot], [logic analyzer from power-on, camera images; needs the external pull-down],
  [I-08], [kill switch button], [#box[NF-VLT-3];, #box[F-VLT-30];], [pressing the button during tracking cuts the laser supply immediately with all nodes still running], [analyzer on the enable line against the switch contact; the reported state once sensing exists],
  [I-09], [electrical insulation of the laser housing], [#box[NF-VLT-16];], [no continuity between the laser housing and the mounting frame], [continuity check with the multimeter],
  [I-10], [laser switch-off delay], [finding #box[A-3];], [the switch-off delay used for the action-delay window of #box[F-VLT-16]; is measured at the driver stage or estimated from the datasheets and recorded as a named configuration value], [scope from the enable edge to the driver output; no optical measurement],
  [I-11], [no second source of motion], [#box[F-VLT-19];], [with the node stopped the mirrors do not move and no pattern is projected], [visual check plus the chain inspection: no pattern board in the chain],
  [I-12], [output stream starved on purpose], [#box[F-VLT-15];, #box[NF-VLT-26];], [laser off within 100 ms of the interruption], [injection record against the enable edge on the analyzer],
  [I-13], [analog DC check at the DAC outputs], [#box[F-VLT-15];], [full positive, full negative, zero and half-scale setpoints produce the expected DC levels], [multimeter at the DAC outputs; input impedance of the driver noted],
  [I-14], [orientation of the field at the beam], [#box[F-VLT-5];], [the asymmetric test figure comes out as the mapping says: the spot moves right for +x and down for +y on this mount], [the field values commanded while the figure is drawn, and the spot watched],
  [I-15], [laser edge spacing calibrated at the beam], [#box[F-VLT-5];], [with long blank moves the burn starts and stops where the drawn line starts and stops], [burn marks on the target surface against the commanded pattern; spacing changed live and re-measured])
== Timing tests on the target
On the node in its real role, with the load hypothesis applied and monitoring at its maximum, and with the analyzer on wiring profile A (chain: laser enable, kill switch, control and galvo trace pins) or profile B (galvo: laser enable, kill switch, control and galvo trace pins, heartbeat, watchdog feed).
#table(columns: (6%, 22%, 16%, 30%, 26%), table.header([Test], [What is tested], [Requirement], [Expected result], [How the time is measured]),
  [M-01], [10-minute output run: block jitter, underruns, WCET], [#box[NF-VLT-33];, #box[F-VLT-15];, #box[R-2]; \/ finding #box[A-6];], [no underrun; every block period within its specified minimum and maximum; execution high-water mark below 0.25 ms per block], [high-water marks and underrun counters from the node\’s own loop, cross-checked by the apply pulses on the analyzer],
  [M-02], [#box[T1]; stages of this node], [#box[NF-VLT-18];], [reception stage ≤ 3 ms including waiting until the placement time, output stage ≤ 1 ms], [wiring profile A: galvo receive stamp to apply pulse, aligned to the shared clock by the full-second marks; merged with the monitor\’s stage statistics],
  [M-03], [target loss], [#box[F-VLT-10];, #box[NF-VLT-26];], [control node unplugged while tracking: laser off ≤ 110 ms after the last target], [last apply pulse before the cable pull to the enable edge, ≥ 10 injections],
  [M-04], [local galvo fault: stream interrupted], [#box[F-VLT-15];, #box[NF-VLT-26];], [laser off ≤ 100 ms], [injection log time to the enable edge on profile B],
  [M-05], [galvo hang], [#box[NF-VLT-30];], [output loop frozen with the laser on: enable low within 30 ms by the heartbeat rule; both processes frozen: laser off and node reset within 1 s, and the node comes back in the ground state], [SIGSTOP time in the injection log against the enable edge and the boot trace],
  [M-06], [#box[T8]; kill switch], [#box[F-VLT-30];, #box[NF-VLT-26];], [press edge: the supply cut is immediate (hardware); the safe state appears in the control node\’s log ≤ 100 ms and the node\’s own part costs ≤ 1.5 ms of its 100 ms budget], [kill-switch contact edge against the enable line and against the safe-state event in the log],
  [M-07], [#box[T3]; and #box[T6]; output stages], [#box[F-VLT-26];, #box[NF-VLT-26];], [a laser-off target that arrives because of an unsafe condition or a persistent aiming error switches the enable line within its 0.5 ms reception allowance and the 9 ms output stage], [enable edge against the exposure time of the frame that shows the condition (the input stage comes from the stage budgets, not from an optical measurement)],
  [M-08], [status reporting deadline], [#box[F-VLT-25];], [every applied target is confirmed and at least one status per 50 ms arrives; the control node enters the safe state within 110 ms when the statuses stop], [status timestamps in the monitor\’s mirror stream],
  [M-09], [clock precision], [#box[NF-VLT-5];, #box[F-VLT-18];], [the full-second marks of all nodes lie within 1 ms of each other; this node stays within 0.5 ms of the reference], [analyzer capture of the trace pins of all nodes; the node\’s own offset reports],
  [M-10], [load: 100 targets per second with monitoring at maximum], [#box[NF-VLT-27];, #box[NF-VLT-8];], [no growing backlog, dropped messages counted, memory constant, timing unchanged with monitoring on and off], [10-minute run with the peer\’s rates raised 1.5×, node memory sampled, both variants measured],
  [M-11], [resources], [#box[NF-VLT-19];], [≤ 75 % average CPU and ≤ 50 % RAM over a 10-minute run], [resource log over the run],
  [M-12], [sync loss on this node], [#box[F-VLT-20];, #box[NF-VLT-26];], [offset forced beyond 0.5 ms: laser off within 100 ms of the detected loss], [injection time to the enable edge],
  [M-13], [start-up ground state], [#box[F-VLT-28];, #box[F-VLT-8];], [power-up in any order: laser off throughout, mirrors centred, ready to arm within the start budget; no on-pulse during start-up], [enable line from power-on against the log],
  [M-14], [instrument agreement], [#box[NF-VLT-29];], [the difference between the analyzer times and the node\’s own stage timestamps is stated for #box[T1]; and target loss, ≥ 100 samples each], [capture merged with the monitor session file and the node log])
== Integration tests of the architecture that end at this node
Taken from the M3 integration-test plan so that this node\’s tests line up with the system tests. The first column is the transaction or fault reaction, the second how it is measured end to end, the third the faults injected and the expected outcome.
#table(columns: (18%, 36%, 46%), table.header([Transaction or reaction], [End-to-end measurement], [Faults injected and expected outcome]),
  [#box[T1];], [exposure time (Observation) → camera trace pulse → control and galvo trace pulses on the logic analyzer (#box[NF-VLT-29];); 10-min loaded run, p99 and maximum, per-stage high-water marks against the #box[T1]; table], [malformed observations: invalid JSON, unknown schema version, missing fields, datagram \> 1400 bytes, NaN\/±Inf coordinates → dropped and logged, no crash or memory growth (#box[F-VLT-23];); duplicate, out-of-order and wrapped sequence numbers → only newer frames used (11.1)],
  [#box[T1]; degraded \/ camera data loss], [laser-enable line and galvo trace pulses against the injection time], [unplug one camera while tracking → excluded ≤ 100 ms, tracking continues with two cameras, no laser interruption (#box[F-VLT-11];); unplug a second camera → laser off ≤ 100 ms, safe state],
  [#box[T3];], [laser-enable edge against the exposure time of the first frame showing the condition (spot driven outside the cube; ball covered for two cameras; second pointer while disarmed)], [spot \> 20 mm outside the cube → laser off ≤ 100 ms, alarm, latched (#box[F-VLT-26];); ball covered for two cameras → laser off ≤ 100 ms (#box[F-VLT-11];); foreign spot while off → alarm, safe (#box[F-VLT-16];)],
  [target loss], [laser-enable edge against the last galvo trace pulse before the cable pull], [unplug the control node\’s cable → laser off ≤ 110 ms (#box[F-VLT-10];)],
  [#box[T6];], [laser-enable edge against the exposure time of the first frame with the misaim (mirror blocked, or calibration offset loaded)], [block one mirror axis or load a galvo calibration with a 60 mm offset while tracking → laser off ≤ 600 ms, alarm, latched safe state (#box[F-VLT-26];); unplug the I2S data line with an observable effect (#box[F-VLT-15];)],
  [no measurable spot], [laser-enable edge against the last good measurement in the log], [cover the ball so that the spot is unmeasurable while the laser is on → laser off ≤ 600 ms (#box[F-VLT-42];); same during scan and check → scan or check fails],
  [local galvo faults], [laser-enable line (profile B)], [starve the output stream (test profile) → laser off ≤ 100 ms (#box[F-VLT-15];); reset the galvo node → laser off at once, control safe ≤ 100 ms (#box[F-VLT-25];)],
  [galvo hang], [laser-enable line against the logged SIGSTOP time (profile B)], [SIGSTOP of the galvo output loop with the laser on → laser off ≤ 30 ms by LaserGuard; SIGSTOP of both galvo processes → laser off ≤ 1 s by the on-chip watchdog and the node reboots into the ground state (#box[NF-VLT-30];)],
  [#box[T8]; kill switch], [kill-switch edge on the logic analyzer against the safe-state event in the log], [press during tracking → laser off at once, SAFE ≤ 100 ms in the log, shown on the display ≤ 100 ms; bouncing contact → no false release; release → laser stays off until a new arming check; unplug the sense wire → reported as pressed (#box[F-VLT-30];)],
  [arming check], [log and laser-enable line (laser-on time ≤ 1 s)], [load a calibration with an offset → arming refused, scan starts by itself (#box[F-VLT-31];); hide one check point → check fails, no arming],
  [galvo scan], [log (≤ 60 s per attempt)], [start without a galvo calibration → scan ≤ 60 s, residual reported; kill switch mid-scan → aborted, previous calibration kept; cover the spot for every scan → 2 failed attempts, no further scan, diagnostic (#box[F-VLT-13];)])

= Stubs and simulators that let this node be tested alone
Two kinds, named by what they replace: a #emph[hardware simulator]; replaces one driver inside this node so the node runs on a machine with no DAC, no laser and no scope; a #emph[node simulator]; replaces a peer at the network boundary and speaks the real protocol. Simulators never drive a laser. Production code never imports a simulator: the node main is handed the real driver or its simulator.
#table(columns: (20%, 16%, 34%, 18%, 12%), table.header([Stub or simulator], [Replaces], [What it does and records], [Requirement], [Status]),
  [output-stream simulator], [the ALSA\/DAC writer], [records every block with its play time and converts the samples back to aim points through the model; injects underruns], [#box[NF-VLT-22];, #box[F-VLT-5];, #box[F-VLT-9];, #box[F-VLT-15];], [to build - the ramp arithmetic and the ring fallback are already covered by unit tests],
  [pin simulator], [the laser-enable and kill-switch pins], [provides press, release and open-wire events and records every enable transition with its time], [#box[NF-VLT-22];, #box[F-VLT-30];, #box[NF-VLT-16];, #box[NF-VLT-25];], [to build],
  [watchdog simulator], [\/dev\/watchdog], [records feeds and reports when the processor would have reset], [#box[NF-VLT-22];, #box[NF-VLT-30];], [to build],
  [clock simulator], [the shared clock and the local monotonic clock], [settable offset, sync loss, status age and clock steps; the monotonic clock never steps], [#box[NF-VLT-22];, #box[F-VLT-20];, #box[NF-VLT-24];], [to build],
  [control-node simulator (from the control team)], [the control node], [sends scripted targets: tracking paths, scan and check points, laser on and off, epochs, expired and malformed targets, silence; records the statuses], [#box[NF-VLT-31];, #box[F-VLT-10];, #box[F-VLT-21];], [delivered by the control team for S3],
  [galvo-node simulator (this node\’s deliverable to others)], [this node for the other teams], [receives targets through the real acceptance and laser rules, answers status, never drives a laser; faults: restart with a new session, silent status, kill switch pressed], [#box[NF-VLT-31];, #box[F-VLT-25];], [to build],
  [replay harness], [time and the peer nodes], [replays a recorded session or the reference data set with the simulated clock and a fault schedule, deterministically, to the same decisions], [#box[NF-VLT-22];, #box[F-VLT-32];], [control team\’s tool; this node feeds it its receive and apply records],
  [fault injector (test profile only)], [the fault that must be detected], [scheduled process stop, network delay or loss, clock step, output starvation on this node; each injection logged with its shared-clock time], [#box[NF-VLT-23];, #box[NF-VLT-29];, #box[NF-VLT-34];], [owner: the node team that finishes its node slice first],
  [socket soak client (exists)], [a controlling peer], [3000 random setpoints on one connection, or one client process per setpoint in the harsh variant, while the underrun counters and the live stream state are read], [#box[F-VLT-15];, #box[NF-VLT-19]; (bench evidence)], [implemented],
  [loopback read-back (exists, limited)], [the DAC], [reads the exact i16 samples back through a loopback sound module and fails if a ramp overshoots, is not monotone, misses the setpoint or moves by more than one period\’s slope], [#box[F-VLT-5]; (signal shape)], [implemented; not usable as a health test with this driver pairing],
  [timing bench (exists)], [the measurement of the node\’s own deadline], [one run per rate, period, ring depth, write block and priority with the underrun and short-write counts and the CPU share], [#box[NF-VLT-33];, #box[R-2];], [implemented],
  [card probe (exists)], [the audio driver], [prints what the card accepts, what the node ended up with and the live underrun counters], [#box[F-VLT-15];], [implemented],
  [pattern generators (exist)], [the commanding node], [speed-driven patterns (circle, square, raster) and an SVG tracer that emit one setpoint per update slot, plus a mouse-driven pointer for calibration], [#box[F-VLT-5]; (aiming at the beam)], [implemented])
With these, the node runs its full test specification with no galvo, no DAC, no laser and no peer node: scripted targets from the control node simulator, decisions and outputs recorded by the three hardware simulators, a simulated clock that can step or lose synchronization, and a fault schedule. The node\’s own deliverable to the other teams is its node simulator, so that the control node can be tested while this node is still being built (#box[NF-VLT-31];).

= Open points and risks of this node
Owners are roles, never names. Every point names what it blocks.
#table(columns: (6%, 46%, 20%, 28%), table.header([ID], [Open point or risk], [Owner], [Blocks]),
  [O-1], [Language of this node: Rust on this branch, Python 3 on every node by #box[ADR-VLT-023];. The architecture already names a compiled output kernel as the lever when the Python output loop misses its block budget (#box[R-2];, finding #box[A-6];), so the decision is a change request to record, not a defect. Until it is decided the node cannot share code with the other nodes and cannot be replayed by the common harness.], [laser team with the control team], [#box[ADR-VLT-023];, #box[NF-VLT-14];, #box[NF-VLT-22];, #box[R-2];],
  [O-2], [No loop protocol yet: the node speaks a line protocol on a local socket instead of the Target and GalvoStatus messages, so it cannot take part in #box[T1];, #box[T3];, #box[T6]; or #box[T8]; with the other nodes. Session ids, sequence numbers, setup revision, arming epoch and validity stamps are all missing.], [laser team (messages: all three teams must review)], [#box[F-VLT-22];, #box[F-VLT-23];, #box[F-VLT-24];, #box[F-VLT-25];],
  [O-3], [No fail-safe path in the node today: no target timeout, no heartbeat rule, no on-chip watchdog, no pull-down on the enable line, and the node\’s own documentation states that no watchdog or fail-safe is needed because the laser is eye-safe. That is a direct conflict with the requirement set and must be resolved before any integration test.], [laser team], [#box[F-VLT-10];, #box[F-VLT-15];, #box[NF-VLT-25];, #box[NF-VLT-30];, #box[ADR-VLT-010];],
  [O-4], [Kill switch: implemented as a physical button that cuts the laser supply (that is the hardware half). The software half of the requirement - sensing it on an input, reporting it, and treating a broken sense wire as pressed - is not implemented, so #box[T8]; has no stage in this node yet.], [laser team], [#box[F-VLT-30];, #box[NF-VLT-3];, #box[NF-VLT-26];],
  [O-5], [No shared clock: the node has no PTP participation, so it cannot place a spot at a shared-clock time, cannot judge a target\’s validity against its own clock and cannot contribute the full-second marks that measure the precision independently.], [laser team (clock library: control team)], [#box[NF-VLT-5];, #box[F-VLT-18];, #box[F-VLT-20];, #box[NF-VLT-29];],
  [O-6], [No galvo model: the node commands a normalized field, not cube points. The cube envelope, the angle limits, the beam line and the scan fit are missing, so #box[F-VLT-9]; clamping and the placement share of the error budget cannot be tested yet.], [laser team], [#box[F-VLT-5];, #box[F-VLT-9];, #box[F-VLT-13];, #box[NF-VLT-32];, #box[NF-VLT-35];],
  [O-7], [Level matching and the usable scan angle (open hardware fact): the DAC\’s ≈ ±2.97 V covers ≈ 59 % of the driver\’s ±5 V input, i.e. ≈ ±8.9° optical, while the reference installation needs ≈ ±14.2° with the 10 % margin. Wiring type, connector, gain setting, angle per volt and the step response of the delivered unit are still to be measured on the bench; the settling time feeds the output stage budget of #box[T1];.], [laser team], [#box[OQ-4];, #box[F-VLT-15];, #box[NF-VLT-32];, #box[NF-VLT-18]; stage 8],
  [O-8], [Laser switch-off delay has no measurement: 8 ms is an estimate from the datasheets and it sets the output stage of #box[T3];, #box[T6]; and the fault reactions; the target-loss reaction has only 0.5 ms slack left against its 110 ms limit because of it.], [laser team], [finding #box[A-3];, #box[NF-VLT-16];, #box[F-VLT-16];, #box[F-VLT-10];],
  [O-9], [Timing evidence is not yet complete for the current Pi 4 target: the current evidence is bench configuration and soak evidence; the 10-minute full-load run, WCET high-water marks, the 0.33 ms ring and the real-time priority behaviour still have to be recorded on the Pi 4 before the node slice is accepted.], [laser team], [#box[NF-VLT-15];, #box[NF-VLT-33];, #box[R-2];],
  [O-10], [Real-time priority needs a persistent root step on each host; without it the node\’s delay is 2.7 ms instead of 0.33 ms. Whether the final node image grants it by capability instead of by login limits is undecided.], [laser team with integration support], [#box[NF-VLT-28];, #box[NF-VLT-33];, #box[F-VLT-5];],
  [O-11], [The enable pin is an input until the node starts, so what the laser driver sees during the few seconds between power-on and the service starting depends on the driver\’s own input bias. If the driver needs a defined off there, that is a pull-down resistor decision.], [laser team], [#box[NF-VLT-25];, #box[F-VLT-8];],
  [O-12], [Deployment is scripted for one host at a time (rsync plus a build on the target), not as the reproducible node image and setup script the requirements ask for; the owner of the deployment scripts is still unnamed in the team contracts.], [laser team with the integration support role], [#box[NF-VLT-13];, #box[NF-VLT-28];, #box[NF-VLT-10];],
  [O-13], [Monitoring payloads of every node were defined late in M3 and still need the review of all three teams; this node\’s status, health, diagnostics, event and target-record content is specified here on that proposal and may change.], [all three node teams], [#box[F-VLT-34];, #box[F-VLT-37];, #box[F-VLT-39];],
  [O-14], [The node\’s own measurement of its output delay is a driver answer, not a calibration: the ring delay used to space the laser edge has to be calibrated at the beam, because the driver stage and the laser module add their own time. Until that calibration is recorded, the start and end of a traced line land at an unmeasured offset.], [laser team], [#box[F-VLT-5];, finding #box[A-3];],
  [O-15], [Risk carried into this node: the 45 ms tracking budget assumes a 1 ms mirror settling stage and an 8 ms laser switch-off; if the measured galvo step response of the delivered unit is worse, the output stage and with it the #box[T1]; slack have to be renegotiated.], [laser team with the control team], [#box[NF-VLT-18];, #box[NF-VLT-35];, #box[OQ-4];],
  [O-16], [Node hardware target changed: the galvo node is now run on a Raspberry Pi 4, while the M3 requirement names Raspberry Pi 3 as the node hardware and the Pi 3 is no longer on the table. This needs a recorded architecture deviation or an update of the given-hardware and resource assumptions before the node slice can be accepted as compliant.], [laser team with the integration support role], [#box[NF-VLT-15];, #box[NF-VLT-19];, #box[NF-VLT-28];, #box[R-2];])

== The node team\’s contract, as agreed
#table(columns: (22%, 78%), table.header([Item], [Contract]),
  [Builds], [the galvo node software (two RT processes: output loop and laser guard; on-chip watchdog), the galvo\/DAC\/laser wiring, and the logic-analyzer bench],
  [Modules], [#raw("galvo/target_guard.py");, #raw("galvo/laser_policy.py");, #raw("galvo/output_stream.py");, #raw("galvo/laser_guard.py");, #raw("galvo/hw_watchdog.py");, #raw("galvo/galvo_node.py");, #raw("galvo/sim_galvo_hw.py");, #raw("common/galvo_model.py");, #raw("common/trace_pin.py");, #raw("sim/galvo_node_sim.py");, #raw("bench/capture.py");, #raw("bench/trace_merge.py");],
  [Logic], [accept targets and drop expired ones, 100 ms local target timeout on the monotonic clock (#box[F-VLT-10\/22];); laser request from the target with epoch blocking and dry run (#box[F-VLT-8\/21\/33];); output blocks of 0.5 ms through ALSA\/I2S with interpolation to the placement time and underrun detection (#box[F-VLT-5\/15];); laser guard as the sole owner of the laser-enable and kill-switch GPIOs with a heartbeat from the output loop (#box[F-VLT-30];, #box[NF-VLT-16\/25];); watchdog fed only while both processes live (#box[NF-VLT-30];); galvo model cube point ↔ mirror angles ↔ DAC samples (#box[F-VLT-5\/9\/13];); trace pulses for the analyzer (#box[NF-VLT-29];)],
  [Provides], [#raw("GalvoStatus"); → control node, with each newly applied target and at least every 50 ms; #raw("MonitorMessage"); → laptop; #raw("GalvoModel"); → control team; #raw("TracePin"); → all nodes],
  [Consumes], [#raw("Target"); (control team); shared clock (#raw("ClockStatus");), #raw("Config");, #raw("SetupIdentity");, #raw("MessageCodec");, #raw("SequenceTracker");, #raw("StateLink");, #raw("RtLoop");, #raw("MonitorLink");, #raw("EventLog");, #raw("NodeHealth"); (control team)],
  [Hardware], [PCM5102A DAC on I2S, galvo driver and X\/Y mirrors, laser supply switch on the enable GPIO, kill switch with sense contact, Saleae Logic 8 wiring profiles A\/B],
  [Stage budgets], [#box[T1]; galvo reception 3 ms and output 1 ms; fault reactions #emph[target loss]; (110 ms), #emph[local galvo fault]; (100 ms), #emph[galvo hang]; (1 s), #emph[sync loss on the galvo node]; (100 ms)],
  [Delivers to others], [#raw("GalvoNodeSim"); (S1, to the control team); #raw("TracePin");, bench hardware, #raw("BenchCapture"); and #raw("TraceMerge"); (S2); #raw("SimOutputStream");, #raw("SimGpio");, #raw("SimWatchdog"); (S3); measured galvo facts of #box[OQ-4]; (S3)],
  [Monitoring], [sends #raw("status"); ≤ 20 Hz, #raw("health"); and #raw("diagnostics"); every 1 s, #raw("event"); at once, #raw("target_record"); per received Target; mirrors every GalvoStatus it sends (the message specification #emph[MonitorMessage kinds and payloads];, proposed)],
  [Acceptance], [S1 (GalvoNodeSim), S3, S4 (galvo part)],
  [Also responsible for], [#box[NF-VLT-10];, #box[NF-VLT-14];, #box[NF-VLT-23];, #box[NF-VLT-26];, #box[NF-VLT-34]; (for its own modules); #box[F-VLT-19];; #box[NF-VLT-2]; (laser hardware)],
  [Open checks], [#box[A-6]; \/ #box[R-2]; output-loop jitter and underruns over 10 min (S3); #box[OQ-4]; bench values (wiring, usable angle, angle per volt, step response); #box[A-3]; laser switch-off delay estimated from the datasheets])
Consistency findings that this node carries: #box[A-2]; galvo-hang watchdog backstop without reserve — fast path via LaserGuard meets the 1 s deadline with margin; the watchdog covers only a LaserGuard or kernel stall; #box[A-3]; laser switch-off delay value missing — key #raw("laser_switch_off_delay_ms");, default 8 ms estimated from the datasheets; no optical measurement; #box[A-6]; Python timing (#box[R-2];) — bench checks in S2 (detection) and S3 (output loop); levers in #emph[Scaling strategy];
