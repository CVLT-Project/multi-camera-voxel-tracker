"""CameraNode main loop orchestrating calibration, detection, pose checking, and UDP output."""

from __future__ import annotations

import base64
import secrets
from pathlib import Path
from typing import Any

import cv2
import numpy as np

from camera.calibrator import CalibrationFailed, Calibrator
from camera.detector import Detection, Detector
from camera.frame_source import FrameSource
from camera.pose_checker import PoseChecker
from common.camera_model import CameraModel
from common.clock_status import ClockStatus
from common.config import Config
from common.event_log import EventLog
from common.messages import BallObservation, CameraCalibration, MessageCodec, Observation, SpotObservation
from common.monitor_link import MonitorLink
from common.node_health import NodeHealth
from common.rt_loop import RtLoop
from common.setup_identity import SetupIdentity
from common.trace_pin import TracePin
from common.udp_link import StateLink
from common.types import MonoNs, Ns


class CameraNode:
    """Camera node orchestrator (ground state -> calibrate -> frame loop + pose check)."""

    def __init__(
        self,
        config: Config,
        setup: SetupIdentity,
        clock: ClockStatus,
        link: StateLink,
        log: EventLog,
        monitor: MonitorLink,
        frame_source: Any | None = None,
        trace_pin: TracePin | None = None,
        camera_id: int | None = None,
    ) -> None:
        self.config = config
        self.setup = setup
        self.clock = clock
        self.link = link
        self.log = log
        self.monitor = monitor
        self.camera_id = int(camera_id if camera_id is not None else config.get("camera_id", 0))
        self.session_id: str = secrets.token_hex(16)  # 32-char hex string
        self.monitor.set_session_id(self.session_id)

        self.frame_source = frame_source or FrameSource(setup.camera_profile, clock)
        self.detector = Detector(setup.camera_profile)
        self.calibrator = Calibrator(
            marker_map=setup.marker_map,
            profile=setup.camera_profile,
            camera_id=self.camera_id,
            clock=clock,
            session_id=self.session_id,
            setup_revision=setup.revision,
            max_reprojection_px=float(config.get("calibration_max_reprojection_px", 0.5)),
        )
        self.pose_checker = PoseChecker(
            marker_map=setup.marker_map,
            max_error_px=float(config.get("pose_check_max_error_px", 2.0)),
        )
        self.trace_pin = trace_pin or TracePin(config.get("trace_pin"), clock=clock)
        self.health = NodeHealth(clock, setup.revision)
        self._codec = MessageCodec()

        # Ground state (F-VLT-28)
        self.calibrated: bool = False
        self.pose_ok: bool = False
        self.calibration: CameraCalibration | None = None
        self.last_pose_error_px: float = 0.0
        self._frame_seq: int = 0
        self._skipped_frames: int = 0
        self._last_src_seq: int | None = None
        self._last_cal_announce_mono: MonoNs = 0
        self._last_pose_check_mono: MonoNs = 0
        self._last_image_push_mono: MonoNs = 0
        self._last_health_mono: MonoNs = 0
        self._recent_events: list[dict[str, Any]] = []
        self._event_counts: dict[str, int] = {}
        self.observations_sent: int = 0
        self.calibrations_sent: int = 0

        self._cal_announce_period_ns = int(float(config.get("calibration_announce_period_ms", 500.0)) * 1_000_000)
        self._pose_period_ns = int(float(config.get("pose_check_period_s", 1.0)) * 1_000_000_000)
        img_rate = float(config.get("monitor_image_rate_hz", 5.0))
        self._image_period_ns = int(1_000_000_000 / img_rate) if img_rate > 0 else 0
        self._monitor_w, self._monitor_h = [int(x) for x in config.get("monitor_image_size", [320, 240])]

    def _record_event(self, kind: str, **fields: Any) -> None:
        self.log.event(kind, **fields)
        self._event_counts[kind] = self._event_counts.get(kind, 0) + 1
        entry = {"t_ns": str(self.clock.now()), "name": kind, "reason": fields.get("reason")}
        self._recent_events.append(entry)
        if len(self._recent_events) > 20:
            self._recent_events.pop(0)
        self.monitor.push("event", {
            "name": kind,
            "t_mono_ns": str(self.clock.mono()),
            "reason": fields.get("reason"),
            "details": {k: v for k, v in fields.items() if k != "reason"},
        })

    def _install_marker_masks(self, cal: CameraCalibration) -> None:
        model = CameraModel(cal)
        polys: list[np.ndarray] = []
        margin_frac = self.setup.marker_map.white_margin_mm / self.setup.marker_map.coded_square_mm
        for mid in cal.marker_ids:
            mdef = self.setup.marker_map.markers.get(mid)
            if mdef is None:
                continue
            try:
                pts = model.project_many(np.asarray(mdef.corners_mm, dtype=np.float64))
            except Exception:
                continue
            center = pts.mean(axis=0, keepdims=True)
            padded = center + (pts - center) * (1.0 + 2.2 * margin_frac)
            polys.append(np.round(padded).astype(np.int32))
        self.detector.set_static_mask(polys)

    def start_and_calibrate(self) -> CameraCalibration | None:
        """Start FrameSource and execute automatic start-up calibration within timeout."""
        self.frame_source.start()
        timeout_ns = int(float(self.config.get("calibration_timeout_s", 10.0)) * 1_000_000_000)
        deadline = self.clock.mono() + timeout_ns

        def _frame_iter():
            while self.clock.mono() <= deadline:
                fr = self.frame_source.next_frame(timeout_ms=20)
                if fr is not None:
                    yield fr.image

        try:
            cal = self.calibrator.calibrate(_frame_iter(), deadline=deadline)
        except CalibrationFailed as exc:
            self.calibrated = False
            self.pose_ok = False
            self.calibration = None
            self._record_event("calibration_failed", reason=exc.reason, camera_id=self.camera_id)
            return None

        self.calibration = cal
        self.calibrated = True
        self.pose_ok = True
        self.last_pose_error_px = cal.reprojection_error_px
        self._install_marker_masks(cal)
        self.announce_calibration()
        return cal

    def announce_calibration(self) -> bool:
        if self.calibration is None or not self.calibrated:
            return False
        ok = self.link.send("control", self.calibration)
        if ok:
            self.calibrations_sent += 1
        try:
            self.monitor.push("CameraCalibration", self._codec.encode(self.calibration))
        except ValueError:
            pass
        self._last_cal_announce_mono = self.clock.mono()
        return ok

    def run_pose_check(self, image: np.ndarray) -> bool:
        """Run one pose check against the calibrated model; mark uncalibrated on > 2 px shift."""
        if not self.calibrated or self.calibration is None:
            return False
        ok, err_px = self.pose_checker.check(image, self.calibration)
        self.last_pose_error_px = err_px
        self.pose_ok = ok
        self._last_pose_check_mono = self.clock.mono()
        if not ok:
            self.calibrated = False
            self._record_event(
                "camera_moved",
                reason="pose_error_exceeded",
                camera_id=self.camera_id,
                reprojection_px=round(err_px, 3) if np.isfinite(err_px) else None,
            )
        return ok

    def _push_monitor_image(self, frame_seq: int, t_exp_ns: Ns, image: np.ndarray, det: Detection) -> None:
        if self._image_period_ns <= 0:
            return
        now_mono = self.clock.mono()
        if now_mono - self._last_image_push_mono < self._image_period_ns:
            return
        self._last_image_push_mono = now_mono

        h, w = image.shape[:2]
        tw = min(self._monitor_w, w)
        th = min(self._monitor_h, h)
        resized = cv2.resize(image, (tw, th), interpolation=cv2.INTER_AREA)
        sx, sy = tw / float(w), th / float(h)
        bgr = cv2.cvtColor(resized, cv2.COLOR_RGB2BGR)

        ok, enc = cv2.imencode(".jpg", bgr, [int(cv2.IMWRITE_JPEG_QUALITY), 70])
        if not ok:
            return
        b64 = base64.b64encode(enc.tobytes()).decode("ascii")
        if len(b64) > 40_000:
            ok, enc = cv2.imencode(".jpg", bgr, [int(cv2.IMWRITE_JPEG_QUALITY), 45])
            if not ok:
                return
            b64 = base64.b64encode(enc.tobytes()).decode("ascii")
            if len(b64) > 40_000:
                return

        overlay = {
            "ball": None if det.ball is None else {
                "u": round(det.ball[0] * sx, 2),
                "v": round(det.ball[1] * sy, 2),
                "radius_px": round(det.ball[2] * ((sx + sy) * 0.5), 2),
            },
            "spot": None if det.spot is None else {
                "u": round(det.spot[0] * sx, 2),
                "v": round(det.spot[1] * sy, 2),
            },
        }
        self.monitor.push("image", {
            "frame_seq": frame_seq,
            "t_exposure_ns": str(t_exp_ns),
            "width": tw,
            "height": th,
            "jpeg_b64": b64,
            "overlay": overlay,
        })

    def step_once(self, timeout_ms: int = 20) -> Observation | None:
        """Capture one frame, detect, send Observation, and perform periodic auxiliary work."""
        frame = self.frame_source.next_frame(timeout_ms=timeout_ms)
        if frame is None:
            return None

        if self._last_src_seq is not None:
            gap = (frame.seq - self._last_src_seq - 1) & 0xFFFFFFFF
            if 0 < gap < 1_000_000:
                self._skipped_frames += gap
        self._last_src_seq = frame.seq

        det = self.detector.detect(frame, self.frame_source.row_time_ns)
        t_detected_ns = self.clock.now()
        sync = self.clock.sync()

        cal_id = self.calibration.calibration_id if self.calibration is not None else "0" * 64
        seq = self._frame_seq
        self._frame_seq = (self._frame_seq + 1) & 0xFFFFFFFF
        t_sent_ns = self.clock.now()

        obs = Observation(
            camera_id=self.camera_id,
            session_id=self.session_id,
            frame_seq=seq,
            setup_revision=self.setup.revision,
            calibration_id=cal_id,
            t_exposure_ns=frame.t_exposure_ns,
            t_ball_sample_ns=det.t_ball_sample_ns,
            t_spot_sample_ns=det.t_spot_sample_ns,
            t_readout_ns=frame.t_readout_ns,
            t_detected_ns=t_detected_ns,
            t_sent_ns=t_sent_ns,
            exposure_us=frame.exposure_us,
            analogue_gain=frame.analogue_gain,
            ball=None if det.ball is None else BallObservation(det.ball[0], det.ball[1], det.ball[2]),
            spot=None if det.spot is None else SpotObservation(det.spot[0], det.spot[1]),
            clock_offset_ns=sync.offset_ns,
            synced=sync.synced,
        )

        if self.link.send("control", obs):
            self.observations_sent += 1
        self.trace_pin.pulse()

        try:
            self.monitor.push("Observation", self._codec.encode(obs))
        except ValueError:
            pass

        now_mono = self.clock.mono()
        if self.calibrated and (now_mono - self._last_cal_announce_mono >= self._cal_announce_period_ns):
            self.announce_calibration()

        if self.calibrated and (now_mono - self._last_pose_check_mono >= self._pose_period_ns):
            self.run_pose_check(frame.image)

        self._push_monitor_image(seq, frame.t_exposure_ns, frame.image, det)

        if now_mono - self._last_health_mono >= 1_000_000_000:
            self._last_health_mono = now_mono
            self.monitor.push("health", self.health.sample())
            self.monitor.push("diagnostics", {
                "state": {"calibrated": self.calibrated, "pose_ok": self.pose_ok},
                "recent": list(self._recent_events),
                "counts": dict(self._event_counts),
            })

        return obs

    def run(self, max_frames: int | None = None) -> None:
        self.start_and_calibrate()
        rt = RtLoop(self.clock, period_ns=10_000_000, priority=40, cpu=3)
        count = 0
        while max_frames is None or count < max_frames:
            rt.run_once(count, self.clock.now(), lambda _s, _t: self.step_once())
            count += 1


def main() -> None:
    """CLI entry point (`vlt-camera`) for running with local config files."""
    import argparse

    parser = argparse.ArgumentParser(description="VLT Camera Node")
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--marker-map", type=Path, required=True)
    parser.add_argument("--profile", type=Path, required=True)
    parser.add_argument("--log-dir", type=Path, default=Path("logs"))
    args = parser.parse_args()

    cfg = Config.load(args.config, node="camera")
    setup = SetupIdentity(cfg, args.marker_map, args.profile)
    clock = ClockStatus(sync_limit_ns=int(cfg.get("clock_sync_limit_ms", 0.5) * 1_000_000))
    from common.sequence import SequenceTracker
    cam_id = int(cfg.get("camera_id", 0))
    bind_list = cfg.get("camera_bind_addrs")[str(cam_id)]
    ctrl_list = cfg.get("control_addr")
    link = StateLink((bind_list[0], int(bind_list[1])), {"control": (ctrl_list[0], int(ctrl_list[1]))}, MessageCodec(), SequenceTracker())
    log = EventLog(args.log_dir / f"camera{cam_id}.jsonl", clock)
    monitor = MonitorLink(cfg, f"camera{cam_id}", clock)
    node = CameraNode(cfg, setup, clock, link, log, monitor, camera_id=cam_id)
    try:
        node.run()
    finally:
        log.close()
        monitor.close()
        link.close()
