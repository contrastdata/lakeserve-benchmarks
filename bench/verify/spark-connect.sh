#!/usr/bin/env bash
# Starts Spark 4.1's Spark Connect server over the benchmark Iceberg catalog (AWS Glue), as the
# reference engine for result comparison. Usage: [MEM_GB=N] spark-connect.sh [PORT]   (default 15003;
# the driver gets MEM_GB GiB, half of physical memory by default). SPARK_HOME selects another Spark;
# CATALOG=none starts it without the catalog, for a Spark without Iceberg's jars. A Spark other
# than 4.1 keeps its process id apart, so that starting it leaves a running 4.1 alone.
set -euo pipefail
SPARK_HOME=${SPARK_HOME:-$HOME/opt/spark-4.1.4-bin-hadoop3}
WAREHOUSE=${WAREHOUSE:-s3://lakeserve-bench-$(aws sts get-caller-identity --query Account --output text)-usw2/iceberg}
PORT=${1:-15003}
MEM_GB=${MEM_GB:-$(( $(awk '/MemTotal/{print int($2/1048576)}' /proc/meminfo) / 2 ))}
[ "$SPARK_HOME" = "$HOME/opt/spark-4.1.4-bin-hadoop3" ] || export SPARK_PID_DIR=${SPARK_PID_DIR:-/tmp/spark-$(basename "$SPARK_HOME")}
CATALOG_CONF=(
  --conf spark.sql.extensions=org.apache.iceberg.spark.extensions.IcebergSparkSessionExtensions
  --conf spark.sql.catalog.glue=org.apache.iceberg.spark.SparkCatalog
  --conf spark.sql.catalog.glue.type=glue
  --conf spark.sql.catalog.glue.warehouse="$WAREHOUSE"
  --conf spark.sql.catalog.glue.io-impl=org.apache.iceberg.aws.s3.S3FileIO
  --conf spark.sql.catalog.glue.client.region=us-west-2
  --conf spark.sql.defaultCatalog=glue
)
[ "${CATALOG:-glue}" = none ] && CATALOG_CONF=()
"$SPARK_HOME/sbin/stop-connect-server.sh" >/dev/null 2>&1 || true
exec "$SPARK_HOME/sbin/start-connect-server.sh" \
  --master "local[*]" \
  --driver-memory "${MEM_GB}g" \
  --conf spark.connect.grpc.binding.port="$PORT" \
  --conf spark.local.dir="${SPARK_LOCAL_DIR:-/tmp}" \
  --conf spark.sql.ansi.enabled=true \
  --conf spark.sql.session.timeZone=UTC \
  "${CATALOG_CONF[@]}" \
  --conf spark.ui.enabled=false
