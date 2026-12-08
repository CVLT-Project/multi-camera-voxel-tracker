"""Hardware simulator for FrameSource rendering synthetic RGB8 frames with image faults (SimFrameSource)."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

import cv2
import numpy as np

from camera.frame_source import Frame
from common.camera_model import CameraModel
from common.clock_status import ClockStatus
from camera.marker_map import MarkerMap
from common.types import Ns, Px
from sim.scenario import Scenario


@dataclass
class ImageFaults:
    no_ball: bool = False
    second_blob: bool = False
    spot_only: bool = False
    moved_camera_px: float = 0.0
    exposure_us: int = 1000
    analogue_gain: float = 2.0
    drop_every_n: int = 0
    missing_timestamp: bool = False
    laser_off: bool = False


class SimFrameSource:
    """Drop-in replacement for FrameSource rendering 640x480 RGB8 frames from Scenario."""

    def __init__(
        self,
        scenario: Scenario,
        camera_id: int,
        profile: dict[str, Any],
        clock: ClockStatus,
        marker_map: MarkerMap | None = None,
        faults: ImageFaults | None = None,
        frame_rate_hz: float = 100.0,
        render_markers: bool = True,
        rolling_shutter: bool = True,
    ) -> None:
        self.scenario = scenario
        self.camera_id = int(camera_id)
        self.profile = profile
        self._clock = clock
        self.marker_map = marker_map
        self.faults = faults or ImageFaults()
        self.frame_rate_hz = float(frame_rate_hz)
        self._render_markers = render_markers
        self._rolling_shutter = rolling_shutter

        img_cfg = profile.get("image", {})
        cap_cfg = profile.get("capture", {})
        self.width = int(img_cfg.get("width_px", 640))
        self.height = int(img_cfg.get("height_px", 480))
        self._row_time_ns = int(cap_cfg.get("row_time_ns", 18_904))
        self._frame_period_ns = int(round(1_000_000_000 / self.frame_rate_hz))

        self._cal = scenario.calibrations[self.camera_id]
        self._model = CameraModel(self._cal)
        self._started = False
        self._seq = 0
        self._last_read_mono_ns: int | None = None
        self._readout_lead_ns = 0          # clock already advanced to the last frame's readout (S7-1)
        self._recorded_frames = scenario.recorded_frames(self.camera_id) if hasattr(scenario, "recorded_frames") else []
        self._recorded_idx = 0
        self._base_background: np.ndarray | None = None
        self._last_marker_shift: float = float("nan")
        self._last_image: np.ndarray | None = None

    def start(self) -> None:
        self._started = True
        self._rebuild_background()

    def row_time_ns(self, v: Px) -> int:
        mid_row = (self.height - 1) / 2.0
        return int(round((float(v) - mid_row) * self._row_time_ns))

    def _rebuild_background(self) -> None:
        ss = 2
        w_hi, h_hi = self.width * ss, self.height * ss
        bg = np.full((h_hi, w_hi, 3), 105, dtype=np.uint8)
        if self._render_markers and self.marker_map is not None:
            aruco_dict = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_50)
            margin_frac = self.marker_map.white_margin_mm / self.marker_map.coded_square_mm
            marker_px = 180
            pad_px = int(round(marker_px * margin_frac))
            total_px = marker_px + 2 * pad_px
            shift = float(self.faults.moved_camera_px)

            src_pts = np.array(
                [
                    [pad_px - 0.5, pad_px - 0.5],
                    [pad_px + marker_px - 0.5, pad_px - 0.5],
                    [pad_px + marker_px - 0.5, pad_px + marker_px - 0.5],
                    [pad_px - 0.5, pad_px + marker_px - 0.5],
                ],
                dtype=np.float32,
            )
            src_outer = np.array(
                [
                    [-0.5, -0.5],
                    [total_px - 0.5, -0.5],
                    [total_px - 0.5, total_px - 0.5],
                    [-0.5, total_px - 0.5],
                ],
                dtype=np.float32,
            )

            for mid, mdef in self.marker_map.markers.items():
                pts_3d = np.asarray(mdef.corners_mm, dtype=np.float64)
                # Keep only markers whose face points toward this camera
                v1 = pts_3d[1] - pts_3d[0]
                v2 = pts_3d[3] - pts_3d[0]
                into_wall = np.cross(v1, v2)
                cam_to_center = pts_3d.mean(axis=0) - np.asarray(self._cal.t_mm)
                if float(np.dot(into_wall, cam_to_center)) <= 0.0:
                    continue

                dst_pts = self._model.project_many(pts_3d).astype(np.float32) + np.array([shift, 0.0], dtype=np.float32)
                if (np.any(dst_pts[:, 0] < -10) or np.any(dst_pts[:, 0] > self.width + 10)
                        or np.any(dst_pts[:, 1] < -10) or np.any(dst_pts[:, 1] > self.height + 10)):
                    continue

                dst_hi = dst_pts * float(ss) + 0.5
                tile = np.full((total_px, total_px), 245, dtype=np.uint8)
                tile[pad_px : pad_px + marker_px, pad_px : pad_px + marker_px] = cv2.aruco.generateImageMarker(
                    aruco_dict, mid, marker_px
                )
                tile_rgb = cv2.cvtColor(tile, cv2.COLOR_GRAY2RGB)
                H = cv2.getPerspectiveTransform(src_pts, dst_hi)
                warped = cv2.warpPerspective(tile_rgb, H, (w_hi, h_hi), flags=cv2.INTER_LINEAR)
                dst_outer_hi = cv2.perspectiveTransform(src_outer.reshape(1, 4, 2), H).reshape(4, 2)
                mask = np.zeros((h_hi, w_hi), dtype=np.uint8)
                cv2.fillConvexPoly(mask, np.round(dst_outer_hi).astype(np.int32), 255)
                bg[mask > 0] = warped[mask > 0]

        self._base_background = cv2.resize(bg, (self.width, self.height), interpolation=cv2.INTER_AREA)
        self._last_marker_shift = float(self.faults.moved_camera_px)

    def _project_ball_at(self, t_ns: Ns) -> tuple[float, float, float] | None:
        b = self.scenario.ball(t_ns)
        if b is None:
            return None
        try:
            u, v = self._model.project(b)
        except ValueError:
            return None
        dist_mm = float(np.linalg.norm(np.asarray(b) - self._model.t_mm))
        fx = float(self._cal.K[0])
        r_px = fx * self.scenario.ball_radius_mm / max(1.0, dist_mm)
        return u, v, r_px

    def _solve_row_sampled_ball(self, t_mid_ns: Ns) -> tuple[float, float, float] | None:
        """Fixed-point iteration to find the ball position at the exact row time its centre crosses."""
        est = self._project_ball_at(t_mid_ns)
        if est is None:
            return None
        if not self._rolling_shutter:
            return est
        for _ in range(4):
            t_sample = t_mid_ns + self.row_time_ns(est[1])
            nxt = self._project_ball_at(t_sample)
            if nxt is None:
                return est
            est = nxt
        return est

    def _solve_row_sampled_spot(self, t_mid_ns: Ns) -> tuple[float, float] | None:
        s0 = self.scenario.spot(t_mid_ns)
        if s0 is None:
            return None
        try:
            u, v = self._model.project(s0)
        except ValueError:
            return None
        if not self._rolling_shutter:
            return (u, v)
        for _ in range(4):
            t_sample = t_mid_ns + self.row_time_ns(v)
            s = self.scenario.spot(t_sample)
            if s is None:
                return (u, v)
            u, v = self._model.project(s)
        return (u, v)

    def render_at(self, t_mid_ns: Ns) -> np.ndarray:
        if self._base_background is None or self._last_marker_shift != float(self.faults.moved_camera_px):
            self._rebuild_background()
        assert self._base_background is not None
        img = self._base_background.copy()

        # Render ball unless fault disables it
        if not (self.faults.no_ball or self.faults.spot_only):
            b_uvr = self._solve_row_sampled_ball(t_mid_ns)
            if b_uvr is not None:
                bu, bv, br = b_uvr
                cv2.circle(img, (int(round(bu)), int(round(bv))), max(2, int(round(br))), (220, 220, 220), -1, cv2.LINE_AA)

        # Optional distracting non-round second blob (must be ignored by Detector)
        if self.faults.second_blob:
            cv2.rectangle(img, (25, 25), (125, 43), (235, 235, 235), -1)

        # Render laser spot
        if not self.faults.laser_off:
            s_uv = self._solve_row_sampled_spot(t_mid_ns)
            if s_uv is not None:
                su, sv = s_uv
                cv2.circle(img, (int(round(su)), int(round(sv))), 3, (255, 40, 40), -1, cv2.LINE_AA)

        return img

    def next_frame(self, timeout_ms: int = 20) -> Frame | None:
        del timeout_ms
        if not self._started:
            self.start()

        # Recorded reference-dataset playback path (NF-VLT-21)
        if self._recorded_frames:
            if self._recorded_idx >= len(self._recorded_frames):
                return None
            ref = self._recorded_frames[self._recorded_idx]
            self._recorded_idx += 1
            bgr = cv2.imread(str(ref.frame_path), cv2.IMREAD_COLOR)
            if bgr is None:
                return None
            img = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
            self._last_image = img
            t_ro = ref.t_exposure_ns + (self._row_time_ns * self.height) // 2
            return Frame(
                seq=ref.frame_seq,
                image=img,
                t_exposure_ns=ref.t_exposure_ns,
                t_readout_ns=t_ro,
                exposure_us=int(self.faults.exposure_us),
                analogue_gain=float(self.faults.analogue_gain),
            )

        # Simulate newest-frame-only skipping when caller stalls > 1 frame period (CN-L13)
        now_mono = self._clock.mono()
        skipped = 0
        if self._last_read_mono_ns is not None:
            elapsed = now_mono - self._last_read_mono_ns
            if elapsed > self._frame_period_ns:
                skipped = elapsed // self._frame_period_ns
        if skipped > 0:
            self._seq = (self._seq + skipped) & 0xFFFFFFFF
        else:
            if hasattr(self._clock, "advance"):
                # next exposure one frame period after the last; part of it passed up to the readout
                self._clock.advance(max(0, self._frame_period_ns - self._readout_lead_ns))  # type: ignore[attr-defined]
        self._readout_lead_ns = 0
        self._last_read_mono_ns = self._clock.mono()

        seq = self._seq
        self._seq = (self._seq + 1) & 0xFFFFFFFF

        if self.faults.drop_every_n > 0 and (seq % self.faults.drop_every_n) == 0:
            return None
        if self.faults.missing_timestamp:
            return None

        t_exp = self._clock.now()
        t_ro = t_exp + (self._row_time_ns * self.height) // 2
        img = self.render_at(t_exp)
        if hasattr(self._clock, "advance"):
            # as on the sensor: the frame reaches the node when its readout is complete (finding S7-1)
            self._readout_lead_ns = t_ro - t_exp
            self._clock.advance(self._readout_lead_ns)  # type: ignore[attr-defined]
        self._last_image = img
        return Frame(
            seq=seq,
            image=img,
            t_exposure_ns=t_exp,
            t_readout_ns=t_ro,
            exposure_us=int(self.faults.exposure_us),
            analogue_gain=float(self.faults.analogue_gain),
        )

    def full_frame(self) -> np.ndarray:
        if self._last_image is not None:
            return self._last_image
        return self.render_at(self._clock.now())

    def close(self) -> None:
        self._started = False
