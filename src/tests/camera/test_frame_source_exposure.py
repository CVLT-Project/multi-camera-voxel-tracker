"""FrameSource exposure lock: clamping the exposure must not darken the image (gain compensates)."""

import unittest

from camera.frame_source import lock_exposure_gain

LIMITS = dict(exposure_min_us=250, exposure_max_us=2000, gain_min=1.0, gain_max=8.0)


class LockExposureGainTest(unittest.TestCase):
    def test_within_limits_is_unchanged(self):
        self.assertEqual(lock_exposure_gain(1500, 2.0, **LIMITS), (1500, 2.0))

    def test_clamped_exposure_moves_into_gain(self):
        # auto exposure wants 8 ms at gain 2: 2 ms at gain 8 gives the same brightness
        exp, gain = lock_exposure_gain(8000, 2.0, **LIMITS)
        self.assertEqual(exp, 2000)
        self.assertAlmostEqual(gain, 8.0)

    def test_gain_stops_at_its_limit(self):
        # the dark lab scene: 12.45 ms at gain 5.12 would need gain 31.9
        self.assertEqual(lock_exposure_gain(12452, 5.12, **LIMITS), (2000, 8.0))

    def test_short_exposure_raised_to_minimum_lowers_gain(self):
        exp, gain = lock_exposure_gain(100, 4.0, **LIMITS)
        self.assertEqual(exp, 250)
        self.assertAlmostEqual(gain, 1.6)

    def test_gain_never_below_minimum(self):
        self.assertEqual(lock_exposure_gain(100, 1.0, **LIMITS), (250, 1.0))


if __name__ == "__main__":
    unittest.main()
