"""Test data: the §11.1 message examples of 20-concept.v2.md (the reference wire format).

MonitorMessage session IDs use the node session format (32 hex digits); the concept's
examples show shortened IDs there (default decided 2026-12-05, see 30-synthesis.md).
"""

from __future__ import annotations

import copy
import json
from pathlib import Path

DATA = Path(__file__).parent / "data"

SETUP = "8fb6d5f37e8055ce720bd0b1d56587f88c0071f285966ba17e72b2b12672aa73"
CAL_ID = "9c738956aad29c37be54c4346790d4f9ea44e8654c697b687dad4977aacb7f43"

OBSERVATION = {
    "type": "Observation",
    "schema_version": 1,
    "profile_id": "VLT-CAM-1",
    "camera_id": 1,
    "session_id": "3f9c2a7e5b1d4c6f8a0e2d4b6c8f1a3e",
    "frame_seq": 48213,
    "setup_revision": SETUP,
    "calibration_id": CAL_ID,
    "t_exposure_ns": "1795432800123456789",
    "t_ball_sample_ns": "1795432800123318040",
    "t_spot_sample_ns": "1795432800123288039",
    "exposure_us": 800,
    "analogue_gain": 2.0,
    "ball": {"u": 312.4, "v": 228.9, "radius_px": 15.6},
    "spot": {"u": 314.1, "v": 226.5},
    "clock_offset_ns": "-41250",
    "synced": True,
    "t_readout_ns": "1795432800126856789",
    "t_detected_ns": "1795432800130606789",
    "t_sent_ns": "1795432800130766789",
}

CAMERA_CALIBRATION = {
    "type": "CameraCalibration",
    "schema_version": 1,
    "profile_id": "VLT-CAM-1",
    "camera_id": 1,
    "session_id": "3f9c2a7e5b1d4c6f8a0e2d4b6c8f1a3e",
    "setup_revision": SETUP,
    "calibration_id": CAL_ID,
    "K": [1362.5, 0.0, 321.8, 0.0, 1361.9, 238.4, 0.0, 0.0, 1.0],
    "distortion": [-0.081, 0.142, 0.0004, -0.0002, -0.051],
    "R": [1.0, 0.0, 0.0, 0.0, -0.349, 0.937, 0.0, -0.937, -0.349],
    "t_mm": [201.4, -1437.9, 812.6],
    "reprojection_error_px": 0.21,
    "marker_count": 12,
    "marker_ids": [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11],
}

TARGET = {
    "type": "Target",
    "schema_version": 1,
    "session_id": "a1b2c3d4e5f60718293a4b5c6d7e8f90",
    "setup_revision": SETUP,
    "seq": 120457,
    "purpose": "TRACK",
    "t_created_ns": "1795432800141656789",
    "t_source_ns": "1795432800123456789",
    "t_place_ns": "1795432800145656789",
    "t_valid_until_ns": "1795432800157656789",
    "position": {"x": 298.4, "y": 305.1, "z": 352.7},
    "velocity": {"vx": -812.0, "vy": 36.5, "vz": 95.2},
    "acceleration": {"ax": 1650.0, "ay": -12.0, "az": -410.0},
    "arm_epoch": 7,
    "laser_on": True,
}

GALVO_STATUS = {
    "type": "GalvoStatus",
    "schema_version": 1,
    "session_id": "0d1e2f30415263748596a7b8c9dae0f1",
    "setup_revision": SETUP,
    "seq": 88310,
    "applied_target_seq": 120457,
    "t_applied_ns": "1795432800145656789",
    "laser_on": True,
    "laser_off_reason": None,
    "kill_switch_pressed": False,
    "t_laser_change_ns": "1795432758250456789",
    "synced": True,
    "clock_offset_ns": "18730",
}

MONITOR_STATUS = {
    "type": "MonitorMessage",
    "schema_version": 1,
    "node": "control",
    "session_id": "c5f2a91c5f2a91c5f2a91c5f2a91c5f2",
    "monitor_seq": 48211,
    "t_ns": "1795432800153456789",
    "kind": "status",
    "payload": {
        "mode": "TRACKING",
        "armed": True,
        "arm_epoch": 3,
        "camera_status": {"0": {"state": "usable"}, "1": {"state": "usable"}, "2": {"state": "usable"}},
        "synced": True,
        "clock_offset_ns": "0",
    },
}

ALL = [OBSERVATION, CAMERA_CALIBRATION, TARGET, GALVO_STATUS, MONITOR_STATUS]


def raw(example: dict, **changes) -> bytes:
    """Encode an example as a datagram, with top-level fields changed."""
    msg = copy.deepcopy(example)
    msg.update(changes)
    return json.dumps(msg, separators=(",", ":")).encode()


def without(example: dict, key: str) -> bytes:
    msg = copy.deepcopy(example)
    del msg[key]
    return json.dumps(msg).encode()
