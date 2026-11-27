"""N builds of Lakeserve, the same TPC-DS statements, in the same window.

Each statement runs on every server in turn, in each of PASSES timed passes after one untimed
warming pass; the order of the servers rotates by pass. Records wall time and server CPU for each
run, and a hash of each result (rows sorted, floats rounded to 9 significant digits) so answers
can be compared across builds.

Usage: python abn.py MODE DATABASE QUERIES_DIR OUT_PREFIX
Environment: SERVERS ("main7=sc://localhost:15301 fix17=..."), PASSES (3), QUERIES, BENCH, W
"""

import csv
import decimal
import hashlib
import json
import os
import pathlib
import statistics
import sys
import time

from pyspark.sql import SparkSession

sys.path.insert(0, os.environ["BENCH"])
from workloads import tpcds  # noqa: E402

MODE, DB, QDIR, OUT = sys.argv[1:5]
PASSES = int(os.environ.get("PASSES", "3"))
SERVERS = dict(item.split("=", 1) for item in os.environ["SERVERS"].split())
NAMES = list(SERVERS)
W = pathlib.Path(os.environ["W"])
TICK = os.sysconf("SC_CLK_TCK")


def cpu(name):
    total = 0
    for pid in (W / "pids" / f"{name}-{MODE}").read_text().strip().split(","):
        fields = pathlib.Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()
        total += int(fields[11]) + int(fields[12])
    return total / TICK


def norm(v):
    if isinstance(v, float):
        return f"{v:.9g}"
    if isinstance(v, decimal.Decimal):
        return f"{float(v):.9g}"
    return repr(v)


def digest(rows):
    lines = sorted("|".join(norm(v) for v in row) for row in rows)
    return hashlib.sha1("\n".join(lines).encode()).hexdigest()[:16]


def main():
    sessions = {n: SparkSession.builder.remote(r).create() for n, r in SERVERS.items()}
    for s in sessions.values():
        s.conf.set("lakeserve.reuse.enabled", "false")
        s.sql(f"USE {DB}").collect()
    print({n: s.conf.get("lakeserve.reuse.enabled") for n, s in sessions.items()}, flush=True)
    numbers = [int(n) for n in os.environ.get("QUERIES", " ".join(map(str, range(1, 100)))).split()]
    todo = [q for n in numbers for q in tpcds(QDIR, n)]
    raw = open(f"{OUT}.csv", "w", newline="")
    out = csv.writer(raw)
    out.writerow(["mode", "pass", "query", "build", "seconds", "cpu", "rows", "hash", "error"])
    times = {n: {q: [] for q, _ in todo} for n in NAMES}
    cpus = {n: {q: [] for q, _ in todo} for n in NAMES}
    hashes = {n: {} for n in NAMES}
    rowcounts = {n: {} for n in NAMES}
    errors = {}
    for p in range(PASSES + 1):
        order = NAMES[p % len(NAMES):] + NAMES[:p % len(NAMES)]
        for q, sql in todo:
            for n in order:
                used = cpu(n)
                start = time.perf_counter()
                try:
                    rows = sessions[n].sql(sql).collect()
                except Exception as e:  # noqa: BLE001 - a failure is a result here
                    msg = (str(e).strip().splitlines() or [type(e).__name__])[0][:300]
                    errors[f"{n} q{q}"] = msg
                    out.writerow([MODE, p, q, n, "", "", "", "", msg])
                    continue
                seconds = time.perf_counter() - start
                spent = cpu(n) - used
                h = digest(rows)
                hashes[n].setdefault(q, set()).add(h)
                rowcounts[n][q] = len(rows)
                out.writerow([MODE, p, q, n, f"{seconds:.4f}", f"{spent:.2f}", len(rows), h, ""])
                if p:
                    times[n][q].append(seconds)
                    cpus[n][q].append(spent)
            raw.flush()
        print(f"pass {p} done {time.strftime('%H:%M:%S')}", flush=True)
    base = NAMES[0]
    per_query = []
    for q, _ in todo:
        if not all(times[n][q] for n in NAMES):
            continue
        row = {"query": q}
        for n in NAMES:
            row[n] = {"min": round(min(times[n][q]), 4), "median": round(statistics.median(times[n][q]), 4),
                      "cpu_median": round(statistics.median(cpus[n][q]), 2), "rows": rowcounts[n][q],
                      "hashes": sorted(hashes[n][q])}
        per_query.append(row)
    summary = {"mode": MODE, "database": DB, "passes": PASSES, "builds": NAMES, "statements": len(per_query),
               "errors": errors}
    for n in NAMES:
        summary[n] = {
            "median_total_s": round(sum(r[n]["median"] for r in per_query), 2),
            "min_total_s": round(sum(r[n]["min"] for r in per_query), 2),
            "cpu_median_total_s": round(sum(r[n]["cpu_median"] for r in per_query), 1),
        }
        if n != base:
            summary[n]["geomean_vs_" + base] = round(statistics.geometric_mean(
                r[n]["median"] / r[base]["median"] for r in per_query), 4)
            summary[n]["slower_than_" + base] = [(r["query"], r[base]["median"], r[n]["median"]) for r in per_query
                if r[n]["median"] > r[base]["median"] * 1.1 and r[n]["median"] - r[base]["median"] > 0.05]
            summary[n]["faster_than_" + base] = [(r["query"], r[base]["median"], r[n]["median"]) for r in per_query
                if r[base]["median"] > r[n]["median"] * 1.1 and r[base]["median"] - r[n]["median"] > 0.05]
    summary["answers_differ"] = [r["query"] for r in per_query
                                 if len({h for n in NAMES for h in r[n]["hashes"]}) > 1]
    summary["unstable_within_build"] = [(r["query"], n) for r in per_query for n in NAMES if len(r[n]["hashes"]) > 1]
    pathlib.Path(f"{OUT}.json").write_text(json.dumps({"summary": summary, "queries": per_query}, indent=1))
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
