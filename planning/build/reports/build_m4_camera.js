#!/usr/bin/env node
'use strict';

/** Build one self-contained M4 report for the camera node type and team.
 * No npm packages or network access required. Rendering uses local Chromium.
 * Usage: node planning/build/reports/build_m4_camera.js [--html-only]
 * Optional: --browser <local Chromium executable> --team <Moodle team name>
 */
const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');
const cp = require('node:child_process');
const { pathToFileURL } = require('node:url');
const spec = require('./m4_camera_content');
const profile = require('../VLT/camera-profile.json');
const reference = require('../VLT/camera-reference-plan.json');
const geometry = require('./camera_geometry').audit(profile, reference);

const HERE = __dirname;
const BUILD = path.dirname(HERE);
const CONCEPT = path.join(BUILD, 'VLT', '20-concept.v2.md');
const OUT = path.join(HERE, 'output', 'pdf');
const TMP = path.join(HERE, 'tmp', 'm4-camera');
const sourceBytes = fs.readFileSync(CONCEPT);
const text = sourceBytes.toString('utf8').replace(/\r\n/g, '\n');
const sourceRevision = Number(/^revision: (\d+)/m.exec(text)[1]);
const sourceVersion = /^version: (.+)/m.exec(text)[1].trim();
const args = process.argv.slice(2);
function option(flag, fallback) { const i = args.indexOf(flag); return i < 0 ? fallback : args[i + 1]; }
const team = option('--team', spec.team);
const safeTeam = team.normalize('NFKC').replace(/[^\p{L}\p{N}]+/gu, '_').replace(/^_|_$/g, '');
if (!safeTeam) throw new Error('Team name is empty');
const hash = crypto.createHash('sha256').update(sourceBytes).digest('hex');

function section(heading) {
  const start = text.indexOf('\n' + heading);
  if (start < 0) throw new Error('Missing source heading: ' + heading);
  const after = start + heading.length + 1;
  const level = heading.match(/^#+/)[0].length;
  const rest = text.slice(after);
  const next = new RegExp('^#{1,' + level + '} ', 'm').exec(rest);
  return rest.slice(0, next ? next.index : undefined).trim();
}
function rows(block) {
  return block.split(/\r?\n/).filter(l => /^\|/.test(l) && !/^\|\s*[-:]+/.test(l))
    .map(l => l.slice(1, l.lastIndexOf('|')).split(' | ').map(x => x.trim())).slice(1);
}
const reqs = new Map([...rows(section('## 3. Functional Requirements')),
  ...rows(section('## 5. Non-Functional Requirements'))].map(r => [r[0], r]));
const norm = s => String(s).replace(/[\u2010-\u2015\u2212]/g, '-').replace(/\u00a0/g, ' ');
const esc = s => norm(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
function clean(s) {
  return norm(s).replace(/\s*\(was U-VLT-\d+\)/g, '')
    .replace(/§11\.1/g, 'the interface contract in this report')
    .replace(/§11\.2/g, 'the timing contract in this report')
    .replace(/§11\.7/g, 'the timing measurement method in this report')
    .replace(/§\s*\d+(?:\.\d+)?/g, 'the applicable specification')
    .replace(/\(rev \d+[^)]*\)/g, '').replace(/\s+/g, ' ').trim();
}
function md(s) {
  return esc(clean(s)).replace(/`([^`]+)`/g, '<code>$1</code>')
    .replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>')
    .replace(/(?<!\*)\*([^*]+)\*(?!\*)/g, '<em>$1</em>');
}
const p = (s, cls = '') => `<div class="block ${cls}"><p>${md(s)}</p></div>`;
const h = (n, s) => `<h${n} class="block">${esc(s)}</h${n}>`;
function table(title, header, data, widths) {
  if (!data.length) throw new Error('Empty table: ' + title);
  const cols = widths ? `<colgroup>${widths.map(w => `<col style="width:${w}%">`).join('')}</colgroup>` : '';
  return `<div class="block table-block"><h3>${esc(title)}</h3><table>${cols}<thead><tr>${header.map(c => `<th>${esc(c)}</th>`).join('')}</tr></thead><tbody>${data.map(r => `<tr>${r.map(c => `<td>${md(c)}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`;
}
function messageFields(name) {
  const start = text.indexOf('**`' + name + '`**');
  if (start < 0) throw new Error('Missing message: ' + name);
  return rows(text.slice(start).split('\n\n**')[0]);
}
function monitorPayloads() {
  const src = section('#### MonitorMessage kinds and payloads');
  const out = [];
  for (const match of src.matchAll(/^\*\*Payload `(\w+)`[^\n]*\n\n((?:\|.*\r?\n?)+)/gm)) {
    const heading = match[0].split('\n')[0];
    if (/camera node|every node/.test(heading)) out.push([match[1], rows(match[2])]);
  }
  return out;
}
function reqSort(a, b) { return Number(a.startsWith('NF')) - Number(b.startsWith('NF')) || Number(a.split('-').pop()) - Number(b.split('-').pop()); }

function blocks(node) {
  const b = [];
  b.push(`<div class="block cover"><div class="eyebrow">Distributed Real-Time Systems</div><h1>Two-camera compact design<br>M4 implementation</h1><div class="node-title">Camera0 / Camera1</div><p class="subtitle">Milestone M4 - One camera-team report</p><dl><dt>Team</dt><dd>${esc(team)}</dd><dt>Project</dt><dd>${esc(spec.project)}</dd><dt>Date</dt><dd>${spec.date}</dd><dt>Owner</dt><dd>camera team</dd><dt>Node type</dt><dd>CameraNode; M4 instances Camera0, Camera1 (Camera2 future)</dd></dl><div class="cover-note">Two cameras (Camera0, Camera1) in one self-contained PDF, with post-M4 provision for Camera2. Each camera has its own identity, position and calibration. The common design, interfaces, timing budgets and test specification are described once. Target tests are specified; this report does not present unperformed tests as passed.</div><p class="small">Scope: two-camera M4 implementation and camera-team deliverables.<br>Requirement identifiers: F-VLT-n and NF-VLT-n.</p></div>`);

  b.push(h(1, '1. Node role and responsibility'));
  b.push(p(`${node.name} captures the ball and laser spot, calibrates its camera and publishes timestamped observations. This single report covers the camera team's node type and all three identically implemented instances. Each instance has its own fixed camera_id and measured calibration; the shared software, interfaces, budgets and test specification are described once. Owner: camera team. [F-VLT-1, F-VLT-2, F-VLT-12, F-VLT-17, F-VLT-44]`));
  b.push(table('CameraNode instance configuration', ['Instance', 'camera_id / monitor identity', 'Nominal optical origin', 'Common convention'], spec.nodes.map(instance => [instance.name, `${instance.id} / camera${instance.id}`, instance.position, 'Aim at ('+profile.calibration.look_at_mm.join(', ')+') mm; lens to resting centre '+geometry.cameras[instance.id].distance_to_rest_mm.toFixed(2)+' mm. Maximum 750 mm including measurement uncertainty. Nominal pose is never measured calibration.']), [17, 26, 27, 30]));
  b.push(p('The camera-team handoff consists of Observation and CameraCalibration to ControlNode, and camera telemetry/images plus raw message mirrors to MonitorLaptop. The node receives no application state or control message from another node. PTP clock traffic and separate administrative SSH are listed explicitly as additional interfaces. The M3 message type names are the message IDs; this report preserves those names. [F-VLT-18, F-VLT-23, F-VLT-44, NF-VLT-5, NF-VLT-10]'));
  b.push(table('Owned modules and their local role', ['Module / class', 'Code boundary', 'Responsibility', 'Requirements'], spec.modules, [17, 26, 40, 17]));
  b.push(p('Shared codec, UDP, configuration, clock, logging, health, monitoring and real-time loop interfaces are dependencies supplied through the approved common package. The camera team integrates and verifies them at this node boundary; this report assigns no new implementation work to another team. [F-VLT-23, F-VLT-24, NF-VLT-13, NF-VLT-14]'));
  b.push(p('Startup path: validate camera identity/setup -> initialise shared clock and sensor -> settle settings -> calibrate -> announce calibration -> capture/detect/publish. In normal operation the acquisition/detection process uses the newest complete frame only; a separate pose-check process and bounded logging/monitoring workers cannot block it. A moved or uncalibrated camera supplies no usable observations until a successful restart/calibration. [F-VLT-12, F-VLT-17, F-VLT-28, F-VLT-29, F-VLT-43, F-VLT-44, NF-VLT-6]'));
  b.push(p('Reference environment: clear 750 x 750 x 750 mm cube; right-handed mm coordinates, origin at a floor corner, x/y along floor and z up. Rest centre (375,375,300), pivot (375,375,1300), 50 mm white ball on a 1000 mm suspension; horizontal release 100-300 mm at any azimuth. Speed <=1000 mm/s, acceleration <=4000 mm/s^2. Grey background; ordinary ceiling light, no extra lamps or direct sun. Front faces/corner and camera sight bundles remain open. Cameras are mounted nominally about 740 mm from the resting centre; the acceptance bound is 750 mm including measurement uncertainty. [NF-VLT-1, NF-VLT-17, NF-VLT-21, NF-VLT-32, NF-VLT-36]'));

  b.push(h(2, '1.1 Compact geometry and calibration surfaces'));
  b.push(p('The camera needs the full ball movement and its calibration references in view. Complete-cube corner visibility is not required. The nominal audit uses a 2.75 mm lens, 1.4 um sensor pitch, 2x2 binning and the documented crop/resize: focal length '+geometry.nominal_focal_length_px.toFixed(2)+' px, pinhole FOV '+geometry.nominal_pinhole_fov_deg.map(v=>v.toFixed(2)).join(' x ')+' degrees. These are nominal calculation inputs, not measured camera intrinsics or an actual-lens FOV guarantee. The camera must calibrate itself; do not transmit the nominal audit matrix. [F-VLT-12, F-VLT-24, NF-VLT-35, NF-VLT-36]'));
  b.push(table('Nominal whole-ball audit; physical qualification pending', ['Camera','Required FOV, degrees','Minimum ball diameter','Complete marker counts: floor/x/y'], geometry.cameras.map(c=>['Camera'+c.id,c.required_ball_fov_deg.map(v=>v.toFixed(2)).join(' x '),c.minimum_ball_diameter_px.toFixed(1)+' px',Object.values(c.complete_readable_markers).join(' / ')]), [16,27,22,35]));
  b.push(p('Audit samples 61 radii x 720 azimuths per camera, includes the 25 mm sphere radius and leaves 10% of image width/height unused. All 14 reference positions and 75 scan points are checked; every scan/check point has at least two nominal views. The audit does not prove lens distortion, occlusion, marker readability, calibration conditioning or real-time performance. [F-VLT-12, NF-VLT-21, NF-VLT-32, NF-VLT-35, NF-VLT-36]'));
  b.push(table('Marker map, cube mm; IDs increase across each row', ['IDs / plane','Centres','Printed orientation U / V'], [
    ['0-5 / floor','u={290,470,650}, v={400,650}; P=(u,v,0)','U=(1,0,0); V=(0,-1,0)'],
    ['6-11 / x wall','u={290,470,650}, v={120,330}; P=(750,u,v)','U=(0,-1,0); V=(0,0,-1)'],
    ['12-17 / y wall','u={290,470,650}, v={120,330}; P=(u,750,v)','U=(1,0,0); V=(0,0,-1)']], [21,47,32]));
  b.push(p('DICT_4X4_50; 140 mm coded squares with 20 mm white margin, 180 mm overall. All pads fit the panels. Printed TL/TR/BR/BL corners: P-70U-70V, P+70U-70V, P+70U+70V, P-70U+70V. At least four complete readable markers on each of two planes are required; actual corners are independently measured. Focus, mode and crop are locked before calibration. [F-VLT-12, F-VLT-24]'));
  b.push(table('Nominal galvo scan: 25 grey points per panel', ['Panel / mapping','Local (u,v), mm'], ['floor','xwall','ywall'].map(plane=>[plane==='floor'?'Floor: (u,v,0)':plane==='xwall'?'X wall: (750,u,v)':'Y wall: (u,750,v)',profile.installation.galvo_scan_points.filter(s=>s.plane===plane).map(s=>'('+(plane==='floor'?[s.position_mm[0],s.position_mm[1]]:plane==='xwall'?[s.position_mm[1],s.position_mm[2]]:[s.position_mm[0],s.position_mm[2]]).join(',')+')').join('; ')]), [26,74]));
  b.push(p('Galvo origin ('+profile.installation.galvo_position_mm.join(', ')+') mm, neutral aim ('+profile.installation.galvo_look_at_mm.join(', ')+'). Largest nominal cube-corner half-angle '+geometry.galvo_corner_half_angle_deg.toFixed(3)+' degrees; 10% reserve requires '+geometry.galvo_required_half_angle_with_reserve_deg.toFixed(3)+' degrees usable half-angle. The selected >=15 degree optical range and DAC/driver levels remain physical checks. Arming points: '+profile.installation.arming_check_points_mm.map(p=>'('+p.join(', ')+')').join('; ')+' mm. Scan/check dwell <=250 ms; complete arming check <=1 s. Nominal scan points have >=10 mm marker-pad clearance. Version replacements for actual occlusion. [F-VLT-13, F-VLT-31, NF-VLT-32]'));
  b.push(table('Independently measured static reference positions', ['ID','Ball centre, mm'], reference.static_positions_mm.map((p,i)=>[String(i+1),'('+p.join(', ')+')']), [15,85]));
  b.push(p('These 14 positions span the qualified ball-motion volume; four cover the extreme horizontal directions. Use at least 80 frames per position per camera, <=2 mm independent coordinate uncertainty, three reference swings at 150/225/300 mm and all required negatives. Actual optical accuracy and the dataset remain qualification deliverables. [NF-VLT-21, NF-VLT-35]'));

  b.push(h(1, '2. Transactions and numerical timing contract'));
  b.push(p('Only T1, T3, T6 and T8 are transactions in the final M3 contract. Camera restart/reintegration and calibration are mode activities; camera absence, late data and synchronization loss are fault reactions. Monitoring is soft best effort. The camera participates in T1, T3 and T6 and has no stage in T8. M3 stage values below are budgets, not measured results. [NF-VLT-18, NF-VLT-26]'));
  b.push(table('M3 transaction participation and camera-owned budgets', ['ID / role', 'Camera stages', 'Complete-chain limit and interpretation', 'Requirements'], spec.transactions.map(r => [r[0] + ': ' + r[1], r[2], r[3], r[4]]), [16, 32, 35, 17]));
  b.push(table('How this node must stay within its allocations', ['Action', 'Numbers with units', 'Implementation obligation', 'Requirements'], spec.timingRules, [16, 32, 35, 17]));
  b.push(p('The following periodic-action subdivisions are selected M4 implementation targets. They refine the M3 allocations without changing any M3 requirement. Their feasibility remains to be measured on each Pi. The combined camera action stays <= 4 ms; smaller costs inside it are not added a second time. [F-VLT-12, F-VLT-44, NF-VLT-6, NF-VLT-33]'));
  b.push(table('M4 periodic-action execution allocations', ['Action', 'Period minimum / maximum', 'Action WCET target', 'Accounting / qualification'], spec.periodicActions.map(action => [action.name, `${action.period_min_ms.toFixed(3).replace(/\.000$/, '')}-${action.period_max_ms} ms`, `${action.cpu_wcet_ms} ms`, action.scope]), [24, 21, 17, 38]));
  b.push(p('A check only once per 1000 ms leaves no time for computation and propagation before the F-VLT-12 1 s exclusion deadline. The M4 schedule therefore caps checked-exposure gaps at 900 ms: 900 ms phase wait + 6 ms readout + 40 ms pose computation + 13 ms handoff + 25 ms last-observation ageing + 11 ms fusion wait = 995 ms. This is a conservative design allocation, not measured evidence; receiver invalidation depends on the reviewed policy in CAM-R09. [F-VLT-12, F-VLT-22, F-VLT-44, NF-VLT-33]'));
  b.push(p('T1 sum from M3: 19 + 4 + 1 + 11 + 1 + 1 + 3 + 1 = 41 ms, leaving 4 ms against 45 ms. The camera contributes the first 19 ms input, 4 ms action and its 1 ms outgoing transport. Remaining time is the continuation after Observation reaches ControlNode. T3 uses the same camera prefix, with immediate unsafe-condition handling downstream. T6 starts its 500 ms persistence interval at the first qualifying exposure; later camera stages run within that interval. [NF-VLT-18, NF-VLT-26]'));
  b.push(p('Freshness required by the receiving contract: observation age <= 25 ms at fusion; camera exposure skew <= 20 ms; prediction horizon and oldest source-to-use age <= 45 ms; target transport age <= 5 ms; sync-status age <= 100 ms; future-stamp tolerance 2 ms. The node must preserve the original exposure/sample times, even when a frame is late. [F-VLT-22, F-VLT-43]'));
  b.push(p('Camera loss in the M3 chain: no valid observation beyond 25 ms is detected at a fusion step. The full loss-reaction composition is 25 + 11 + 1 + 1 + 0.5 + 9 = 47.5 ms, against 100 ms; camera sync-loss composition is 20 + 24 + 11 + 11.5 = 66.5 ms, against 100 ms. This node marks synchronization honestly and must not extend freshness by retransmitting or restamping an old frame. [F-VLT-20, F-VLT-22, NF-VLT-23, NF-VLT-26, NF-VLT-27]'));
  b.push(p('Measured acceptance is not a formal real-time proof on this OS/Python platform. Each camera action must meet high-water mark <= 4 ms and execution time < period during a 10-min target run. The phase-sensitivity check uses measured update delay + period + execution time < the relevant temporal-accuracy limit, not only an average frame rate. [NF-VLT-18, NF-VLT-26, NF-VLT-33]'));

  b.push(h(1, '3. Interfaces, messages and physical connections'));
  b.push(table('Application message interface index', ['M3 message ID', 'Direction / endpoint', 'Content', 'Rate and size', 'Requirements'], [
    ['Observation', `${node.name} -> ControlNode`, 'Per-frame ball/spot, measurement identity, sensor times and sync state; full field table below.', 'One per captured frame, >= 80/s, design 80-120/s; <= 1400 bytes.', 'F-VLT-1, F-VLT-2, F-VLT-43'],
    ['CameraCalibration', `${node.name} -> ControlNode`, 'Session/setup/profile identity and calibrated intrinsic/distortion/pose model.', 'Every 500 ms; <= 1400 bytes.', 'F-VLT-12, F-VLT-24, F-VLT-44'],
    ['MonitorMessage', `${node.name} -> MonitorLaptop`, 'Camera status/health/diagnostics/event/image; full payload tables below.', 'Status <= 20 Hz; health/diagnostics 1 Hz; event at once; image <= 5 Hz. <= 60000 bytes/datagram.', 'F-VLT-37, F-VLT-38, F-VLT-39, F-VLT-40, NF-VLT-6, NF-VLT-8'],
    ['Observation / CameraCalibration mirror', `${node.name} -> MonitorLaptop`, 'Original datagram bytes copied unchanged. A mirror is not a MonitorMessage kind and does not add fields to the original message.', 'One best-effort copy per original send, at the same per-message rate; <= 1400 bytes.', 'F-VLT-39, NF-VLT-6'],
  ], [18, 19, 28, 22, 13]));
  b.push(p('Wire contract: exactly one UTF-8 JSON object per UDP datagram; schema_version = 1; type equals the message ID. int64 time values are decimal strings, finite floating-point values only, no NaN/Infinity. setup_revision is the full 64-hex SHA-256 of the fixed installation/profile/marker-map identity; calibration_id separately hashes the camera/session/mode/model. A session is one process incarnation; no new session grants permission to use an unknown calibration. Sequence counters are uint32, with wrap ordering 0 < (new-old) mod 2^32 < 2^31. [F-VLT-17, F-VLT-23, F-VLT-24, F-VLT-44, NF-VLT-27]'));
  b.push(table('Common envelope fields for camera state messages', ['Field', 'Type', 'Meaning'], [
    ['type', 'string', 'Observation or CameraCalibration; selects the decoder.'],
    ['schema_version', 'uint16', '1; incompatible versions rejected.'],
    ['session_id', 'string', '32 hexadecimal digits in the camera schema; changes on every camera-node process start.'],
    ['setup_revision', 'string', '64 hexadecimal digits; must match the validated installation manifest.'],
  ], [24, 18, 58]));
  const obs = [...messageFields('Observation'),
    ['profile_id, calibration_id', 'string', 'Profile VLT-CAM-2 and matching validated calibration identity.'],
    ['t_ball_sample_ns, t_spot_sample_ns', 'int64 or null', 'Original row-specific exposure times of ball and spot; null when the object is absent.'],
    ['exposure_us, analogue_gain', 'uint32, float32', 'Frozen sensor settings; design exposure 250-2000 us, gain 1-8, subject to qualification.'],
    ['t_readout_ns, t_detected_ns, t_sent_ns', 'int64', 'Stage boundaries in shared-clock nanoseconds, decimal strings, for chain attribution.'],
  ];
  b.push(table('Observation fields in addition to the common envelope', ['Field', 'Type', 'Meaning / constraints'], obs, [29, 22, 49]));
  b.push(p('Pixel convention: origin at the top-left, u right, v down, integer pixel centres; design image bounds 0 <= u <= 639 and 0 <= v <= 359 for 640 x 360. Ball radius is positive, in px; ball/spot may independently be null. If an object is null its per-object sample time is null. A changed image mode or lens position needs a matching profile and new calibration. Map row centres back to the actual sensor mode: active binned row=(v+0.5)*864/360-0.5; use the qualified driver timestamp origin and row time, never the resized row count or a twice-added crop offset. [F-VLT-1, F-VLT-2, F-VLT-24, F-VLT-43, F-VLT-44]'));
  b.push(p('Acquisition/calibration profile: initial exposure 1000 us, allowed 250-2000 us; analogue gain 1-8, digital gain 1; white-ball target luma 160-220 on the 8-bit plane. Exposure/gain/white balance and bounded startup autofocus settle within 5 s; switch to manual focus before calibration and lock all settings until restart. Use ArUco DICT_4X4_50, 18 IDs 0-17, 140 mm coded squares with 20 mm white border (180 mm total), minimum coded short side 12 px and ball diameter 14 px in the qualified volume. These are design targets whose optical feasibility remains CAM-R01/CAM-R06. [F-VLT-12, F-VLT-24, F-VLT-43, NF-VLT-17, NF-VLT-32]'));
  b.push(table('CameraCalibration fields in addition to the common envelope', ['Field', 'Type', 'Meaning / validation'], [
    ['camera_id', 'uint8', '0, 1 or 2 according to the CameraNode instance configuration table; unique and fixed per instance.'],
    ['profile_id', 'string', 'VLT-CAM-2 with the selected qualified image mode.'],
    ['calibration_id', 'string', 'Full SHA-256 of camera model plus camera/session/image-mode identity.'],
    ['K', '9 floats, row-major', 'Intrinsic matrix; positive focal lengths; all entries finite.'],
    ['distortion', '5 floats', 'k1, k2, p1, p2, k3 for the pinhole distortion model.'],
    ['R', '9 floats, row-major', 'Valid rotation from camera right/down/forward axes into cube axes.'],
    ['t_mm', '3 floats', 'Optical origin of this camera in cube coordinates, mm.'],
    ['reprojection_error_px', 'float', 'Residual <= 0.5 px; finite and nonnegative.'],
    ['marker_count, marker_ids', 'uint; unique uint list', 'Count equals list length. Profile: >= 4 complete markers on each of >= 2 planes, 8-18 total, IDs 0-17. Marker geometry is measured, not inferred from nominal positions.'],
  ], [29, 22, 49]));
  b.push(p('Calibration handoff is one-way: CameraCalibration repeats without an acknowledgement, while Observation refers to its calibration_id. A checking receiver uses frames only after matching calibration validation; an unknown calibration never causes frames to be queued for later use. A failed/moved camera stays unusable and publishes diagnostics. [F-VLT-12, F-VLT-17, F-VLT-44, NF-VLT-27]'));
  b.push(p('Image-plane consistency: CameraCalibration K and the ball/spot fields always describe the 640 x 360 Observation plane. If markers are detected on a larger stream, apply the exact crop/resize and pixel-centre transform to the intrinsics and marker coordinates. Pose checking uses the corresponding stream transform. Keep the qualified sensor mode fixed during tracking; do not switch to a different full-sensor mode for pose checks. Validate this with synthetic projections and target reprojection residuals. [F-VLT-12, F-VLT-24, F-VLT-43]'));
  b.push(p('Invalidation policy - M4 proposal pending receiver review (CAM-R09): when a running per-frame stream has no valid calibration, continue Observation with calibration_id equal to 64 zero hex digits. Never emit a matching CameraCalibration for this reserved unvalidated marker; stop re-announcing an invalidated model. Keep the actual clock synced flag, current session and advancing frame sequence. ControlNode already rejects unknown calibration IDs; review this explicit marker convention before implementation. A camera_moved diagnostic alone is insufficient to revoke a cached calibration. [F-VLT-12, F-VLT-23, F-VLT-24, F-VLT-44]'));
  b.push(table('MonitorMessage envelope', ['Field', 'Type', 'Meaning'], [
    ['type, schema_version', 'string, uint16', 'MonitorMessage, 1.'],
    ['node', 'string', 'camera0, camera1 or camera2 according to this instance\'s camera_id.'],
    ['session_id, monitor_seq', 'string, uint32', 'Camera process session; per-session MonitorMessage sequence +1, wraps; gaps mean incomplete monitoring.'],
    ['t_ns', 'int64', 'Shared-clock send/event time, encoded as a decimal string.'],
    ['kind', 'enum', 'This node sends status, health, diagnostics, event, image.'],
    ['payload', 'object', 'Kind-specific camera fields below.'],
  ], [29, 22, 49]));
  b.push(p('Monitoring contract status: M3 revision 34 marked the expanded payloads proposed, with joint review pending. This report repeats the complete camera-facing contract and assigns its review to the camera team in CAM-R05; it does not claim that cross-team approval occurred. Mirror traffic is the unchanged original Observation/CameraCalibration, outside the MonitorMessage envelope. [F-VLT-37, F-VLT-38, F-VLT-39, F-VLT-40, NF-VLT-6]'));
  b.push(p('History limitation: the current diagnostics summary carries the last 20 events and counters since start. It can supply current state to a fresh client, but cannot by itself reconstruct older event reasons. Full startup-history compliance with F-VLT-40 therefore remains unresolved until a bounded replay/retention rule is reviewed; CAM-L10 explicitly exercises more than 20 distinct events. [F-VLT-29, F-VLT-40]'));
  for (const [kind, fields] of monitorPayloads()) {
    const cameraFields = fields.map(r => [...r]);
    if (kind === 'status') cameraFields[0][2] = 'Calibration validated locally at the camera. This one-way protocol does not acknowledge whether ControlNode has adopted it.';
    if (kind === 'diagnostics') cameraFields[0][2] = 'Camera state: calibrated and pose_ok. No ControlNode or GalvoNode state is invented by this camera.';
    if (kind === 'event') {
      cameraFields[0][2] = 'Camera events include calibration_failed, camera_moved, sync_lost, sync_regained, setup_invalid and test-profile injection/fault_reaction where applicable.';
      cameraFields[3][2] = 'Camera-specific diagnostic details: reason, frame/calibration identity, residual or injection schedule entry as applicable.';
    }
    if (kind === 'image') cameraFields[0][2] = 'frame_seq of the Observation from the same frame (not a separate field named seq).';
    b.push(table('MonitorMessage camera payload: ' + kind, ['Field', 'Type', 'Meaning'], cameraFields, [29, 22, 49]));
  }
  b.push(p('Camera payload timing: status <= 20 Hz; health and diagnostics every 1 s; event enqueued at detection without waiting for a client; image <= 5/s and <= 320 x 240 px, jpeg_b64 <= 40 kB after encoding. Overlay coordinates are in the transmitted thumbnail pixels and match the same exposure/frame. Scale full-resolution detector coordinates consistently; never overlay the latest unrelated state on an older image. [F-VLT-38, F-VLT-39, F-VLT-40, NF-VLT-6, NF-VLT-8, NF-VLT-11]'));
  b.push(table('Sensors, signals and additional interfaces', ['Interface', 'Direction', 'Content / physical connection', 'Rate / activation', 'Requirements'], spec.io, [17, 13, 33, 24, 13]));
  b.push(p('The PTP packet rates and BCM22 trace mapping above are explicit M4 implementation selections; M3 did not fix them. They must be recorded and checked in the camera release/wiring manifest before target testing (CAM-R07). The M3 20 ms clock-status poll, 100 ms freshness and offset limits remain binding. Network endpoints/ports are static installation configuration shared with the receiving message ID; no address or credential is invented as a measured setup fact. [F-VLT-22, NF-VLT-5, NF-VLT-10, NF-VLT-13, NF-VLT-24, NF-VLT-29]'));

  b.push(h(1, '4. Hardware, software platform and deployment'));
  b.push(table('Camera platform and toolchain specification', ['Layer', 'Specification', 'Qualification / evidence', 'Requirements'], [
    ['Compute / sensor', 'Raspberry Pi 3 Model B+, Camera Module 3 Wide / Sony IMX708, rolling shutter, autofocus locked to a recorded manual lens position; 1536x864 10-bit sensor mode downscaled to 640x360, 15-pin CSI-2; wired 100 Mbit/s Ethernet.', 'Delivered sensor mode and field of view must pass CAM-I01 and CAM-T01. Published mode estimates are not qualification results.', 'NF-VLT-15, F-VLT-43'],
    ['Node OS', 'Minimal Raspberry Pi OS / Linux image, no desktop; Wi-Fi/Bluetooth and automatic updates off; only shared PTP adjusts time.', 'Record image checksum, architecture, kernel and service configuration in the camera release manifest. Exact deployed versions are measured/pinned before CAM-I06.', 'NF-VLT-13, NF-VLT-28'],
    ['Language / libraries', 'OS-supplied Python 3; NumPy, OpenCV Python bindings and picamera2/libcamera; shared message/clock/UDP package. Camera team does not introduce another production language.', 'Lock Python/ABI and dependency versions with the selected image; use the same numerical/detection code on host and target.', 'NF-VLT-13, NF-VLT-14, NF-VLT-22'],
    ['Scheduling / isolation', 'Acquisition process at SCHED_FIFO priority, pinned core; automatic garbage collection disabled inside the action and performed in slack. Pose check and JPEG/log/monitor workers outside the loop.', 'Account for interprocess transfer and GPIO probe cost inside the 4 ms camera action where applicable; measure high-water marks rather than infer guarantees from priority.', 'NF-VLT-6, NF-VLT-18, NF-VLT-19, NF-VLT-33'],
    ['Development / tests', 'Git-reviewed Python package; finite/range-checked JSON contracts; deterministic fixtures. M4 selects the Python standard-library unittest runner and unittest.mock for camera test doubles; numerical/image code is the same on host and target.', 'Planned invocation after test implementation: python3 -m unittest discover -s tests/camera. No target timing claim from a host run. Camera logic/contract tests precede release packaging.', 'NF-VLT-13, NF-VLT-14, NF-VLT-22'],
    ['Target timing bench', 'Saleae Logic 8, Logic 2 capture software/automation, >= 10 MS/s, 3.3 V logic inputs; common ground and checked trace-pin mapping.', 'No LED timing stimulus or photodiode is used. Sensor input and physical actuator portions are taken from timestamps/budgets, as M3 requires.', 'NF-VLT-5, NF-VLT-29'],
  ], [17, 35, 34, 14]));
  b.push(p('Deployment owner for this camera node: camera team. The following is the complete required installation procedure and its reproducibility contract, not a claim that a setup script or target image already exists. The team implements the recipe as a repeatable, version-controlled provision script and qualifies it on a fresh SD card. Shared release coordination is listed as an integration dependency in CAM-R07. [NF-VLT-10, NF-VLT-13, NF-VLT-28]'));
  b.push(table('How the code gets onto this camera node', ['Step', 'Procedure and required output', 'Check / rollback'], [
    ['1. Freeze release', 'Select a reviewed source commit and run the camera logic/contract tests. Build a release archive without the .git directory, author history, credentials or runtime recordings. Record source hash, image checksum, Python/library versions and fixture hashes.', 'The same source and dependency manifest must reproduce the camera package. No personal names or private keys in the archive. NF-VLT-13.'],
    ['2. Prepare SD image', 'Flash the selected Raspberry Pi OS image onto a fresh SD card. The provision recipe installs the camera package and pinned dependencies, disables excluded services and configures wired Ethernet/PTP.', 'Use no internet/uplink during acceptance. Retain the previous known-good SD image for rollback. NF-VLT-13, NF-VLT-28.'],
    ['3. Assign node identity', 'Install the installation manifest and node-role configuration with role=camera and the unique camera_id/monitor identity from the instance table: 0/camera0, 1/camera1 or 2/camera2. Set the expected sensor mode, measured marker map and receiving endpoints for Observation, CameraCalibration and monitoring.', 'Validate units, finite parameters, identity, profile and full setup hash before service start. No reused per-session camera calibration. F-VLT-24, F-VLT-44.'],
    ['4. Transfer release', 'During maintenance, copy the reviewed release/configuration over key-only SSH/SCP on the isolated team network, or place the identical files on the SD card offline. Install into a versioned release directory and select it while the camera service is stopped.', 'Verify archive checksum on the Pi. Keep the prior release intact; do not hot-reload configuration or run a command interface inside the detection process. NF-VLT-10, NF-VLT-13.'],
    ['5. Start and qualify', 'Start the clock, camera and support services through the provisioned service definition. The camera generates a new session, settles/calibrates and announces its model automatically; peer start order is unrestricted.', 'Run CAM-I02/I04/I06/I07 and the target timing cases. Record exact package/image/profile/wiring versions. F-VLT-12, F-VLT-17, F-VLT-28, NF-VLT-13.'],
    ['6. Update or roll back', 'Stop the camera service, select the reviewed replacement or retained prior release and matching configuration, then restart. Fetch bounded diagnostics separately if needed.', 'Every restart invalidates the old session and requires calibration; no stale model silently survives rollback. F-VLT-17, F-VLT-24, F-VLT-44.'],
  ], [17, 53, 30]));

  b.push(h(1, '5. Node test specification'));
  b.push(p('All cases below are specified acceptance procedures, not execution results. Owner and executor: camera team. Run logic tests on a workstation without hardware. Execute applicable I/O and target timing cases separately on Camera0, Camera1 and Camera2, with the instance identity in every evidence record; one instance passing does not qualify the others. The same Python logic and the shared tests apply to every instance. Target cases require the delivered sensor/Pi or explicitly named integration bench. Every case identifies its requirements, stimulus, expected result and time measurement. [NF-VLT-13, NF-VLT-22, NF-VLT-31, NF-VLT-33]'));
  b.push(p('Measurement protocol: use the sensor timestamp for exposure, CLOCK_MONOTONIC_RAW for local durations and the shared PTP clock for correlated stage stamps. Never subtract clocks from different domains without the documented conversion. GPIO full-second marks align the independent analyzer clock; g = 2 ms means cross-node ordering is asserted only beyond 4 ms. Report uncertainty explicitly, especially for the 1 ms network budget and <= 0.5 ms sensor mapping. [F-VLT-18, F-VLT-22, F-VLT-43, NF-VLT-24, NF-VLT-29]'));
  b.push(p('Stage stamps do not imply unobserved hardware edges: t_readout_ns marks frame availability, t_detected_ns completed detection/rectification, and t_sent_ns is sampled immediately before serialization/send; record the small serialization/probe interval separately. The GPIO send pulse follows the send call. Profile A has no receive-edge marker, so send-to-slot time includes transport and fusion wait. Physical mirror settling remains the 1 ms M3 budget under NF-VLT-29, not an optical measurement; the F-VLT-39 wording is reconciled in this amendment (CAM-R10). [F-VLT-39, NF-VLT-18, NF-VLT-24, NF-VLT-29]'));
  b.push(table('Reconstructing physical-origin bounds without double counting', ['Transaction', 'Bound assembled from the electrical trace and M3 budgets', 'Interpretation'], [
    ['T1', '23 ms + measured camera-send-to-GalvoNode-apply interval + 1 ms. The M3 electrical interval allocation is 17 ms, giving 41 ms.', '23 = 13 ms sampling phase + 6 ms readout + 4 ms camera action. The final 1 ms physical output is a budget, not an observed optical edge.'],
    ['T3, laser initially on', '23 ms + measured camera-send-to-enable-low interval + 8 ms. M3 electrical interval 15.5 ms gives 46.5 ms.', 'The LaserGuard poll is already inside the measured interval; do not add the full 9 ms output stage again. Only the unobserved 8 ms supply/decay is added.'],
    ['T6', '13 ms + first-qualifying-exposure-to-enable-low interval + 8 ms. M3 interval 514.5 ms gives 535.5 ms.', 'The interval already includes 500 ms persistence and later readout/action/transport. Do not add a second input or qualification window. Correlation uses the stated sensor-clock uncertainty.'],
  ], [18, 45, 37]));
  b.push(p('Use these as conservative reconstructed bounds with their uncertainty, alongside the raw electrical intervals. Trace points must have the stated send/apply semantics; an unqualified point makes the corresponding result UNRESOLVED. For T3 when the laser was already off, the endpoint is the alarm/safe-state event, not an old enable-low edge. Full physical-chain timing is not independently observed by this bench. [F-VLT-39, NF-VLT-18, NF-VLT-26, NF-VLT-29]'));
  b.push(p('Sample policy: 10-min loaded high-water-mark runs with monitoring off and maximum; the additional paused/disconnected profile tests isolation. Each in-scope fault matrix row is injected >= 10 times, with 10/10 timely correct reactions required. NF-VLT-29 further requires >= 100 samples for T1, T3 and target loss; use the larger applicable count. T6 and the other applicable reactions use >= 10 injections. The camera owns its sensing/telemetry evidence; a stub result never substitutes for downstream actuator evidence. [NF-VLT-9, NF-VLT-12, NF-VLT-26, NF-VLT-29, NF-VLT-34]'));
  for (const category of ['Logic', 'I/O', 'Target timing']) {
    b.push(h(2, '5.' + ({Logic: 1, 'I/O': 2, 'Target timing': 3}[category]) + '. ' + category + ' tests'));
    for (const t of spec.tests.filter(t => t.category === category)) {
      b.push(`<article class="block test-card"><h3>${esc(t.id)} <span>${esc(category)}</span></h3><p class="req-line">${esc(t.requirements.join(', '))}</p><p><strong>Setup / stimulus.</strong> ${md(t.input)}</p><p><strong>Expected result.</strong> ${md(t.expected)}</p><p><strong>Time measurement.</strong> ${md(t.timing)}</p></article>`);
    }
  }
  b.push(h(2, '5.4. Evidence record and pass decision'));
  b.push(p('Each execution record contains test ID, node identity, requirement IDs, source/image/setup/calibration identities, scenario/fixture hashes, operating/lighting profile, sample count, expected and observed values, timing origin/end/clock domain, instrument settings, uncertainty, raw-capture/log references and PASS/FAIL/UNRESOLVED. Use roles for execution/review ownership. No names, credentials, faces or Git author logs in exported evidence. An absent recording or unresolved measurement cannot be marked PASS. [F-VLT-29, NF-VLT-11, NF-VLT-13, NF-VLT-21, NF-VLT-29, NF-VLT-34]'));

  b.push(h(1, '6. Hardware-free tests, stubs and simulators'));
  b.push(p('The node main receives drivers, network links, clock and session-ID generator as dependencies. Fully isolated configuration: real CameraNode + Detector + Calibrator + PoseChecker + CameraModel, with SimFrameSource, SimClock, deterministic IDs, TracePin(None), fixture health metrics, bounded in-memory log sink, in-memory StateLink or UDP loopback, checking ControlNode stub and MonitorLaptop sink. Load picamera2/GPIO only when the real driver is selected. No actuator driver is loaded. These are specified implementation seams; the project currently supplies their architecture, not completed simulator code or test results. [NF-VLT-22, NF-VLT-31]'));
  b.push(table('Test-double contracts', ['Double / boundary', 'Interface', 'Input and injected faults', 'What it tests / limitation', 'Owner / requirements'], spec.simulators, [16, 22, 24, 24, 14]));
  b.push(p('A Scenario declares geometry, marker map, calibration model, exact ball/spot trajectory, exposure/row/readout times, delivery schedule, sync changes and seed. Fixture sets include the 14 static positions, release swings, no ball, spot only, spot-on-ball, laser-off negatives and outward carrying without a false run. Use the same geometry for rendered frames and protocol-level CameraNodeSim so consumers and image logic are not tested against different truths. [NF-VLT-21, NF-VLT-22, NF-VLT-31, NF-VLT-35]'));
  b.push(p('Isolation ladder: (1) run pure detection/model/calibration cases with synthetic frames; (2) run the full camera process against simulated hardware and peers; (3) run the real camera with checking peers; (4) integrate real peers one boundary at a time. Preserve schema/codec and clock injection across these steps. No simulator may drive a laser; actual sensing, electrical timing and geometry qualification remain target tests. [NF-VLT-22, NF-VLT-29, NF-VLT-31]'));

  b.push(h(1, '7. Open points and node risks'));
  b.push(p('M4 requires explicit owned risks. The following items are open qualification or integration work, not missing report sections. None is hidden by a fabricated measurement or a silent relaxation of a requirement. All owners are roles. [NF-VLT-13, NF-VLT-23, NF-VLT-33, NF-VLT-34]'));
  for (const r of spec.risks) {
    b.push(`<article class="block risk-card"><h3>${esc(r[0])}: ${esc(r[1])}</h3><p class="req-line">Owner: ${esc(r[3])} | ${esc(r[5])}</p><p><strong>Open point / consequence.</strong> ${md(r[2])}</p><p><strong>Closure evidence.</strong> ${md(r[4])}</p></article>`);
  }

  // Only direct report references are expanded, not the transitive requirements
  // referenced inside copied requirement text (which would copy the whole system).
  const ids = [...new Set(b.join('\n').match(/\b(?:NF|F)-VLT-\d+\b/g) || [])].sort(reqSort);
  const missing = ids.filter(id => !reqs.has(id));
  if (missing.length) throw new Error('Unknown requirement IDs: ' + missing.join(', '));
  const coverage = new Map();
  for (const t of spec.tests) for (const id of t.requirements) {
    if (!reqs.has(id)) throw new Error('Unknown test requirement: ' + id);
    coverage.set(id, [...(coverage.get(id) || []), t.id]);
  }
  const uncovered = ids.filter(id => !coverage.has(id));
  if (uncovered.length) throw new Error('Requirements without a local test: ' + uncovered.join(', '));
  b.push(h(1, '8. Requirement texts and local verification trace'));
  b.push(p('The following texts are copied from the current compact concept amendment. The original M3 requirements are retained except the explicitly declared reference-volume and physical-measurement clarifications; NF-VLT-36 adds the user-requested 750 mm camera-distance bound. Only typography, obsolete U-ID annotations and repository-internal section references are normalised. For system-wide requirements, the listed camera tests verify this node\'s contribution; they do not certify work outside this node. Repeated requirement texts and the interface/timing sections make this report independently readable.'));
  for (const id of ids) {
    const r = reqs.get(id);
    b.push(`<article class="block requirement"><h3>${esc(id)}</h3><p>${md(r[1])}</p><p class="small"><strong>Camera verification:</strong> ${esc(coverage.get(id).join(', '))}. Full system acceptance, where relevant, additionally needs integration evidence.</p></article>`);
  }
  b.push(h(1, '9. Basis and provenance'));
  b.push(p('Design basis: VLT concept version '+sourceVersion+', revision '+sourceRevision+', with the user-requested compact camera amendment dated 2 December 2026 (ADR-VLT-025). The original M3 architecture was approved on 19 November 2026; no new sponsor sign-off or physical qualification is claimed for the amendment. Message definitions, unchanged 45 ms timing budget and camera responsibilities are repeated here. Camera/calibration validity and monitoring receiver review remain CAM-R09/CAM-R05. This is a node design and test specification; node software and hardware test execution are not delivered by this document.'));
  return { html: b.join('\n'), ids, coverage: Object.fromEntries(coverage), tests: spec.tests.length };
}

const CSS = `
@page { size: A4; margin: 0; }
* { box-sizing: border-box; }
html, body { margin: 0; padding: 0; background: white; color: #172a35; font: 9.5pt/1.38 Arial, sans-serif; }
.page { width: 210mm; height: 297mm; padding: 24mm 18mm 18mm; position: relative; break-after: page; background: white; }
.page:last-child { break-after: auto; }
.content { height: 251mm; width: 174mm; }
.running { position: absolute; top: 9mm; left: 18mm; right: 18mm; padding-bottom: 3mm; border-bottom: .35mm solid #d5e0e5; color: #526a76; font-size: 8pt; display: flex; justify-content: space-between; }
.footer { position: absolute; bottom: 8mm; left: 18mm; right: 18mm; border-top: .2mm solid #d5e0e5; padding-top: 2mm; display: flex; justify-content: space-between; color: #526a76; font-size: 8pt; }
.block { margin: 0 0 3mm; }
p { margin: 0 0 2mm; overflow-wrap: anywhere; }
h1 { margin: 4mm 0 4mm; font-size: 18pt; line-height: 1.18; color: #123e51; letter-spacing: -.3pt; }
h2 { margin: 4mm 0 3mm; font-size: 13pt; color: #123e51; }
h3 { margin: 0 0 2mm; font-size: 10pt; line-height: 1.3; color: #123e51; overflow-wrap: anywhere; }
code { font: 8.7pt/1.35 Consolas, monospace; overflow-wrap: anywhere; }
table { width: 100%; border-collapse: collapse; table-layout: fixed; font-size: 8.3pt; line-height: 1.36; }
th { padding: 2mm; background: #e7f0f3; color: #123e51; text-align: left; vertical-align: top; font-weight: 700; }
td { padding: 2mm; border-bottom: .2mm solid #dde6ea; vertical-align: top; overflow-wrap: anywhere; }
tr:nth-child(even) td { background: #f7fafb; }
table code { font-size: 8pt; }
.test-card, .risk-card { padding: 3mm 3.5mm; border: .2mm solid #d5e0e5; border-left: 1mm solid #3c8594; border-radius: 1mm; }
.test-card h3 span { color: #526a76; float: right; font-size: 8pt; font-weight: 400; }
.req-line { font-size: 8pt; color: #526a76; margin-bottom: 2mm; }
.requirement { padding-bottom: 2mm; border-bottom: .2mm solid #d5e0e5; }
.small { font-size: 8pt; color: #526a76; }
.cover { padding-top: 19mm; }
.eyebrow { text-transform: uppercase; letter-spacing: 1.4pt; font-size: 9pt; color: #527682; margin-bottom: 12mm; }
.cover h1 { font-size: 32pt; line-height: 1.1; margin: 0 0 8mm; }
.node-title { font-size: 26pt; color: #287c8d; font-weight: 700; }
.subtitle { font-size: 16pt; margin-top: 2mm; }
dl { display: grid; grid-template-columns: 30mm 1fr; gap: 2.5mm 4mm; margin: 10mm 0; }
dt { color: #526a76; } dd { margin: 0; font-weight: 600; }
.cover-note { background: #edf4f6; padding: 5mm; border-left: 1mm solid #287c8d; margin: 9mm 0; }
@media screen { body { background: #dce5e9; } .page { margin: 8mm auto; box-shadow: 0 1mm 4mm #0002; } }
@media print { .page { margin: 0; box-shadow: none; } }
`;

// Pagination uses actual browser layout, repeats every table header, keeps test
// cards/requirements together, and checks the resulting content rectangles.
const PAGINATE = `
(function () {
  const source = document.getElementById('report-blocks').content;
  const pages = document.getElementById('pages');
  const header = document.querySelector('meta[name="report-header"]').content;
  const footer = document.querySelector('meta[name="report-footer"]').content;
  let page, content;
  function newPage() {
    page = document.createElement('section'); page.className = 'page';
    const top = document.createElement('div'); top.className='running';
    const left = document.createElement('span'); left.textContent=header;
    const right = document.createElement('span'); right.textContent='M4 | Node design and tests';
    top.append(left,right); content=document.createElement('main'); content.className='content';
    const foot=document.createElement('div'); foot.className='footer';
    const f=document.createElement('span'); f.textContent=footer;
    const n=document.createElement('span'); n.className='number'; foot.append(f,n);
    page.append(top,content,foot); pages.append(page);
  }
  function fits() { return content.scrollHeight <= content.clientHeight + 1; }
  function add(block) {
    content.append(block);
    if (!fits()) { content.removeChild(block); if(content.children.length) newPage(); content.append(block); }
    if (!fits()) throw new Error('Single report block exceeds page: ' + block.textContent.slice(0,90));
  }
  newPage();
  const blocks = Array.from(source.children);
  for (let i=0;i<blocks.length;i++) {
    const original=blocks[i];
    if (original.classList.contains('cover')) { add(original.cloneNode(true)); newPage(); continue; }
    if (original.classList.contains('table-block')) {
      const input=original.querySelector('table');
      const rs=Array.from(input.querySelectorAll('tbody > tr'));
      let shell, table, tbody;
      function part(continued) {
        shell=original.cloneNode(false);
        const title=original.querySelector('h3').cloneNode(true);
        if(continued) title.textContent+=' (continued)';
        table=input.cloneNode(false);
        const cols=input.querySelector('colgroup'); if(cols) table.append(cols.cloneNode(true));
        table.append(input.querySelector('thead').cloneNode(true));
        tbody=document.createElement('tbody'); table.append(tbody); shell.append(title,table); content.append(shell);
      }
      part(false);
      for (const row of rs) {
        const copy=row.cloneNode(true); tbody.append(copy);
        if(!fits()) {
          tbody.removeChild(copy);
          if(!tbody.children.length) shell.remove();
          newPage(); part(tbody.children.length > 0);
          tbody.append(copy);
          if(!fits()) throw new Error('Single table row exceeds page: '+copy.textContent.slice(0,90));
        }
      }
    } else {
      const copy=original.cloneNode(true);
      if (/^H[12]$/.test(original.tagName)) {
        // Keep the heading with the actual following paragraph/card, or the
        // first table row, rather than a fixed amount of blank space.
        content.append(copy);
        const reserve=blocks[i+1] ? blocks[i+1].cloneNode(true) : document.createElement('div');
        if(reserve.classList.contains('table-block')) {
          const nextRows=Array.from(reserve.querySelectorAll('tbody > tr'));
          nextRows.slice(1).forEach(r=>r.remove());
        }
        content.append(reserve);
        const ok=fits(); reserve.remove(); copy.remove();
        if(!ok && content.children.length) newPage();
      }
      add(copy);
    }
  }
  const all=Array.from(pages.children);
  all.forEach((p,i)=>{p.querySelector('.number').textContent='Page '+(i+1)+' / '+all.length;});
  const overflow=all.filter(p=>p.querySelector('.content').scrollHeight>p.querySelector('.content').clientHeight+1).length;
  const status=document.createElement('meta'); status.name='m4-layout';
  status.content=JSON.stringify({pages:all.length,overflows:overflow,tests:document.querySelectorAll('.test-card').length,requirements:document.querySelectorAll('.requirement').length});
  document.head.append(status); document.documentElement.dataset.ready='true';
})();
`;

function documentHtml(node, report) {
  return `<!doctype html><html lang="en"><head><meta charset="utf-8"><title>${esc(team)} - M4 - ${esc(node.name)}</title><meta name="author" content="camera team"><meta name="report-header" content="${esc(team)} | ${esc(node.name)}"><meta name="report-footer" content="Owner: camera team | ${spec.date}"><style>${CSS}</style></head><body><div id="pages"></div><template id="report-blocks">${report.html}</template><script>${PAGINATE}</script></body></html>`;
}

function findBrowser() {
  const explicit = option('--browser', process.env.M4_BROWSER);
  const candidates = [explicit,
    'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',
    'C:/Program Files/Google/Chrome/Application/chrome.exe',
    'C:/Program Files/Microsoft/Edge/Application/msedge.exe'];
  const core = 'C:/Program Files (x86)/Microsoft/EdgeCore';
  if (fs.existsSync(core)) for (const version of fs.readdirSync(core).sort().reverse()) candidates.push(path.join(core, version, 'msedge.exe'));
  const found = candidates.find(p => p && fs.existsSync(p));
  if (!found) throw new Error('No local Chromium executable found; supply --browser. No installation or network was attempted.');
  return found;
}
let browserRun = 0;
function chromium(browser, extra, htmlPath) {
  const flags = ['--headless=new', '--disable-gpu', '--disable-gpu-sandbox', '--no-sandbox', '--in-process-gpu', '--disable-software-rasterizer', '--no-first-run', '--no-default-browser-check',
    '--disable-background-networking', '--disable-component-update', '--disable-sync', '--disable-extensions',
    '--disable-features=msEdgeSidebarV2,Translate,OptimizationHints,MediaRouter',
    '--allow-file-access-from-files', '--no-pdf-header-footer',
    '--user-data-dir=' + path.join(TMP, 'browser-profile-' + process.pid + '-' + (++browserRun)), ...extra, pathToFileURL(htmlPath).href];
  const result = cp.spawnSync(browser, flags, { encoding: 'utf8', windowsHide: true, timeout: 90000, maxBuffer: 16 * 1024 * 1024 });
  if (result.error) throw result.error;
  if (result.status !== 0) throw new Error('Chromium failed: ' + result.stderr.slice(-1200));
  return result;
}
function privacyCheck(html) {
  const plain = html.replace(/<[^>]+>/g, ' ');
  const banned = [process.env.USERNAME, process.env.USER].filter(Boolean);
  const profilePath = path.join(BUILD, '..', 'profile', 'profile.md');
  for (const line of fs.readFileSync(profilePath, 'utf8').split(/\r?\n/)) {
    if (/\*\*(?:Sponsor|Contact)/i.test(line)) banned.push(line.split('**')[2].split('(')[0].trim());
  }
  const history = cp.spawnSync('git', ['log', '--all', '--format=%an%x00%cn%x00%ae%x00%ce'], { encoding: 'utf8', windowsHide: true });
  if (history.status === 0) for (const value of history.stdout.split(/[\0\r\n]/)) {
    if (value.includes('@') || (value.trim().includes(' ') && !/team|bot|github|codex/i.test(value))) banned.push(value.trim());
  }
  const leaked = banned.filter(x => x.length > 3 && plain.toLowerCase().includes(x.toLowerCase()));
  if (leaked.length) throw new Error('Personal identity found in generated report; count=' + leaked.length);
  if (/BEGIN (?:RSA |OPENSSH |EC )?PRIVATE KEY|password\s*[:=]\s*["'][^"']+["']/i.test(plain)) throw new Error('Possible credential in report');
}

fs.mkdirSync(OUT, { recursive: true });
fs.mkdirSync(TMP, { recursive: true });
const supportingSourceSha256 = Object.fromEntries(['build_m4_camera.js', 'm4_camera_content.js', 'camera_geometry.js', '../decisions/ADR-VLT-016-reference-setup-and-room-lighting.md', '../decisions/ADR-VLT-020-camera-acquisition-and-handoff-profile.md', '../decisions/ADR-VLT-025-compact-camera-layout.md', '../VLT/camera-profile.json', '../VLT/camera-observation.schema.json', '../VLT/camera-calibration.schema.json', '../VLT/camera-reference-plan.json'].map(relative => [relative, crypto.createHash('sha256').update(fs.readFileSync(path.join(HERE, relative))).digest('hex')]));
const manifest = { team, milestone: 'M4', date: spec.date, scope: 'camera team; one report for the CameraNode type', sourceRevision, sourceVersion, sourceFile: path.relative(BUILD, CONCEPT).replace(/\\/g, '/'), sourceSha256: hash, supportingSourceSha256, reports: [] };
const browser = args.includes('--html-only') ? null : findBrowser();
for (const node of [{ name: 'CameraNode' }]) {
  const report = blocks(node);
  const html = documentHtml(node, report);
  privacyCheck(html);
  const stem = `DRS_M4_${safeTeam}_${node.name}`;
  const htmlPath = path.join(TMP, stem + '.html');
  const pdfPath = path.join(OUT, stem + '.pdf');
  fs.writeFileSync(htmlPath, html);
  let layout;
  if (browser) {
    const preflight = chromium(browser, ['--dump-dom', '--virtual-time-budget=2000'], htmlPath);
    fs.writeFileSync(path.join(TMP, stem + '.dom.html'), preflight.stdout);
    const match = /<meta name="m4-layout" content="([^"]+)"/.exec(preflight.stdout);
    if (!match) throw new Error('Pagination did not complete: ' + preflight.stderr.slice(-900));
    layout = JSON.parse(match[1].replace(/&quot;/g, '"').replace(/&amp;/g, '&'));
    if (layout.overflows || layout.tests !== report.tests || layout.requirements !== report.ids.length) throw new Error('Layout or content preflight failed: ' + JSON.stringify(layout));
    chromium(browser, ['--print-to-pdf=' + pdfPath, '--virtual-time-budget=2000'], htmlPath);
    if (!fs.existsSync(pdfPath) || fs.statSync(pdfPath).size < 10000) throw new Error('Missing or empty PDF: ' + stem);
  }
  manifest.reports.push({ node: node.name, cameraIds: spec.nodes.map(instance => instance.id), pdf: path.relative(HERE, pdfPath).replace(/\\/g, '/'),
    html: path.relative(HERE, htmlPath).replace(/\\/g, '/'), requirements: report.ids, tests: report.tests, coverage: report.coverage, layout,
    sha256: fs.existsSync(pdfPath) ? crypto.createHash('sha256').update(fs.readFileSync(pdfPath)).digest('hex') : undefined });
  console.log(stem + (layout ? `: ${layout.pages} pages, ${report.ids.length} requirements, ${report.tests} test cases; layout PASS` : ': HTML ready'));
}
fs.writeFileSync(path.join(TMP, 'manifest.json'), JSON.stringify(manifest, null, 2) + '\n');
