#!/usr/bin/env bash
set -euo pipefail

CARGO="${CARGO:-cargo}"
PORT="${PORT:-19004}"
LOG="${LOG:-/tmp/galvo-loopback-server.log}"
TARGET_AGE_MS="${TARGET_AGE_MS:-3000}"

timeout 5 "$CARGO" run -q -p galvo-node -- --mode system --clock system --target-age-ms "$TARGET_AGE_MS" --listen 127.0.0.1:"$PORT" >"$LOG" 2>&1 &
server=$!
sleep 0.7

sent_ns="$(date +%s%N)"
timeout 2 "$CARGO" run -q -p galvo-node -- --send-target 127.0.0.1:"$PORT" --target-json "{\"x\":0.1,\"y\":-0.1,\"laser\":true,\"epoch\":1,\"sent_ns\":$sent_ns}"

wait "$server" || true
printf '\nserver log:\n'
cat "$LOG"
