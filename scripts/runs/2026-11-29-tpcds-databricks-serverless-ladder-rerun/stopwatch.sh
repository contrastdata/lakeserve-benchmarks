#!/bin/bash
# stopwatch.sh: once a size's run-size.sh logs "sf1000 exit", keep stopping its warehouse until STOPPED (a stop sent right after the last statement was ignored twice)
W=$(cd "$(dirname "$0")" && pwd); S=${RERUN_DIR:?set RERUN_DIR}; IP=$(cat $W/client.ip)
declare -A WH=([M]=${WH_M:?set WH_M} [L]=${WH_L:?set WH_L})
done_n=0
while [ $done_n -lt 2 ]; do
  done_n=0
  for s in M L; do
    st=$($S/dbxp.sh GET /api/2.0/sql/warehouses/${WH[$s]} | python3 -c 'import sys,json;print(json.load(sys.stdin).get("state"))')
    fin=$(ssh -i $HOME/.ssh/tpcds-bench.pem -o ConnectTimeout=10 ubuntu@$IP "grep -c 'sf1000 exit' /opt/bench/logs/$s.log")
    if [ "$fin" = 1 ]; then
      if [ "$st" = STOPPED ]; then done_n=$((done_n+1)); else echo "$(date -u +%FT%TZ) $s finished, state $st, sending stop"; $S/dbxp.sh POST /api/2.0/sql/warehouses/${WH[$s]}/stop '{}' >/dev/null; fi
    fi
  done
  sleep 15
done
echo "$(date -u +%FT%TZ) M and L stopped"
