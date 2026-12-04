"""Per-sender session adoption and uint32 wrap-safe sequence ordering (SequenceTracker)."""

from __future__ import annotations

from enum import Enum

_UINT32_MOD = 1 << 32
_HALF_RANGE = 1 << 31


class Verdict(Enum):
    NEWER = "NEWER"
    NEW_SESSION = "NEW_SESSION"
    DUPLICATE = "DUPLICATE"
    OLDER = "OLDER"
    INVALID = "INVALID"


class SequenceTracker:
    """Track the latest session and uint32 sequence number per sender."""

    def __init__(self) -> None:
        self._state: dict[str, tuple[str, int]] = {}

    def check(self, sender: str, session_id: str, seq: int) -> Verdict:
        """Validate (session_id, seq) for sender; update state only on NEWER or NEW_SESSION."""
        if not sender or not session_id or isinstance(seq, bool) or not isinstance(seq, int):
            return Verdict.INVALID
        if seq < 0 or seq >= _UINT32_MOD:
            return Verdict.INVALID

        prev = self._state.get(sender)
        if prev is None or prev[0] != session_id:
            self._state[sender] = (session_id, seq)
            return Verdict.NEW_SESSION

        last_seq = prev[1]
        if seq == last_seq:
            return Verdict.DUPLICATE

        diff = (seq - last_seq) % _UINT32_MOD
        if 0 < diff < _HALF_RANGE:
            self._state[sender] = (session_id, seq)
            return Verdict.NEWER
        if diff == _HALF_RANGE:
            return Verdict.INVALID
        return Verdict.OLDER

    def session_of(self, sender: str) -> str | None:
        prev = self._state.get(sender)
        return None if prev is None else prev[0]
