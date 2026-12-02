#!/bin/bash
# DuckDB run, phase 2, price-ladder box (m8gd.48xlarge): SF1000 warm and fuzzed, native and Iceberg (60 s staleness).
cd /opt/bench; mkdir -p runs; L=runs/p2b.log
log() { echo "[$(date -u +%FT%TZ)] $*" | tee -a $L; }
step() { local name=$1; shift; log "start $name"; "$@"; log "end $name rc=$?"; }
export DUCKDB_MEMORY_LIMIT=600GiB TIMEOUT=1800
step load1000 /mnt/nvme/venv/bin/python load_native.py 1000 >> runs/load.log 2>&1
CONFIG=native-48xl step native1000 ./duck-ladder.sh native 1000 "cold=qual*1;warm=qual*2;fuzz=11,23*1" >> runs/native1000-48xl.log 2>&1
CONFIG=iceberg-st60-48xl DUCKDB_ICEBERG_STALENESS="60 seconds" step ice1000 ./duck-ladder.sh iceberg 1000 "cold=qual*1;warm=qual*2;fuzz=11,23*1" >> runs/ice1000-48xl.log 2>&1
log ALL-DONE
