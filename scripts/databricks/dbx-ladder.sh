#!/bin/bash
# dbx-ladder.sh SF SIZE WAREHOUSE_ID [STEPS]: the ladder.sh protocol for one Databricks serverless SQL warehouse.
#   cold:  stop the warehouse, wait for STOPPED, start it (fresh compute, empty local disk cache), wait for RUNNING, then one qual pass
#   warm:  WARM_PASSES more passes of the same statements (use_cached_result=false; disk cache as warmed)
#   fuzz:  one pass of each FUZZ_SEEDS dsqgen seed, caches warm, no statement repeated
set -euo pipefail
SF=$1 SIZE=$2 WH=$3 STEPS=${4:-cold,warm,fuzz}
D=/mnt/flowbuild/agents/capy-jacob/tpcds-rerun; cd $D; mkdir -p runs-dbx
export DATABRICKS_SERVER_HOSTNAME=dbc-22758334-11f0.cloud.databricks.com DATABRICKS_HTTP_PATH=/sql/1.0/warehouses/$WH
export DATABRICKS_CLIENT_ID=045dda11-d984-41bb-8f52-37f833781ede DATABRICKS_CLIENT_SECRET=$(cat $D/.dbxp-secret)
unset DATABRICKS_TOKEN DATABRICKS_ACCESS_TOKEN DATABRICKS_AUTH_TYPE
PY=/mnt/flowbuild/agents/capy-jacob/dbxvenv/bin/python
OUT=runs-dbx/databricks-sf$SF-$SIZE.jsonl
log(){ echo "[$(date -u +%FT%TZ)] $*"; }
state(){ ./dbxp.sh GET /api/2.0/sql/warehouses/$WH | python3 -c 'import sys,json;print(json.load(sys.stdin).get("state"))'; }
waitfor(){ for i in $(seq 1 120); do s=$(state); [ "$s" = "$1" ] && return 0; sleep 10; done; log "timeout waiting for $1 (state $s)"; return 1; }
run(){ $PY tpcds_bench.py databricks --sf $SF --config $SIZE --timeout ${TIMEOUT:-900} --out $OUT --name databricks-$SIZE "$@"; }
log "start databricks sf$SF $SIZE $WH $STEPS"
case ",$STEPS," in *,cold,*)
  ./dbxp.sh POST /api/2.0/sql/warehouses/$WH/stop '{}' >/dev/null; waitfor STOPPED; sleep 30
  ./dbxp.sh POST /api/2.0/sql/warehouses/$WH/start '{}' >/dev/null; waitfor RUNNING; log "warehouse running"
  $PY tpcds_bench.py databricks --sf $SF --ping
  run --phase cold --seeds qual --passes 1;; esac
case ",$STEPS," in *,warm,*) run --phase warm --seeds qual --passes ${WARM_PASSES:-3};; esac
case ",$STEPS," in *,fuzz,*) run --phase fuzz --seeds ${FUZZ_SEEDS:-11,23,37,59} --passes 1;; esac
log "done databricks sf$SF $SIZE"
