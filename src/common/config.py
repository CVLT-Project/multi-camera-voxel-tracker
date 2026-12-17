"""Installation configuration: load once at start, check types, ranges and cross-field rules (Config).

One TOML file per installation (ADR-VLT-014). Shared keys at the top level; one table per
node (`[camera0]` … `[galvo]`) holds only that node's own keys (D-6). Keys the concept marks
open or measured by hand have no default (D-5). An invalid file raises ConfigError with the
key and the rule; the node then stays in its ground state with the laser off.
"""

from __future__ import annotations

import ipaddress
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Literal

NODES = frozenset({"camera0", "camera1", "camera2", "control", "galvo"})
GRANULARITY_MS = 2.0        # g, §11.3 (fixed by the architecture, not configurable)
_REQUIRED = object()


class ConfigError(Exception):
    def __init__(self, key: str, rule: str) -> None:
        super().__init__(f"{key}: {rule}")
        self.key = key
        self.rule = rule


@dataclass(frozen=True)
class _Key:
    parse: Callable[[Any], Any]     # raises ValueError(rule) on a bad value
    default: Any = _REQUIRED


def _number(lo: float | None = None, hi: float | None = None, positive: bool = False, integer: bool = False):
    def parse(v: Any) -> float | int:
        if isinstance(v, bool) or not isinstance(v, int if integer else (int, float)):
            raise ValueError("must be an integer" if integer else "must be a number")
        if positive and not v > 0:
            raise ValueError("must be > 0")
        if (lo is not None and v < lo) or (hi is not None and v > hi):
            raise ValueError(f"must be in [{lo}, {hi}]")
        return v if integer else float(v)
    return parse


def _int(lo: int, hi: int):
    return _number(lo, hi, integer=True)


def _enum(*values: str):
    def parse(v: Any) -> str:
        if v not in values:
            raise ValueError(f"must be one of {', '.join(values)}")
        return v
    return parse


def _bool(v: Any) -> bool:
    if not isinstance(v, bool):
        raise ValueError("must be true or false")
    return v


def _table(fields: tuple[str, ...], item: Callable[[Any], Any]):
    def parse(v: Any) -> tuple:
        if not isinstance(v, dict) or set(v) != set(fields):
            raise ValueError(f"must be a table with exactly {', '.join(fields)}")
        return tuple(item(v[f]) for f in fields)
    return parse


def _galvo_limits(v: Any) -> tuple[float, float, float, float]:
    x0, x1, y0, y1 = _table(("x_min", "x_max", "y_min", "y_max"), _number(-1.0, 1.0))(v)
    if not (x0 < x1 and y0 < y1):
        raise ValueError("must have x_min < x_max and y_min < y_max")
    return x0, x1, y0, y1


def _host_port(v: Any) -> tuple[str, int]:
    host, sep, port = v.rpartition(":") if isinstance(v, str) else ("", "", "")
    if not sep or not host or not port.isdigit() or not 1 <= int(port) <= 65535:
        raise ValueError("must be 'host:port'")
    return host, int(port)


def _addresses(v: Any) -> dict[str, str]:
    if not isinstance(v, dict) or set(v) != NODES:
        raise ValueError(f"must name exactly {', '.join(sorted(NODES))}")
    try:
        return {n: str(ipaddress.IPv4Address(v[n])) for n in sorted(NODES)}
    except ValueError as exc:
        raise ValueError(f"must be IPv4 addresses ({exc})") from None


def _image_size(v: Any) -> tuple[int, int]:
    w, h = _table(("w", "h"), _int(1, 320))(v)
    if h > 240:
        raise ValueError("must be <= 320 x 240")
    return w, h


_PORT_DEFAULTS = {"observation": 5010, "calibration": 5011, "target": 5020, "galvo_status": 5030}


def _ports(v: Any) -> dict[str, int]:
    if not isinstance(v, dict) or not set(v) <= set(_PORT_DEFAULTS):
        raise ValueError(f"may only name {', '.join(_PORT_DEFAULTS)}")
    ports = {**_PORT_DEFAULTS, **v}
    if any(isinstance(p, bool) or not isinstance(p, int) or not 1024 <= p <= 65535 for p in ports.values()):
        raise ValueError("must be integers in [1024, 65535]")
    if len(set(ports.values())) != len(ports):
        raise ValueError("must be distinct")
    return ports


_POSITIVE = _number(positive=True)
_VEC3 = _table(("x", "y", "z"), _number())
_PIN = _int(0, 27)          # BCM GPIO of the Pi 3

# Shared keys: §10 configuration table, the values named in §11 (module specs, §11.2), D-1, NF-VLT-28.
_SHARED: dict[str, _Key] = {
    "profile": _Key(_enum("demo", "test"), "demo"),
    "dry_run": _Key(_enum("none", "laser_disabled", "galvo_disabled"), "none"),
    "aiming_measurement": _Key(_bool, False),       # v11, ADR-VLT-029: test profile only
    # Debug (user, 2026-12-16): false = no automatic laser switch-off in the control node and the galvo
    # stand-in; kill switch, dry_run = laser_disabled and every data check stay.
    "laser_safety_shutdown": _Key(_bool, True),
    "record_session": _Key(_bool, False),
    "cube_size_mm": _Key(_table(("x", "y", "z"), _POSITIVE)),
    "rest_position_mm": _Key(_VEC3),
    "ball_radius_mm": _Key(_number(10, 50)),
    "release_speed_mm_s": _Key(_number(20, 500), 100.0),
    "fusion_period_ms": _Key(_POSITIVE, 10.0),
    "placement_lead_ms": _Key(_POSITIVE, 5.0),
    "observation_max_age_ms": _Key(_POSITIVE, 25.0),
    "exposure_skew_max_ms": _Key(_POSITIVE, 20.0),
    "prediction_horizon_max_ms": _Key(_POSITIVE, 45.0),
    "target_transport_max_age_ms": _Key(_POSITIVE, 5.0),
    "sync_status_max_age_ms": _Key(_POSITIVE, 100.0),
    "clock_sync_limit_ms": _Key(_number(0.05, 0.5), 0.5),
    "laser_timeout_ms": _Key(_int(20, 500), 100),
    "laser_switch_off_delay_ms": _Key(_POSITIVE, 8.0),
    "ball_loss_grace_ms": _Key(_POSITIVE, 1000.0),
    "plausibility_px": _Key(_POSITIVE, 10.0),
    "spot_outside_cube_mm": _Key(_POSITIVE, 20.0),
    "galvo_scan_max_attempts": _Key(_int(1, 5), 2),
    "galvo_fit_max_residual_mm": _Key(_POSITIVE, 3.0),
    # v8: mirror commands and the search-based galvo scan (F-VLT-9/13/42), effect limits (F-VLT-26/42, D-40)
    "galvo_limits": _Key(_galvo_limits),
    "galvo_mirror_spacing_mm": _Key(_number(1, 50)),
    "galvo_search_max_s": _Key(_number(1, 30), 20.0),
    "galvo_search_step": _Key(_number(0.005, 0.2), 0.05),
    "galvo_settle_ms": _Key(_number(1, 50), 5.0),
    "aiming_error_max_mm": _Key(_POSITIVE, 50.0),
    "aiming_error_persist_ms": _Key(_int(100, 1000), 500),
    "effect_watchdog_ms": _Key(_int(100, 500), 500),
    "galvo_block_ms": _Key(_POSITIVE, 0.5),
    "galvo_watchdog_s": _Key(_number(1, 15), 1.0),
    "laser_guard_heartbeat_ms": _Key(_POSITIVE, 20.0),
    "safety_fault_latch_count": _Key(_int(2, 10), 3),
    "safety_fault_latch_window_s": _Key(_number(10, 600), 60.0),
    "auto_rearm_holdoff_ms": _Key(_int(500, 10000), 2000),
    "run_start_amplitude_mm": _Key(_POSITIVE, 100.0),
    "run_end_amplitude_mm": _Key(_POSITIVE, 50.0),
    "pose_check_period_s": _Key(_number(0, 1, positive=True), 1.0),
    "pose_check_max_error_px": _Key(_POSITIVE, 2.0),
    # Camera node (v4, OQ-19): limits of F-VLT-12 and the CameraCalibration period of §11.
    "calibration_timeout_s": _Key(_number(1, 10), 10.0),
    "calibration_max_reprojection_px": _Key(_number(0.1, 0.5), 0.5),
    "calibration_announce_period_ms": _Key(_int(100, 1000), 500),
    # DEBUG (branch test/camera-integration, not concept content): raises the calibration limit above
    # F-VLT-12's 0.5 px on the cameras and the control node, and the pose check limit by the same
    # amount. Unset = off. Operational, so the galvo node's setup_revision is unaffected.
    "debug_calibration_max_reprojection_px": _Key(_number(0.5, 5.0), None),
    "debug_pose_check_warn_only": _Key(_bool, False),
    "debug_observation_max_age_ms": _Key(_number(25, 200), None),
    "debug_ball_colour": _Key(_enum("white", "blue"), "white"),
    "log_max_mb": _Key(_int(1, 10_000), 50),
    "monitor_host": _Key(_host_port, None),
    "monitor_image_rate_hz": _Key(_number(0, 5), 5.0),
    "monitor_image_size": _Key(_image_size, (320, 240)),
    "store_images": _Key(_bool, False),
    "addresses": _Key(_addresses),
    "ports": _Key(_ports, dict(_PORT_DEFAULTS)),
}
# Not part of setup_revision: they change no measured or derived data (D-15).
_OPERATIONAL = frozenset({"dry_run", "aiming_measurement", "laser_safety_shutdown", "record_session", "monitor_host", "monitor_image_rate_hz",
                          "monitor_image_size", "store_images", "log_max_mb", "addresses", "ports",
                          "calibration_timeout_s", "calibration_announce_period_ms",
                          "debug_calibration_max_reprojection_px", "debug_pose_check_warn_only",
                          "debug_observation_max_age_ms", "debug_ball_colour"})
# Per-node keys (D-6); kill_switch_gpio only on the galvo node, and required there.
_NODE_KEYS: dict[str, dict[str, _Key]] = {
    n: {"trace_pin": _Key(_PIN, None)} for n in NODES
}
_NODE_KEYS["galvo"]["kill_switch_gpio"] = _Key(_PIN)


def _parse_section(section: dict[str, Any], keys: dict[str, _Key]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for name, key in keys.items():
        if name not in section:
            if key.default is _REQUIRED:
                raise ConfigError(name, "required, no default")
            out[name] = key.default
            continue
        try:
            out[name] = key.parse(section[name])
        except ValueError as exc:
            raise ConfigError(name, str(exc)) from None
    return out


class Config:
    def __init__(self, node: str, shared: dict[str, Any], own: dict[str, Any]) -> None:
        self.node = node
        self._shared = shared
        self._values = {**shared, **own}
        self.profile: Literal["demo", "test"] = shared["profile"]
        self.dry_run: Literal["none", "laser_disabled", "galvo_disabled"] = shared["dry_run"]
        self.record_session: bool = shared["record_session"]

    @staticmethod
    def load(path: Path, node: str) -> "Config":
        try:
            data = tomllib.loads(Path(path).read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError) as exc:
            raise ConfigError(str(path), f"cannot read the configuration file: {exc}") from None
        return Config.parse(data, node)

    @staticmethod
    def parse(data: dict[str, Any], node: str) -> "Config":
        if node not in NODES:
            raise ConfigError("node", f"unknown node {node!r}")
        shared_raw = {k: v for k, v in data.items() if k not in NODES}
        for name in shared_raw:
            if name not in _SHARED:
                raise ConfigError(name, "unknown key")
        own_raw = data.get(node, {})
        if not isinstance(own_raw, dict):
            raise ConfigError(node, "must be a table")
        for name in own_raw:
            if name in _SHARED:
                raise ConfigError(name, f"shared key in the [{node}] section")
            if name not in _NODE_KEYS[node]:
                raise ConfigError(name, f"not a key of the [{node}] section")
        shared = _parse_section(shared_raw, _SHARED)
        own = _parse_section(own_raw, _NODE_KEYS[node])
        _check_rules(shared)
        return Config(node, shared, own)

    def get(self, key: str) -> Any:
        """Value of a key; KeyError for a key the configuration does not define."""
        return self._values[key]

    def setup_items(self) -> dict[str, Any]:
        """The shared keys that define the setup — input of SetupIdentity.revision."""
        return {k: v for k, v in sorted(self._shared.items()) if k not in _OPERATIONAL}


def calibration_limit_px(config: "Config") -> float:
    """Largest accepted calibration reprojection error: F-VLT-12's limit, or the debug override."""
    debug = config.get("debug_calibration_max_reprojection_px")
    return float(config.get("calibration_max_reprojection_px") if debug is None else debug)


def pose_check_limit_px(config: "Config") -> float:
    """Pose check limit; with the debug override the drift margin is kept above the worse calibration."""
    debug = config.get("debug_calibration_max_reprojection_px")
    base = float(config.get("pose_check_max_error_px"))
    return base if debug is None else base + float(debug)


def observation_age_limits_ms(config: "Config") -> tuple[float, float, float]:
    """(observation max age, exposure skew, prediction horizon) in ms. DEBUG (test branch):
    debug_observation_max_age_ms raises all three, the horizon to age + placement_lead_ms."""
    age = float(config.get("observation_max_age_ms"))
    skew = float(config.get("exposure_skew_max_ms"))
    horizon = float(config.get("prediction_horizon_max_ms"))
    debug = config.get("debug_observation_max_age_ms")
    if debug is None:
        return age, skew, horizon
    debug = float(debug)
    return (max(age, debug), max(skew, debug),
            max(horizon, debug + float(config.get("placement_lead_ms"))))


def debug_limit_warning(config: "Config") -> str | None:
    """Start-up warning while a debug override is set, else None."""
    parts = []
    if config.get("debug_pose_check_warn_only"):
        parts.append("DEBUG: a failed pose check is only reported (camera_moved, ignored), the camera "
                     "stays calibrated; a moved camera gives wrong positions")
    if config.get("debug_calibration_max_reprojection_px") is not None:
        parts.append(_debug_calibration_text(config))
    if config.get("debug_ball_colour") != "white":
        parts.append(f"DEBUG: ball detected by colour ({config.get('debug_ball_colour')}), not as the "
                     f"matte white ball of NF-VLT-17")
    if config.get("debug_observation_max_age_ms") is not None:
        age, skew, horizon = observation_age_limits_ms(config)
        parts.append(f"DEBUG: observations used up to {age:g} ms old (skew {skew:g} ms, prediction "
                     f"horizon {horizon:g} ms) instead of {config.get('observation_max_age_ms'):g} ms; "
                     f"the laser lags the moving ball")
    return "; ".join(parts) or None


def _debug_calibration_text(config: "Config") -> str:
    return (f"DEBUG: calibration limit {calibration_limit_px(config):g} px "
            f"(F-VLT-12: {config.get('calibration_max_reprojection_px'):g} px), pose check limit "
            f"{pose_check_limit_px(config):g} px; positions are less accurate, not for acceptance runs")


def _check_rules(c: dict[str, Any]) -> None:
    """Cross-field rules of §11 Config and the fixed demo profile of §10."""
    if c["profile"] == "demo":
        for key, fixed in (("run_start_amplitude_mm", 100.0), ("run_end_amplitude_mm", 50.0),
                           ("laser_timeout_ms", 100), ("effect_watchdog_ms", 500)):
            if c[key] != fixed:
                raise ConfigError(key, f"fixed to {fixed} in the demo profile")
    if c["aiming_measurement"] and (c["profile"] != "test" or c["dry_run"] != "none"):
        raise ConfigError("aiming_measurement", "only with profile = test and dry_run = none (ADR-VLT-029)")
    if c["observation_max_age_ms"] + c["placement_lead_ms"] > c["prediction_horizon_max_ms"]:
        raise ConfigError("observation_max_age_ms",
                          "observation_max_age_ms + placement_lead_ms must be <= prediction_horizon_max_ms")
    if c["placement_lead_ms"] + c["fusion_period_ms"] + GRANULARITY_MS > c["laser_timeout_ms"]:
        raise ConfigError("laser_timeout_ms",
                          "target expiry (placement_lead_ms + fusion_period_ms + g) must be <= laser_timeout_ms")
    if c["run_start_amplitude_mm"] <= c["run_end_amplitude_mm"]:
        raise ConfigError("run_start_amplitude_mm", "must be > run_end_amplitude_mm")
    if not all(0.0 <= p <= s for p, s in zip(c["rest_position_mm"], c["cube_size_mm"])):
        raise ConfigError("rest_position_mm", "must be inside the cube")
