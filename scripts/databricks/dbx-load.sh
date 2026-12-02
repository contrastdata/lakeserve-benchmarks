#!/bin/bash
# dbx-load.sh SF WAREHOUSE_ID: Parquet in s3://...-use2 -> managed Delta tables tpcds_bench.sfSF (plain CTAS, no clustering, stats computed), then row counts checked
set -uo pipefail
: "${BENCH_BUCKET_USE2:?set BENCH_BUCKET_USE2, the benchmark bucket in us-east-2}"
SF=$1 WH=$2 D=${WORK:-$HOME/tpcds}
SRC=s3://$BENCH_BUCKET_USE2/tpcds-bench/parquet/sf$SF
T="call_center catalog_page catalog_returns catalog_sales customer customer_address customer_demographics date_dim household_demographics income_band inventory item promotion reason ship_mode store store_returns store_sales time_dim warehouse web_page web_returns web_sales web_site"
log(){ echo "[$(date -u +%FT%TZ)] $*"; }
q(){ $D/dbxq.sh $WH "$1"; }
log "load sf$SF on $WH"
q "ALTER CATALOG tpcds_bench DISABLE PREDICTIVE OPTIMIZATION" || true
for t in $T; do
  s=$(date +%s)
  q "CREATE OR REPLACE TABLE tpcds_bench.sf$SF.$t AS SELECT * FROM parquet.\`$SRC/$t/\`" >/dev/null && log "ctas $t $(( $(date +%s)-s ))s" || log "CTAS FAILED $t"
done
for t in $T; do q "ANALYZE TABLE tpcds_bench.sf$SF.$t COMPUTE STATISTICS FOR ALL COLUMNS" >/dev/null && log "analyze $t" || log "ANALYZE FAILED $t"; done
aws s3 cp $SRC/rowcounts.txt - > /tmp/rc-sf$SF.txt
bad=0
while read t n; do
  got=$(q "SELECT count(*) FROM tpcds_bench.sf$SF.$t" | sed -E 's/.*\[\["([0-9]+)"\]\].*/\1/')
  [ "$got" = "$n" ] && echo "ok $t $n" || { echo "MISMATCH $t expected $n got $got"; bad=1; }
done < /tmp/rc-sf$SF.txt
log "load sf$SF done bad=$bad"
