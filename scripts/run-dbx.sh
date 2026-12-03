#!/bin/bash
# run-dbx.sh SUITE SF: the cold and warm protocol on a Databricks SQL Serverless warehouse of size Medium
# (DATABRICKS_WAREHOUSE): 8 workers of 8 vCPU in Databricks' sizing table, the match for the other engines' 64 vCPU.
# Cold stops and starts the warehouse (fresh compute, empty caches), then one pass; warm runs 3 more passes (2 at
# SF=1000). Result cache off. Times are Databricks' own total_time_ms from its query history (scripts/dbx.py server),
# so they leave out the network trip. From a checkout, with scripts/config.env filled in.
set -euo pipefail
SUITE=$1 SF=$2 TARGET=dbx-medium
cd "$(dirname "$0")/.."
set -a; . scripts/config.env; set +a
mkdir -p runs
WARM=$([ "$SF" = 1000 ] && echo 2 || echo 3)
TIMEOUT=${TIMEOUT:-300}
OUT=runs/$SUITE-sf$SF-$TARGET.jsonl
rm -f $OUT $OUT.progress
case $SUITE in tpch) S=tpch_sf$SF;; clickbench) S=clickbench;; tpcds) S=sf$SF;; esac
export DATABRICKS_SERVER_HOSTNAME=${DATABRICKS_HOST#https://} DATABRICKS_HTTP_PATH=/sql/1.0/warehouses/$DATABRICKS_WAREHOUSE \
  DATABRICKS_SCHEMA=tpcds_bench.$S
log() { echo "[$(date -u +%FT%TZ)] $*"; }
py() { /opt/venv/bin/python harness/tpcds_bench.py databricks "$@" --suite $SUITE --sf $SF --timeout $TIMEOUT --out $OUT --config $TARGET; }
/opt/venv/bin/python scripts/dbx.py restart $DATABRICKS_WAREHOUSE
log "start $TARGET $SUITE sf$SF"
py --phase cold --seeds qual --passes 1
py --phase warm --seeds qual --passes $WARM
/opt/venv/bin/python scripts/dbx.py server $OUT $DATABRICKS_WAREHOUSE
log "done $TARGET $SUITE sf$SF"
