"""CameraModel's ray and projection in plain Python floats, for the control node's per-slot path.

On the Pi a NumPy or OpenCV call on one 3-vector costs tens to hundreds of microseconds, far more than
the arithmetic (measured 2026-12-15 on the Pi 2B: `CameraModel.ray` 472 µs, `project` 380 µs). This is
the same pinhole + 5-parameter Brown–Conrady model as `common.camera_model.CameraModel` (camera team),
computed the way OpenCV does it:

- `project` = `cv2.projectPoints`;
- `ray` = `cv2.undistortPoints` with its default 5 fixed-point iterations, then the unit direction in
  cube coordinates as `CameraModel.ray`.

The tests compare both with CameraModel over the whole image. For a calibration this copy does not
cover (a K with a skew term) `plain_camera(model)` gives a thin wrapper around the CameraModel itself.
"""

from __future__ import annotations

import math

from common.camera_model import CameraModel
from common.types import Px, Vec3

UNDISTORT_ITERATIONS = 5          # cv2.undistortPoints default: TermCriteria(COUNT, 5, 0.01)


class PlainCamera:
    __slots__ = ("model", "fx", "fy", "cx", "cy", "ifx", "ify", "k1", "k2", "p1", "p2", "k3", "R", "t")

    def __init__(self, model: CameraModel) -> None:
        self.model = model
        K = [float(x) for x in model.K.reshape(9)]
        self.fx, self.fy, self.cx, self.cy = K[0], K[4], K[2], K[5]
        self.ifx, self.ify = 1.0 / self.fx, 1.0 / self.fy
        self.k1, self.k2, self.p1, self.p2, self.k3 = (float(x) for x in model.dist.reshape(5))
        self.R = tuple(float(x) for x in model.R.reshape(9))          # camera → cube, row-major
        self.t = tuple(float(x) for x in model.t_mm.reshape(3))       # camera centre in the cube (mm)

    def ray(self, u: Px, v: Px) -> tuple[Vec3, Vec3]:
        """(origin, unit direction) in cube coordinates of the pixel (u, v), as CameraModel.ray."""
        k1, k2, p1, p2, k3 = self.k1, self.k2, self.p1, self.p2, self.k3
        x0 = x = (u - self.cx) * self.ifx
        y0 = y = (v - self.cy) * self.ify
        for _ in range(UNDISTORT_ITERATIONS):
            r2 = x * x + y * y
            icdist = 1.0 / (1.0 + ((k3 * r2 + k2) * r2 + k1) * r2)
            if icdist < 0.0:                                   # as OpenCV: give up, keep the distorted point
                x, y = x0, y0
                break
            dx = 2.0 * p1 * x * y + p2 * (r2 + 2.0 * x * x)
            dy = p1 * (r2 + 2.0 * y * y) + 2.0 * p2 * x * y
            x = (x0 - dx) * icdist
            y = (y0 - dy) * icdist
        n = math.sqrt(x * x + y * y + 1.0)
        x, y, z = x / n, y / n, 1.0 / n
        R = self.R
        dx = R[0] * x + R[1] * y + R[2] * z
        dy = R[3] * x + R[4] * y + R[5] * z
        dz = R[6] * x + R[7] * y + R[8] * z
        n = math.sqrt(dx * dx + dy * dy + dz * dz)
        return self.t, (dx / n, dy / n, dz / n)

    def project(self, p: Vec3) -> tuple[Px, Px] | None:
        """Cube point (mm) → distorted pixel (u, v); None behind the camera (CameraModel raises)."""
        R, t = self.R, self.t
        ax, ay, az = p[0] - t[0], p[1] - t[1], p[2] - t[2]
        z = R[2] * ax + R[5] * ay + R[8] * az                  # Rᵀ · (p − t)
        if z <= 1e-9:
            return None
        x = (R[0] * ax + R[3] * ay + R[6] * az) / z
        y = (R[1] * ax + R[4] * ay + R[7] * az) / z
        r2 = x * x + y * y
        radial = 1.0 + r2 * (self.k1 + r2 * (self.k2 + r2 * self.k3))
        p1, p2 = self.p1, self.p2
        xd = x * radial + 2.0 * p1 * x * y + p2 * (r2 + 2.0 * x * x)
        yd = y * radial + p1 * (r2 + 2.0 * y * y) + 2.0 * p2 * x * y
        return self.fx * xd + self.cx, self.fy * yd + self.cy


class ModelCamera:
    """The same interface on CameraModel itself (OpenCV), for calibrations PlainCamera does not cover."""

    __slots__ = ("model",)

    def __init__(self, model: CameraModel) -> None:
        self.model = model

    def ray(self, u: Px, v: Px) -> tuple[Vec3, Vec3]:
        r = self.model.ray(u, v)
        return r.origin, r.direction

    def project(self, p: Vec3) -> tuple[Px, Px] | None:
        try:
            return self.model.project(p)
        except ValueError:
            return None


def plain_camera(model: CameraModel) -> PlainCamera | ModelCamera:
    """The plain-float copy of `model`; the model itself (wrapped) when its K has a skew term."""
    return ModelCamera(model) if float(model.K[0, 1]) != 0.0 else PlainCamera(model)


class PlainCameras:
    """The plain copies of a shared {camera_id: CameraModel} dict, rebuilt when a model is replaced
    (a new calibration). The dict itself stays the one source of truth."""

    def __init__(self, models: dict[int, CameraModel]) -> None:
        self.models = models
        self._plain: dict[int, PlainCamera | ModelCamera] = {}

    def get(self, cid: int) -> PlainCamera | ModelCamera | None:
        model = self.models.get(cid)
        if model is None:
            return None
        pc = self._plain.get(cid)
        if pc is None or pc.model is not model:
            pc = self._plain[cid] = plain_camera(model)
        return pc
