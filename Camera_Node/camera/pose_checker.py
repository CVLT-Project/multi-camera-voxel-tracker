"""Continuous runtime pose verification against visible ArUco markers (PoseChecker)."""

from __future__ import annotations

import multiprocessing as mp
import os
import queue
from typing import Any

import numpy as np

from camera.calibrator import _aruco_detector, detect_known_markers
from common.camera_model import CameraModel
from common.messages import CameraCalibration
from common.setup_identity import MarkerMap
from common.types import Px


class PoseChecker:
    """Check camera pose residual every 1 s; flag moved if > max_error_px."""

    def __init__(self, marker_map: MarkerMap, max_error_px: Px = 2.0) -> None:
        self.marker_map = marker_map
        self.max_error_px = float(max_error_px)
        self._detector = _aruco_detector()

    def check(self, image: np.ndarray, cal: CameraCalibration) -> tuple[bool, Px]:
        """Return (ok, residual_px) for visible markers against cal."""
        matched_ids, matched_corners, _planes = detect_known_markers(image, self.marker_map, self._detector)
        if not matched_ids:
            return False, float("inf")

        model = CameraModel(cal)
        corner_errors: list[float] = []
        for mid, observed in zip(matched_ids, matched_corners):
            pts_3d = np.asarray(self.marker_map.markers[mid].corners_mm, dtype=np.float64)
            projected = model.project_many(pts_3d)
            dists = np.linalg.norm(observed - projected, axis=1)
            corner_errors.extend(float(d) for d in dists)

        if not corner_errors:
            return False, float("inf")

        median_err = float(np.median(np.asarray(corner_errors, dtype=np.float64)))
        return (median_err <= self.max_error_px), median_err


def _pose_worker_main(
    marker_map: MarkerMap,
    max_error_px: float,
    in_q: Any,
    out_q: Any,
    cpu: int | None,
) -> None:
    if cpu is not None and hasattr(os, "sched_setaffinity"):
        try:
            os.sched_setaffinity(0, {int(cpu)})
        except OSError:
            pass
    if hasattr(os, "nice"):
        try:
            os.nice(10)
        except OSError:
            pass

    checker = PoseChecker(marker_map, max_error_px=max_error_px)
    while True:
        item = in_q.get()
        if item is None:
            break
        image, cal = item
        ok, err_px = checker.check(image, cal)
        try:
            out_q.put_nowait((ok, err_px))
        except queue.Full:
            pass


class PoseCheckWorker:
    """Run PoseChecker in a separate low-priority process (core 2) without blocking camera_action."""

    def __init__(self, marker_map: MarkerMap, max_error_px: Px = 2.0, cpu: int | None = 2) -> None:
        self._marker_map = marker_map
        self._max_error_px = float(max_error_px)
        self._cpu = cpu
        self._ctx = mp.get_context("spawn")
        self._in_q: Any = self._ctx.Queue(maxsize=1)
        self._out_q: Any = self._ctx.Queue(maxsize=8)
        self._proc: Any = None
        self.dropped: int = 0

    def start(self) -> None:
        if self._proc is not None and self._proc.is_alive():
            return
        self._proc = self._ctx.Process(
            target=_pose_worker_main,
            args=(self._marker_map, self._max_error_px, self._in_q, self._out_q, self._cpu),
            name="vlt-pose-check",
            daemon=True,
        )
        self._proc.start()

    def submit(self, image: np.ndarray, cal: CameraCalibration) -> bool:
        """Non-blocking snapshot submit; False if worker is still busy."""
        if self._proc is None or not self._proc.is_alive():
            self.start()
        try:
            self._in_q.put_nowait((image, cal))
            return True
        except queue.Full:
            self.dropped += 1
            return False

    def poll_result(self) -> tuple[bool, Px] | None:
        """Non-blocking check for the newest pose-check result."""
        latest: tuple[bool, Px] | None = None
        while True:
            try:
                latest = self._out_q.get_nowait()
            except queue.Empty:
                break
        return latest

    def close(self) -> None:
        if self._proc is not None:
            try:
                self._in_q.put_nowait(None)
            except Exception:
                pass
            self._proc.join(timeout=1.5)
            if self._proc.is_alive():
                self._proc.terminate()
            self._proc = None
