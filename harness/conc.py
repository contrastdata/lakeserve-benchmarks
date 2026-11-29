"""Concurrency/BI throughput for EMBB-113: N users each run a dashboard mix back to back for a fixed time.

  python conc.py ENGINE --sf 100 --users 1,16,32,64 --seconds 300 --warmup 60 --config NAME --out runs/conc-x.jsonl

Each user draws statements at random (fixed RNG seed per user) from a BI-style subset of TPC-DS across the five
dsqgen parameter sets, so the text repeats across users and levels, as a dashboard would. Complete-result reuse is
off (as in the ladder); data caches and join-build reuse stay on. Every answer is digested so it can be checked
against the single-stream ladder. A sampler scrapes memory and admission metrics from every node every 2 s.
"""

import argparse
import json
import os
import pathlib
import random
import threading
import time

import tpcds_bench as tb

HERE = pathlib.Path(__file__).resolve().parent
MIX = "q03 q07 q19 q27 q34 q42 q43 q46 q52 q53 q55 q59 q63 q68 q73 q79 q89 q96 q98 q13 q48".split()
SEEDS = "qual 11 23 37 59".split()
LS_METRICS = ("lakeserve_memory_allocated_bytes", "lakeserve_memory_allocated_peak_bytes", "lakeserve_query_memory_held_bytes",
              "lakeserve_query_memory_reserved_bytes", "lakeserve_memory_reclaims_total", "lakeserve_memory_cancelled_queries_total",
              "lakeserve_admission_running", "lakeserve_admission_queued", "lakeserve_admission_waited_total",
              "lakeserve_admission_wait_seconds_total", "lakeserve_admission_refused_total")


def sampler(a, stop, out, lock, level):
    import httpx

    c = httpx.Client(timeout=3)
    nodes = (HERE / "nodes.txt").read_text().split() if a.engine == "lakeserve" else []
    cur = a.duck_root.cursor() if a.engine == "duckdb" else None
    while not stop.wait(2):
        rec = {"kind": "sample", "level": level, "ts": time.time(), "nodes": {}}
        if a.engine == "lakeserve":
            for h in nodes:
                try:
                    vals = {}
                    for line in c.get(f"http://{h}:9464/metrics").text.splitlines():
                        if line.startswith(LS_METRICS):
                            k, v = line.rsplit(" ", 1)
                            vals[k] = vals.get(k, 0) + float(v)
                    rec["nodes"][h] = vals
                except Exception as e:  # noqa: BLE001
                    rec["nodes"][h] = {"error": str(e)[:80]}
        elif a.engine == "duckdb":
            try:
                vals = {"duckdb_memory_bytes": float(cur.execute(
                    "SELECT sum(memory_usage_bytes) FROM duckdb_memory()").fetchone()[0] or 0)}
                for line in open("/proc/self/status"):
                    if line.startswith(("VmRSS", "VmHWM")):
                        k, v = line.split(":")
                        vals[k] = float(v.split()[0]) * 1024
                for line in open("/proc/meminfo"):
                    if line.startswith("MemAvailable"):
                        vals["MemAvailable"] = float(line.split()[1]) * 1024
                rec["nodes"]["duckdb"] = vals
            except Exception as e:  # noqa: BLE001
                rec["nodes"]["duckdb"] = {"error": str(e)[:80]}
        else:
            try:
                q = ("SELECT metric, value FROM system.metrics WHERE metric IN ('MemoryTracking','Query') UNION ALL "
                     "SELECT metric, value FROM system.asynchronous_metrics WHERE metric IN ('OSMemoryAvailable','MemoryResident')")
                r = c.post(os.environ["CLICKHOUSE_URL"], params={"default_format": "JSONCompact"}, content=q.encode()).json()
                rec["nodes"]["ch"] = {m: float(v) for m, v in r["data"]}
            except Exception as e:  # noqa: BLE001
                rec["nodes"]["ch"] = {"error": str(e)[:80]}
        with lock:
            out.write(json.dumps(rec) + "\n")
            out.flush()


def user(a, uid, level, t_measure, t_end, out, lock, stmts):
    rng = random.Random(1000 * level + uid)
    try:
        if a.engine == "duckdb":
            eng = tb.DuckDB(a, con=a.duck_root)
        else:
            eng = {"lakeserve": tb.Lakeserve, "clickhouse": tb.ClickHouse}[a.engine](a)
    except Exception as e:  # noqa: BLE001
        with lock:
            out.write(json.dumps({"kind": "connect_error", "level": level, "user": uid, "error": str(e)[:300]}) + "\n")
        return
    while time.time() < t_end:
        seed, q = rng.choice(stmts)
        rec = {"kind": "query", "config": a.config, "level": level, "user": uid, "seed": seed, "q": q, "ts": time.time()}
        rec["measured"] = rec["ts"] >= t_measure
        t0 = time.perf_counter()
        try:
            rows = eng.sql((HERE / "queries" / a.engine / seed / f"{q}.sql").read_text())
            rec["s"] = round(time.perf_counter() - t0, 4)
            rec["rows"] = len(rows)
            rec["digest"] = tb.digest(rows)[0]
        except Exception as e:  # noqa: BLE001
            rec["s"] = round(time.perf_counter() - t0, 4)
            rec["error"] = str(e)[:300]
        with lock:
            out.write(json.dumps(rec) + "\n")
            out.flush()


def main():
    p = argparse.ArgumentParser()
    p.add_argument("engine", choices=["lakeserve", "clickhouse", "duckdb"])
    p.add_argument("--sf", type=int, required=True)
    p.add_argument("--users", default="1,16,32,64")
    p.add_argument("--seconds", type=int, default=300)
    p.add_argument("--warmup", type=int, default=60)
    p.add_argument("--timeout", type=int, default=900)
    p.add_argument("--config", default="")
    p.add_argument("--out", required=True)
    a = p.parse_args()
    if a.engine == "duckdb":
        a.duck_root = tb.DuckDB(a).con
    stmts = [(s, q) for s in SEEDS for q in MIX if (HERE / "queries" / a.engine / s / f"{q}.sql").exists()]
    out = open(a.out, "a")
    lock = threading.Lock()
    for level in [int(x) for x in a.users.split(",")]:
        start = time.time()
        t_measure, t_end = start + a.warmup, start + a.warmup + a.seconds
        with lock:
            out.write(json.dumps({"kind": "level", "config": a.config, "level": level, "start": start,
                                  "measure": t_measure, "end": t_end, "statements": len(stmts)}) + "\n")
        stop = threading.Event()
        smp = threading.Thread(target=sampler, args=(a, stop, out, lock, level), daemon=True)
        smp.start()
        ts = [threading.Thread(target=user, args=(a, u, level, t_measure, t_end, out, lock, stmts)) for u in range(level)]
        for t in ts:
            t.start()
        for t in ts:
            t.join()
        stop.set()
        smp.join()
        print(f"{a.engine} sf{a.sf} {a.config} users={level} done in {time.time() - start:.0f}s", flush=True)
        time.sleep(10)


if __name__ == "__main__":
    main()
