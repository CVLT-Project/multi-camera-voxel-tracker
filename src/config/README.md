# `config` assets

This folder holds the installation's shared configuration and geometry/calibration inputs. The
runtime loads `config.toml`; `SetupIdentity` binds setup-relevant inputs into a revision so nodes can
reject stale or mismatched calibration. Provisioning may render the shared TOML with deployment
addresses before installing it on a node.

| File | Contents |
| --- | --- |
| `config.toml` | Shared installation settings: profile, cube and ball dimensions, galvo command bounds/model spacing, camera pose-check thresholds, monitor endpoint/image policy, node addresses, trace pins and kill-switch GPIO. Default addresses are loopback for local tests. |
| `camera_profile.json` | Versioned VLT-CAM-1 hardware/capture/calibration profile: sensor and node model, frame size/intrinsics baseline, frame-rate/exposure/row timing limits, ArUco requirements, calibration bounds and camera mount/aim coordinates. |
| `marker_map_400mm.json` | `DICT_4X4_50` marker inventory, coded/white-margin dimensions, and IDs 0-11 with four measured corners in cube millimetres on floor, far-x and far-y planes. |
| `markers_400mm_a4.pdf` | Print-ready A4 sheets derived from the marker map: one marker per page with orientation and physical-scale guidance. Keep printing at actual size. |

These are inputs, not generated runtime state. Calibration files and logs are written to the
paths configured by the node or deployment scripts, not into this directory. See
[tools/README.md](../tools/README.md) for marker generation and config rendering.
