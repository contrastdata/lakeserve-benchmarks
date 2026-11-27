#!/bin/bash
until ssh -i ~/.ssh/tpcds-bench.pem ubuntu@172.31.38.223 "grep -q "load sf1000 done" /tmp/ch-load1000.log"; do sleep 30; done
WARM_PASSES=2 FUZZ_SEEDS=11,23 TIMEOUT=1800 ./ladder.sh clickhouse 1000 m8gd16
