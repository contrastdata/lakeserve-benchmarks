#!/usr/bin/env bash
# Generates S1 tables: Spark writes and maintains DB_spark, and rewrite.py writes DB from it with
# Lakeserve's writer (LAKESERVE: the Spark Connect address of a Lakeserve on ci/glue-catalog.env).
# Usage: s1-all.sh SIZE... where SIZE is 1m, 1b, 10b or 50b.
# File counts are SunnyData's (1b: 61 by date, 127 by id; 10b: 506, 268; 50b: 1877 by date).
set -euo pipefail
cd "$(dirname "$0")"
declare -A ROWS=([1m]=1000000 [1b]=1000000000 [10b]=10000000000 [50b]=50000000000)
declare -A DATE_FILES=([1m]=1 [1b]=61 [10b]=506 [50b]=1877)
declare -A ID_FILES=([1m]=1 [1b]=127 [10b]=268)
for size in "$@"; do
  for layout in date id; do
    if [ $layout = date ]; then files=${DATE_FILES[$size]}; cluster=transaction_date
    else files=${ID_FILES[$size]:-}; cluster=transaction_id; fi
    [ -n "$files" ] || continue
    db=lakeserve_s1_${size}_${layout}${DB_SUFFIX:-}
    echo "== $db: ${ROWS[$size]} rows, $files files by $cluster"
    ./spark.sh -f s1.sql --hivevar db=${db}_spark --hivevar rows=${ROWS[$size]} --hivevar files=$files \
      --hivevar cluster=$cluster --hivevar page_bytes=${PAGE_BYTES:-8388608} --hivevar page_rows=${PAGE_ROWS:-1048576}
    for t in transactions customers; do ./spark.sh -f maintain.sql --hivevar table=${db}_spark.$t; done
    "${PYTHON:-python3}" rewrite.py ${db}_spark $db transactions customers
  done
done
