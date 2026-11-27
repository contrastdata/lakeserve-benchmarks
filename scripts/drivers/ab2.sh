#!/bin/bash
# ab2.sh: interleaved repeat of the statements fix1 looked slower on, 4 passes x 5 seeds per build, two rounds.
set -euo pipefail
export AWS_PROFILE=embrasure CLUSTER_REGION=us-west-2 BINARY_S3=s3://lakeserve-bench-289473115160-usw2/tmp/tpcdsbench-bin
cd /mnt/flowbuild/agents/capy-jacob/tpcds-rerun
C="ssh -i $HOME/.ssh/tpcds-bench.pem ubuntu@$(cat client.ip)"
Q=q10,q11,q15,q24,q25,q33,q40,q51,q56,q65,q66,q69,q84,q93,q28,q88,q90
aws s3 ls $BINARY_S3/status/ 
for round in 1 2; do for b in main14 fix1; do
  ./cluster.sh use $b
  $C "cd /opt/bench && . ./ls.env && export LAKESERVE_BUILD=$b && /opt/venv/bin/python tpcds_bench.py lakeserve --sf 100 --config ab2-$b-r$round --phase rep --seeds qual,11,23,37,59 --queries $Q --passes 4 --out runs/lakeserve-sf100-ab2.jsonl > runs/ab2-$b-$round.log 2>&1"
done; done
./cluster.sh use main13
echo AB2-DONE
