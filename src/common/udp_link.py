"""Non-blocking UDP state-message channel with drain-latest semantics (StateLink)."""

from __future__ import annotations

import socket
from collections import Counter
from typing import Any, NamedTuple

from common.messages import (
    CameraCalibration,
    GalvoStatus,
    Message,
    MessageCodec,
    Observation,
    Rejected,
    Target,
)
from common.sequence import SequenceTracker, Verdict
from common.types import Ns


class DrainResult(NamedTuple):
    latest: dict[str, Any]
    rejected: Counter[str]
    new_sessions: list[str]


def _sender_key(msg: Message) -> str:
    if isinstance(msg, (Observation, CameraCalibration)):
        return f"camera{msg.camera_id}"
    if isinstance(msg, Target):
        return "control"
    if isinstance(msg, GalvoStatus):
        return "galvo"
    return msg.node


class StateLink:
    """UDP unicast state-message link: non-blocking send and drain-latest receive."""

    def __init__(
        self,
        bind: tuple[str, int],
        peers: dict[str, tuple[str, int]],
        codec: MessageCodec,
        seq: SequenceTracker,
        rcvbuf_bytes: int = 8192,
    ) -> None:
        self._peers = dict(peers)
        self._codec = codec
        self._seq = seq
        self._sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self._sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        if rcvbuf_bytes > 0:
            try:
                self._sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, int(rcvbuf_bytes))
            except OSError:
                pass
        self._sock.bind(bind)
        self._sock.setblocking(False)
        self.local_addr: tuple[str, int] = self._sock.getsockname()
        self.send_drops: int = 0

    def send(self, peer: str, msg: Message) -> bool:
        """Encode and send a state message without blocking; False if dropped."""
        addr = self._peers.get(peer)
        if addr is None:
            self.send_drops += 1
            return False
        try:
            raw = self._codec.encode(msg)
            self._sock.sendto(raw, addr)
            return True
        except (BlockingIOError, OSError, ValueError):
            self.send_drops += 1
            return False

    def drain(self, expected: type, now: Ns) -> DrainResult:
        """Read all queued UDP datagrams and keep only the newest valid message per sender."""
        del now  # freshness checks happen in receiver ValidityGate / TargetGuard
        latest: dict[str, Any] = {}
        rejected: Counter[str] = Counter()
        new_sessions: list[str] = []

        while True:
            try:
                raw, _addr = self._sock.recvfrom(65535)
            except (BlockingIOError, InterruptedError):
                break
            except OSError:
                break

            decoded = self._codec.decode(raw, expected)
            if isinstance(decoded, Rejected):
                rejected[decoded.reason] += 1
                continue

            sender = _sender_key(decoded)
            if hasattr(decoded, "frame_seq"):
                seq_num = decoded.frame_seq
            elif hasattr(decoded, "seq"):
                seq_num = decoded.seq
            elif hasattr(decoded, "monitor_seq"):
                seq_num = decoded.monitor_seq
            else:
                seq_num = 0

            if isinstance(decoded, CameraCalibration):
                # CameraCalibration repeats the latest calibration every 500 ms without a seq counter;
                # only verify session or accept latest per camera_id.
                latest[sender] = decoded
                continue

            verdict = self._seq.check(sender, decoded.session_id, seq_num)
            if verdict is Verdict.NEW_SESSION:
                new_sessions.append(sender)
                latest[sender] = decoded
            elif verdict is Verdict.NEWER:
                latest[sender] = decoded
            elif verdict is Verdict.DUPLICATE:
                rejected["duplicate"] += 1
            elif verdict is Verdict.OLDER:
                rejected["older"] += 1
            else:
                rejected["invalid_seq"] += 1

        return DrainResult(latest=latest, rejected=rejected, new_sessions=new_sessions)

    def close(self) -> None:
        self._sock.close()
