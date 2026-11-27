#!/bin/bash
# dbxq.sh WAREHOUSE_ID "SQL": run one statement through the Statement Execution API on the Premium workspace, polling to completion
set -euo pipefail
D=/mnt/flowbuild/agents/capy-jacob/tpcds-rerun
body=$(python3 -c 'import json,sys,os;d={"warehouse_id":sys.argv[1],"statement":sys.argv[2],"wait_timeout":"50s","on_wait_timeout":"CONTINUE"};s=os.environ.get("DBXQ_SCHEMA");d.update({"catalog":s.split(".")[0],"schema":s.split(".")[1]} if s else {});print(json.dumps(d))' "$1" "$2")
out=$($D/dbxp.sh POST /api/2.0/sql/statements "$body")
id=$(echo "$out" | python3 -c 'import sys,json;print(json.load(sys.stdin).get("statement_id",""))')
st=$(echo "$out" | python3 -c 'import sys,json;print(json.load(sys.stdin).get("status",{}).get("state",""))')
while [ "$st" = PENDING ] || [ "$st" = RUNNING ]; do sleep 10; out=$($D/dbxp.sh GET /api/2.0/sql/statements/$id); st=$(echo "$out" | python3 -c 'import sys,json;print(json.load(sys.stdin).get("status",{}).get("state",""))'); done
echo "$out" | python3 -c 'import sys,json;d=json.load(sys.stdin);s=d.get("status",{});print(s.get("state"), (s.get("error") or {}).get("message","")[:400] or d.get("message",""), json.dumps(d.get("result",{}).get("data_array"))[:2000])'
[ "$st" = SUCCEEDED ]
