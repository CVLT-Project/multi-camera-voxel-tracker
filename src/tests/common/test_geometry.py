"""CubeGeometry: the cube volume in cube coordinates (F-VLT-6, F-VLT-9, F-VLT-26)."""

import math
import unittest

from common.geometry import CubeGeometry


class CubeGeometryTest(unittest.TestCase):
    def setUp(self) -> None:
        self.cube = CubeGeometry((400.0, 400.0, 400.0))

    def test_contains_clamp_distance(self) -> None:
        cases = [  # point, contains, clamp, outside distance
            ((200, 200, 200), True, (200, 200, 200), 0.0),
            ((0, 400, 0), True, (0, 400, 0), 0.0),                       # on the faces
            ((-10, 200, 200), False, (0, 200, 200), 10.0),
            ((410, 200, 200), False, (400, 200, 200), 10.0),
            ((-3, -4, 200), False, (0, 0, 200), 5.0),                     # edge region
            ((403, 404, -12), False, (400, 400, 0), 13.0),                # corner region, 3-4-12
        ]
        for p, inside, clamped, dist in cases:
            with self.subTest(p):
                self.assertEqual(self.cube.contains(p), inside)
                self.assertEqual(self.cube.clamp(p), clamped)
                self.assertAlmostEqual(self.cube.outside_distance(p), dist)

    def test_point_line_distance(self) -> None:
        d = self.cube.point_line_distance
        self.assertAlmostEqual(d((0, 5, 0), (0, 0, 0), (10, 0, 0)), 5.0)
        self.assertAlmostEqual(d((50, 0, 0), (0, 0, 0), (10, 0, 0)), 0.0)     # on the line, beyond `through`
        self.assertAlmostEqual(d((1, 1, 1), (0, 0, 0), (2, 2, 2)), 0.0)
        self.assertAlmostEqual(d((0, 0, 1), (0, 0, 0), (1, 1, 0)), 1.0)
        self.assertAlmostEqual(d((1, 0, 0), (0, 0, 0), (1, 1, 0)), math.sqrt(0.5))
        with self.assertRaises(ValueError):
            d((1, 2, 3), (5, 5, 5), (5, 5, 5))                                # no line

    def test_size_must_be_positive(self) -> None:
        with self.assertRaises(ValueError):
            CubeGeometry((400.0, 0.0, 400.0))


if __name__ == "__main__":
    unittest.main()
