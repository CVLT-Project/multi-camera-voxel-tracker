"""Shared fixtures for the camera tests: installation files, two-port links, recording monitor."""

from __future__ import annotations

import json
import secrets
import tomllib
from collections import Counter
from pathlib import Path
from typing import Any

from camera.marker_map import MarkerMap
from common.config import Config
from common.messages import MessageCodec
from common.sequence import SequenceTracker
from common.setup_identity import SetupIdentity
from common.udp_link import StateLink

SRC_DIR = Path(__file__).resolve().parents[2]
CFG_DIR = SRC_DIR / "config"
CONFIG_PATH = CFG_DIR / "config.toml"
MARKER_MAP_PATH = CFG_DIR / "marker_map_400mm.json"
PROFILE_PATH = CFG_DIR / "camera_profile.json"


def load_profile() -> dict[str, Any]:
    return json.loads(PROFILE_PATH.read_text(encoding="utf-8"))


def load_marker_map() -> MarkerMap:
    return MarkerMap.load(MARKER_MAP_PATH)


def load_config(node: str = "camera0", **overrides: Any) -> Config:
    data = tomllib.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    # Tests check the concept's limits: the test branch's debug override in config.toml stays out
    # unless a test passes it.
    data.pop("debug_calibration_max_reprojection_px", None)
    data.pop("debug_pose_check_warn_only", None)
    data.pop("debug_observation_max_age_ms", None)
    data.pop("debug_ball_colour", None)
    data.update(overrides)
    return Config.parse(data, node)


def load_setup(cfg: Config) -> SetupIdentity:
    return SetupIdentity(cfg, MARKER_MAP_PATH, PROFILE_PATH)


def new_session() -> str:
    return secrets.token_hex(16)


class ControlPorts:
    """The control node's two camera ports (D-1) on loopback, sharing one SequenceTracker (D-2)."""

    def __init__(self) -> None:
        codec, seq = MessageCodec(), SequenceTracker()
        self.observation = StateLink(("127.0.0.1", 0), {}, codec, seq)
        self.calibration = StateLink(("127.0.0.1", 0), {}, codec, seq)

    def peers(self) -> dict[str, tuple[str, int]]:
        return {"observation": self.observation.local_addr, "calibration": self.calibration.local_addr}

    def sender(self) -> StateLink:
        return StateLink(("127.0.0.1", 0), self.peers(), MessageCodec(), SequenceTracker())

    def close(self) -> None:
        self.observation.close()
        self.calibration.close()


class RecordingMonitor:
    """Stand-in with the MonitorLink interface: records every push (kind, payload)."""

    def __init__(self) -> None:
        self.pushed: list[tuple[str, Any]] = []
        self.dropped: Counter[str] = Counter()

    def push(self, kind: str, payload: Any) -> None:
        self.pushed.append((kind, payload))

    def kinds(self, kind: str) -> list[Any]:
        return [p for k, p in self.pushed if k == kind and not isinstance(p, (bytes, bytearray))]

    def close(self, timeout_s: float = 2.0) -> None:
        pass
