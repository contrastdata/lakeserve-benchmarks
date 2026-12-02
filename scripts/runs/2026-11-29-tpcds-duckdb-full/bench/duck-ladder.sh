#!/bin/bash
# duck-ladder.sh STORAGE SF PROTOCOL [extra tpcds_bench.py args]: DuckDB on this host, one process per protocol run.
#   STORAGE  iceberg (Glue Iceberg in S3) or native (/mnt/nvme/db/tpcds_sfSF.duckdb)
#   cold, as in ladder.sh: page cache dropped, fresh process (buffer pool and external file cache empty), so a
#     native cold pass reads local NVMe (= "cold over local disk") and an iceberg cold pass reads S3 (= "first read
#     from S3"). DuckDB keeps no local cache of S3 data, so iceberg has no local-disk cold.
#   warm and fuzz follow in the same process (an embedded engine's caches die with it).
set -euo pipefail
STORAGE=$1 SF=$2 PROTOCOL=$3; shift 3
cd /opt/bench; mkdir -p runs
export DUCKDB_STORAGE=$STORAGE DUCKDB_MEMORY_LIMIT=${DUCKDB_MEMORY_LIMIT:-200GiB}
CONFIG=${CONFIG:-$STORAGE}
OUT=runs/duckdb-sf$SF-$CONFIG.jsonl
log() { echo "[$(date -u +%FT%TZ)] $*"; }
log "start duckdb sf$SF $CONFIG $PROTOCOL"
sync; echo 3 | sudo tee /proc/sys/vm/drop_caches >/dev/null
free -g | sed -n 2p
set +e
/mnt/nvme/venv/bin/python tpcds_bench.py duckdb --sf $SF --phase x --protocol "$PROTOCOL" --config $CONFIG \
  --timeout ${TIMEOUT:-900} --name duckdb-$CONFIG --out $OUT "$@"
rc=$?
set -e
[ $rc = 0 ] || { log "PROCESS EXIT $rc, last statement: $(tail -1 $OUT.progress)"; dmesg 2>/dev/null | grep -i -E 'killed process|out of memory' | tail -2; }
log "done duckdb sf$SF $CONFIG rc=$rc"
