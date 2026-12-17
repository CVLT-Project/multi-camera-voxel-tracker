"""ControlNodeSim (NF-VLT-31): scripted Targets against the stand-in GalvoNodeSim, without cameras."""

from __future__ import annotations

import dataclasses
import json
import tempfile
import unittest
from pathlib import Path

from common.messages import GalvoStatus, MessageCodec
from common.sequence import SequenceTracker
from common.udp_link import StateLink
from sim.control_node_sim import ControlNodeSim, Step, load_script
from sim.galvo_node_sim import GalvoNodeSim
from sim.lockstep import Lockstep, MemoryNetwork
from tests.control.helpers import MS, control_config, setup_and_cals, sim_clock


class ControlNodeSimTest(unittest.TestCase):
    def setUp(self) -> None:
        self.cfg = control_config()
        self.setup, _ = setup_and_cals(self.cfg)

    def _run(self, script, transport: str = "memory"):
        clock = sim_clock()
        if transport == "memory":
            net = MemoryNetwork()
            ctl = net.link(("control", 5030), {"target": ("galvo", 5020)})
            glink = net.link(("galvo", 5020), {"galvo_status": ("control", 5030)})
        else:
            ctl = StateLink(("127.0.0.1", 0), {}, MessageCodec(), SequenceTracker())
            glink = StateLink(("127.0.0.1", 0), {"galvo_status": ctl.local_addr}, MessageCodec(), SequenceTracker())
            ctl._peers["target"] = glink.local_addr                              # noqa: SLF001
        galvo = GalvoNodeSim(self.cfg, glink, clock, self.setup.revision)
        sim = ControlNodeSim(script, ctl, clock, self.cfg, self.setup.revision)
        Lockstep(clock, [galvo, sim]).run(sim.end_ns + 300 * MS)
        if transport == "udp":
            ctl.close()
            glink.close()
        return sim, galvo, sim.report()

    def test_basic_script(self) -> None:
        sim, galvo, r = self._run("basic")
        self.assertTrue(r.ok, r.lines())
        self.assertEqual(sum(r.sent.values()), 820)                            # one Target per 10 ms
        self.assertGreaterEqual(r.applied, 815)
        self.assertGreater(r.statuses, 800)
        on = [c for c in r.laser_changes if c[1]]
        self.assertEqual(len(on), 1)
        self.assertAlmostEqual(on[0][0], 1.0, delta=0.02)                       # laser on with epoch 1, not before
        self.assertTrue(all(abs(d) <= 1.0 for d in r.placement_delay_ms))       # applied at t_place (± one block)
        for p in sim.aims:                                                      # every aim inside the cube
            self.assertTrue(all(-1e-6 <= c <= 400.0 + 1e-6 for c in p), p)
        x0, x1, y0, y1 = self.cfg.get("galvo_limits")                           # v8: commands inside the limits
        for x in sim.sent:
            self.assertTrue(x0 <= x.target.mirror[0] <= x1 and y0 <= x.target.mirror[1] <= y1, x.target.mirror)

    def test_mirror_commands_from_the_model(self) -> None:
        """v8: an aim point goes through the galvo model; a `mirror` point is sent as is."""
        steps = [Step("idle", for_ms=50), Step("point", for_ms=50, pos=(100.0, 300.0, 0.0)),
                 Step("point", for_ms=50, mirror=(0.25, -0.125)),
                 Step("circle", for_ms=50, center=(200.0, 200.0, 0.0), radius=100.0, speed_mm_s=300.0)]
        sim, galvo, r = self._run(steps)
        model = sim.model
        by_kind = {}
        for x in sim.sent:
            by_kind.setdefault((x.step, x.kind), x.target)
        idle, point, raw, circle = (by_kind[(i, k)] for i, k in ((0, "idle"), (1, "point"), (2, "point"),
                                                                   (3, "circle")))
        self.assertEqual(idle.mirror, model.command((200.0, 200.0, 200.0)))
        self.assertEqual(point.mirror, model.command((100.0, 300.0, 0.0)))
        self.assertEqual((raw.mirror, raw.mirror_rate), ((0.25, -0.125), (0.0, 0.0)))
        self.assertGreater(max(abs(c) for c in circle.mirror_rate), 0.0)        # moving aim: rate along the path
        self.assertTrue(r.ok, r.lines())

    def test_safety_script(self) -> None:
        sim, galvo, r = self._run("safety")
        self.assertTrue(r.ok, r.lines())
        self.assertEqual(len(r.silence_laser_off_ms), 1)
        self.assertLessEqual(r.silence_laser_off_ms[0][0], 110.0)               # F-VLT-10
        self.assertEqual(galvo.rejected["expired"], 20)                         # never applied (F-VLT-22)
        self.assertEqual(galvo.rejected["setup_mismatch"], 20)                  # refused (F-VLT-24)
        self.assertEqual(galvo.rejected["format"], 20)                          # malformed dropped (F-VLT-23)
        on = [round(t, 2) for t, laser, _ in r.laser_changes if laser]
        self.assertEqual(on, [0.3, 1.4])                                        # epoch 1 blocked after the loss; epoch 2 re-arms

    def test_over_udp(self) -> None:
        _, _, r = self._run("basic", transport="udp")
        self.assertTrue(r.ok, r.lines())
        self.assertGreaterEqual(r.applied, 815)

    def test_script_file_and_unknown_step(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "s.json"
            path.write_text(json.dumps([{"do": "idle", "for_ms": 100},
                                        {"do": "point", "pos": [100, 300, 0], "laser": True, "epoch": 1, "for_ms": 200}]))
            steps = load_script(path)
            self.assertEqual([s.do for s in steps], ["idle", "point"])
            self.assertEqual(steps[1].pos, (100.0, 300.0, 0.0))
            _, _, r = self._run(steps)
            self.assertTrue(r.ok)
            self.assertEqual(sum(r.sent.values()), 30)
            path.write_text(json.dumps([{"do": "dance"}]))
            with self.assertRaises(ValueError):
                load_script(path)

    def test_report_flags_a_galvo_that_breaks_the_rules(self) -> None:
        sim, _, _ = self._run([*load_script("safety")][:2])
        last = sim.sent[-1].target
        bad = GalvoStatus("g" * 32, self.setup.revision, 999, last.seq, last.t_valid_until_ns + MS, True, None,
                          False, last.t_valid_until_ns, True, 0)
        idle = next(x.target for x in sim.sent if not x.target.laser_on)
        sim.statuses += [(bad.t_applied_ns, bad),
                         (idle.t_place_ns, dataclasses.replace(bad, seq=1000, applied_target_seq=idle.seq,
                                                               t_applied_ns=idle.t_place_ns))]
        r = sim.report()
        self.assertFalse(r.ok)
        self.assertEqual(r.applied_after_expiry, 1)
        self.assertEqual(r.laser_on_while_commanded_off, 1)


if __name__ == "__main__":
    unittest.main()
