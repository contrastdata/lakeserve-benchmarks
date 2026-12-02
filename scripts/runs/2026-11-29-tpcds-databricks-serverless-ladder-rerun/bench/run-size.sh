#!/bin/bash
# run-size.sh SIZE WH: SF100 ladder (3 warm passes, seeds 11,23,37,59), then SF1000 ladder (2 warm, seeds 11,23), then stop the warehouse.
set -uo pipefail
SIZE=$1 WH=$2; cd /opt/bench
log(){ echo "[$(date -u +%FT%TZ)] $*"; }
WARM_PASSES=3 FUZZ_SEEDS=11,23,37,59 ./dbx-ladder.sh 100 $SIZE $WH; log "sf100 exit $?"
WARM_PASSES=2 FUZZ_SEEDS=11,23 ./dbx-ladder.sh 1000 $SIZE $WH; log "sf1000 exit $?"
./dbxp.sh POST /api/2.0/sql/warehouses/$WH/stop '{}' >/dev/null; log "stop requested"
for i in $(seq 1 60); do s=$(./dbxp.sh GET /api/2.0/sql/warehouses/$WH | python3 -c 'import sys,json;print(json.load(sys.stdin).get("state"))'); [ "$s" = STOPPED ] && break; sleep 10; done
log "final state $s"
