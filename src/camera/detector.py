"""Fast NEON/OpenCV ball-disc and laser-spot detector with rolling-shutter rectification (Detector)."""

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


def _merge_rois(rois: list[tuple[int, int, int, int]]) -> list[tuple[int, int, int, int]]:
    """Merge overlapping (x0, y0, x1, y1) bounding boxes."""
    if len(rois) <= 1:
        return rois
    merged = list(rois)
    changed = True
    while changed:
        changed = False
        out: list[tuple[int, int, int, int]] = []
        for x0, y0, x1, y1 in merged:
            placed = False
            for idx, (ox0, oy0, ox1, oy1) in enumerate(out):
                if x0 <= ox1 and x1 >= ox0 and y0 <= oy1 and y1 >= oy0:
                    out[idx] = (min(x0, ox0), min(y0, oy0), max(x1, ox1), max(y1, oy1))
                    placed = True
                    changed = True
                    break
            if not placed:
                out.append((x0, y0, x1, y1))
        merged = out
    return merged


class Detector:
    """Detect matte-white ball disc and red laser spot in RGB8 frames (NumPy/OpenCV only).

    Uses a unified 3x coarse-to-fine OpenCV pipeline with pre-allocated scratch buffers so
    per-frame detection runs well under the 4 ms camera_action WCET budget on Raspberry Pi 3
    while refining both ball and spot centroids at full 640x480 pixel resolution.
    """

    _COARSE_DIV = 3

    def __init__(self, profile: dict[str, Any], ball_colour: str = "white") -> None:
        # Test branch (debug_ball_colour): "blue" finds the painted ball by colour instead of luma:
        # blueness 1 - 2R/(G + B) (see _ball_image). In the rig's room light the ball is as bright as
        # the board, but it is the only thing with almost no red; marker frames and warm-lit wood are
        # no candidates, so the marker-region reference (ADR-VLT-028) is not needed.
        if ball_colour not in ("white", "blue"):
            raise ValueError(f"ball_colour {ball_colour!r}")
        self.ball_colour = ball_colour
        self._blue = ball_colour == "blue"
        img_cfg = profile.get("image", {})
        self.width = int(img_cfg.get("width_px", 640))
        self.height = int(img_cfg.get("height_px", 480))
        self.min_ball_radius_px = float(img_cfg.get("minimum_ball_diameter_px", 14.0)) / 2.0
        self.max_ball_radius_px = float(img_cfg.get("maximum_ball_diameter_px", 120.0)) / 2.0
        self.ball_luma_thresh = int(img_cfg.get("ball_luma_threshold", 150))
        # Ball threshold relative to the ball itself (test branch, debug-open-problems.md #5): in room
        # light the ball peaks at 76-103 luma with a darker rim, so a fixed threshold keeps only its
        # core. Candidates are what stands out from the background (median luma) by min_contrast;
        # each is then cut at background + edge_fraction x (its median luma - background).
        self.ball_min_contrast = float(img_cfg.get("ball_min_contrast", 25))
        self.ball_edge_fraction = float(img_cfg.get("ball_edge_fraction", 0.5))
        self.spot_red_excess_thresh = int(img_cfg.get("spot_red_excess_threshold", 55))
        self.spot_red_min = int(img_cfg.get("spot_red_min", 170))
        self.min_circularity = float(img_cfg.get("ball_min_circularity", 0.65))
        self.ball_diff_thresh = float(img_cfg.get("ball_diff_threshold", 12))
        self.bg_alpha = float(img_cfg.get("background_update_alpha", 0.05))
        # Shape tests against the white marker frames (test branch): a disc fills its own outline
        # (a frame is hollow) and its smallest enclosing circle (a square fills only 64 %).
        self.min_fill = float(img_cfg.get("ball_min_fill", 0.85))
        self.min_circle_fill = float(img_cfg.get("ball_min_circle_fill", 0.75))
        self._open_kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
        self.max_ball_candidates = int(img_cfg.get("ball_max_candidates", 3))
        self.ball_colour_floor = float(img_cfg.get("ball_colour_floor", 15.0))   # min (G+B)/2 for colour
        # colour noise at gain 8 is much stronger than luma noise: smooth more for the blue ball
        self._fine_blur = 5 if self._blue else 3
        if self._blue:
            # Nothing else in the scene is blue, so the strict shape test against square white marker
            # frames is not needed; a larger opening cuts noise lobes off the ball's outline.
            # blue: share of the blob inside its equal-area circle (see _detect_ball_in_roi)
            self.min_circle_fill = float(img_cfg.get("ball_min_disc_share_colour", 0.8))
            self._open_kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7))
            self.min_circularity = float(img_cfg.get("ball_min_circularity_colour", 0.5))
        # a candidate's median level must exceed the background by this (blue ratio image: the ball
        # ~250, bluish board and frames mostly < 100); 0 for the white ball keeps its behaviour
        self._min_level = float(img_cfg.get("ball_min_level_colour", 100)) if self._blue else 0.0
        self._open_kernel_c = cv2.getStructuringElement(cv2.MORPH_RECT, (2, 2))

        self._min_ball_area = float(np.pi * (self.min_ball_radius_px ** 2) * 0.65)
        self._max_ball_area = float(np.pi * (self.max_ball_radius_px ** 2) * 1.25)

        # Marker regions (ADR-VLT-028): uint8 masks (0/255) of the enlarged marker outlines,
        # float32 luma reference of the static scene inside them, and known-pixel mask.
        self._regions: np.ndarray | None = None
        self._not_regions: np.ndarray | None = None
        self._reference: np.ndarray | None = None
        self._ref_u8: np.ndarray | None = None
        self._known: np.ndarray | None = None
        self._reg_c: np.ndarray | None = None
        self._not_reg_c: np.ndarray | None = None
        self._known_c: np.ndarray | None = None
        self._ref_c: np.ndarray | None = None
        self._ref_c_f32: np.ndarray | None = None
        self._marker_bboxes: list[tuple[int, int, int, int]] = []
        self._marker_bboxes_c: list[tuple[int, int, int, int]] = []
        self._marker_has_unknown: list[bool] = []
        self._ref_rr_idx: int = 0

        self._prev_ball: tuple[Px, Px, Ns] | None = None
        self._prev_spot: tuple[Px, Px, Ns] | None = None

        self._init_buffers(self.height, self.width)

    def _init_buffers(self, h: int, w: int) -> None:
        self._buf_h = h
        self._buf_w = w
        ch = max(1, (h + self._COARSE_DIV - 1) // self._COARSE_DIV)
        cw = max(1, (w + self._COARSE_DIV - 1) // self._COARSE_DIV)
        self._img_c = np.empty((ch, cw, 3), dtype=np.uint8)
        self._r_c = np.empty((ch, cw), dtype=np.uint8)
        self._g_c = np.empty((ch, cw), dtype=np.uint8)
        self._b_c = np.empty((ch, cw), dtype=np.uint8)
        self._excess_c = np.empty((ch, cw), dtype=np.uint8)
        self._spot_mask_c = np.empty((ch, cw), dtype=np.uint8)
        self._r_mask_c = np.empty((ch, cw), dtype=np.uint8)
        self._gray_c = np.empty((ch, cw), dtype=np.uint8)
        self._ball_c = np.empty((ch, cw), dtype=np.uint8)
        self._diff_c = np.empty((ch, cw), dtype=np.uint8)
        self._mask_c = np.empty((ch, cw), dtype=np.uint8)

    @staticmethod
    def _luma(img: np.ndarray) -> np.ndarray:
        return cv2.cvtColor(img, cv2.COLOR_RGB2GRAY)

    def _ball_image(self, rgb: np.ndarray, dst: np.ndarray | None = None) -> np.ndarray:
        """The image the ball stands out in: luma for the white ball, blueness for the blue one."""
        if not self._blue:
            return cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY, dst=dst)
        # Blueness as a ratio, 1 - 2R/(G + B): the blue paint reflects almost no red (~0.99), while the
        # board, white frames and wood keep red near green and blue (<= ~0.7, also when brighter,
        # cooler light turns them bluish; a difference like B - max(R, G) grows with brightness and
        # stopped separating them). Mapped 0.5..1 -> 0..255; pixels darker than 15 count as 0.
        f = cv2.blur(rgb, (3, 3)).astype(np.float32)
        r, g, b = cv2.split(f)
        gb = g + b
        ratio = 1.0 - 2.0 * r / np.maximum(gb, 1.0)
        ratio[gb < 2.0 * self.ball_colour_floor] = 0.0
        out = np.clip((ratio - 0.5) * 510.0, 0, 255).astype(np.uint8)
        if dst is not None:
            dst[...] = out
            return dst
        return out

    def set_marker_regions(self, polygons: list[np.ndarray], reference: np.ndarray) -> None:
        """Install marker regions and the RGB reference frame of the static scene (ADR-VLT-028).

        Inside the regions a bright pixel counts as ball only where its luma differs from the
        reference, so white marker margins cannot mimic the ball but a ball in front of them stays whole.
        """
        if self._blue:
            return                       # colour detection: neutral marker frames are no candidates

        if not polygons:
            self._regions = self._not_regions = self._reference = self._ref_u8 = self._known = None
            self._reg_c = self._not_reg_c = self._known_c = self._ref_c = self._ref_c_f32 = None
            self._marker_bboxes = []
            self._marker_bboxes_c = []
            self._marker_has_unknown = []
            self._ref_rr_idx = 0
            return

        h, w = reference.shape[:2]
        if h != self._buf_h or w != self._buf_w:
            self._init_buffers(h, w)

        ch, cw = self._gray_c.shape
        scale_x = w / float(cw)
        scale_y = h / float(ch)

        mask = np.zeros((h, w), dtype=np.uint8)
        bboxes: list[tuple[int, int, int, int]] = []
        bboxes_c: list[tuple[int, int, int, int]] = []
        for poly in polygons:
            pts = np.asarray(poly, dtype=np.int32)
            cv2.fillPoly(mask, [pts], 255)
            bx, by, bw, bh = cv2.boundingRect(pts)
            x0, y0 = max(0, bx), max(0, by)
            x1, y1 = min(w, bx + bw), min(h, by + bh)
            if x1 > x0 and y1 > y0:
                bboxes.append((x0, y0, x1, y1))
                cx0 = max(0, int(x0 // scale_x))
                cy0 = max(0, int(y0 // scale_y))
                cx1 = min(cw, int(np.ceil(x1 / scale_x)))
                cy1 = min(ch, int(np.ceil(y1 / scale_y)))
                bboxes_c.append((cx0, cy0, max(cx0 + 1, cx1), max(cy0 + 1, cy1)))

        self._regions = mask
        self._not_regions = cv2.bitwise_not(mask)
        self._marker_bboxes = bboxes
        self._marker_bboxes_c = bboxes_c
        self._ref_rr_idx = 0

        luma = self._luma(reference)
        self._reference = luma.astype(np.float32)
        self._ref_u8 = luma.copy()

        # The ball may stand in the reference frame: find it with the regions fully excluded
        # and leave a generous disc around it unknown until the ball has moved away.
        self._known = np.zeros_like(mask)
        ball = self._detect_ball_in_roi(reference, 0, 0, w, h, None, luma_override=luma)
        self._known = mask.copy()
        if ball is not None:
            cv2.circle(
                self._known,
                (int(round(ball[0])), int(round(ball[1]))),
                int(np.ceil(2.0 * ball[2] + 6.0)),
                0,
                -1,
            )

        self._marker_has_unknown = [
            bool(cv2.countNonZero(cv2.bitwise_and(self._regions[y0:y1, x0:x1], cv2.bitwise_not(self._known[y0:y1, x0:x1]))))
            for x0, y0, x1, y1 in self._marker_bboxes
        ]

        # Build coarse reference & masks using the exact same single-step INTER_NEAREST grid as detect().
        ref_img_c = cv2.resize(reference, (cw, ch), interpolation=cv2.INTER_NEAREST)
        self._ref_c = cv2.cvtColor(ref_img_c, cv2.COLOR_RGB2GRAY)
        self._ref_c_f32 = self._ref_c.astype(np.float32)
        self._reg_c = cv2.resize(self._regions, (cw, ch), interpolation=cv2.INTER_NEAREST)
        self._not_reg_c = cv2.bitwise_not(self._reg_c)
        self._known_c = cv2.resize(self._known, (cw, ch), interpolation=cv2.INTER_NEAREST)

    def _update_reference(self, img: np.ndarray, ball: tuple[float, float, float] | None) -> None:
        """Move the reference towards the frame inside the marker regions, outside the found ball.

        Unknown pixels take the frame value directly and become known immediately. Already-known
        marker regions are updated round-robin (one marker bbox per frame) to bound per-frame WCET.
        Without a found ball nothing is updated, so a missed ball is never learnt into the reference.
        """
        if (
            self._regions is None
            or self._reference is None
            or self._ref_u8 is None
            or self._known is None
            or self._reg_c is None
            or self._known_c is None
            or self._ref_c is None
            or self._ref_c_f32 is None
            or not self._marker_bboxes
            or ball is None
        ):
            return

        n_boxes = len(self._marker_bboxes)
        rr_idx = self._ref_rr_idx % n_boxes
        self._ref_rr_idx = (rr_idx + 1) % n_boxes

        bx, by, br = ball
        excl_r = int(np.ceil(br + 6.0))
        bx_i, by_i = int(round(bx)), int(round(by))
        ex0, ey0 = bx_i - excl_r, by_i - excl_r
        ex1, ey1 = bx_i + excl_r, by_i + excl_r

        ch, cw = self._gray_c.shape
        scale_x = self._buf_w / float(cw)
        scale_y = self._buf_h / float(ch)
        bx_c = int(round(bx / scale_x))
        by_c = int(round(by / scale_y))
        excl_r_c = int(np.ceil(excl_r / min(scale_x, scale_y))) + 1

        for idx in range(n_boxes):
            has_unk = self._marker_has_unknown[idx]
            if not has_unk and idx != rr_idx:
                continue
            x0, y0, x1, y1 = self._marker_bboxes[idx]
            cx0, cy0, cx1, cy1 = self._marker_bboxes_c[idx]
            overlaps_ball = ex1 >= x0 and ex0 <= x1 and ey1 >= y0 and ey0 <= y1

            # 1) Full-res marker bbox reference update
            reg_roi = self._regions[y0:y1, x0:x1]
            ref_roi = self._reference[y0:y1, x0:x1]
            known_roi = self._known[y0:y1, x0:x1]
            luma_roi = cv2.cvtColor(img[y0:y1, x0:x1], cv2.COLOR_RGB2GRAY)

            if overlaps_ball:
                upd_mask = reg_roi.copy()
                cv2.circle(upd_mask, (bx_i - x0, by_i - y0), excl_r, 0, -1)
            else:
                upd_mask = reg_roi

            if has_unk:
                blend_mask = cv2.bitwise_and(upd_mask, known_roi)
                learn_mask = cv2.bitwise_and(upd_mask, cv2.bitwise_not(known_roi))
                if cv2.countNonZero(blend_mask):
                    cv2.accumulateWeighted(luma_roi, ref_roi, self.bg_alpha, mask=blend_mask)
                if cv2.countNonZero(learn_mask):
                    learn_bool = learn_mask != 0
                    ref_roi[learn_bool] = luma_roi[learn_bool]
                    known_roi[learn_bool] = 255
                    self._marker_has_unknown[idx] = bool(
                        cv2.countNonZero(cv2.bitwise_and(reg_roi, cv2.bitwise_not(known_roi)))
                    )
            else:
                cv2.accumulateWeighted(luma_roi, ref_roi, self.bg_alpha, mask=upd_mask)
            cv2.convertScaleAbs(ref_roi, dst=self._ref_u8[y0:y1, x0:x1])

            # 2) Coarse marker bbox reference update directly from _gray_c (exact grid alignment)
            reg_c_roi = self._reg_c[cy0:cy1, cx0:cx1]
            ref_c_f32_roi = self._ref_c_f32[cy0:cy1, cx0:cx1]
            known_c_roi = self._known_c[cy0:cy1, cx0:cx1]
            gray_c_roi = self._gray_c[cy0:cy1, cx0:cx1]

            if overlaps_ball:
                upd_c = reg_c_roi.copy()
                cv2.circle(upd_c, (bx_c - cx0, by_c - cy0), excl_r_c, 0, -1)
            else:
                upd_c = reg_c_roi

            if has_unk:
                blend_c = cv2.bitwise_and(upd_c, known_c_roi)
                learn_c = cv2.bitwise_and(upd_c, cv2.bitwise_not(known_c_roi))
                if cv2.countNonZero(blend_c):
                    cv2.accumulateWeighted(gray_c_roi, ref_c_f32_roi, self.bg_alpha, mask=blend_c)
                if cv2.countNonZero(learn_c):
                    learn_c_bool = learn_c != 0
                    ref_c_f32_roi[learn_c_bool] = gray_c_roi[learn_c_bool]
                    known_c_roi[learn_c_bool] = 255
            else:
                cv2.accumulateWeighted(gray_c_roi, ref_c_f32_roi, self.bg_alpha, mask=upd_c)

            cv2.convertScaleAbs(ref_c_f32_roi, dst=self._ref_c[cy0:cy1, cx0:cx1])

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

    def _detect_spot_in_roi(
        self, img: np.ndarray, x0: int, y0: int, x1: int, y1: int
    ) -> tuple[tuple[float, float] | None, float, bool]:
        """Exact full-resolution spot detection inside ROI [y0:y1, x0:x1]."""
        roi = img[y0:y1, x0:x1]
        r, g, b = cv2.split(roi)
        gb_max = cv2.max(g, b)
        red_excess = cv2.subtract(r, gb_max)
        _, ex_mask = cv2.threshold(red_excess, max(0, self.spot_red_excess_thresh - 1), 255, cv2.THRESH_BINARY)
        _, r_mask = cv2.threshold(r, max(0, self.spot_red_min - 1), 255, cv2.THRESH_BINARY)
        spot_mask = cv2.bitwise_and(ex_mask, r_mask)

        if not cv2.countNonZero(spot_mask):
            return None, -1.0, False

        num_labels, _labels, stats, centroids = cv2.connectedComponentsWithStats(spot_mask, connectivity=8)
        if num_labels <= 1:
            return None, -1.0, False

        rh, rw = roi.shape[:2]
        best_score = -1.0
        best_uv: tuple[float, float] | None = None
        had_oversized = False
        for idx in range(1, num_labels):
            area = int(stats[idx, cv2.CC_STAT_AREA])
            w = int(stats[idx, cv2.CC_STAT_WIDTH])
            h = int(stats[idx, cv2.CC_STAT_HEIGHT])
            if area < 1 or area > 225 or max(w, h) > 20:
                had_oversized = True
                continue
            cx_local, cy_local = float(centroids[idx][0]), float(centroids[idx][1])
            xi = min(rw - 1, max(0, int(round(cx_local))))
            yi = min(rh - 1, max(0, int(round(cy_local))))
            score = float(red_excess[yi, xi]) + 0.1 * float(r[yi, xi])
            if score > best_score:
                best_score = score
                best_uv = (cx_local + x0, cy_local + y0)
        return best_uv, best_score, had_oversized

    def _detect_spot(self, img: np.ndarray) -> tuple[float, float] | None:
        """Coarse NEON scan for laser spot followed by exact full-resolution ROI refinement."""
        h, w = img.shape[:2]
        cv2.split(self._img_c, (self._r_c, self._g_c, self._b_c))
        cv2.max(self._g_c, self._b_c, dst=self._excess_c)
        cv2.subtract(self._r_c, self._excess_c, dst=self._excess_c)

        _, max_excess, _, (mx_c, my_c) = cv2.minMaxLoc(self._excess_c)
        if max_excess < self.spot_red_excess_thresh:
            # Check a small full-res window around the last known spot for sub-3px spots.
            if self._prev_spot is not None:
                px, py = int(round(self._prev_spot[0])), int(round(self._prev_spot[1]))
                x0, y0 = max(0, px - 20), max(0, py - 20)
                x1, y1 = min(w, px + 21), min(h, py + 21)
                if x1 > x0 and y1 > y0:
                    uv, _, _ = self._detect_spot_in_roi(img, x0, y0, x1, y1)
                    return uv
            return None

        ch, cw = self._img_c.shape[:2]
        sx = w / float(cw)
        sy = h / float(ch)

        # Fast path: when the global red-excess peak meets spot_red_min, refine a 44x44 full-res ROI.
        if int(self._r_c[my_c, mx_c]) >= self.spot_red_min:
            cx_est = int(round(mx_c * sx))
            cy_est = int(round(my_c * sy))
            x0, y0 = max(0, cx_est - 22), max(0, cy_est - 22)
            x1, y1 = min(w, cx_est + 23), min(h, cy_est + 23)
            uv, _, oversized = self._detect_spot_in_roi(img, x0, y0, x1, y1)
            if uv is not None and not oversized:
                return uv

        # Fallback: scene contains a dark-red region or an oversized red distractor; inspect all
        # compact candidates on the coarse mask and refine each at full resolution.
        cv2.threshold(self._excess_c, max(0, self.spot_red_excess_thresh - 1), 255, cv2.THRESH_BINARY, dst=self._spot_mask_c)
        cv2.threshold(self._r_c, max(0, self.spot_red_min - 1), 255, cv2.THRESH_BINARY, dst=self._r_mask_c)
        cv2.bitwise_and(self._spot_mask_c, self._r_mask_c, dst=self._spot_mask_c)
        if not cv2.countNonZero(self._spot_mask_c):
            return None

        num_labels, _labels, stats, _centroids = cv2.connectedComponentsWithStats(self._spot_mask_c, connectivity=8)
        best_score = -1.0
        best_uv: tuple[float, float] | None = None
        for idx in range(1, num_labels):
            area_c = int(stats[idx, cv2.CC_STAT_AREA])
            bw_c = int(stats[idx, cv2.CC_STAT_WIDTH])
            bh_c = int(stats[idx, cv2.CC_STAT_HEIGHT])
            if area_c < 1 or area_c > 64 or max(bw_c, bh_c) > 10:
                continue
            lx = int(stats[idx, cv2.CC_STAT_LEFT])
            ty = int(stats[idx, cv2.CC_STAT_TOP])
            x0 = max(0, int(lx * sx) - 10)
            y0 = max(0, int(ty * sy) - 10)
            x1 = min(w, int(np.ceil((lx + bw_c) * sx)) + 10)
            y1 = min(h, int(np.ceil((ty + bh_c) * sy)) + 10)
            uv, score, _ = self._detect_spot_in_roi(img, x0, y0, x1, y1)
            if uv is not None and score > best_score:
                best_score = score
                best_uv = uv
        return best_uv

    def _detect_ball_in_roi(
        self,
        img: np.ndarray,
        x0: int,
        y0: int,
        x1: int,
        y1: int,
        spot_uv: tuple[float, float] | None,
        luma_override: np.ndarray | None = None,
    ) -> tuple[float, float, float] | None:
        """Exact full-resolution ball detection inside ROI [y0:y1, x0:x1]."""
        roi_img = img[y0:y1, x0:x1]
        luma_roi = luma_override if luma_override is not None else self._ball_image(roi_img)
        ball_mask = self._relative_ball_mask(luma_roi)
        if ball_mask is None:
            return None

        if self._regions is not None and self._not_regions is not None and self._ref_u8 is not None and self._known is not None:
            reg_roi = self._regions[y0:y1, x0:x1]
            if cv2.countNonZero(reg_roi):
                diff_roi = cv2.absdiff(luma_roi, self._ref_u8[y0:y1, x0:x1])
                _, diff_m = cv2.threshold(diff_roi, max(0, int(self.ball_diff_thresh) - 1), 255, cv2.THRESH_BINARY)
                allow_m = cv2.bitwise_or(
                    self._not_regions[y0:y1, x0:x1],
                    cv2.bitwise_and(self._known[y0:y1, x0:x1], diff_m),
                )
                cv2.bitwise_and(ball_mask, allow_m, dst=ball_mask)

        # If the red spot lies on/near this ROI, keep its saturated pixels inside the ball mask
        # so the laser spot does not punch a hole in the ball's white disc (computed only on a tiny patch around spot).
        if spot_uv is not None:
            sx, sy = int(round(spot_uv[0])), int(round(spot_uv[1]))
            px0 = max(x0, sx - 12)
            py0 = max(y0, sy - 12)
            px1 = min(x1, sx + 13)
            py1 = min(y1, sy + 13)
            if px1 > px0 and py1 > py0:
                patch = img[py0:py1, px0:px1]
                r, g, b = cv2.split(patch)
                gb_max = cv2.max(g, b)
                red_excess = cv2.subtract(r, gb_max)
                _, ex_m = cv2.threshold(red_excess, max(0, self.spot_red_excess_thresh - 1), 255, cv2.THRESH_BINARY)
                _, r_m = cv2.threshold(r, max(0, self.spot_red_min - 1), 255, cv2.THRESH_BINARY)
                dst_patch = ball_mask[py0 - y0:py1 - y0, px0 - x0:px1 - x0]
                cv2.bitwise_or(dst_patch, cv2.bitwise_and(ex_m, r_m), dst=dst_patch)

        if not cv2.countNonZero(ball_mask):
            return None

        contours, _ = cv2.findContours(ball_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        best_area = 0.0
        best_circle: tuple[float, float, float] | None = None
        min_r = self.min_ball_radius_px * 0.8
        for cnt in contours:
            area = float(cv2.contourArea(cnt))
            if area < self._min_ball_area or area > self._max_ball_area:
                continue
            perim = float(cv2.arcLength(cnt, True))
            if perim <= 1e-6:
                continue
            circularity = (4.0 * np.pi * area) / (perim * perim)
            if circularity < self.min_circularity:
                continue
            if not self._blue:
                (_, _), r_enc = cv2.minEnclosingCircle(cnt)
                if area < self.min_circle_fill * np.pi * r_enc * r_enc:
                    continue
            bx, by, bw, bh = cv2.boundingRect(cnt)
            inside = np.zeros((bh, bw), np.uint8)
            cv2.drawContours(inside, [cnt], -1, 255, -1, offset=(-bx, -by))
            filled = cv2.countNonZero(cv2.bitwise_and(inside, ball_mask[by:by + bh, bx:bx + bw]))
            if filled < self.min_fill * cv2.countNonZero(inside):
                continue
            m = cv2.moments(cnt)
            if m["m00"] <= 1e-6:
                continue
            cx = m["m10"] / m["m00"] + x0
            cy = m["m01"] / m["m00"] + y0
            radius = float(np.sqrt(area / np.pi))
            if self._blue:
                # Blue ball: share of the blob inside the equal-area circle around its centre (a lobe,
                # e.g. where the string attaches, hardly changes it; the enclosing circle grows a lot).
                # The centre is then taken from the pixels inside that circle, so a lobe does not pull it.
                blob = inside[:, :].copy()
                cv2.bitwise_and(blob, ball_mask[by:by + bh, bx:bx + bw], dst=blob)
                disc = np.zeros_like(blob)
                cv2.circle(disc, (int(round(cx - x0 - bx)), int(round(cy - y0 - by))), int(round(radius)), 255, -1)
                core = cv2.bitwise_and(blob, disc)
                n_core = cv2.countNonZero(core)
                if n_core < self.min_circle_fill * cv2.countNonZero(blob):
                    continue
                mc = cv2.moments(core, binaryImage=True)
                if mc["m00"] > 0:
                    cx = mc["m10"] / mc["m00"] + x0 + bx
                    cy = mc["m01"] / mc["m00"] + y0 + by
            if not (min_r <= radius <= self.max_ball_radius_px):
                continue
            if area > best_area:
                best_area = area
                best_circle = (float(cx), float(cy), radius)

        return best_circle

    def _relative_ball_mask(self, luma_roi: np.ndarray) -> np.ndarray | None:
        """Mask of the bright candidates in the ROI, each cut at half its own contrast to the background.

        Smoothed against sensor noise (gain up to 8); background = 25th percentile of the ROI (sampled
        every 2nd pixel), which holds at least a 12 px margin of background around each candidate.
        """
        blur = cv2.blur(luma_roi, (self._fine_blur, self._fine_blur))
        flat = blur[::2, ::2].ravel()
        k = max(0, flat.size // 4 - 1)
        bg = float(np.partition(flat, k)[k])
        _, seed = cv2.threshold(blur, min(254.0, bg + self.ball_min_contrast - 1), 255, cv2.THRESH_BINARY)
        cv2.morphologyEx(seed, cv2.MORPH_OPEN, self._open_kernel, dst=seed)    # cut the string off
        n, labels, stats, _ = cv2.connectedComponentsWithStats(seed, connectivity=8)
        if n <= 1:
            return None
        mask = np.zeros_like(blur)
        h, w = blur.shape
        min_seed_area = max(4, int(self._min_ball_area * 0.15))
        for idx in range(1, n):
            if int(stats[idx, cv2.CC_STAT_AREA]) < min_seed_area:
                continue
            lx, ty = int(stats[idx, cv2.CC_STAT_LEFT]), int(stats[idx, cv2.CC_STAT_TOP])
            bw, bh = int(stats[idx, cv2.CC_STAT_WIDTH]), int(stats[idx, cv2.CC_STAT_HEIGHT])
            # median, not the maximum: a saturated laser spot covers less than half of the ball
            vals = blur[ty:ty + bh, lx:lx + bw][labels[ty:ty + bh, lx:lx + bw] == idx]
            level = float(np.partition(vals, vals.size // 2)[vals.size // 2])
            if level - bg < self._min_level:
                continue
            thr = bg + self.ball_edge_fraction * (level - bg)
            pad = max(4, max(bw, bh) // 2)
            sx0, sy0 = max(0, lx - pad), max(0, ty - pad)
            sx1, sy1 = min(w, lx + bw + pad), min(h, ty + bh + pad)
            _, part = cv2.threshold(blur[sy0:sy1, sx0:sx1], max(0.0, thr - 1.0), 255, cv2.THRESH_BINARY)
            cv2.bitwise_or(mask[sy0:sy1, sx0:sx1], part, dst=mask[sy0:sy1, sx0:sx1])
        # Remove thin lines (the pendulum string, 2-3 px) so they do not distort the ball's outline.
        cv2.morphologyEx(mask, cv2.MORPH_OPEN, self._open_kernel, dst=mask)
        return mask if cv2.countNonZero(mask) else None

    def _detect_ball(
        self, img: np.ndarray, spot_uv: tuple[float, float] | None
    ) -> tuple[float, float, float] | None:
        """Coarse candidate search on the shared 3x grid followed by full-resolution ROI refinement."""
        h, w = img.shape[:2]
        ch, cw = self._gray_c.shape
        self._ball_image(self._img_c, dst=self._gray_c)
        # Background = median luma of a sparse sample (the ball covers a few % of the image). No blur:
        # single noisy pixels are dropped below, a candidate needs at least 2x2 coarse pixels.
        sample = self._gray_c[::4, ::4].ravel()
        bg = float(np.partition(sample, sample.size // 2)[sample.size // 2])
        seed = min(254.0, bg + self.ball_min_contrast - 2)
        cv2.threshold(self._gray_c, seed, 255, cv2.THRESH_BINARY, dst=self._ball_c)

        if self._reg_c is not None and self._not_reg_c is not None and self._known_c is not None and self._ref_c is not None:
            coarse_diff = max(1, int(self.ball_diff_thresh) - 2)
            cv2.absdiff(self._gray_c, self._ref_c, dst=self._diff_c)
            cv2.threshold(self._diff_c, coarse_diff - 1, 255, cv2.THRESH_BINARY, dst=self._diff_c)
            cv2.bitwise_and(self._known_c, self._diff_c, dst=self._mask_c)
            cv2.bitwise_or(self._not_reg_c, self._mask_c, dst=self._mask_c)
            cv2.bitwise_and(self._ball_c, self._mask_c, dst=self._ball_c)

        if spot_uv is not None:
            sx_c = int(round(spot_uv[0] * cw / float(w)))
            sy_c = int(round(spot_uv[1] * ch / float(h)))
            if 0 <= sx_c < cw and 0 <= sy_c < ch:
                cv2.circle(self._ball_c, (sx_c, sy_c), 2, 255, -1)

        if not cv2.countNonZero(self._ball_c):
            return None

        # Coarse: cut thin lines (string, 1 coarse px) and drop candidates with a hole: a white marker
        # frame is a ring around its black code, the ball is solid.
        cv2.morphologyEx(self._ball_c, cv2.MORPH_OPEN, self._open_kernel_c, dst=self._ball_c)
        found, hierarchy = cv2.findContours(self._ball_c, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_SIMPLE)
        if not found or hierarchy is None:
            return None
        holes: dict[int, float] = {}
        for i, (_n, _p, _child, parent) in enumerate(hierarchy[0]):
            if parent >= 0:
                holes[parent] = holes.get(parent, 0.0) + float(cv2.contourArea(found[i]))
        contours_c = [c for i, c in enumerate(found) if hierarchy[0][i][3] < 0
                      and holes.get(i, 0.0) <= 0.1 * max(1.0, float(cv2.contourArea(c)))]
        if not contours_c:
            return None

        scale_x = w / float(cw)
        scale_y = h / float(ch)
        max_dim_c = int(np.ceil((self.max_ball_radius_px * 2.5) / min(scale_x, scale_y))) + 4
        # at least 70 % of the smallest ball diameter: noise clumps at gain 8 stay out
        min_dim_c = max(3, int(round(self.min_ball_radius_px * 2.0 * 0.7 / max(scale_x, scale_y))))

        rois: list[tuple[int, int, int, int]] = []
        fills: list[float] = []
        corners: list[int] = []                    # a disc leaves the box corners empty, a square not
        for cnt in contours_c:
            bx, by, bw, bh = cv2.boundingRect(cnt)
            if min(bw, bh) < min_dim_c or bw > max_dim_c or bh > max_dim_c:
                continue
            # a disc: not elongated, fills its box (pi/4); marker frame fragments are thin L shapes
            n_px = cv2.countNonZero(self._ball_c[by:by + bh, bx:bx + bw])
            if max(bw, bh) > 2 * min(bw, bh) or n_px < 0.55 * bw * bh:
                continue
            fills.append(n_px / float(bw * bh))
            box = self._ball_c[by:by + bh, bx:bx + bw]
            corners.append(int(box[0, 0] > 0) + int(box[0, -1] > 0) + int(box[-1, 0] > 0) + int(box[-1, -1] > 0))
            fx0 = int(bx * scale_x)
            fy0 = int(by * scale_y)
            fx1 = int(np.ceil((bx + bw) * scale_x))
            fy1 = int(np.ceil((by + bh) * scale_y))
            pad = max(12, int(max(fx1 - fx0, fy1 - fy0) * 0.25))
            rois.append((max(0, fx0 - pad), max(0, fy0 - pad), min(w, fx1 + pad), min(h, fy1 + pad)))

        if not rois:
            return None

        # Each candidate separately: merging joined the ball with nearby marker frames. At most
        # ball_max_candidates per frame (the rig's dark, noisy image gave ~37, 90 ms per frame on the
        # Pi): the one holding the last ball position first, then the most disc-like (a disc fills
        # pi/4 of its box and none of its corners, a square all of it) (test branch).
        prev = self._prev_ball
        def rank(i: int) -> tuple[int, int, float]:
            x0, y0, x1, y1 = rois[i]
            holds_prev = prev is not None and x0 <= prev[0] < x1 and y0 <= prev[1] < y1
            return (0 if holds_prev else 1, corners[i], abs(fills[i] - np.pi / 4.0))
        order = sorted(range(len(rois)), key=rank)[: self.max_ball_candidates]
        best_ball: tuple[float, float, float] | None = None
        best_r = 0.0
        for i in order:
            x0, y0, x1, y1 = rois[i]
            cand = self._detect_ball_in_roi(img, x0, y0, x1, y1, spot_uv)
            if cand is not None and prev is not None and rank(i)[0] == 0:
                return cand                                    # tracked ball found where it was
            if cand is not None and cand[2] > best_r:
                best_r = cand[2]
                best_ball = cand
        return best_ball

    def detect(self, frame: Frame, row_time: Callable[[Px], int]) -> Detection:
        img = frame.image
        h, w = img.shape[:2]
        if h != self._buf_h or w != self._buf_w:
            self._init_buffers(h, w)

        # Shared 3x RGB downsample for both spot scan and coarse ball search.
        cv2.resize(img, (self._img_c.shape[1], self._img_c.shape[0]), dst=self._img_c, interpolation=cv2.INTER_NEAREST)

        raw_spot = self._detect_spot(img)
        raw_ball = self._detect_ball(img, raw_spot)
        # If the laser spot was sub-3px on the ball and missed by the coarse scan, check the ball ROI.
        if raw_spot is None and raw_ball is not None:
            bx, by, br = raw_ball
            pad = int(np.ceil(br)) + 6
            x0, y0 = max(0, int(bx) - pad), max(0, int(by) - pad)
            x1, y1 = min(w, int(bx) + pad + 1), min(h, int(by) + pad + 1)
            if x1 > x0 and y1 > y0:
                uv, _, _ = self._detect_spot_in_roi(img, x0, y0, x1, y1)
                if uv is not None:
                    raw_spot = uv
        self._update_reference(img, raw_ball)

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
