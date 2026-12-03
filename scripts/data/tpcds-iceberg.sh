#!/bin/bash
# tpcds-iceberg.sh SF: the TPC-DS Parquet of tpcds-gen.sh (/mnt/nvme/pq/sfSF) as Iceberg v2 tables in the Glue database
# lakeserve_tpcds_bench_sfSF, with Spark (spark.sh, tpcds.sql). rewrite_suites.py reads them.
set -euo pipefail
SF=$1
cd "$(dirname "$0")"; set -a; . ../config.env; set +a
export WAREHOUSE=s3://$BUCKET/iceberg CORES=${CORES:-8} SPARK_LOCAL_DIR=/mnt/nvme/spark-tmp
./spark.sh -f tpcds.sql --hivevar db=lakeserve_tpcds_bench_sf$SF --hivevar src=/mnt/nvme/pq/sf$SF --hivevar props="'format-version'='2', 'write.parquet.compression-codec'='zstd', 'write.metadata.delete-after-commit.enabled'='true', 'write.metadata.previous-versions-max'='1', 'write.target-file-size-bytes'='268435456'"
