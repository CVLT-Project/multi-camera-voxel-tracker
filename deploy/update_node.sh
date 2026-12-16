#!/usr/bin/env bash
# Update one node's code from a git bundle the laptop copied over (no internet on the switch).
# Called by deploy/update_nodes.ps1 on the laptop; runs on the node as root:
#
#   sudo ./update_node.sh <0|1|2|control> <branch> <bundle>
#
# 1. checks out <branch> exactly as it is in the bundle (local changes to tracked files on the
#    node are discarded; the node then reports the laptop's commit as its software version),
# 2. reruns setup_pi.sh if the update touched deploy/, src/pyproject.toml or src/config/config.toml
#    (units, ptp4l, the vlt package or /etc/vlt/config.toml may have to change),
# 3. restarts the node service and checks that it stays up for 10 s.
set -euo pipefail

ROLE="${1:-}"
BRANCH="${2:-}"
BUNDLE="${3:-}"
REPO_DIR="${VLT_REPO_DIR:-/opt/vlt/multi-camera-voxel-tracker}"
SETTLE_S="${VLT_SETTLE_S:-10}"

case "$ROLE" in
  0|1|2)   UNIT="vlt-camera@$ROLE" ;;
  control) UNIT="vlt-control" ;;
  *) echo "usage: sudo $0 <0|1|2|control> <branch> <bundle>" >&2; exit 2 ;;
esac
if [[ -z "$BRANCH" || ! -f "$BUNDLE" ]]; then
  echo "usage: sudo $0 <0|1|2|control> <branch> <bundle>  (bundle file not found: '$BUNDLE')" >&2
  exit 2
fi
if [[ $EUID -ne 0 ]]; then
  echo "run as root: sudo $0 $*" >&2
  exit 1
fi

if [[ ! -d "$REPO_DIR/.git" ]]; then
  echo "$REPO_DIR is no git clone: set the node up first (README, Running on the hardware)" >&2
  exit 1
fi
if ! verify_out="$(git -C "$REPO_DIR" bundle verify -q "$BUNDLE" 2>&1)"; then
  echo "bundle check failed in $REPO_DIR:" >&2
  echo "$verify_out" >&2
  exit 1
fi
OLD="$(git -C "$REPO_DIR" rev-parse HEAD)"
git -C "$REPO_DIR" fetch -q "$BUNDLE" "+refs/heads/$BRANCH:refs/remotes/laptop/$BRANCH"
git -C "$REPO_DIR" checkout -q -f -B "$BRANCH" "refs/remotes/laptop/$BRANCH"
NEW="$(git -C "$REPO_DIR" rev-parse HEAD)"

if [[ "$OLD" == "$NEW" ]]; then
  echo "already at $(git -C "$REPO_DIR" log --oneline -1); nothing to do"
  exit 0
fi
echo "updated ${OLD:0:7} -> $(git -C "$REPO_DIR" log --oneline -1)"

if ! git -C "$REPO_DIR" diff --quiet "$OLD" "$NEW" -- deploy src/pyproject.toml src/config/config.toml; then
  echo "deploy files changed: rerunning setup_pi.sh $ROLE"
  "$REPO_DIR/deploy/setup_pi.sh" "$ROLE"
fi

systemctl restart "$UNIT"
restarts_before="$(systemctl show -p NRestarts --value "$UNIT")"
sleep "$SETTLE_S"
restarts_after="$(systemctl show -p NRestarts --value "$UNIT")"
if systemctl is-active --quiet "$UNIT" && [[ "$restarts_before" == "$restarts_after" ]]; then
  echo "$UNIT running"
else
  echo "$UNIT is not staying up; last log lines:" >&2
  journalctl -u "$UNIT" -n 20 --no-pager >&2 || true
  exit 1
fi
