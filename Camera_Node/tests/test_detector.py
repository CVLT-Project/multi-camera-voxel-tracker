"""Tests for Detector: ball/spot detection, spot-on-ball, second blob rejection, and rolling-shutter rectification."""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parents[1]
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from camera.detector import Detector  # noqa: E402
from camera.sim_camera import ImageFaults, SimFrameSource  # noqa: E402
from common.camera_model import CameraModel  # noqa: E402
from common.setup_identity import MarkerMap  # noqa: E402
from common.sim_clock import SimClock  # noqa: E402
from sim.scenario import Scenario  # noqa: E402


class DetectorTests(unittest.TestCase):
    def setUp(self) -> None:
        cfg_dir = SRC_DIR / "config"
        self.profile = json.loads((cfg_dir / "camera_profile.json").read_text(encoding="utf-8"))
        self.marker_map = MarkerMap.load(cfg_dir / "marker_map_400mm.json")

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

    def test_static_marker_mask_blocks_false_white_ball(self) -> None:
        import numpy as np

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
        margin_frac = self.marker_map.white_margin_mm / self.marker_map.coded_square_mm
        polys = []
        for mdef in self.marker_map.markers.values():
            pts = model.project_many(np.asarray(mdef.corners_mm, dtype=np.float64))
            center = pts.mean(axis=0, keepdims=True)
            polys.append(np.round(center + (pts - center) * (1.0 + 2.2 * margin_frac)).astype(np.int32))
        det.set_static_mask(polys)

        fr = sim.next_frame()
        assert fr is not None
        res = det.detect(fr, sim.row_time_ns)
        self.assertIsNone(res.ball)
        self.assertIsNone(res.spot)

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


if __name__ == "__main__":
    unittest.main()
