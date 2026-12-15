---
stage: shared
owner: build-synthesis
status: in_progress
revision: 5
created: 2026-11-02T15:28
updated: 2026-12-15T12:00
input: deploy/ (camera port onto src/common, 2026-12-05; PTP grandmaster on the control node, 2026-12-10; static addresses and /etc/vlt/config.toml, 2026-12-15)
---

# Deployment & Operational Scripts

_Register of every setup, seed/migrate, deploy, rollback and smoke-check script for dev, stage and prod. A script is registered in the same commit that adds it; an undocumented script is the same class of defect as undocumented code (MANIFEST Phase 8)._

| Name | Purpose | Target env(s) | Invocation (copy-paste) | Env vars / secrets | Preconditions | Idempotent / rollback | Traces to | Status |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Camera Pi setup script | Install OS camera/PTP dependencies, disable NTP/Wi-Fi/BT, install `ptp4l` slave, write `/etc/vlt/config.toml`, install `vlt-camera@<id>.service`, set the static `eth0` address of `camera<id>` from `deploy/network.toml` (since 2026-12-15) | Pi 3 camera nodes (prod/stage) | `sudo ./deploy/setup_pi.sh <0|1|2> [repo_dir]`, then `sudo reboot` | none (key-only SSH configured separately) | Raspberry Pi OS (Bookworm, NetworkManager; dhcpcd also handled) with repo cloned (installs `src/` as package `vlt`, creates user `vlt` since 2026-12-10); run as root **while the Pi still has internet** (step 1 uses apt); the static address applies at the reboot, then the Pi belongs on the isolated switch | Re-runnable while online; `systemctl disable` to revert the units; `nmcli connection delete vlt-eth0` and `nmcli connection modify "Wired connection 1" connection.autoconnect yes` to go back to DHCP | NF-VLT-13, NF-VLT-28 | active |
| Control Pi setup script | Same script, role `control`: install OS dependencies (no picamera2), disable NTP/Wi-Fi/BT, install `ptp4l` as grandmaster (`deploy/ptp4l-master.conf`: `masterOnly`, software timestamps, UDPv4, E2E, Sync every 250 ms), create user `vlt`, write `/etc/vlt/config.toml`, install `vlt-control.service` (`deploy/vlt-control.service`; logs `/var/log/vlt`, galvo calibration `/var/lib/vlt`), set the static `eth0` address of `control` | Pi 3 control node (prod/stage) | `sudo ./deploy/setup_pi.sh control [repo_dir]`, then `sudo reboot` | none | as the camera Pi | Re-runnable while online (restarts `ptp4l` with the new config); `systemctl disable vlt-control ptp4l` to revert; back to DHCP as the camera Pi | NF-VLT-5, NF-VLT-13, NF-VLT-24, NF-VLT-28, ADR-VLT-002 | active |
| Static address plan | Single source of the node and laptop addresses on the isolated switch: `192.168.50.0/24`, camera0/1/2 `.10/.11/.12`, control `.20`, galvo `.30`, monitoring laptop `.100` (`monitor_host` `192.168.50.100:5040`); no gateway, no DNS | all nodes, monitoring laptop | read by `setup_pi.sh`; check with `cd src && python3 -m tools.node_config --network ../deploy/network.toml --ip control` | none | — | Edit `deploy/network.toml`, rerun `setup_pi.sh` on every node, reboot | NF-VLT-28, port-map.md §6 | active |
| Node configuration writer | Copy `src/config/config.toml` with `[addresses]` and `monitor_host` from `deploy/network.toml` (both operational, D-15: setup identity unchanged); the units read `/etc/vlt/config.toml`, the repository file stays on `127.0.0.1` for the simulators | Pi nodes (called by `setup_pi.sh` step 6) | `cd src && python3 -m tools.node_config --config config/config.toml --network ../deploy/network.toml --out /etc/vlt/config.toml` | none | `vlt` package installed | Overwrites the output; rerun after any change to `config.toml` or `network.toml` | NF-VLT-28, D-15 | active |
| Monitoring laptop address | Static `192.168.50.100/24` on the Ethernet adapter used on the isolated switch, no gateway, no DNS (Windows, by hand, as administrator) | monitoring laptop | `New-NetIPAddress -InterfaceAlias "Ethernet" -IPAddress 192.168.50.100 -PrefixLength 24` | none | adapter name from `Get-NetAdapter` | `Remove-NetIPAddress -InterfaceAlias "Ethernet" -IPAddress 192.168.50.100`; `Set-NetIPInterface -InterfaceAlias "Ethernet" -Dhcp Enabled` | NF-VLT-28, D-23 | active |

## Notes (human)

<!-- Off limits for all skills. Copied verbatim on every rewrite. -->
