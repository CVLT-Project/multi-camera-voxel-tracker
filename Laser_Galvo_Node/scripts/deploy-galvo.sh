#!/usr/bin/env bash
# Deploy/run galvo-node on a Pi.
# Example: PI=<rp4-ssh-target> GALVO_ARGS="--mode system --backend hw --listen 0.0.0.0:9001 --clock ptp-file" scripts/deploy-galvo.sh run
set -euo pipefail

usage() {
  cat >&2 <<'EOF'
usage: PI=<ssh-host> scripts/deploy-galvo.sh build|run|stop|start|status
optional: DIR=<remote-dir> CARGO=<cargo-command> SERVICE=<systemd-user-service> GALVO_ARGS=<args>
EOF
}

PI="${PI:-}"
DIR="${DIR:-laser_node}"
CARGO="${CARGO:-cargo}"
SERVICE="${SERVICE:-galvo-node}"
MODE="${1:-}"

if [ -z "$PI" ] || [ -z "$MODE" ]; then
  usage
  exit 2
fi

case "$MODE" in
  build)
    ssh "$PI" "cd \"$DIR\" && $CARGO build --release --workspace"
    ;;
  run)
    ssh -t "$PI" "cd \"$DIR\" && $CARGO build --release --workspace && exec ./target/release/galvo-node ${GALVO_ARGS:-}"
    ;;
  stop)
    ssh "$PI" "systemctl --user stop \"$SERVICE\" 2>/dev/null || true"
    ;;
  start)
    ssh "$PI" "systemctl --user start \"$SERVICE\""
    ;;
  status)
    ssh "$PI" "systemctl --user --no-pager status \"$SERVICE\" || true"
    ;;
  *)
    usage
    exit 2
    ;;
esac
