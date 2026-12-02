#!/bin/bash
# fixladder.sh: the scale ladder again on fix1 (e93bfb87 + 2bb9d68d), 4 -> 8 -> 16 workers, SF1000 then SF100 at each size.
set -uo pipefail
: "${BENCH_BUCKET:?set BENCH_BUCKET, the benchmark bucket in us-west-2}"
export CLUSTER_REGION=us-west-2 BINARY_S3=s3://$BENCH_BUCKET/tmp/tpcdsbench-bin WORKER_TYPE=m8gd.4xlarge SPOT=1
cd "${WORK:-$HOME/tpcds}"
K="-i $HOME/.ssh/tpcds-bench.pem -o StrictHostKeyChecking=accept-new -o ConnectTimeout=10"
C="ssh $K ubuntu@$(cat client.ip)"
B=fix1
log() { echo "[$(date -u +%FT%TZ)] $*"; }
workers() { ./cluster.sh status | awk '$2 ~ /-worker-/ && $4 == "running"' | wc -l; }
sync_nodes() {
  ./cluster.sh status | awk '$2 ~ /coordinator$/ {print $5}' > nodes.txt
  ./cluster.sh status | awk '$2 ~ /-worker-/ {print $5}' | sort -V >> nodes.txt
  scp $K -q nodes.txt ubuntu@$(cat client.ip):/opt/bench/nodes.txt
}
rung() {
  n=$1 sf=$2 cfg=$3 envs=$4
  [ "$(workers)" = "$n" ] || { log "ABORT $cfg sf$sf: expected $n workers, have $(workers)"; return 1; }
  sync_nodes
  ./cluster.sh use $B || { log "ABORT $cfg: nodes not on $B"; return 1; }
  log "rung sf$sf $cfg start ($n workers)"
  $C "cd /opt/bench && $envs ./ladder.sh lakeserve $sf $cfg > runs/ladder-ls$sf-$cfg.log 2>&1"
  after=$(workers); log "rung sf$sf $cfg done: $after workers after"
  [ "$after" = "$n" ] || log "MEMBERSHIP CHANGED during sf$sf $cfg"
}
grow() {
  WORKERS=$1 ./cluster.sh grow >/dev/null
  for i in $(seq 1 60); do [ "$(workers)" = "$1" ] && break; sleep 10; done
  sleep 90
}
log "tie check on main13, 4 workers"
$C "cd /opt/bench && . ./ls.env && /opt/venv/bin/python tpcds_bench.py lakeserve --sf 1000 --config chk-w4 --phase check --seeds 23,qual --queries q18,q65 --keep /opt/bench/results-chk --out runs/lakeserve-sf1000-chk.jsonl > runs/chk.log 2>&1"
$C "cd /opt/bench && sed -i 's/LAKESERVE_BUILD=[^ ]*/LAKESERVE_BUILD=fix1-2bb9d68d/' ls.env"
for n in 4 8 16; do
  [ $n = 4 ] || grow $n
  rung $n 1000 fix1-w$n "WARM_PASSES=2 FUZZ_SEEDS=11,23 TIMEOUT=1800"
  rung $n 100 fix1-w$n ""
done
log FIXLADDER-DONE
