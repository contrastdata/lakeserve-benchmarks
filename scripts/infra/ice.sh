#!/bin/bash
# ice.sh SF: local Parquet -> Iceberg v2 tables in Glue lakeserve_tpcds_bench_sfSF (us-west-2)
set -euo pipefail
: "${BENCH_BUCKET:?set BENCH_BUCKET, the benchmark bucket in us-west-2}"
SF=$1
export WAREHOUSE=s3://$BENCH_BUCKET/tpcds-bench/iceberg CORES=${CORES:-8} SPARK_LOCAL_DIR=/mnt/nvme/spark-tmp
cd /mnt/nvme
echo "[$(date -u +%FT%TZ)] iceberg sf$SF"
./spark.sh -f tpcds.sql --hivevar db=lakeserve_tpcds_bench_sf$SF --hivevar src=/mnt/nvme/pq/sf$SF --hivevar props="'format-version'='2', 'write.parquet.compression-codec'='zstd', 'write.metadata.delete-after-commit.enabled'='true', 'write.metadata.previous-versions-max'='1', 'write.target-file-size-bytes'='268435456'"
echo "[$(date -u +%FT%TZ)] iceberg sf$SF done"
