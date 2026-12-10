# Laser control from C and Rust

The current laser node is `galvo-node`. On the Pi4 bench it runs as:

```text
galvo-node --mode system --backend hw --listen 0.0.0.0:9001 --clock system --status-interval-ms 50 --no-estop
```

Control is by sending one UDP JSON `Target` message and reading the JSON `GalvoStatus` reply.

## Target JSON

```json
{
  "x": 0.0,
  "y": 0.0,
  "laser": true,
  "epoch": 1,
  "sent_ns": 1796299000000000000
}
```

- `x`, `y`: normalized galvo field from `-1.0` to `1.0`.
- `laser`: `true` requests laser enable, `false` parks the laser.
- `epoch`: monotonic target sequence number; increase it for each new target.
- `sent_ns`: Unix time in nanoseconds when the target was sent.
- Default target age limit: 200 ms. If `GalvoStatus.laser_off_reason` is `StaleTarget`, your sender clock is too old relative to the Pi or the network/program startup was too slow.

## C client

Build:

```bash
cd Laser_Galvo_Node/examples
gcc -Wall -Wextra -std=c99 laser_control.c -o laser_control
```

Run:

```bash
./laser_control
```

Laser on:

```bash
GALVO_LASER=on ./laser_control
```

Laser off/park:

```bash
GALVO_LASER=off ./laser_control
```

If the PC clock is behind the Pi by about 2.6 seconds, add that offset:

```bash
GALVO_CLOCK_ADJUST_NS=2600000000 GALVO_LASER=on ./laser_control
```

## Rust client

Build/run:

```bash
cd Laser_Galvo_Node/examples/rust_client
cargo run
```

Laser on:

```bash
GALVO_LASER=on cargo run
```

Laser off/park:

```bash
GALVO_LASER=off cargo run
```

Clock offset workaround:

```bash
GALVO_CLOCK_ADJUST_NS=2600000000 GALVO_LASER=on cargo run
```

## Status output example

```json
{
  "epoch": 1,
  "sequence": 12,
  "timestamp_ns": 1796299000000000000,
  "clock_valid": false,
  "clock_offset_ns": 0,
  "laser_on": true,
  "laser_off_reason": null,
  "kill_switch_pressed": false,
  "underruns": 0,
  "short_writes": 0,
  "decisions": {
    "targets_total": 1,
    "targets_applied": 1,
    "targets_blocked": 0,
    "targets_clamped": 0,
    "stale_rejects": 0,
    "invalid_rejects": 0,
    "safety_blocks": 0
  }
}
```

## Safety notes

- The Pi4 service currently has no physical GPIO17 e-stop enabled.
- The laser only turns on if the target is fresh, finite, inside the clamp/model limits, and not blocked by safety state.
- To stop immediately, send `laser:false`.
- For quick manual testing, the Tkinter GUI is still the easiest:

```bash
python3 scripts/galvo-control-gui.py --address rp4:9001
```
