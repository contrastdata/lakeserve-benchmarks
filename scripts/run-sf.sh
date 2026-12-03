#!/bin/bash
# run-sf.sh SUITE SF: the cold and warm protocol on Snowflake, on a Large warehouse (SNOWFLAKE_WAREHOUSE) in the
# client's region, over the views scripts/sf-prep.py made. Cold suspends and resumes the warehouse, so it starts on
# fresh compute with empty local caches, then one pass; warm runs 3 more passes (2 at SF=1000). Result cache off.
# Times are the client's wall time, as for Lakeserve and ClickHouse. From a checkout, with scripts/config.env filled in.
set -euo pipefail
SUITE=$1 SF=$2 TARGET=sf-large
cd "$(dirname "$0")/.."
set -a; . scripts/config.env; set +a
mkdir -p runs
WARM=$([ "$SF" = 1000 ] && echo 2 || echo 3)
TIMEOUT=${TIMEOUT:-300}
OUT=runs/$SUITE-sf$SF-$TARGET.jsonl
rm -f $OUT $OUT.progress
case $SUITE in clickbench) S=S_CLICKBENCH;; *) S=S_${SUITE^^}_SF$SF;; esac
export SF_SCHEMA=$S
log() { echo "[$(date -u +%FT%TZ)] $*"; }
py() { /opt/venv/bin/python harness/tpcds_bench.py snowflake "$@" --suite $SUITE --sf $SF --timeout $TIMEOUT --out $OUT --config $TARGET; }
sfq() { /opt/venv/bin/python harness/sfq.py "$@" > /dev/null 2>&1; }
sfq "ALTER WAREHOUSE $SNOWFLAKE_WAREHOUSE SET WAREHOUSE_SIZE = 'LARGE'" "ALTER WAREHOUSE $SNOWFLAKE_WAREHOUSE SUSPEND" || true
sleep 5
sfq "ALTER WAREHOUSE $SNOWFLAKE_WAREHOUSE RESUME"
log "start $TARGET $SUITE sf$SF"
py --phase cold --seeds qual --passes 1
py --phase warm --seeds qual --passes $WARM
log "done $TARGET $SUITE sf$SF"
