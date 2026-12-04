"""Installation configuration loader and validator (Config)."""

from __future__ import annotations

import tomllib
from pathlib import Path
from typing import Any, Literal


class ConfigError(Exception):
    """Raised when configuration loading or validation fails."""

    def __init__(self, key: str, rule: str) -> None:
        self.key = key
        self.rule = rule
        super().__init__(f"{key}: {rule}")


_DEFAULTS: dict[str, Any] = {
    "profile": "demo",
    "dry_run": "none",
    "record_session": False,
    "cube_size_mm": [400.0, 400.0, 400.0],
    "rest_position_mm": [200.0, 200.0, 150.0],
    "ball_radius_mm": 20.0,
    "release_speed_mm_s": 100.0,
    "fusion_period_ms": 10.0,
    "placement_lead_ms": 5.0,
    "observation_max_age_ms": 25.0,
    "exposure_skew_max_ms": 20.0,
    "prediction_horizon_max_ms": 45.0,
    "target_expiry_ms": 12.0,
    "sync_status_max_age_ms": 100.0,
    "laser_timeout_ms": 100,
    "clock_sync_limit_ms": 0.5,
    "galvo_scan_max_attempts": 2,
    "safety_fault_latch_count": 3,
    "safety_fault_latch_window_s": 60.0,
    "auto_rearm_holdoff_ms": 2000,
    "galvo_watchdog_s": 1.0,
    "run_start_amplitude_mm": 100.0,
    "run_end_amplitude_mm": 50.0,
    "pose_check_period_s": 1.0,
    "pose_check_max_error_px": 2.0,
    "calibration_timeout_s": 10.0,
    "calibration_max_reprojection_px": 0.5,
    "calibration_announce_period_ms": 500.0,
    "monitor_host": None,
    "monitor_port": 5005,
    "monitor_image_rate_hz": 5.0,
    "monitor_image_size": [320, 240],
    "store_images": False,
    "log_max_mb": 50,
    "control_addr": ["127.0.0.1", 5001],
    "camera_bind_addrs": {
        "0": ["127.0.0.1", 5010],
        "1": ["127.0.0.1", 5011],
        "2": ["127.0.0.1", 5012],
    },
    "camera_id": 0,
    "trace_pin": None,
}


def _check_num(data: dict[str, Any], key: str, low: float, high: float) -> float:
    v = data.get(key)
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        raise ConfigError(key, "must be a number")
    fv = float(v)
    if not (low <= fv <= high):
        raise ConfigError(key, f"must be in [{low}, {high}]")
    return fv


def _check_int(data: dict[str, Any], key: str, low: int, high: int) -> int:
    v = data.get(key)
    if isinstance(v, bool) or not isinstance(v, int):
        raise ConfigError(key, "must be an integer")
    if not (low <= v <= high):
        raise ConfigError(key, f"must be in [{low}, {high}]")
    return v


class Config:
    """Validated installation configuration loaded from TOML."""

    def __init__(self, data: dict[str, Any], node: str) -> None:
        self._data = dict(data)
        self.node = node
        self.profile: Literal["demo", "test"] = data["profile"]
        self.dry_run: Literal["none", "laser_disabled", "galvo_disabled"] = data["dry_run"]
        self.record_session: bool = bool(data["record_session"])

    @classmethod
    def from_dict(cls, raw: dict[str, Any], node: str) -> "Config":
        merged: dict[str, Any] = dict(_DEFAULTS)
        shared = raw.get("shared", raw)
        if isinstance(shared, dict):
            for k, v in shared.items():
                if k not in ("camera", "control", "galvo"):
                    merged[k] = v
        node_section = raw.get(node)
        if isinstance(node_section, dict):
            merged.update(node_section)

        if merged["profile"] not in ("demo", "test"):
            raise ConfigError("profile", "must be 'demo' or 'test'")
        if merged["dry_run"] not in ("none", "laser_disabled", "galvo_disabled"):
            raise ConfigError("dry_run", "must be 'none', 'laser_disabled', or 'galvo_disabled'")
        if not isinstance(merged["record_session"], bool):
            raise ConfigError("record_session", "must be a boolean")

        cube = merged["cube_size_mm"]
        if not isinstance(cube, list) or len(cube) != 3 or any(isinstance(x, bool) or not isinstance(x, (int, float)) or x <= 0 for x in cube):
            raise ConfigError("cube_size_mm", "must be 3 positive numbers")
        rest = merged["rest_position_mm"]
        if not isinstance(rest, list) or len(rest) != 3 or any(isinstance(x, bool) or not isinstance(x, (int, float)) for x in rest):
            raise ConfigError("rest_position_mm", "must be 3 numbers")
        for axis, (r, c) in enumerate(zip(rest, cube)):
            if not (0.0 <= float(r) <= float(c)):
                raise ConfigError("rest_position_mm", f"axis {axis} must be inside cube [0, {c}]")

        _check_num(merged, "ball_radius_mm", 10.0, 50.0)
        _check_num(merged, "release_speed_mm_s", 20.0, 500.0)
        _check_num(merged, "fusion_period_ms", 1.0, 100.0)
        lead = _check_num(merged, "placement_lead_ms", 0.5, 50.0)
        obs_age = _check_num(merged, "observation_max_age_ms", 1.0, 200.0)
        _check_num(merged, "exposure_skew_max_ms", 1.0, 100.0)
        horizon = _check_num(merged, "prediction_horizon_max_ms", 5.0, 200.0)
        expiry = _check_num(merged, "target_expiry_ms", 1.0, 200.0)
        _check_num(merged, "sync_status_max_age_ms", 20.0, 1000.0)
        timeout_ms = _check_int(merged, "laser_timeout_ms", 20, 500)
        _check_num(merged, "clock_sync_limit_ms", 0.05, 0.5)
        _check_int(merged, "galvo_scan_max_attempts", 1, 5)
        _check_int(merged, "safety_fault_latch_count", 2, 10)
        _check_num(merged, "safety_fault_latch_window_s", 10.0, 600.0)
        _check_int(merged, "auto_rearm_holdoff_ms", 500, 10000)
        _check_num(merged, "galvo_watchdog_s", 1.0, 15.0)
        start_amp = _check_num(merged, "run_start_amplitude_mm", 1.0, 500.0)
        end_amp = _check_num(merged, "run_end_amplitude_mm", 1.0, 500.0)
        _check_num(merged, "pose_check_period_s", 0.1, 1.0)
        _check_num(merged, "pose_check_max_error_px", 0.5, 10.0)
        _check_num(merged, "calibration_timeout_s", 1.0, 30.0)
        _check_num(merged, "calibration_max_reprojection_px", 0.05, 2.0)
        _check_num(merged, "monitor_image_rate_hz", 0.0, 5.0)
        _check_int(merged, "log_max_mb", 1, 1000)

        img_sz = merged["monitor_image_size"]
        if (not isinstance(img_sz, list) or len(img_sz) != 2
                or any(isinstance(x, bool) or not isinstance(x, int) for x in img_sz)
                or not (1 <= img_sz[0] <= 320 and 1 <= img_sz[1] <= 240)):
            raise ConfigError("monitor_image_size", "must be [w, h] <= [320, 240]")

        if obs_age + lead > horizon:
            raise ConfigError("observation_max_age_ms", "observation_max_age_ms + placement_lead_ms > prediction_horizon_max_ms")
        if expiry > timeout_ms:
            raise ConfigError("target_expiry_ms", "target_expiry_ms > laser_timeout_ms")
        if start_amp <= end_amp:
            raise ConfigError("run_start_amplitude_mm", "run_start_amplitude_mm must be > run_end_amplitude_mm")

        if merged["profile"] == "demo":
            if merged["run_start_amplitude_mm"] != 100.0 or merged["run_end_amplitude_mm"] != 50.0:
                raise ConfigError("profile", "demo profile requires 100/50 mm run thresholds")
            if merged["laser_timeout_ms"] != 100:
                raise ConfigError("profile", "demo profile requires laser_timeout_ms == 100")

        return cls(merged, node=node)

    @staticmethod
    def load(path: Path, node: str) -> "Config":
        if not path.exists():
            raise ConfigError(str(path), "config file does not exist")
        try:
            raw = tomllib.loads(path.read_text(encoding="utf-8"))
        except Exception as exc:
            raise ConfigError(str(path), f"invalid TOML: {exc}") from exc
        return Config.from_dict(raw, node=node)

    def get(self, key: str, default: Any = None) -> Any:
        return self._data.get(key, default)

    def shared_manifest_dict(self) -> dict[str, Any]:
        """Return shared configuration values excluding per-node keys for setup_revision."""
        excluded = {"camera_id", "trace_pin", "monitor_host", "monitor_port", "store_images", "camera_bind_addrs", "control_addr"}
        return {k: v for k, v in sorted(self._data.items()) if k not in excluded}
