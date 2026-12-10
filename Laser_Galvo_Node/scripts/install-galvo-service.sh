#!/usr/bin/env bash
# Install/refresh the user-level systemd service for galvo-node on the Pi.
#
# Example:
#   PI=david@rp4 scripts/install-galvo-service.sh
#   PI=david@rp4 GALVO_SERVICE_ARGS="--mode system --backend hw --listen 0.0.0.0:9001 --clock system" \
#     scripts/install-galvo-service.sh
#
# The default leaves --no-estop enabled until the GPIO17 emergency-stop input is physically wired and verified.
# After wiring, install again with GALVO_SERVICE_ARGS without --no-estop.
set -euo pipefail

PI=${PI:-david@rp4}
DIR=${DIR:-laser_node}
SERVICE=${SERVICE:-galvo-node}
OLD_SERVICE=${OLD_SERVICE:-laser-node}
BIN=${BIN:-"%h/$DIR/target/release/galvo-node"}
GALVO_SERVICE_ARGS=${GALVO_SERVICE_ARGS:-"--mode system --backend hw --listen 0.0.0.0:9001 --clock system --status-interval-ms 50 --target-age-ms 3000 --no-estop"}

ssh "$PI" bash -s <<EOF
set -euo pipefail
mkdir -p ~/.config/systemd/user
cat > ~/.config/systemd/user/$SERVICE.service <<'UNIT'
[Unit]
Description=galvo-node: Target/GalvoStatus safety facade over ALSA DAC and GPIO laser output
After=sound.target network-online.target
StartLimitIntervalSec=0

[Service]
ExecStart=$BIN $GALVO_SERVICE_ARGS
Restart=on-failure
RestartSec=3

[Install]
WantedBy=default.target
UNIT
systemctl --user daemon-reload
systemctl --user disable --now $OLD_SERVICE 2>/dev/null || true
systemctl --user enable "$SERVICE"
systemctl --user restart "$SERVICE"
sleep 2
systemctl --user --no-pager status "$SERVICE"
loginctl enable-linger "$(id -un)" 2>/dev/null || true
EOF
