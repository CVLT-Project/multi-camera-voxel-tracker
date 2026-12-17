# `monitor` package

`monitor/` is the receive-only observability service for the monitoring laptop. It accepts monitor
pushes and mirrored protocol messages, tracks the latest state of each node, reports stale or
inconsistent data, recomputes timing-chain metrics, and serves the browser dashboard. Monitoring
does not feed decisions back into the real-time control path.

## File guide

| File | Contents |
| --- | --- |
| `__init__.py` | Package marker. |
| `monitor_server.py` | `MonitorServer` UDP ingestion, message/session/sequence tracking, session log, incident integration, JSON view model, HTTP endpoints and `vlt-monitor` CLI. |
| `plausibility.py` | `PlausibilityChecker` and `Incident`; notify-only checks across node messages for timing budgets, clock alignment, frame/target/status rates, track plausibility and message loss. |
| `chain.py` | `LaptopChain` recomputes camera/control/galvo stage statistics and run windows from the mirrored stream on the laptop. |
| `overlay.py` | `FusedOverlay` projects fused 3D ball/aim/spot state into a camera image; `project` performs calibration-based projection and slot/frame matching. |
| `diagnosis.py` | `diagnose` turns the control node's readiness checklist and its view of cameras and galvo, next to what the laptop hears itself, into start-up hints (addresses, ports, firewall, sync, calibration, latch). |
| `dashboard/index.html` | Self-contained HTML/CSS/JavaScript dashboard: live camera tiles, control/galvo state, start-up diagnostics, node health, incidents/events and chain statistics. Served as package data by `pyproject.toml`. |

## Receive-to-dashboard hierarchy

```mermaid
flowchart TD
    UDP[UDP datagram] --> Feed[MonitorServer.feed]
    Feed --> Decode[MessageCodec.decode]
    Decode --> State[latest state, sequence and session tracking]
    Decode --> Check[PlausibilityChecker.feed / tick]
    Decode --> Chain[LaptopChain.add]
    Decode --> Overlay[FusedOverlay.add_slot]
    State --> View[MonitorServer.view]
    Check --> View
    Chain --> View
    Overlay --> View
    State --> Diag[diagnose]
    Diag --> View
    View --> HTTP[HTTP handler: dashboard or JSON events]
    HTTP --> HTML[dashboard/index.html]
```

`feed` records accepted non-image datagrams and incidents in the monitor session file; image payloads
are excluded from that file and are persisted separately only when image storage is enabled.
Dashboard highlights are diagnostic observations, not safety interlocks. See
[tests/README.md](../tests/README.md) for the monitor acceptance and cross-node test coverage.
