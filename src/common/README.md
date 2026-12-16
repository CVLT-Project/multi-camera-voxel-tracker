# `common` package

`common/` is the standard-library-only foundation shared by all VLT nodes. It defines the wire
protocol and domain objects, validates installation configuration, abstracts clocks and UDP state
links, and provides node health, logging, timing and geometry helpers. `camera_model.py` is the
camera team's shared projection model; `galvo_model.py` is used by control.

## File guide

| File | Contents |
| --- | --- |
| `__init__.py` | Package marker; no runtime behavior. |
| `types.py` | Shared semantic type aliases for nanosecond times, millimetres, pixel coordinates, vectors and monotonic time. |
| `messages.py` | Message dataclasses/enums and `MessageCodec` for serializing and validating camera, control, galvo and monitor UDP payloads; includes finite-number, integer and size checks. |
| `udp_link.py` | `StateLink`, non-blocking UDP state-message sender/receiver; drains to the newest valid message per sender and tracks session/sequence validity. |
| `sequence.py` | `SequenceTracker` and verdicts for sender session adoption and wrap-safe 32-bit sequence ordering. |
| `config.py` | `Config` loader, typed/ranged key parsers, defaults, unknown-key rejection and cross-setting validation. |
| `setup_identity.py` | `SetupIdentity` hashes the setup-relevant config and calibration inputs, and stores/loads setup-bound camera and galvo calibration data. |
| `camera_model.py` | `CameraModel` and `Ray`: pinhole projection/unprojection with Brown-Conrady lens distortion and ray/sphere geometry used by camera-facing code. |
| `galvo_model.py` | `GalvoModel` and `Ray`: mirror-command-to-beam geometry, nominal model and calibration fitting; `look_at` and Rodrigues rotation helpers. |
| `geometry.py` | `CubeGeometry` operations for containment, clamping and point-to-line distances in cube coordinates. |
| `clock_status.py` | `ClockStatus`, PTP status parsing/polling, shared realtime/monotonic/boottime readings and synchronization validity. |
| `sim_clock.py` | Deterministic `SimClock` implementation of the clock interface for simulations and tests. |
| `rt_loop.py` | `RtLoop` and `LoopStats`: paced or periodic loop driver, deadlines, overruns, optional priority/CPU/trace setup and timing histograms. |
| `trace_pin.py` | `TracePin` logic-analyzer GPIO pulse abstraction with a no-hardware simulation spy and bounded pulse implementation. |
| `event_log.py` | Bounded asynchronous JSONL `EventLog`; isolates disk writes from real-time paths and preserves safety events when size constrained. |
| `monitor_link.py` | Best-effort asynchronous monitor push, payload/rate limits and diagnostics/image transport. |
| `node_health.py` | `NodeHealth` resource/clock/loop sampling and software-version identification for monitor health messages. |

## Common message flow

```text
domain object
  -> MessageCodec.encode
  -> StateLink.send
  -> UDP datagram
  -> StateLink drain + SequenceTracker
  -> MessageCodec.decode
  -> receiving node
```

Node-local event logging and monitoring are optional side channels. `MonitorLink` is deliberately
best-effort; it is not part of the control decision path. The node implementations and protocol
consumers are documented in the sibling package guides and [src/README.md](../README.md).
