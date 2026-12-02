#!/bin/bash
# ab.sh: version A/B on the MergeTree box after all measured runs: 26.11.5.8 / 26.11.2.4 / 26.11.5.8, warm, same box and data.
cd /opt/bench
: "${CH_HOST:?set CH_HOST to the ClickHouse server address}"
export CH_HOST CLICKHOUSE_URL=http://$CH_HOST:8123
S="ssh -i $HOME/.ssh/tpcds-bench.pem -o ConnectTimeout=10 ubuntu@$CH_HOST"
until [ -f runs/ALLDONE ]; do sleep 20; done
setv() { $S "sudo systemctl stop clickhouse-server; sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -q --allow-downgrades clickhouse-common-static=$1 clickhouse-server=$1 clickhouse-client=$1 >/dev/null 2>&1; sudo systemctl start clickhouse-server"; until curl -fsS "$CLICKHOUSE_URL/ping" >/dev/null 2>&1; do sleep 2; done; sleep 5; }
run() {
  v=$(curl -fsS "$CLICKHOUSE_URL" --data-binary "SELECT version()"); echo "[$(date -u +%FT%TZ)] ab $1 version=$v"
  CH_DATABASE=tpcds_sf100 /opt/venv/bin/python tpcds_bench.py clickhouse --sf 100 --queries q03,q19,q42,q52,q55,q64,q93 --passes 6 --phase ab-$1 --config ab --keep results-ab --out runs/ab-sf100.jsonl > /dev/null
  CH_DATABASE=tpcds_sf1000 /opt/venv/bin/python tpcds_bench.py clickhouse --sf 1000 --queries q16,q18,q42,q62,q72,q92 --passes 3 --timeout 1800 --phase ab-$1 --config ab --keep results-ab --out runs/ab-sf1000.jsonl > /dev/null
}
run A1-26.11.5.8
setv 26.11.2.4; run B-26.11.2.4
setv 26.11.5.8; run A2-26.11.5.8
touch runs/ABDONE
