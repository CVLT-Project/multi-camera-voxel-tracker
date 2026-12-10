#!/usr/bin/env bash
set -euo pipefail

BINARY=${BINARY:-./target/debug/galvo-node}
LISTEN_PORT=${LISTEN_PORT:-19023}
STATUS_PORT=${STATUS_PORT:-19024}
LOG=${LOG:-/tmp/galvo-periodic-server.log}

python3 - "$STATUS_PORT" <<'PY' &
import socket, sys, time
port = int(sys.argv[1])
sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
sock.bind(("127.0.0.1", port))
sock.settimeout(2.5)
end = time.time() + 2.5
while time.time() < end:
    try:
        data, _ = sock.recvfrom(4096)
        print("status:", data.decode())
    except TimeoutError:
        pass
PY
python=$!

TARGET_AGE_MS=${TARGET_AGE_MS:-3000}

timeout 5 "$BINARY" --mode bench --backend sim --clock system --status-interval-ms 250 --target-age-ms "$TARGET_AGE_MS" \
  --status-peer "127.0.0.1:$STATUS_PORT" --listen "127.0.0.1:$LISTEN_PORT" >"$LOG" 2>&1 &
server=$!
sleep 0.5

sent_ns="$(date +%s%N)"
timeout 2 "$BINARY" --send-target "127.0.0.1:$LISTEN_PORT" --target-json "{\"x\":0.1,\"y\":-0.1,\"laser\":false,\"epoch\":1,\"sent_ns\":$sent_ns}" || true

wait "$server" || true
wait "$python" || true
printf '\nserver log:\n'
cat "$LOG"
