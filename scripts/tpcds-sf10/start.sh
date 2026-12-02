#!/usr/bin/env bash
# Starts one build of Lakeserve against the Glue TPC-DS tables.
# Usage: start.sh BUILD single PORT CACHE_DIR
#        start.sh BUILD cluster PORT CACHE_PREFIX   (coordinator + 2 workers; mesh on PORT+10, workers PORT+11/12)
# Writes the started process ids to pids/BUILD-MODE and logs to logs/.
set -u
source "$HOME/.config/research-box/storage.sh" 2>/dev/null
W=/mnt/flowbuild/agents/capy-jacob/tpcds-rerun
BUILD=$1; MODE=$2; PORT=$3; CACHE=$4
BIN=$W/bin/lakeserve-$BUILD
mkdir -p $W/pids $W/logs
source $W/glue-catalog.env
eval "$(aws configure export-credentials --profile embrasure --format env)"
export LAKESERVE_SESSION__LAKESERVE__REUSE__ENABLED=false
if [ "$MODE" = single ]; then
  export LAKESERVE_MEMORY__FRACTION=0.2 LAKESERVE_BLOCK_CACHE__DISK__PATH=$CACHE LAKESERVE_BLOCK_CACHE__DISK__SIZE=12884901888
  $BIN coordinator --address 127.0.0.1:$PORT --mesh-address 127.0.0.1:$((PORT+10)) > $W/logs/$BUILD-single.log 2>&1 &
  echo $! > $W/pids/$BUILD-single
  exit 0
fi
export LAKESERVE_MEMORY__FRACTION=0.15 LAKESERVE_BLOCK_CACHE__DISK__SIZE=6442450944
[ -f $W/secret ] || head -c 32 /dev/urandom | base64 > $W/secret
LAKESERVE_BLOCK_CACHE__DISK__PATH=$CACHE-c $BIN coordinator --address 127.0.0.1:$PORT --mesh-address 127.0.0.1:$((PORT+10)) --mesh-secret-file $W/secret > $W/logs/$BUILD-cluster-c.log 2>&1 &
pids=$!
for _ in $(seq 1 100); do (echo > /dev/tcp/127.0.0.1/$((PORT+10))) 2>/dev/null && break; sleep 0.2; done
for i in 1 2; do
  LAKESERVE_BLOCK_CACHE__DISK__PATH=$CACHE-w$i $BIN worker --coordinator 127.0.0.1:$((PORT+10)) --mesh-secret-file $W/secret --id w$i --mesh-address 127.0.0.1:$((PORT+10+i)) > $W/logs/$BUILD-cluster-w$i.log 2>&1 &
  pids="$pids,$!"
done
echo $pids > $W/pids/$BUILD-cluster
