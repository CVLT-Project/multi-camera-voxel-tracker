"""Shared clock, local monotonic clock and PTP sync state (ClockStatus).

The shared clock is CLOCK_REALTIME, disciplined by ptp4l (grandmaster = control node,
ADR-VLT-002). A helper process keeps one `pmc` running in interactive mode (management
socket stays open), asks it every 20 ms for the offset and port state, and publishes the
result in shared memory. The loop process only reads that memory: `sync()` never blocks
and no thread runs in the loop process (D-3, §12 NF-VLT-33).

The node runs as an unprivileged user (`vlt`). `pmc` therefore asks ptp4l's read-only
management socket (GET only, open to every user) and binds its own socket in the service's
runtime directory instead of its root-only default `/var/run/pmc.<pid>`.
"""

from __future__ import annotations

import multiprocessing as mp
import os
import re
import select
import subprocess
import tempfile
import time
from typing import NamedTuple

from common.types import MonoNs, Ns

PTP4L_RO_SOCKET = "/var/run/ptp4lro"      # ptp4l's read-only management socket (linuxptp >= 3.1)
PMC_SOCKET = "{pmc_socket}"                # replaced by pmc_socket_path() in the helper process
PMC_COMMAND = ("pmc", "-u", "-b", "0", "-s", PTP4L_RO_SOCKET, "-i", PMC_SOCKET)
_QUERY = b"GET TIME_STATUS_NP\nGET PORT_DATA_SET\n"
_OFFSET_RE = re.compile(r"master_offset\s+(-?\d+)")
_GM_RE = re.compile(r"gmPresent\s+(true|false)")
_PORT_RE = re.compile(r"portState\s+(\w+)")

# shared-memory layout (int64): write counter (odd while writing), offset, locked, poll time
_VERSION, _OFFSET, _LOCKED, _POLL_MONO = range(4)


class SyncState(NamedTuple):
    synced: bool
    offset_ns: int
    status_age_ns: int


def _mono() -> MonoNs:
    return time.clock_gettime_ns(time.CLOCK_MONOTONIC_RAW)


def parse_pmc(text: str) -> tuple[int, bool] | None:
    """(offset_ns, locked) from one TIME_STATUS_NP + PORT_DATA_SET answer, or None if incomplete.

    Locked: a slave port with a grandmaster present, or the grandmaster itself (port MASTER).
    """
    off, gm, port = _OFFSET_RE.search(text), _GM_RE.search(text), _PORT_RE.search(text)
    if off is None or gm is None or port is None:
        return None
    state = port.group(1)
    locked = (state == "SLAVE" and gm.group(1) == "true") or state == "MASTER"
    return int(off.group(1)), locked


def _publish(shm, offset_ns: int, locked: bool) -> None:
    shm[_VERSION] += 1
    shm[_OFFSET] = offset_ns
    shm[_LOCKED] = int(locked)
    shm[_POLL_MONO] = _mono()
    shm[_VERSION] += 1


def pmc_socket_path(pid: int | None = None) -> str:
    """Where `pmc` binds its own socket: the systemd runtime directory of the service
    (`RuntimeDirectory=vlt` sets $RUNTIME_DIRECTORY), else the temp directory."""
    base = os.environ.get("RUNTIME_DIRECTORY", "").split(":")[0] or tempfile.gettempdir()
    return os.path.join(base, f"vlt-pmc.{os.getpid() if pid is None else pid}")


def resolve_command(cmd: tuple[str, ...], pid: int | None = None) -> tuple[tuple[str, ...], str | None]:
    """`cmd` with PMC_SOCKET replaced, and that socket path (None if `cmd` has no placeholder)."""
    if PMC_SOCKET not in cmd:
        return tuple(cmd), None
    sock = pmc_socket_path(pid)
    return tuple(sock if a == PMC_SOCKET else a for a in cmd), sock


def _remove(path: str | None) -> None:
    if path is not None:
        try:
            os.unlink(path)
        except OSError:
            pass


def _poll(cmd: tuple[str, ...], shm, period_s: float, stop) -> None:
    """Helper process: keep `pmc` alive, query it every period, publish complete answers."""
    cmd, sock = resolve_command(cmd)
    pmc = None
    while not stop.is_set():
        t_next = time.monotonic() + period_s
        if pmc is None or pmc.poll() is not None:
            _remove(sock)                   # left behind by a killed pmc: bind would fail
            try:
                pmc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                       stderr=subprocess.DEVNULL, bufsize=0)
            except OSError:
                pmc = None
                stop.wait(period_s)
                continue
        try:
            pmc.stdin.write(_QUERY)
            text = b""
            deadline = time.monotonic() + period_s * 0.75
            while b"portState" not in text or b"gmPresent" not in text:
                left = deadline - time.monotonic()
                if left <= 0 or not select.select([pmc.stdout], [], [], left)[0]:
                    break
                chunk = os.read(pmc.stdout.fileno(), 65536)
                if not chunk:
                    break
                text += chunk
            parsed = parse_pmc(text.decode(errors="replace"))
            if parsed is not None:          # no answer → no update → the status ages out
                _publish(shm, *parsed)
        except OSError:
            pmc.kill()
            pmc = None
        stop.wait(max(0.0, t_next - time.monotonic()))
    if pmc is not None:
        pmc.kill()
        pmc.wait()
    _remove(sock)


class ClockStatus:
    def __init__(self, sync_limit_ns: int = 500_000, status_max_age_ns: int = 100_000_000) -> None:
        self._sync_limit_ns = int(sync_limit_ns)
        self._status_max_age_ns = int(status_max_age_ns)
        self._shm = mp.Array("q", 4, lock=False)      # zeroed: never polled → status infinitely old
        self._stop = mp.Event()
        self._proc: mp.Process | None = None

    def start(self, cmd: tuple[str, ...] = PMC_COMMAND, period_s: float = 0.02) -> None:
        """Start the helper process (once per node, at start-up)."""
        if self._proc is not None:
            return
        self._proc = mp.Process(target=_poll, args=(tuple(cmd), self._shm, period_s, self._stop),
                                name="vlt-ptp-poll", daemon=True)
        self._proc.start()

    def stop(self) -> None:
        if self._proc is not None:
            self._stop.set()
            self._proc.join(timeout=2.0)
            self._proc = None

    def now(self) -> Ns:
        """Shared clock."""
        return time.clock_gettime_ns(time.CLOCK_REALTIME)

    def mono(self) -> MonoNs:
        """Local monotonic clock, never corrected — for local timeouts only."""
        return _mono()

    def boottime(self) -> int:
        """Local CLOCK_BOOTTIME — the clock of libcamera's SensorTimestamp (camera node, FrameSource).

        Read next to now() to map a sensor timestamp to the shared clock; never used for timeouts.
        """
        return time.clock_gettime_ns(time.CLOCK_BOOTTIME)

    def sync(self) -> SyncState:
        """Read the last published status; never blocks (a torn read is retried, then reported unsynced)."""
        shm = self._shm
        for _ in range(3):
            v1 = shm[_VERSION]
            offset, locked, polled = shm[_OFFSET], shm[_LOCKED], shm[_POLL_MONO]
            if v1 % 2 == 0 and shm[_VERSION] == v1:
                break
        else:
            return SyncState(False, 0, self._status_max_age_ns + 1)
        if polled == 0:
            return SyncState(False, 0, self._status_max_age_ns + 1)
        age = max(0, _mono() - polled)
        synced = bool(locked) and abs(offset) <= self._sync_limit_ns and age <= self._status_max_age_ns
        return SyncState(synced, offset, age)
