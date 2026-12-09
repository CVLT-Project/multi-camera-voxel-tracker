"""RunScorer: rest, release, end, score, abort (F-VLT-7, ADR-VLT-006)."""

from __future__ import annotations

import math
import unittest

from control.predictor import Kinematic
from control.run_scorer import RunScorer
from tests.control.helpers import MS, T0, control_config

REST = (200.0, 200.0, 150.0)
W = 2 * math.pi / 2.0            # 2 s swing period
SLOT = 10 * MS


def swing(t_s: float, amp: float = 130.0, lam: float = 0.25):
    """Released at t = 0 from amp along x; held still before."""
    if t_s < 0:
        return Kinematic((REST[0] + amp, REST[1], REST[2]), (0.0, 0.0, 0.0), (0.0, 0.0, 0.0), 0)
    e = math.exp(-lam * t_s)
    x = amp * e * math.cos(W * t_s)
    vx = amp * e * (-lam * math.cos(W * t_s) - W * math.sin(W * t_s))
    return Kinematic((REST[0] + x, REST[1], REST[2]), (vx, 0.0, 0.0), (0.0, 0.0, 0.0), 0)


class RunScorerTest(unittest.TestCase):
    def setUp(self) -> None:
        self.cfg = control_config()

    def drive(self, rs, kin_of, t_from_s, t_to_s, hit=lambda k, i: True, laser=True, safe_at=None):
        out = []
        for i in range(int(round((t_to_s - t_from_s) * 100))):
            ts = t_from_s + i * 0.01
            k = kin_of(ts)
            res = rs.update(T0 + int(round(ts * 1e9)), k, hit(k, i), laser,
                            safe_at is not None and ts >= safe_at)
            if rs.started:
                out.append(("start", ts))
            if res is not None:
                out.append(("end", ts, res))
        return out

    def test_release_start_end_and_score(self) -> None:
        rs = RunScorer(self.cfg)
        ev = self.drive(rs, swing, -2.0, 12.0)
        starts = [e for e in ev if e[0] == "start"]
        ends = [e for e in ev if e[0] == "end"]
        self.assertEqual(len(starts), 1)
        self.assertLess(starts[0][1], 0.2)                       # release detected at once (≤ one period)
        self.assertGreaterEqual(starts[0][1], 0.0)
        true_end = math.log(130.0 / 50.0) / 0.25                  # amplitude envelope crosses 50 mm
        self.assertEqual(len(ends), 1)
        self.assertLess(abs(ends[0][1] - true_end), 2.0)          # within one swing period
        res = ends[0][2]
        self.assertEqual(res.outcome, "completed")
        self.assertAlmostEqual(res.hit_rate, 1.0)
        self.assertAlmostEqual(res.duration_s, res.hit_s, places=6)

    def test_half_hits_and_gaps(self) -> None:
        rs = RunScorer(self.cfg)
        gap = lambda ts: None if 2.0 <= ts < 2.3 else swing(ts)               # noqa: E731
        ev = self.drive(rs, gap, -2.0, 12.0, hit=lambda k, i: i % 2 == 0)
        res = [e for e in ev if e[0] == "end"][0][2]
        self.assertAlmostEqual(res.gap_s, 0.3, places=6)
        self.assertAlmostEqual(res.hit_rate, (res.duration_s / 2 - 0.15) / res.duration_s, delta=0.01)

    def test_laser_off_is_a_miss(self) -> None:
        rs = RunScorer(self.cfg)
        ev = self.drive(rs, swing, -2.0, 12.0, laser=False)
        self.assertEqual([e for e in ev if e[0] == "end"][0][2].hit_rate, 0.0)

    def test_carrying_outward_does_not_start(self) -> None:
        rs = RunScorer(self.cfg)

        def carry(ts):                                           # held near rest, carried out at 300 mm/s, held
            x = min(max(ts, 0.0) * 300.0, 130.0)
            v = 300.0 if 0.0 <= ts < 130.0 / 300.0 else 0.0
            return Kinematic((REST[0] + x, REST[1], REST[2]), (v, 0.0, 0.0), (0.0, 0.0, 0.0), 0)
        self.assertEqual([e for e in self.drive(rs, carry, -1.0, 2.0) if e[0] == "start"], [])

        def further(ts):                                         # after a hold, moved further out fast
            x = 130.0 + max(ts, 0.0) * 300.0
            return Kinematic((REST[0] + x, REST[1], REST[2]), (300.0 if ts >= 0 else 0.0, 0.0, 0.0), (0.0,) * 3, 0)
        self.assertEqual([e for e in self.drive(RunScorer(self.cfg), further, -1.0, 0.2) if e[0] == "start"], [])

    def test_no_hold_no_start(self) -> None:
        rs = RunScorer(self.cfg)
        ev = self.drive(rs, lambda ts: swing(ts + 5.0), 0.0, 3.0)   # already swinging: never held
        self.assertEqual([e for e in ev if e[0] == "start"], [])

    def test_safe_aborts(self) -> None:
        rs = RunScorer(self.cfg)
        ev = self.drive(rs, swing, -2.0, 5.0, safe_at=3.0)
        res = [e for e in ev if e[0] == "end"][0][2]
        self.assertEqual(res.outcome, "aborted")
        self.assertAlmostEqual(res.duration_s, 3.0, delta=0.15)

    def test_rest_follows_still_ball(self) -> None:
        rs = RunScorer(self.cfg)
        near = (REST[0] + 20.0, REST[1] - 10.0, REST[2])
        self.drive(rs, lambda ts: Kinematic(near, (0.0, 0.0, 0.0), (0.0,) * 3, 0), 0.0, 3.1)
        self.assertEqual(rs.rest, near)
        rs2 = RunScorer(self.cfg)
        far = (REST[0] + 40.0, REST[1], REST[2])
        self.drive(rs2, lambda ts: Kinematic(far, (0.0, 0.0, 0.0), (0.0,) * 3, 0), 0.0, 3.1)
        self.assertEqual(rs2.rest, REST)


if __name__ == "__main__":
    unittest.main()
