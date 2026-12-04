"""Automatic start-up camera calibration from ArUco cube markers (Calibrator)."""

from __future__ import annotations

import math
from typing import Any, Iterator

import cv2
import numpy as np

from common.clock_status import ClockStatus
from common.messages import CameraCalibration
from common.setup_identity import MarkerMap, compute_calibration_id
from common.types import MonoNs


class CalibrationFailed(Exception):
    """Raised when start-up marker calibration fails."""

    def __init__(self, reason: str) -> None:
        self.reason = reason  # 'too_few_markers' | 'residual' | 'timeout'
        super().__init__(reason)


def _aruco_detector() -> cv2.aruco.ArucoDetector:
    dictionary = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_50)
    params = cv2.aruco.DetectorParameters()
    params.cornerRefinementMethod = cv2.aruco.CORNER_REFINE_SUBPIX
    params.cornerRefinementWinSize = 5
    params.cornerRefinementMaxIterations = 30
    params.cornerRefinementMinAccuracy = 0.05
    return cv2.aruco.ArucoDetector(dictionary, params)


def detect_known_markers(
    image: np.ndarray,
    marker_map: MarkerMap,
    detector: cv2.aruco.ArucoDetector | None = None,
) -> tuple[list[int], list[np.ndarray], set[str]]:
    """Detect DICT_4X4_50 markers present in marker_map; return (ids, corners, planes)."""
    det = detector or _aruco_detector()
    gray = cv2.cvtColor(image, cv2.COLOR_RGB2GRAY) if image.ndim == 3 else image
    corners_list, ids, _rejected = det.detectMarkers(gray)
    if ids is None or len(ids) == 0:
        return [], [], set()

    matched_ids: list[int] = []
    matched_corners: list[np.ndarray] = []
    planes: set[str] = set()
    seen: set[int] = set()
    for c, raw_id in zip(corners_list, ids.flatten()):
        mid = int(raw_id)
        if mid in marker_map.markers and mid not in seen:
            seen.add(mid)
            matched_ids.append(mid)
            matched_corners.append(np.asarray(c, dtype=np.float64).reshape(4, 2))
            planes.add(marker_map.markers[mid].plane)
    return matched_ids, matched_corners, planes


class Calibrator:
    """Automatic camera calibration from >= 4 markers on >= 2 planes within <= 10 s."""

    def __init__(
        self,
        marker_map: MarkerMap,
        profile: dict[str, Any],
        camera_id: int,
        clock: ClockStatus | None = None,
        session_id: str = "0" * 32,
        setup_revision: str = "0" * 64,
        max_reprojection_px: float | None = None,
    ) -> None:
        self.marker_map = marker_map
        self.profile = profile
        self.camera_id = int(camera_id)
        self._clock = clock or ClockStatus()
        self.session_id = session_id
        self.setup_revision = setup_revision

        img_cfg = profile.get("image", {})
        cal_cfg = profile.get("calibration", {})
        self.width = int(img_cfg.get("width_px", 640))
        self.height = int(img_cfg.get("height_px", 480))
        self.fx_guess = float(img_cfg.get("nominal_fx_px", 1357.0))
        self.fy_guess = float(img_cfg.get("nominal_fy_px", 1357.0))
        self.cx_guess = float(img_cfg.get("nominal_cx_px", self.width / 2.0))
        self.cy_guess = float(img_cfg.get("nominal_cy_px", self.height / 2.0))
        self.min_markers_per_plane = int(cal_cfg.get("minimum_complete_markers_per_plane", 4))
        self.min_planes = int(cal_cfg.get("minimum_planes", 2))
        self.max_reprojection_px = float(
            max_reprojection_px if max_reprojection_px is not None else cal_cfg.get("reprojection_error_max_px", 0.5)
        )
        self.fit_distortion = bool(cal_cfg.get("fit_distortion", False))
        self.initial_distortion = np.asarray(
            cal_cfg.get("initial_distortion", [0.0, 0.0, 0.0, 0.0, 0.0]),
            dtype=np.float64,
        ).reshape(5, 1)
        self._detector = _aruco_detector()

    def _plane_counts(self, matched_ids: list[int]) -> dict[str, int]:
        counts: dict[str, int] = {}
        for mid in matched_ids:
            plane = self.marker_map.markers[mid].plane
            counts[plane] = counts.get(plane, 0) + 1
        return counts

    def _solve_from_frame(self, image: np.ndarray) -> CameraCalibration:
        matched_ids, matched_corners, _planes = detect_known_markers(image, self.marker_map, self._detector)
        counts = self._plane_counts(matched_ids)
        qualified_planes = sum(1 for c in counts.values() if c >= self.min_markers_per_plane)
        if qualified_planes < self.min_planes:
            raise CalibrationFailed("too_few_markers")

        obj_pts = np.concatenate(
            [np.asarray(self.marker_map.markers[mid].corners_mm, dtype=np.float32) for mid in matched_ids],
            axis=0,
        )
        img_pts = np.concatenate([c.astype(np.float32) for c in matched_corners], axis=0)

        k_init = np.array(
            [
                [self.fx_guess, 0.0, self.cx_guess],
                [0.0, self.fy_guess, self.cy_guess],
                [0.0, 0.0, 1.0],
            ],
            dtype=np.float64,
        )
        dist_init = self.initial_distortion.copy()

        flags = (
            cv2.CALIB_USE_INTRINSIC_GUESS
            | cv2.CALIB_FIX_ASPECT_RATIO
            | cv2.CALIB_ZERO_TANGENT_DIST
            | cv2.CALIB_FIX_K2
            | cv2.CALIB_FIX_K3
        )
        if not self.fit_distortion:
            flags |= cv2.CALIB_FIX_K1
        rms, K_fit, dist_fit, rvecs, tvecs = cv2.calibrateCamera(
            [obj_pts],
            [img_pts],
            (self.width, self.height),
            k_init.copy(),
            dist_init.copy(),
            flags=flags,
        )
        if not math.isfinite(rms) or K_fit[0, 0] <= 0.0 or K_fit[1, 1] <= 0.0:
            raise CalibrationFailed("residual")

        # Refine extrinsics via solvePnP with the fitted/regularized intrinsics
        ok, rvec, tvec = cv2.solvePnP(
            obj_pts.astype(np.float64),
            img_pts.astype(np.float64),
            K_fit,
            dist_fit,
            rvecs[0].copy(),
            tvecs[0].copy(),
            useExtrinsicGuess=True,
            flags=cv2.SOLVEPNP_ITERATIVE,
        )
        if not ok:
            raise CalibrationFailed("residual")

        proj, _ = cv2.projectPoints(obj_pts.astype(np.float64), rvec, tvec, K_fit, dist_fit)
        errors = np.linalg.norm(proj.reshape(-1, 2) - img_pts.astype(np.float64), axis=1)
        rms_px = float(np.sqrt(np.mean(errors ** 2)))
        if not math.isfinite(rms_px) or rms_px > self.max_reprojection_px:
            raise CalibrationFailed("residual")

        R_cv, _ = cv2.Rodrigues(rvec)
        R_cam_to_cube = R_cv.T
        if abs(float(np.linalg.det(R_cam_to_cube)) - 1.0) > 1e-4:
            raise CalibrationFailed("residual")
        t_cube = (-R_cam_to_cube @ tvec.reshape(3)).reshape(3)

        # Ensure all observed markers lie in front of the camera
        z_cam = (R_cv @ obj_pts.T + tvec.reshape(3, 1))[2, :]
        if np.any(z_cam <= 0.0):
            raise CalibrationFailed("residual")

        K_list = [float(x) for x in K_fit.reshape(9)]
        dist_list = [float(x) for x in dist_fit.reshape(5)]
        R_list = [float(x) for x in R_cam_to_cube.reshape(9)]
        t_list = [float(t_cube[0]), float(t_cube[1]), float(t_cube[2])]
        sorted_ids = sorted(matched_ids)

        payload = {
            "type": "CameraCalibration",
            "schema_version": 1,
            "profile_id": "VLT-CAM-1",
            "camera_id": self.camera_id,
            "session_id": self.session_id,
            "setup_revision": self.setup_revision,
            "K": K_list,
            "distortion": dist_list,
            "R": R_list,
            "t_mm": t_list,
            "reprojection_error_px": rms_px,
            "marker_count": len(sorted_ids),
            "marker_ids": sorted_ids,
        }
        cal_id = compute_calibration_id(payload)

        return CameraCalibration(
            camera_id=self.camera_id,
            session_id=self.session_id,
            setup_revision=self.setup_revision,
            calibration_id=cal_id,
            K=tuple(K_list),
            distortion=tuple(dist_list),
            R=tuple(R_list),
            t_mm=(t_list[0], t_list[1], t_list[2]),
            reprojection_error_px=rms_px,
            marker_count=len(sorted_ids),
            marker_ids=tuple(sorted_ids),
        )

    def calibrate(self, frames: Iterator[np.ndarray], deadline: MonoNs) -> CameraCalibration:
        """Consume frames up to deadline and return a validated CameraCalibration."""
        last_reason = "timeout"
        for image in frames:
            if self._clock.mono() > deadline:
                raise CalibrationFailed("timeout")
            try:
                return self._solve_from_frame(image)
            except CalibrationFailed as exc:
                last_reason = exc.reason
        if self._clock.mono() > deadline:
            raise CalibrationFailed("timeout")
        raise CalibrationFailed(last_reason)
