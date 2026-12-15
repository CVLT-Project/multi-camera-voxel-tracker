"""ClockStatus: ptp4l status through a helper process (F-VLT-18, F-VLT-20, F-VLT-22, NF-VLT-24)."""

import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

from common import clock_status
from common.clock_status import ClockStatus, parse_pmc

DATA = Path(__file__).parent / "data"
PMC = DATA / "pmc"


def answer(case: str) -> str:
    return "".join((PMC / case / f).read_text() for f in ("TIME_STATUS_NP", "PORT_DATA_SET"))


class ParsePmcTest(unittest.TestCase):
    def test_parse_pmc(self) -> None:
        self.assertEqual(parse_pmc(answer("slave_locked")), (-41250, True))
        self.assertEqual(parse_pmc(answer("uncalibrated")), (-41250, False))
        self.assertEqual(parse_pmc(answer("no_gm")), (-41250, False))
        self.assertEqual(parse_pmc(answer("grandmaster")), (0, True))
        self.assertIsNone(parse_pmc((PMC / "slave_locked" / "TIME_STATUS_NP").read_text()))  # half an answer
        self.assertIsNone(parse_pmc("garbage"))


class PmcCommandTest(unittest.TestCase):
    """The node runs as user vlt: pmc must not touch the root-only parts of /var/run."""

    def test_default_command_uses_the_read_only_socket(self) -> None:
        cmd = clock_status.PMC_COMMAND
        self.assertEqual(cmd[cmd.index("-s") + 1], "/var/run/ptp4lro")
        self.assertEqual(cmd[cmd.index("-i") + 1], clock_status.PMC_SOCKET)

    def test_own_socket_in_the_runtime_directory(self) -> None:
        old = os.environ.get("RUNTIME_DIRECTORY")
        try:
            os.environ["RUNTIME_DIRECTORY"] = os.path.join("run", "vlt")
            cmd, sock = clock_status.resolve_command(clock_status.PMC_COMMAND, pid=42)
            self.assertEqual(sock, os.path.join("run", "vlt", "vlt-pmc.42"))
            self.assertEqual(cmd[cmd.index("-i") + 1], sock)
            self.assertNotIn(clock_status.PMC_SOCKET, cmd)
            del os.environ["RUNTIME_DIRECTORY"]                        # started by hand: temp dir
            self.assertEqual(clock_status.pmc_socket_path(7), os.path.join(tempfile.gettempdir(), "vlt-pmc.7"))
        finally:
            if old is None:
                os.environ.pop("RUNTIME_DIRECTORY", None)
            else:
                os.environ["RUNTIME_DIRECTORY"] = old

    def test_command_without_placeholder_unchanged(self) -> None:
        fake = ("python", "fake_pmc.py", "case")
        self.assertEqual(clock_status.resolve_command(fake), (fake, None))


class SyncRuleTest(unittest.TestCase):
    """The rule on the shared memory, without a helper process."""

    def setUp(self) -> None:
        self.clock = ClockStatus()

    def publish(self, offset_ns: int, locked: bool, age_ns: int) -> None:
        clock_status._publish(self.clock._shm, offset_ns, locked)
        self.clock._shm[clock_status._POLL_MONO] = clock_status._mono() - age_ns

    def test_never_polled_is_unsynced(self) -> None:
        self.assertFalse(self.clock.sync().synced)

    def test_sync_rule(self) -> None:
        self.publish(400_000, True, 50_000_000)
        self.assertTrue(self.clock.sync().synced)
        self.publish(-600_000, True, 0)
        self.assertFalse(self.clock.sync().synced)
        self.assertEqual(self.clock.sync().offset_ns, -600_000)
        self.publish(0, True, 120_000_000)
        self.assertFalse(self.clock.sync().synced)
        self.publish(0, False, 0)
        self.assertFalse(self.clock.sync().synced)

    def test_torn_read_reports_unsynced(self) -> None:
        self.publish(0, True, 0)
        self.clock._shm[clock_status._VERSION] += 1          # writer "in the middle"
        self.assertFalse(self.clock.sync().synced)

    def test_clocks(self) -> None:
        self.assertLess(abs(self.clock.now() - time.time_ns()), 50_000_000)
        a = self.clock.mono()
        self.assertGreaterEqual(self.clock.mono(), a)
        b = self.clock.boottime()                 # CLOCK_BOOTTIME: monotonic, ≥ CLOCK_MONOTONIC_RAW
        self.assertGreaterEqual(self.clock.boottime(), b)
        self.assertGreaterEqual(b, a)


class PollerProcessTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.case = Path(self.tmp.name) / "case"
        self.case.write_text(str(PMC / "slave_locked"))
        self.clock = ClockStatus(status_max_age_ns=100_000_000)
        self.clock.start(cmd=(sys.executable, str(DATA / "fake_pmc.py"), str(self.case)))

    def tearDown(self) -> None:
        self.clock.stop()
        self.tmp.cleanup()

    def wait_for(self, synced: bool, timeout_s: float) -> float:
        t0 = time.monotonic()
        while time.monotonic() - t0 < timeout_s:
            if self.clock.sync().synced == synced:
                return time.monotonic() - t0
            time.sleep(0.005)
        self.fail(f"not synced={synced} within {timeout_s} s")

    def test_poller_process(self) -> None:
        self.wait_for(True, 3.0)                          # includes process and interpreter start
        self.assertEqual(self.clock.sync().offset_ns, -41250)
        t0 = time.perf_counter_ns()
        for _ in range(1000):
            self.clock.sync()
        self.assertLess((time.perf_counter_ns() - t0) / 1000, 1_000_000)   # < 1 ms per read
        self.case.write_text(str(PMC / "missing"))       # pmc stops answering
        self.wait_for(False, 0.5)                         # age limit 100 ms + one poll
        self.case.write_text(str(PMC / "uncalibrated"))
        time.sleep(0.1)
        self.assertFalse(self.clock.sync().synced)
        self.case.write_text(str(PMC / "slave_locked"))
        self.wait_for(True, 0.5)


if __name__ == "__main__":
    unittest.main()
