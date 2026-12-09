"""Automatic start-up camera calibration from ArUco cube markers (Calibrator)."""

from __future__ import annotations

import dataclasses
import math
from typing import Any, Iterator

import cv2
import numpy as np

from common.clock_status import ClockStatus
from common.messages import CameraCalibration
from camera.marker_map import MarkerMap
from common.setup_identity import SetupIdentity
from common.types import MonoNs


class CalibrationFailed(Exception):
    """Raised when start-up marker calibration fails."""

    def __init__(self, reason: str, details: dict[str, Any] | None = None) -> None:
        self.reason = reason  # 'too_few_markers' | 'residual' | 'timeout'
        self.details: dict[str, Any] = dict(details) if details else {}
        super().__init__(reason)


def _aruco_detector() -> cv2.aruco.ArucoDetector:
    dictionary = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_50)
    params = cv2.aruco.DetectorParameters()
    params.cornerRefinementMethod = cv2.aruco.CORNER_REFINE_SUBPIX
    params.cornerRefinementWinSize = 5
    params.cornerRefinementMaxIterations = 30
    params.cornerRefinementMinAccuracy = 0.05
    return cv2.aruco.ArucoDetector(dictionary, params)


def detect_markers_debug(
    image: np.ndarray,
    marker_map: MarkerMap,
    detector: cv2.aruco.ArucoDetector | None = None,
) -> dict[str, Any]:
    """Detect DICT_4X4_50 markers and return full diagnostic info (known, unknown, rejected, luma)."""
    det = detector or _aruco_detector()
    gray = cv2.cvtColor(image, cv2.COLOR_RGB2GRAY) if image.ndim == 3 else image
    corners_list, ids, rejected = det.detectMarkers(gray)
    luma_mean = round(float(gray.mean()), 1)
    luma_p95 = round(float(np.percentile(gray, 95)), 1)

    matched_ids: list[int] = []
    matched_corners: list[np.ndarray] = []
    unknown_ids: list[int] = []
    unknown_corners: list[np.ndarray] = []
    planes: set[str] = set()
    plane_counts: dict[str, int] = {}
    seen: set[int] = set()

    if ids is not None and len(ids) > 0:
        for c, raw_id in zip(corners_list, ids.flatten()):
            mid = int(raw_id)
            pts = np.asarray(c, dtype=np.float64).reshape(4, 2)
            if mid in marker_map.markers:
                if mid not in seen:
                    seen.add(mid)
                    matched_ids.append(mid)
                    matched_corners.append(pts)
                    plane = marker_map.markers[mid].plane
                    planes.add(plane)
                    plane_counts[plane] = plane_counts.get(plane, 0) + 1
            else:
                unknown_ids.append(mid)
                unknown_corners.append(pts)

    rej_polys = [np.asarray(r, dtype=np.float64).reshape(4, 2) for r in (rejected or ())]
    return {
        "matched_ids": matched_ids,
        "matched_corners": matched_corners,
        "unknown_ids": unknown_ids,
        "unknown_corners": unknown_corners,
        "rejected_corners": rej_polys,
        "rejected_count": len(rej_polys),
        "planes": planes,
        "plane_counts": plane_counts,
        "luma_mean": luma_mean,
        "luma_p95": luma_p95,
    }


def detect_known_markers(
    image: np.ndarray,
    marker_map: MarkerMap,
    detector: cv2.aruco.ArucoDetector | None = None,
) -> tuple[list[int], list[np.ndarray], set[str]]:
    """Detect DICT_4X4_50 markers present in marker_map; return (ids, corners, planes)."""
    info = detect_markers_debug(image, marker_map, detector)
    return info["matched_ids"], info["matched_corners"], info["planes"]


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
        self.last_debug: dict[str, Any] = {}

    @staticmethod
    def format_debug(details: dict[str, Any]) -> str:
        """Compact single-line diagnostic summary for dashboard events and logs."""
        if not details:
            return "no_details"
        parts: list[str] = []
        sub = details.get("last_reason")
        if sub:
            parts.append(str(sub))
        matched = details.get("matched_ids", [])
        parts.append(f"ids={matched}")
        unk = details.get("unknown_ids", [])
        if unk:
            parts.append(f"unknown={unk}")
        pc = details.get("plane_counts", {})
        fl, fx, fy = pc.get("floor", 0), pc.get("far_x", 0), pc.get("far_y", 0)
        parts.append(f"planes=fl:{fl}/fx:{fx}/fy:{fy}")
        if details.get("best_rms_px") is not None:
            parts.append(f"rms={details['best_rms_px']:.2f}px>{details.get('max_reprojection_px', 0.5):.2f}px")
        parts.append(f"rej={details.get('rejected_count', 0)}")
        if details.get("luma_mean") is not None:
            parts.append(f"Y={details['luma_mean']:.0f}/{details.get('luma_p95', 0):.0f}")
        if details.get("frames_checked") is not None:
            parts.append(f"n={details['frames_checked']}")
        return " ".join(parts)

    def _plane_counts(self, matched_ids: list[int]) -> dict[str, int]:
        counts: dict[str, int] = {}
        for mid in matched_ids:
            plane = self.marker_map.markers[mid].plane
            counts[plane] = counts.get(plane, 0) + 1
        return counts

    def _solve_from_frame(self, image: np.ndarray) -> CameraCalibration:
        info = detect_markers_debug(image, self.marker_map, self._detector)
        matched_ids = info["matched_ids"]
        matched_corners = info["matched_corners"]
        counts = info["plane_counts"]
        qualified_planes = sum(1 for c in counts.values() if c >= self.min_markers_per_plane)
        diag: dict[str, Any] = {
            "matched_ids": sorted(matched_ids),
            "unknown_ids": sorted(set(info["unknown_ids"])),
            "plane_counts": dict(counts),
            "qualified_planes": qualified_planes,
            "min_planes": self.min_planes,
            "min_markers_per_plane": self.min_markers_per_plane,
            "rejected_count": info["rejected_count"],
            "luma_mean": info["luma_mean"],
            "luma_p95": info["luma_p95"],
            "max_reprojection_px": self.max_reprojection_px,
            "best_rms_px": None,
            "last_reason": "too_few_markers",
        }
        self.last_debug = diag
        if qualified_planes < self.min_planes:
            raise CalibrationFailed("too_few_markers", diag)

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
            diag["last_reason"] = "calibrate_invalid"
            raise CalibrationFailed("residual", diag)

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
            diag["last_reason"] = "pnp_failed"
            raise CalibrationFailed("residual", diag)

        proj, _ = cv2.projectPoints(obj_pts.astype(np.float64), rvec, tvec, K_fit, dist_fit)
        errors = np.linalg.norm(proj.reshape(-1, 2) - img_pts.astype(np.float64), axis=1)
        rms_px = float(np.sqrt(np.mean(errors ** 2)))
        diag["best_rms_px"] = round(rms_px, 3) if math.isfinite(rms_px) else None
        if not math.isfinite(rms_px) or rms_px > self.max_reprojection_px:
            diag["last_reason"] = "residual"
            raise CalibrationFailed("residual", diag)

        R_cv, _ = cv2.Rodrigues(rvec)
        R_cam_to_cube = R_cv.T
        if abs(float(np.linalg.det(R_cam_to_cube)) - 1.0) > 1e-4:
            diag["last_reason"] = "bad_rotation"
            raise CalibrationFailed("residual", diag)
        t_cube = (-R_cam_to_cube @ tvec.reshape(3)).reshape(3)

        # Ensure all observed markers lie in front of the camera
        z_cam = (R_cv @ obj_pts.T + tvec.reshape(3, 1))[2, :]
        if np.any(z_cam <= 0.0):
            diag["last_reason"] = "behind_camera"
            raise CalibrationFailed("residual", diag)

        K_list = [float(x) for x in K_fit.reshape(9)]
        dist_list = [float(x) for x in dist_fit.reshape(5)]
        R_list = [float(x) for x in R_cam_to_cube.reshape(9)]
        t_list = [float(t_cube[0]), float(t_cube[1]), float(t_cube[2])]
        sorted_ids = sorted(matched_ids)
        diag["last_reason"] = "ok"

        cal = CameraCalibration(
            camera_id=self.camera_id,
            session_id=self.session_id,
            setup_revision=self.setup_revision,
            calibration_id="0" * 64,
            K=tuple(K_list),
            distortion=tuple(dist_list),
            R=tuple(R_list),
            t_mm=(t_list[0], t_list[1], t_list[2]),
            reprojection_error_px=rms_px,
            marker_count=len(sorted_ids),
            marker_ids=tuple(sorted_ids),
        )
        return dataclasses.replace(cal, calibration_id=SetupIdentity.calibration_id(cal))

    def try_calibrate_frame(self, image: np.ndarray) -> CameraCalibration:
        """Attempt calibration on a single frame; raises CalibrationFailed with details on failure."""
        return self._solve_from_frame(image)

    def calibrate(self, frames: Iterator[np.ndarray], deadline: MonoNs) -> CameraCalibration:
        """Consume frames up to deadline and return a validated CameraCalibration."""
        last_reason = "timeout"
        best_details: dict[str, Any] = {}
        frames_checked = 0
        for image in frames:
            if self._clock.mono() > deadline:
                best_details["frames_checked"] = frames_checked
                raise CalibrationFailed("timeout", best_details)
            frames_checked += 1
            try:
                return self._solve_from_frame(image)
            except CalibrationFailed as exc:
                last_reason = exc.reason
                d = dict(exc.details)
                d["frames_checked"] = frames_checked
                # Keep the most informative attempt (most matched markers, or lowest RMS error).
                prev_cnt = len(best_details.get("matched_ids", ()))
                cur_cnt = len(d.get("matched_ids", ()))
                prev_rms = best_details.get("best_rms_px")
                cur_rms = d.get("best_rms_px")
                if (
                    not best_details
                    or cur_cnt > prev_cnt
                    or (cur_cnt == prev_cnt and cur_rms is not None and (prev_rms is None or cur_rms < prev_rms))
                    or (cur_cnt == prev_cnt and cur_rms is None and prev_rms is None)
                ):
                    best_details = d
                else:
                    best_details["frames_checked"] = frames_checked
        best_details["frames_checked"] = frames_checked
        if self._clock.mono() > deadline:
            raise CalibrationFailed("timeout", best_details)
        raise CalibrationFailed(last_reason, best_details)
