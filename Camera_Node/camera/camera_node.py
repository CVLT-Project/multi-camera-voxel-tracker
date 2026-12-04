"""CameraNode main loop orchestrating calibration, detection, pose checking, and UDP output."""

from __future__ import annotations

import base64
import gc
import secrets
from pathlib import Path
from typing import Any

import cv2
import numpy as np

from camera.calibrator import CalibrationFailed, Calibrator
from camera.detector import Detection, Detector
from camera.frame_source import FrameSource
from camera.pose_checker import PoseCheckWorker, PoseChecker
from common.camera_model import CameraModel
from common.clock_status import ClockStatus
from common.config import Config
from common.event_log import EventLog
from common.messages import BallObservation, CameraCalibration, MessageCodec, Observation, SpotObservation
from common.monitor_link import MonitorLink
from common.node_health import NodeHealth
from common.rt_loop import RtLoop
from common.sequence import SequenceTracker
from common.setup_identity import SetupIdentity
from common.trace_pin import TracePin
from common.udp_link import StateLink
from common.types import MonoNs, Ns


class CameraNode:
    """Camera node orchestrator (ground state -> calibrate -> frame-paced loop + pose check)."""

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
        use_pose_worker: bool = False,
        calibration_out_path: Path | None = None,
        save_images_dir: Path | None = None,
        verbose: bool = False,
        dump_obs_path: Path | None = None,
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
        self.calibration_out_path = calibration_out_path
        self.save_images_dir = save_images_dir
        self.verbose = bool(verbose)
        self._dump_obs_fh = None
        if dump_obs_path is not None:
            dump_obs_path.parent.mkdir(parents=True, exist_ok=True)
            self._dump_obs_fh = dump_obs_path.open("w", encoding="utf-8")
        if self.save_images_dir is not None:
            self.save_images_dir.mkdir(parents=True, exist_ok=True)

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
        max_pose_err = float(config.get("pose_check_max_error_px", 2.0))
        self.pose_checker = PoseChecker(marker_map=setup.marker_map, max_error_px=max_pose_err)
        self.use_pose_worker = bool(use_pose_worker)
        self._pose_worker: PoseCheckWorker | None = (
            PoseCheckWorker(setup.marker_map, max_error_px=max_pose_err, cpu=2) if self.use_pose_worker else None
        )
        self.trace_pin = trace_pin or TracePin(config.get("trace_pin"), clock=clock)
        self.health = NodeHealth(clock, setup.revision)
        self.rt_loop = RtLoop(clock, period_ns=13_000_000, priority=50, cpu=3)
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
        self._last_status_push_mono: MonoNs = 0
        self._last_health_mono: MonoNs = 0
        self._last_second_mark: int | None = None
        self._recent_frame_monos: list[MonoNs] = []
        self._recent_events: list[dict[str, Any]] = []
        self._event_counts: dict[str, int] = {}
        self.observations_sent: int = 0
        self.calibrations_sent: int = 0
        self.balls_detected: int = 0
        self.spots_detected: int = 0

        self._cal_announce_period_ns = int(float(config.get("calibration_announce_period_ms", 500.0)) * 1_000_000)
        self._pose_period_ns = int(float(config.get("pose_check_period_s", 1.0)) * 1_000_000_000)
        self._status_period_ns = 50_000_000  # <= 20 Hz per 20-concept.v2.md §11.1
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
        if self._pose_worker is not None:
            self._pose_worker.start()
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
        if self.calibration_out_path is not None:
            self.setup.store(self.calibration_out_path, cal)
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

    def _apply_pose_result(self, ok: bool, err_px: float) -> bool:
        self.last_pose_error_px = err_px
        self.pose_ok = ok
        if not ok:
            self.calibrated = False
            self._record_event(
                "camera_moved",
                reason="pose_error_exceeded",
                camera_id=self.camera_id,
                reprojection_px=round(err_px, 3) if np.isfinite(err_px) else None,
            )
        return ok

    def run_pose_check(self, image: np.ndarray) -> bool:
        """Run one pose check inline against the calibrated model; mark uncalibrated on > 2 px shift."""
        if not self.calibrated or self.calibration is None:
            return False
        ok, err_px = self.pose_checker.check(image, self.calibration)
        self._last_pose_check_mono = self.clock.mono()
        return self._apply_pose_result(ok, err_px)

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

        t_action_start = self.clock.mono()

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

        # Record camera_action WCET around detection + encode + send + trace
        self.rt_loop.record_sample(self.clock.mono() - t_action_start)

        cur_sec = t_sent_ns // 1_000_000_000
        if self._last_second_mark is None:
            self._last_second_mark = cur_sec
        elif cur_sec > self._last_second_mark:
            self._last_second_mark = cur_sec
            self.trace_pin.second_mark()

        try:
            self.monitor.push("Observation", self._codec.encode(obs))
        except ValueError:
            pass

        now_mono = self.clock.mono()
        if self.calibrated and (now_mono - self._last_cal_announce_mono >= self._cal_announce_period_ns):
            self.announce_calibration()

        if self._pose_worker is not None:
            worker_res = self._pose_worker.poll_result()
            if worker_res is not None and self.calibrated:
                self._apply_pose_result(worker_res[0], worker_res[1])
            if self.calibrated and self.calibration is not None and (now_mono - self._last_pose_check_mono >= self._pose_period_ns):
                self._last_pose_check_mono = now_mono
                self._pose_worker.submit(frame.image, self.calibration)
        elif self.calibrated and (now_mono - self._last_pose_check_mono >= self._pose_period_ns):
            self.run_pose_check(frame.image)

        if det.ball is not None:
            self.balls_detected += 1
        if det.spot is not None:
            self.spots_detected += 1

        if self._dump_obs_fh is not None:
            try:
                self._dump_obs_fh.write(self._codec.encode(obs).decode("utf-8") + "\n")
            except ValueError:
                pass

        if self.verbose:
            b_str = f"({det.ball[0]:.1f}, {det.ball[1]:.1f}, r={det.ball[2]:.1f})" if det.ball else "None"
            s_str = f"({det.spot[0]:.1f}, {det.spot[1]:.1f})" if det.spot else "None"
            print(f"[cam{self.camera_id} seq={seq}] ball={b_str} spot={s_str} cal={self.calibrated} synced={sync.synced}")

        if self.save_images_dir is not None:
            out_png = self.save_images_dir / f"cam{self.camera_id}_{seq:06d}.png"
            bgr_raw = cv2.cvtColor(frame.image, cv2.COLOR_RGB2BGR)
            cv2.imwrite(str(out_png), bgr_raw)

            overlay_img = bgr_raw.copy()
            if det.ball is not None:
                bx, by, br = int(round(det.ball[0])), int(round(det.ball[1])), max(2, int(round(det.ball[2])))
                cv2.circle(overlay_img, (bx, by), br, (0, 220, 0), 2, cv2.LINE_AA)
                cv2.drawMarker(overlay_img, (bx, by), (0, 220, 0), cv2.MARKER_CROSS, 12, 1, cv2.LINE_AA)
            if det.spot is not None:
                sx, sy = int(round(det.spot[0])), int(round(det.spot[1]))
                cv2.drawMarker(overlay_img, (sx, sy), (255, 255, 0), cv2.MARKER_TILTED_CROSS, 10, 2, cv2.LINE_AA)
            hud = f"cam{self.camera_id} seq={seq} ball={'yes' if det.ball else 'no'} spot={'yes' if det.spot else 'no'} cal={self.calibrated}"
            cv2.putText(overlay_img, hud, (8, 20), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 255), 1, cv2.LINE_AA)
            cv2.imwrite(str(self.save_images_dir / f"cam{self.camera_id}_{seq:06d}_detected.png"), overlay_img)

        self._push_monitor_image(seq, frame.t_exposure_ns, frame.image, det)

        self._recent_frame_monos.append(now_mono)
        cutoff = now_mono - 1_000_000_000
        while len(self._recent_frame_monos) > 1 and self._recent_frame_monos[0] < cutoff:
            self._recent_frame_monos.pop(0)
        if len(self._recent_frame_monos) >= 2:
            span_s = max(1e-6, (self._recent_frame_monos[-1] - self._recent_frame_monos[0]) / 1e9)
            fps_est = round((len(self._recent_frame_monos) - 1) / span_s, 2)
        else:
            fps_est = 0.0

        if now_mono - self._last_status_push_mono >= self._status_period_ns:
            self._last_status_push_mono = now_mono
            reproj_val = float(self.last_pose_error_px) if np.isfinite(self.last_pose_error_px) else 999.0
            self.monitor.push("status", {
                "calibrated": self.calibrated,
                "calibration_id": self.calibration.calibration_id if self.calibration is not None else None,
                "pose_ok": self.pose_ok,
                "reprojection_px": round(reproj_val, 3),
                "frame_rate_fps": fps_est,
                "ball_seen": det.ball is not None,
                "spot_seen": det.spot is not None,
                "exposure_us": frame.exposure_us,
                "analogue_gain": frame.analogue_gain,
                "synced": sync.synced,
                "clock_offset_ns": str(sync.offset_ns),
            })

        if now_mono - self._last_health_mono >= 1_000_000_000:
            self._last_health_mono = now_mono
            self.health.loops["camera_action"] = {
                "wcet_hwm_ms": round(self.rt_loop.stats.wcet_hwm_ns / 1e6, 3),
                "overruns": self.rt_loop.stats.overruns,
                "iterations": self.rt_loop.stats.iterations,
            }
            self.monitor.push("health", self.health.sample())
            self.monitor.push("diagnostics", {
                "state": {"calibrated": self.calibrated, "pose_ok": self.pose_ok},
                "recent": list(self._recent_events),
                "counts": dict(self._event_counts),
            })

        return obs

    def run(self, max_frames: int | None = None) -> None:
        """Run frame-paced capture loop with RT priority, core pinning, and manual gen-0 GC."""
        self.start_and_calibrate()
        self.rt_loop.configure_rt()
        gc_was_enabled = gc.isenabled()
        gc.disable()
        count = 0
        try:
            while max_frames is None or count < max_frames:
                self.step_once()
                gc.collect(0)
                count += 1
        finally:
            if gc_was_enabled:
                gc.enable()

    def close(self) -> None:
        if self._dump_obs_fh is not None:
            self._dump_obs_fh.close()
            self._dump_obs_fh = None
        if self._pose_worker is not None:
            self._pose_worker.close()
        if hasattr(self.frame_source, "close"):
            self.frame_source.close()
        if hasattr(self.trace_pin, "close"):
            self.trace_pin.close()


def load_setup_or_log(
    config_path: Path,
    marker_map_path: Path,
    profile_path: Path,
    log: EventLog,
) -> tuple[Config, SetupIdentity] | None:
    """Validate installation config, marker map, and camera profile; log setup_invalid on failure."""
    from common.config import ConfigError
    from common.setup_identity import SetupError

    try:
        cfg = Config.load(config_path, node="camera")
        setup = SetupIdentity(cfg, marker_map_path, profile_path)
        return cfg, setup
    except ConfigError as exc:
        log.event("setup_invalid", reason=f"{exc.key}: {exc.rule}", file=str(config_path), rule=exc.rule)
        return None
    except SetupError as exc:
        log.event("setup_invalid", reason=exc.reason, file=exc.file, rule=exc.reason)
        return None


def main(argv: list[str] | None = None) -> int:
    """CLI entry point (`vlt-camera`) supporting both hardware mode and `--sim` mode."""
    import argparse

    base_cfg_dir = Path(__file__).resolve().parents[1] / "config"
    parser = argparse.ArgumentParser(description="VLT Camera Node")
    parser.add_argument("--sim", action="store_true", help="Run without camera/Pi/PTP hardware using SimFrameSource + SimClock")
    parser.add_argument("--config", type=Path, default=base_cfg_dir / "config.toml")
    parser.add_argument("--marker-map", type=Path, default=base_cfg_dir / "marker_map_400mm.json")
    parser.add_argument("--profile", type=Path, default=base_cfg_dir / "camera_profile.json")
    parser.add_argument("--camera-id", type=int, default=None, help="Override camera_id (0, 1, 2)")
    parser.add_argument("--frames", type=int, default=None, help="Stop cleanly after N loop frames (useful in --sim)")
    parser.add_argument("--fps", type=float, default=100.0, help="Simulated frame rate in Hz (--sim only)")
    parser.add_argument("--no-ball", action="store_true", help="Inject no-ball fault in --sim mode")
    parser.add_argument("--moved-after", type=int, default=None, help="Inject >2 px camera shift after N frames in --sim mode")
    parser.add_argument("--trace-pin", type=int, default=None, help="Override GPIO BCM pin for TracePin")
    parser.add_argument("--inline-pose", action="store_true", help="Run PoseChecker inline instead of separate core-2 worker")
    parser.add_argument("--save-images", action="store_true", help="Save raw and annotated *_detected.png frames under <log-dir>/frames")
    parser.add_argument("--dump-obs", action="store_true", help="Write emitted Observation JSON lines to <log-dir>/camera<id>_observations.jsonl")
    parser.add_argument("--verbose", action="store_true", help="Print per-frame ball/spot detections to stdout")
    parser.add_argument("--log-dir", type=Path, default=Path("logs"))
    args = parser.parse_args(argv)

    boot_clock: Any = ClockStatus()
    boot_log = EventLog(args.log_dir / "startup.jsonl", boot_clock)
    loaded = load_setup_or_log(args.config, args.marker_map, args.profile, boot_log)
    boot_log.flush()
    boot_log.close()
    if loaded is None:
        return 2
    cfg, setup = loaded
    cam_id = int(args.camera_id if args.camera_id is not None else cfg.get("camera_id", 0))

    if args.sim:
        from camera.sim_camera import ImageFaults, SimFrameSource
        from common.sim_clock import SimClock
        from sim.scenario import Scenario

        clock: Any = SimClock(sync_limit_ns=int(cfg.get("clock_sync_limit_ms", 0.5) * 1_000_000))
        scenario = Scenario.swing(release_mm=130.0, duration_s=60.0, seed=1, t0_ns=clock.now(), setup_revision=setup.revision)
        faults = ImageFaults(no_ball=args.no_ball)
        frame_source: Any = SimFrameSource(
            scenario=scenario,
            camera_id=cam_id,
            profile=setup.camera_profile,
            clock=clock,
            marker_map=setup.marker_map,
            faults=faults,
            frame_rate_hz=args.fps,
        )
        bind_addr = ("127.0.0.1", 0)
        trace = TracePin(None, clock=clock)
        use_worker = not args.inline_pose
    else:
        clock = ClockStatus(sync_limit_ns=int(cfg.get("clock_sync_limit_ms", 0.5) * 1_000_000))
        clock.start_ptp_poller(poll_interval_s=0.02)
        frame_source = FrameSource(setup.camera_profile, clock)
        bind_list = cfg.get("camera_bind_addrs")[str(cam_id)]
        bind_addr = (str(bind_list[0]), int(bind_list[1]))
        pin = args.trace_pin if args.trace_pin is not None else cfg.get("trace_pin", 22)
        trace = TracePin(pin, clock=clock)
        use_worker = not args.inline_pose

    ctrl_list = cfg.get("control_addr")
    link = StateLink(bind_addr, {"control": (str(ctrl_list[0]), int(ctrl_list[1]))}, MessageCodec(), SequenceTracker())
    log = EventLog(args.log_dir / f"camera{cam_id}.jsonl", clock)
    monitor = MonitorLink(cfg, f"camera{cam_id}", clock)

    save_dir = (args.log_dir / "frames") if (args.save_images or cfg.get("store_images", False)) else None
    dump_obs = (args.log_dir / f"camera{cam_id}_observations.jsonl") if (args.dump_obs or args.save_images) else None
    node = CameraNode(
        cfg,
        setup,
        clock,
        link,
        log,
        monitor,
        frame_source=frame_source,
        trace_pin=trace,
        camera_id=cam_id,
        use_pose_worker=use_worker,
        calibration_out_path=args.log_dir / f"camera{cam_id}_calibration.json",
        save_images_dir=save_dir,
        verbose=args.verbose,
        dump_obs_path=dump_obs,
    )
    try:
        if args.sim and args.moved_after is not None:
            node.start_and_calibrate()
            limit = args.frames if args.frames is not None else (args.moved_after + 120)
            for idx in range(limit):
                if idx == args.moved_after:
                    frame_source.faults.moved_camera_px = 4.0
                node.step_once()
        else:
            node.run(max_frames=args.frames)
        if args.sim or args.verbose:
            cal_err = f"{node.calibration.reprojection_error_px:.3f}px" if node.calibration else "none"
            print(
                f"[cam{cam_id} summary] calibrated={node.calibrated} cal_err={cal_err} "
                f"frames={node.observations_sent} balls={node.balls_detected} spots={node.spots_detected}"
            )
    finally:
        if not args.sim and hasattr(clock, "stop_ptp_poller"):
            clock.stop_ptp_poller()
        node.close()
        log.close()
        monitor.close()
        link.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
