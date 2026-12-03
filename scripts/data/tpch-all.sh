#!/usr/bin/env bash
# tpch-all.sh SF...: TPC-H at the given scale factors (tpchgen-cli, the TPC-H dbgen in Rust) as Iceberg tables
# lakeserve_tpch_sfSF: Spark lays out and maintains lakeserve_tpch_sfSF_spark, and rewrite.py writes lakeserve_tpch_sfSF
# from it with Lakeserve's writer. Needs tpchgen-cli, scratch space under $DATA_DIR, and LAKESERVE: the Spark Connect
# address of a Lakeserve on the Glue catalog (scripts/setup.sh). SPARK names the spark-sql wrapper (./spark.sh).
set -euo pipefail
cd "$(dirname "$0")"
set -a; . ../config.env; set +a
DATA_DIR=${DATA_DIR:-$HOME/data}
SPARK=${SPARK:-./spark.sh}
PROPS="'format-version'='2', 'write.parquet.compression-codec'='zstd', 'write.metadata.delete-after-commit.enabled'='true', 'write.metadata.previous-versions-max'='1', 'write.target-file-size-bytes'='268435456'"
suffix='' sql=tpch.sql
for sf in "$@"; do
  src=$DATA_DIR/tpch-sf$sf
  if [ ! -f "$src/.done" ]; then
    rm -rf "$src"; mkdir -p "$src"
    # With --parts, each table is written to its own directory: $src/TABLE/TABLE.N.parquet.
    tpchgen-cli parquet --scale-factor "$sf" --parts $(( sf > 4 ? sf / 4 : 1 )) --output-dir "$src"
    touch "$src/.done"
  fi
  db=lakeserve_tpch_sf$sf$suffix
  echo "== $db from $src"
  "$SPARK" -f $sql --hivevar db=${db}_spark --hivevar src="$src" --hivevar props="$PROPS"
  for t in supplier customer part partsupp; do
    "$SPARK" -f compact.sql --hivevar table=${db}_spark.$t
  done
  for t in region nation supplier customer part partsupp orders lineitem; do
    "$SPARK" -f maintain.sql --hivevar table=${db}_spark.$t
  done
  "${PYTHON:-python3}" rewrite.py ${db}_spark $db region nation supplier customer part partsupp orders lineitem
done
