#!/usr/bin/env bash
# Copied unchanged (below this header) from github.com/contrastdata/lakeserve bench/datagen/spark.sh at commit
# 63af502591201596d109c6e289905994156a5e05 (origin/main, 2026-12-02). That repository's history starts on 2026-12-01; its first
# version of this file had the same Spark settings and read WAREHOUSE and REGION from an environment file instead.
# Which revision the 2026-11 data runs used was not recorded. ice.sh sets SPARK_HOME, WAREHOUSE and AWS_REGION.
# Runs spark-sql against the benchmark Iceberg catalog (AWS Glue) with Spark 4.1 and Iceberg 1.12.
# Iceberg has no Spark 4.3 runtime yet, so tables are written with Spark 4.1.
# Usage: spark.sh -f FILE.sql [--hivevar name=value ...]
set -euo pipefail
SPARK_HOME=${SPARK_HOME:-$HOME/opt/spark-4.1.4-bin-hadoop3}
WAREHOUSE=${WAREHOUSE:-s3://lakeserve-bench-$(aws sts get-caller-identity --query Account --output text)-usw2/iceberg}
REGION=${AWS_REGION:-us-west-2}
CORES=${CORES:-$(nproc)}
MEM_GB=$(( $(awk '/MemTotal/{print int($2/1048576)}' /proc/meminfo) * 3 / 4 ))
LOCAL_DIR=${SPARK_LOCAL_DIR:-$HOME/spark-tmp}
mkdir -p "$LOCAL_DIR"
exec "$SPARK_HOME/bin/spark-sql" \
  --master "local[$CORES]" \
  --driver-memory "${MEM_GB}g" \
  --conf spark.local.dir="$LOCAL_DIR" \
  --conf spark.sql.shuffle.partitions=$(( CORES * 4 )) \
  --conf spark.sql.adaptive.enabled=true \
  --conf spark.sql.ansi.enabled=true \
  --conf spark.sql.session.timeZone=UTC \
  --conf spark.sql.extensions=org.apache.iceberg.spark.extensions.IcebergSparkSessionExtensions \
  --conf spark.sql.catalog.glue=org.apache.iceberg.spark.SparkCatalog \
  --conf spark.sql.catalog.glue.type=glue \
  --conf spark.sql.catalog.glue.warehouse="$WAREHOUSE" \
  --conf spark.sql.catalog.glue.io-impl=org.apache.iceberg.aws.s3.S3FileIO \
  --conf spark.sql.catalog.glue.client.region="$REGION" \
  --conf spark.sql.catalog.glue.http-client.apache.max-connections=$(( CORES * 4 )) \
  --conf spark.sql.defaultCatalog=glue \
  --conf spark.ui.enabled=false \
  "$@"
