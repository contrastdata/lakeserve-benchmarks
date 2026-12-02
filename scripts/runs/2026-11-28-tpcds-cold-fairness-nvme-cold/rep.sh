#!/bin/bash
# rep.sh: after the main runs, a second sample of fix1's S3-cold and NVMe-cold passes (config fix1r), SF100 then SF1000.
set -uo pipefail
cd "$(dirname "$0")"
until grep -q DRIVE-DONE drive.log; do sleep 10; done
export AWS_REGION=us-west-2 CLUSTER_REGION=us-west-2 BINARY_S3=s3://${BENCH_BUCKET}/tmp/bench-cold/bin
K="-i $HOME/.ssh/tpcds-bench.pem -o StrictHostKeyChecking=accept-new -o ConnectTimeout=10 -o ServerAliveInterval=30"
C="ssh $K ubuntu@$CLIENT_IP"
log() { echo "[$(date -u +%FT%TZ)] $*"; }
workers() { ./cluster.sh status | awk '$2 ~ /-worker-/ && $4 == "running"' | wc -l; }
./cluster.sh use fix1 || { log "ABORT: nodes not on fix1"; exit 1; }
$C "cd /opt/bench && sed -i 's/LAKESERVE_BUILD=[^ ]*/LAKESERVE_BUILD=fix1-a94baa28/' ls.env"
for sf in 100 1000; do
  name=fix1r-sf$sf; envs=""; [ $sf = 1000 ] && envs="TIMEOUT=1800"
  [ "$(workers)" = 4 ] || { log "ABORT $name: $(workers) workers"; exit 1; }
  $C "cd /opt/bench && rm -f runs/$name.done && setsid nohup bash -c '$envs ./coldfair.sh $sf fix1r-w4 s3cold,nvmecold > runs/$name.log 2>&1; touch runs/$name.done' >/dev/null 2>&1 < /dev/null &"
  until $C "test -f /opt/bench/runs/$name.done" 2>/dev/null; do sleep 30; done
  log "$name done: $(workers) workers after"
done
log REP-DONE
