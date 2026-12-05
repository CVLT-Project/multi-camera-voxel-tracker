#!/usr/bin/env bash
# Provision a Raspberry Pi 3 Model B+ camera node (NF-VLT-13, NF-VLT-28).
# Usage: sudo ./setup_pi.sh <camera_id: 0|1|2> [repo_dir]
set -euo pipefail

CAM_ID="${1:-}"
if [[ ! "$CAM_ID" =~ ^[012]$ ]]; then
  echo "Usage: sudo $0 <camera_id: 0|1|2> [repo_dir]" >&2
  exit 1
fi

REPO_DIR="${2:-/opt/vlt/multi-camera-voxel-tracker}"
PKG_DIR="$REPO_DIR/src"
DEPLOY_DIR="$REPO_DIR/deploy"

echo "[1/5] Installing OS packages (picamera2, OpenCV, NumPy, linuxptp, gpiozero)..."
apt-get update
apt-get install -y --no-install-recommends \
  python3-picamera2 \
  python3-opencv \
  python3-numpy \
  python3-gpiozero \
  python3-pip \
  linuxptp

echo "[2/5] Disabling NTP, Wi-Fi, and Bluetooth per NF-VLT-28..."
systemctl disable --now systemd-timesyncd 2>/dev/null || true
systemctl disable --now ntp 2>/dev/null || true
systemctl disable --now wpa_supplicant 2>/dev/null || true
systemctl disable --now bluetooth 2>/dev/null || true
rfkill block wifi bluetooth 2>/dev/null || true

echo "[3/5] Installing ptp4l slave configuration..."
install -d /etc/linuxptp
install -m 0644 "$DEPLOY_DIR/ptp4l-slave.conf" /etc/linuxptp/ptp4l.conf
cat >/etc/systemd/system/ptp4l.service <<'EOF'
[Unit]
Description=IEEE 1588 PTP Slave (software timestamping)
After=network-online.target
Wants=network-online.target

[Service]
ExecStart=/usr/sbin/ptp4l -f /etc/linuxptp/ptp4l.conf -i eth0 -S
Restart=always
RestartSec=2

[Install]
WantedBy=multi-user.target
EOF
systemctl daemon-reload
systemctl enable --now ptp4l.service

echo "[4/5] Installing the vlt package (src/) offline (--no-index --no-build-isolation)..."
pip3 install --break-system-packages --no-deps --no-index --no-build-isolation -e "$PKG_DIR"

echo "[5/5] Installing systemd unit vlt-camera@${CAM_ID}.service..."
install -m 0644 "$DEPLOY_DIR/vlt-camera@.service" /etc/systemd/system/vlt-camera@.service
systemctl daemon-reload
systemctl enable "vlt-camera@${CAM_ID}.service"
echo "Done. Review /etc/vlt/config.toml and start with: sudo systemctl start vlt-camera@${CAM_ID}.service"
