#!/bin/bash
# rungs.sh: SF1000 Lakeserve ladder at 16 (rerun after the 04:08 spot eviction), 8 and 4 workers, with a worker-count guard.
set -uo pipefail
: "${BENCH_BUCKET:?set BENCH_BUCKET, the benchmark bucket in us-west-2}"
export CLUSTER_REGION=us-west-2 BINARY_S3=s3://$BENCH_BUCKET/tmp/tpcdsbench-bin WORKER_TYPE=m8gd.4xlarge SPOT=1
cd "${WORK:-$HOME/tpcds}"
K="-i $HOME/.ssh/tpcds-bench.pem -o StrictHostKeyChecking=accept-new -o ConnectTimeout=10"
C="ssh $K ubuntu@$(cat client.ip)"
log() { echo "[$(date -u +%FT%TZ)] $*"; }
workers() { ./cluster.sh status | awk '$2 ~ /-worker-/ && $4 == "running"' | wc -l; }
sync_nodes() {
  ./cluster.sh status | awk '$2 ~ /coordinator$/ {print $5}' > nodes.txt
  ./cluster.sh status | awk '$2 ~ /-worker-/ {print $5}' | sort -V >> nodes.txt
  scp $K -q nodes.txt ubuntu@$(cat client.ip):/opt/bench/nodes.txt
}
rung() {
  n=$1; cfg=$2
  log "rung $cfg: $(workers) workers running"
  [ "$(workers)" = "$n" ] || { log "ABORT $cfg: expected $n workers"; return 1; }
  sync_nodes
  ./cluster.sh use main13 || { log "ABORT $cfg: nodes not on main13"; return 1; }
  $C "cd /opt/bench && WARM_PASSES=2 FUZZ_SEEDS=11,23 TIMEOUT=1800 ./ladder.sh lakeserve 1000 $cfg > runs/ladder-ls1000-$cfg.log 2>&1"
  after=$(workers)
  log "rung $cfg done: $after workers running after"
  [ "$after" = "$n" ] || log "MEMBERSHIP CHANGED during $cfg"
}
shrink() {
  n=$1
  ids=$(./cluster.sh status | awk -v n=$n '$2 ~ /-worker-/ {split($2,a,"-worker-"); if (a[2]+0 > n) print $1}')
  [ -n "$ids" ] && aws ec2 terminate-instances --region us-west-2 --instance-ids $ids >/dev/null && aws ec2 wait instance-terminated --region us-west-2 --instance-ids $ids
  sleep 30
}
until grep -q AB2-DONE ab2.log; do sleep 30; done
WORKERS=16 ./cluster.sh grow >/dev/null
for i in $(seq 1 60); do [ "$(workers)" = 16 ] && break; sleep 10; done
sleep 120
rung 16 w16r
shrink 8; rung 8 w8
shrink 4; rung 4 w4
log RUNGS-DONE
