---
stage: shared
owner: build-synthesis
status: in_progress
revision: 4
created: 2026-11-02T15:28
updated: 2026-12-10T15:00
input: deploy/ (camera port onto src/common, 2026-12-05; PTP grandmaster on the control node, 2026-12-10)
---

# Deployment & Operational Scripts

_Register of every setup, seed/migrate, deploy, rollback and smoke-check script for dev, stage and prod. A script is registered in the same commit that adds it; an undocumented script is the same class of defect as undocumented code (MANIFEST Phase 8)._

| Name | Purpose | Target env(s) | Invocation (copy-paste) | Env vars / secrets | Preconditions | Idempotent / rollback | Traces to | Status |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Camera Pi setup script | Install OS camera/PTP dependencies, disable NTP/Wi-Fi/BT, install `ptp4l` slave and `vlt-camera@<id>.service` | Pi 3 camera nodes (prod/stage) | `sudo ./deploy/setup_pi.sh <0|1|2> [repo_dir]` | none (key-only SSH configured separately) | Raspberry Pi OS with repo cloned (installs `src/` as package `vlt`, creates user `vlt` since 2026-12-10); run as root | Re-runnable; `systemctl disable` to revert | NF-VLT-13, NF-VLT-28 | active |
| Control Pi setup script | Same script, role `control`: install OS dependencies (no picamera2), disable NTP/Wi-Fi/BT, install `ptp4l` as grandmaster (`deploy/ptp4l-master.conf`: `masterOnly`, software timestamps, UDPv4, E2E, Sync every 250 ms), create user `vlt`, install `vlt-control.service` (`deploy/vlt-control.service`; logs `/var/log/vlt`, galvo calibration `/var/lib/vlt`) | Pi 3 control node (prod/stage) | `sudo ./deploy/setup_pi.sh control [repo_dir]` | none | Raspberry Pi OS with repo cloned; run as root | Re-runnable (restarts `ptp4l` with the new config); `systemctl disable vlt-control ptp4l` to revert | NF-VLT-5, NF-VLT-13, NF-VLT-24, NF-VLT-28, ADR-VLT-002 | active |

## Notes (human)

<!-- Off limits for all skills. Copied verbatim on every rewrite. -->
