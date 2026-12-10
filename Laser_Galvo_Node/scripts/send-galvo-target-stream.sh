#!/usr/bin/env bash
# Send a simple Target stream to a running galvo-node UDP listener.
#
# Example:
#   TARGET_HOST=rp4:9001 COUNT=50 INTERVAL_MS=100 LASER=0 scripts/send-galvo-target-stream.sh
set -euo pipefail

TARGET_HOST=${TARGET_HOST:-rp4:9001}
COUNT=${COUNT:-50}
INTERVAL_MS=${INTERVAL_MS:-100}
LASER=${LASER:-0}
BINARY=${BINARY:-./target/debug/galvo-node}

interval_s=$(awk -v ms="$INTERVAL_MS" 'BEGIN { printf "%.3f", ms/1000.0 }')

if [ "$LASER" = "1" ]; then
  laser=true
else
  laser=false
fi

epoch=0
awk -v n="$COUNT" 'BEGIN {
  for (i = 0; i < n; i++) {
    phase = i * 0.25;
    printf "%.6f %.6f\n", sin(phase), cos(phase);
  }
}' | while read -r x y; do
  epoch=$((epoch + 1))
  sent_ns=$(date +%s%N)
  timeout 1 "$BINARY" --send-target "$TARGET_HOST" --target-json "{\"x\":$x,\"y\":$y,\"laser\":$laser,\"epoch\":$epoch,\"sent_ns\":$sent_ns}"
  sleep "$interval_s"
done
