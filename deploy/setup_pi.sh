#!/usr/bin/env bash
# Provision a Raspberry Pi 3 Model B+ camera node or the control node (NF-VLT-5, NF-VLT-13, NF-VLT-28).
# Usage: sudo ./setup_pi.sh <camera_id: 0|1|2 | control> [repo_dir]
# Camera node: ptp4l as slave, vlt-camera@<id>.service.
# Control node: ptp4l as grandmaster (ADR-VLT-002), vlt-control.service.
set -euo pipefail

ROLE="${1:-}"
if [[ ! "$ROLE" =~ ^([012]|control)$ ]]; then
  echo "Usage: sudo $0 <camera_id: 0|1|2 | control> [repo_dir]" >&2
  exit 1
fi

REPO_DIR="${2:-/opt/vlt/multi-camera-voxel-tracker}"
PKG_DIR="$REPO_DIR/src"
DEPLOY_DIR="$REPO_DIR/deploy"

if [[ "$ROLE" == control ]]; then
  CAMERA_PKGS=()
  PTP_CONF="ptp4l-master.conf"
  PTP_DESC="IEEE 1588 PTP Grandmaster (software timestamping)"
  UNIT="vlt-control.service"
  UNIT_FILE="vlt-control.service"
else
  CAMERA_PKGS=(python3-picamera2)
  PTP_CONF="ptp4l-slave.conf"
  PTP_DESC="IEEE 1588 PTP Slave (software timestamping)"
  UNIT="vlt-camera@${ROLE}.service"
  UNIT_FILE="vlt-camera@.service"
fi

echo "[1/6] Installing OS packages (OpenCV, NumPy, linuxptp, gpiozero${CAMERA_PKGS:+, picamera2})..."
apt-get update
apt-get install -y --no-install-recommends \
  "${CAMERA_PKGS[@]}" \
  python3-opencv \
  python3-numpy \
  python3-gpiozero \
  python3-pip \
  linuxptp

echo "[2/6] Disabling NTP, Wi-Fi, and Bluetooth per NF-VLT-28..."
systemctl disable --now systemd-timesyncd 2>/dev/null || true
systemctl disable --now ntp 2>/dev/null || true
systemctl disable --now wpa_supplicant 2>/dev/null || true
systemctl disable --now bluetooth 2>/dev/null || true
rfkill block wifi bluetooth 2>/dev/null || true

echo "[3/6] Installing ptp4l configuration ($PTP_CONF)..."
install -d /etc/linuxptp
install -m 0644 "$DEPLOY_DIR/$PTP_CONF" /etc/linuxptp/ptp4l.conf
cat >/etc/systemd/system/ptp4l.service <<UNIT_EOF
[Unit]
Description=$PTP_DESC
After=network-online.target
Wants=network-online.target

[Service]
ExecStart=/usr/sbin/ptp4l -f /etc/linuxptp/ptp4l.conf -i eth0 -S
Restart=always
RestartSec=2

[Install]
WantedBy=multi-user.target
UNIT_EOF
systemctl daemon-reload
systemctl enable ptp4l.service
systemctl restart ptp4l.service

echo "[4/6] Creating the service user vlt..."
id vlt >/dev/null 2>&1 || useradd --system --user-group --no-create-home --shell /usr/sbin/nologin vlt
usermod -a -G video,gpio vlt

echo "[5/6] Installing the vlt package (src/) offline (--no-index --no-build-isolation)..."
pip3 install --break-system-packages --no-deps --no-index --no-build-isolation -e "$PKG_DIR"

echo "[6/6] Installing systemd unit $UNIT..."
install -m 0644 "$DEPLOY_DIR/$UNIT_FILE" "/etc/systemd/system/$UNIT_FILE"
systemctl daemon-reload
systemctl enable "$UNIT"
echo "Done. Review $PKG_DIR/config/config.toml and start with: sudo systemctl start $UNIT"
