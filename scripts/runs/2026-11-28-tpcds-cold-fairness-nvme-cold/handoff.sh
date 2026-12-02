#!/bin/bash
# handoff.sh: when fix1 SF1000 is done, stop drive.sh before it moves on to main14, then run BUILDS=main.
cd "$(dirname "$0")"
K="-i $HOME/.ssh/tpcds-bench.pem -o ConnectTimeout=10"
until ssh $K ubuntu@$CLIENT_IP test -f /opt/bench/runs/fix1-sf1000.done 2>/dev/null; do sleep 2; done
pkill -f "^/bin/bash ./drive.sh"; sleep 2
echo "[$(date -u +%FT%TZ)] handoff: drive.sh stopped after fix1" >> drive.log
mv drive.log drive-fix1.log
BUILDS=main ./drive.sh > drive.log 2>&1
