"""Pinhole + 5-parameter Brown-Conrady camera model (owned by camera team)."""

from __future__ import annotations

import math
from typing import NamedTuple

import cv2
import numpy as np

from common.messages import CameraCalibration
from common.types import Mm, Px, Vec3


class Ray(NamedTuple):
    origin: Vec3
    direction: Vec3  # unit direction in cube coordinates


class CameraModel:
    """Projection, back-projection rays, and ray-sphere intersection in cube coordinates."""

    def __init__(self, cal: CameraCalibration) -> None:
        self.calibration = cal
        self.K = np.asarray(cal.K, dtype=np.float64).reshape(3, 3)
        self.dist = np.asarray(cal.distortion, dtype=np.float64).reshape(5)
        self.R = np.asarray(cal.R, dtype=np.float64).reshape(3, 3)
        self.t_mm = np.asarray(cal.t_mm, dtype=np.float64).reshape(3)
        self._R_cv = self.R.T
        self._rvec_cv, _ = cv2.Rodrigues(self._R_cv)
        self._tvec_cv = -self._R_cv @ self.t_mm

    def project(self, p: Vec3) -> tuple[Px, Px]:
        """Project a 3D cube point (mm) into distorted 2D image pixels (u, v)."""
        pt = np.asarray(p, dtype=np.float64).reshape(1, 1, 3)
        p_cam = self._R_cv @ np.asarray(p, dtype=np.float64) + self._tvec_cv
        if p_cam[2] <= 1e-9:
            raise ValueError(f"Point {p} is behind camera {self.calibration.camera_id}")
        img_pts, _ = cv2.projectPoints(pt, self._rvec_cv, self._tvec_cv, self.K, self.dist)
        u, v = img_pts.reshape(2)
        return float(u), float(v)

    def project_many(self, pts_mm: np.ndarray) -> np.ndarray:
        """Vectorized projection of (N, 3) cube coordinates into (N, 2) pixels."""
        arr = np.asarray(pts_mm, dtype=np.float64).reshape(-1, 1, 3)
        img_pts, _ = cv2.projectPoints(arr, self._rvec_cv, self._tvec_cv, self.K, self.dist)
        return img_pts.reshape(-1, 2)

    def ray(self, u: Px, v: Px) -> Ray:
        """Undistort image pixel (u, v) and return unit ray in cube coordinates."""
        uv = np.array([[[float(u), float(v)]]], dtype=np.float64)
        undist = cv2.undistortPoints(uv, self.K, self.dist).reshape(2)
        d_cam = np.array([undist[0], undist[1], 1.0], dtype=np.float64)
        d_cam /= np.linalg.norm(d_cam)
        d_cube = self.R @ d_cam
        d_cube /= np.linalg.norm(d_cube)
        return Ray(
            origin=(float(self.t_mm[0]), float(self.t_mm[1]), float(self.t_mm[2])),
            direction=(float(d_cube[0]), float(d_cube[1]), float(d_cube[2])),
        )

    @staticmethod
    def near_sphere_hit(ray: Ray, centre: Vec3, radius: Mm) -> Vec3 | None:
        """Return nearest intersection of ray with sphere, or None if no forward hit."""
        ox, oy, oz = ray.origin
        dx, dy, dz = ray.direction
        cx, cy, cz = centre
        ocx, ocy, ocz = ox - cx, oy - cy, oz - cz
        b = ocx * dx + ocy * dy + ocz * dz
        c = ocx * ocx + ocy * ocy + ocz * ocz - radius * radius
        disc = b * b - c
        if disc < 0.0:
            return None
        sqrt_disc = math.sqrt(disc)
        t = -b - sqrt_disc
        if t < 0.0:
            t = -b + sqrt_disc
            if t < 0.0:
                return None
        return (ox + t * dx, oy + t * dy, oz + t * dz)
