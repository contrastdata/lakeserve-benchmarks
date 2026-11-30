"""S1 on Snowflake-managed Iceberg tables, by SunnyData's procedure.

For each table and query: suspend and resume the warehouse (which drops its local cache), run
EXPLAIN, run the query once, then WARM_RUNS more times. The result cache is off. Client wall time
and Snowflake's own elapsed time (from query history) are recorded.

Usage: python run_s1.py OUT.csv WAREHOUSE SIZE TABLE_PREFIX...   (e.g. S1_1B_DATE)
The private key comes from Secrets Manager (lakeserve/snowflake-bench-private-key) unless
SNOWFLAKE_KEY_FILE points to a PEM file. SF_ACCOUNT, SF_SCHEMA and SF_KEEP_RUNNING as for
run_queries.py:
with SF_KEEP_RUNNING=1 a query's first run is not after a resume.
"""

import csv
import os
import pathlib
import sys
import time

import snowflake.connector

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from workloads import S1  # noqa: E402

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from run_queries import SCHEMA, private_key, resize, resume, suspend  # noqa: E402

def main() -> None:
    out, warehouse, size, prefixes = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4:]
    warm_runs = int(os.environ.get("WARM_RUNS", "5"))
    conn = snowflake.connector.connect(
        account=os.environ["SF_ACCOUNT"], user="BENCH_SVC",
        private_key=private_key(), role="BENCH_ROLE", database="BENCH_DB", schema=SCHEMA,
        warehouse=warehouse, login_timeout=60,
    )
    cur = conn.cursor()
    cur.execute("ALTER SESSION SET USE_CACHED_RESULT = FALSE")
    resize(cur, warehouse, size)
    new_file = not os.path.exists(out)
    with open(out, "a", newline="") as f:
        writer = csv.writer(f)
        if new_file:
            writer.writerow(["engine", "warehouse", "size", "table", "query", "run", "ms", "server_ms", "result"])
        try:
            for prefix in prefixes:
                size_label = prefix.split("_")[1]
                tables = {"t": f"{prefix}_TRANSACTIONS", "c": f"S1_{size_label}_CUSTOMERS"}
                for name, sql in S1.items():
                    sql = sql.format(**tables)
                    suspend(cur, warehouse)
                    resume(cur, warehouse)
                    cur.execute(f"EXPLAIN {sql}")
                    for run in ["first"] + [f"warm{i}" for i in range(1, warm_runs + 1)]:
                        start = time.perf_counter()
                        cur.execute(sql)
                        rows = cur.fetchall()
                        ms = (time.perf_counter() - start) * 1000
                        qid = cur.sfqid
                        result = rows[0] if len(rows) == 1 else f"{len(rows)} rows"
                        writer.writerow(["snowflake", warehouse, size, prefix, name, run, f"{ms:.1f}", qid, result])
                        f.flush()
                        print(f"{prefix} {name} {run}: {ms:.1f} ms -> {result}", flush=True)
        finally:
            suspend(cur, warehouse)
    # Replace query ids with Snowflake's own elapsed times. Query history lags by a few seconds,
    # so wait until every query of this session is listed.
    rows = list(csv.reader(open(out)))
    ids = {r[7] for r in rows[1:] if r[7] and not r[7].isdigit()}
    elapsed = {}
    for _ in range(30):
        cur.execute(
            "SELECT QUERY_ID, TOTAL_ELAPSED_TIME FROM TABLE("
            "INFORMATION_SCHEMA.QUERY_HISTORY_BY_SESSION(RESULT_LIMIT => 10000))"
        )
        elapsed = {q: t for q, t in cur.fetchall() if q in ids}
        if len(elapsed) == len(ids):
            break
        time.sleep(10)
    for r in rows[1:]:
        if r[7] in elapsed:
            r[7] = str(elapsed[r[7]])
    csv.writer(open(out, "w", newline="")).writerows(rows)
    conn.close()


if __name__ == "__main__":
    main()
