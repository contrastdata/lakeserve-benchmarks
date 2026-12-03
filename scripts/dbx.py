"""dbx.py: Databricks for the TPC-H / ClickBench / TPC-DS runs, as a service principal (DATABRICKS_HOST,
DATABRICKS_CLIENT_ID, DATABRICKS_CLIENT_SECRET in scripts/config.env).

  python dbx.py load SUITE:SF...          Parquet in s3://$EXPORT_BUCKET/parquet (scripts/data/export-parquet.py) ->
                                          managed Delta tables in catalog tpcds_bench: plain CTAS, statistics for all
                                          columns, predictive optimization off
  python dbx.py restart WAREHOUSE         stops and starts a warehouse (cold: fresh compute, empty caches)
  python dbx.py server RUN.jsonl WAREHOUSE  replaces each record's client time `s` with Databricks' total_time_ms
                                          from query history (client time kept as client_s), in place
"""
import json
import os
import sys
import time

import httpx

SRC = f"s3://{os.environ.get('EXPORT_BUCKET', '')}/parquet"
TPCH = "lineitem orders customer partsupp supplier nation region part".split()
TPCDS = """call_center catalog_page catalog_returns catalog_sales customer customer_address customer_demographics
date_dim household_demographics income_band inventory item promotion reason ship_mode store store_returns store_sales
time_dim warehouse web_page web_returns web_sales web_site""".split()


def secret():
    return {"host": os.environ["DATABRICKS_HOST"], "client_id": os.environ["DATABRICKS_CLIENT_ID"],
            "client_secret": os.environ["DATABRICKS_CLIENT_SECRET"]}


def api():
    s = secret()
    tok = httpx.post(f"{s['host']}/oidc/v1/token", auth=(s["client_id"], s["client_secret"]),
                     data={"grant_type": "client_credentials", "scope": "all-apis"}).json()["access_token"]
    return s, httpx.Client(base_url=s["host"], headers={"Authorization": f"Bearer {tok}"}, timeout=120)


def schema(suite, sf):
    if suite == "tpch":
        return f"tpch_sf{sf}"
    if suite == "clickbench":
        return "clickbench"
    return f"sf{sf}"


def sql(warehouse, statement, tries=4):
    """One statement, retried: Unity Catalog's metastore sometimes reports a lock deadlock under load."""
    for i in range(tries):
        try:
            return _sql(warehouse, statement)
        except Exception as e:  # noqa: BLE001
            if i == tries - 1 or "Deadlock" not in str(e) and "RequestError" not in type(e).__name__:
                raise
            time.sleep(10 * (i + 1))


def _sql(warehouse, statement):
    from databricks import sql as dbsql
    from databricks.sdk.core import Config, oauth_service_principal

    s = secret()
    host = s["host"].removeprefix("https://")
    cfg = Config(host=s["host"], client_id=s["client_id"], client_secret=s["client_secret"])
    with dbsql.connect(server_hostname=host, http_path=f"/sql/1.0/warehouses/{warehouse}",
                       credentials_provider=lambda: oauth_service_principal(cfg)) as con, con.cursor() as cur:
        cur.execute(statement)
        try:
            return cur.fetchall()
        except Exception:  # noqa: BLE001
            return []


def load(jobs, warehouse):
    sql(warehouse, "ALTER CATALOG tpcds_bench DISABLE PREDICTIVE OPTIMIZATION")
    for job in jobs:
        suite, sf = job.split(":")
        name = "clickbench" if suite == "clickbench" else f"{suite}-sf{sf}"
        tables = ["hits"] if suite == "clickbench" else TPCH if suite == "tpch" else TPCDS
        db = f"tpcds_bench.{schema(suite, sf)}"
        sql(warehouse, f"CREATE SCHEMA IF NOT EXISTS {db}")
        for t in tables:
            t0 = time.time()
            sql(warehouse, f"CREATE OR REPLACE TABLE {db}.{t} AS SELECT * FROM parquet.`{SRC}/{name}/{t}/`")
            sql(warehouse, f"ANALYZE TABLE {db}.{t} COMPUTE STATISTICS FOR ALL COLUMNS")
            n = sql(warehouse, f"SELECT count(*) FROM {db}.{t}")[0][0]
            print(f"{db}.{t} {n} rows {time.time() - t0:.0f}s", flush=True)


def restart(warehouse):
    _, c = api()
    c.post(f"/api/2.0/sql/warehouses/{warehouse}/stop").raise_for_status()
    for _ in range(120):
        if c.get(f"/api/2.0/sql/warehouses/{warehouse}").json()["state"] == "STOPPED":
            break
        time.sleep(5)
    c.post(f"/api/2.0/sql/warehouses/{warehouse}/start").raise_for_status()
    for _ in range(120):
        if c.get(f"/api/2.0/sql/warehouses/{warehouse}").json()["state"] == "RUNNING":
            return
        time.sleep(5)
    raise SystemExit("warehouse did not start")


def server(path, warehouse):
    recs = [json.loads(line) for line in open(path)]
    ids = {r["query_id"] for r in recs if r.get("query_id")}
    t0 = int(min(r["ts"] for r in recs) * 1000) - 60000
    t1 = int(max(r["ts"] for r in recs) * 1000) + 3600000
    _, c = api()
    found, tok = {}, None
    for _ in range(30):
        while True:
            body = {"max_results": 1000, "include_metrics": True}
            if tok:
                body["page_token"] = tok
            else:
                body["filter_by"] = {"warehouse_ids": [warehouse], "query_start_time_range": {"start_time_ms": t0, "end_time_ms": t1}}
            r = c.request("GET", "/api/2.0/sql/history/queries", json=body).json()
            for q in r.get("res", []):
                if q.get("query_id") in ids and q.get("metrics", {}).get("total_time_ms") is not None:
                    found[q["query_id"]] = q["metrics"]["total_time_ms"] / 1000
            tok = r.get("next_page_token")
            if not tok or not r.get("has_next_page", True):
                tok = None
                break
        if ids <= set(found):
            break
        time.sleep(20)  # query history fills in with a delay
    with open(path, "w") as f:
        for r in recs:
            if r.get("query_id") in found and "error" not in r:
                r["client_s"], r["s"] = r["s"], round(found[r["query_id"]], 4)
            f.write(json.dumps(r) + "\n")
    print(f"server time for {len(found)} of {len(ids)} statements")


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "load":
        load(sys.argv[2:], os.environ["DATABRICKS_WAREHOUSE"])
    elif cmd == "restart":
        restart(sys.argv[2])
    elif cmd == "server":
        server(sys.argv[2], sys.argv[3])
