#!/bin/bash
cd "$(dirname "$0")"; K=~/.ssh/tpcds-bench.pem
rsync -a -e "ssh -i $K -o ConnectTimeout=10" ubuntu@$ICE_CLIENT_IP:/opt/bench/runs/ data/ice/
rsync -a -e "ssh -i $K -o ConnectTimeout=10" ubuntu@$ICE_CLIENT_IP:/opt/bench/results/clickhouse/ res/ch-ice/
