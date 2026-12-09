"""Wire codec and dataclasses for all VLT UDP JSON messages (MessageCodec)."""

from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass
from enum import Enum
from typing import Any, NamedTuple

from common.types import Mm, Ns, Px

MAX_LOOP_DATAGRAM_BYTES = 1400
MAX_MONITOR_DATAGRAM_BYTES = 60_000
SCHEMA_VERSION = 1

_HEX32_RE = re.compile(r"^[0-9a-f]{32}$")
_HEX64_RE = re.compile(r"^[0-9a-f]{64}$")
_INT64_STR_RE = re.compile(r"^-?(0|[1-9][0-9]{0,18})$")
_INT64_MIN = -(1 << 63)
_INT64_MAX = (1 << 63) - 1
_UINT32_MAX = (1 << 32) - 1
_MARKER_ID_MAX = 49          # DICT_4X4_50 (ADR-VLT-012)
_MARKER_COUNT_MIN = 4        # F-VLT-12: >= 4 markers on >= 2 planes
NODES = frozenset({"camera0", "camera1", "camera2", "control", "galvo"})

_VALID_OFF_REASONS = frozenset({
    "startup",
    "not_armed",
    "timeout",
    "non_finite",
    "clamped_invalid",
    "link_error",
    "kill_switch",
    "safe",
})
MONITOR_KINDS = frozenset({
    "status",
    "health",
    "diagnostics",
    "event",
    "image",
    "run_result",
    "slot",
    "target_record",
})


class Purpose(Enum):
    """Purpose of a Target message (20-concept.v2.md §11.1)."""

    TRACK = "TRACK"
    SCAN = "SCAN"
    CHECK = "CHECK"
    IDLE = "IDLE"


@dataclass(frozen=True)
class BallObservation:
    u: Px
    v: Px
    radius_px: Px


@dataclass(frozen=True)
class SpotObservation:
    u: Px
    v: Px


@dataclass(frozen=True)
class Observation:
    camera_id: int
    session_id: str
    frame_seq: int
    setup_revision: str
    calibration_id: str
    t_exposure_ns: Ns
    t_ball_sample_ns: Ns | None
    t_spot_sample_ns: Ns | None
    t_readout_ns: Ns
    t_detected_ns: Ns
    t_sent_ns: Ns
    exposure_us: int
    analogue_gain: float
    ball: BallObservation | None
    spot: SpotObservation | None
    clock_offset_ns: int
    synced: bool
    calibration_valid: bool = True   # OQ-18 option 1: false once the camera's pose check fails (moved camera)
    profile_id: str = "VLT-CAM-1"
    schema_version: int = SCHEMA_VERSION
    type: str = "Observation"


@dataclass(frozen=True)
class CameraCalibration:
    camera_id: int
    session_id: str
    setup_revision: str
    calibration_id: str
    K: tuple[float, ...]           # 9 row-major values
    distortion: tuple[float, ...]  # (k1, k2, p1, p2, k3)
    R: tuple[float, ...]           # 9 row-major values, camera -> cube
    t_mm: tuple[Mm, Mm, Mm]        # camera optical origin in cube mm
    reprojection_error_px: float
    marker_count: int
    marker_ids: tuple[int, ...]
    profile_id: str = "VLT-CAM-1"
    schema_version: int = SCHEMA_VERSION
    type: str = "CameraCalibration"


@dataclass(frozen=True)
class Target:
    session_id: str
    setup_revision: str
    seq: int
    purpose: Purpose
    t_created_ns: Ns
    t_source_ns: Ns
    t_place_ns: Ns
    t_valid_until_ns: Ns
    position: tuple[Mm, Mm, Mm]
    velocity: tuple[float, float, float]
    acceleration: tuple[float, float, float]
    arm_epoch: int
    laser_on: bool
    schema_version: int = SCHEMA_VERSION
    type: str = "Target"


@dataclass(frozen=True)
class GalvoStatus:
    session_id: str
    setup_revision: str
    seq: int
    applied_target_seq: int | None
    t_applied_ns: Ns
    laser_on: bool
    laser_off_reason: str | None
    kill_switch_pressed: bool
    t_laser_change_ns: Ns
    synced: bool
    clock_offset_ns: int
    schema_version: int = SCHEMA_VERSION
    type: str = "GalvoStatus"


@dataclass(frozen=True)
class MonitorMessage:
    node: str
    session_id: str
    monitor_seq: int
    t_ns: Ns
    kind: str
    payload: dict[str, Any]
    schema_version: int = SCHEMA_VERSION
    type: str = "MonitorMessage"


Message = Observation | CameraCalibration | Target | GalvoStatus | MonitorMessage


class Rejected(NamedTuple):
    """Reason a decoded datagram was rejected."""

    reason: str  # 'format' | 'version' | 'field' | 'non_finite' | 'size' | 'sender'


def _is_int(v: Any) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


def _is_finite_number(v: Any) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(float(v))


def _check_all_finite(obj: Any) -> bool:
    if isinstance(obj, bool) or obj is None or isinstance(obj, str):
        return True
    if isinstance(obj, (int, float)):
        return math.isfinite(float(obj))
    if isinstance(obj, list):
        return all(_check_all_finite(x) for x in obj)
    if isinstance(obj, dict):
        return all(_check_all_finite(v) for v in obj.values())
    return False


def _parse_int64_str(v: Any) -> int | None:
    if not isinstance(v, str) or not _INT64_STR_RE.match(v):
        return None
    val = int(v)
    if val < _INT64_MIN or val > _INT64_MAX:
        return None
    return val


def _encode_int64(v: int) -> str:
    if not _is_int(v) or v < _INT64_MIN or v > _INT64_MAX:
        raise ValueError(f"int64 out of range: {v}")
    return str(v)


def _float_list(vals: Any, length: int) -> tuple[float, ...] | None:
    if not isinstance(vals, list) or len(vals) != length:
        return None
    out: list[float] = []
    for x in vals:
        if not _is_finite_number(x):
            return None
        out.append(float(x))
    return tuple(out)


class MessageCodec:
    """Encode and decode VLT JSON datagrams with strict size and schema validation."""

    def encode(self, msg: Message) -> bytes:
        if isinstance(msg, Observation):
            payload = {
                "type": "Observation",
                "schema_version": msg.schema_version,
                "profile_id": msg.profile_id,
                "camera_id": msg.camera_id,
                "session_id": msg.session_id,
                "frame_seq": msg.frame_seq,
                "setup_revision": msg.setup_revision,
                "calibration_id": msg.calibration_id,
                "t_exposure_ns": _encode_int64(msg.t_exposure_ns),
                "t_ball_sample_ns": None if msg.t_ball_sample_ns is None else _encode_int64(msg.t_ball_sample_ns),
                "t_spot_sample_ns": None if msg.t_spot_sample_ns is None else _encode_int64(msg.t_spot_sample_ns),
                "t_readout_ns": _encode_int64(msg.t_readout_ns),
                "t_detected_ns": _encode_int64(msg.t_detected_ns),
                "t_sent_ns": _encode_int64(msg.t_sent_ns),
                "exposure_us": int(msg.exposure_us),
                "analogue_gain": float(msg.analogue_gain),
                "ball": None if msg.ball is None else {
                    "u": float(msg.ball.u),
                    "v": float(msg.ball.v),
                    "radius_px": float(msg.ball.radius_px),
                },
                "spot": None if msg.spot is None else {
                    "u": float(msg.spot.u),
                    "v": float(msg.spot.v),
                },
                "clock_offset_ns": _encode_int64(msg.clock_offset_ns),
                "synced": bool(msg.synced),
                "calibration_valid": bool(msg.calibration_valid),
            }
            limit = MAX_LOOP_DATAGRAM_BYTES
        elif isinstance(msg, CameraCalibration):
            payload = {
                "type": "CameraCalibration",
                "schema_version": msg.schema_version,
                "profile_id": msg.profile_id,
                "camera_id": msg.camera_id,
                "session_id": msg.session_id,
                "setup_revision": msg.setup_revision,
                "calibration_id": msg.calibration_id,
                "K": [float(x) for x in msg.K],
                "distortion": [float(x) for x in msg.distortion],
                "R": [float(x) for x in msg.R],
                "t_mm": [float(x) for x in msg.t_mm],
                "reprojection_error_px": float(msg.reprojection_error_px),
                "marker_count": int(msg.marker_count),
                "marker_ids": [int(m) for m in msg.marker_ids],
            }
            limit = MAX_LOOP_DATAGRAM_BYTES
        elif isinstance(msg, Target):
            payload = {
                "type": "Target",
                "schema_version": msg.schema_version,
                "session_id": msg.session_id,
                "setup_revision": msg.setup_revision,
                "seq": msg.seq,
                "purpose": msg.purpose.value,
                "t_created_ns": _encode_int64(msg.t_created_ns),
                "t_source_ns": _encode_int64(msg.t_source_ns),
                "t_place_ns": _encode_int64(msg.t_place_ns),
                "t_valid_until_ns": _encode_int64(msg.t_valid_until_ns),
                "position": {"x": float(msg.position[0]), "y": float(msg.position[1]), "z": float(msg.position[2])},
                "velocity": {"vx": float(msg.velocity[0]), "vy": float(msg.velocity[1]), "vz": float(msg.velocity[2])},
                "acceleration": {
                    "ax": float(msg.acceleration[0]),
                    "ay": float(msg.acceleration[1]),
                    "az": float(msg.acceleration[2]),
                },
                "arm_epoch": int(msg.arm_epoch),
                "laser_on": bool(msg.laser_on),
            }
            limit = MAX_LOOP_DATAGRAM_BYTES
        elif isinstance(msg, GalvoStatus):
            payload = {
                "type": "GalvoStatus",
                "schema_version": msg.schema_version,
                "session_id": msg.session_id,
                "setup_revision": msg.setup_revision,
                "seq": msg.seq,
                "applied_target_seq": msg.applied_target_seq,
                "t_applied_ns": _encode_int64(msg.t_applied_ns),
                "laser_on": bool(msg.laser_on),
                "laser_off_reason": msg.laser_off_reason,
                "kill_switch_pressed": bool(msg.kill_switch_pressed),
                "t_laser_change_ns": _encode_int64(msg.t_laser_change_ns),
                "synced": bool(msg.synced),
                "clock_offset_ns": _encode_int64(msg.clock_offset_ns),
            }
            limit = MAX_LOOP_DATAGRAM_BYTES
        elif isinstance(msg, MonitorMessage):
            payload = {
                "type": "MonitorMessage",
                "schema_version": msg.schema_version,
                "node": msg.node,
                "session_id": msg.session_id,
                "monitor_seq": msg.monitor_seq,
                "t_ns": _encode_int64(msg.t_ns),
                "kind": msg.kind,
                "payload": msg.payload,
            }
            limit = MAX_MONITOR_DATAGRAM_BYTES
        else:
            raise TypeError(f"Unsupported message type: {type(msg)!r}")

        try:
            raw = json.dumps(payload, separators=(",", ":"), allow_nan=False).encode("utf-8")
        except (TypeError, ValueError) as exc:
            raise ValueError(f"Non-finite or unserializable value in {type(msg).__name__}: {exc}") from exc

        if len(raw) > limit:
            raise ValueError(f"{type(msg).__name__} exceeds datagram limit ({len(raw)} > {limit} bytes)")
        return raw

    def decode(self, data: bytes, expected: type | None = None) -> Message | Rejected:
        """Decode one datagram; never raises.

        `expected` = the one message type this receiver accepts (node loops).
        `None` = decode by the `type` field (monitoring laptop: MonitorMessages and the
        mirror stream arrive on one port, D-13).
        """
        if not isinstance(data, (bytes, bytearray)):
            return Rejected("format")
        if len(data) > MAX_MONITOR_DATAGRAM_BYTES:
            return Rejected("size")
        try:
            obj = json.loads(data.decode("utf-8"))
        except Exception:
            return Rejected("format")

        if not isinstance(obj, dict):
            return Rejected("format")
        if not _check_all_finite(obj):
            return Rejected("non_finite")

        msg_type = obj.get("type")
        if expected is None:
            expected = _BY_NAME.get(msg_type) if isinstance(msg_type, str) else None
            if expected is None:
                return Rejected("field")
        if msg_type != expected.__name__:
            return Rejected("field")
        if expected is not MonitorMessage and len(data) > MAX_LOOP_DATAGRAM_BYTES:
            return Rejected("size")
        if obj.get("schema_version") != SCHEMA_VERSION:
            return Rejected("version")

        if expected is Observation:
            return self._decode_observation(obj)
        if expected is CameraCalibration:
            return self._decode_calibration(obj)
        if expected is Target:
            return self._decode_target(obj)
        if expected is GalvoStatus:
            return self._decode_galvo_status(obj)
        if expected is MonitorMessage:
            return self._decode_monitor(obj)
        return Rejected("format")

    def _decode_observation(self, obj: dict[str, Any]) -> Observation | Rejected:
        req = {
            "type", "schema_version", "profile_id", "camera_id", "session_id",
            "frame_seq", "setup_revision", "calibration_id",
            "t_exposure_ns", "t_ball_sample_ns", "t_spot_sample_ns",
            "t_readout_ns", "t_detected_ns", "t_sent_ns",
            "exposure_us", "analogue_gain", "ball", "spot", "clock_offset_ns", "synced",
            "calibration_valid",
        }
        if set(obj.keys()) != req:
            return Rejected("field")
        if obj["profile_id"] != "VLT-CAM-1":
            return Rejected("field")
        cam_id = obj["camera_id"]
        if not _is_int(cam_id) or cam_id not in (0, 1, 2):
            return Rejected("sender")
        session_id = obj["session_id"]
        setup_rev = obj["setup_revision"]
        cal_id = obj["calibration_id"]
        if (not isinstance(session_id, str) or not _HEX32_RE.match(session_id)
                or not isinstance(setup_rev, str) or not _HEX64_RE.match(setup_rev)
                or not isinstance(cal_id, str) or not _HEX64_RE.match(cal_id)):
            return Rejected("field")
        seq = obj["frame_seq"]
        if not _is_int(seq) or seq < 0 or seq > _UINT32_MAX:
            return Rejected("field")

        t_exp = _parse_int64_str(obj["t_exposure_ns"])
        t_ro = _parse_int64_str(obj["t_readout_ns"])
        t_det = _parse_int64_str(obj["t_detected_ns"])
        t_sent = _parse_int64_str(obj["t_sent_ns"])
        clk_off = _parse_int64_str(obj["clock_offset_ns"])
        if None in (t_exp, t_ro, t_det, t_sent, clk_off):
            return Rejected("field")

        exp_us = obj["exposure_us"]
        gain = obj["analogue_gain"]
        if not _is_int(exp_us) or exp_us < 250 or exp_us > 2000:
            return Rejected("field")
        if not _is_finite_number(gain) or float(gain) < 1.0 or float(gain) > 8.0:
            return Rejected("field")
        if not isinstance(obj["synced"], bool) or not isinstance(obj["calibration_valid"], bool):
            return Rejected("field")

        raw_ball = obj["ball"]
        if raw_ball is None:
            if obj["t_ball_sample_ns"] is not None:
                return Rejected("field")
            ball = None
            t_ball = None
        else:
            if not isinstance(raw_ball, dict) or set(raw_ball.keys()) != {"u", "v", "radius_px"}:
                return Rejected("field")
            u, v, r = raw_ball["u"], raw_ball["v"], raw_ball["radius_px"]
            if not (_is_finite_number(u) and _is_finite_number(v) and _is_finite_number(r)):
                return Rejected("non_finite")
            uf, vf, rf = float(u), float(v), float(r)
            if not (0.0 <= uf <= 639.0 and 0.0 <= vf <= 479.0 and 0.0 < rf <= 320.0):
                return Rejected("field")
            t_ball = _parse_int64_str(obj["t_ball_sample_ns"])
            if t_ball is None:
                return Rejected("field")
            ball = BallObservation(uf, vf, rf)

        raw_spot = obj["spot"]
        if raw_spot is None:
            if obj["t_spot_sample_ns"] is not None:
                return Rejected("field")
            spot = None
            t_spot = None
        else:
            if not isinstance(raw_spot, dict) or set(raw_spot.keys()) != {"u", "v"}:
                return Rejected("field")
            u, v = raw_spot["u"], raw_spot["v"]
            if not (_is_finite_number(u) and _is_finite_number(v)):
                return Rejected("non_finite")
            uf, vf = float(u), float(v)
            if not (0.0 <= uf <= 639.0 and 0.0 <= vf <= 479.0):
                return Rejected("field")
            t_spot = _parse_int64_str(obj["t_spot_sample_ns"])
            if t_spot is None:
                return Rejected("field")
            spot = SpotObservation(uf, vf)

        return Observation(
            camera_id=cam_id,
            session_id=session_id,
            frame_seq=seq,
            setup_revision=setup_rev,
            calibration_id=cal_id,
            t_exposure_ns=t_exp,
            t_ball_sample_ns=t_ball,
            t_spot_sample_ns=t_spot,
            t_readout_ns=t_ro,
            t_detected_ns=t_det,
            t_sent_ns=t_sent,
            exposure_us=exp_us,
            analogue_gain=float(gain),
            ball=ball,
            spot=spot,
            clock_offset_ns=clk_off,
            synced=obj["synced"],
            calibration_valid=obj["calibration_valid"],
        )

    def _decode_calibration(self, obj: dict[str, Any]) -> CameraCalibration | Rejected:
        req = {
            "type", "schema_version", "profile_id", "camera_id", "session_id",
            "setup_revision", "calibration_id", "K", "distortion", "R", "t_mm",
            "reprojection_error_px", "marker_count", "marker_ids",
        }
        if set(obj.keys()) != req:
            return Rejected("field")
        if obj["profile_id"] != "VLT-CAM-1":
            return Rejected("field")
        cam_id = obj["camera_id"]
        if not _is_int(cam_id) or cam_id not in (0, 1, 2):
            return Rejected("sender")
        session_id = obj["session_id"]
        setup_rev = obj["setup_revision"]
        cal_id = obj["calibration_id"]
        if (not isinstance(session_id, str) or not _HEX32_RE.match(session_id)
                or not isinstance(setup_rev, str) or not _HEX64_RE.match(setup_rev)
                or not isinstance(cal_id, str) or not _HEX64_RE.match(cal_id)):
            return Rejected("field")

        K = _float_list(obj["K"], 9)
        dist = _float_list(obj["distortion"], 5)
        R = _float_list(obj["R"], 9)
        t_mm = _float_list(obj["t_mm"], 3)
        if None in (K, dist, R, t_mm):
            return Rejected("field")
        if K[0] <= 0.0 or K[4] <= 0.0:
            return Rejected("field")

        reproj = obj["reprojection_error_px"]
        if not _is_finite_number(reproj) or not (0.0 <= float(reproj) <= 0.5):
            return Rejected("field")

        mcount = obj["marker_count"]
        mids = obj["marker_ids"]
        if not _is_int(mcount) or not (_MARKER_COUNT_MIN <= mcount <= _MARKER_ID_MAX + 1):
            return Rejected("field")
        if not isinstance(mids, list) or len(mids) != mcount:
            return Rejected("field")
        if not all(_is_int(m) and 0 <= m <= _MARKER_ID_MAX for m in mids) or len(set(mids)) != mcount:
            return Rejected("field")

        return CameraCalibration(
            camera_id=cam_id,
            session_id=session_id,
            setup_revision=setup_rev,
            calibration_id=cal_id,
            K=K,
            distortion=dist,
            R=R,
            t_mm=(t_mm[0], t_mm[1], t_mm[2]),
            reprojection_error_px=float(reproj),
            marker_count=mcount,
            marker_ids=tuple(mids),
        )

    def _decode_target(self, obj: dict[str, Any]) -> Target | Rejected:
        req = {
            "type", "schema_version", "session_id", "setup_revision", "seq",
            "purpose", "t_created_ns", "t_source_ns", "t_place_ns",
            "t_valid_until_ns", "position", "velocity", "acceleration",
            "arm_epoch", "laser_on",
        }
        if set(obj.keys()) != req:
            return Rejected("field")
        if not isinstance(obj["session_id"], str) or not _HEX32_RE.match(obj["session_id"]):
            return Rejected("field")
        if not isinstance(obj["setup_revision"], str) or not _HEX64_RE.match(obj["setup_revision"]):
            return Rejected("field")
        seq = obj["seq"]
        if not _is_int(seq) or not (0 <= seq <= _UINT32_MAX):
            return Rejected("field")
        try:
            purpose = Purpose(obj["purpose"])
        except Exception:
            return Rejected("field")

        t_cr = _parse_int64_str(obj["t_created_ns"])
        t_src = _parse_int64_str(obj["t_source_ns"])
        t_pl = _parse_int64_str(obj["t_place_ns"])
        t_val = _parse_int64_str(obj["t_valid_until_ns"])
        if None in (t_cr, t_src, t_pl, t_val):
            return Rejected("field")

        pos, vel, acc = obj["position"], obj["velocity"], obj["acceleration"]
        if (not isinstance(pos, dict) or set(pos.keys()) != {"x", "y", "z"}
                or not isinstance(vel, dict) or set(vel.keys()) != {"vx", "vy", "vz"}
                or not isinstance(acc, dict) or set(acc.keys()) != {"ax", "ay", "az"}):
            return Rejected("field")
        if not all(_is_finite_number(v) for v in (*pos.values(), *vel.values(), *acc.values())):
            return Rejected("non_finite")
        arm_epoch = obj["arm_epoch"]
        if not _is_int(arm_epoch) or arm_epoch < 0 or arm_epoch > _UINT32_MAX:
            return Rejected("field")
        if not isinstance(obj["laser_on"], bool):
            return Rejected("field")

        return Target(
            session_id=obj["session_id"],
            setup_revision=obj["setup_revision"],
            seq=seq,
            purpose=purpose,
            t_created_ns=t_cr,
            t_source_ns=t_src,
            t_place_ns=t_pl,
            t_valid_until_ns=t_val,
            position=(float(pos["x"]), float(pos["y"]), float(pos["z"])),
            velocity=(float(vel["vx"]), float(vel["vy"]), float(vel["vz"])),
            acceleration=(float(acc["ax"]), float(acc["ay"]), float(acc["az"])),
            arm_epoch=arm_epoch,
            laser_on=obj["laser_on"],
        )

    def _decode_galvo_status(self, obj: dict[str, Any]) -> GalvoStatus | Rejected:
        req = {
            "type", "schema_version", "session_id", "setup_revision", "seq",
            "applied_target_seq", "t_applied_ns", "laser_on", "laser_off_reason",
            "kill_switch_pressed", "t_laser_change_ns", "synced", "clock_offset_ns",
        }
        if set(obj.keys()) != req:
            return Rejected("field")
        if not isinstance(obj["session_id"], str) or not _HEX32_RE.match(obj["session_id"]):
            return Rejected("field")
        if not isinstance(obj["setup_revision"], str) or not _HEX64_RE.match(obj["setup_revision"]):
            return Rejected("field")
        seq = obj["seq"]
        if not _is_int(seq) or not (0 <= seq <= _UINT32_MAX):
            return Rejected("field")
        app_seq = obj["applied_target_seq"]
        if app_seq is not None and (not _is_int(app_seq) or not (0 <= app_seq <= _UINT32_MAX)):
            return Rejected("field")
        t_app = _parse_int64_str(obj["t_applied_ns"])
        t_chg = _parse_int64_str(obj["t_laser_change_ns"])
        clk = _parse_int64_str(obj["clock_offset_ns"])
        if None in (t_app, t_chg, clk):
            return Rejected("field")
        off_reason = obj["laser_off_reason"]
        if off_reason is not None and off_reason not in _VALID_OFF_REASONS:
            return Rejected("field")
        if not (isinstance(obj["laser_on"], bool)
                and isinstance(obj["kill_switch_pressed"], bool)
                and isinstance(obj["synced"], bool)):
            return Rejected("field")

        return GalvoStatus(
            session_id=obj["session_id"],
            setup_revision=obj["setup_revision"],
            seq=seq,
            applied_target_seq=app_seq,
            t_applied_ns=t_app,
            laser_on=obj["laser_on"],
            laser_off_reason=off_reason,
            kill_switch_pressed=obj["kill_switch_pressed"],
            t_laser_change_ns=t_chg,
            synced=obj["synced"],
            clock_offset_ns=clk,
        )

    def _decode_monitor(self, obj: dict[str, Any]) -> MonitorMessage | Rejected:
        req = {"type", "schema_version", "node", "session_id", "monitor_seq", "t_ns", "kind", "payload"}
        if set(obj.keys()) != req:
            return Rejected("field")
        if obj["node"] not in NODES:
            return Rejected("sender")
        if not isinstance(obj["session_id"], str) or not _HEX32_RE.match(obj["session_id"]):
            return Rejected("field")
        mseq = obj["monitor_seq"]
        if not _is_int(mseq) or not (0 <= mseq <= _UINT32_MAX):
            return Rejected("field")
        t_ns = _parse_int64_str(obj["t_ns"])
        if t_ns is None:
            return Rejected("field")
        kind = obj["kind"]
        if kind not in MONITOR_KINDS or not isinstance(obj["payload"], dict):
            return Rejected("field")
        return MonitorMessage(
            node=obj["node"],
            session_id=obj["session_id"],
            monitor_seq=mseq,
            t_ns=t_ns,
            kind=kind,
            payload=obj["payload"],
        )


_BY_NAME: dict[str, type] = {
    cls.__name__: cls for cls in (Observation, CameraCalibration, Target, GalvoStatus, MonitorMessage)
}
