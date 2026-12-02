"""dbx_hist.py WAREHOUSE_ID START_EPOCH END_EPOCH OUT: dump query history with metrics for one warehouse window (Premium workspace)."""
import json, subprocess, sys
wh, t0, t1, out = sys.argv[1], int(float(sys.argv[2]) * 1000), int(float(sys.argv[3]) * 1000), sys.argv[4]
D = os.environ.get("WORK", os.path.expanduser("~/tpcds"))
tok, n = None, 0
with open(out, "w") as f:
    while True:
        body = {"max_results": 1000, "include_metrics": True}
        if tok:
            body["page_token"] = tok
        else:
            body["filter_by"] = {"warehouse_ids": [wh], "query_start_time_range": {"start_time_ms": t0, "end_time_ms": t1}}
        r = json.loads(subprocess.check_output([f"{D}/dbxp.sh", "GET", "/api/2.0/sql/history/queries", json.dumps(body)]))
        for q in r.get("res", []):
            f.write(json.dumps(q) + "\n"); n += 1
        tok = r.get("next_page_token")
        if not tok or not r.get("has_next_page", True):
            break
print(n, "queries")
