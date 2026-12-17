# `tools` package

`tools/` contains operator and developer command-line programs, rather than services in the live
node path. Run modules from `src/` with `python -m tools.<module> --help`.

## File guide

| File | Contents |
| --- | --- |
| `__init__.py` | Package marker and tools package description. |
| `generate_markers.py` | Reads the configured `MarkerMap` and writes printable A4 PDF sheets or PNG images, including orientation labels and scale/layout details. |
| `check_timing_offset.py` | Offline CN-T7 camera exposure-time offset estimator; triangulates peer rays and measures residuals while estimating one camera's relative timestamp offset. |
| `monitor_demo.py` | Runs a simulated camera/control/galvo world and feeds the monitor for a live dashboard demonstration; options include duration, rendering, injected mis-aim/camera shift and monitor destination. |
| `node_config.py` | Parses a deployment `NetworkPlan`, validates node addresses and renders the shared TOML with installation addresses/monitor host substituted. Used by provisioning to produce each node's config. |

The corresponding inputs and generated reference assets are documented in
[config/README.md](../config/README.md). The runtime services are described in the
[camera](../camera/README.md), [control](../control/README.md) and
[monitor](../monitor/README.md) guides.
