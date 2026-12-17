"""Tests for Detector: ball/spot detection, spot-on-ball, second blob rejection, and rolling-shutter rectification."""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parents[2]
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from camera.detector import Detector  # noqa: E402
from camera.sim_camera import ImageFaults, SimFrameSource  # noqa: E402
from common.camera_model import CameraModel  # noqa: E402
from camera.marker_map import MarkerMap  # noqa: E402
from common.sim_clock import SimClock  # noqa: E402
from sim.scenario import Scenario  # noqa: E402


class DetectorTests(unittest.TestCase):
    def setUp(self) -> None:
        cfg_dir = SRC_DIR / "config"
        self.profile = json.loads((cfg_dir / "camera_profile.json").read_text(encoding="utf-8"))
        self.marker_map = MarkerMap.load(cfg_dir / "marker_map_400mm.json")

    def _marker_regions(self, model: CameraModel) -> list:
        import numpy as np

        margin_frac = self.marker_map.white_margin_mm / self.marker_map.coded_square_mm
        polys = []
        for mdef in self.marker_map.markers.values():
            pts = model.project_many(np.asarray(mdef.corners_mm, dtype=np.float64))
            center = pts.mean(axis=0, keepdims=True)
            polys.append(np.round(center + (pts - center) * (1.0 + 2.2 * margin_frac)).astype(np.int32))
        return polys

    def test_ball_spot_and_faults(self) -> None:
        clock = SimClock()
        scenario = Scenario.swing(release_mm=120.0, duration_s=2.0, seed=3, t0_ns=clock.now(), spot_offset_mm=(0.0, 0.0, 0.0))
        sim = SimFrameSource(scenario, 0, self.profile, clock, marker_map=self.marker_map, render_markers=False, rolling_shutter=False)
        sim.start()
        det = Detector(self.profile)
        model = CameraModel(scenario.calibrations[0])

        # Ball + spot on ball
        fr = sim.next_frame()
        assert fr is not None
        res = det.detect(fr, sim.row_time_ns)
        b_true = model.project(scenario.ball(fr.t_exposure_ns))  # type: ignore[arg-type]
        self.assertIsNotNone(res.ball)
        self.assertIsNotNone(res.spot)
        assert res.ball is not None and res.spot is not None
        self.assertLess(abs(res.ball[0] - b_true[0]), 3.0)
        self.assertLess(abs(res.ball[1] - b_true[1]), 3.0)
        self.assertLess(abs(res.spot[0] - b_true[0]), 3.0)
        self.assertLess(abs(res.spot[1] - b_true[1]), 3.0)

        # No ball / spot only
        sim.faults = ImageFaults(spot_only=True)
        fr2 = sim.next_frame()
        assert fr2 is not None
        res2 = det.detect(fr2, sim.row_time_ns)
        self.assertIsNone(res2.ball)
        self.assertIsNone(res2.t_ball_sample_ns)
        self.assertIsNotNone(res2.spot)

        # Second elongated blob + laser off
        sim.faults = ImageFaults(second_blob=True, laser_off=True)
        fr3 = sim.next_frame()
        assert fr3 is not None
        res3 = det.detect(fr3, sim.row_time_ns)
        self.assertIsNotNone(res3.ball)
        self.assertIsNone(res3.spot)
        self.assertIsNone(res3.t_spot_sample_ns)

    def test_marker_regions_block_false_white_ball(self) -> None:
        clock = SimClock()
        scenario = Scenario.swing(duration_s=1.0, t0_ns=clock.now())
        sim = SimFrameSource(
            scenario,
            0,
            self.profile,
            clock,
            marker_map=self.marker_map,
            render_markers=True,
            faults=ImageFaults(no_ball=True, laser_off=True),
        )
        sim.start()
        det = Detector(self.profile)
        model = CameraModel(scenario.calibrations[0])
        fr = sim.next_frame()
        assert fr is not None
        det.set_marker_regions(self._marker_regions(model), fr.image)

        for _ in range(3):
            fr = sim.next_frame()
            assert fr is not None
            res = det.detect(fr, sim.row_time_ns)
            self.assertIsNone(res.ball)
            self.assertIsNone(res.spot)

    def test_markers_are_no_ball_without_calibration(self) -> None:
        """Before calibration there are no marker regions: the white marker frames (hollow, square)
        must still not be taken for the ball, also in room light."""
        import numpy as np

        clock = SimClock()
        scenario = Scenario.swing(duration_s=1.0, t0_ns=clock.now())
        for scale in (1.0, 0.35):                          # bright, and dimmed to room light
            sim = SimFrameSource(scenario, 0, self.profile, clock, marker_map=self.marker_map,
                                 render_markers=True, faults=ImageFaults(no_ball=True, laser_off=True))
            sim.start()
            det = Detector(self.profile)
            for i in range(5):
                fr = sim.next_frame()
                assert fr is not None
                img = np.clip(fr.image.astype(np.float32) * scale, 0, 255).astype(np.uint8)
                res = det.detect(fr._replace(image=img), sim.row_time_ns)
                self.assertIsNone(res.ball, f"scale {scale}, frame {i}: {res.ball}")

    def test_ball_in_front_of_marker_keeps_full_disc(self) -> None:
        """ADR-VLT-028: the ball stays round while it swings in front of a marker's white margin."""
        clock = SimClock()
        # Camera 0 sees the ball swing from the middle-left marker past the middle-right one.
        scenario = Scenario.swing(release_mm=130.0, duration_s=2.0, seed=1, t0_ns=clock.now())
        sim = SimFrameSource(scenario, 0, self.profile, clock, marker_map=self.marker_map, render_markers=True)
        sim.start()
        det = Detector(self.profile)
        model = CameraModel(scenario.calibrations[0])
        # Reference taken after calibration, with the ball in view (as in CameraNode).
        fr = sim.next_frame()
        assert fr is not None
        det.set_marker_regions(self._marker_regions(model), fr.image)

        radii, xs = [], []
        for i in range(100):
            fr = sim.next_frame()
            assert fr is not None
            res = det.detect(fr, sim.row_time_ns)
            if i < 30:
                # Start-up: the ball stands inside the left marker region in the reference frame
                # and is found only once it has moved out of it (ADR-VLT-028, consequences).
                continue
            self.assertIsNotNone(res.ball, f"ball lost in frame {i}")
            assert res.ball is not None
            b_true = model.project(scenario.ball(fr.t_exposure_ns))  # type: ignore[arg-type]
            self.assertLess(abs(res.ball[0] - b_true[0]), 3.0, f"frame {i}")
            self.assertLess(abs(res.ball[1] - b_true[1]), 3.0, f"frame {i}")
            radii.append(res.ball[2])
            xs.append(res.ball[0])
        # The ball crossed the middle-right marker (u = 330 ... 410 px) with a constant radius.
        self.assertLess(min(xs), 330.0)
        self.assertGreater(max(xs), 405.0)
        self.assertLess(max(radii) - min(radii), 2.0)

    def test_rolling_shutter_rectification_at_high_speed(self) -> None:
        clock = SimClock()
        # Move rapidly along z (1000 mm/s vertical -> strong vertical rolling-shutter row motion)
        scenario = Scenario.swing(
            duration_s=1.0,
            t0_ns=clock.now(),
            linear_velocity_mm_s=(0.0, 0.0, 1000.0),
            laser_active=False,
        )
        # Use 100 us row time here to make rolling-shutter skew very pronounced (~20 ms across rows)
        prof = json.loads(json.dumps(self.profile))
        prof["capture"]["row_time_ns"] = 80_000
        sim = SimFrameSource(scenario, 0, prof, clock, render_markers=False, rolling_shutter=True, frame_rate_hz=100.0)
        sim.start()
        det = Detector(prof)
        model = CameraModel(scenario.calibrations[0])

        # Warm up 2 frames so velocity estimation is active
        for _ in range(3):
            fr = sim.next_frame()
            assert fr is not None
            res = det.detect(fr, sim.row_time_ns)

        assert res.ball is not None and res.t_ball_sample_ns is not None
        b_true_mid = model.project(scenario.ball(fr.t_exposure_ns))  # type: ignore[arg-type]
        err_px = ((res.ball[0] - b_true_mid[0]) ** 2 + (res.ball[1] - b_true_mid[1]) ** 2) ** 0.5
        self.assertLess(err_px, 0.8)

    def test_spot_found_despite_oversized_red_distractor(self) -> None:
        """Fallback spot scan finds the compact laser spot even when a larger red region has higher peak."""
        import cv2
        import numpy as np
        from camera.frame_source import Frame

        det = Detector(self.profile)
        img = np.full((480, 640, 3), 80, dtype=np.uint8)
        # Large red distractor (50x50 = 2500 px > 225 px max spot area) with peak red excess
        cv2.rectangle(img, (40, 40), (90, 90), (255, 0, 0), -1)
        # Real compact laser spot elsewhere (radius 3 -> ~29 px)
        cv2.circle(img, (420, 260), 3, (230, 60, 60), -1)

        fr = Frame(seq=0, image=img, t_exposure_ns=1_000_000_000, t_readout_ns=1_010_000_000, exposure_us=1000, analogue_gain=1.0)
        res = det.detect(fr, lambda _v: 0)
        self.assertIsNotNone(res.spot)
        assert res.spot is not None
        self.assertLess(abs(res.spot[0] - 420.0), 1.5)
        self.assertLess(abs(res.spot[1] - 260.0), 1.5)

    def _dim_scene(self, rng, ball: tuple[float, float, float] | None, peak: float = 100.0, bg: float = 45.0):
        """Room light as measured on the rig (debug-open-problems.md #5): the ball peaks at about
        100 luma with a darker rim (Lambert shading), grey background, sensor noise at gain 8."""
        import numpy as np

        yy, xx = np.mgrid[0:480, 0:640].astype(np.float32)
        img = np.full((480, 640), bg, np.float32) + 0.02 * (xx - 320)       # uneven room light
        if ball is not None:
            u, v, r = ball
            d2 = ((xx - u) ** 2 + (yy - v) ** 2) / (r * r)
            inside = d2 < 1.0
            img[inside] = bg + (peak - bg) * (0.35 + 0.65 * np.sqrt(1.0 - d2[inside]))
        img += rng.normal(0.0, 4.0, img.shape)
        g = np.clip(img, 0, 255).astype(np.uint8)
        return np.dstack([g, g, g])

    def test_dim_ball_in_room_light(self) -> None:
        """The ball at 76-103 luma (below the old fixed threshold of 150) is found with its full radius."""
        import numpy as np
        from camera.frame_source import Frame

        rng = np.random.default_rng(5)
        det = Detector(self.profile)
        found, errs, radii = 0, [], []
        for i in range(60):
            u, v, r = 200.0 + 4.0 * i, 180.0 + 1.5 * i, 12.5
            img = self._dim_scene(rng, (u, v, r), peak=float(rng.uniform(76, 103)))
            fr = Frame(seq=i, image=img, t_exposure_ns=1_000_000_000 + i * 100_000_000,
                       t_readout_ns=1_010_000_000 + i * 100_000_000, exposure_us=2000, analogue_gain=8.0)
            res = det.detect(fr, lambda _v: 0)
            if res.ball is not None:
                found += 1
                errs.append(max(abs(res.ball[0] - u), abs(res.ball[1] - v)))
                radii.append(res.ball[2])
        self.assertGreaterEqual(found, 58)
        self.assertLess(max(errs), 1.0)
        self.assertLess(abs(float(np.median(radii)) - 12.5), 1.5)

    def test_dim_ball_with_saturated_spot_on_it(self) -> None:
        """A laser spot that saturates the sensor must not raise the ball's cut level above the ball."""
        import numpy as np
        from camera.frame_source import Frame

        rng = np.random.default_rng(7)
        det = Detector(self.profile)
        img = self._dim_scene(rng, (300.0, 250.0, 12.5), peak=90.0)
        img[247:252, 302:307] = (255, 255, 255)                  # saturated core
        img[246:253, 301:308][img[246:253, 301:308, 1] < 250] = (255, 60, 60)
        fr = Frame(seq=0, image=img, t_exposure_ns=1_000_000_000, t_readout_ns=1_010_000_000,
                   exposure_us=2000, analogue_gain=8.0)
        res = det.detect(fr, lambda _v: 0)
        self.assertIsNotNone(res.ball)
        assert res.ball is not None
        self.assertLess(abs(res.ball[0] - 300.0), 1.5)
        self.assertLess(abs(res.ball[2] - 12.5), 1.5)

    def test_noisy_scene_checks_few_candidates(self) -> None:
        """Rig run: the dark image at gain 8 gave ~37 candidate regions per frame (90 ms on the Pi).
        At most ball_max_candidates are checked, the one at the last ball position first."""
        import numpy as np
        from camera.frame_source import Frame

        rng = np.random.default_rng(8)
        det = Detector(self.profile)
        calls = [0]
        orig = det._detect_ball_in_roi
        def counted(*a, **k):
            calls[0] += 1
            return orig(*a, **k)
        det._detect_ball_in_roi = counted  # type: ignore[method-assign]
        found = 0
        det._prev_ball = None
        for i in range(20):
            det._prev_ball = None                                  # every frame a new search
            img = self._dim_scene(rng, (320.0, 240.0, 12.5), peak=90.0).astype(np.float32)
            for _ in range(40):                    # bright solid squares, larger than the ball
                y, x = int(rng.integers(5, 440)), int(rng.integers(5, 600))
                if abs(x - 310) < 45 and abs(y - 230) < 45:
                    continue
                side = int(rng.integers(26, 36))
                img[y:y + side, x:x + side] += 45.0
            fr = Frame(seq=i, image=np.clip(img, 0, 255).astype(np.uint8), t_exposure_ns=1_000_000_000 + i * 12_500_000,
                       t_readout_ns=1_010_000_000 + i * 12_500_000, exposure_us=2000, analogue_gain=8.0)
            res = det.detect(fr, lambda _v: 0)
            if res.ball is not None and abs(res.ball[0] - 320.0) < 1.5 and abs(res.ball[1] - 240.0) < 1.5:
                found += 1
        self.assertLessEqual(calls[0], 3 * 20)
        self.assertGreaterEqual(found, 19)

    def _blue_scene(self, rng, ball: tuple[float, float, float] | None):
        """Rig, 2026-12-17: blue-painted ball (centre RGB ~1/45/83) on the bluish-grey board (~21/23/29),
        as bright as the board, with white marker frames, warm-lit wood and colour noise at gain 8."""
        import numpy as np

        yy, xx = np.mgrid[0:480, 0:640].astype(np.float32)
        img = np.empty((480, 640, 3), np.float32)
        img[...] = (21.0, 23.0, 29.0)
        img[60:140, 220:300] = (60.0, 62.0, 64.0)                      # white marker frame
        img[75:125, 235:285] = (8.0, 8.0, 9.0)                         # its black code
        img[200:330, 40:120] = (90.0, 50.0, 20.0)                      # warm-lit wood
        if ball is not None:
            u, v, r = ball
            d2 = ((xx - u) ** 2 + (yy - v) ** 2) / (r * r)
            inside = d2 < 1.0
            shade = 0.45 + 0.55 * np.sqrt(1.0 - d2[inside])
            img[inside] = np.stack([2.0 * shade, 45.0 * shade, 83.0 * shade], axis=1)
        img += rng.normal(0.0, 6.0, img.shape)
        return np.clip(img, 0, 255).astype(np.uint8)

    def test_blue_ball_found_by_colour(self) -> None:
        """Test branch (debug_ball_colour = "blue"): found by blue excess, not by brightness."""
        import numpy as np
        from camera.frame_source import Frame

        rng = np.random.default_rng(11)
        blue, white = Detector(self.profile, ball_colour="blue"), Detector(self.profile)
        found, white_found, errs = 0, 0, []
        for i in range(30):
            u, v = 330.0 + 2.0 * i, 200.0 + 1.0 * i
            img = self._blue_scene(rng, (u, v, 14.0))
            fr = Frame(seq=i, image=img, t_exposure_ns=1_000_000_000 + i * 12_500_000,
                       t_readout_ns=1_010_000_000 + i * 12_500_000, exposure_us=2000, analogue_gain=8.0)
            res = blue.detect(fr, lambda _v: 0)
            if res.ball is not None:
                found += 1
                errs.append(max(abs(res.ball[0] - u), abs(res.ball[1] - v)))
            if white.detect(fr, lambda _v: 0).ball is not None:
                white_found += 1
        self.assertGreaterEqual(found, 28)
        self.assertLess(max(errs), 1.5)
        self.assertEqual(white_found, 0)                # as bright as the board: no luma detection

    def test_blue_mode_ignores_white_frames_and_warm_wood(self) -> None:
        import numpy as np
        from camera.frame_source import Frame

        rng = np.random.default_rng(12)
        det = Detector(self.profile, ball_colour="blue")
        for i in range(30):
            fr = Frame(seq=i, image=self._blue_scene(rng, None), t_exposure_ns=1_000_000_000 + i * 12_500_000,
                       t_readout_ns=1_010_000_000 + i * 12_500_000, exposure_us=2000, analogue_gain=8.0)
            self.assertIsNone(det.detect(fr, lambda _v: 0).ball, f"frame {i}")
        with self.assertRaises(ValueError):
            Detector(self.profile, ball_colour="green")

    def test_dim_scene_without_ball_finds_nothing(self) -> None:
        import numpy as np
        from camera.frame_source import Frame

        rng = np.random.default_rng(6)
        det = Detector(self.profile)
        for i in range(30):
            fr = Frame(seq=i, image=self._dim_scene(rng, None), t_exposure_ns=1_000_000_000 + i * 12_500_000,
                       t_readout_ns=1_010_000_000 + i * 12_500_000, exposure_us=2000, analogue_gain=8.0)
            self.assertIsNone(det.detect(fr, lambda _v: 0).ball, f"frame {i}")

    def test_small_spot_on_ball_detected_at_full_resolution(self) -> None:
        """A sub-3px laser spot sitting on the white ball is still recovered via full-res ball ROI."""
        import cv2
        import numpy as np
        from camera.frame_source import Frame

        det = Detector(self.profile)
        img = np.full((480, 640, 3), 80, dtype=np.uint8)
        cv2.circle(img, (320, 240), 16, (220, 220, 220), -1)
        # 2x2 pixel spot at odd coordinates so a 3x coarse grid could step over it
        img[239:241, 321:323] = (255, 30, 30)

        fr = Frame(seq=0, image=img, t_exposure_ns=1_000_000_000, t_readout_ns=1_010_000_000, exposure_us=1000, analogue_gain=1.0)
        res = det.detect(fr, lambda _v: 0)
        self.assertIsNotNone(res.ball)
        self.assertIsNotNone(res.spot)
        assert res.ball is not None and res.spot is not None
        self.assertLess(abs(res.ball[0] - 320.0), 1.5)
        self.assertLess(abs(res.ball[1] - 240.0), 1.5)
        self.assertLess(abs(res.spot[0] - 321.5), 1.5)
        self.assertLess(abs(res.spot[1] - 239.5), 1.5)


if __name__ == "__main__":
    unittest.main()
