#!/bin/bash
# ab.sh: after the SF1000 16-worker rung, SF100 A/B of main14 (e93bfb87) vs fix1 (e93bfb87 + 2bb9d68d) on 16 workers,
# then back to main13 for the remaining SF1000 rungs.
set -euo pipefail
: "${BENCH_BUCKET:?set BENCH_BUCKET, the benchmark bucket in us-west-2}"
export CLUSTER_REGION=us-west-2 BINARY_S3=s3://$BENCH_BUCKET/tmp/tpcdsbench-bin
cd "${WORK:-$HOME/tpcds}"
C="ssh -i $HOME/.ssh/tpcds-bench.pem ubuntu@$(cat client.ip)"
until $C 'grep -q "done lakeserve sf1000 w16" /opt/bench/runs/ladder-ls1000-w16.log'; do sleep 30; done
for b in main14 fix1; do
  ./cluster.sh use $b
  $C "cd /opt/bench && sed -i 's/LAKESERVE_BUILD=[^ ]*/LAKESERVE_BUILD=$b/' ls.env && ./ladder.sh lakeserve 100 ab-$b-w16 > runs/ladder-ab-$b.log 2>&1"
done
./cluster.sh use main13
$C "cd /opt/bench && sed -i 's/LAKESERVE_BUILD=[^ ]*/LAKESERVE_BUILD=main13-ca6462de/' ls.env"
echo AB-DONE
