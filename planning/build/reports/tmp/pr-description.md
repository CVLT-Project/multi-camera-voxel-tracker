The M2 report still described manual-first calibration and left camera acquisition, timing, and several laser-off transitions unresolved. Define the camera-team handoff and reference installation, reconcile startup/shutdown behavior, and refresh the report while keeping Raspberry Pi 3 fixed and the camera model unselected.

- Specify the physical setup, normal-room-light acquisition profile, calibration identities, data contracts, validity limits, and combined accuracy budget. The 640 x 480 / 80-120 fps profile is a qualification target, not measured performance.
- Separate startup preparation from bounded galvo scans, distinguish immediate shutdowns from qualified effect faults/watchdog fallback, and add bounded handling for an unmeasurable spot (F-VLT-42).
- Add camera handoff requirements F-VLT-43/44 and NF-VLT-35, machine-readable profiles/schemas/reference fixtures, aligned ADRs, and a reproducible 10-page M2 report. Preserve the original 6 November PDF; exclude temporary QA renders.

Validation:

- Requirement IDs/order, document revisions, ADR links, unchanged human notes, and the pending architecture gate checked.
- JSON parsing, 30 ms timing / 25 mm accuracy budget totals, and synthetic observation/calibration required-field and 1400-byte wire-cap checks passed.
- All ten report pages rendered and visually reviewed; page bounds/footers checked; the preserved original matches the prior Git version.
- `git diff --check` passed. The report generator includes a bundled-font fallback for non-Windows systems.

Camera-model/driver qualification, physical recordings and Pi 3 performance measurements remain pending. Galvo electrical verification (OQ-4) and full Gate 1 approval are separate open work. No product implementation or achieved hardware performance is claimed.
