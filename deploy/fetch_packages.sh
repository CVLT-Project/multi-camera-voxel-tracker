#!/usr/bin/env bash
# Download the .deb files that setup_pi.sh installs on the offline nodes (NF-VLT-28).
# Usage: sudo ./fetch_packages.sh [out_dir]     (default: deploy/packages)
#
# Run it on a Pi WITH internet that has the same Raspberry Pi OS release and architecture as the
# nodes, best a freshly flashed card of the node image: apt downloads the named packages and every
# dependency that this Pi lacks, so a Pi with more installed than the nodes gives an incomplete set
# (setup_pi.sh then stops and names the missing package). Writes out_dir/camera/ and
# out_dir/control/, each with the .deb files and SOURCE (OS release and architecture).
# Copy out_dir to deploy/packages/ of the repository copy on each node.
set -euo pipefail

DEPLOY_DIR="$(cd "$(dirname "$0")" && pwd)"
# shellcheck source=packages.sh
source "$DEPLOY_DIR/packages.sh"
OUT="${1:-$DEPLOY_DIR/packages}"

if [[ $EUID -ne 0 ]]; then
  echo "Run as root: sudo $0 [out_dir]" >&2
  exit 1
fi

. /etc/os-release
apt-get update
for role in camera control; do
  dir="$OUT/$role"
  rm -rf "$dir"
  mkdir -p "$dir/partial"
  mapfile -t pkgs < <(role_packages "$role")
  echo "Downloading for $role: ${pkgs[*]}"
  # --reinstall: the named packages are fetched even if this Pi has them installed.
  apt-get install -y --download-only --reinstall --no-install-recommends \
    -o Dir::Cache::archives="$dir" "${pkgs[@]}"
  rm -rf "$dir/partial" "$dir/lock"
  echo "$PRETTY_NAME $(dpkg --print-architecture)" >"$dir/SOURCE"
  echo "  $(find "$dir" -name '*.deb' | wc -l) packages, $(du -sh "$dir" | cut -f1) in $dir"
done
echo "Done. Copy $OUT to deploy/packages/ on every node, then run setup_pi.sh there."
