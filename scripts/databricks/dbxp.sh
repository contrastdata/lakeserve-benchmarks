#!/bin/bash
# dbxp.sh METHOD PATH [JSON]: REST call to the Premium workspace (7474658859887413) with an OAuth M2M token (all-apis, cached 50 min)
set -euo pipefail
D=${WORK:-$HOME/tpcds}
H=${DATABRICKS_SERVER_HOSTNAME:?set DATABRICKS_SERVER_HOSTNAME}; T=$D/.dbxp-token
if [ ! -s $T ] || [ $(( $(date +%s) - $(stat -c %Y $T) )) -gt 3000 ]; then
  umask 077; curl -fsS -u "${DATABRICKS_CLIENT_ID:?set DATABRICKS_CLIENT_ID}:$(cat $D/.dbxp-secret)" -d "grant_type=client_credentials&scope=all-apis" https://$H/oidc/v1/token | python3 -c 'import json,sys;print(json.load(sys.stdin)["access_token"])' > $T
fi
curl -sS -X "$1" -H "Authorization: Bearer $(cat $T)" -H 'Content-Type: application/json' "https://$H$2" ${3:+-d "$3"}
