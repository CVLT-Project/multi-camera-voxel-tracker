"""Simulated laser spot for the control tests (LaserRig, control team, D-39).

Where the real laser would land: the galvo stand-in's current target is turned into mirror angles
with the galvo node's own model (`command`), and the beam of the physical galvo (`truth`, may differ:
misaim, blocked mirror, offset) goes into the scene. The spot is the first surface the beam hits:
the ball sphere, else the floor or one of the two far walls of the cube, else the room floor
(z = 0 plane, possibly outside the cube). Camera visibility: a spot on the ball is seen only by
cameras on its lit side; occlusion by the ball is otherwise ignored.

The state used is the galvo stand-in's state at the camera's step (≈ 9.5 ms after the exposure),
a simplification well inside one frame period.
"""

from __future__ import annotations

from typing import Any, NamedTuple

import numpy as np

from common.galvo_model import GalvoModel
from common.types import Mm, Ns, Vec3


class Spot(NamedTuple):
    position: Vec3
    normal: Vec3 | None          # outward ball normal when the spot is on the ball


def _sphere(origin: np.ndarray, d: np.ndarray, centre: np.ndarray, r: float) -> float | None:
    oc = origin - centre
    b = float(oc @ d)
    disc = b * b - float(oc @ oc - r * r)
    if disc < 0:
        return None
    t = -b - disc ** 0.5
    return t if t > 0 else None


class LaserRig:
    def __init__(self, galvo_sim: Any, scenario: Any, cube_size: Vec3, ball_radius_mm: Mm,
                 truth: GalvoModel | None = None, command: GalvoModel | None = None) -> None:
        self.galvo = galvo_sim
        self.scenario = scenario
        self.size = np.asarray(cube_size, float)
        self.radius = float(ball_radius_mm)
        self.command = command or GalvoModel.nominal(tuple(cube_size))      # what the galvo node uses
        self.truth = truth or self.command                                  # the physical galvo
        self.enabled = True                                                 # False: spot never seen

    def _aim(self, t: Ns) -> Vec3 | None:
        tgt = self.galvo.current
        if tgt is None or not self.galvo.laser_on:
            return None
        dt = (t - tgt.t_place_ns) / 1e9
        return tuple(p + v * dt + 0.5 * a * dt * dt                         # type: ignore[return-value]
                     for p, v, a in zip(tgt.position, tgt.velocity, tgt.acceleration))

    def beam_spot(self, angles: tuple[float, float], t: Ns) -> Spot | None:
        ray = self.truth.beam(*angles)
        o, d = np.asarray(ray.origin, float), np.asarray(ray.direction, float)
        ball = self.scenario.ball(t)
        if ball is not None:
            tb = _sphere(o, d, np.asarray(ball, float), self.radius)
            if tb is not None:
                p = o + tb * d
                n = (p - np.asarray(ball, float)) / self.radius
                return Spot(tuple(float(c) for c in p), tuple(float(c) for c in n))   # type: ignore[arg-type]
        best = None
        for axis, value in ((2, 0.0), (0, self.size[0]), (1, self.size[1])):   # floor, far x wall, far y wall
            if abs(d[axis]) < 1e-12:
                continue
            tp = (value - o[axis]) / d[axis]
            if tp <= 0:
                continue
            p = o + tp * d
            inside = all(-1e-6 <= p[i] <= self.size[i] + 1e-6 for i in range(3) if i != axis)
            if inside and (best is None or tp < best[0]):
                best = (tp, p)
        if best is None and d[2] < 0:                                            # room floor outside the cube
            tp = -o[2] / d[2]
            best = (tp, o + tp * d)
        if best is None:
            return None
        return Spot(tuple(float(c) for c in best[1]), None)                      # type: ignore[arg-type]

    def spot(self, t: Ns) -> Spot | None:
        if not self.enabled:
            return None
        aim = self._aim(t)
        if aim is None:
            return None
        return self.beam_spot(self.command.angles(aim), t)

    @staticmethod
    def visible(spot: Spot, camera_position: Vec3) -> bool:
        if spot.normal is None:
            return True
        return float(np.dot(spot.normal, np.asarray(camera_position) - np.asarray(spot.position))) > 0.0
