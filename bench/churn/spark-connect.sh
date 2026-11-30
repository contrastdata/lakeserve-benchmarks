#!/usr/bin/env bash
# (Re)starts the Spark Connect server that run.py writes through, on port 15003, with the Iceberg
# runtime and AWS bundle jars in $SPARK_HOME/jars and the Glue Iceberg catalog as the default.
# Usage: spark-connect.sh [WAREHOUSE]   (default s3://lakeserve-bench-ACCOUNT-usw2/iceberg,
# ACCOUNT being the AWS account of the credentials)
#
# local[*,4] lets a task fail four times before its job fails: with the instance profile, tasks
# that open S3 clients at once can be throttled by IMDS, which fails a lone attempt.
set -eu
SPARK_HOME=${SPARK_HOME:-$HOME/opt/spark-4.1.4-bin-hadoop3}
WAREHOUSE=${1:-s3://lakeserve-bench-$(aws sts get-caller-identity --query Account --output text)-usw2/iceberg}
"$SPARK_HOME/sbin/stop-connect-server.sh" >/dev/null 2>&1 || true
mkdir -p /mnt/nvme/spark-tmp
"$SPARK_HOME/sbin/start-connect-server.sh" \
  --master 'local[*,4]' \
  --conf spark.driver.memory=10g \
  --conf spark.local.dir=/mnt/nvme/spark-tmp \
  --conf spark.ui.enabled=false \
  --conf spark.connect.grpc.binding.port=15003 \
  --conf spark.sql.ansi.enabled=true \
  --conf spark.sql.session.timeZone=UTC \
  --conf spark.sql.extensions=org.apache.iceberg.spark.extensions.IcebergSparkSessionExtensions \
  --conf spark.sql.defaultCatalog=glue \
  --conf spark.sql.catalog.glue=org.apache.iceberg.spark.SparkCatalog \
  --conf spark.sql.catalog.glue.type=glue \
  --conf spark.sql.catalog.glue.client.region=us-west-2 \
  --conf spark.sql.catalog.glue.io-impl=org.apache.iceberg.aws.s3.S3FileIO \
  --conf spark.sql.catalog.glue.warehouse="$WAREHOUSE"
for _ in $(seq 1 120); do
  (exec 3<>/dev/tcp/127.0.0.1/15003) 2>/dev/null && { echo "Spark Connect listening on 15003"; exit 0; }
  sleep 1
done
echo "Spark Connect did not start; see $SPARK_HOME/logs" >&2
exit 1
