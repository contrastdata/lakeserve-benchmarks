#!/bin/bash
# dbx-setup.sh: the Databricks side before dbx-load.sh and dbx-ladder.sh: the three SQL warehouses and the catalog.
# The published warehouses were created by hand. This script applies the settings the records give: Serverless PRO,
# one cluster (min = max = 1), 5-minute auto-stop, spot policy COST_OPTIMIZED, sizes Medium, Large and X-Large; catalog
# tpcds_bench with schemas sf100 and sf1000 and predictive optimization disabled (dbx-load.sh disables it again).
# Needs dbxp.sh and dbxq.sh (RERUN_DIR, DATABRICKS_SERVER_HOSTNAME, DATABRICKS_CLIENT_ID, RERUN_DIR/.dbxp-secret).
# CATALOG_LOCATION: optional MANAGED LOCATION for the catalog, if the workspace has no default storage.
# Prints one "SIZE WAREHOUSE_ID" line per warehouse, for dbx-load.sh and dbx-ladder.sh.
set -euo pipefail
D=${RERUN_DIR:?set RERUN_DIR}
ids=()
for size in Medium Large X-Large; do
  name=tpcds-bench-$(echo $size | tr 'A-Z' 'a-z')
  id=$($D/dbxp.sh GET /api/2.0/sql/warehouses | python3 -c 'import json,sys; n=sys.argv[1]; print(next((w["id"] for w in json.load(sys.stdin).get("warehouses", []) if w["name"] == n), ""))' "$name")
  if [ -z "$id" ]; then
    body=$(python3 -c 'import json,sys; print(json.dumps({"name": sys.argv[1], "cluster_size": sys.argv[2], "min_num_clusters": 1, "max_num_clusters": 1, "auto_stop_mins": 5, "enable_serverless_compute": True, "warehouse_type": "PRO", "spot_instance_policy": "COST_OPTIMIZED"}))' "$name" "$size")
    id=$($D/dbxp.sh POST /api/2.0/sql/warehouses "$body" | python3 -c 'import json,sys; print(json.load(sys.stdin)["id"])')
  fi
  ids+=("$id"); echo "$size $id"
done
wh=${ids[0]}
$D/dbxq.sh $wh "CREATE CATALOG IF NOT EXISTS tpcds_bench${CATALOG_LOCATION:+ MANAGED LOCATION '$CATALOG_LOCATION'}" >/dev/null
for sf in 100 1000; do $D/dbxq.sh $wh "CREATE SCHEMA IF NOT EXISTS tpcds_bench.sf$sf" >/dev/null; done
$D/dbxq.sh $wh "ALTER CATALOG tpcds_bench DISABLE PREDICTIVE OPTIMIZATION" >/dev/null
