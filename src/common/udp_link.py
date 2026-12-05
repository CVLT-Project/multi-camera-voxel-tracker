"""State-message channel on one UDP socket (StateLink): non-blocking send, drain-latest receive.

One link carries one message type (D-1): a receiver of several types (the control node:
Observation and CameraCalibration) binds one link per type, each on its own port, and the
links share one SequenceTracker so a CameraCalibration is checked against the session the
sender's Observations adopted (D-2).
"""

from __future__ import annotations

import socket
from collections import Counter
from typing import NamedTuple

from common.messages import (
    CameraCalibration,
    GalvoStatus,
    Message,
    MessageCodec,
    MonitorMessage,
    Observation,
    Rejected,
    Target,
)
from common.sequence import SequenceTracker, Verdict
from common.types import Ns

_REJECT_REASON = {Verdict.DUPLICATE: "duplicate", Verdict.OLDER: "older", Verdict.INVALID: "invalid_seq"}


class DrainResult(NamedTuple):
    latest: dict[str, Message]     # sender → newest valid message of this drain
    rejected: Counter[str]         # reason → count
    new_sessions: list[str]        # senders whose session changed (reported, never permission to re-arm)


def sender_of(msg: Message) -> str:
    if isinstance(msg, (Observation, CameraCalibration)):
        return f"camera{msg.camera_id}"
    if isinstance(msg, Target):
        return "control"
    if isinstance(msg, GalvoStatus):
        return "galvo"
    return msg.node


def _seq_of(msg: Message) -> int:
    if isinstance(msg, Observation):
        return msg.frame_seq
    if isinstance(msg, MonitorMessage):
        return msg.monitor_seq
    return msg.seq


class StateLink:
    def __init__(
        self,
        bind: tuple[str, int],
        peers: dict[str, tuple[str, int]],
        codec: MessageCodec,
        seq: SequenceTracker,
        rcvbuf_bytes: int = 65536,
    ) -> None:
        self._peers = dict(peers)
        self._codec = codec
        self._seq = seq
        self._sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self._sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, int(rcvbuf_bytes))
        self._sock.bind(bind)
        self._sock.setblocking(False)
        self.local_addr: tuple[str, int] = self._sock.getsockname()
        self.send_drops = 0

    def send(self, peer: str, msg: Message) -> bool:
        """Send without blocking; False = dropped (unknown peer, too large, socket buffer full)."""
        addr = self._peers.get(peer)
        try:
            if addr is None:
                raise OSError("unknown peer")
            self._sock.sendto(self._codec.encode(msg), addr)
            return True
        except (OSError, ValueError):
            self.send_drops += 1
            return False

    def drain(self, expected: type, now: Ns) -> DrainResult:
        """Read every pending datagram; keep only the newest valid one per sender.

        `now` is part of the interface for the receivers' age checks, which are done by
        ValidityGate / TargetGuard on the returned messages, not here.
        """
        latest: dict[str, Message] = {}
        rejected: Counter[str] = Counter()
        new_sessions: list[str] = []
        while True:
            try:
                data = self._sock.recv(65535)
            except (BlockingIOError, InterruptedError):
                break
            msg = self._codec.decode(data, expected)
            if isinstance(msg, Rejected):
                rejected[msg.reason] += 1
                continue
            sender = sender_of(msg)
            if isinstance(msg, CameraCalibration):          # no sequence number: bind to the session (D-2)
                known = self._seq.session_of(sender)
                if known is not None and known != msg.session_id:
                    rejected["session"] += 1
                else:
                    latest[sender] = msg
                continue
            verdict = self._seq.check(sender, msg.session_id, _seq_of(msg))
            if verdict is Verdict.NEW_SESSION:
                new_sessions.append(sender)
                latest[sender] = msg
            elif verdict is Verdict.NEWER:
                latest[sender] = msg
            else:
                rejected[_REJECT_REASON[verdict]] += 1
        return DrainResult(latest, rejected, new_sessions)

    def close(self) -> None:
        self._sock.close()
