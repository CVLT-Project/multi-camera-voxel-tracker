"""Config: installation configuration, ranges and cross-field rules (F-VLT-24, F-VLT-33, NF-VLT-10)."""

import tomllib
import unittest
from pathlib import Path

from common.config import NODES, Config, ConfigError

VALID = Path(__file__).parent / "data" / "config_valid.toml"


def raw() -> dict:
    return tomllib.loads(VALID.read_text())


class ConfigTest(unittest.TestCase):
    def assertConfigError(self, data: dict, node: str, key: str) -> ConfigError:
        with self.assertRaises(ConfigError) as cm:
            Config.parse(data, node)
        self.assertEqual(cm.exception.key, key, cm.exception)
        return cm.exception

    def test_load_valid(self) -> None:
        for node in NODES:
            with self.subTest(node):
                c = Config.load(VALID, node)
                self.assertEqual(c.node, node)
                self.assertEqual(c.profile, "demo")
                self.assertEqual(c.dry_run, "none")
                self.assertFalse(c.record_session)
                self.assertEqual(c.get("cube_size_mm"), (400.0, 400.0, 400.0))
                self.assertEqual(c.get("fusion_period_ms"), 10.0)          # default from §11.2
                self.assertEqual(c.get("laser_timeout_ms"), 100)           # default from §10
                self.assertEqual(c.get("monitor_host"), ("127.0.0.1", 5005))
                self.assertEqual(c.get("calibration_timeout_s"), 10.0)     # v4 defaults (OQ-19)
                self.assertEqual(c.get("calibration_max_reprojection_px"), 0.5)
                self.assertEqual(c.get("calibration_announce_period_ms"), 500)
        self.assertEqual(Config.load(VALID, "galvo").get("kill_switch_gpio"), 17)
        self.assertEqual(Config.load(VALID, "camera0").get("trace_pin"), 22)
        self.assertIsNone(Config.load(VALID, "camera1").get("trace_pin"))

    def test_file_errors(self) -> None:
        with self.assertRaises(ConfigError):
            Config.load(Path("/nonexistent.toml"), "control")
        with self.assertRaises(ConfigError):
            Config.parse(raw(), "laptop")
        with self.assertRaises(KeyError):
            Config.load(VALID, "control").get("no_such_key")

    def test_range_and_type_errors(self) -> None:
        cases = {
            "laser_timeout_ms": [19, 501, 100.0, "100", True],
            "clock_sync_limit_ms": [0.04, 0.6],
            "galvo_scan_max_attempts": [0, 6],
            "safety_fault_latch_count": [1, 11],
            "safety_fault_latch_window_s": [9.9, 601],
            "auto_rearm_holdoff_ms": [499, 10001],
            "galvo_watchdog_s": [0.9, 15.1],
            "ball_radius_mm": [9.9, 50.1],
            "release_speed_mm_s": [19, 501],
            "monitor_image_rate_hz": [-0.1, 5.1],
            "pose_check_period_s": [0, 1.1],
            "calibration_timeout_s": [0.9, 10.1, "10"],
            "calibration_max_reprojection_px": [0.09, 0.51],
            "calibration_announce_period_ms": [99, 1001, 500.0],
            "fusion_period_ms": [0, -1],
            "profile": ["prod"],
            "dry_run": ["half"],
            "record_session": [1],
            "monitor_host": ["nohost", "h:0", "h:x", 5],
            "monitor_image_size": [{"w": 321, "h": 240}, {"w": 320, "h": 241}, {"w": 320}],
            "cube_size_mm": [{"x": 400, "y": 0, "z": 400}, {"x": 1, "y": 2}, [400, 400, 400]],
        }
        for key, values in cases.items():
            for value in values:
                with self.subTest(key=key, value=value):
                    data = raw()
                    data[key] = value
                    self.assertConfigError(data, "control", key)

    def test_required_keys(self) -> None:  # D-5
        for key in ("cube_size_mm", "rest_position_mm", "ball_radius_mm", "addresses"):
            with self.subTest(key):
                data = raw()
                del data[key]
                self.assertConfigError(data, "control", key)
        data = raw()
        del data["galvo"]["kill_switch_gpio"]
        self.assertConfigError(data, "galvo", "kill_switch_gpio")
        Config.parse(data, "control")                     # only the galvo node needs it
        data = raw()
        del data["addresses"]["galvo"]
        self.assertConfigError(data, "control", "addresses")

    def test_unknown_key(self) -> None:
        data = raw()
        data["laser_power_mw"] = 5
        self.assertConfigError(data, "control", "laser_power_mw")

    def test_cross_field_rules(self) -> None:
        data = raw()
        data["observation_max_age_ms"] = 41.0               # 41 + 5 > 45
        self.assertConfigError(data, "control", "observation_max_age_ms")
        data = raw()
        data["profile"] = "test"
        data["laser_timeout_ms"] = 20
        data["fusion_period_ms"] = 14.0                     # expiry 5 + 14 + g 2 = 21 > 20
        self.assertConfigError(data, "control", "laser_timeout_ms")
        data = raw()
        data["profile"] = "test"
        data["run_end_amplitude_mm"] = 100.0
        self.assertConfigError(data, "control", "run_start_amplitude_mm")
        data = raw()
        data["rest_position_mm"] = {"x": 200.0, "y": 410.0, "z": 150.0}
        self.assertConfigError(data, "control", "rest_position_mm")

    def test_demo_profile_fixed(self) -> None:
        for key, value in (("run_start_amplitude_mm", 80.0), ("run_end_amplitude_mm", 40.0),
                           ("laser_timeout_ms", 150)):
            with self.subTest(key):
                data = raw()
                data[key] = value
                self.assertConfigError(data, "control", key)
                data["profile"] = "test"
                Config.parse(data, "control")               # allowed outside the demo

    def test_aiming_measurement(self) -> None:  # v11, ADR-VLT-029
        self.assertFalse(Config.parse(raw(), "control").get("aiming_measurement"))
        data = raw()
        data["aiming_measurement"] = True                     # demo profile: refused
        self.assertConfigError(data, "control", "aiming_measurement")
        data["profile"] = "test"
        self.assertTrue(Config.parse(data, "control").get("aiming_measurement"))
        data["dry_run"] = "laser_disabled"                   # no spot without the laser: refused
        self.assertConfigError(data, "control", "aiming_measurement")

    def test_debug_calibration_limit(self) -> None:  # test branch only, not concept content
        from common.config import calibration_limit_px, debug_limit_warning, pose_check_limit_px
        data = raw()
        data.pop("debug_calibration_max_reprojection_px", None)
        off = Config.parse(data, "camera0")
        self.assertEqual(calibration_limit_px(off), off.get("calibration_max_reprojection_px"))
        self.assertEqual(pose_check_limit_px(off), off.get("pose_check_max_error_px"))
        self.assertIsNone(debug_limit_warning(off))
        data["debug_calibration_max_reprojection_px"] = 2.0
        on = Config.parse(data, "camera0")
        self.assertEqual(calibration_limit_px(on), 2.0)
        self.assertEqual(pose_check_limit_px(on), on.get("pose_check_max_error_px") + 2.0)
        self.assertIn("DEBUG", debug_limit_warning(on))
        self.assertEqual(on.setup_items(), off.setup_items())       # galvo's setup_revision unaffected
        data["debug_calibration_max_reprojection_px"] = 9.0
        self.assertConfigError(data, "camera0", "debug_calibration_max_reprojection_px")

    def test_debug_pose_check_warn_only(self) -> None:  # test branch only, not concept content
        from common.config import debug_limit_warning
        data = raw()
        data.pop("debug_calibration_max_reprojection_px", None)
        data.pop("debug_pose_check_warn_only", None)
        off = Config.parse(data, "camera0")
        self.assertFalse(off.get("debug_pose_check_warn_only"))
        data["debug_pose_check_warn_only"] = True
        on = Config.parse(data, "camera0")
        self.assertIn("pose check", debug_limit_warning(on))
        self.assertEqual(on.setup_items(), off.setup_items())
        data["debug_pose_check_warn_only"] = "yes"
        self.assertConfigError(data, "camera0", "debug_pose_check_warn_only")

    def test_debug_observation_max_age(self) -> None:  # test branch only, not concept content
        from common.config import debug_limit_warning, observation_age_limits_ms
        data = raw()
        for k in ("debug_calibration_max_reprojection_px", "debug_pose_check_warn_only", "debug_observation_max_age_ms"):
            data.pop(k, None)
        off = Config.parse(data, "control")
        self.assertEqual(observation_age_limits_ms(off), (off.get("observation_max_age_ms"),
                         off.get("exposure_skew_max_ms"), off.get("prediction_horizon_max_ms")))
        data["debug_observation_max_age_ms"] = 150.0
        on = Config.parse(data, "control")
        self.assertEqual(observation_age_limits_ms(on), (150.0, 150.0, 150.0 + on.get("placement_lead_ms")))
        self.assertIn("150 ms old", debug_limit_warning(on))
        self.assertEqual(on.setup_items(), off.setup_items())
        data["debug_observation_max_age_ms"] = 500.0
        self.assertConfigError(data, "control", "debug_observation_max_age_ms")

    def test_debug_ball_colour(self) -> None:  # test branch only, not concept content
        from common.config import debug_limit_warning
        data = raw()
        for k in ("debug_calibration_max_reprojection_px", "debug_pose_check_warn_only",
                  "debug_observation_max_age_ms", "debug_ball_colour"):
            data.pop(k, None)
        off = Config.parse(data, "camera0")
        self.assertEqual(off.get("debug_ball_colour"), "white")
        data["debug_ball_colour"] = "blue"
        on = Config.parse(data, "camera0")
        self.assertIn("by colour (blue)", debug_limit_warning(on))
        self.assertEqual(on.setup_items(), off.setup_items())
        data["debug_ball_colour"] = "red"
        self.assertConfigError(data, "camera0", "debug_ball_colour")

    def test_node_sections(self) -> None:  # D-6
        data = raw()
        data["control"] = {"fusion_period_ms": 5.0}          # shared key in a node section
        self.assertConfigError(data, "control", "fusion_period_ms")
        data = raw()
        data["camera0"]["kill_switch_gpio"] = 4              # galvo-only key on a camera
        self.assertConfigError(data, "camera0", "kill_switch_gpio")
        data = raw()
        data["camera0"]["trace_pin"] = 28                    # not a BCM pin
        self.assertConfigError(data, "camera0", "trace_pin")

    def test_setup_items_exclude_node_and_operational_keys(self) -> None:
        items = [Config.load(VALID, n).setup_items() for n in sorted(NODES)]
        self.assertTrue(all(i == items[0] for i in items))
        for key in ("trace_pin", "kill_switch_gpio", "monitor_host", "addresses", "ports",
                    "dry_run", "aiming_measurement", "record_session", "store_images",
                    "calibration_timeout_s", "calibration_announce_period_ms"):
            self.assertNotIn(key, items[0])
        self.assertIn("cube_size_mm", items[0])
        self.assertIn("calibration_max_reprojection_px", items[0])   # decides which calibrations are valid


if __name__ == "__main__":
    unittest.main()
