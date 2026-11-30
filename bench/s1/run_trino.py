"""S1 on a Trino cluster reading the same Iceberg tables through the Glue catalog, by SunnyData's
procedure (see run_lakeserve.py): before each query the cluster restarts with an empty file
system cache, then the query runs once after an EXPLAIN and WARM_RUNS more times.

Usage: python run_trino.py OUT.csv DATABASE...
Environment: RESTART (~/trino-cluster.sh restart --cold), TRINO_HOST (localhost), WARM_RUNS (5).
"""

import csv
import os
import pathlib
import subprocess
import sys
import time

import trino

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from workloads import S1  # noqa: E402


def main() -> None:
    out, databases = sys.argv[1], sys.argv[2:]
    restart = os.environ.get("RESTART", "~/trino-cluster.sh restart --cold")
    host = os.environ.get("TRINO_HOST", "localhost")
    warm_runs = int(os.environ.get("WARM_RUNS", "5"))
    new_file = not os.path.exists(out)
    with open(out, "a", newline="") as f:
        writer = csv.writer(f)
        if new_file:
            writer.writerow(["engine", "database", "query", "run", "ms", "requests", "result"])
        for db in databases:
            tables = {"t": f"iceberg.{db}.transactions", "c": f"iceberg.{db}.customers"}
            for name, sql in S1.items():
                # Trino compares dates only with dates.
                sql = sql.format(**tables).replace("BETWEEN '", "BETWEEN DATE '").replace(
                    "AND '", "AND DATE '"
                )
                subprocess.run(restart, shell=True, check=True, capture_output=True)
                cursor = trino.dbapi.connect(host=host, port=8080, user="bench").cursor()
                cursor.execute(f"EXPLAIN {sql}")
                cursor.fetchall()
                for run in ["first"] + [f"warm{i}" for i in range(1, warm_runs + 1)]:
                    start = time.perf_counter()
                    cursor.execute(sql)
                    rows = cursor.fetchall()
                    ms = (time.perf_counter() - start) * 1000
                    shown = str(rows[0][0]) if len(rows) == 1 else f"{len(rows)} rows"
                    writer.writerow(["trino", db, name, run, f"{ms:.1f}", "", shown])
                    f.flush()
                    print(f"{db} {name} {run}: {ms:.1f} ms -> {shown}")


if __name__ == "__main__":
    main()
