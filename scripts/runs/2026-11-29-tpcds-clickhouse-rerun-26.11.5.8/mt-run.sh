#!/bin/bash
cd /opt/bench
: "${CH_HOST:?set CH_HOST to the ClickHouse server address}"
export CH_HOST CLICKHOUSE_URL=http://$CH_HOST:8123
S="ssh -i $HOME/.ssh/tpcds-bench.pem -o ConnectTimeout=10 ubuntu@$CH_HOST"
log() { echo "[$(date -u +%FT%TZ)] $*"; }
parts() { curl -fsS "$CLICKHOUSE_URL/?param_db=tpcds_sf$1" --data-binary "SELECT table, sum(rows), sum(bytes_on_disk), count() FROM system.parts WHERE active AND database={db:String} GROUP BY table ORDER BY table" > runs/parts-sf$1.tsv; }
until $S "grep -q 'load sf100 done' /tmp/ch-load100.log"; do sleep 20; done; parts 100; log "sf100 loaded"
CH_DATABASE=tpcds_sf100 ./chladder.sh 100 m8gd16 cold,warm,fuzz > runs/ladder-mt100.log 2>&1
log "conc sf100"; /opt/venv/bin/python conc.py clickhouse --sf 100 --users 1,16,32,64 --seconds 300 --warmup 60 --config ch-mt-sf100 --out runs/conc-clickhouse-sf100.jsonl > runs/conc100.log 2>&1
log "load sf1000"; $S "setsid nohup bash -c '/tmp/ch-load.sh 1000 > /tmp/ch-load1000.log 2>&1' < /dev/null > /dev/null 2>&1 &"
sleep 60
until $S "grep -q 'load sf1000 done' /tmp/ch-load1000.log"; do sleep 30; done; parts 1000; log "sf1000 loaded"
CH_DATABASE=tpcds_sf1000 TIMEOUT=1800 WARM_PASSES=2 FUZZ_SEEDS=11,23 ./chladder.sh 1000 m8gd16 cold,warm,fuzz > runs/ladder-mt1000.log 2>&1
log "conc sf1000"; /opt/venv/bin/python conc.py clickhouse --sf 1000 --users 1,16,32 --seconds 300 --warmup 60 --config ch-mt-sf1000 --out runs/conc-clickhouse-sf1000.jsonl > runs/conc1000.log 2>&1
log alldone; touch runs/ALLDONE
