"""Continuous runtime pose verification against visible ArUco markers (PoseChecker)."""

from __future__ import annotations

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
