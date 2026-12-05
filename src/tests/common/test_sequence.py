"""SequenceTracker: session adoption and uint32 order with wrap (F-VLT-17, F-VLT-23)."""

import unittest

from common.sequence import SequenceTracker, Verdict

A = "a" * 32
B = "b" * 32


class SequenceTrackerTest(unittest.TestCase):
    def test_order_with_wrap(self) -> None:
        t = SequenceTracker()
        self.assertEqual(t.check("camera0", A, 2**32 - 3), Verdict.NEW_SESSION)
        for seq in (2**32 - 1, 0, 5):
            self.assertEqual(t.check("camera0", A, seq), Verdict.NEWER, seq)
        self.assertEqual(t.check("camera0", A, 5), Verdict.DUPLICATE)
        self.assertEqual(t.check("camera0", A, 4), Verdict.OLDER)
        self.assertEqual(t.check("camera0", A, 2**32 - 1), Verdict.OLDER)
        self.assertEqual(t.check("camera0", A, 5 + 2**31), Verdict.INVALID)   # half range
        self.assertEqual(t.check("camera0", A, 6), Verdict.NEWER)              # state unchanged by the rejects

    def test_session_adoption(self) -> None:
        t = SequenceTracker()
        t.check("camera0", A, 100)
        self.assertEqual(t.check("camera0", B, 3), Verdict.NEW_SESSION)        # restart: order starts over
        self.assertEqual(t.session_of("camera0"), B)
        self.assertEqual(t.check("camera0", B, 4), Verdict.NEWER)
        self.assertEqual(t.check("camera1", A, 4), Verdict.NEW_SESSION)        # per sender
        self.assertIsNone(t.session_of("galvo"))

    def test_retired_session_is_older(self) -> None:  # D-14, F-VLT-23
        t = SequenceTracker()
        t.check("camera0", A, 100)
        t.check("camera0", B, 1)
        self.assertEqual(t.check("camera0", A, 101), Verdict.OLDER)     # late datagram from before the restart
        self.assertEqual(t.session_of("camera0"), B)
        sessions = [f"{i:032x}" for i in range(20)]
        for s in sessions:
            t.check("camera0", s, 1)
        self.assertLessEqual(len(t._retired["camera0"]), 8)               # memory bounded

    def test_invalid_input(self) -> None:
        t = SequenceTracker()
        for args in (("", A, 1), ("camera0", "", 1), ("camera0", A, -1), ("camera0", A, 2**32), ("camera0", A, True)):
            self.assertEqual(t.check(*args), Verdict.INVALID, args)
        self.assertIsNone(t.session_of("camera0"))


if __name__ == "__main__":
    unittest.main()
