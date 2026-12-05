"""Per-sender session adoption and uint32 wrap-safe sequence order (SequenceTracker).

n is newer than last iff 0 < (n − last) mod 2³² < 2³¹; equal = duplicate; half range = invalid.
A new session is adopted and reported, never treated as permission to re-arm. A session a
sender has left is retired: its late datagrams are OLDER, so a message from before the
sender's restart cannot replace a newer one (F-VLT-23, D-14).
"""

from __future__ import annotations

from collections import deque
from enum import Enum

_UINT32_MOD = 1 << 32
_HALF_RANGE = 1 << 31
_RETIRED_MAX = 8          # restarts remembered per sender; bounds memory


class Verdict(Enum):
    NEWER = "NEWER"
    NEW_SESSION = "NEW_SESSION"
    DUPLICATE = "DUPLICATE"
    OLDER = "OLDER"
    INVALID = "INVALID"


class SequenceTracker:
    def __init__(self) -> None:
        self._state: dict[str, tuple[str, int]] = {}
        self._retired: dict[str, deque[str]] = {}

    def check(self, sender: str, session_id: str, seq: int) -> Verdict:
        """State is updated only on NEWER / NEW_SESSION."""
        if not sender or not session_id or isinstance(seq, bool) or not isinstance(seq, int):
            return Verdict.INVALID
        if not 0 <= seq < _UINT32_MOD:
            return Verdict.INVALID

        prev = self._state.get(sender)
        if prev is None or prev[0] != session_id:
            retired = self._retired.setdefault(sender, deque(maxlen=_RETIRED_MAX))
            if session_id in retired:
                return Verdict.OLDER
            if prev is not None:
                retired.append(prev[0])
            self._state[sender] = (session_id, seq)
            return Verdict.NEW_SESSION

        diff = (seq - prev[1]) % _UINT32_MOD
        if diff == 0:
            return Verdict.DUPLICATE
        if diff < _HALF_RANGE:
            self._state[sender] = (session_id, seq)
            return Verdict.NEWER
        if diff == _HALF_RANGE:
            return Verdict.INVALID
        return Verdict.OLDER

    def session_of(self, sender: str) -> str | None:
        prev = self._state.get(sender)
        return None if prev is None else prev[0]
