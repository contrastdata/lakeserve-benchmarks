#!/bin/bash
# ice.sh SF: local Parquet (gen.sh) -> Iceberg v2 tables in Glue lakeserve_tpcds_bench_sfSF.
# Environment: BENCH_BUCKET (required; tables go under s3://$BENCH_BUCKET/tpcds-bench/iceberg), BENCH_REGION (default
# us-west-2). Runs spark.sh and tpcds.sql from this directory with Spark 4.1.4 and Iceberg 1.12.0, which it installs under
# /mnt/nvme if SPARK_HOME has no spark-sql. The records name Iceberg 1.12 without a patch release; 1.12.0 is the pin.
set -euo pipefail
SF=$1
here="$(cd "$(dirname "$0")" && pwd)"
SPARK_VERSION=4.1.4 ICEBERG_VERSION=1.12.0
export SPARK_HOME=${SPARK_HOME:-/mnt/nvme/spark-$SPARK_VERSION-bin-hadoop3}
export AWS_REGION=${BENCH_REGION:-us-west-2}
if [ ! -x "$SPARK_HOME/bin/spark-sql" ]; then
  t=spark-$SPARK_VERSION-bin-hadoop3.tgz u=https://archive.apache.org/dist/spark/spark-$SPARK_VERSION
  curl -fsSL -o /mnt/nvme/$t $u/$t && curl -fsSL -o /mnt/nvme/$t.sha512 $u/$t.sha512
  want=$(tr -d ' \n' < /mnt/nvme/$t.sha512 | grep -oiE '[0-9a-f]{128}' | head -1)
  [ "$(sha512sum /mnt/nvme/$t | cut -d' ' -f1)" = "${want,,}" ] || { echo "sha512 mismatch for $t" >&2; exit 1; }
  mkdir -p "$SPARK_HOME" && tar -xzf /mnt/nvme/$t -C "$SPARK_HOME" --strip-components=1
fi
for a in iceberg-spark-runtime-4.1_2.13 iceberg-aws-bundle; do
  j=$SPARK_HOME/jars/$a-$ICEBERG_VERSION.jar
  [ -f "$j" ] && continue
  u=https://repo1.maven.org/maven2/org/apache/iceberg/$a/$ICEBERG_VERSION/$a-$ICEBERG_VERSION.jar
  curl -fsSL -o "$j.tmp" "$u"
  [ "$(sha1sum "$j.tmp" | cut -d' ' -f1)" = "$(curl -fsSL "$u.sha1" | cut -c1-40)" ] || { echo "sha1 mismatch for $a" >&2; exit 1; }
  mv "$j.tmp" "$j"
done
export WAREHOUSE=s3://${BENCH_BUCKET}/tpcds-bench/iceberg CORES=${CORES:-8} SPARK_LOCAL_DIR=/mnt/nvme/spark-tmp
cd /mnt/nvme
echo "[$(date -u +%FT%TZ)] iceberg sf$SF"
"$here/spark.sh" -f "$here/tpcds.sql" --hivevar db=lakeserve_tpcds_bench_sf$SF --hivevar src=/mnt/nvme/pq/sf$SF --hivevar props="'format-version'='2', 'write.parquet.compression-codec'='zstd', 'write.metadata.delete-after-commit.enabled'='true', 'write.metadata.previous-versions-max'='1', 'write.target-file-size-bytes'='268435456'"
echo "[$(date -u +%FT%TZ)] iceberg sf$SF done"
