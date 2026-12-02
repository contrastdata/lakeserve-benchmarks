#!/bin/bash
source ~/.cargo/env
export B=${BUILD_ROOT:?set BUILD_ROOT}
cd $B/lakeserve/src/lakeserve
L=$B/lakeserve/test.log
echo "[$(date -u +%FT%TZ)] waiting for lock" > $L
flock $B/build.lock bash -c 'echo "[$(date -u +%FT%TZ)] test start"; CARGO_TARGET_DIR=$B/lakeserve/t-test cargo test --locked -j 3 -p lakeserve-distributed > $B/lakeserve/test-full.log 2>&1; echo rc=$?; grep -E "^test result|FAILED|panicked|^error" $B/lakeserve/test-full.log | head -60; echo "[$(date -u +%FT%TZ)] test done"' >> $L 2>&1
echo TEST-DONE >> $L
