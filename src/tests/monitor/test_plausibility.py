"""PlausibilityChecker, part 1: single-camera checks on mirrored Observations (§11 PlausibilityChecker, D-25)."""

import unittest

from common.messages import MessageCodec
from monitor.plausibility import WCET_MS, PlausibilityChecker
from tests.monitor.helpers import MS, S, config, observation

T_EXP = 1_795_432_800_123_456_789
NODE = "camera1"


def obs(seq: int = 48213, exposure: int = T_EXP, readout_ms: float = 3.4, action_ms: float = 3.9,
        **changes):
    """Observation with readout = exposure + readout_ms and sent = readout + action_ms."""
    readout = exposure + int(readout_ms * MS)
    sent = readout + int(action_ms * MS)
    fields = {"frame_seq": seq, "t_exposure_ns": exposure, "t_ball_sample_ns": exposure,
              "t_spot_sample_ns": exposure, "t_readout_ns": readout, "t_detected_ns": sent - 100_000,
              "t_sent_ns": sent}
    fields.update(changes)
    msg = MessageCodec().decode(observation(**fields))
    assert not isinstance(msg, tuple), msg
    return msg


class PlausibilityTest(unittest.TestCase):
    def setUp(self) -> None:
        self.checker = PlausibilityChecker(config(), WCET_MS)

    def checks(self, incidents) -> list[str]:
        return [i.check for i in incidents]

    def test_good_observation_no_incident(self) -> None:
        self.assertEqual(self.checker.feed(NODE, obs(), 0), [])

    def test_camera_stage_budgets(self) -> None:
        late_input = self.checker.feed(NODE, obs(seq=1, readout_ms=7.0), 0)
        self.assertEqual(self.checks(late_input), ["camera_input"])
        late_action = self.checker.feed(NODE, obs(seq=2, exposure=T_EXP + 10 * MS, action_ms=5.0), 0)
        self.assertEqual(self.checks(late_action), ["camera_action"])
        inc = late_action[0]
        self.assertEqual((inc.transaction, inc.stage, inc.node, inc.seqs), ("T1", "camera_action", NODE, (2,)))
        self.assertAlmostEqual(inc.value, 5.0, places=3)
        self.assertEqual(inc.limit, WCET_MS["T1"]["camera_action"])
        self.assertEqual({k: WCET_MS["T1"][k] for k in ("camera_input", "camera_action")}, {"camera_input": 6.0, "camera_action": 4.0})

    def test_timestamp_order_and_backwards(self) -> None:
        bad_order = obs(seq=1, t_detected_ns=T_EXP + 1 * MS)        # detected before readout
        self.assertIn("timestamp_order", self.checks(self.checker.feed(NODE, bad_order, 0)))
        self.assertEqual(self.checker.feed(NODE, obs(seq=2, exposure=T_EXP + 20 * MS), 0), [])
        back = self.checker.feed(NODE, obs(seq=3, exposure=T_EXP + 10 * MS), 0)
        self.assertEqual(self.checks(back), ["time_backwards"])
        new_session = obs(seq=0, exposure=T_EXP, session_id="ab" * 16)
        self.assertEqual(self.checker.feed(NODE, new_session, 0), [])

    def test_clock_offset(self) -> None:
        incidents = self.checker.feed(NODE, obs(clock_offset_ns="600000"), 0)
        self.assertEqual(self.checks(incidents), ["clock_offset"])
        self.assertAlmostEqual(incidents[0].value, 0.6)
        self.assertEqual(incidents[0].limit, 0.5)
        self.assertEqual(self.checker.feed(NODE, obs(seq=2, exposure=T_EXP + 10 * MS,
                                                     clock_offset_ns="-400000"), 0), [])

    def feed_rate(self, per_second: int, seconds: int, node: str = NODE) -> list:
        out = []
        n = per_second * seconds
        for i in range(n + 1):                                      # one more to close the last window
            t = i * S // per_second
            out += self.checker.feed(node, obs(seq=i, exposure=T_EXP + t), 7 * S + t)
        return out

    def test_frame_rate(self) -> None:
        low = [i for i in self.feed_rate(70, 1) if i.check == "frame_rate"]
        self.assertEqual(len(low), 1)
        self.assertEqual((low[0].value, low[0].limit), (70, 80))
        checker_ok = PlausibilityChecker(config(), WCET_MS)
        self.checker = checker_ok
        self.assertEqual([i for i in self.feed_rate(100, 2, node="camera0") if i.check == "frame_rate"], [])


if __name__ == "__main__":
    unittest.main()
