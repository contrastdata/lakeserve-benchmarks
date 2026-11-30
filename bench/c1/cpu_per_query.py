"""Measures the server's CPU time per query: runs QUERIES queries from CLIENTS concurrent
sessions after a warm-up, and divides the total server-side CPU time by the number of completed queries.

Usage: python cpu_per_query.py PID[,PID...] SQL_FILE [QUERIES] [CLIENTS] [WARMUP_ROUNDS]
For a cluster on one host, pass the coordinator and worker PIDs. Each warm-up round runs
the first five statements on every client before CPU sampling begins.
"""

from concurrent.futures import ThreadPoolExecutor
import os
import sys
import threading
import time

from pyspark.sql import SparkSession

TICKS = os.sysconf("SC_CLK_TCK")


def cpu_seconds(pid: int) -> float:
    fields = open(f"/proc/{pid}/stat").read().rsplit(")", 1)[1].split()
    return (int(fields[11]) + int(fields[12])) / TICKS  # utime + stime


def main() -> None:
    pids = [int(value) for value in sys.argv[1].split(",")]
    if any(pid <= 0 for pid in pids) or len(set(pids)) != len(pids):
        raise ValueError("expected distinct positive server PIDs")
    sql_file = sys.argv[2]
    total = int(sys.argv[3]) if len(sys.argv) > 3 else 400
    clients = int(sys.argv[4]) if len(sys.argv) > 4 else 16
    warmup_rounds = int(sys.argv[5]) if len(sys.argv) > 5 else 1
    if total <= 0 or clients <= 0 or warmup_rounds < 0:
        raise ValueError("queries and clients must be positive and warm-up rounds nonnegative")
    queries = [line.strip() for line in open(sql_file) if line.strip()]
    sessions = [SparkSession.builder.remote("sc://localhost:15002").create() for _ in range(clients)]
    for session in sessions:
        session.conf.set("lakeserve.reuse.enabled", "false")
    for _ in range(warmup_rounds):
        for s in sessions:
            for q in queries[:5]:
                s.sql(q).collect()
    counter = iter(range(total))
    lock = threading.Lock()

    def work(s):
        while True:
            with lock:
                i = next(counter, None)
            if i is None:
                return
            s.sql(queries[i % len(queries)]).collect()

    before = [cpu_seconds(pid) for pid in pids]
    t0 = time.perf_counter()
    with ThreadPoolExecutor(max_workers=clients) as pool:
        list(pool.map(work, sessions))
    t1 = time.perf_counter()
    elapsed = [cpu_seconds(pid) - start for pid, start in zip(pids, before)]
    cpu = sum(elapsed)
    print(f"{total} queries in {t1 - t0:.2f} s ({total / (t1 - t0):.0f} QPS); "
          f"server CPU {cpu:.2f} s = {cpu / total * 1000:.2f} ms per query")
    if len(pids) > 1:
        for pid, seconds in zip(pids, elapsed):
            print(f"PID {pid}: {seconds / total * 1000:.2f} ms per query")


if __name__ == "__main__":
    main()
