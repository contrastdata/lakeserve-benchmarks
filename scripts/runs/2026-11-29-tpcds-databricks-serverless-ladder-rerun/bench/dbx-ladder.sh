#!/bin/bash
# dbx-ladder.sh SF SIZE WAREHOUSE_ID [STEPS]: copy of scripts/databricks/dbx-ladder.sh (same protocol), run from the us-east-2 client in /opt/bench.
#   cold:  stop the warehouse, wait for STOPPED, +30 s, start it (fresh compute, empty local disk cache), wait for RUNNING, ping, one qual pass
#   warm:  WARM_PASSES more passes of the same statements (use_cached_result=false; disk cache as warmed)
#   fuzz:  one pass of each FUZZ_SEEDS dsqgen seed, caches warm, no statement repeated
set -euo pipefail
SF=$1 SIZE=$2 WH=$3 STEPS=${4:-cold,warm,fuzz}
D=/opt/bench; cd $D; mkdir -p runs-dbx
export DATABRICKS_SERVER_HOSTNAME=${DATABRICKS_SERVER_HOSTNAME:?set DATABRICKS_SERVER_HOSTNAME} DATABRICKS_HTTP_PATH=/sql/1.0/warehouses/$WH
export DATABRICKS_CLIENT_ID=${DATABRICKS_CLIENT_ID:?set DATABRICKS_CLIENT_ID} DATABRICKS_CLIENT_SECRET=$(cat $D/.dbxp-secret)
unset DATABRICKS_TOKEN DATABRICKS_ACCESS_TOKEN DATABRICKS_AUTH_TYPE
PY=/opt/venv/bin/python
OUT=runs-dbx/databricks-sf$SF-$SIZE.jsonl
log(){ echo "[$(date -u +%FT%TZ)] $*"; }
state(){ ./dbxp.sh GET /api/2.0/sql/warehouses/$WH | python3 -c 'import sys,json;print(json.load(sys.stdin).get("state"))'; }
waitfor(){ for i in $(seq 1 120); do s=$(state); [ "$s" = "$1" ] && return 0; sleep 10; done; log "timeout waiting for $1 (state $s)"; return 1; }
run(){ $PY tpcds_bench.py databricks --sf $SF --config $SIZE --timeout ${TIMEOUT:-900} --out $OUT --name databricks-$SIZE "$@"; }
log "start databricks sf$SF $SIZE $WH $STEPS"
case ",$STEPS," in *,cold,*)
  ./dbxp.sh POST /api/2.0/sql/warehouses/$WH/stop '{}' >/dev/null; waitfor STOPPED; log "warehouse stopped"; sleep 30
  ./dbxp.sh POST /api/2.0/sql/warehouses/$WH/start '{}' >/dev/null; waitfor RUNNING; log "warehouse running"
  $PY tpcds_bench.py databricks --sf $SF --ping; log "ping done"
  run --phase cold --seeds qual --passes 1; log "cold done";; esac
case ",$STEPS," in *,warm,*) run --phase warm --seeds qual --passes ${WARM_PASSES:-3}; log "warm done";; esac
case ",$STEPS," in *,fuzz,*) run --phase fuzz --seeds ${FUZZ_SEEDS:-11,23,37,59} --passes 1; log "fuzz done";; esac
log "done databricks sf$SF $SIZE"
