"""Node configuration for the real installation from the address plan (NF-VLT-28).

``src/config/config.toml`` keeps ``127.0.0.1`` so the simulators and tests run on one PC.
``deploy/network.toml`` holds the static addresses of the isolated switch. This tool copies the
configuration with ``monitor_host`` and ``[addresses]`` taken from the plan; every other line,
comment included, stays as it is. Both keys are operational (D-15), so the setup identity of the
result equals that of the source.

    python3 -m tools.node_config --config src/config/config.toml --network deploy/network.toml \
        --out /etc/vlt/config.toml
    python3 -m tools.node_config --network deploy/network.toml --ip control    # -> 192.168.50.20/24
"""

from __future__ import annotations

import argparse
import ipaddress
import re
import sys
import tomllib
from dataclasses import dataclass
from pathlib import Path

from common.config import NODES, Config, ConfigError, _addresses, _host_port


@dataclass(frozen=True)
class NetworkPlan:
    prefix_length: int
    monitor_host: str
    addresses: dict[str, str]

    def interface(self, node: str) -> str:
        """``address/prefix`` of the node's eth0."""
        return f"{self.addresses[node]}/{self.prefix_length}"


def load_plan(path: Path) -> NetworkPlan:
    data = tomllib.loads(Path(path).read_text(encoding="utf-8"))
    prefix = data.get("prefix_length")
    if not isinstance(prefix, int) or isinstance(prefix, bool) or not 8 <= prefix <= 30:
        raise ValueError("prefix_length: must be an integer 8 … 30")
    # The configuration's own checks for both keys.
    try:
        addresses = _addresses(data.get("addresses"))
    except ValueError as exc:
        raise ValueError(f"addresses: {exc}") from None
    try:
        monitor_ip = str(ipaddress.IPv4Address(_host_port(data.get("monitor_host"))[0]))
    except ValueError as exc:
        raise ValueError(f"monitor_host: {exc}") from None
    if len(set(addresses.values()) | {monitor_ip}) != len(NODES) + 1:
        raise ValueError("addresses: the five nodes and the monitoring laptop need distinct addresses")
    net = ipaddress.IPv4Interface(f"{addresses['control']}/{prefix}").network
    for name, ip in [*addresses.items(), ("monitor_host", monitor_ip)]:
        addr = ipaddress.IPv4Address(ip)
        if addr not in net or addr in (net.network_address, net.broadcast_address):
            raise ValueError(f"{name}: {ip} is not a host address of {net}")
    return NetworkPlan(prefix, data["monitor_host"], addresses)


_TABLE = re.compile(r"^\s*\[")


def render(config_text: str, plan: NetworkPlan) -> str:
    """``config_text`` with ``monitor_host`` and the ``[addresses]`` values replaced."""
    lines = config_text.splitlines(keepends=True)
    out: list[str] = []
    table = ""
    seen_monitor = False
    seen_nodes: set[str] = set()
    for line in lines:
        if _TABLE.match(line):
            table = line.strip()
        elif table == "" and re.match(r"\s*monitor_host\s*=", line):
            line = re.sub(r'=\s*"[^"]*"', f'= "{plan.monitor_host}"', line, count=1)
            seen_monitor = True
        elif table == "[addresses]":
            m = re.match(r"\s*(\w+)\s*=", line)
            if m and m.group(1) in plan.addresses:
                line = re.sub(r'=\s*"[^"]*"', f'= "{plan.addresses[m.group(1)]}"', line, count=1)
                seen_nodes.add(m.group(1))
        out.append(line)
    if not seen_monitor:
        raise ValueError("config: no top-level monitor_host line to replace")
    if seen_nodes != set(plan.addresses):
        raise ValueError(f"config: [addresses] lacks {', '.join(sorted(set(plan.addresses) - seen_nodes))}")
    result = "".join(out)
    data = tomllib.loads(result)
    for node in NODES:                                   # the result must load on every node
        cfg = Config.parse(data, node)
        if cfg.get("addresses") != plan.addresses:
            raise ValueError("config: [addresses] not taken over, check its line format")
    return result


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--network", type=Path, required=True, help="address plan (deploy/network.toml)")
    ap.add_argument("--config", type=Path, help="source configuration (src/config/config.toml)")
    ap.add_argument("--out", type=Path, help="node configuration to write (/etc/vlt/config.toml)")
    ap.add_argument("--ip", choices=sorted(NODES), help="print address/prefix of this node and exit")
    args = ap.parse_args(argv)
    try:
        plan = load_plan(args.network)
        if args.ip:
            print(plan.interface(args.ip))
            return 0
        if not args.config or not args.out:
            ap.error("--config and --out are required unless --ip is given")
        text = render(args.config.read_text(encoding="utf-8"), plan)
    except (OSError, ValueError, ConfigError, tomllib.TOMLDecodeError) as exc:
        print(f"node_config: {exc}", file=sys.stderr)
        return 1
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(text, encoding="utf-8", newline="\n")
    print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
