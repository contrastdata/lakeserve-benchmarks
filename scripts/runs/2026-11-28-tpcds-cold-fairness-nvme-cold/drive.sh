#!/bin/bash
# drive.sh: runs the cold-fairness protocol on 4 workers for each build, SF100 then SF1000.
set -uo pipefail
export AWS_REGION=us-west-2 CLUSTER_REGION=us-west-2 BINARY_S3=s3://${BENCH_BUCKET}/tmp/bench-cold/bin
cd "$(dirname "$0")"
K="-i $HOME/.ssh/tpcds-bench.pem -o StrictHostKeyChecking=accept-new -o ConnectTimeout=10 -o ServerAliveInterval=30"
C="ssh $K ubuntu@$CLIENT_IP"
log() { echo "[$(date -u +%FT%TZ)] $*"; }
workers() { ./cluster.sh status | awk '$2 ~ /-worker-/ && $4 == "running"' | wc -l; }
remote() { # name envs sf cfg steps
  local name=$1 envs=$2 sf=$3 cfg=$4 steps=$5
  [ "$(workers)" = 4 ] || { log "ABORT $name: $(workers) workers"; return 1; }
  $C "cd /opt/bench && mkdir -p runs metrics && rm -f runs/$name.done && setsid nohup bash -c '$envs ./coldfair.sh $sf $cfg $steps > runs/$name.log 2>&1; touch runs/$name.done' >/dev/null 2>&1 < /dev/null &"
  until $C "test -f /opt/bench/runs/$name.done" 2>/dev/null; do sleep 30; done
  local after=$(workers); log "$name done: $after workers after"; $C "tail -2 /opt/bench/runs/$name.log"
  [ "$after" = 4 ] || log "MEMBERSHIP CHANGED during $name"
}
for b in ${BUILDS:-fix1 main14}; do
  ./cluster.sh use $b || { log "ABORT: nodes not on $b"; exit 1; }
  sha=$(aws s3 cp $BINARY_S3/$b/lakeserve.sha256 - | cut -c1-64)
  $C "cd /opt/bench && sed -i 's/LAKESERVE_BUILD=[^ ]*/LAKESERVE_BUILD=$b-${sha:0:8}/' ls.env && grep -o 'LAKESERVE_BUILD=[^ ]*' ls.env"
  steps=s3cold,warm,nvmecold; [ $b = fix1 ] && steps=s3cold,warm,nvmecold,warmnoreuse
  log "build $b ($sha): sf100"
  remote $b-sf100 "" 100 $b-w4 $steps
  log "build $b: sf1000"
  remote $b-sf1000 "WARM_PASSES=2 TIMEOUT=1800" 1000 $b-w4 $steps
done
log DRIVE-DONE
