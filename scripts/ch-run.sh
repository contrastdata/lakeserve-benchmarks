#!/bin/bash
# ch-run.sh single|cluster-ice|cluster-mt SUITE:SF...: for each suite and scale factor, loads ClickHouse's tables
# (scripts/ch-load.py on the node), checks their row counts against the Iceberg source, then runs the target
# (scripts/run.sh). From a checkout of this repository on the client, with scripts/config.env filled in.
#   single       ClickHouse on Iceberg, one node (CH1): IcebergS3 tables              -> ch-ice-single
#   cluster-ice  ClickHouse on Iceberg, 4 nodes (CHC): IcebergS3 tables on every node  -> ch-ice-4n
#   cluster-mt   ClickHouse ReplicatedMergeTree, 4 nodes (CHC): loaded once on the first node, every replica checked
#                                                                                      -> ch-mt-4n
set -euo pipefail
cd "$(dirname "$0")/.."
set -a; . scripts/config.env; set +a
mkdir -p runs
S="ssh -i ${SSH_KEY:-$HOME/.ssh/id_ed25519} -o StrictHostKeyChecking=accept-new -o BatchMode=yes"
G=$1; shift
case $G in
  single) nodes="$CH1"; load="$CH1"; target=ch-ice-single; mode=ice;;
  cluster-ice) nodes="$CHC"; load="$CHC"; target=ch-ice-4n; mode=ice;;
  cluster-mt) nodes="$CHC"; load="${CHC%% *}"; target=ch-mt-4n; mode=replicated;;
  *) echo "unknown group $G" >&2; exit 64;;
esac
log() { echo "[$(date -u +%FT%TZ)] $*" | tee -a runs/ch-run-$G.log; }
[ $G = cluster-ice ] && /opt/venv/bin/python harness/ch_cluster_queries.py >/dev/null
for job in "$@"; do
  suite=${job%%:*} sf=${job##*:} bad=0
  for h in $load; do
    scp -q -i "${SSH_KEY:-$HOME/.ssh/id_ed25519}" scripts/ch-load.py ubuntu@$h:/tmp/ch-load.py
    $S ubuntu@$h "sudo BUCKET=$BUCKET REGION=${REGION:-us-west-2} python3 /tmp/ch-load.py $suite $sf $mode" > runs/load-$G-$suite-$sf-$h.txt 2>&1 &
  done; wait
  # Each line: table, ClickHouse's row count (every replica's, on the replicated cluster), the Iceberg source's.
  for h in $load; do
    f=runs/load-$G-$suite-$sf-$h.txt
    [ "$(grep -c $'\t' $f)" -gt 0 ] && awk -F'\t' 'NF==3 && $2!=$3 {b=1} END {exit b}' $f || { log "load of $job on $h not verified"; bad=1; }
  done
  [ $bad = 1 ] && continue
  log "loaded $job on $(echo $load | wc -w) node(s), row counts verified"
  ./scripts/run.sh $target $suite $sf >> runs/queue-$target.log 2>&1 || log "FAILED $target $job"
done
