"""Best-effort, non-blocking monitoring push and mirror stream (MonitorLink)."""

from __future__ import annotations

import queue
import socket
import threading
from typing import Any

from common.clock_status import ClockStatus
from common.config import Config
from common.messages import MessageCodec, MonitorMessage


class MonitorLink:
    """Push monitoring datagrams and mirror bytes without ever blocking the control loop."""

    def __init__(
        self,
        config: Config,
        node: str,
        clock: ClockStatus,
        session_id: str = "0" * 32,
        queue_len: int = 256,
        capture_list: list[bytes] | None = None,
    ) -> None:
        self.node = node
        self._clock = clock
        self._session_id = session_id
        self._codec = MessageCodec()
        self._monitor_seq = 0
        self.dropped: int = 0
        self.send_errors: int = 0
        self._capture_list = capture_list

        host = config.get("monitor_host")
        port = int(config.get("monitor_port", 5005))
        self._target: tuple[str, int] | None = (str(host), port) if host else None
        self._enabled = self._target is not None or self._capture_list is not None
        self._queue: queue.Queue[bytes | None] = queue.Queue(maxsize=max(1, int(queue_len)))
        self._sock: socket.socket | None = None
        self._stop = threading.Event()
        self._worker: threading.Thread | None = None

        if self._enabled:
            if self._target is not None:
                self._sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                self._sock.setblocking(False)
            self._worker = threading.Thread(target=self._run, name=f"vlt-mon-{node}", daemon=True)
            self._worker.start()

    def set_session_id(self, session_id: str) -> None:
        self._session_id = session_id

    def push(self, kind: str, payload: dict[str, Any] | bytes) -> None:
        """Enqueue a MonitorMessage or raw mirror datagram; drop and count when full."""
        if not self._enabled:
            return
        if isinstance(payload, (bytes, bytearray)):
            raw = bytes(payload)
        else:
            msg = MonitorMessage(
                node=self.node,
                session_id=self._session_id,
                monitor_seq=self._monitor_seq,
                t_ns=self._clock.now(),
                kind=kind,
                payload=payload,
            )
            self._monitor_seq = (self._monitor_seq + 1) & 0xFFFFFFFF
            try:
                raw = self._codec.encode(msg)
            except ValueError:
                self.dropped += 1
                return

        try:
            self._queue.put_nowait(raw)
        except queue.Full:
            self.dropped += 1

    def _run(self) -> None:
        while not (self._stop.is_set() and self._queue.empty()):
            try:
                raw = self._queue.get(timeout=0.05)
            except queue.Empty:
                continue
            if raw is None:
                break
            if self._capture_list is not None:
                self._capture_list.append(raw)
            if self._sock is not None and self._target is not None:
                try:
                    self._sock.sendto(raw, self._target)
                except OSError:
                    self.send_errors += 1

    def flush(self, timeout_s: float = 0.5) -> None:
        if not self._enabled:
            return
        deadline = self._clock.mono() + int(timeout_s * 1_000_000_000)
        while not self._queue.empty() and self._clock.mono() < deadline:
            threading.Event().wait(0.005)

    def close(self) -> None:
        self._stop.set()
        if self._worker is not None:
            try:
                self._queue.put_nowait(None)
            except queue.Full:
                pass
            self._worker.join(timeout=1.0)
        if self._sock is not None:
            self._sock.close()
