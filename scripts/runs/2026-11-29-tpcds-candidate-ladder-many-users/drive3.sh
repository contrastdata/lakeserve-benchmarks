#!/bin/bash
# drive.sh STEP...: driver-host side of the lakeserve run. Each STEP is one of
#   rung:N:SF:BUILD:CFG:STEPS:ENVS   one ladder rung (rung.sh on the client) with worker guard before and after
#   bi:N:SF:BUILD:CFG:USERS           conc.py BI mix at USERS levels, worker guard before and after
#   grow:N                            add workers up to N and wait for them to join
set -uo pipefail
export AWS_REGION=us-west-2 CLUSTER_REGION=us-west-2 BINARY_S3=s3://${BENCH_BUCKET}/tmp/bench-lakeserve/bin WORKER_TYPE=m8gd.4xlarge COORD_TYPE=m8gd.xlarge SPOT=1
cd "$(dirname "$0")"
K="-i $HOME/.ssh/tpcds-bench.pem -o StrictHostKeyChecking=accept-new -o ConnectTimeout=10 -o ServerAliveInterval=30"
C="ssh $K ubuntu@$(cat client.ip)"
log() { echo "[$(date -u +%FT%TZ)] $*"; }
workers() { ./cluster.sh status | awk '$2 ~ /-worker-/ && $4 == "running"' | wc -l; }
sync_nodes() {
  ./cluster.sh status | awk '$2 ~ /coordinator$/ {print $5}' > nodes.txt
  ./cluster.sh status | awk '$2 ~ /-worker-/ {print $5}' | sort -V >> nodes.txt
  scp $K -q nodes.txt ubuntu@$(cat client.ip):/opt/bench/nodes.txt
}
check_shas() {
  local want=$1 got
  got=$($C 'for h in $(cat /opt/bench/nodes.txt); do ssh -i ~/.ssh/tpcds-bench.pem -o StrictHostKeyChecking=accept-new -o ConnectTimeout=10 ubuntu@$h "sha256sum /usr/local/bin/lakeserve" | cut -c1-64; done' | sort | uniq -c)
  log "node shas: $(echo $got)"
  [ "$(echo "$got" | wc -l)" = 1 ] && echo "$got" | grep -q "$want" && [ "$(echo $got | awk '{print $1}')" = "$(wc -l < nodes.txt)" ]
}
prep() { # n build -> sets nodes, binary, LAKESERVE_BUILD on client
  local n=$1 b=$2 sha
  [ "$(workers)" = "$n" ] || { log "ABORT: expected $n workers, have $(workers)"; return 1; }
  sync_nodes
  ./cluster.sh use $b || { log "ABORT: nodes not on $b"; return 1; }
  sha=$(aws s3 cp $BINARY_S3/$b/lakeserve.sha256 - | cut -c1-64)
  check_shas $sha || { log "ABORT: sha mismatch"; return 1; }
  $C "cd /opt/bench && sed -i 's/LAKESERVE_BUILD=[^ ]*/LAKESERVE_BUILD=$b-${sha:0:8}/' ls.env && grep -o 'LAKESERVE_BUILD=[^ ]*' ls.env"
}
remote() { # name cmd
  local name=$1 cmd=$2
  $C "cd /opt/bench && rm -f runs/$name.done && setsid nohup bash -c '$cmd > runs/$name.log 2>&1; echo rc=\$? >> runs/$name.log; touch runs/$name.done' >/dev/null 2>&1 < /dev/null &"
  until $C "test -f /opt/bench/runs/$name.done" 2>/dev/null; do sleep 30; done
  $C "tail -2 /opt/bench/runs/$name.log"
}
for step in "$@"; do
  IFS=: read -r kind a1 a2 a3 a4 a5 a6 <<< "$step"
  case $kind in
    rung)
      n=$a1 sf=$a2 b=$a3 cfg=$a4 steps=$a5 envs=$a6
      prep $n $b || exit 1
      log "rung sf$sf $cfg start ($n workers, $b, $steps)"
      remote ls$sf-$cfg "$envs ./rung.sh $sf $cfg $steps"
      after=$(workers); log "rung sf$sf $cfg done: $after workers after; $($C "cat /opt/bench/runs/lakeserve-sf$sf-$cfg-*.jsonl | grep -c '\"error\"'") error rows"
      [ "$after" = "$n" ] || log "MEMBERSHIP CHANGED during sf$sf $cfg";;
    bi)
      n=$a1 sf=$a2 b=$a3 cfg=$a4 users=${a5//,/,}
      prep $n $b || exit 1
      log "bi sf$sf $cfg start ($n workers, users $users)"
      remote bi$sf-$cfg ". ./ls.env && /opt/venv/bin/python conc.py lakeserve --sf $sf --users $users --seconds 300 --warmup 60 --config $cfg --out runs/conc-lakeserve-sf$sf-$cfg.jsonl"
      after=$(workers); log "bi sf$sf $cfg done: $after workers after"
      [ "$after" = "$n" ] || log "MEMBERSHIP CHANGED during bi sf$sf $cfg";;
    rep)
      n=$a1 sf=$a2 qs=$a3 seeds=$a4 builds=${a5:-cand,fix1} rounds=${a6:-2}
      for round in $(seq 1 $rounds); do for b in ${builds//,/ }; do
        prep $n $b || exit 1
        sleep 20
        remote rep$sf-w$n-$b-$round ". ./ls.env && /opt/venv/bin/python tpcds_bench.py lakeserve --sf $sf --config rep-$b-w$n-r$round --phase rep --seeds $seeds --queries $qs --passes 4 --timeout 1800 --name rep-$b-w$n --keep /opt/bench/results/rep --out runs/lakeserve-sf$sf-rep-w$n.jsonl"
        after=$(workers); log "rep sf$sf w$n $b round $round done: $after workers after"
        [ "$after" = "$n" ] || log "MEMBERSHIP CHANGED during rep sf$sf $b"
      done; done;;
    shrink)
      ids=$(./cluster.sh status | awk -v n=$a1 '$2 ~ /-worker-/ {split($2,a,"-worker-"); if (a[2]+0 > n) print $1}')
      [ -n "$ids" ] && aws ec2 terminate-instances --instance-ids $ids >/dev/null && aws ec2 wait instance-terminated --instance-ids $ids
      log "terminated workers above $a1: $ids"; sleep 30
      [ "$(workers)" = "$a1" ] || { log "ABORT shrink: $(workers) workers"; exit 1; };;
    grow)
      WORKERS=$a1 ./cluster.sh grow >/dev/null
      for i in $(seq 1 60); do [ "$(workers)" = "$a1" ] && break; sleep 10; done
      [ "$(workers)" = "$a1" ] || { log "ABORT grow: $(workers) workers"; exit 1; }
      sleep 90; log "grown to $a1 workers";;
  esac
done
log DRIVE-DONE
