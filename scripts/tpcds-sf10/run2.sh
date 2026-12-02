#!/usr/bin/env bash
set -u
source "$HOME/.config/research-box/storage.sh" 2>/dev/null
W=/mnt/flowbuild/agents/capy-jacob/tpcds-rerun; C=/mnt/flowbuild/agents/capy-jacob/cache
PY=/mnt/flowbuild/agents/capy-jacob/lakeserve/venv/bin/python
export W BENCH=/mnt/flowbuild/agents/capy-jacob/lsfix2/lakeserve/bench PASSES=${PASSES:-3}
Q=/mnt/flowbuild/agents/capy-jacob/lsfix2/datafusion/datafusion/core/tests/tpc-ds
cd $W
port() { for _ in $(seq 1 240); do (echo > /dev/tcp/127.0.0.1/$1) 2>/dev/null && return 0; sleep 0.5; done; echo "PORT $1 NEVER OPENED"; return 1; }
stop() { for f in "$@"; do kill $(tr , ' ' < pids/$f) 2>/dev/null; done; sleep 5; }
aws sts get-caller-identity --profile embrasure > /dev/null; echo STS $?
echo "##### single $(date -u) load: $(cut -d' ' -f1-3 /proc/loadavg)"
./start.sh main7 single 15301 $C/subresult-ab-A; ./start.sh fix17 single 15302 $C/subresult-ab-B; ./start.sh main8 single 15303 $C/subresult-E-ab-A; ./start.sh main9 single 15304 $C/subresult-E-ab-B
port 15301 && port 15302 && port 15303 && port 15304; sleep 5
SERVERS="main7=sc://localhost:15301 fix17=sc://localhost:15302 main8=sc://localhost:15303 main9=sc://localhost:15304" $PY abn.py single lakeserve_tpcds_sf10 $Q run2-single 2>&1 | grep -v WARN | tail -80
echo "single end load: $(cut -d' ' -f1-3 /proc/loadavg)"
stop main7-single fix17-single main8-single main9-single
echo "##### cluster $(date -u) load: $(cut -d' ' -f1-3 /proc/loadavg)"
./start.sh main7 cluster 15321 $C/subresult-clusterA; ./start.sh fix17 cluster 15341 $C/subresult-clusterB; ./start.sh main8 cluster 15361 $C/subresult-cluster; ./start.sh main9 cluster 15381 $C/subresult-C-cluster
port 15321 && port 15341 && port 15361 && port 15381; sleep 20
grep -h 'registered' logs/*-cluster-c.log | tail -6
SERVERS="main7=sc://localhost:15321 fix17=sc://localhost:15341 main8=sc://localhost:15361 main9=sc://localhost:15381" $PY abn.py cluster lakeserve_tpcds_sf10 $Q run2-cluster 2>&1 | grep -v WARN | tail -80
echo "cluster end load: $(cut -d' ' -f1-3 /proc/loadavg)"
stop main7-cluster fix17-cluster main8-cluster main9-cluster
echo "##### done $(date -u)"
