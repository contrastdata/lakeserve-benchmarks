#!/bin/bash
# w4redo.sh: after the BI runs, redo the fix1 4-worker rungs that the 09:48/09:51 Spot evictions cut short.
set -uo pipefail
: "${BENCH_BUCKET:?set BENCH_BUCKET, the benchmark bucket in us-west-2}"
export CLUSTER_REGION=us-west-2 BINARY_S3=s3://$BENCH_BUCKET/tmp/tpcdsbench-bin
cd "${WORK:-$HOME/tpcds}"
K="-i $HOME/.ssh/tpcds-bench.pem -o StrictHostKeyChecking=accept-new -o ConnectTimeout=10"
C="ssh $K ubuntu@$(cat client.ip)"
log() { echo "[$(date -u +%FT%TZ)] $*"; }
workers() { ./cluster.sh status | awk '$2 ~ /-worker-/ && $4 == "running"' | wc -l; }
rung() {
  sf=$1 cfg=$2 envs=$3
  [ "$(workers)" = 4 ] || { log "ABORT $cfg sf$sf: have $(workers) workers"; return 1; }
  ./cluster.sh use fix1 || return 1
  log "rung sf$sf $cfg start"
  $C "cd /opt/bench && $envs ./ladder.sh lakeserve $sf $cfg > runs/ladder-ls$sf-$cfg.log 2>&1"
  after=$(workers); log "rung sf$sf $cfg done: $after workers after"
  [ "$after" = 4 ] || log "MEMBERSHIP CHANGED during sf$sf $cfg"
}
until grep -q BI-DONE bi_ls.log; do sleep 60; done
rung 1000 fix1-w4r "WARM_PASSES=2 FUZZ_SEEDS=11,23 TIMEOUT=1800"
rung 100 fix1-w4 ""
log W4REDO-DONE
