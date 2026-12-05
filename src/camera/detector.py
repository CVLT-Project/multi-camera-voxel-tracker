"""Vectorized ball-disc and laser-spot detector with rolling-shutter rectification (Detector)."""

from __future__ import annotations

from typing import Any, Callable, NamedTuple

import cv2
import numpy as np

from camera.frame_source import Frame
from common.types import Ns, Px


class Detection(NamedTuple):
    ball: tuple[Px, Px, Px] | None
    spot: tuple[Px, Px] | None
    t_ball_sample_ns: Ns | None
    t_spot_sample_ns: Ns | None


class Detector:
    """Detect matte-white ball disc and red laser spot in RGB8 frames (NumPy/OpenCV only)."""

    def __init__(self, profile: dict[str, Any]) -> None:
        img_cfg = profile.get("image", {})
        self.width = int(img_cfg.get("width_px", 640))
        self.height = int(img_cfg.get("height_px", 480))
        self.min_ball_radius_px = float(img_cfg.get("minimum_ball_diameter_px", 14.0)) / 2.0
        self.max_ball_radius_px = float(img_cfg.get("maximum_ball_diameter_px", 120.0)) / 2.0
        self.ball_luma_thresh = int(img_cfg.get("ball_luma_threshold", 150))
        self.spot_red_excess_thresh = int(img_cfg.get("spot_red_excess_threshold", 55))
        self.spot_red_min = int(img_cfg.get("spot_red_min", 170))
        self.min_circularity = float(img_cfg.get("ball_min_circularity", 0.65))
        self._marker_mask: np.ndarray | None = None

        self._prev_ball: tuple[Px, Px, Ns] | None = None
        self._prev_spot: tuple[Px, Px, Ns] | None = None

    def set_static_mask(self, polygons: list[np.ndarray]) -> None:
        """Optionally mask static white marker regions so they cannot mimic the ball."""
        if not polygons:
            self._marker_mask = None
            return
        mask = np.full((self.height, self.width), 255, dtype=np.uint8)
        for poly in polygons:
            cv2.fillPoly(mask, [np.asarray(poly, dtype=np.int32)], 0)
        self._marker_mask = mask

    def _rectify(
        self,
        u: float,
        v: float,
        t_sample_ns: Ns,
        t_mid_ns: Ns,
        prev: tuple[Px, Px, Ns] | None,
    ) -> tuple[Px, Px, tuple[Px, Px, Ns]]:
        new_prev = (u, v, t_sample_ns)
        if prev is None:
            return u, v, new_prev
        dt_ns = t_sample_ns - prev[2]
        if not (1_000_000 <= dt_ns <= 50_000_000):
            return u, v, new_prev
        dt_s = dt_ns / 1e9
        vx = (u - prev[0]) / dt_s
        vy = (v - prev[1]) / dt_s
        corr_s = (t_mid_ns - t_sample_ns) / 1e9
        u_mid = min(float(self.width - 1), max(0.0, u + vx * corr_s))
        v_mid = min(float(self.height - 1), max(0.0, v + vy * corr_s))
        return u_mid, v_mid, new_prev

    def _detect_spot(self, img: np.ndarray) -> tuple[float, float] | None:
        r = img[:, :, 0].astype(np.int16)
        gb_max = np.maximum(img[:, :, 1], img[:, :, 2]).astype(np.int16)
        red_excess = r - gb_max
        spot_mask = ((red_excess >= self.spot_red_excess_thresh) & (r >= self.spot_red_min)).astype(np.uint8) * 255

        num_labels, _labels, stats, centroids = cv2.connectedComponentsWithStats(spot_mask, connectivity=8)
        if num_labels <= 1:
            return None

        best_score = -1.0
        best_uv: tuple[float, float] | None = None
        for idx in range(1, num_labels):
            area = int(stats[idx, cv2.CC_STAT_AREA])
            w = int(stats[idx, cv2.CC_STAT_WIDTH])
            h = int(stats[idx, cv2.CC_STAT_HEIGHT])
            if area < 1 or area > 225 or max(w, h) > 20:
                continue
            cx, cy = float(centroids[idx][0]), float(centroids[idx][1])
            xi = min(self.width - 1, max(0, int(round(cx))))
            yi = min(self.height - 1, max(0, int(round(cy))))
            score = float(red_excess[yi, xi]) + 0.1 * float(r[yi, xi])
            if score > best_score:
                best_score = score
                best_uv = (cx, cy)
        return best_uv

    def _detect_ball(self, img: np.ndarray, spot_uv: tuple[float, float] | None) -> tuple[float, float, float] | None:
        # Luma approximation in integer arithmetic: (77*R + 150*G + 29*B) >> 8
        luma = ((77 * img[:, :, 0].astype(np.uint16)
                 + 150 * img[:, :, 1].astype(np.uint16)
                 + 29 * img[:, :, 2].astype(np.uint16)) >> 8).astype(np.uint8)
        ball_mask = (luma >= self.ball_luma_thresh).astype(np.uint8) * 255
        if self._marker_mask is not None:
            ball_mask &= self._marker_mask

        # If the red spot lies on the ball disc, keep those pixels inside the ball mask
        # so a saturated red spot does not punch a hole in the ball's white disc.
        if spot_uv is not None:
            sx, sy = int(round(spot_uv[0])), int(round(spot_uv[1]))
            if 0 <= sx < self.width and 0 <= sy < self.height:
                r = img[:, :, 0].astype(np.int16)
                gb_max = np.maximum(img[:, :, 1], img[:, :, 2]).astype(np.int16)
                near_red = ((r - gb_max) >= self.spot_red_excess_thresh) & (r >= self.spot_red_min)
                ball_mask[near_red] = 255

        contours, _ = cv2.findContours(ball_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        min_area = np.pi * (self.min_ball_radius_px ** 2) * 0.65
        max_area = np.pi * (self.max_ball_radius_px ** 2) * 1.25

        best_area = 0.0
        best_circle: tuple[float, float, float] | None = None
        for cnt in contours:
            area = float(cv2.contourArea(cnt))
            if area < min_area or area > max_area:
                continue
            perim = float(cv2.arcLength(cnt, True))
            if perim <= 1e-6:
                continue
            circularity = (4.0 * np.pi * area) / (perim * perim)
            if circularity < self.min_circularity:
                continue
            m = cv2.moments(cnt)
            if m["m00"] <= 1e-6:
                continue
            cx = m["m10"] / m["m00"]
            cy = m["m01"] / m["m00"]
            radius = float(np.sqrt(area / np.pi))
            if not (self.min_ball_radius_px * 0.8 <= radius <= self.max_ball_radius_px):
                continue
            if area > best_area:
                best_area = area
                best_circle = (float(cx), float(cy), radius)

        return best_circle

    def detect(self, frame: Frame, row_time: Callable[[Px], int]) -> Detection:
        img = frame.image
        raw_spot = self._detect_spot(img)
        raw_ball = self._detect_ball(img, raw_spot)

        ball_out: tuple[Px, Px, Px] | None = None
        t_ball_sample: Ns | None = None
        if raw_ball is not None:
            bx, by, br = raw_ball
            t_ball_sample = frame.t_exposure_ns + int(row_time(by))
            bx_mid, by_mid, self._prev_ball = self._rectify(
                bx, by, t_ball_sample, frame.t_exposure_ns, self._prev_ball
            )
            ball_out = (bx_mid, by_mid, br)
        else:
            self._prev_ball = None

        spot_out: tuple[Px, Px] | None = None
        t_spot_sample: Ns | None = None
        if raw_spot is not None:
            sx, sy = raw_spot
            t_spot_sample = frame.t_exposure_ns + int(row_time(sy))
            sx_mid, sy_mid, self._prev_spot = self._rectify(
                sx, sy, t_spot_sample, frame.t_exposure_ns, self._prev_spot
            )
            spot_out = (sx_mid, sy_mid)
        else:
            self._prev_spot = None

        return Detection(
            ball=ball_out,
            spot=spot_out,
            t_ball_sample_ns=t_ball_sample,
            t_spot_sample_ns=t_spot_sample,
        )
