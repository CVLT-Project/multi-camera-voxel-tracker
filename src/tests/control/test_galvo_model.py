"""GalvoModel stand-in (D-38): geometry round trip, envelope, DAC codes, fit from a scan."""

from __future__ import annotations

import math
import random
import unittest

import numpy as np

from common.galvo_model import DAC_MAX, FULL_SCALE_RAD, N_PARAMS, P_OX, P_SPACING, P_SX, GalvoModel

CUBE = (400.0, 400.0, 400.0)


def scan_points() -> list[tuple[float, float, float]]:
    """§11.5 scan grid: u/v ∈ {20, 200, 380} on the floor and the far x / y walls (27 points)."""
    g = (20.0, 200.0, 380.0)
    pts = [(u, v, 0.0) for u in g for v in g]
    pts += [(400.0, u, v) for u in g for v in g]
    pts += [(u, 400.0, v) for u in g for v in g]
    return pts


def true_model() -> GalvoModel:
    """A 'real' galvo that differs from the nominal one: moved, turned, other spacing/scale/offset."""
    p = np.zeros(N_PARAMS)
    p[0:3] = (0.004, -0.006, 0.01)
    p[P_SPACING], p[P_SX], p[P_SX + 1] = 13.0, 1.03, 0.97
    p[P_OX], p[P_OX + 1] = 0.002, -0.003
    return GalvoModel((-1585.0, -1620.0, 2010.0), p, CUBE)


class GalvoModelTest(unittest.TestCase):
    def test_angles_then_beam_passes_through_point(self) -> None:
        for m in (GalvoModel.nominal(CUBE), true_model()):
            for p in [(0, 0, 0), (400, 400, 400), (200, 200, 150), (380, 20, 300)]:
                ax, ay = m.angles(p)
                self.assertLess(GalvoModel.line_distance(m.beam(ax, ay), p), 1e-6)

    def test_envelope_inside_dac_range_and_clips(self) -> None:
        m = GalvoModel.nominal(CUBE)
        x0, x1, y0, y1 = m.envelope
        self.assertTrue(all(abs(a) < FULL_SCALE_RAD for a in m.envelope))     # NF-VLT-32 margin, §11.5
        self.assertGreater(max(abs(x0), x1, abs(y0), y1), math.radians(5.0))
        ax, ay = m.angles((5000.0, -3000.0, 200.0))                            # far outside → clipped
        self.assertTrue(x0 <= ax <= x1 and y0 <= ay <= y1)
        self.assertTrue(ax in (x0, x1) or ay in (y0, y1))

    def test_samples(self) -> None:
        m = GalvoModel.nominal(CUBE)
        self.assertEqual(m.samples(0.0, 0.0), (0, 0))
        self.assertEqual(m.samples(FULL_SCALE_RAD, -FULL_SCALE_RAD), (DAC_MAX, -DAC_MAX))
        self.assertEqual(m.samples(1.0, -1.0), (DAC_MAX, -DAC_MAX))             # clipped
        cx, _ = m.samples(FULL_SCALE_RAD / 2, 0.0)
        self.assertAlmostEqual(cx / DAC_MAX, 0.5, places=6)
        with self.assertRaises(ValueError):
            m.samples(float("nan"), 0.0)

    def test_fit_recovers_true_model_from_scan(self) -> None:
        truth, nominal, rng = true_model(), GalvoModel.nominal(CUBE), random.Random(3)
        pts = []
        for p in scan_points():
            ax, ay = nominal.angles(p)                       # the scan commands nominal angles
            r = truth.beam(ax, ay)                           # where the real beam goes
            # spot = intersection with the panel the point lies on, plus 0.5 mm located noise
            axis = 2 if p[2] == 0.0 else (0 if p[0] == 400.0 else 1)
            t = (p[axis] - r.origin[axis]) / r.direction[axis]
            spot = tuple(o + t * d + rng.gauss(0.0, 0.5) for o, d in zip(r.origin, r.direction))
            pts.append(((ax, ay), spot))
        before = math.sqrt(sum(GalvoModel.line_distance(nominal.beam(*a), s) ** 2 for a, s in pts) / len(pts))
        model, rms = GalvoModel.fit(pts, nominal)
        self.assertGreater(before, 10.0)
        self.assertLess(rms, 1.5)                            # ≤ galvo_fit_max_residual_mm (3 mm)
        for p in [(200, 200, 150), (100, 300, 250), (350, 50, 50)]:   # aim with the fitted model
            ax, ay = model.angles(p)
            self.assertLess(GalvoModel.line_distance(truth.beam(ax, ay), p), 2.0)

    def test_fit_needs_points(self) -> None:
        with self.assertRaises(ValueError):
            GalvoModel.fit([((0.0, 0.0), (0.0, 0.0, 0.0))] * 5, GalvoModel.nominal(CUBE))


if __name__ == "__main__":
    unittest.main()
