#!/usr/bin/env bash
# Provision a Raspberry Pi 3 Model B+ camera node or the control node (NF-VLT-5, NF-VLT-13, NF-VLT-28).
# Usage: sudo ./setup_pi.sh <camera_id: 0|1|2 | control> [repo_dir]
# Camera node: ptp4l as slave, vlt-camera@<id>.service.
# Control node: ptp4l as grandmaster (ADR-VLT-002), vlt-control.service.
# Both: node configuration /etc/vlt/config.toml and a static eth0 address from deploy/network.toml
# (NF-VLT-28). The address takes effect at the next reboot, so an SSH session over the old address
# survives the run.
# Flow: flash the image, connect the Pi to the internet once, run this script, reboot, move the Pi
# to the isolated switch (NF-VLT-28). The node is then complete; nothing needs internet afterwards.
# OS packages: installed online with apt. Optional, for a node without internet: if
# deploy/packages/<camera|control>/ holds .deb files (deploy/fetch_packages.sh), they are installed
# from there without network instead. pip installs src/ offline in both cases.
set -euo pipefail

ROLE="${1:-}"
if [[ ! "$ROLE" =~ ^([012]|control)$ ]]; then
  echo "Usage: sudo $0 <camera_id: 0|1|2 | control> [repo_dir]" >&2
  exit 1
fi

# Absolute paths: apt-get takes a local .deb only as an absolute or ./ path.
REPO_DIR="$(realpath "${2:-/opt/vlt/multi-camera-voxel-tracker}")"
PKG_DIR="$REPO_DIR/src"
DEPLOY_DIR="$REPO_DIR/deploy"

if [[ "$ROLE" == control ]]; then
  PKG_ROLE="control"
  PTP_CONF="ptp4l-master.conf"
  PTP_DESC="IEEE 1588 PTP Grandmaster (software timestamping)"
  UNIT="vlt-control.service"
  UNIT_FILE="vlt-control.service"
  NODE="control"
else
  PKG_ROLE="camera"
  PTP_CONF="ptp4l-slave.conf"
  PTP_DESC="IEEE 1588 PTP Slave (software timestamping)"
  UNIT="vlt-camera@${ROLE}.service"
  UNIT_FILE="vlt-camera@.service"
  NODE="camera${ROLE}"
fi
NETWORK_PLAN="$DEPLOY_DIR/network.toml"
NODE_CONFIG="/etc/vlt/config.toml"
LOCAL_PKGS="$(realpath -m "${VLT_PACKAGES:-$DEPLOY_DIR/packages/$PKG_ROLE}")"
# shellcheck source=packages.sh
source "$DEPLOY_DIR/packages.sh"
mapfile -t PKGS < <(role_packages "$PKG_ROLE")

missing_packages() {
  local p
  for p in "${PKGS[@]}"; do
    dpkg-query -W -f='${Status}' "$p" 2>/dev/null | grep -q "install ok installed" || echo "$p"
  done
}

echo "[1/8] Installing OS packages (${PKGS[*]})..."
mapfile -t MISSING < <(missing_packages)
shopt -s nullglob
DEBS=("$LOCAL_PKGS"/*.deb)
shopt -u nullglob
if (( ${#MISSING[@]} == 0 )); then
  echo "  all installed already"
elif (( ${#DEBS[@]} == 0 )); then
  echo "  online with apt (missing: ${MISSING[*]})"
  # On a fresh image apt-daily may hold the apt locks right after boot: stop it (step 2 masks it
  # for good) and wait for any lock still held.
  systemctl stop apt-daily.timer apt-daily-upgrade.timer apt-daily.service apt-daily-upgrade.service 2>/dev/null || true
  if ! apt-get -o DPkg::Lock::Timeout=600 update \
      || ! apt-get -o DPkg::Lock::Timeout=600 install -y --no-install-recommends "${MISSING[@]}"; then
    echo "apt failed. The Pi needs internet for this step (once, before it goes to the switch)," >&2
    echo "or .deb files in $LOCAL_PKGS (deploy/fetch_packages.sh)." >&2
    exit 1
  fi
else
  echo "  offline from $LOCAL_PKGS (missing: ${MISSING[*]})"
  . /etc/os-release
  HERE="$PRETTY_NAME $(dpkg --print-architecture)"
  if [[ -f "$LOCAL_PKGS/SOURCE" && "$(cat "$LOCAL_PKGS/SOURCE")" != "$HERE" ]]; then
    echo "  warning: packages fetched on '$(cat "$LOCAL_PKGS/SOURCE")', this node is '$HERE'" >&2
  fi
  # --no-download: never touch the network; a dependency missing from $LOCAL_PKGS stops here.
  apt-get -o DPkg::Lock::Timeout=600 install -y --no-install-recommends --no-download "${DEBS[@]}"
fi
mapfile -t MISSING < <(missing_packages)
if (( ${#MISSING[@]} > 0 )); then
  echo "Still missing after the install: ${MISSING[*]}" >&2
  exit 1
fi

echo "[2/8] Disabling NTP, automatic updates, Wi-Fi, and Bluetooth per NF-VLT-28..."
systemctl disable --now systemd-timesyncd 2>/dev/null || true
systemctl disable --now ntp 2>/dev/null || true
systemctl disable --now chrony 2>/dev/null || true
# No automatic updates (NF-VLT-28): the apt timers ship with every image; unattended-upgrades and
# PackageKit only if installed. Masked, so nothing starts them again; apt-get by hand still works.
AUTO_UPDATE_UNITS=(apt-daily.timer apt-daily-upgrade.timer apt-daily.service apt-daily-upgrade.service
  unattended-upgrades.service packagekit.service)
systemctl stop "${AUTO_UPDATE_UNITS[@]}" 2>/dev/null || true
systemctl mask "${AUTO_UPDATE_UNITS[@]}" >/dev/null
cat >/etc/apt/apt.conf.d/99vlt-no-auto-updates <<'APT_EOF'
// deploy/setup_pi.sh: no automatic updates on a node (NF-VLT-28)
APT::Periodic::Enable "0";
APT::Periodic::Update-Package-Lists "0";
APT::Periodic::Unattended-Upgrade "0";
APT_EOF
systemctl disable --now wpa_supplicant 2>/dev/null || true
systemctl disable --now bluetooth 2>/dev/null || true
systemctl disable --now hciuart 2>/dev/null || true
rfkill block wifi bluetooth 2>/dev/null || true
# Wi-Fi is never used on a node (setup runs over Ethernet), so it stays off for good: the firmware
# switches the radios off from the next boot, NetworkManager keeps Wi-Fi off, and no Wi-Fi profile
# is left that could connect and bring a default route.
BOOT_CONFIG=/boot/firmware/config.txt
[[ -f "$BOOT_CONFIG" ]] || BOOT_CONFIG=/boot/config.txt
if [[ -f "$BOOT_CONFIG" ]]; then
  sed -i '/^# vlt-radio-begin/,/^# vlt-radio-end/d' "$BOOT_CONFIG"
  cat >>"$BOOT_CONFIG" <<'BOOT_EOF'
# vlt-radio-begin (deploy/setup_pi.sh, NF-VLT-28: no Wi-Fi, no Bluetooth)
[all]
dtoverlay=disable-wifi
dtoverlay=disable-bt
# vlt-radio-end
BOOT_EOF
else
  echo "  warning: no config.txt found, Wi-Fi and Bluetooth are only blocked by rfkill" >&2
fi
if command -v nmcli >/dev/null 2>&1; then
  nmcli radio wifi off 2>/dev/null || true
  nmcli -t -f NAME,TYPE connection show | while IFS=: read -r name type; do
    if [[ "$type" == "802-11-wireless" ]]; then
      nmcli connection delete "$name" >/dev/null
      echo "  removed Wi-Fi profile $name"
    fi
  done
fi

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

# The nodes report `git rev-parse` of this tree as their software version (common/node_health.py).
# The tree belongs to root and the service runs as vlt: without this, git refuses the tree.
if [[ -d "$REPO_DIR/.git" ]] && ! git config --system --get-all safe.directory 2>/dev/null | grep -qxF "$REPO_DIR"; then
  git config --system --add safe.directory "$REPO_DIR"
fi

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
  # Raspberry Pi OS Trixie (D-12) and Bookworm. Own profile, the DHCP profiles on eth0 stop connecting automatically.
  nmcli -t -f NAME,DEVICE,TYPE connection show | while IFS=: read -r name _ type; do
    if [[ "$type" == "802-3-ethernet" && "$name" != "vlt-eth0" ]]; then
      nmcli connection modify "$name" connection.autoconnect no
    fi
  done
  NM_SETTINGS=(connection.interface-name eth0 connection.autoconnect yes ipv4.method manual ipv4.addresses "$NODE_IP"
    ipv4.never-default yes ipv4.ignore-auto-dns yes ipv6.method disabled)
  if nmcli connection show vlt-eth0 >/dev/null 2>&1; then
    # Rerun: change the profile in place, never delete it. An SSH session over the switch runs
    # on this profile; deleting it would cut the session and could stop the script halfway.
    nmcli connection modify vlt-eth0 "${NM_SETTINGS[@]}"
  else
    nmcli connection add type ethernet con-name vlt-eth0 "${NM_SETTINGS[@]}" >/dev/null
  fi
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
