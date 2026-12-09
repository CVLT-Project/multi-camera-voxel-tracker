"""Shared test data for the monitor tests: the §11.1 examples of tests/common/fixtures.py as datagrams."""

from __future__ import annotations

import copy
import json
import tomllib
from pathlib import Path

from common.config import Config
from tests.common import fixtures as fx

VALID = Path(__file__).resolve().parent.parent / "common" / "data" / "config_valid.toml"
S = 1_000_000_000
MS = 1_000_000
CAM_SESSION = "3f9c2a7e5b1d4c6f8a0e2d4b6c8f1a3e"


def config(**keys) -> Config:
    data = tomllib.loads(VALID.read_text())
    data.update(keys)
    return Config.parse(data, "control")


def observation(**changes) -> bytes:
    """An Observation datagram; int64 times may be given as int."""
    return fx.raw(fx.OBSERVATION, **{k: str(v) if k.startswith("t_") and isinstance(v, int) else v
                                     for k, v in changes.items()})


def monitor(node: str, kind: str, payload: dict, seq: int = 0, session: str = CAM_SESSION,
            t_ns: int = 1_795_432_800_000_000_000) -> bytes:
    return json.dumps({"type": "MonitorMessage", "schema_version": 1, "node": node, "session_id": session,
                       "monitor_seq": seq, "t_ns": str(t_ns), "kind": kind, "payload": payload}).encode()


def camera_status(**changes) -> dict:
    status = {"calibrated": True, "calibration_id": fx.CAL_ID, "pose_ok": True, "reprojection_px": 0.3,
              "frame_rate_fps": 99.0, "ball_seen": True, "spot_seen": False, "exposure_us": 800,
              "analogue_gain": 2.0, "synced": True, "clock_offset_ns": "-120000"}
    status.update(changes)
    return status


def health(version: str = "b64371e", setup: str = fx.SETUP, steps: int = 0, stopped: bool = False,
           hwm_ms: float = 3.0, offset_ns: int = -120000) -> dict:
    return {"software_version": version, "setup_revision": setup, "node_start_ns": "1795432700000000000",
            "clock": {"synced": True, "offset_ns": str(offset_ns), "steps": steps, "stopped": stopped,
                      "freq_ppb": None},
            "cpu_percent": 60.0, "ram_percent": 30.0, "ram_mb": 210,
            "rates_hz": {"Observation": {"in": 0.0, "out": 99.0}}, "dropped": {}, "rejected": {},
            "loops": {"camera_action": {"wcet_hwm_ms": hwm_ms, "overruns": 0, "iterations": 1000}}}


def image(frame_seq: int = 1) -> dict:
    return {"frame_seq": frame_seq, "t_exposure_ns": "1795432800123456789", "width": 320, "height": 240,
            "jpeg_b64": "/9j/4AAQSkZJRgABAQAAAQABAAD/2wBDAP//////////////////////////////////////////////////////////////////////////////////////2wBDAf//////////////////////////////////////////////////////////////////////////////////////wAARCAABAAEDASIAAhEBAxEB/8QAFQABAQAAAAAAAAAAAAAAAAAAAAf/xAAUEAEAAAAAAAAAAAAAAAAAAAAA/8QAFAEBAAAAAAAAAAAAAAAAAAAAAP/EABQRAQAAAAAAAAAAAAAAAAAAAAD/2gAMAwEAAhEDEQA/AL+AD//Z",
            "overlay": {"ball": {"u": 160.0, "v": 120.0, "radius_px": 8.0}, "spot": None}}


def copy_of(d: dict) -> dict:
    return copy.deepcopy(d)


class ServerFeed:
    """A MonitorLink stand-in for in-process tests (S7 part 2): every push is encoded as on the wire
    and fed straight into a MonitorServer, arrival time = the world clock's monotonic time.
    Unlike MonitorLink it drops nothing and sends no diagnostics summary."""

    def __init__(self, server, node: str, session_id: str, clock) -> None:
        from common.messages import MessageCodec
        self.server, self.node, self.session_id, self.clock = server, node, session_id, clock
        self.codec, self.seq = MessageCodec(), 0

    def push(self, kind: str, payload) -> None:
        from common.messages import MonitorMessage
        if not isinstance(payload, (bytes, bytearray)):
            payload = self.codec.encode(MonitorMessage(node=self.node, session_id=self.session_id,
                                                       monitor_seq=self.seq, t_ns=self.clock.now(), kind=kind,
                                                       payload=payload))
            self.seq = (self.seq + 1) & 0xFFFFFFFF
        self.server.feed(bytes(payload), self.clock.mono())

    def close(self, timeout_s: float = 2.0) -> None:
        pass
