"""Bounded, image-free recording of the control loop (SessionRecorder) — 20-concept.v8.md §11.

F-VLT-32, NF-VLT-22 (D-55, D-56). Read back by `sim/replay.py` (`read_recording`, `replay_recording`).

The loop puts (kind, t, mono, payload bytes) into a bounded multiprocessing queue with put_nowait
(never blocks); a writer process appends length-prefixed records:

    header  struct '<4sBqqI'  magic b"VLTR", kind code, t_ns, mono_ns, payload length
    payload loop messages as their wire bytes (the real codec), everything else as compact JSON

The file is bounded by `max_bytes` (D-55: 512 MB per session); at the bound the writer appends one
`limit` record and stops. A full queue drops the record and counts it (`dropped`); a recording with
drops or a limit is marked incomplete by the reader.
"""

from __future__ import annotations

import json
import multiprocessing as mp
import queue
import struct
from pathlib import Path
from typing import Any

from common.messages import MessageCodec
from common.types import Ns

MAGIC = b"VLTR"
HEADER = struct.Struct("<4sBqqI")
KINDS = ("session", "slot", "observation", "calibration", "galvo_status", "target", "decision", "effect",
         "event", "galvo_model", "limit", "dropped")
CODE = {k: i for i, k in enumerate(KINDS)}
MESSAGE_KINDS = frozenset({"observation", "calibration", "galvo_status", "target"})
MAX_BYTES = 512 * 1024 * 1024
QUEUE_SIZE = 20_000


def encode_record(kind: str, t: Ns, mono: int, payload: bytes) -> bytes:
    return HEADER.pack(MAGIC, CODE[kind], int(t), int(mono), len(payload)) + payload


def _write(path: str, q: mp.Queue, max_bytes: int, dropped) -> None:
    written, reported, stopped = 0, 0, False
    with open(path, "ab") as fh:
        while True:
            try:
                item = q.get(timeout=0.5)
            except queue.Empty:
                item = ()
            if item is None:
                if dropped.value > reported and not stopped:
                    fh.write(encode_record("dropped", 0, 0, str(dropped.value).encode()))
                break
            if not item or stopped:
                continue
            rec = encode_record(*item)
            if written + len(rec) > max_bytes:
                fh.write(encode_record("limit", item[1], item[2], b""))
                stopped = True
            else:
                fh.write(rec)
                written += len(rec)
            fh.flush()


class SessionRecorder:
    def __init__(self, path: Path, max_bytes: int = MAX_BYTES, synchronous: bool = False) -> None:
        """`synchronous`: write in the calling process (tests, replay tools); never on the live loop."""
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._codec = MessageCodec()
        self.dropped = 0
        self._sync = synchronous
        if synchronous:
            self._fh = open(self.path, "ab")
            self._written, self._max, self._stopped = 0, max_bytes, False
            return
        ctx = mp.get_context("spawn")
        self._q: mp.Queue = ctx.Queue(QUEUE_SIZE)
        self._dropped = ctx.Value("i", 0)
        self._proc = ctx.Process(target=_write, args=(str(self.path), self._q, max_bytes, self._dropped), daemon=True)
        self._proc.start()

    def record(self, kind: str, t: Ns, obj: object, mono: int = 0) -> None:
        """Never blocks. Messages as wire bytes, dicts as JSON, bytes as they are."""
        if isinstance(obj, (bytes, bytearray)):
            payload = bytes(obj)
        elif kind in MESSAGE_KINDS:
            payload = self._codec.encode(obj)
        else:
            payload = json.dumps(obj, separators=(",", ":"), default=str).encode("utf-8")
        if self._sync:
            if self._stopped:
                return
            rec = encode_record(kind, t, mono, payload)
            if self._written + len(rec) > self._max:
                self._fh.write(encode_record("limit", t, mono, b""))
                self._stopped = True
                return
            self._fh.write(rec)
            self._written += len(rec)
            return
        try:
            self._q.put_nowait((kind, t, mono, payload))
        except queue.Full:
            self.dropped += 1
            with self._dropped.get_lock():
                self._dropped.value += 1

    def close(self) -> None:
        if self._sync:
            if self.dropped:
                self._fh.write(encode_record("dropped", 0, 0, str(self.dropped).encode()))
            self._fh.close()
            return
        self._q.put(None)
        self._proc.join(timeout=10)


def read_records(path: Path) -> list[tuple[str, Ns, int, bytes]]:
    """All records of a recording; ValueError on a damaged file (a truncated tail is dropped)."""
    data = Path(path).read_bytes()
    out, i = [], 0
    while i + HEADER.size <= len(data):
        magic, code, t, mono, n = HEADER.unpack_from(data, i)
        if magic != MAGIC or code >= len(KINDS):
            raise ValueError(f"damaged recording at byte {i}")
        i += HEADER.size
        if i + n > len(data):
            break
        out.append((KINDS[code], t, mono, data[i:i + n]))
        i += n
    return out


def payload_json(payload: bytes) -> Any:
    return json.loads(payload.decode("utf-8"))
