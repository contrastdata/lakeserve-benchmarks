#!/bin/bash
# chladder.sh SF CONFIG [STEPS]: ClickHouse protocol, copied from ladder.sh (scripts/drivers/ladder.sh).
#   cold:  restart the server, wipe the filesystem cache (Iceberg; MergeTree has none), drop the OS page cache, one qual pass
#   warm:  WARM_PASSES more passes of qual (complete-result cache off; data caches as warmed)
#   fuzz:  one pass of each seed in FUZZ_SEEDS
#   lcold: restart the server and drop the page cache but KEEP the filesystem cache, one qual pass (phase coldlocal)
# Counters (system.events S3/cache, filesystem cache size, page cache) are snapshotted before and after every timed pass.
set -euo pipefail
SF=$1 CONFIG=$2 STEPS=${3:-cold,warm,fuzz}
cd /opt/bench; mkdir -p runs
S="ssh -i $HOME/.ssh/tpcds-bench.pem -o StrictHostKeyChecking=accept-new -o ConnectTimeout=10"
OUT=runs/clickhouse-sf$SF-$CONFIG.jsonl
CNT=runs/counters-sf$SF-$CONFIG.jsonl
log() { echo "[$(date -u +%FT%TZ)] $*"; }
snap() { /opt/venv/bin/python chcounters.py "$1" >> $CNT; }
waitup() { until curl -fsS "$CLICKHOUSE_URL/ping" >/dev/null 2>&1; do sleep 2; done; sleep 5; }
reset() {
  if [ "$1" = wipe ]; then
    $S ubuntu@$CH_HOST 'sudo systemctl stop clickhouse-server; sudo rm -rf /mnt/nvme/clickhouse-cache/* 2>/dev/null; sync; echo 3 | sudo tee /proc/sys/vm/drop_caches >/dev/null; sudo systemctl start clickhouse-server'
  else
    $S ubuntu@$CH_HOST 'sudo systemctl stop clickhouse-server; sync; echo 3 | sudo tee /proc/sys/vm/drop_caches >/dev/null; sudo systemctl start clickhouse-server'
  fi
  waitup
  # let the filesystem cache finish loading its index before the timed pass
  prev=-1; for i in $(seq 1 120); do cur=$(curl -fsS "$CLICKHOUSE_URL" --data-binary "SELECT sum(size) FROM system.filesystem_cache"); [ "$cur" = "$prev" ] && break; prev=$cur; sleep 5; done
}
run() { /opt/venv/bin/python tpcds_bench.py clickhouse --sf $SF --config $CONFIG --timeout ${TIMEOUT:-900} --out $OUT "$@"; }
log "start clickhouse sf$SF $CONFIG $STEPS db=$CH_DATABASE timeout=${TIMEOUT:-900}"
case ",$STEPS," in *,cold,*) reset wipe; log "reset (wipe) done"; snap cold-before; run --phase cold --seeds qual --passes 1; snap cold-after;; esac
case ",$STEPS," in *,warm,*) snap warm-before; run --phase warm --seeds qual --passes ${WARM_PASSES:-3}; snap warm-after;; esac
case ",$STEPS," in *,fuzz,*) snap fuzz-before; run --phase fuzz --seeds ${FUZZ_SEEDS:-11,23,37,59} --passes 1; snap fuzz-after;; esac
case ",$STEPS," in *,lcold,*) reset keep; log "reset (keep cache) done"; snap coldlocal-before; run --phase coldlocal --seeds qual --passes 1; snap coldlocal-after;; esac
log "done clickhouse sf$SF $CONFIG"
