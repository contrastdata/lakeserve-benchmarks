"""S1 on DuckDB or DataFusion over local copies of the Iceberg tables' Parquet files, by SunnyData's
procedure (see run_lakeserve.py): before each query the page cache is dropped and a new
connection (DuckDB) or process (datafusion-cli) starts, then the query runs once after an EXPLAIN
and WARM_RUNS more times. DataFusion's times are its CLI's, which leave out its start.

Usage: python run_local.py duckdb|datafusion OUT.csv DATABASE...
Environment: FILES (/mnt/nvme/s1: FILES/DATABASE/TABLE/*.parquet), WARM_RUNS (5),
DATAFUSION_CLI (datafusion-cli).
"""

import csv
import os
import pathlib
import re
import subprocess
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from workloads import S1  # noqa: E402


def drop_page_cache() -> None:
    subprocess.run("sync && echo 3 | sudo tee /proc/sys/vm/drop_caches", shell=True, check=True,
                   capture_output=True)


def duckdb_runs(root: str, db: str, sql: str, runs: int):
    import duckdb

    connection = duckdb.connect()
    for table in ("transactions", "customers"):
        connection.execute(
            f"CREATE VIEW {table} AS SELECT * FROM read_parquet('{root}/{db}/{table}/*.parquet')"
        )
    connection.execute(f"EXPLAIN {sql}").fetchall()
    for _ in range(runs):
        start = time.perf_counter()
        rows = connection.execute(sql).fetchall()
        yield (time.perf_counter() - start) * 1000, rows


def datafusion_runs(root: str, db: str, sql: str, runs: int):
    setup = [
        f"CREATE EXTERNAL TABLE {table} STORED AS PARQUET LOCATION '{root}/{db}/{table}/'"
        for table in ("transactions", "customers")
    ]
    args = [os.environ.get("DATAFUSION_CLI", "datafusion-cli"), "--maxrows", "1"]
    for command in setup + [f"EXPLAIN {sql}"] + [sql] * runs:
        args += ["-c", command]
    out = subprocess.run(args, capture_output=True, text=True, timeout=3600)
    elapsed = [float(x) for x in re.findall(r"Elapsed ([0-9.]+) seconds", out.stdout)]
    fetched = re.findall(r"([0-9]+) rows? (?:fetched|in set)", out.stdout)
    timed = elapsed[len(setup) + 1:]
    if len(timed) < runs:
        raise RuntimeError((out.stderr.strip() or out.stdout.strip())[-300:])
    for seconds in timed:
        yield seconds * 1000, [None] * int(fetched[-1]) if fetched else []


def main() -> None:
    engine, out, databases = sys.argv[1], sys.argv[2], sys.argv[3:]
    root = os.environ.get("FILES", "/mnt/nvme/s1")
    warm_runs = int(os.environ.get("WARM_RUNS", "5"))
    runs_of = {"duckdb": duckdb_runs, "datafusion": datafusion_runs}[engine]
    new_file = not os.path.exists(out)
    with open(out, "a", newline="") as f:
        writer = csv.writer(f)
        if new_file:
            writer.writerow(["engine", "database", "query", "run", "ms", "requests", "result"])
        for db in databases:
            for name, sql in S1.items():
                sql = sql.format(t="transactions", c="customers")
                drop_page_cache()
                names = ["first"] + [f"warm{i}" for i in range(1, warm_runs + 1)]
                for run, (ms, rows) in zip(names, runs_of(root, db, sql, len(names))):
                    shown = str(rows[0][0]) if len(rows) == 1 and rows[0] is not None else f"{len(rows)} rows"
                    writer.writerow([engine, db, name, run, f"{ms:.1f}", "", shown])
                    f.flush()
                    print(f"{db} {name} {run}: {ms:.1f} ms -> {shown}", flush=True)


if __name__ == "__main__":
    main()
