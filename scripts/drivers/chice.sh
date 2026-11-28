#!/bin/bash
# chice.sh: TPC-DS ladder with ClickHouse reading Lakeserve's Iceberg tables from S3 (IcebergS3), SF100 then SF1000.
cd /opt/bench
export CLICKHOUSE_URL=http://172.31.41.176:8123 CH_HOST=172.31.41.176
CH_DATABASE=tpcds_ice_sf100 ./ladder.sh clickhouse 100 iceberg cold,warm,fuzz > runs/ladder-chice100.log 2>&1
CH_DATABASE=tpcds_ice_sf1000 WARM_PASSES=2 FUZZ_SEEDS=11,23 ./ladder.sh clickhouse 1000 iceberg cold,warm,fuzz > runs/ladder-chice1000.log 2>&1
touch runs/ALLDONE
