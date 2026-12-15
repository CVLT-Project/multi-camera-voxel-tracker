#!/usr/bin/env bash
# Provision a Raspberry Pi 3 Model B+ camera node or the control node (NF-VLT-5, NF-VLT-13, NF-VLT-28).
# Usage: sudo ./setup_pi.sh <camera_id: 0|1|2 | control> [repo_dir]
# Camera node: ptp4l as slave, vlt-camera@<id>.service.
# Control node: ptp4l as grandmaster (ADR-VLT-002), vlt-control.service.
# Both: node configuration /etc/vlt/config.toml and a static eth0 address from deploy/network.toml
# (NF-VLT-28). The address takes effect at the next reboot, so an SSH session over the old address
# survives the run. Packages come from the internet: run the script before moving the Pi to the
# isolated switch, which has no gateway.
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
  NODE="control"
else
  CAMERA_PKGS=(python3-picamera2)
  PTP_CONF="ptp4l-slave.conf"
  PTP_DESC="IEEE 1588 PTP Slave (software timestamping)"
  UNIT="vlt-camera@${ROLE}.service"
  UNIT_FILE="vlt-camera@.service"
  NODE="camera${ROLE}"
fi
NETWORK_PLAN="$DEPLOY_DIR/network.toml"
NODE_CONFIG="/etc/vlt/config.toml"

echo "[1/8] Installing OS packages (OpenCV, NumPy, linuxptp, gpiozero${CAMERA_PKGS:+, picamera2})..."
apt-get update
apt-get install -y --no-install-recommends \
  "${CAMERA_PKGS[@]}" \
  python3-opencv \
  python3-numpy \
  python3-gpiozero \
  python3-pip \
  linuxptp

echo "[2/8] Disabling NTP, Wi-Fi, and Bluetooth per NF-VLT-28..."
systemctl disable --now systemd-timesyncd 2>/dev/null || true
systemctl disable --now ntp 2>/dev/null || true
systemctl disable --now wpa_supplicant 2>/dev/null || true
systemctl disable --now bluetooth 2>/dev/null || true
rfkill block wifi bluetooth 2>/dev/null || true

echo "[3/8] Installing ptp4l configuration ($PTP_CONF)..."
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

echo "[4/8] Creating the service user vlt..."
id vlt >/dev/null 2>&1 || useradd --system --user-group --no-create-home --shell /usr/sbin/nologin vlt
usermod -a -G video,gpio vlt

echo "[5/8] Installing the vlt package (src/) offline (--no-index --no-build-isolation)..."
pip3 install --break-system-packages --no-deps --no-index --no-build-isolation -e "$PKG_DIR"

echo "[6/8] Writing the node configuration $NODE_CONFIG (addresses from $NETWORK_PLAN)..."
# src/config/config.toml stays on 127.0.0.1 for the simulators; the units read $NODE_CONFIG.
(cd "$PKG_DIR" && python3 -m tools.node_config --config config/config.toml \
  --network "$NETWORK_PLAN" --out "$NODE_CONFIG")
chmod 0644 "$NODE_CONFIG"

echo "[7/8] Installing systemd unit $UNIT..."
install -m 0644 "$DEPLOY_DIR/$UNIT_FILE" "/etc/systemd/system/$UNIT_FILE"
systemctl daemon-reload
systemctl enable "$UNIT"

echo "[8/8] Static address on eth0 (NF-VLT-28: no gateway, no DNS, no default route)..."
NODE_IP="$(cd "$PKG_DIR" && python3 -m tools.node_config --network "$NETWORK_PLAN" --ip "$NODE")"
if systemctl is-active --quiet NetworkManager; then
  # Raspberry Pi OS Bookworm. Own profile, the DHCP profiles on eth0 stop connecting automatically.
  nmcli -t -f NAME,DEVICE,TYPE connection show | while IFS=: read -r name _ type; do
    if [[ "$type" == "802-3-ethernet" && "$name" != "vlt-eth0" ]]; then
      nmcli connection modify "$name" connection.autoconnect no
    fi
  done
  nmcli connection delete vlt-eth0 >/dev/null 2>&1 || true
  nmcli connection add type ethernet ifname eth0 con-name vlt-eth0 autoconnect yes \
    ipv4.method manual ipv4.addresses "$NODE_IP" ipv4.never-default yes ipv4.ignore-auto-dns yes \
    ipv6.method disabled >/dev/null
elif [[ -f /etc/dhcpcd.conf ]]; then
  # Older images with dhcpcd: replace our marked block.
  sed -i '/^# vlt-static-begin/,/^# vlt-static-end/d' /etc/dhcpcd.conf
  cat >>/etc/dhcpcd.conf <<DHCPCD_EOF
# vlt-static-begin (deploy/setup_pi.sh, NF-VLT-28)
interface eth0
static ip_address=$NODE_IP
nogateway
nohook resolv.conf
# vlt-static-end
DHCPCD_EOF
else
  echo "Neither NetworkManager nor dhcpcd found: set $NODE_IP on eth0 by hand." >&2
  exit 1
fi

echo "Done. $NODE gets $NODE_IP on eth0 after the reboot: sudo reboot"
echo "Then start with: sudo systemctl start $UNIT (configuration: $NODE_CONFIG)"
