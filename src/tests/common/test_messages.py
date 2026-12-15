"""MessageCodec: wire format of §11.1 (F-VLT-23, F-VLT-25, NF-VLT-27)."""

import copy
import json
import unittest

from common.messages import (
    CameraCalibration,
    GalvoStatus,
    MessageCodec,
    MonitorMessage,
    Observation,
    Rejected,
    Target,
)
from tests.common import fixtures as fx

TYPES = {
    "Observation": Observation,
    "CameraCalibration": CameraCalibration,
    "Target": Target,
    "GalvoStatus": GalvoStatus,
    "MonitorMessage": MonitorMessage,
}


class MessageCodecTest(unittest.TestCase):
    def setUp(self) -> None:
        self.codec = MessageCodec()

    def test_examples_from_concept_decode(self) -> None:
        for ex in fx.ALL:
            with self.subTest(ex["type"]):
                msg = self.codec.decode(fx.raw(ex), TYPES[ex["type"]])
                self.assertNotIsInstance(msg, Rejected, msg)

    def test_roundtrip_all_types(self) -> None:
        for ex in fx.ALL:
            with self.subTest(ex["type"]):
                msg = self.codec.decode(fx.raw(ex), TYPES[ex["type"]])
                wire = self.codec.encode(msg)
                self.assertEqual(json.loads(wire), ex)          # same fields, same values
                self.assertEqual(self.codec.decode(wire, TYPES[ex["type"]]), msg)

    def test_int64_as_decimal_strings(self) -> None:
        msg = self.codec.decode(fx.raw(fx.TARGET), Target)
        wire = json.loads(self.codec.encode(msg))
        self.assertEqual(wire["t_place_ns"], "1795432800145656789")
        self.assertIsInstance(
            self.codec.decode(fx.raw(fx.TARGET, t_place_ns=1795432800145656789), Target), Rejected)

    def test_decode_by_type_field(self) -> None:  # D-13
        for ex in fx.ALL:
            with self.subTest(ex["type"]):
                self.assertIsInstance(self.codec.decode(fx.raw(ex)), TYPES[ex["type"]])
        self.assertEqual(self.codec.decode(fx.raw(fx.TARGET, type="Nonsense")), Rejected("field"))

    def test_rejections(self) -> None:
        cases = {
            "malformed": (b'{"type": "Target",', Target, "format"),
            "not an object": (b"[1, 2]", Target, "format"),
            "not utf-8": (b"\xff\xfe", Target, "format"),
            "wrong type": (fx.raw(fx.TARGET), Observation, "field"),
            "version 2": (fx.raw(fx.TARGET, schema_version=2), Target, "version"),
            "missing field": (fx.without(fx.TARGET, "arm_epoch"), Target, "field"),
            "extra field": (fx.raw(fx.TARGET, extra=1), Target, "field"),
            "NaN": (fx.raw(fx.TARGET).replace(b'"x":0.2134', b'"x":NaN'), Target, "non_finite"),
            "Infinity": (fx.raw(fx.OBSERVATION).replace(b'"u":312.4', b'"u":Infinity'), Observation, "non_finite"),
            "float beyond range": (fx.raw(fx.OBSERVATION).replace(b'"u":312.4', b'"u":1e999'), Observation,
                                   "non_finite"),
            "NaN in a non-object": (b"[NaN]", Target, "format"),
            "int beyond float range": (fx.raw(fx.OBSERVATION, analogue_gain=10**400), Observation, "field"),
            "unknown camera": (fx.raw(fx.OBSERVATION, camera_id=3), Observation, "sender"),
            "unknown node": (fx.raw(fx.MONITOR_STATUS, node="laptop"), MonitorMessage, "sender"),
            "seq > uint32": (fx.raw(fx.TARGET, seq=2**32), Target, "field"),
            "bad session": (fx.raw(fx.TARGET, session_id="xyz"), Target, "field"),
            "bad setup": (fx.raw(fx.TARGET, setup_revision="00"), Target, "field"),
            "bad purpose": (fx.raw(fx.TARGET, purpose="FIRE"), Target, "field"),
            "bad off reason": (fx.raw(fx.GALVO_STATUS, laser_off_reason="bored"), GalvoStatus, "field"),
            "bad monitor kind": (fx.raw(fx.MONITOR_STATUS, kind="alarm"), MonitorMessage, "field"),
            "loop > 1400 B": (fx.raw(fx.TARGET, pad="x" * 1400), Target, "size"),
            "monitor > 60000 B": (fx.raw(fx.MONITOR_STATUS, payload={"x": "y" * 60_000}), MonitorMessage, "size"),
        }
        for name, (data, expected, reason) in cases.items():
            with self.subTest(name):
                self.assertEqual(self.codec.decode(data, expected), Rejected(reason))

    def test_known_ids_still_checked(self) -> None:
        """The codec remembers validated IDs (Pi timing, 2026-12-15); a bad ID is refused before and after."""
        good = fx.raw(fx.OBSERVATION)
        for _ in range(2):
            self.assertIsInstance(self.codec.decode(good, Observation), Observation)
        sid = fx.OBSERVATION["session_id"]
        for bad in (sid.upper(), sid[:-1], sid + "0", 12345):
            with self.subTest(bad):
                self.assertEqual(self.codec.decode(fx.raw(fx.OBSERVATION, session_id=bad), Observation),
                                 Rejected("field"))
        setup64 = fx.OBSERVATION["setup_revision"]
        self.assertEqual(self.codec.decode(fx.raw(fx.OBSERVATION, session_id=setup64), Observation),
                         Rejected("field"))                       # a known 64-hex ID is no session ID
        for i in range(200):                                      # many sessions: the cache stays bounded
            self.codec.decode(fx.raw(fx.OBSERVATION, session_id=f"{i:032x}"), Observation)
        self.assertLessEqual(len(self.codec._ids32), 64)          # noqa: SLF001
        self.assertIsInstance(self.codec.decode(good, Observation), Observation)

    def test_decode_never_raises(self) -> None:
        for data in (b"", b"null", b"1", b'"s"', b"{}", b'{"type": null}', None, "str"):
            with self.subTest(data):
                self.assertIsInstance(self.codec.decode(data, Target), Rejected)
                self.assertIsInstance(self.codec.decode(data), Rejected)

    def test_calibration_marker_limits(self) -> None:  # D-8, F-VLT-12
        def cal(ids):
            return fx.raw(fx.CAMERA_CALIBRATION, marker_count=len(ids), marker_ids=ids)
        self.assertEqual(self.codec.decode(cal([0, 1, 2]), CameraCalibration), Rejected("field"))
        self.assertIsInstance(self.codec.decode(cal([0, 13, 30, 49]), CameraCalibration), CameraCalibration)
        self.assertEqual(self.codec.decode(cal([0, 1, 2, 50]), CameraCalibration), Rejected("field"))
        self.assertEqual(self.codec.decode(cal([0, 1, 2, 2]), CameraCalibration), Rejected("field"))
        mismatch = fx.raw(fx.CAMERA_CALIBRATION, marker_count=5)
        self.assertEqual(self.codec.decode(mismatch, CameraCalibration), Rejected("field"))

    def test_encode_size_limit_raises(self) -> None:
        msg = self.codec.decode(fx.raw(fx.MONITOR_STATUS), MonitorMessage)
        big = MonitorMessage(**{**msg.__dict__, "payload": {"x": "y" * 60_000}})
        with self.assertRaises(ValueError):
            self.codec.encode(big)

    def test_encode_rejects_non_finite(self) -> None:
        msg = self.codec.decode(fx.raw(fx.TARGET), Target)
        bad = Target(**{**msg.__dict__, "mirror": (float("nan"), 0.0)})
        with self.assertRaises(ValueError):
            self.codec.encode(bad)


if __name__ == "__main__":
    unittest.main()
