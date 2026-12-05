"""The cube volume in cube coordinates (CubeGeometry).

Cube coordinates (§2): right-handed, mm, origin at the floor corner marked "0", x and y along
the floor edges, z up; the volume is [0, size] on each axis (ADR-VLT-026: 400 × 400 × 400).
"""

from __future__ import annotations

import math

from common.types import Mm, Vec3


class CubeGeometry:
    def __init__(self, size: Vec3) -> None:
        if len(size) != 3 or any(not s > 0 for s in size):
            raise ValueError(f"cube size must be three positive values: {size}")
        self.size: Vec3 = (float(size[0]), float(size[1]), float(size[2]))

    def contains(self, p: Vec3) -> bool:
        return all(0.0 <= c <= s for c, s in zip(p, self.size))

    def clamp(self, p: Vec3) -> Vec3:
        x, y, z = (min(max(c, 0.0), s) for c, s in zip(p, self.size))
        return (x, y, z)

    def outside_distance(self, p: Vec3) -> Mm:
        """Distance from p to the cube; 0 inside."""
        return math.dist(p, self.clamp(p))

    @staticmethod
    def point_line_distance(p: Vec3, origin: Vec3, through: Vec3) -> Mm:
        """Distance from p to the infinite line through `origin` and `through`."""
        d = [t - o for t, o in zip(through, origin)]
        norm = math.hypot(*d)
        if norm == 0.0:
            raise ValueError("origin and through are the same point")
        w = [c - o for c, o in zip(p, origin)]
        cross = (w[1] * d[2] - w[2] * d[1], w[2] * d[0] - w[0] * d[2], w[0] * d[1] - w[1] * d[0])
        return math.hypot(*cross) / norm
