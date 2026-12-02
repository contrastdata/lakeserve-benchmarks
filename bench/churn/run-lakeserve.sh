#!/usr/bin/env bash
# Restarts the Lakeserve coordinator in the background.
# Usage: run-lakeserve.sh [--cold] [BINARY] [ENVFILE]   (--cold also empties the block cache)
COLD=0
if [ "${1:-}" = --cold ]; then COLD=1; shift; fi
BIN=${1:-$HOME/bin/lakeserve}
ENVFILE=${2:-$HOME/lakeserve-glue.env}
if [ -f ~/lakeserve.pid ]; then
  kill "$(cat ~/lakeserve.pid)" 2>/dev/null
  while kill -0 "$(cat ~/lakeserve.pid)" 2>/dev/null; do sleep 0.1; done
fi
[ $COLD = 1 ] && rm -rf /mnt/nvme/cache
# The block cache leaves alone files it did not name, such as those of earlier layouts: remove
# them.
[ -d /mnt/nvme/cache ] && LC_ALL=C find /mnt/nvme/cache -mindepth 1 -maxdepth 2 -type f -regextype posix-extended ! -regex '.*/[0-9a-f]{3}/[0-9a-f]{32}-[0-9a-f]{16}-[0-9a-f]{1,8}' -delete
source "$ENVFILE"
LAKESERVE_BLOCK_CACHE__DISK__PATH=/mnt/nvme/cache LAKESERVE_BLOCK_CACHE__DISK__SIZE=$((200 << 30)) \
  nohup "$BIN" coordinator --metrics-address 127.0.0.1:9464 > ~/lakeserve.log 2>&1 &
echo $! > ~/lakeserve.pid
for i in $(seq 1 50); do grep -q "Spark Connect endpoint listening" ~/lakeserve.log && break; sleep 0.2; done
tail -1 ~/lakeserve.log
