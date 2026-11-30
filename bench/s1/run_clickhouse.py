"""S1 on ClickHouse reading the same Iceberg tables through the Glue catalog, by SunnyData's
procedure (see run_lakeserve.py). Requests are S3 calls counted in system.events.

Usage: python run_clickhouse.py OUT.csv DATABASE...
Environment: RESTART (command that restarts ClickHouse with an empty filesystem cache),
URL (http://localhost:8123), WARM_RUNS (5).
"""

import csv
import os
import pathlib
import subprocess
import sys
import time
import urllib.parse
import urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from workloads import S1  # noqa: E402

S3_EVENTS = "('S3GetObject', 'S3HeadObject', 'S3ListObjects')"


def query(url: str, sql: str) -> str:
    request = urllib.request.Request(url, data=sql.encode())
    return urllib.request.urlopen(request, timeout=3600).read().decode()


def s3_requests(url: str) -> int:
    out = query(url, f"SELECT sum(value) FROM system.events WHERE event IN {S3_EVENTS}")
    return int(out.strip() or 0)


def wait_ready(url: str) -> None:
    for _ in range(300):
        try:
            query(url, "SELECT 1")
            return
        except Exception:
            time.sleep(0.2)
    raise RuntimeError("ClickHouse did not start")


def main() -> None:
    out, databases = sys.argv[1], sys.argv[2:]
    restart = os.environ.get(
        "RESTART",
        "sudo systemctl stop clickhouse-server && sudo rm -rf /mnt/nvme/clickhouse-cache/* "
        "&& sudo systemctl start clickhouse-server",
    )
    url = os.environ.get("URL", "http://localhost:8123/")
    warm_runs = int(os.environ.get("WARM_RUNS", "5"))
    new_file = not os.path.exists(out)
    with open(out, "a", newline="") as f:
        writer = csv.writer(f)
        if new_file:
            writer.writerow(["engine", "database", "query", "run", "ms", "requests", "result"])
        for db in databases:
            tables = {"t": f"{db}.transactions", "c": f"{db}.customers"}
            for name, sql in S1.items():
                sql = sql.format(**tables)
                subprocess.run(restart, shell=True, check=True, capture_output=True)
                wait_ready(url)
                query(url, f"EXPLAIN {sql}")
                for run in ["first"] + [f"warm{i}" for i in range(1, warm_runs + 1)]:
                    before = s3_requests(url)
                    start = time.perf_counter()
                    result = query(url, sql)
                    ms = (time.perf_counter() - start) * 1000
                    reqs = s3_requests(url) - before
                    lines = result.strip().splitlines()
                    shown = lines[0] if len(lines) == 1 else f"{len(lines)} rows"
                    writer.writerow(["clickhouse", db, name, run, f"{ms:.1f}", reqs, shown])
                    f.flush()
                    print(f"{db} {name} {run}: {ms:.1f} ms, {reqs} requests -> {shown}")


if __name__ == "__main__":
    main()
