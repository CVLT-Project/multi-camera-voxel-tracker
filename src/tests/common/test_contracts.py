"""Contract tests across the node boundaries, over loopback UDP (F-VLT-23, F-VLT-25, NF-VLT-27).

Every receiver checks the messages it consumes for malformed, duplicate, old and
unknown-session input (§11.8 rules for all teams).
"""

import dataclasses
import socket
import unittest

from common.messages import GalvoStatus, MessageCodec, Observation, Target
from common.sequence import SequenceTracker
from common.udp_link import StateLink
from tests.common import fixtures as fx

LOCAL = ("127.0.0.1", 0)
OLD, NEW = "1" * 32, "2" * 32


class ContractTest(unittest.TestCase):
    def setUp(self) -> None:
        self.codec = MessageCodec()
        self.raw_out = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)

    def tearDown(self) -> None:
        self.raw_out.close()

    def check_receiver(self, msg, expected: type, seq_field: str) -> None:
        rx = StateLink(LOCAL, {}, self.codec, SequenceTracker())
        tx = StateLink(LOCAL, {"rx": rx.local_addr}, self.codec, SequenceTracker())
        try:
            def m(seq: int, session: str = OLD):
                return dataclasses.replace(msg, session_id=session, **{seq_field: seq})

            for seq in (10, 11, 12):
                self.assertTrue(tx.send("rx", m(seq)))
            res = rx.drain(expected, now=0)
            self.assertEqual(getattr(next(iter(res.latest.values())), seq_field), 12)

            for bad in (m(12), m(11), m(12 + 2**31)):                  # duplicate, reordered, half range
                tx.send("rx", bad)
            for raw in (b"\x00garbage", self.codec.encode(msg)[:-5],     # malformed, truncated
                        self.codec.encode(msg).replace(b'"schema_version":1', b'"schema_version":2')):
                self.raw_out.sendto(raw, rx.local_addr)
            res = rx.drain(expected, now=0)
            self.assertEqual(res.latest, {})
            self.assertEqual(sum(res.rejected.values()), 6)

            tx.send("rx", m(1, NEW))                                     # sender restarted
            tx.send("rx", m(13, OLD))                                    # late from before the restart
            res = rx.drain(expected, now=0)
            self.assertEqual([getattr(v, "session_id") for v in res.latest.values()], [NEW])
            self.assertEqual(res.rejected, {"older": 1})
        finally:
            rx.close()
            tx.close()

    def test_control_to_galvo(self) -> None:
        self.check_receiver(self.codec.decode(fx.raw(fx.TARGET), Target), Target, "seq")

    def test_galvo_to_control(self) -> None:
        self.check_receiver(self.codec.decode(fx.raw(fx.GALVO_STATUS), GalvoStatus), GalvoStatus, "seq")

    def test_camera_to_control(self) -> None:
        self.check_receiver(self.codec.decode(fx.raw(fx.OBSERVATION), Observation), Observation, "frame_seq")


if __name__ == "__main__":
    unittest.main()
