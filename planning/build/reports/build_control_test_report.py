#!/usr/bin/env python3
"""Generate the human-readable test report of the control node (TestReport_ControlNode.pdf).

Runs every test in src/tests/control/ in this process, records the result, duration and printed
measurements of each test, and writes a PDF with three parts:

1. Test results — totals, environment and a breakdown per test file.
2. Functional tests — the tests that verify the node's behaviour end to end or one function in
   depth: what is tested, the scenario, and the result (with measured values where a test prints them).
3. All tests — every test of the node in a few words.

The texts of parts 2 and 3 are written in this file (IMPORTANT, SHORT); the results always come from
the run. A test that is listed here but no longer exists, or exists but has no short text, stops the
generator — rename or describe it here in the same commit as the test.

Dependencies: the product's test dependencies (numpy, opencv-python; `pip install -e "./src[camera]"`)
and the Typst CLI (tested with 0.15; embedded fonts only). Offline, no hardware, about one minute.

Usage (from the repository root, with the venv active):
    python3 planning/build/reports/build_control_test_report.py [--typ-only] [--out <pdf>]
"""

from __future__ import annotations

import argparse
import contextlib
import datetime as dt
import io
import os
import pathlib
import platform
import re
import subprocess
import sys
import time
import unittest

sys.dont_write_bytecode = True  # no __pycache__ next to the generators
HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[2]
SRC = ROOT / "src"
TESTS = SRC / "tests" / "control"
OUT_DIR = HERE / "output" / "pdf"
STEM = "TestReport_ControlNode"
PREFIX = "tests.control."

sys.path.insert(0, str(HERE))
import build_m2_report as m2  # noqa: E402  (Typst escaping helpers only)

TEAM = m2.TEAM
md, esc = m2.md, m2.esc

# --------------------------------------------------------------------------- functional tests
# (test id without "tests.control.", what is tested, how — scenario and pass criterion)

IMPORTANT = [
    # whole node, end to end
    ("test_control_node.S1EndToEndTest.test_s1_walking_skeleton",
     "Whole chain from start to tracking (F-VLT-3, F-VLT-31)",
     "3 simulated cameras → UDP → control node → UDP → galvo stand-in; ball held 3 s, then swings 6 s. "
     "Pass: ARMING_CHECK 2 s (± 30 ms) after ≥ 2 cameras see the ball, TRACKING ≤ 1 s later; one Target per "
     "10 ms slot; position error ≤ 10 mm; laser on in > 90 % of tracking slots; no Target applied after "
     "its expiry."),
    ("test_control_node.S1EndToEndTest.test_faults_and_moved_camera",
     "Bad datagrams and a moved camera while tracking",
     "As above; camera 0 duplicates every 4th and corrupts every 9th datagram; at 1 s camera 1 reports its "
     "calibration invalid. Pass: bad datagrams rejected, still TRACKING; camera 1 excluded within 30 ms, "
     "mode degraded, laser stays on."),
    ("test_control_node.ControlNodeTest.test_rejects_counted_and_slot_record",
     "Camera of another installation; per-slot record",
     "3 cameras for 3 s; camera 0 sends duplicates and corrupt datagrams, camera 2 belongs to another "
     "installation. Pass: all rejects counted; 300 slot records; camera 2 discarded as `setup_mismatch`, "
     "tracking on cameras 0 + 1, status degraded."),
    ("test_control_node.ControlNodeTest.test_target_every_slot_every_mode",
     "A Target every 10 ms, even without cameras",
     "No cameras, 500 ms. Pass: 50 Targets, sequence 0 … 49, all IDLE with laser off, mode START, "
     "galvo applies ≥ 49."),
    ("test_control_node.ReplayAccuracyTest.test_prediction_swinging_p99_within_4mm",
     "Prediction accuracy on the swinging ball (F-VLT-4, NF-VLT-35)",
     "Deterministic replay, 3 cameras with 0.5 px detection noise, ball released 130 mm from rest, 10 s. "
     "Pass: 99th percentile of the prediction error ≤ 4 mm at the placement time and 45 ms ahead, "
     "from 0.5 s after release."),
    ("test_control_node.ReplayAccuracyTest.test_line_and_circle",
     "Prediction accuracy on other paths (F-VLT-4)",
     "As above, ball on a straight line at 400 mm/s (1 s) and on a circle r 150 mm at 450 mm/s (6 s). "
     "Pass: p99 prediction error ≤ 4 mm after 300 ms."),
    ("test_control_node.ReplayAccuracyTest.test_resting_positions_any_pair",
     "3-D position of a resting ball from any two cameras (F-VLT-3)",
     "4 positions in the cube × 4 camera sets (all three, each pair), 0.5 s each, 0.5 px noise. "
     "Pass: every fix within 10 mm."),
    ("test_fusion.TriangulatorTest.test_false_ball_outvoted",
     "A false ball in one camera is outvoted (F-VLT-27)",
     "3 cameras see the ball; camera 1 reports it 30 px off. Pass: camera 1 excluded, fix from "
     "cameras 0 + 2 within 1 mm."),
    ("test_fusion.TriangulatorTest.test_motion_compensation",
     "Fusion of samples taken at different times",
     "Ball at 500 mm/s, samples 8, 4 and 0 ms old. Pass: fix within 0.5 mm with compensation; "
     "> 1 mm off without (proves the compensation matters)."),
    ("test_validity_gate.ValidityGateTest.test_age_future_skew_boundaries",
     "Freshness limits of observations (F-VLT-22)",
     "Observation exactly at each limit, then 1 ns beyond: 25 ms old, 2 ms in the future, 20 ms skew "
     "between cameras. Pass: usable at the limit, excluded beyond it with the matching reason."),
    ("test_targets_and_modes.TargetBuilderTest.test_track_times_and_expiry",
     "Target timing and expiry (F-VLT-5, F-VLT-22)",
     "Targets from samples 15, 35 and 40 ms old. Pass: placed 5 ms ahead, valid one period + 2 ms, "
     "never beyond sample + 45 ms; 40 ms old → no Target, one miss counted."),
    ("test_modes_end_to_end.ModesEndToEndTest.test_first_start_scans_then_arms_and_stores",
     "First start: galvo scan, arming, stored calibration (F-VLT-13, F-VLT-28)",
     "Whole node, no stored galvo calibration, simulated laser spot, 10 s; then a restart. Pass: "
     "START → CALIBRATING_GALVO → READY → ARMING_CHECK → TRACKING; scan < 60 s; laser only in scan, check "
     "and tracking; calibration stored; after restart no scan."),
    ("test_modes_end_to_end.ModesEndToEndTest.test_kill_switch_aborts_the_scan",
     "Kill switch during the scan (F-VLT-30)",
     "Kill switch pressed after 5 scan points. Pass: SAFE within 100 ms, laser off, scan aborted, "
     "nothing stored."),
    ("test_modes_end_to_end.ModesEndToEndTest.test_covered_galvo_two_failed_scans_then_safe",
     "Galvo spot never visible",
     "Laser spot hidden from the start, 8 s. Pass: two scan attempts (laser off in between, new arming "
     "epoch each), then SAFE `galvo_scan_exhausted`, laser off."),
    ("test_effect_end_to_end.EffectEndToEndTest.test_tracking_measures_small_error_and_hits",
     "Aiming error and hits while tracking (F-VLT-6, NF-VLT-35)",
     "Whole node with simulated laser spot seen by the cameras, 6 s swing; evaluated after 0.5 s of "
     "tracking. Pass: error measurable in > 80 % of slots, p95 < 10 mm, hits > 80 %, no alarm."),
    ("test_effect_end_to_end.EffectEndToEndTest.test_run_detected_and_scored",
     "Run detection and score (F-VLT-7)",
     "As above. Pass: exactly one run, started at the release; hit rate > 90 %."),
    ("test_effect_end_to_end.EffectEndToEndTest.test_misaimed_galvo_raises_aiming_error_alarm",
     "Misaimed galvo → alarm (F-VLT-26, F-VLT-21)",
     "Galvo knocked ≈ 80 mm off when tracking starts. Pass: aiming-error alarm after 500 … 600 ms, "
     "SAFE in the same slot, latched, laser off."),
    ("test_effect_end_to_end.EffectEndToEndTest.test_no_spot_expires_the_watchdog",
     "Spot lost while tracking → watchdog (F-VLT-42)",
     "Laser spot hidden when tracking starts. Pass: watchdog expires after 500 … 600 ms, SAFE, latched."),
    ("test_targets_and_modes.ModeMachineTest.test_alarm_latches_until_kill_cycled",
     "Latched alarm needs the kill switch (F-VLT-21)",
     "Aiming alarm while tracking, then 50 slots without faults, then kill switch pressed and released. "
     "Pass: SAFE and latched until the kill switch cycle, then READY."),
    ("test_targets_and_modes.ModeMachineTest.test_degraded_and_ball_loss",
     "Camera loss and ball loss while tracking (F-VLT-11)",
     "Third camera lost; then only one camera sees the ball for 0.5 s, then > 1 s; separately < 2 cameras "
     "present. Pass: degraded with laser on; laser off without re-arming; SAFE `ball_lost`; SAFE at once."),
    ("test_targets_and_modes.ModeMachineTest.test_galvo_faults",
     "Galvo faults while tracking",
     "Target timeout, galvo restart, galvo status lost, galvo unsynced, galvo link error — one each. "
     "Pass: each leads to SAFE with its own reason."),
    ("test_targets_and_modes.ModeMachineTest.test_kill_switch_and_dry_run",
     "Kill switch while tracking; dry-run modes",
     "Kill switch pressed and released while tracking; start with laser or galvo disabled. Pass: SAFE "
     "with laser off, READY after release (not latched); dry runs track with laser off."),
    ("test_galvo_calibration.GalvoScanTest.test_scan_without_prior_model",
     "Galvo calibration from nothing (F-VLT-13)",
     "Closed loop with an unknown galvo (moved, turned, y axis mirrored), spots with 0.3 mm noise. "
     "Pass: scan succeeds < 60 s, rms ≤ 3 mm, aiming error < 2 mm at 50 random points."),
    ("test_galvo_calibration.ArmingCheckTest.test_moved_galvo_fails_the_check",
     "Arming check detects a moved galvo",
     "Calibrated galvo moved by ≈ 14 mm at the ball before the check. Pass: check fails with "
     "`check_error`."),
    ("test_run_scorer.RunScorerTest.test_release_start_end_and_score",
     "Run start, end and score (F-VLT-7, ADR-VLT-006)",
     "Damped swing (2 s period) after a 2 s hold, 12 s. Pass: run starts < 0.2 s after release, ends "
     "within 2 s of the amplitude falling below 50 mm, `completed`, hit rate 1.0."),
    ("test_chain_and_recording.RecordingTest.test_record_and_replay_gives_the_same_decisions",
     "Recorded session replays identically (F-VLT-32)",
     "6 s session with scan, check, tracking and a kill switch after 1 s of tracking; replayed from "
     "the file. Pass: 900 slots, 0 differing decisions or Targets."),
    ("test_chain_and_recording.ChainInTheWorldTest.test_world_chain_statistics",
     "Latency statistics of the chain (F-VLT-39)",
     "Whole node, 3 cameras, 2 s. End to end is the whole T1 chain: wait for the frame + exposure → "
     "applied + 1 ms mirror settling. Pass: mean stage latencies add up to end-to-end within 1 ms, "
     "frame wait ≤ 13 ms, placement lead 5 ms ± 0.6 ms, no deadline miss (45 ms)."),
]

# --------------------------------------------------------------------------- all tests, in a few words

SHORT = {
    "test_chain_and_recording.ChainInTheWorldTest.test_world_chain_statistics": "chain latency in the running node",
    "test_chain_and_recording.ChainStatsTest.test_delay_in_one_stage_shows_only_there": "a delay shows only in its stage",
    "test_chain_and_recording.ChainStatsTest.test_frame_wait": "wait for the frame from the frame interval",
    "test_chain_and_recording.ChainStatsTest.test_same_frame_counted_once_and_unapplied": "same frame counted once; unapplied Target",
    "test_chain_and_recording.ChainStatsTest.test_stages_add_up_to_end_to_end": "stages add up to the whole-chain end-to-end",
    "test_chain_and_recording.ChainStatsTest.test_windows_runs_and_deadline": "1 s / run / session windows, deadline miss",
    "test_chain_and_recording.RecordingTest.test_record_and_replay_gives_the_same_decisions": "record and replay: same decisions",
    "test_chain_and_recording.RecordingTest.test_writer_process_never_blocks_and_limit": "recorder stops at its size limit",
    "test_control_node.CameraNodeSimTest.test_one_camera_node_sim_over_udp": "camera team's simulator over UDP, one camera",
    "test_control_node.CameraNodeSimTest.test_three_camera_node_sims_on_one_clock": "three camera simulators on one clock (known limitation)",
    "test_control_node.ControlNodeTest.test_rejects_counted_and_slot_record": "rejects counted, slot record to monitor",
    "test_control_node.ControlNodeTest.test_target_every_slot_every_mode": "one Target per slot without cameras",
    "test_control_node.ReplayAccuracyTest.test_line_and_circle": "prediction on line and circle",
    "test_control_node.ReplayAccuracyTest.test_prediction_swinging_p99_within_4mm": "prediction p99 ≤ 4 mm, swinging ball",
    "test_control_node.ReplayAccuracyTest.test_replay_is_deterministic": "replay is deterministic",
    "test_control_node.ReplayAccuracyTest.test_resting_positions_any_pair": "resting ball from any camera pair",
    "test_control_node.S1EndToEndTest.test_faults_and_moved_camera": "bad datagrams, moved camera",
    "test_control_node.S1EndToEndTest.test_s1_walking_skeleton": "start to tracking, whole chain",
    "test_effect_end_to_end.EffectEndToEndTest.test_misaimed_galvo_raises_aiming_error_alarm": "misaimed galvo raises alarm",
    "test_effect_end_to_end.EffectEndToEndTest.test_no_spot_expires_the_watchdog": "lost spot expires watchdog",
    "test_effect_end_to_end.EffectEndToEndTest.test_run_detected_and_scored": "run detected and scored",
    "test_effect_end_to_end.EffectEndToEndTest.test_tracking_measures_small_error_and_hits": "aiming error and hits while tracking",
    "test_effect_supervisor.EffectSupervisorTest.test_aiming_error_on_ball_and_hit": "aiming error from spot on the ball",
    "test_effect_supervisor.EffectSupervisorTest.test_aiming_error_persistence": "alarm only after 500 ms of error",
    "test_effect_supervisor.EffectSupervisorTest.test_hit_only_within_one_frame_period": "hit only within one frame period",
    "test_effect_supervisor.EffectSupervisorTest.test_off_ball_spot_needs_two_cameras": "spot off the ball needs two cameras",
    "test_effect_supervisor.EffectSupervisorTest.test_scan_spot_counts_with_a_ball_elsewhere": "scan spot valid with a ball elsewhere",
    "test_effect_supervisor.EffectSupervisorTest.test_spot_outside_cube_only_while_armed": "spot outside cube alarm only when armed",
    "test_effect_supervisor.EffectSupervisorTest.test_spot_while_laser_off_window": "spot while laser off, time window",
    "test_effect_supervisor.EffectSupervisorTest.test_watchdog_from_first_placement_and_scan_measurement": "watchdog during the scan",
    "test_effect_supervisor.EffectSupervisorTest.test_watchdog_held_while_searching": "no watchdog while searching the spot",
    "test_effect_supervisor.EffectSupervisorTest.test_watchdog_tracking": "watchdog 500 ms while tracking, sticky",
    "test_fusion.PredictorTest.test_constant_acceleration_exact": "predictor exact for constant acceleration",
    "test_fusion.PredictorTest.test_none_before_two_updates_and_reset": "no prediction before two fixes; reset",
    "test_fusion.TriangulatorTest.test_false_ball_outvoted": "false ball outvoted",
    "test_fusion.TriangulatorTest.test_motion_compensation": "motion compensation of sample times",
    "test_fusion.TriangulatorTest.test_no_fix_cases": "no fix when inconsistent or outside",
    "test_fusion.TriangulatorTest.test_static_three_and_pairs": "static ball from three cameras and pairs",
    "test_galvo_calibration.ArmingCheckTest.test_check_passes": "arming check passes ≤ 1 s",
    "test_galvo_calibration.ArmingCheckTest.test_hidden_point_is_replaced": "check point hidden by ball replaced",
    "test_galvo_calibration.ArmingCheckTest.test_moved_galvo_fails_the_check": "moved galvo fails the check",
    "test_galvo_calibration.ArmingCheckTest.test_no_spot_fails": "check without spot fails",
    "test_galvo_calibration.GalvoScanTest.test_abort": "scan abort",
    "test_galvo_calibration.GalvoScanTest.test_ball_in_the_cube": "scan with a ball in the cube",
    "test_galvo_calibration.GalvoScanTest.test_covered_galvo_fails_after_search_limit": "covered galvo: search time limit",
    "test_galvo_calibration.GalvoScanTest.test_scan_without_prior_model": "scan without prior model",
    "test_galvo_calibration.GalvoScanTest.test_search_finds_a_galvo_aimed_off_the_cube": "search finds galvo aimed off the cube",
    "test_galvo_calibration.GalvoScanTest.test_stored_model_needs_no_search": "stored model: no search",
    "test_galvo_calibration.SpiralTest.test_square_spiral": "square search spiral",
    "test_galvo_model.GalvoModelTest.test_command_then_beam_passes_through_point": "command → beam through the point",
    "test_galvo_model.GalvoModelTest.test_envelope_inside_full_scale_and_clipping": "command envelope and clipping",
    "test_galvo_model.GalvoModelTest.test_fit_from_initial_recovers_the_galvo": "model fit recovers the galvo",
    "test_galvo_model.GalvoModelTest.test_fit_needs_six_points": "fit needs six points",
    "test_galvo_model.GalvoModelTest.test_initial_needs_two_planes": "initial model needs two planes",
    "test_galvo_model.GalvoModelTest.test_initial_without_prior_knowledge": "initial model without prior knowledge",
    "test_galvo_node_sim.GalvoNodeSimTest.test_applies_at_t_place_and_never_expired": "galvo stand-in: on time, never expired",
    "test_galvo_node_sim.GalvoNodeSimTest.test_command_follows_rate_and_clamps_to_limits": "galvo stand-in: rate, clamping",
    "test_galvo_node_sim.GalvoNodeSimTest.test_status_payload_and_rate": "galvo stand-in: status ≤ 20 Hz",
    "test_galvo_node_sim.GalvoNodeSimTest.test_target_records": "galvo stand-in: target records",
    "test_galvo_node_sim.GalvoNodeSimTest.test_timeout_and_epoch_block": "galvo stand-in: timeout, epoch block",
    "test_modes_end_to_end.ModesEndToEndTest.test_covered_galvo_two_failed_scans_then_safe": "two failed scans → SAFE",
    "test_modes_end_to_end.ModesEndToEndTest.test_first_start_scans_then_arms_and_stores": "first start: scan, arm, store",
    "test_modes_end_to_end.ModesEndToEndTest.test_kill_switch_aborts_the_scan": "kill switch aborts the scan",
    "test_run_scorer.RunScorerTest.test_carrying_outward_does_not_start": "carrying the ball out starts no run",
    "test_run_scorer.RunScorerTest.test_half_hits_and_gaps": "half hits and gaps scored",
    "test_run_scorer.RunScorerTest.test_laser_off_is_a_miss": "laser off counts as miss",
    "test_run_scorer.RunScorerTest.test_no_hold_no_start": "no hold, no run",
    "test_run_scorer.RunScorerTest.test_release_start_end_and_score": "run start, end, score",
    "test_run_scorer.RunScorerTest.test_rest_follows_still_ball": "rest position follows still ball",
    "test_run_scorer.RunScorerTest.test_safe_aborts": "SAFE aborts the run",
    "test_targets_and_modes.ModeMachineTest.test_alarm_latches_until_kill_cycled": "alarm latches until kill cycle",
    "test_targets_and_modes.ModeMachineTest.test_degraded_and_ball_loss": "degraded mode, ball loss",
    "test_targets_and_modes.ModeMachineTest.test_failed_check_starts_a_scan": "failed check starts a scan",
    "test_targets_and_modes.ModeMachineTest.test_failed_scan_retries_after_laser_off_then_safe": "failed scan: retry, then SAFE",
    "test_targets_and_modes.ModeMachineTest.test_galvo_faults": "galvo faults → SAFE",
    "test_targets_and_modes.ModeMachineTest.test_kill_held_at_start_stays_unarmed": "kill held at start: unarmed",
    "test_targets_and_modes.ModeMachineTest.test_kill_switch_and_dry_run": "kill switch, dry-run modes",
    "test_targets_and_modes.ModeMachineTest.test_ready_needs_ball_seen_continuously": "READY needs ball seen 2 s",
    "test_targets_and_modes.ModeMachineTest.test_start_ready_check_tracking": "START → READY → check → TRACKING",
    "test_targets_and_modes.ModeMachineTest.test_start_without_calibration_scans": "no calibration → scan",
    "test_targets_and_modes.ModeMachineTest.test_three_faults_in_window_latch": "three faults in window latch",
    "test_targets_and_modes.ModeMachineTest.test_watchdog_expiry_fails_the_scan_not_an_alarm": "watchdog in scan: scan fails, no alarm",
    "test_targets_and_modes.ModeMachineTest.test_watchdog_while_tracking_is_an_alarm": "watchdog while tracking: alarm",
    "test_targets_and_modes.TargetBuilderTest.test_idle_and_static": "idle and static Targets, sequence wrap",
    "test_targets_and_modes.TargetBuilderTest.test_mirror_rate_and_accel_follow_the_path": "mirror rate and acceleration",
    "test_targets_and_modes.TargetBuilderTest.test_track_times_and_expiry": "Target times and expiry",
    "test_targets_and_modes.TargetBuilderTest.test_without_model": "no galvo model: no tracking Target",
    "test_validity_gate.CalibrationValidCodecTest.test_calibration_valid_roundtrip_and_required": "`calibration_valid` field required",
    "test_validity_gate.ValidityGateTest.test_accept_calibration": "camera calibration accepted / refused",
    "test_validity_gate.ValidityGateTest.test_age_future_skew_boundaries": "age, future, skew limits",
    "test_validity_gate.ValidityGateTest.test_calibration_invalid_excluded": "invalid calibration excluded",
    "test_validity_gate.ValidityGateTest.test_status_per_camera": "status per camera",
    "test_validity_gate.ValidityGateTest.test_unknown_calibration_discarded": "unknown calibration discarded",
}

# Measured values some tests print: test id → (regex over the test's output, result text)
MEASURED = {
    "test_control_node.ReplayAccuracyTest.test_prediction_swinging_p99_within_4mm":
        (r"swinging ([\d.]+) mm \(real horizons\), ([\d.]+) mm", "p99 {0} mm (placement), {1} mm (45 ms)"),
    "test_control_node.ReplayAccuracyTest.test_line_and_circle":
        (r"line: prediction p99 ([\d.]+) mm[\s\S]*circle: prediction p99 ([\d.]+) mm", "p99 line {0} mm, circle {1} mm"),
    "test_modes_end_to_end.ModesEndToEndTest.test_first_start_scans_then_arms_and_stores":
        (r"scan ([\d.]+) s", "scan took {0} s"),
    "test_galvo_calibration.GalvoScanTest.test_scan_without_prior_model":
        (r"without prior: ([\d.]+) s, (\d+) measurements, \d+ targets, rms ([\d.]+) mm", "{0} s, {1} spots, rms {2} mm"),
    "test_chain_and_recording.ChainInTheWorldTest.test_world_chain_statistics":
        (r"p50 ([\d.]+) ms, p99 ([\d.]+) ms", "end-to-end p50 {0} ms, p99 {1} ms (simulated)"),
}

# --------------------------------------------------------------------------- run the tests

LABEL = {"passed": "Passed", "failed": "FAILED", "error": "ERROR", "skipped": "Skipped",
         "xfail": "Expected failure", "xpass": "Unexpected success"}


class Recorder(unittest.TestResult):
    """Result, duration and printed output per test."""

    def __init__(self) -> None:
        super().__init__()
        self.rows: dict[str, dict] = {}
        self._buf = io.StringIO()
        self._t = 0.0

    def startTest(self, test) -> None:  # noqa: N802
        super().startTest(test)
        self._buf = io.StringIO()
        self._redirect = contextlib.redirect_stdout(self._buf)
        self._redirect.__enter__()
        self._t = time.perf_counter()
        print(f"  {test.id().removeprefix(PREFIX)}", file=sys.stderr)

    def stopTest(self, test) -> None:  # noqa: N802
        self._redirect.__exit__(None, None, None)
        row = self.rows.setdefault(test.id(), {"status": "passed", "message": ""})
        row["seconds"] = time.perf_counter() - self._t
        row["output"] = self._buf.getvalue()
        super().stopTest(test)

    def _set(self, test, status, message="") -> None:
        self.rows.setdefault(test.id(), {})
        self.rows[test.id()].update(status=status, message=message)

    def addFailure(self, test, err) -> None:  # noqa: N802
        super().addFailure(test, err)
        self._set(test, "failed", str(err[1]).strip().splitlines()[0] if str(err[1]).strip() else err[0].__name__)

    def addError(self, test, err) -> None:  # noqa: N802
        super().addError(test, err)
        if isinstance(test, unittest.TestCase):          # setUpClass errors are reported by run_tests
            self._set(test, "error", f"{err[0].__name__}: {err[1]}".splitlines()[0])

    def addSkip(self, test, reason) -> None:  # noqa: N802
        super().addSkip(test, reason)
        self._set(test, "skipped", reason)

    def addExpectedFailure(self, test, err) -> None:  # noqa: N802
        super().addExpectedFailure(test, err)
        self._set(test, "xfail", "known limitation, marked as expected failure")

    def addUnexpectedSuccess(self, test) -> None:  # noqa: N802
        super().addUnexpectedSuccess(test)
        self._set(test, "xpass", "marked as expected failure but passed")


def flatten(suite):
    for t in suite:
        if isinstance(t, unittest.TestSuite):
            yield from flatten(t)
        else:
            yield t


def run_tests():
    os.chdir(ROOT)
    sys.path.insert(0, str(SRC))
    suite = unittest.TestLoader().discover(str(TESTS), top_level_dir=str(SRC))
    ids = [t.id() for t in flatten(suite)]
    broken = [i for i in ids if i.startswith("unittest.loader")]
    if broken:
        raise SystemExit(f"test modules failed to import: {broken}")
    rec = Recorder()
    t0 = time.perf_counter()
    suite.run(rec)
    total = time.perf_counter() - t0
    for e_test, tb in rec.errors:                       # errors in setUpClass etc. without a test id
        if e_test.id() not in rec.rows:
            raise SystemExit(f"error outside a test: {e_test}\n{tb}")
    return ids, rec.rows, total


# --------------------------------------------------------------------------- report

PREAMBLE = r"""
#set document(title: "Test report — ControlNode", author: "__TEAM__")
#set text(font: "Libertinus Serif", size: 9.5pt, lang: "en", hyphenate: false)
#set par(justify: false, leading: 0.55em)
#set heading(numbering: "1.")
#show heading.where(level: 1): it => block(above: 1.4em, below: 0.8em, text(size: 13pt, it))
#set table(stroke: 0.4pt + luma(180), inset: 3.5pt)
#show table.cell.where(y: 0): set text(weight: "bold")
#show raw: set text(size: 0.95em)
#set page(paper: "a4", margin: (x: 16mm, top: 20mm, bottom: 18mm),
  header: [#set text(size: 8pt, fill: luma(90))
    __TEAM__ #h(1fr) Test report · ControlNode
    #v(-4pt) #line(length: 100%, stroke: 0.4pt + luma(180))],
  footer: context [#set text(size: 8pt, fill: luma(90))
    __DATE__ #h(1fr) #counter(page).display("1 / 1", both: true)])
#let ok = rgb("#1f7a33")
#let bad = rgb("#b3261e")
#let warn = rgb("#8a5a00")
"""

COLOR = {"passed": "ok", "failed": "bad", "error": "bad", "xpass": "warn", "xfail": "warn", "skipped": "warn"}


def status_cell(status: str, extra: str = "") -> str:
    body = f"#text(fill: {COLOR[status]}, weight: \"bold\")[{esc(LABEL[status])}]"
    if extra:
        body += f" \\ #text(size: 0.92em)[{md(extra)}]"
    return f"[{body}]"


def git(*args: str) -> str:
    try:
        return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def versions() -> str:
    out = [f"Python {platform.python_version()}"]
    for mod in ("numpy", "cv2"):
        m = sys.modules.get(mod)
        if m is not None:
            out.append(f"{'OpenCV' if mod == 'cv2' else 'NumPy'} {m.__version__}")
    return ", ".join(out)


def build(ids, rows, total) -> str:
    short_ids = [i.removeprefix(PREFIX) for i in ids]
    missing_short = [i for i in short_ids if i not in SHORT]
    stale = [i for i in SHORT if i not in short_ids] + [i for i, *_ in IMPORTANT if i not in short_ids]
    if missing_short or stale:
        raise SystemExit("update the texts in this generator:\n"
                         + "".join(f"  no short text: {i}\n" for i in missing_short)
                         + "".join(f"  no such test:  {i}\n" for i in stale))
    nr = {sid: f"C-{k:02d}" for k, sid in enumerate(short_ids, 1)}
    res = {i.removeprefix(PREFIX): r for i, r in rows.items()}
    counts = {s: sum(1 for r in res.values() if r["status"] == s) for s in LABEL}
    bad_total = counts["failed"] + counts["error"] + counts["xpass"]
    commit = git("rev-parse", "--short", "HEAD")
    dirty = git("status", "--porcelain", "--", "src")
    branch = git("rev-parse", "--abbrev-ref", "HEAD")
    now = dt.datetime.now()
    date = now.strftime("%-d %B %Y")

    p = [PREAMBLE.replace("__TEAM__", esc(TEAM)).replace("__DATE__", date)]
    a = p.append
    a(f"""
#text(size: 20pt, weight: "bold")[Test report — ControlNode]
#v(1mm)
#text(size: 11pt)[{esc(TEAM)} · automated tests of the control node]
#v(5mm)
""")

    # 1 results
    verdict = ("All tests passed." if bad_total == 0 else f"{bad_total} test(s) did not pass — see the tables below.")
    a("= Test results\n")
    a(f"#block(inset: 6pt, stroke: 0.8pt + {'ok' if bad_total == 0 else 'bad'}, width: 100%)"
      f"[#text(size: 11pt, weight: \"bold\")[{esc(verdict)}]]\n")
    summary = [("Tests run", str(len(ids))), ("Passed", str(counts["passed"]))]
    for s in ("failed", "error", "skipped", "xfail", "xpass"):
        if counts[s]:
            summary.append((LABEL[s], str(counts[s])))
    summary += [
        ("Duration", f"{total:.0f} s"),
        ("Date", now.strftime("%Y-%m-%d %H:%M")),
        ("Code version", f"commit {commit} on {branch}" + (" (with uncommitted changes in src/)" if dirty else "")),
        ("Environment", f"{versions()}, {platform.system()} {platform.machine()}"),
        ("Test command", "`python3 -m unittest discover -s src/tests/control -t src -p \"test_*.py\"`"),
        ("Test conditions", "Simulated cameras, galvo and laser spot on a simulated clock, loopback UDP; "
                            "no hardware, no network."),
    ]
    a("#table(columns: (32mm, 1fr),\n")
    a(",\n".join(f"  [{esc(k)}], [{md(v)}]" for k, v in summary) + ")\n")
    if counts["xfail"]:
        xf = [s for s, r in res.items() if r["status"] == "xfail"]
        a(md("*Expected failure*: a known limitation outside the control node, kept as a test that will report "
             "when it is fixed — " + ", ".join(f"{nr[s]} ({SHORT[s]})" for s in xf) + ".") + "\n")

    a("\n#v(2mm)\n#table(columns: (1fr, 16mm, 16mm, 16mm), align: (left, right, right, right),\n")
    a("  table.header([Test file], [Tests], [Passed], [Other]),\n")
    by_file: dict[str, list[str]] = {}
    for s in short_ids:
        by_file.setdefault(s.split(".")[0], []).append(s)
    cells = []
    for f, members in by_file.items():
        passed = sum(res[m]["status"] == "passed" for m in members)
        cells.append(f"  [{esc(f)}.py], [{len(members)}], [{passed}], [{len(members) - passed or ''}]")
    a(",\n".join(cells) + ")\n")

    # 2 functional tests
    a("\n= Functional tests\n")
    a(md("The tests that verify what the control node does for the system — whole-node runs in a simulated "
         "world and the core functions in depth. *Scenario* gives the setup and the pass criterion. "
         "Requirement IDs in brackets; the numbers are those of the full list in section 3.") + "\n\n")
    a("#table(columns: (11mm, 36mm, 1fr, 30mm),\n")
    a("  table.header([Nr.], [What is tested], [Scenario and pass criterion], [Result]),\n")
    imp_rows = []
    for sid, what, how in IMPORTANT:                      # reading order: whole node first, then functions
        r = res[sid]
        extra = ""
        if sid in MEASURED and r["status"] == "passed":
            m = re.search(MEASURED[sid][0], r["output"])
            if m:
                extra = MEASURED[sid][1].format(*m.groups())
        elif r["status"] != "passed":
            extra = r["message"][:160]
        imp_rows.append(f"  [{nr[sid]}], [{md(what)}], [{md(how)}], {status_cell(r['status'], extra)}")
    a(",\n".join(imp_rows) + ")\n")

    # 3 all tests
    a("\n= All tests\n")
    a(md(f"Every test of the node, {len(ids)} in total, grouped by test file. Bold numbers are described in "
         "the functional tests above.") + "\n\n")
    a("#set text(size: 8.5pt)\n")
    a("#table(columns: (11mm, 1fr, 26mm),\n")
    a("  table.header([Nr.], [Test], [Result]),\n")
    imp = {i for i, *_ in IMPORTANT}
    all_rows = []
    for f, members in by_file.items():
        all_rows.append(f"  table.cell(colspan: 3, fill: luma(240))[#strong[{esc(f)}.py]]")
        for s in members:
            n = f"#strong[{nr[s]}]" if s in imp else nr[s]
            r = res[s]
            all_rows.append(f"  [{n}], [{md(SHORT[s])}], {status_cell(r['status'])}")
    a(",\n".join(all_rows) + ")\n")
    return "".join(p), bad_total


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=pathlib.Path, help=f"PDF path (default output/pdf/{STEM}.pdf)")
    ap.add_argument("--typ-only", action="store_true", help="write the Typst source, do not compile")
    a = ap.parse_args()

    print(f"running {TESTS.relative_to(ROOT)} …", file=sys.stderr)
    ids, rows, total = run_tests()
    doc, bad = build(ids, rows, total)
    pdf = (a.out or OUT_DIR / f"{STEM}.pdf").resolve()
    pdf.parent.mkdir(parents=True, exist_ok=True)
    typ = pdf.with_suffix(".typ")
    typ.write_text(doc, encoding="utf-8")
    if a.typ_only:
        print(typ)
        return 0
    r = subprocess.run(["typst", "compile", "--ignore-system-fonts", str(typ), str(pdf)])
    if r.returncode != 0:
        return r.returncode
    typ.unlink()
    print(f"{pdf}: {len(ids)} tests, {len(ids) - bad} without problems, {total:.0f} s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
