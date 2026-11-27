#!/bin/bash
# s3copy-sf1000.sh: server-side copy of SF1000 Parquet us-west-2 -> us-east-2, then key+size verification
set -uo pipefail
export AWS_PROFILE=embrasure AWS_MAX_ATTEMPTS=10
S=s3://lakeserve-bench-289473115160-usw2/tpcds-bench/parquet/sf1000
T=s3://lakeserve-bench-289473115160-use2/tpcds-bench/parquet/sf1000
export AWS_CONFIG_FILE=/mnt/flowbuild/agents/capy-jacob/tpcds-rerun/.aws-config-copy
echo "[$(date -u +%FT%TZ)] copy start"
aws s3 sync $S $T --source-region us-west-2 --region us-east-2 --only-show-errors; rc=$?
echo "[$(date -u +%FT%TZ)] copy exit $rc"
aws s3 ls --recursive $S/ --region us-west-2 | awk '{print $3, $4}' | sed 's#tpcds-bench/parquet/sf1000/##' | sort > /tmp/sf1000-src.txt
aws s3 ls --recursive $T/ --region us-east-2 | awk '{print $3, $4}' | sed 's#tpcds-bench/parquet/sf1000/##' | sort > /tmp/sf1000-dst.txt
wc -l /tmp/sf1000-src.txt /tmp/sf1000-dst.txt
if [ $(wc -l < /tmp/sf1000-src.txt) -gt 900 ] && cmp -s /tmp/sf1000-src.txt /tmp/sf1000-dst.txt; then echo "VERIFY OK: keys and sizes match"; else echo "VERIFY FAILED"; diff /tmp/sf1000-src.txt /tmp/sf1000-dst.txt | head -20; fi
