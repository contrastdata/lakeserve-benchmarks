#!/bin/bash
cd "$(dirname "$0")"; K=~/.ssh/tpcds-bench.pem
mkdir -p data/mt data/ice res
rsync -a -e "ssh -i $K" ubuntu@$MT_CLIENT_IP:/opt/bench/runs/ data/mt/
rsync -a -e "ssh -i $K" ubuntu@$ICE_CLIENT_IP:/opt/bench/runs/ data/ice/
mkdir -p res/ch-mt res/ch-ice
rsync -a -e "ssh -i $K" ubuntu@$MT_CLIENT_IP:/opt/bench/results/clickhouse/ res/ch-mt/ 2>/dev/null
rsync -a -e "ssh -i $K" ubuntu@$ICE_CLIENT_IP:/opt/bench/results/clickhouse/ res/ch-ice/ 2>/dev/null
ln -sfn ${RERUN_DIR:?set RERUN_DIR}/res/duckdb_nl res/duckdb_nl
du -sh data res/ch-mt res/ch-ice
