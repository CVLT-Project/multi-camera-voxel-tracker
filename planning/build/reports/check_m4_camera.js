#!/usr/bin/env node
'use strict';

/** Verify the single camera-node-type PDF, not only its HTML source.
 * Uses a local PDF.js distribution, e.g. the installed VS Code PDF extension.
 * node planning/build/reports/check_m4_camera.js [--pdfjs <pdf.js>]
 * No npm installation, remote request or target-hardware test is performed.
 */
const fs = require('node:fs');
const path = require('node:path');
const cp = require('node:child_process');
const crypto = require('node:crypto');
const spec = require('./m4_camera_content');
const HERE = __dirname;
const TMP = path.join(HERE, 'tmp', 'm4-camera');
const manifest = JSON.parse(fs.readFileSync(path.join(TMP, 'manifest.json'), 'utf8'));
function assert(ok, message) { if (!ok) throw new Error(message); }
function findPdfJs() {
  const i = process.argv.indexOf('--pdfjs');
  if (i >= 0) return process.argv[i + 1];
  const ext = path.join(process.env.USERPROFILE || process.env.HOME, '.vscode', 'extensions');
  if (fs.existsSync(ext)) for (const dir of fs.readdirSync(ext).filter(n => n.startsWith('tomoki1207.pdf-')).sort().reverse()) {
    const candidate = path.join(ext, dir, 'lib', 'build', 'pdf.js');
    if (fs.existsSync(candidate)) return candidate;
  }
  throw new Error('Supply --pdfjs with a local PDF.js distribution; nothing was installed.');
}
const pdfJsPath = findPdfJs();
const pdfjs = require(pdfJsPath);
pdfjs.GlobalWorkerOptions.workerSrc = path.join(path.dirname(pdfJsPath), 'pdf.worker.js');

const sourceBytes = fs.readFileSync(path.join(HERE, '..', 'VLT', '20-concept.v2.md'));
const source = sourceBytes.toString('utf8').replace(/\r\n/g, '\n');
const requirementText = new Map();
for (const line of source.split('\n')) {
  if (/^\| (?:NF|F)-VLT-\d+ \|/.test(line)) {
    const parts = line.slice(1, line.lastIndexOf('|')).split(' | ').map(s => s.trim());
    if (!requirementText.has(parts[0])) requirementText.set(parts[0], parts[1]);
  }
}
function canonical(s) {
  return s.replace(/\s*\(was U-VLT-\d+\)/g, '')
    .replace(/§11\.1/g, 'the interface contract in this report')
    .replace(/§11\.2/g, 'the timing contract in this report')
    .replace(/§11\.7/g, 'the timing measurement method in this report')
    .replace(/§\s*\d+(?:\.\d+)?/g, 'the applicable specification')
    .replace(/\(rev \d+[^)]*\)/g, '').normalize('NFKC').toLowerCase().replace(/[^a-z0-9]/g, '');
}
function tableRows(block) {
  return block.split('\n').filter(line => /^\|/.test(line) && !/^\|\s*[-:]+/.test(line))
    .map(line => line.slice(1, line.lastIndexOf('|')).split('|').map(cell => cell.trim())).slice(1);
}
function transactionStages(id) {
  const start = source.indexOf('\n#### ' + id + ' ');
  assert(start >= 0, 'Missing M3 transaction ' + id);
  const rest = source.slice(start + 1);
  const next = /\n#{1,4} /.exec(rest);
  return tableRows(rest.slice(0, next ? next.index : undefined)).filter(row => /^\d+$/.test(row[0]));
}
function stageMs(row) {
  const matches = [...row[6].matchAll(/\*\*(\d+(?:\.\d+)?)\s*ms\*\*/g)];
  assert(matches.length === 1, 'Expected one explicit M3 worst-case duration: ' + row[6]);
  return Number(matches[0][1]);
}
const privateIdentities = [process.env.USERNAME, process.env.USER].filter(Boolean);
const profilePath = path.join(HERE, '..', '..', 'profile', 'profile.md');
for (const line of fs.readFileSync(profilePath, 'utf8').split(/\r?\n/)) {
  if (/\*\*(?:Sponsor|Contact)/i.test(line)) privateIdentities.push(line.split('**')[2].split('(')[0].trim());
}
const git = cp.spawnSync('git', ['log', '--all', '--format=%an%x00%cn%x00%ae%x00%ce'], { encoding: 'utf8', windowsHide: true });
if (git.status === 0) for (const value of git.stdout.split(/[\0\r\n]/)) {
  if (value.includes('@') || (value.trim().includes(' ') && !/team|bot|github|codex/i.test(value))) privateIdentities.push(value.trim());
}

async function main() {
  const reportResults = [];
  const semanticChecks = [];
  assert(crypto.createHash('sha256').update(sourceBytes).digest('hex') === manifest.sourceSha256, 'M3 source changed after PDF generation');
  assert(manifest.supportingSourceSha256, 'Regenerate the report to bind its current supporting sources');
  for (const [relative, expected] of Object.entries(manifest.supportingSourceSha256)) {
    const actual = crypto.createHash('sha256').update(fs.readFileSync(path.join(HERE, relative))).digest('hex');
    assert(actual === expected, 'Supporting source changed after PDF generation: ' + relative);
  }
  const txExpected = { T1: 41, T3: 46.5, T6: 535.5 };
  for (const [id, expected] of Object.entries(txExpected)) {
    const stages = transactionStages(id);
    const sum = stages.map(stageMs).reduce((a, b) => a + b, 0);
    assert(Math.abs(sum - expected) < 1e-9, id + ': final M3 arithmetic changed');
    assert(spec.transactions.find(row => row[0] === id)[3].includes(sum + ' ms'), id + ': report total differs from M3');
  }
  for (const id of ['T1', 'T3']) {
    const stages = transactionStages(id).map(stageMs);
    assert(stages[0] === 19 && stages[1] === 4 && stages[2] === 1, id + ': camera contribution differs from report');
  }
  const t1 = transactionStages('T1').map(stageMs), t3 = transactionStages('T3').map(stageMs), t6 = transactionStages('T6').map(stageMs);
  assert(t1.slice(2, 7).reduce((a, b) => a + b, 0) === 17, 'T1 electrical reconstruction differs from M3');
  assert(t3.slice(2, 7).reduce((a, b) => a + b, 0) + 1 === 15.5, 'T3 electrical reconstruction differs from M3');
  assert(t6.slice(1, -1).reduce((a, b) => a + b, 0) + 1 === 514.5, 'T6 exposure-to-enable reconstruction differs from M3');
  semanticChecks.push('M3 T1/T3/T6 stage sums and 19+4+1 ms camera contribution');
  semanticChecks.push('Reconstructed electrical intervals 17/15.5/514.5 ms with physical-budget portions added once');
  assert(manifest.reports.length === 1 && manifest.reports[0].node === 'CameraNode', 'Expected exactly one camera-node-type report');
  for (const report of manifest.reports) {
    const file = path.join(HERE, report.pdf);
    const bytes = fs.readFileSync(file);
    assert(crypto.createHash('sha256').update(bytes).digest('hex') === report.sha256, 'PDF changed after manifest generation');
    const doc = await pdfjs.getDocument({ data: new Uint8Array(bytes), disableFontFace: true }).promise;
    assert(doc.numPages === report.layout.pages, report.node + ': PDF/HTML page count mismatch');
    assert(doc.numPages > 8, report.node + ': unexpectedly incomplete report');
    let allText = '';
    const boundsErrors = [];
    for (let n = 1; n <= doc.numPages; n++) {
      const page = await doc.getPage(n);
      const items = (await page.getTextContent()).items;
      const pageText = items.map(i => i.str || '').join(' ');
      if (n === 1) assert(pageText.includes('Two cameras in one self-contained PDF.') || pageText.includes('All cameras in one self-contained PDF.'), 'Title page must explicitly cover the cameras in one PDF');
      allText += pageText + '\n';
      assert(pageText.includes('Page ' + n + ' / ' + doc.numPages), report.node + ': missing page footer ' + n);
      assert(pageText.includes(manifest.team + ' | ' + report.node), report.node + ': missing running identity ' + n);
      const view = page.getViewport({ scale: 1 });
      for (const item of items.filter(i => i.str && i.str.trim())) {
        const x = item.transform[4], y = item.transform[5];
        if (x < 27 || x + item.width > view.width - 27 + 1 || y < 16 || y > view.height - 16) boundsErrors.push({ page: n, x, y, width: item.width });
      }
    }
    assert(!boundsErrors.length, report.node + ': out-of-bounds PDF text: ' + JSON.stringify(boundsErrors.slice(0, 3)));
    const meta = await doc.getMetadata();
    const searchable = allText + '\n' + JSON.stringify(meta.info);
    assert(meta.info.Title === manifest.team + ' - M4 - ' + report.node, report.node + ': title metadata mismatch');
    assert(!/TODO|\bTBD\b|\bundefined\b|<team>|<node>|file:\/\/|20-concept\.md|BEGIN .*PRIVATE KEY/i.test(searchable), report.node + ': placeholder, internal path or key marker');
    assert(!/§\s*\d/.test(allText), report.node + ': unexpanded external section reference');
    for (const identity of privateIdentities) assert(identity.length < 4 || !searchable.toLowerCase().includes(identity.toLowerCase()), report.node + ': personal identity detected');
    const canon = canonical(allText);
    assert(!/IMX219|Camera Module v2\.1|640\s*x\s*480|1920\s*x\s*1440|30 ms detection|provides >60/i.test(allText), 'Obsolete camera, pixel plane, FOV or deadline survived in PDF');
    for (const phrase of ['VLT-CAM-2','640 x 360','1536x864','NF-VLT-36','750 mm','14 reference']) assert(canon.includes(canonical(phrase)), 'Missing compact design binding: '+phrase);
    for (const test of spec.tests) {
      assert(allText.includes(test.id), report.node + ': missing test ' + test.id);
      for (const req of test.requirements) assert(report.requirements.includes(req), 'Test requirement missing from self-contained requirement register: ' + req);
      for (const field of ['input', 'expected', 'timing']) assert(canon.includes(canonical(test[field])), report.node + ': stale or changed test content: ' + test.id + '.' + field);
    }
    for (const label of ['Setup / stimulus.', 'Expected result.', 'Time measurement.']) {
      const count = allText.split(label).length - 1;
      assert(count === spec.tests.length, report.node + ': incomplete test fields: ' + label + ' ' + count);
    }
    for (const req of report.requirements) {
      assert(report.coverage[req] && report.coverage[req].length, 'Requirement lacks a test: ' + req);
      assert(canon.includes(canonical(requirementText.get(req))), report.node + ': full M3 requirement text missing or changed: ' + req);
    }
    for (const term of ['Observation', 'CameraCalibration', 'MonitorMessage', 't_readout_ns', 't_detected_ns', 't_sent_ns', 'jpeg_b64', 'SimFrameSource', 'SimClock', 'SCHED_FIFO', '45 ms']) assert(allText.includes(term), report.node + ': missing interface/toolchain term ' + term);
    assert(report.cameraIds.join(',') === '0,1', 'Camera instance identities missing from report manifest');
    for (const instance of spec.nodes) {
      assert(allText.includes(instance.name) && allText.includes('camera' + instance.id), 'Missing camera instance binding: ' + instance.name);
      const signed = value => value.replace(/\u2212/g, '-').replace(/\s+/g, '');
      assert(signed(allText).includes(signed(instance.position)), 'Missing or sign-changed camera instance geometry: ' + instance.name);
    }
    for (const phrase of ['M4 periodic-action execution allocations', '995 ms', 'M4 proposal pending receiver review', 'CAM-R09', 'CAM-R10', 'no independent receive edge']) {
      assert(canon.includes(canonical(phrase)), 'Missing reviewed design constraint: ' + phrase);
    }
    assert(!/photodiode recording|independent timing instrument and photodiode/.test(allText), 'Obsolete optical timing bench introduced');
    reportResults.push({ node: report.node, pages: doc.numPages, requirements: report.requirements.length, tests: spec.tests.length,
      status: 'PASS', checks: ['actual PDF text and metadata', 'full copied M3 requirement texts', 'requirement-to-test coverage', 'test field completeness', 'page count and running identity', 'text bounds', 'personal-data scan'] });
    console.log(report.node + ': PDF verification PASS (' + doc.numPages + ' pages, ' + report.requirements.length + ' requirements, ' + spec.tests.length + ' tests)');
    await doc.destroy();
  }
  const profile = JSON.parse(fs.readFileSync(path.join(HERE, '..', 'VLT', 'camera-profile.json'), 'utf8'));
  assert(profile.timing.prediction_horizon_max_ms === 45 && profile.timing.target_source_max_age_at_use_ms === 45 && profile.timing.clock_status_period_ms === 20, 'Camera profile differs from final M3 limits');
  const budgetSum = Object.entries(profile.tracking_budget_ms).filter(([k]) => k !== 'total').reduce((n, [, v]) => n + v, 0);
  assert(budgetSum === 45 && profile.tracking_budget_ms.reserve === 4, 'Camera profile timing budget does not close');
  const referenceBlock = source.split('### 11.5 Reference installation')[1].split('### 11.6')[0].replace(/\u2212/g, '-');
  const cameraSource = referenceBlock.split('cameras at ')[1].split(' mm aimed at')[0];
  const sourcePositions = [...cameraSource.matchAll(/\((-?\d+),\s*(-?\d+),\s*(-?\d+)\)/g)].map(match => match.slice(1).map(Number));
  assert(sourcePositions.length === 3, 'Expected three camera origins in M3 reference installation');
  for (const instance of spec.nodes) {
    const position = instance.position.match(/-?\d+/g).map(Number);
    assert(JSON.stringify(position) === JSON.stringify(sourcePositions[instance.id]), 'Camera origin differs from M3: ' + instance.name);
    assert(JSON.stringify(position) === JSON.stringify(profile.calibration.camera_positions_mm[instance.id]), 'Camera origin differs from profile: ' + instance.name);
  }
  semanticChecks.push('All three camera IDs and signed current-concept/profile origin coordinates');
  assert(manifest.sourceFile === 'VLT/20-concept.v2.md' && manifest.sourceVersion === '0.2', 'Wrong compact concept baseline');
  assert(fs.readFileSync(path.join(HERE,'..','00-build.md'),'utf8').includes('VLT/20-concept.v2.md'), 'Director baseline differs from report');
  assert(profile.profile_id === 'VLT-CAM-2' && profile.image.width_px === 640 && profile.image.height_px === 360, 'Wrong profile or pixel plane');
  assert(profile.hardware.camera_model.includes('IMX708') && profile.hardware.camera_model.includes('rolling shutter') && !profile.hardware.camera_model.includes('global shutter'), 'Wrong sensor/shutter binding');
  assert(JSON.stringify(profile.hardware.sensor_mode.output_size_px) === '[1536,864]' && JSON.stringify(profile.hardware.sensor_mode.native_crop_xywh) === '[768,432,3072,1728]', 'Wrong native mode/crop');
  for (const action of spec.periodicActions) {
    const configured = profile.periodic_actions.find(candidate => candidate.name === action.name);
    assert(configured, 'Camera periodic action missing from profile: ' + action.name);
    for (const key of ['period_min_ms', 'period_max_ms', 'cpu_wcet_ms']) assert(action[key] === configured[key], 'Periodic allocation mismatch: ' + action.name + '.' + key);
    assert(action.cpu_wcet_ms < action.period_min_ms && action.period_min_ms <= action.period_max_ms, 'Invalid periodic timing allocation: ' + action.name);
  }
  const pose = spec.periodicActions.find(action => action.name === 'pose_check');
  const poseResponse = pose.period_max_ms + 6 + pose.cpu_wcet_ms + pose.handoff_max_ms + profile.timing.observation_max_age_ms + 11;
  assert(poseResponse === 995 && poseResponse < 1000, 'Moved-camera response allocation does not close');
  assert(profile.calibration.pose_check_max_exposure_gap_ms === pose.period_max_ms && profile.calibration.pose_check_cpu_wcet_ms === pose.cpu_wcet_ms && profile.calibration.pose_invalidation_handoff_max_ms === pose.handoff_max_ms, 'Pose-check profile differs from M4 allocation');
  assert(!profile.periodic_actions.some(action => ['capture', 'detection'].includes(action.name)), 'Separate capture/detection budgets could double-count the 4 ms camera action');
  assert(spec.periodicActions.find(action => action.name === 'monitor_image_encoding').period_min_ms >= 200, 'Image schedule could exceed 5 Hz');
  semanticChecks.push('M4 periodic WCET/period ledger, no 4 ms double counting, 995 ms pose-response allocation, image rate <=5 Hz');
  const schema = JSON.parse(fs.readFileSync(path.join(HERE, '..', 'VLT', 'camera-observation.schema.json'), 'utf8'));
  for (const field of ['t_readout_ns', 't_detected_ns', 't_sent_ns']) assert(schema.required.includes(field) && schema.properties[field].$ref === '#/$defs/time', 'Stage-stamp schema not aligned: ' + field);
  assert(new RegExp(schema.properties.calibration_id.pattern).test('0'.repeat(64)), 'Proposed unvalidated marker must remain schema-conformant state data');
  semanticChecks.push('Stage-stamp schema and explicitly proposed unknown-calibration marker; peer approval remains open');
  const reference = JSON.parse(fs.readFileSync(path.join(HERE, '..', 'VLT', 'camera-reference-plan.json'), 'utf8'));
  assert(reference.reference_method.physical_end_to_end.includes('no optical stimulus or sensor'), 'Camera reference plan still uses obsolete optical bench');
  for (const name of ['camera-observation.schema.json','camera-calibration.schema.json']) {
    const s=JSON.parse(fs.readFileSync(path.join(HERE,'..','VLT',name),'utf8'));
    assert(s.properties.profile_id.const===profile.profile_id,'Schema profile mismatch: '+name);
    assert(!/640x480/.test(s.description||''),'Stale calibration pixel plane');
  }
  assert(reference.profile_id===profile.profile_id && reference.static_positions_mm.length===14,'Reference profile/positions differ');
  const geometryAudit=require('./camera_geometry').audit(profile,reference);
  for (const mutate of [p=>p.calibration.camera_positions_mm[0]=[-750,375,750],p=>p.installation.markers[0].center_mm=[800,400,0],p=>p.installation.galvo_scan_points[0].position_mm=[0,0,0],p=>p.installation.galvo_position_mm=[-1050,-1050,1688]]) {
    const bad=JSON.parse(JSON.stringify(profile)); mutate(bad);let rejected=false;try{require('./camera_geometry').audit(bad,reference);}catch(e){rejected=true;}
    assert(rejected,'Geometry audit accepted a known-invalid distance/panel/visibility/galvo fixture');
  }
  semanticChecks.push('750 mm distance, whole-ball envelope/pixel sizes, finite marker pads, scan/check/reference visibility, galvo reserve and four rejecting regression fixtures');
  fs.writeFileSync(path.join(TMP, 'verification.json'), JSON.stringify({ status: 'PASS', scope: 'report verification only; no target tests claimed', reportResults,
    singleReportScope: 'PASS', allCameraInstancesDocumented: 'PASS', cameraArtifactParity: 'PASS', semanticChecks,
    geometryAudit, sourceIssues: [{ id: 'CAM-R05', owner: 'camera team', state: 'OPEN - last-20 diagnostics summary does not establish full startup-history compliance' }, { id: 'CAM-R09', owner: 'camera team', state: 'OPEN - invalidation convention requires receiver review' }, { id: 'CAM-R10', owner: 'camera team', state: 'RESOLVED - wording reconciled; physical output remains an unobserved hardware budget' }],
    targetQualification: 'NOT EXECUTED', visualReview: 'rendered pages require visual inspection' }, null, 2) + '\n');
  console.log('Single camera-team report scope and camera artifact consistency: PASS');
}
main().catch(e => { console.error(e.message); process.exitCode = 1; });
