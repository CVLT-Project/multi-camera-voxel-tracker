#!/usr/bin/env bash
# Switch SSH on a node to public-key login only (NF-VLT-10, ADR-VLT-014).
# During setup and development the nodes may allow password login (decision 2026-12-15);
# every node must be key-only before the acceptance runs.
# Usage, on the node as the admin user: sudo ./ssh_key_only.sh
# Refuses if that user has no key in ~/.ssh/authorized_keys, so nobody is locked out.
# Revert: sudo rm /etc/ssh/sshd_config.d/10-vlt-key-only.conf && sudo systemctl reload ssh
set -euo pipefail

ADMIN="${SUDO_USER:-}"
if [[ $EUID -ne 0 || -z "$ADMIN" || "$ADMIN" == root ]]; then
  echo "Run it with sudo from the admin user: sudo $0" >&2
  exit 1
fi

KEYS="$(getent passwd "$ADMIN" | cut -d: -f6)/.ssh/authorized_keys"
if ! grep -qE '^(ssh-(ed25519|rsa)|ecdsa-sha2-|sk-)' "$KEYS" 2>/dev/null; then
  echo "No public key in $KEYS." >&2
  echo "Copy the laptop's key first (deployment.md, 'SSH key-only switch'), then run this again." >&2
  exit 1
fi

# sshd takes the first value it reads; files in sshd_config.d are read in name order, so 10-
# wins over 50-cloud-init.conf, which Raspberry Pi Imager writes for password login.
CONF=/etc/ssh/sshd_config.d/10-vlt-key-only.conf
cat >"$CONF" <<'EOF'
# deploy/ssh_key_only.sh: public-key login only (NF-VLT-10, ADR-VLT-014)
PasswordAuthentication no
KbdInteractiveAuthentication no
PermitRootLogin no
EOF
chmod 0644 "$CONF"

sshd -t
if ! sshd -T | grep -qx "passwordauthentication no"; then
  rm -f "$CONF"
  echo "sshd still allows passwords (another setting wins); nothing changed." >&2
  exit 1
fi
systemctl reload ssh
echo "Done: SSH accepts only keys. Keep this session open and test a new login from the laptop:"
echo "  ssh $ADMIN@<node address>                                      (must work, with the key)"
echo "  ssh -o PubkeyAuthentication=no $ADMIN@<node address>           (must be refused)"
