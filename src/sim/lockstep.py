"""Lockstep driver for node simulators and the control node on one SimClock (D-28), and an
in-memory transport with the StateLink interface (D-36, §11 *Design for testability*: network seam).

Every participant has `next_time() -> Ns` and `step(now)`. `Lockstep.run(until)` advances the
SimClock to the earliest due time and steps that participant; ties go in list order (give the
senders first, so a message sent at t is received by a step at t).
"""

from __future__ import annotations

import time
from collections import deque
from typing import Any, Callable, Protocol

from common.messages import MessageCodec
from common.sequence import SequenceTracker
from common.types import Ns
from common.udp_link import StateLink


class Participant(Protocol):
    def next_time(self) -> Ns: ...
    def step(self, now: Ns) -> None: ...


class SlotDriver:
    """Calls `step(slot, t_slot)` of a periodic node on the grid phase + k · period (as RtLoop)."""

    def __init__(self, step: Callable[[int, Ns], None], clock: Any, period_ns: int, phase_ns: int = 0) -> None:
        self._step = step
        self._period = int(period_ns)
        self._phase = int(phase_ns)
        self.slot = (clock.now() - self._phase) // self._period + 1

    def next_time(self) -> Ns:
        return self._phase + self.slot * self._period

    def step(self, now: Ns) -> None:
        self._step(self.slot, self.next_time())
        self.slot += 1


class Lockstep:
    def __init__(self, clock: Any, participants: list[Participant], realtime: bool = False) -> None:
        self.clock = clock
        self.participants = list(participants)
        self.realtime = realtime
        self.after: list[Callable[[Participant, Ns], None]] = []

    def run(self, until: Ns) -> None:
        wall0, sim0 = time.monotonic(), self.clock.now()
        while True:
            who = min(self.participants, key=lambda p: p.next_time())
            t = who.next_time()
            if t > until:
                break
            if t > self.clock.now():
                self.clock.advance(t - self.clock.now())
            if self.realtime:
                ahead = (t - sim0) / 1e9 - (time.monotonic() - wall0)
                if ahead > 0:
                    time.sleep(ahead)
            who.step(self.clock.now())
            for hook in self.after:
                hook(who, self.clock.now())


class MemorySocket:
    """The part of a UDP socket StateLink uses, on in-memory queues keyed by address."""

    def __init__(self, network: "MemoryNetwork", addr: tuple[str, int]) -> None:
        self._net, self.addr = network, addr

    def sendto(self, data: bytes, addr: tuple[str, int]) -> int:
        q = self._net.queues.get(addr)
        if q is not None:
            q.append(bytes(data))
        return len(data)

    def recv(self, _n: int) -> bytes:
        q = self._net.queues[self.addr]
        if not q:
            raise BlockingIOError
        return q.popleft()

    def close(self) -> None:
        pass


class MemoryNetwork:
    def __init__(self) -> None:
        self.queues: dict[tuple[str, int], deque[bytes]] = {}

    def link(self, addr: tuple[str, int], peers: dict[str, tuple[str, int]],
             seq: SequenceTracker | None = None) -> StateLink:
        """A StateLink on this network: same codec, drain and sequence rules, no socket."""
        self.queues.setdefault(addr, deque())
        link = StateLink.__new__(StateLink)
        link._peers = dict(peers)
        link._codec = MessageCodec()
        link._seq = seq or SequenceTracker()
        link._sock = MemorySocket(self, addr)
        link.local_addr = addr
        link.send_drops = 0
        return link
