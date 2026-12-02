#!/bin/bash
# bi4.sh: shrink to 4 workers, Lakeserve BI on fix1, then redo the fix1 4-worker ladder rungs cut short by Spot evictions.
set -uo pipefail
: "${BENCH_BUCKET:?set BENCH_BUCKET, the benchmark bucket in us-west-2}"
export CLUSTER_REGION=us-west-2 BINARY_S3=s3://$BENCH_BUCKET/tmp/tpcdsbench-bin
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
bi() {
  n=$1
  [ "$(workers)" = "$n" ] || { log "ABORT bi w$n: have $(workers) workers"; return 1; }
  sync_nodes; ./cluster.sh use fix1 || return 1
  log "bi w$n start"
  $C "cd /opt/bench && . ./ls.env && /opt/venv/bin/python conc.py lakeserve --sf 100 --users 1,16,32,64 --seconds 300 --warmup 60 --config fix1-w$n --out runs/conc-lakeserve-sf100.jsonl > runs/conc-ls100-w$n.log 2>&1; /opt/venv/bin/python conc.py lakeserve --sf 1000 --users 1,16,32 --seconds 300 --warmup 60 --config fix1-w$n --out runs/conc-lakeserve-sf1000.jsonl > runs/conc-ls1000-w$n.log 2>&1"
  log "bi w$n done: $(workers) workers after"
}
scp $K -q conc.py ubuntu@$(cat client.ip):/opt/bench/conc.py
ids=$(./cluster.sh status | awk '$2 ~ /-worker-/ {split($2,a,"-worker-"); if (a[2]+0 > 4) print $1}')
[ -n "$ids" ] && aws ec2 terminate-instances --region us-west-2 --instance-ids $ids >/dev/null && aws ec2 wait instance-terminated --region us-west-2 --instance-ids $ids
sleep 30
sync_nodes
$C 'cd /opt/bench && S="ssh -i ~/.ssh/tpcds-bench.pem -o StrictHostKeyChecking=accept-new -o ConnectTimeout=10"; for h in $(cat nodes.txt); do $S ubuntu@$h "sudo systemctl stop lakeserve" & done; wait; $S ubuntu@$(head -1 nodes.txt) "sudo systemctl start lakeserve"; sleep 3; for h in $(tail -n +2 nodes.txt); do $S ubuntu@$h "sudo systemctl start lakeserve" & done; wait; . ./ls.env; for i in $(seq 1 60); do /opt/venv/bin/python tpcds_bench.py lakeserve --sf 100 --ping >/dev/null 2>&1 && break; sleep 5; done'
sleep 20
bi 4
log BI-DONE
rung() {
  sf=$1 cfg=$2 envs=$3
  [ "$(workers)" = 4 ] || { log "ABORT $cfg sf$sf: have $(workers) workers"; return 1; }
  ./cluster.sh use fix1 || return 1
  log "rung sf$sf $cfg start"
  $C "cd /opt/bench && $envs ./ladder.sh lakeserve $sf $cfg > runs/ladder-ls$sf-$cfg.log 2>&1"
  after=$(workers); log "rung sf$sf $cfg done: $after workers after"
  [ "$after" = 4 ] || log "MEMBERSHIP CHANGED during sf$sf $cfg"
}
rung 1000 fix1-w4r "WARM_PASSES=2 FUZZ_SEEDS=11,23 TIMEOUT=1800"
rung 100 fix1-w4 ""
log W4-DONE
