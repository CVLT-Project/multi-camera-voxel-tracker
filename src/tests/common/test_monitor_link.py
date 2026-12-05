"""MonitorLink: best-effort push to the laptop (F-VLT-34, F-VLT-40, NF-VLT-6/7/8, mirror stream §11.7)."""

import os
import signal
import socket
import time
import tomllib
import unittest
from pathlib import Path

from common.config import Config
from common.messages import MessageCodec, MonitorMessage, Target
from common.monitor_link import MonitorLink
from common.sim_clock import SimClock
from tests.common import fixtures as fx

VALID = Path(__file__).parent / "data" / "config_valid.toml"
SESSION = "ab" * 16


def config(monitor_host: str | None, **keys) -> Config:
    data = tomllib.loads(VALID.read_text())
    data.pop("monitor_host")
    if monitor_host:
        data["monitor_host"] = monitor_host
    data.update(keys)
    return Config.parse(data, "control")


class MonitorLinkTest(unittest.TestCase):
    def setUp(self) -> None:
        self.laptop = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.laptop.bind(("127.0.0.1", 0))
        self.laptop.settimeout(2.0)
        self.clock = SimClock(t0=5_000_000_000)
        self.codec = MessageCodec()
        self.links: list[MonitorLink] = []

    def tearDown(self) -> None:
        for link in self.links:
            link.close()
        self.laptop.close()

    def link(self, diagnostics_period_s: float = 60.0, **keys) -> MonitorLink:
        port = self.laptop.getsockname()[1]
        link = MonitorLink(config(f"127.0.0.1:{port}", **keys), "control", self.clock, SESSION,
                           diagnostics_period_s=diagnostics_period_s)
        self.links.append(link)
        return link

    def receive(self, n: int) -> list[bytes]:
        return [self.laptop.recv(65535) for _ in range(n)]

    def quiet(self) -> list[bytes]:
        """Everything that arrives until the socket is quiet for 0.2 s."""
        self.laptop.settimeout(0.2)
        got = []
        try:
            while True:
                got.append(self.laptop.recv(65535))
        except TimeoutError:
            return got

    def test_push_sends_monitor_message(self) -> None:
        link = self.link()
        link.push("status", {"mode": "IDLE"})
        self.clock.advance(60_000_000)
        link.push("event", {"name": "arm", "reason": None})
        msgs = [self.codec.decode(d, MonitorMessage) for d in self.receive(2)]
        self.assertEqual([(m.kind, m.monitor_seq, m.node, m.session_id) for m in msgs],
                         [("status", 0, "control", SESSION), ("event", 1, "control", SESSION)])
        self.assertEqual(msgs[0].t_ns, 5_000_000_000)
        self.assertEqual(msgs[0].payload, {"mode": "IDLE"})

    def test_mirror_bytes_identical(self) -> None:
        link = self.link()
        target = self.codec.encode(self.codec.decode(fx.raw(fx.TARGET), Target))
        link.push("mirror", target)
        self.assertEqual(self.receive(1), [target])

    def test_never_blocks(self) -> None:
        link = self.link()
        os.kill(link._proc.pid, signal.SIGSTOP)
        try:
            times = []
            for i in range(10_000):
                t0 = time.perf_counter_ns()
                link.push("event", {"name": "alarm", "i": i})
                times.append(time.perf_counter_ns() - t0)
        finally:
            os.kill(link._proc.pid, signal.SIGCONT)
        times.sort()
        self.assertLess(times[int(len(times) * 0.99)], 1_000_000)
        self.assertLess(times[-1], 20_000_000)
        self.assertGreater(link.dropped["queue_full"], 9_000)          # bounded: dropped, not queued

    def test_rate_limits(self) -> None:
        link = self.link(monitor_image_rate_hz=5.0)
        small = {"jpeg_b64": "A" * 1000}
        for _ in range(100):                                            # 1 s in 10 ms steps
            link.push("status", {"mode": "TRACKING"})
            link.push("image", small)
            self.clock.advance(10_000_000)
        link.push("image", {"jpeg_b64": "A" * 40_001})
        kinds = [self.codec.decode(d, MonitorMessage).kind for d in self.quiet()]
        self.assertEqual(kinds.count("status"), 20)
        self.assertEqual(kinds.count("image"), 5)
        self.assertEqual(link.dropped["size"], 1)
        self.assertEqual(link.dropped["rate"], 80 + 95)

    def test_images_off(self) -> None:
        link = self.link(monitor_image_rate_hz=0.0)
        link.push("image", {"jpeg_b64": "A"})
        self.assertEqual(link.dropped["rate"], 1)

    def test_diagnostics_summary(self) -> None:  # F-VLT-40
        link = self.link(diagnostics_period_s=0.2)
        for i in range(25):
            link.push("event", {"name": "alarm" if i % 2 else "camera_moved", "reason": f"r{i}"})
        link.push("status", {"mode": "SAFE", "armed": False, "not_armed_reason": "safety latch active",
                             "latch": {"cause": "effect_watchdog_expired"}, "aiming_error_mm": 3.0})
        self.laptop.settimeout(2.0)
        while True:
            msg = self.codec.decode(self.laptop.recv(65535), MonitorMessage)
            if msg.kind == "diagnostics":
                break
        self.assertEqual(msg.payload["counts"], {"alarm": 12, "camera_moved": 13})
        self.assertEqual(len(msg.payload["recent"]), 20)
        self.assertEqual(msg.payload["recent"][-1]["reason"], "r24")
        self.assertEqual(msg.payload["state"], {"mode": "SAFE", "armed": False, "not_armed_reason": "safety latch active",
                                                "latch": {"cause": "effect_watchdog_expired"}})

    def test_disabled_without_host(self) -> None:
        link = MonitorLink(config(None), "control", self.clock, SESSION)
        self.assertIsNone(link._proc)
        link.push("status", {"mode": "IDLE"})
        link.close()

    def test_unknown_kind_dropped(self) -> None:
        link = self.link()
        link.push("alarm", {"text": "x"})
        self.assertEqual(link.dropped["kind"], 1)


if __name__ == "__main__":
    unittest.main()
