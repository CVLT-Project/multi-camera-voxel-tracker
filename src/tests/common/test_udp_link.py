"""StateLink: state channel over UDP, newest valid message per sender (F-VLT-23, NF-VLT-27)."""

import json
import socket
import unittest

from common.messages import CameraCalibration, MessageCodec, Observation, Target
from common.sequence import SequenceTracker
from common.udp_link import StateLink
from tests.common import fixtures as fx

LOCAL = ("127.0.0.1", 0)
S_OLD = "1" * 32
S_NEW = "2" * 32


def obs(camera_id: int = 1, seq: int = 1, session: str = S_OLD) -> bytes:
    return fx.raw(fx.OBSERVATION, camera_id=camera_id, frame_seq=seq, session_id=session)


def cal(camera_id: int = 1, session: str = S_OLD) -> bytes:
    return fx.raw(fx.CAMERA_CALIBRATION, camera_id=camera_id, session_id=session)


class StateLinkTest(unittest.TestCase):
    def setUp(self) -> None:
        self.codec = MessageCodec()
        self.seq = SequenceTracker()
        self.rx = StateLink(LOCAL, {}, self.codec, self.seq, rcvbuf_bytes=65536)
        self.cal_rx = StateLink(LOCAL, {}, self.codec, self.seq, rcvbuf_bytes=65536)
        self.out = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)

    def tearDown(self) -> None:
        self.rx.close()
        self.cal_rx.close()
        self.out.close()

    def send(self, link: StateLink, *datagrams: bytes) -> None:
        for d in datagrams:
            self.out.sendto(d, link.local_addr)

    def test_drain_keeps_newest_per_sender(self) -> None:
        self.send(self.rx, *(obs(1, s) for s in range(1, 6)), obs(2, 7))
        res = self.rx.drain(Observation, now=0)
        self.assertEqual(set(res.latest), {"camera1", "camera2"})
        self.assertEqual(res.latest["camera1"].frame_seq, 5)
        self.assertEqual(res.new_sessions, ["camera1", "camera2"])
        self.assertEqual(self.rx.drain(Observation, now=0).latest, {})     # nothing kept between calls

    def test_drain_rejects_and_counts(self) -> None:
        self.send(self.rx, obs(1, 10))
        self.rx.drain(Observation, now=0)
        self.send(self.rx, obs(1, 10), obs(1, 9), b"{", fx.raw(fx.TARGET), obs(1, 10 + 2**31),
                  fx.raw(fx.OBSERVATION, schema_version=9))
        res = self.rx.drain(Observation, now=0)
        self.assertEqual(res.latest, {})
        self.assertEqual(res.rejected, {"duplicate": 1, "older": 1, "format": 1, "field": 1,
                                        "invalid_seq": 1, "version": 1})

    def test_restart_is_reported(self) -> None:
        self.send(self.rx, obs(1, 500, S_OLD))
        self.rx.drain(Observation, now=0)
        self.send(self.rx, obs(1, 3, S_NEW), obs(1, 501, S_OLD))
        res = self.rx.drain(Observation, now=0)
        self.assertEqual(res.new_sessions, ["camera1"])
        self.assertEqual(res.latest["camera1"].session_id, S_NEW)   # the late old-session datagram lost (D-14)
        self.assertEqual(res.rejected, {"older": 1})

    def test_two_links_two_types(self) -> None:  # D-1
        self.send(self.cal_rx, cal(1))
        self.send(self.rx, obs(1, 1))
        self.assertIn("camera1", self.cal_rx.drain(CameraCalibration, now=0).latest)
        self.assertIn("camera1", self.rx.drain(Observation, now=0).latest)

    def test_calibration_session_binding(self) -> None:  # D-2
        self.send(self.cal_rx, cal(1, S_OLD))                           # before any Observation: accepted
        self.assertIn("camera1", self.cal_rx.drain(CameraCalibration, now=0).latest)
        self.send(self.rx, obs(1, 1, S_NEW))                              # restart seen on the Observation link
        self.rx.drain(Observation, now=0)
        self.send(self.cal_rx, cal(1, S_OLD))                             # late calibration of the old session
        res = self.cal_rx.drain(CameraCalibration, now=0)
        self.assertEqual(res.latest, {})
        self.assertEqual(res.rejected, {"session": 1})
        self.send(self.cal_rx, cal(1, S_NEW), cal(2, S_OLD))
        self.assertEqual(set(self.cal_rx.drain(CameraCalibration, now=0).latest), {"camera1", "camera2"})

    def test_send(self) -> None:
        tx = StateLink(LOCAL, {"galvo": self.rx.local_addr}, self.codec, SequenceTracker())
        try:
            target = self.codec.decode(fx.raw(fx.TARGET), Target)
            self.assertTrue(tx.send("galvo", target))
            self.assertEqual(self.rx.drain(Target, now=0).latest["control"], target)
        finally:
            tx.close()

    def test_send_never_blocks(self) -> None:
        tx = StateLink(LOCAL, {"galvo": self.rx.local_addr}, self.codec, SequenceTracker())
        try:
            target = self.codec.decode(fx.raw(fx.TARGET), Target)
            self.assertFalse(tx.send("nobody", target))
            huge = Target(**{**target.__dict__, "session_id": "x" * 2000})
            self.assertFalse(tx.send("galvo", huge))
            self.assertEqual(tx.send_drops, 2)
        finally:
            tx.close()

    def test_rcvbuf_set(self) -> None:
        got = self.rx._sock.getsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF)
        self.assertGreaterEqual(got, 65536)          # Linux reports twice the requested size

    def test_burst_is_bounded(self) -> None:
        small = StateLink(LOCAL, {}, self.codec, SequenceTracker(), rcvbuf_bytes=4096)
        try:
            for s in range(1, 2001):
                self.out.sendto(obs(1, s), small.local_addr)
            res = small.drain(Observation, now=0)
            self.assertEqual(len(res.latest), 1)
            received = sum(res.rejected.values()) + len(res.new_sessions)
            self.assertLess(received, 2000)          # the kernel dropped most of the burst
        finally:
            small.close()


if __name__ == "__main__":
    unittest.main()
