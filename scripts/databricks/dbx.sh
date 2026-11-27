#!/bin/bash
# dbx.sh METHOD PATH [JSON]: Databricks REST call with an OAuth M2M token (cached 50 min)
set -euo pipefail
source $HOME/.config/embrasure/load-env.sh >/dev/null 2>&1
H=$DATABRICKS_SERVER_HOSTNAME; T=/mnt/flowbuild/agents/capy-jacob/tpcds-rerun/.dbx-token
if [ ! -s $T ] || [ $(( $(date +%s) - $(stat -c %Y $T) )) -gt 3000 ]; then
  umask 077; curl -fsS -u "$db_client_id:$db_secret" -d 'grant_type=client_credentials&scope=all-apis' https://$H/oidc/v1/token | python3 -c 'import json,sys;print(json.load(sys.stdin)["access_token"])' > $T
fi
curl -sS -X "$1" -H "Authorization: Bearer $(cat $T)" -H 'Content-Type: application/json' "https://$H$2" ${3:+-d "$3"}
