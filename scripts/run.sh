#!/bin/bash
# run.sh TARGET SUITE SF: the cold and warm protocol for one Lakeserve, ClickHouse or DuckDB target, one suite, one
# scale factor, from a checkout of this repository on the client machine (setup.sh client; for duck-single, on the
# DuckDB machine itself, setup.sh duckdb), with scripts/config.env filled in.
#   cold:  stop every node of the target, empty its caches and the OS page cache, start it again; one pass.
#          COLD_PASSES=N (default 1; the nightly runs use 4) does this N times, Lakeserve and ClickHouse only
#   warm:  then 3 more passes (2 at SF=1000) in the same processes, after the last cold pass; the median per statement
#          is reported
#   cold_each: with COLD_EACH=1 (default 0; the nightly runs set it), then one more pass with every node restarted, its
#          caches and the OS page cache emptied, before each statement, as ClickBench's cold runs are (DuckDB: a new
#          process for each statement, after the OS page cache is dropped). COLD_EACH=only runs this pass alone, to
#          measure it for results whose other passes are published
#   A statement taking longer than TIMEOUT (300 s) is stopped and counts as timed out; one that timed out cold is not
#   run again warm or cold_each (harness/timeouts.py records it as timed out in every pass it skips).
# Targets (hosts in scripts/config.env):
#   ls-single   Lakeserve standalone, 1 m8gd.16xlarge (LS1)
#   ls-4w       Lakeserve, coordinator m8gd.xlarge (LSC) and 4 workers m8gd.4xlarge (LSW)
#   ch-ice-single  ClickHouse on Iceberg, 1 m8gd.16xlarge (CH1)
#   ch-mt-4n    ClickHouse ReplicatedMergeTree, 4 m8gd.4xlarge (CHC), parallel replicas
#   ch-ice-4n   ClickHouse on Iceberg, 4 m8gd.4xlarge (CHC), each statement's largest table through icebergS3Cluster
#   duck-single DuckDB on Iceberg, 1 m8gd.16xlarge: this machine. Cold is a new DuckDB process after the OS page cache
#               is dropped; the warm passes follow in the same process (--protocol)
# Reads the tables written by scripts/data/rewrite_suites.py (Lakeserve) and scripts/ch-load.py (ClickHouse).
# Writes runs/SUITE-sfSF-TARGET.jsonl; harness/normalize.py turns it into results/statements/.
set -euo pipefail
TARGET=$1 SUITE=$2 SF=$3
cd "$(dirname "$0")/.."
set -a; . scripts/config.env; set +a
mkdir -p runs
S="ssh -i ${SSH_KEY:-$HOME/.ssh/id_ed25519} -o StrictHostKeyChecking=accept-new -o ConnectTimeout=10 -o BatchMode=yes"
WARM=$([ "$SF" = 1000 ] && echo 2 || echo 3)
COLD_PASSES=${COLD_PASSES:-1}
TIMEOUT=${TIMEOUT:-300}
OUT=runs/$SUITE-sf$SF-$TARGET.jsonl
log() { echo "[$(date -u +%FT%TZ)] $*"; }
case $SUITE in
  clickbench) LSDB=lakeserve_suites_clickbench; CHDB=suites_clickbench; CHICE=suites_clickbench_ice;;
  *) LSDB=lakeserve_suites_${SUITE}_sf$SF; CHDB=suites_${SUITE}_sf$SF; CHICE=suites_${SUITE}_ice_sf$SF;;
esac
QROOT=""
rm -f $OUT $OUT.progress
py() { /opt/venv/bin/python harness/tpcds_bench.py "$@" --suite $SUITE --sf $SF --timeout $TIMEOUT --out $OUT ${QROOT:+--queries-root $QROOT}; }
drop() { echo 'sync; echo 3 > /proc/sys/vm/drop_caches'; }
# Empties directory $1, hidden files too: one rm per entry of its top level, 64 at once. A single find -delete takes
# seconds per hundred GB of a block cache (8.4 s for 147 GB in 181,000 files, against 1.1 s this way).
empty() { echo "sudo find $1 -mindepth 1 -maxdepth 1 -print0 | sudo xargs -0 -r -P 64 -n 16 rm -rf"; }
# Runs "$@" on each host of $nodes at once, and fails if it failed on any (a bare wait returns 0 whatever they did).
on_nodes() {
  local pids=() h p
  for h in $nodes; do $S ubuntu@$h "$@" & pids+=($!); done
  for p in "${pids[@]}"; do wait "$p" || { log "failed on a node: $*"; exit 1; }; done
}

case $TARGET in
ls-single|ls-4w)
  [ $TARGET = ls-single ] && nodes="$LS1" || nodes="$LSC $LSW"
  coord=${nodes%% *}
  export LAKESERVE_URL=http://$coord:15080 LAKESERVE_DB=$LSDB LAKESERVE_BUILD=${LS_BUILD:-v${LS_VERSION:-0.1.10}} LAKESERVE_PASSWORD=$LS_PASSWORD
  restart() {
    # The block cache recovers what its directory holds when a server starts, so it is emptied.
    on_nodes "sudo systemctl stop lakeserve && $(empty /mnt/nvme/cache) && sudo sh -c '$(drop)'"
    # The workers start with their coordinator: one that finds it not yet listening tries again a second later.
    on_nodes 'sudo systemctl start lakeserve'
    # Up once the coordinator answers HTTP, which it opens after Spark Connect, and every worker holds a connection to
    # its mesh port; polled on the coordinator itself, as a server answers a request by IP address whatever its
    # --http-allowed-host. A server is up a fraction of a second after it starts.
    local workers=$(( $(wc -w <<<"$nodes") - 1 ))
    $S ubuntu@$coord bash -s <<EOF || { log "Lakeserve was not up within 5 minutes of starting"; exit 1; }
for _ in \$(seq 1 3000); do
  [ "\$(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:15080/)" != 000 ] &&
    [ "\$(ss -Htn state established '( sport = :15010 )' | awk '{sub(/:[0-9]+\$/, "", \$4); print \$4}' | sort -u | wc -l)" -ge $workers ] &&
    exit 0
  sleep 0.1
done
exit 1
EOF
    # Then as the client reaches it.
    local up=
    for _ in 1 2 3 4 5; do py lakeserve --ping >/dev/null 2>&1 && { up=1; break; }; sleep 1; done
    [ -n "$up" ] || { log "Lakeserve is up but does not answer the client"; exit 1; }
  }
  ENGINE=lakeserve;;
ch-ice-single|ch-mt-4n|ch-ice-4n)
  [ $TARGET = ch-ice-single ] && nodes="$CH1" || nodes="$CHC"
  export CLICKHOUSE_URL=http://${nodes%% *}:8123
  if [ $TARGET = ch-mt-4n ]; then
    export CH_DATABASE=$CHDB
    # Parallel replicas: each query's reads split over the 4 replicas of the ReplicatedMergeTree tables.
    export CH_SETTINGS="enable_parallel_replicas=1,max_parallel_replicas=4,cluster_for_parallel_replicas=bench,parallel_replicas_for_non_replicated_merge_tree=1"
  else
    export CH_DATABASE=$CHICE
  fi
  # As ClickHouse documents for a cluster over a data lake (harness/ch_cluster_queries.py writes these statements).
  [ $TARGET = ch-ice-4n ] && QROOT=$PWD/queries/generated/clickhouse-cluster/$SUITE-sf$SF
  restart() {
    # The cold_each pass (CH_KILL) stops the servers with SIGKILL: a graceful stop of a cluster node waits about 30 s
    # for the other nodes' connections to close, before every statement. Each starts afresh either way.
    local stop="sudo systemctl stop clickhouse-server"
    # A killed server may still hold its directory's lock for a moment after systemd calls it stopped: wait for it.
    [ -z "${CH_KILL:-}" ] || stop="sudo systemctl kill -s KILL clickhouse-server; $stop; while pgrep -x 'clickhouse-serv|ClickHouseWatch' >/dev/null; do sleep 0.1; done"
    on_nodes "$stop && $(empty /mnt/nvme/clickhouse-cache) && sudo sh -c '$(drop)' && sudo systemctl start clickhouse-server"
    for h in $nodes; do until curl -fsS "http://$h:8123/ping" >/dev/null 2>&1; do sleep 0.2; done; done
    # CH_STOP_MERGES=1: no background merges during the run, which a freshly loaded SF=1000 table would otherwise
    # spend most of an hour on; the tables are queried as loaded (used for ch-mt-4n TPC-DS SF=1000).
    if [ -n "${CH_STOP_MERGES:-}" ]; then
      for h in $nodes; do curl -fsS "http://$h:8123/" --data-binary "SYSTEM STOP MERGES" >/dev/null; done
    fi
    sleep 5
  }
  ENGINE=clickhouse;;
duck-single)
  sudo sh -c "$(drop)"
  # The Iceberg tables through Glue, 64 threads, 200 GiB; DUCKDB_SPILL lets its S3 file cache spill to local NVMe, as
  # the other engines' caches live on NVMe.
  export DUCKDB_STORAGE=iceberg DUCKDB_GLUE_DB=$LSDB DUCKDB_ICEBERG_STALENESS="60 seconds" DUCKDB_THREADS=64 \
    DUCKDB_MEMORY_LIMIT=200GiB DUCKDB_SPILL=1
  log "start $TARGET $SUITE sf$SF"
  [ "${COLD_EACH:-0}" = only ] || py duckdb --config $TARGET --phase cold --protocol "cold=qual*1;warm=qual*$WARM"
  if [ "${COLD_EACH:-0}" != 0 ]; then
    log "cold, each statement"
    case $SUITE in tpcds) d=queries/tpcds/duckdb;; tpch) d=queries/generated/tpch-sf$SF/duckdb;; *) d=queries/generated/clickbench/duckdb;; esac
    for q in $(ls $d/qual | sed 's/\.sql$//'); do
      sudo sh -c "$(drop)"
      py duckdb --config $TARGET --phase cold_each --seeds qual --passes 1 --queries $q
    done
  fi
  log "done $TARGET $SUITE sf$SF"
  exit 0;;
*) echo "unknown target $TARGET" >&2; exit 64;;
esac
case $SUITE in
  tpcds) QDIR=queries/tpcds/$ENGINE;;
  tpch) QDIR=queries/generated/tpch-sf$SF/$ENGINE;;
  clickbench) QDIR=queries/generated/clickbench/$ENGINE;;
esac
all=$(ls ${QROOT:-$QDIR}/qual | sed 's/\.sql$//' | paste -sd,)
log "start $TARGET $SUITE sf$SF"
if [ "${COLD_EACH:-0}" != only ]; then
restart
py $ENGINE --config $TARGET --phase cold --seeds qual --passes 1
# Each further cold pass on servers started afresh, their caches and the OS page cache emptied again; a statement that
# timed out in the first isn't rerun.
for i in $(seq 1 $((COLD_PASSES - 1))); do
  log "cold pass $((i + 1)) of $COLD_PASSES"
  restart
  py $ENGINE --config $TARGET --phase cold --seeds qual --passes 1 --first-pass $i --queries "$(python3 harness/timeouts.py $OUT warm-list "$all")"
done
py $ENGINE --config $TARGET --phase warm --seeds qual --passes $WARM --queries "$(python3 harness/timeouts.py $OUT warm-list "$all")"
python3 harness/timeouts.py $OUT record-skipped $WARM
fi
# Then each statement alone on servers restarted afresh, after the warm passes, so that the passes before are as they were.
if [ "${COLD_EACH:-0}" != 0 ]; then
  log "cold, each statement"
  export -f restart on_nodes empty drop log py
  export S nodes coord OUT SUITE SF TIMEOUT QROOT CH_KILL=1
  # Without the passes before (COLD_EACH=only), every statement.
  [ -s $OUT ] && list=$(python3 harness/timeouts.py $OUT warm-list "$all") || list=$all
  # COLD_EACH_QUERIES: only these statements (to measure again those whose restart failed).
  list=${COLD_EACH_QUERIES:-$list}
  py $ENGINE --config $TARGET --phase cold_each --seeds qual --passes 1 --queries "$list" --restart 'set -euo pipefail; restart'
  [ "${COLD_EACH:-0}" = only ] || python3 harness/timeouts.py $OUT record-skipped 1 cold_each
fi
# Keep ClickHouse's query_log: a stop can kill the server before it flushes.
if [ $ENGINE = clickhouse ]; then for h in $nodes; do $S ubuntu@$h 'clickhouse-client -q "SYSTEM FLUSH LOGS"' || true; done; fi
log "done $TARGET $SUITE sf$SF"
