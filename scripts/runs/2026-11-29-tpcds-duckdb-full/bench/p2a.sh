#!/bin/bash
# DuckDB run, phase 2, matched-price box (m8gd.16xlarge). Every step logs start/end; steps run one at a time.
cd /opt/bench; mkdir -p runs; L=runs/p2a.log
log() { echo "[$(date -u +%FT%TZ)] $*" | tee -a $L; }
st60() { DUCKDB_ICEBERG_STALENESS="60 seconds" "$@"; }
step() { local name=$1; shift; log "start $name"; "$@"; log "end $name rc=$?"; }
for s in ${STEPS:-load native100 native100r ice100 ice100r icedef100 native1000 native1000r ice1000 ice1000r icedef1000 spill1000 diag conc100n conc100i sf1 conc1000n}; do
  case $s in
    load) step load100 /mnt/nvme/venv/bin/python load_native.py 100 >> runs/load.log 2>&1
          step load1000 /mnt/nvme/venv/bin/python load_native.py 1000 >> runs/load.log 2>&1 ;;
    native100) step $s ./duck-ladder.sh native 100 "cold=qual*1;warm=qual*3;fuzz=11,23,37,59*1" >> runs/$s.log 2>&1 ;;
    native100r) CONFIG=native-r step $s ./duck-ladder.sh native 100 "cold=qual*1" >> runs/$s.log 2>&1 ;;
    ice100) CONFIG=iceberg-st60 st60 step $s ./duck-ladder.sh iceberg 100 "cold=qual*1;warm=qual*3;fuzz=11,23,37,59*1" >> runs/$s.log 2>&1 ;;
    ice100r) CONFIG=iceberg-st60-r st60 step $s ./duck-ladder.sh iceberg 100 "cold=qual*1" >> runs/$s.log 2>&1 ;;
    icedef100) CONFIG=iceberg-default step $s ./duck-ladder.sh iceberg 100 "cold=qual*1;warm=qual*3" >> runs/$s.log 2>&1 ;;
    native1000) TIMEOUT=1800 step $s ./duck-ladder.sh native 1000 "cold=qual*1;warm=qual*2;fuzz=11,23*1" >> runs/$s.log 2>&1 ;;
    native1000r) TIMEOUT=1800 CONFIG=native-r step $s ./duck-ladder.sh native 1000 "cold=qual*1" >> runs/$s.log 2>&1 ;;
    ice1000) TIMEOUT=1800 CONFIG=iceberg-st60 st60 step $s ./duck-ladder.sh iceberg 1000 "cold=qual*1;warm=qual*2;fuzz=11,23*1" >> runs/$s.log 2>&1 ;;
    ice1000r) TIMEOUT=1800 CONFIG=iceberg-st60-r st60 step $s ./duck-ladder.sh iceberg 1000 "cold=qual*1" >> runs/$s.log 2>&1 ;;
    icedef1000) TIMEOUT=1800 CONFIG=iceberg-default step $s ./duck-ladder.sh iceberg 1000 "cold=qual*1;warm=qual*1" >> runs/$s.log 2>&1 ;;
    spill1000) rm -rf /mnt/nvme/duck-tmp/*; DUCKDB_SPILL=1 TIMEOUT=1800 CONFIG=iceberg-st60-spill st60 step $s ./duck-ladder.sh iceberg 1000 "cold=qual*1;warm=qual*2;fuzz=11,23*1" >> runs/$s.log 2>&1
          log "temp dir after the spill process exited: $(du -sh /mnt/nvme/duck-tmp | cut -f1), files $(find /mnt/nvme/duck-tmp -type f | wc -l)" ;;
    diag) for m in native iceberg; do
            sync; echo 3 | sudo tee /proc/sys/vm/drop_caches >/dev/null
            DUCKDB_STORAGE=$m DUCKDB_MEMORY_LIMIT=200GiB DIAG_TAG=$m st60 step diag-$m /mnt/nvme/venv/bin/python diag.py 1000 q68 q79 q72 q37 q03 >> runs/diag.log 2>&1
          done ;;
    conc100n) DUCKDB_STORAGE=native DUCKDB_MEMORY_LIMIT=200GiB step $s /mnt/nvme/venv/bin/python conc.py duckdb --sf 100 --users 1,16,32,64 --seconds 300 --warmup 60 --config native --out runs/conc-duckdb-sf100-native.jsonl >> runs/$s.log 2>&1 ;;
    conc100i) DUCKDB_STORAGE=iceberg DUCKDB_MEMORY_LIMIT=200GiB st60 step $s /mnt/nvme/venv/bin/python conc.py duckdb --sf 100 --users 1,16,32,64 --seconds 300 --warmup 60 --config iceberg-st60 --out runs/conc-duckdb-sf100-iceberg-st60.jsonl >> runs/$s.log 2>&1 ;;
    conc1000n) DUCKDB_STORAGE=native DUCKDB_MEMORY_LIMIT=200GiB step $s /mnt/nvme/venv/bin/python conc.py duckdb --sf 1000 --timeout 1800 --users 1,16,32,64 --seconds 300 --warmup 60 --config native --out runs/conc-duckdb-sf1000-native.jsonl >> runs/$s.log 2>&1 ;;
    sf1) cd sf1; export DUCKDB_ICEBERG_STALENESS="60 seconds" DUCKDB_MEMORY_LIMIT=200GiB DUCKDB_TIMEOUT=3600
         for x in "heavy-warm queries-heavy" "std-warm queries" "heavy-fuzz queries-heavy --fuzz" "std-fuzz queries --fuzz" \
                  "heavy-fuzzx queries-heavy --fuzz --fuzz-offset 6" "std-fuzzx queries --fuzz --fuzz-offset 6"; do
           set -- $x; o=$1 suite=$2; shift 2
           step sf1-$o /mnt/nvme/venv/bin/python bench.py run --engines duckdb-iceberg --runs 5 --suite $suite "$@" \
             --price duckdb-iceberg=3.69 --label "duckdb-iceberg=DuckDB 2.0.1 on Glue lakeserve_sfbench, m8gd.16xlarge, max_table_staleness 60 s" \
             --out results/sf1-$o > ../runs/sf1-$o.log 2>&1
         done; cd .. ;;
  esac
done
log ALL-DONE
