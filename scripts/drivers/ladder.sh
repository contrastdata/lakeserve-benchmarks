#!/bin/bash
# ladder.sh ENGINE SF CONFIG [STEPS]: the measured protocol for one engine configuration, run on the bench client.
#   cold:  restart every node, wipe its block cache and the OS page cache, then one pass of the qualification parameters
#   warm:  three more passes of the same statements (complete-result reuse off; caches as warmed)
#   fuzz:  one pass of each of four other dsqgen parameter seeds, caches warm, no statement repeated
set -euo pipefail
ENGINE=$1 SF=$2 CONFIG=$3 STEPS=${4:-cold,warm,fuzz}
cd /opt/bench; mkdir -p runs
[ -f ls.env ] && . ./ls.env
S="ssh -i $HOME/.ssh/tpcds-bench.pem -o StrictHostKeyChecking=accept-new -o ConnectTimeout=10"
OUT=runs/$ENGINE-sf$SF-$CONFIG.jsonl
log() { echo "[$(date -u +%FT%TZ)] $*"; }
reset() {
  if [ $ENGINE = lakeserve ]; then
    for h in $(cat nodes.txt); do $S ubuntu@$h 'sudo systemctl stop lakeserve' & done; wait
    for h in $(cat nodes.txt); do $S ubuntu@$h 'sudo rm -rf /mnt/nvme/cache/* /mnt/nvme/lakeserve-cache/* 2>/dev/null; sync; echo 3 | sudo tee /proc/sys/vm/drop_caches >/dev/null' & done; wait
    $S ubuntu@$(head -1 nodes.txt) 'sudo systemctl start lakeserve'; sleep 3
    for h in $(tail -n +2 nodes.txt); do $S ubuntu@$h 'sudo systemctl start lakeserve' & done; wait
    for i in $(seq 1 60); do /opt/venv/bin/python tpcds_bench.py lakeserve --sf $SF --ping >/dev/null 2>&1 && break; sleep 5; done
    sleep 20
  elif [ $ENGINE = clickhouse ]; then
    $S ubuntu@$CH_HOST 'sudo systemctl stop clickhouse-server; sudo rm -rf /mnt/nvme/clickhouse-cache/* 2>/dev/null; sync; echo 3 | sudo tee /proc/sys/vm/drop_caches >/dev/null; sudo systemctl start clickhouse-server'
    until curl -fsS "$CLICKHOUSE_URL/ping" >/dev/null 2>&1; do sleep 2; done; sleep 5
  fi
}
run() { /opt/venv/bin/python tpcds_bench.py $ENGINE --sf $SF --config $CONFIG --timeout ${TIMEOUT:-900} --out $OUT "$@"; }
log "start $ENGINE sf$SF $CONFIG $STEPS"
case ",$STEPS," in *,validate,*) run --phase validate --seeds qual --passes 1;; esac
case ",$STEPS," in *,cold,*) reset; log "reset done"; run --phase cold --seeds qual --passes 1;; esac
case ",$STEPS," in *,warm,*) run --phase warm --seeds qual --passes ${WARM_PASSES:-3};; esac
case ",$STEPS," in *,fuzz,*) run --phase fuzz --seeds ${FUZZ_SEEDS:-11,23,37,59} --passes 1;; esac
log "done $ENGINE sf$SF $CONFIG"
