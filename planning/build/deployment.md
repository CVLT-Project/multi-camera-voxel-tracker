---
stage: shared
owner: build-synthesis
status: in_progress
revision: 3
created: 2026-11-02T15:28
updated: 2026-12-05T15:55
input: deploy/ (camera port onto src/common, 2026-12-05)
---

# Deployment & Operational Scripts

_Register of every setup, seed/migrate, deploy, rollback and smoke-check script for dev, stage and prod. A script is registered in the same commit that adds it; an undocumented script is the same class of defect as undocumented code (MANIFEST Phase 8)._

| Name | Purpose | Target env(s) | Invocation (copy-paste) | Env vars / secrets | Preconditions | Idempotent / rollback | Traces to | Status |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Camera Pi setup script | Install OS camera/PTP dependencies, disable NTP/Wi-Fi/BT, install `ptp4l` slave and `vlt-camera@<id>.service` | Pi 3 camera nodes (prod/stage) | `sudo ./deploy/setup_pi.sh <0|1|2> [repo_dir]` | none (key-only SSH configured separately) | Raspberry Pi OS with repo cloned (installs `src/` as package `vlt`); run as root | Re-runnable; `systemctl disable` to revert | NF-VLT-13, NF-VLT-28 | active |

## Notes (human)

<!-- Off limits for all skills. Copied verbatim on every rewrite. -->
