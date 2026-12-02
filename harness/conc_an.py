"""conc_an.py RUN SF: per level of a many-users run, throughput, latency percentiles, errors,
answers under load that differ from the statement's usual answer, and peak memory.

RUN is a raw run (conc.py's JSON lines) or its results file (results/concurrency/*.csv); SF is the
run's scale factor, which a results file already records. To write the results file of a raw run,
use normalize.py concurrency.
"""
import sys

import results

path = sys.argv[1]
if path.endswith(".csv"):
    levels = results.load_concurrency(path)
else:
    levels = results.concurrency_levels(results.read_jsonl(path), int(sys.argv[2]) if len(sys.argv) > 2 else None)

print("config          sf  users   done      QPH     p50     p95     p99     max   err  mismatch  mem-peak(GB)  queued/waited")
for L in levels:
    f = {k: ("" if v in ("", None) else v) for k, v in L.items()}
    num = lambda k, fmt: (fmt % float(f[k])) if f[k] != "" else "-"
    print("%-14s %4s %6s %6s %8s %7s %7s %7s %7s %5s %9s %13s  %s/%s" % (
        f["config"], f["sf"], f["users"], f["completed"], num("qph", "%.0f"), num("p50_s", "%.2f"),
        num("p95_s", "%.2f"), num("p99_s", "%.2f"), num("max_s", "%.1f"), f["errors"], f["mismatches"],
        num("mem_peak_gb", "%.1f"), f["queued_max"], f["waited"]))
