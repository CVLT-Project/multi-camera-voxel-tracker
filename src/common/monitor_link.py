"""Best-effort push to the monitoring laptop (MonitorLink, NF-VLT-6/7/8, F-VLT-40).

The loop calls push(): rate limits are applied on the spot (status ≤ 20 Hz, images ≤
monitor_image_rate_hz and ≤ 40 kB base64), then the item goes into a bounded queue with
put_nowait — full queue → dropped and counted. A sender process encodes the MonitorMessages,
numbers them (monitor_seq), sends them with a non-blocking socket, ignores and counts send
errors, and every second sends the diagnostics summary: the node state from its last status,
the last 20 events and the event counts since start, so a laptop that connects late sees them
(F-VLT-40). Mirror datagrams (the node's encoded loop messages) are sent unchanged.
Without monitor_host nothing is started. Nothing is ever received from the laptop.
"""

from __future__ import annotations

import multiprocessing as mp
import queue
import socket
import time
from collections import Counter, deque
from typing import Any

from common.config import Config
from common.messages import MONITOR_KINDS, MessageCodec, MonitorMessage

STATUS_MIN_INTERVAL_NS = 50_000_000          # ≤ 20 Hz
IMAGE_B64_MAX = 40_000                       # §11 MonitorLink: ≤ 40 kB base64
RECENT_MAX = 20
STATE_KEYS = ("mode", "armed", "latch", "kill_switch_pressed", "not_armed_reason", "calibrated", "pose_ok")


def _send(addr: tuple[str, int], node: str, session_id: str, q: mp.Queue, send_errors,
          diagnostics_period_s: float) -> None:
    """Sender process."""
    codec = MessageCodec()
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setblocking(False)
    seq = 0
    recent: deque[dict[str, Any]] = deque(maxlen=RECENT_MAX)
    counts: Counter[str] = Counter()
    state: dict[str, Any] = {}
    last_t_ns = 0                 # the sender has no clock of its own: diagnostics carry the last push time
    next_diag = time.monotonic() + diagnostics_period_s

    def send(data: bytes) -> None:
        try:
            sock.sendto(data, addr)
        except OSError:
            send_errors.value += 1

    def send_message(kind: str, t_ns: int, payload: dict[str, Any]) -> None:
        nonlocal seq
        msg = MonitorMessage(node=node, session_id=session_id, monitor_seq=seq, t_ns=t_ns, kind=kind,
                             payload=payload)
        seq = (seq + 1) & 0xFFFFFFFF
        try:
            send(codec.encode(msg))
        except ValueError:                    # too large or not encodable
            send_errors.value += 1

    while True:
        try:
            item = q.get(timeout=max(0.0, next_diag - time.monotonic()))
        except queue.Empty:
            item = ()
        if item is None:
            break
        if item and item[0] == "mirror":
            send(item[1])
        elif item:
            _, kind, t_ns, payload = item
            last_t_ns = t_ns
            if kind == "event":
                counts[str(payload.get("name"))] += 1
                recent.append({"t_ns": str(t_ns), "name": payload.get("name"), "reason": payload.get("reason")})
            elif kind == "status":
                state = {k: payload[k] for k in STATE_KEYS if k in payload}
            send_message(kind, t_ns, payload)
        if time.monotonic() >= next_diag:
            next_diag += diagnostics_period_s
            send_message("diagnostics", last_t_ns,
                         {"state": state, "recent": list(recent), "counts": dict(counts)})
    sock.close()


class MonitorLink:
    def __init__(self, config: Config, node: str, clock, session_id: str, queue_len: int = 256,
                 diagnostics_period_s: float = 1.0) -> None:
        self._clock = clock
        self.dropped: Counter[str] = Counter()          # loop side: rate, size, queue_full, kind
        self._image_interval_ns = (int(1e9 / config.get("monitor_image_rate_hz"))
                                   if config.get("monitor_image_rate_hz") > 0 else None)
        self._last_status = self._last_image = None
        self._send_errors = mp.Value("q", 0, lock=False)
        self._proc: mp.Process | None = None
        addr = config.get("monitor_host")
        if addr is None:
            return
        self._queue: mp.Queue = mp.Queue(maxsize=queue_len)
        self._proc = mp.Process(target=_send, name="vlt-monitor-link", daemon=True,
                                args=(addr, node, session_id, self._queue, self._send_errors,
                                      diagnostics_period_s))
        self._proc.start()

    @property
    def send_errors(self) -> int:
        return self._send_errors.value

    def push(self, kind: str, payload: dict[str, Any] | bytes) -> None:
        """Never blocks. `payload` bytes = a mirror datagram, sent unchanged (kind is ignored)."""
        if self._proc is None:
            return
        if isinstance(payload, (bytes, bytearray)):
            item: tuple = ("mirror", bytes(payload))
        else:
            if kind not in MONITOR_KINDS or kind == "diagnostics":
                self.dropped["kind"] += 1
                return
            mono = self._clock.mono()
            if kind == "status":
                if self._last_status is not None and mono - self._last_status < STATUS_MIN_INTERVAL_NS:
                    self.dropped["rate"] += 1
                    return
                self._last_status = mono
            elif kind == "image":
                if self._image_interval_ns is None or (
                        self._last_image is not None and mono - self._last_image < self._image_interval_ns):
                    self.dropped["rate"] += 1
                    return
                if len(payload.get("jpeg_b64", "")) > IMAGE_B64_MAX:
                    self.dropped["size"] += 1
                    return
                self._last_image = mono
            item = ("msg", kind, self._clock.now(), payload)
        try:
            self._queue.put_nowait(item)
        except queue.Full:
            self.dropped["queue_full"] += 1

    def close(self, timeout_s: float = 2.0) -> None:
        if self._proc is None:
            return
        try:
            self._queue.put(None, timeout=timeout_s)
        except queue.Full:
            pass
        self._proc.join(timeout_s)
        if self._proc.is_alive():
            self._proc.terminate()
            self._proc.join()
