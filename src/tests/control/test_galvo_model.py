"""GalvoModel (D-38, v8): command round trip, envelope, DLT initialization, fit from scan points."""

from __future__ import annotations

import math
import random
import unittest

import numpy as np

from common.galvo_model import GalvoModel, look_at

CUBE = (400.0, 400.0, 400.0)


def scan_points() -> list[tuple[float, float, float]]:
    """§11.5 grid: u/v ∈ {20, 200, 380} on the floor and the far x / y walls (27 points)."""
    g = (20.0, 200.0, 380.0)
    pts = [(u, v, 0.0) for u in g for v in g]
    pts += [(400.0, u, v) for u in g for v in g]
    pts += [(u, 400.0, v) for u in g for v in g]
    return pts


def true_model(signs: tuple[int, int] = (1, -1)) -> GalvoModel:
    """A 'real' galvo unlike the nominal one: moved, turned, other scale/offset, y axis mirrored."""
    origin = (-1585.0, -1620.0, 2010.0)
    R = look_at(origin, (215.0, 180.0, 190.0))
    s = math.radians(8.9)
    return GalvoModel(origin, R, (signs[0] * s * 1.03, signs[1] * s * 0.97), (0.002, -0.003), 10.0, CUBE)


def measured(truth: GalvoModel, commands, sigma: float = 0.3, seed: int = 3):
    """Spots where the true beam meets the planned surface point's plane, with noise."""
    rng = random.Random(seed)
    out = []
    for cmd, p in commands:
        ray = truth.beam(*cmd)
        o, d = np.asarray(ray.origin), np.asarray(ray.direction)
        axis = 2 if p[2] == 0.0 else (0 if p[0] == 400.0 else 1)
        t = (p[axis] - o[axis]) / d[axis]
        s = o + t * d + np.array([rng.gauss(0, sigma) for _ in range(3)])
        s[axis] = p[axis]
        out.append((cmd, tuple(float(c) for c in s)))
    return out


class GalvoModelTest(unittest.TestCase):
    def test_command_then_beam_passes_through_point(self) -> None:
        for m in (GalvoModel.nominal(CUBE), true_model()):
            for p in scan_points() + [(200.0, 200.0, 200.0)]:
                c = m.command(p)
                self.assertLess(GalvoModel.line_distance(m.beam(*c), p), 1e-6)

    def test_envelope_inside_full_scale_and_clipping(self) -> None:
        m = GalvoModel.nominal(CUBE)
        x0, x1, y0, y1 = m.envelope
        self.assertTrue(all(abs(v) < 0.8 for v in m.envelope), m.envelope)    # inside the config limits
        self.assertTrue(x0 < 0 < x1 and y0 < 0 < y1)
        cx, cy = m.command((5000.0, -3000.0, 200.0))                           # far outside → clipped
        self.assertTrue(x0 <= cx <= x1 and y0 <= cy <= y1)

    def test_initial_without_prior_knowledge(self) -> None:
        truth = true_model()
        pts = measured(truth, [(truth.command(p), p) for p in scan_points()[:6] + scan_points()[9:12]])
        m = GalvoModel.initial(pts, 10.0, CUBE)
        self.assertLess(math.dist(m.origin, truth.origin), 400.0)               # depth weakly observable at 3 m
        self.assertLess(m.rms(pts), 10.0)                                       # good start for the fit

    def test_initial_needs_two_planes(self) -> None:
        truth = true_model()
        floor = measured(truth, [(truth.command(p), p) for p in scan_points()[:9]])
        with self.assertRaises(ValueError):
            GalvoModel.initial(floor[:5], 10.0, CUBE)
        with self.assertRaises(ValueError):
            GalvoModel.initial(floor, 10.0, CUBE)

    def test_fit_from_initial_recovers_the_galvo(self) -> None:
        truth = true_model()
        pts = measured(truth, [(truth.command(p), p) for p in scan_points()])
        model, rms = GalvoModel.fit(pts, GalvoModel.initial(pts, 10.0, CUBE))
        self.assertLess(rms, 1.0)
        for p in scan_points() + [(200.0, 200.0, 200.0), (100.0, 300.0, 50.0)]:
            self.assertLess(GalvoModel.line_distance(truth.beam(*model.command(p)), p), 1.0)

    def test_fit_needs_six_points(self) -> None:
        with self.assertRaises(ValueError):
            GalvoModel.fit([((0.0, 0.0), (0.0, 0.0, 0.0))] * 5, GalvoModel.nominal(CUBE))


if __name__ == "__main__":
    unittest.main()
