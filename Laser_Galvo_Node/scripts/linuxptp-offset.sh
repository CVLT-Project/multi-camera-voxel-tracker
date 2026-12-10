#!/usr/bin/env bash
# Write a small JSON PTP offset file that galvo-node can consume.
# Run on the node:  scripts/linuxptp-offset.sh /var/lib/galvo-node/ptp-offset.json
set -euo pipefail

OUT="${1:-/var/lib/galvo-node/ptp-offset.json}"
mkdir -p "$(dirname "$OUT")"

latest=""
latest="$(journalctl --user -u ptp4l --no-pager -n 1 2>/dev/null || true)"
if [ -z "$latest" ]; then
  latest="$(journalctl -u ptp4l --no-pager -n 1 2>/dev/null || true)"
fi
if [ -z "$latest" ]; then
  latest="$(ptp4l --no-persistent --timestamp 2>&1 | tail -n 1 || true)"
fi

offset="$(printf '%s\n' "$latest" | awk '{ for (i=1; i<=NF; i++) if ($i == "offset") { v=$(i+1); gsub(/[^0-9-]/, "", v); if (v != "") print v } }' | tail -n 1)"

if [ -z "$offset" ]; then
  printf '{"valid":false,"offset_ns":0}\n' > "$OUT"
  exit 0
fi

printf '{"valid":true,"offset_ns":%s}\n' "$offset" > "$OUT"
