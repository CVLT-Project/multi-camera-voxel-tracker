# Port Map (`VLT`)

**Applies to:** all nodes (`camera0`, `camera1`, `camera2`, `control`, `galvo`) and the monitoring laptop. Owners: camera team, control team, laser team.
**Status:** 2026-12-05, written by the control team. It follows [20-concept.v3.md](20-concept.v3.md): §10 (`addresses`, `ports`, `monitor_host`), §11 StateLink and *Inter-module interfaces*, §11.1 *Ports* and *MonitorMessage kinds*, §11 MonitorLink. The port and message items are marked there as *proposed — review of all three teams pending* (§11.8). Rows marked **proposal** below (monitor and dashboard port) are proposals in the concept too. **Update 2026-12-08 ([20-concept.v6.md](20-concept.v6.md), accepted):** the monitor and dashboard ports are settled in S7 part 1 — 5040 and `127.0.0.1:8080`.
**Implemented in:** `src/common/config.py` (`ports`, `addresses`, `monitor_host`), `src/common/udp_link.py` (`StateLink`), `src/common/monitor_link.py` (`MonitorLink`).

---

## 1. Rules for every node

1. **One port per message type (D-1).** A UDP socket on a node receives exactly one message type. Each receiving `StateLink` calls `drain(expected)`, which rejects any other type with `Rejected('field')`. If two types shared a port, each drain would consume and lose the other type. The monitoring laptop is the only exception: it receives everything on one port and decodes by `type` (D-13).
2. **Messages carry the sender's identity; ports do not.** Receivers never look at the source address or source port. They identify the sender from the message itself: `camera_id` for camera messages, `Target` always comes from `control`, `GalvoStatus` always comes from `galvo`, and a MonitorMessage carries `node`. The session and sequence checks also use the message fields. A sender may therefore send from any local port; the simplest choice is an ephemeral one (bind to port 0).
3. **Ports and addresses come only from the shared configuration.** Every node reads the same tables `addresses` and `ports` (D-16), plus `monitor_host`. Nothing is hard-coded in a node. Receivers bind to their own address `addresses[<node>]`.
4. **Nothing is acknowledged and nothing is answered.** Every flow goes one way. No node sends anything to the monitoring laptop's sender, and the laptop sends nothing to any node (NF-VLT-10, ADR-VLT-003).
5. **Wire format.** UTF-8 JSON, one message per UDP datagram, `schema_version` 1. Loop messages are ≤ 1400 B, MonitorMessage ≤ 60 000 B (§11 MessageCodec).

## 2. Port table

| Config key | Default | Message type | Received by | Sent by |
| --- | --- | --- | --- | --- |
| `ports.observation` | **5010** | `Observation` | control | camera0, camera1, camera2 |
| `ports.calibration` | **5011** | `CameraCalibration` | control | camera0, camera1, camera2 |
| `ports.target` | **5020** | `Target` | galvo | control |
| `ports.galvo_status` | **5030** | `GalvoStatus` | control | galvo |
| `monitor_host` (port part) | none, **5040** (v6) | `MonitorMessage` (all kinds) + mirror stream | monitoring laptop | every node |
| MonitorServer HTTP (`bind_http`) | **`127.0.0.1:8080`** (v6), loopback only | dashboard, HTTP + server-sent events | browser on the laptop | monitoring laptop |
| PTP (ptp4l, UDP/IPv4) | 319 event, 320 general | IEEE 1588 messages, multicast 224.0.1.129 | every node | every node; the control node is grandmaster |
| SSH | 22 | administration only, key-only (ADR-VLT-014) | every node | team machine |

The four `ports.*` values must be distinct, and `Config` rejects the file if they are not. Because every receiving port is distinct, all five nodes and the laptop can run on one PC over `127.0.0.1` (simulators, S1/S7). The monitor port must then also differ from the four loop ports.

## 3. Sending view: who sends what to whom

| Sender | Message | To node | To port | Rate | Concept |
| --- | --- | --- | --- | --- | --- |
| camera0/1/2 | `Observation` | control | `ports.observation` (5010) | one per frame (≈ 100–120/s) | §11 interfaces, F-VLT-1/2 |
| camera0/1/2 | `CameraCalibration` | control | `ports.calibration` (5011) | every 500 ms | §11 interfaces; **port per D-1** |
| control | `Target` | galvo | `ports.target` (5020) | one per fusion slot (100/s) | §11 interfaces |
| galvo | `GalvoStatus` | control | `ports.galvo_status` (5030) | on each newly applied Target and at least every 50 ms | §11 interfaces |
| every node | `MonitorMessage` | laptop | `monitor_host` | see §5 | §11 MonitorLink, §11.1 |
| every node | mirror copy of every loop message it **sends** | laptop | `monitor_host` | as the original | §11 MonitorLink (mirror stream) |

**Change for the camera team (D-1).** `CameraCalibration` goes to the calibration port (5011), not to the Observation port. Both messages go to the control node's address, `addresses.control`.

## 4. Receiving view: what each node listens on

| Node | Binds (address : port) | Message arriving | Drained by | Expected senders |
| --- | --- | --- | --- | --- |
| camera0/1/2 | none | — (a camera node receives no network messages) | — | — |
| control | `addresses.control : ports.observation` (5010) | `Observation` | `StateLink.drain(Observation)` → ValidityGate | camera0, camera1, camera2 |
| control | `addresses.control : ports.calibration` (5011) | `CameraCalibration` | `StateLink.drain(CameraCalibration)` → ValidityGate; shares the `SequenceTracker` with the Observation link (D-2) | camera0, camera1, camera2 |
| control | `addresses.control : ports.galvo_status` (5030) | `GalvoStatus` | `StateLink.drain(GalvoStatus)` → EffectSupervisor, ModeMachine, ChainStats | galvo |
| galvo | `addresses.galvo : ports.target` (5020) | `Target` | `StateLink.drain(Target)` → TargetGuard | control |
| laptop | `monitor_host` (e.g. `0.0.0.0:5040`) | `MonitorMessage` of every kind **and** mirrored `Observation`, `CameraCalibration`, `Target`, `GalvoStatus` | MonitorServer, `MessageCodec.decode(data)` by `type` (D-13) | every node |
| laptop | HTTP port (e.g. `127.0.0.1:8080`) | browser requests | MonitorServer dashboard | — |
| every node | UDP 319 / 320 | PTP | ptp4l (not our code) | ptp4l on the other nodes |

The local `ptp4l` management interface is a UNIX socket on the same node, not a network port. `ClockStatus` reaches it through `pmc`.

## 5. What arrives at the monitoring laptop, by sender

| Sender | MonitorMessage kinds | Mirror stream (loop message copied unchanged) |
| --- | --- | --- |
| camera0/1/2 | `status`, `health`, `diagnostics`, `event`, `image` (≤ 5/s) | `Observation`, `CameraCalibration` |
| control | `status`, `health`, `diagnostics`, `event`, `slot` (100/s), `run_result` | `Target` |
| galvo | `status`, `health`, `diagnostics`, `event`, `target_record` (≈ 100/s) | `GalvoStatus` |

The kinds and rates come from §11.1 *MonitorMessage kinds and payloads* (rev 34, proposed). Each node mirrors only what it **sends**, so every loop message reaches the laptop exactly once, from its sender. The receive side is covered by the control node's `slot` records and the galvo node's `target_record`s.

## 6. Address plan and configuration

**Update 2026-12-15:** the addresses below are the static address plan of the isolated switch, no longer placeholders. They are kept in one place, [`deploy/network.toml`](../../../deploy/network.toml) (`192.168.50.0/24`, no gateway, no DNS). `deploy/setup_pi.sh` sets each Pi's `eth0` from it and writes the node configuration `/etc/vlt/config.toml` with these `addresses` and `monitor_host` (`tools.node_config`); `src/config/config.toml` stays on `127.0.0.1` for the simulators. Both keys are operational (D-15), so the setup identity does not change.

| Device | Address |
| --- | --- |
| camera0 / camera1 / camera2 | 192.168.50.10 / .11 / .12 |
| control (PTP grandmaster) | 192.168.50.20 |
| galvo | 192.168.50.30 |
| monitoring laptop | 192.168.50.100 (set by hand) |
| team machine for administration (NF-VLT-10, not during acceptance runs) | free address in 192.168.50.200 … .250 |

```toml
monitor_host = "192.168.50.100:5040"    # absent = no monitoring

[addresses]                             # required, all five nodes
camera0 = "192.168.50.10"
camera1 = "192.168.50.11"
camera2 = "192.168.50.12"
control = "192.168.50.20"
galvo   = "192.168.50.30"

[ports]                                 # optional; these are the defaults
observation  = 5010
calibration  = 5011
target       = 5020
galvo_status = 5030
```

To change an address, edit `deploy/network.toml` and rerun `deploy/setup_pi.sh` on every node (all nodes need the new `[addresses]`), then reboot them.

## 7. Open points

- **Monitor UDP port and dashboard HTTP port.** The concept gives no default for either. `monitor_host` is required as `host:port` (§10, D-7), and `bind_http` is a MonitorServer argument. Settled in S7 part 1 (v6): UDP 5040, HTTP `127.0.0.1:8080`, so the dashboard is not served to the demo network.
- **Team review.** The ports and the one-port-per-type rule are in concept v3 as *proposed*; the camera and laser teams review them before the S1 merge. If the concept and this document disagree, the concept wins.
- **Firewall.** NF-VLT-28 puts the nodes on an isolated switch. If a node firewall is used anyway, it must allow exactly the inbound ports in §4.
