#!/bin/bash
# s3copy.sh SF: server-side copy of the SF Parquet from the data bucket to the bucket in Databricks' region, then
# key+size verification. The 2026-11-27 load ran this for SF1000 (as s3copy-sf1000.sh, with SF fixed to 1000); the SF100
# copy has no recorded script; this one serves both.
# Environment: BENCH_BUCKET and BENCH_BUCKET_USE2 (required), BENCH_REGION (default us-west-2), BENCH_REGION_USE2 (default us-east-2),
# COPY_AWS_CONFIG (optional AWS CLI config file; the SF1000 copy used one whose contents were not recorded),
# MIN_FILES (default 900 at SF1000, 0 otherwise: the check needs more source files than this).
set -uo pipefail
SF=${1:?usage: s3copy.sh SF}
SR=${BENCH_REGION:-us-west-2} TR=${BENCH_REGION_USE2:-us-east-2}
MIN_FILES=${MIN_FILES:-$([ "$SF" = 1000 ] && echo 900 || echo 0)}
export AWS_MAX_ATTEMPTS=10
S=s3://${BENCH_BUCKET:?set BENCH_BUCKET}/tpcds-bench/parquet/sf$SF
T=s3://${BENCH_BUCKET_USE2:?set BENCH_BUCKET_USE2}/tpcds-bench/parquet/sf$SF
[ -z "${COPY_AWS_CONFIG:-}" ] || export AWS_CONFIG_FILE=$COPY_AWS_CONFIG
echo "[$(date -u +%FT%TZ)] copy start"
aws s3 sync $S $T --source-region $SR --region $TR --only-show-errors; rc=$?
echo "[$(date -u +%FT%TZ)] copy exit $rc"
aws s3 ls --recursive $S/ --region $SR | awk '{print $3, $4}' | sed "s#tpcds-bench/parquet/sf$SF/##" | sort > /tmp/sf$SF-src.txt
aws s3 ls --recursive $T/ --region $TR | awk '{print $3, $4}' | sed "s#tpcds-bench/parquet/sf$SF/##" | sort > /tmp/sf$SF-dst.txt
wc -l /tmp/sf$SF-src.txt /tmp/sf$SF-dst.txt
if [ $(wc -l < /tmp/sf$SF-src.txt) -gt $MIN_FILES ] && cmp -s /tmp/sf$SF-src.txt /tmp/sf$SF-dst.txt; then echo "VERIFY OK: keys and sizes match"; else echo "VERIFY FAILED"; diff /tmp/sf$SF-src.txt /tmp/sf$SF-dst.txt | head -20; fi
