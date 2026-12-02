#!/bin/bash
# s3copy-sf1000.sh: server-side copy of SF1000 Parquet us-west-2 -> us-east-2, then key+size verification
set -uo pipefail
: "${BENCH_BUCKET:?set BENCH_BUCKET, the benchmark bucket in us-west-2}"
: "${BENCH_BUCKET_USE2:?set BENCH_BUCKET_USE2, the benchmark bucket in us-east-2}"
export AWS_MAX_ATTEMPTS=10
S=s3://$BENCH_BUCKET/tpcds-bench/parquet/sf1000
T=s3://$BENCH_BUCKET_USE2/tpcds-bench/parquet/sf1000
export AWS_CONFIG_FILE=${WORK:-$HOME/tpcds}/.aws-config-copy
echo "[$(date -u +%FT%TZ)] copy start"
aws s3 sync $S $T --source-region us-west-2 --region us-east-2 --only-show-errors; rc=$?
echo "[$(date -u +%FT%TZ)] copy exit $rc"
aws s3 ls --recursive $S/ --region us-west-2 | awk '{print $3, $4}' | sed 's#tpcds-bench/parquet/sf1000/##' | sort > /tmp/sf1000-src.txt
aws s3 ls --recursive $T/ --region us-east-2 | awk '{print $3, $4}' | sed 's#tpcds-bench/parquet/sf1000/##' | sort > /tmp/sf1000-dst.txt
wc -l /tmp/sf1000-src.txt /tmp/sf1000-dst.txt
if [ $(wc -l < /tmp/sf1000-src.txt) -gt 900 ] && cmp -s /tmp/sf1000-src.txt /tmp/sf1000-dst.txt; then echo "VERIFY OK: keys and sizes match"; else echo "VERIFY FAILED"; diff /tmp/sf1000-src.txt /tmp/sf1000-dst.txt | head -20; fi
