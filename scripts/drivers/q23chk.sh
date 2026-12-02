#!/bin/bash
# q23chk.sh: isolate the SF1000 q23b wrong answers: main13 (control), main14 (e93bfb87) and fix1 (e93bfb87 + 2bb9d68d), interleaved, 16 workers.
set -uo pipefail
: "${BENCH_BUCKET:?set BENCH_BUCKET, the benchmark bucket in us-west-2}"
export CLUSTER_REGION=us-west-2 BINARY_S3=s3://$BENCH_BUCKET/tmp/tpcdsbench-bin
cd "${WORK:-$HOME/tpcds}"
C="ssh -i $HOME/.ssh/tpcds-bench.pem -o ConnectTimeout=10 ubuntu@$(cat client.ip)"
log() { echo "[$(date -u +%FT%TZ)] $*"; }
until $C 'grep -q "users=32 done" /opt/bench/runs/conc-ls1000-w16.log 2>/dev/null || ! pgrep -f conc.py >/dev/null'; do sleep 30; done
log "BI w16 finished"
for b in main13 main14 fix1 main14 fix1; do
  ./cluster.sh use $b || exit 1
  $C "cd /opt/bench && . ./ls.env && /opt/venv/bin/python tpcds_bench.py lakeserve --sf 1000 --seeds qual,11,23 --queries q23 --passes 2 --phase check --config chk-$b --timeout 900 --keep /opt/bench/results-q23/$b --out runs/lakeserve-sf1000-q23chk.jsonl" | sed "s/^/$b /"
done
log Q23CHK-DONE
