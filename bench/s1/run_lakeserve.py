"""S1: SunnyData's transaction benchmark on Lakeserve, by SunnyData's procedure.

For each table and query: restart the server with empty caches (memory and NVMe), warm it with
EXPLAIN (metadata only), run the query once (the number SunnyData reports), then run it
WARM_RUNS more times. Each run records wall time at the client and the object-store requests the
server made. Results are appended to a CSV.

Usage: python run_lakeserve.py OUT.csv DATABASE... (e.g. lakeserve_s1_1b_date)
Environment: RESTART (command that restarts the server with empty caches),
REMOTE (sc://localhost:15002), METRICS (http://localhost:9464/metrics; several, comma-separated,
are summed), WARM_RUNS (5).
"""

import csv
import os
import pathlib
import subprocess
import sys
import time
import urllib.request

from pyspark.sql import SparkSession

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from workloads import S1  # noqa: E402


def requests(metrics_urls: str) -> int:
    """Object store requests so far, summed over the comma-separated metrics endpoints (the
    coordinator and, in a cluster, its workers)."""
    total = 0
    for url in metrics_urls.split(","):
        text = urllib.request.urlopen(url, timeout=5).read().decode()
        total += sum(
            int(line.split()[-1])
            for line in text.splitlines()
            if line.startswith("lakeserve_object_store_") and "_requests_total " in line
        )
    return total


def timed(spark, sql, metrics_url):
    before = requests(metrics_url)
    start = time.perf_counter()
    rows = spark.sql(sql).collect()
    elapsed = time.perf_counter() - start
    return elapsed * 1000, requests(metrics_url) - before, rows


def main() -> None:
    out, databases = sys.argv[1], sys.argv[2:]
    restart = os.environ.get("RESTART", "~/run-lakeserve.sh --cold")
    remote = os.environ.get("REMOTE", "sc://localhost:15002")
    metrics_url = os.environ.get("METRICS", "http://localhost:9464/metrics")
    warm_runs = int(os.environ.get("WARM_RUNS", "5"))
    new_file = not os.path.exists(out)
    with open(out, "a", newline="") as f:
        writer = csv.writer(f)
        if new_file:
            writer.writerow(["engine", "database", "query", "run", "ms", "requests", "result"])
        for db in databases:
            for name, sql in S1.items():
                sql = sql.format(t=f"{db}.transactions", c=f"{db}.customers")
                subprocess.run(restart, shell=True, check=True, capture_output=True)
                spark = SparkSession.builder.remote(remote).getOrCreate()
                spark.conf.set("lakeserve.reuse.enabled", "false")
                spark.sql(f"EXPLAIN {sql}").collect()
                for run in ["first"] + [f"warm{i}" for i in range(1, warm_runs + 1)]:
                    ms, reqs, rows = timed(spark, sql, metrics_url)
                    result = rows[0] if len(rows) == 1 else f"{len(rows)} rows"
                    writer.writerow(["lakeserve", db, name, run, f"{ms:.1f}", reqs, result])
                    f.flush()
                    print(f"{db} {name} {run}: {ms:.1f} ms, {reqs} requests -> {result}")
                spark.stop()


if __name__ == "__main__":
    main()
