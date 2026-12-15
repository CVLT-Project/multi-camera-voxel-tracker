"""tools.node_config: static address plan into the node configuration (NF-VLT-28)."""

import tempfile
import tomllib
import unittest
from pathlib import Path

from common.config import NODES, Config
from tools.node_config import load_plan, main, render

ROOT = Path(__file__).resolve().parents[3]
NETWORK = ROOT / "deploy" / "network.toml"
CONFIG = ROOT / "src" / "config" / "config.toml"

PLAN = """\
prefix_length = 24
monitor_host = "10.1.2.100:5040"
[addresses]
camera0 = "10.1.2.10"
camera1 = "10.1.2.11"
camera2 = "10.1.2.12"
control = "10.1.2.20"
galvo   = "10.1.2.30"
"""


class NodeConfigTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def plan_file(self, text: str) -> Path:
        p = self.dir / "network.toml"
        p.write_text(text, encoding="utf-8")
        return p

    def test_repository_plan_is_valid(self) -> None:
        plan = load_plan(NETWORK)
        self.assertEqual(set(plan.addresses), NODES)
        self.assertEqual(plan.interface("control"), f"{plan.addresses['control']}/{plan.prefix_length}")

    def test_render_replaces_only_addresses_and_monitor_host(self) -> None:
        plan = load_plan(self.plan_file(PLAN))
        source = CONFIG.read_text(encoding="utf-8")
        result = render(source, plan)
        before, after = tomllib.loads(source), tomllib.loads(result)
        self.assertEqual(after["addresses"], plan.addresses)
        self.assertEqual(after["monitor_host"], "10.1.2.100:5040")
        for key in set(before) - {"addresses", "monitor_host"}:
            self.assertEqual(after[key], before[key], key)
        changed = [a for a, b in zip(source.splitlines(), result.splitlines()) if a != b]
        self.assertEqual(len(changed), 6)                       # monitor_host + five addresses
        self.assertEqual(len(source.splitlines()), len(result.splitlines()))

    def test_setup_items_unchanged(self) -> None:
        # Addresses and monitor_host are operational (D-15): the setup identity stays the same.
        source = tomllib.loads(CONFIG.read_text(encoding="utf-8"))
        result = tomllib.loads(render(CONFIG.read_text(encoding="utf-8"), load_plan(self.plan_file(PLAN))))
        for node in NODES:
            self.assertEqual(Config.parse(result, node).setup_items(), Config.parse(source, node).setup_items())

    def test_rejects_bad_plans(self) -> None:
        cases = {
            "duplicate": PLAN.replace('galvo   = "10.1.2.30"', 'galvo   = "10.1.2.20"'),
            "laptop on a node": PLAN.replace("10.1.2.100:5040", "10.1.2.10:5040"),
            "outside subnet": PLAN.replace('galvo   = "10.1.2.30"', 'galvo   = "10.1.3.30"'),
            "broadcast": PLAN.replace('galvo   = "10.1.2.30"', 'galvo   = "10.1.2.255"'),
            "missing node": PLAN.replace('galvo   = "10.1.2.30"\n', ""),
            "bad prefix": PLAN.replace("prefix_length = 24", "prefix_length = 33"),
            "no port": PLAN.replace("10.1.2.100:5040", "10.1.2.100"),
        }
        for name, text in cases.items():
            with self.subTest(name), self.assertRaises(ValueError):
                load_plan(self.plan_file(text))

    def test_render_needs_the_lines_to_replace(self) -> None:
        plan = load_plan(self.plan_file(PLAN))
        source = CONFIG.read_text(encoding="utf-8")
        with self.assertRaises(ValueError):
            render(source.replace('monitor_host = "127.0.0.1:5040"', ""), plan)

    def test_cli(self) -> None:
        out = self.dir / "etc" / "config.toml"
        self.assertEqual(main(["--network", str(NETWORK), "--config", str(CONFIG), "--out", str(out)]), 0)
        self.assertEqual(Config.load(out, "camera0").get("addresses"), load_plan(NETWORK).addresses)
        self.assertEqual(main(["--network", str(self.plan_file("prefix_length = 24\n")), "--ip", "galvo"]), 1)


if __name__ == "__main__":
    unittest.main()
