"""conc_an.py RUN.jsonl REF.jsonl[,REF2...]: per concurrency level QPH, latency percentiles, errors, answer consistency, memory."""
import json, sys, collections

def pct(v, p):
    v = sorted(v)
    return v[min(len(v) - 1, int(round(p / 100 * (len(v) - 1))))] if v else float("nan")

run = [json.loads(l) for l in open(sys.argv[1])]
ref = {}
for f in sys.argv[2].split(","):
    for l in open(f):
        r = json.loads(l)
        if r.get("digest"):
            ref.setdefault((r["seed"], r["q"]), set()).add(r["digest"])
levels = [r for r in run if r["kind"] == "level"]
print("users  done   QPH      p50    p95    p99    max   err  answer-mismatch  mem-peak(GB, max node)  admission queued max / waited")
out = []
for L in levels:
    lv, cfg = L["level"], L.get("config")
    qs = [r for r in run if r["kind"] == "query" and r["level"] == lv and r.get("config") == cfg and r["measured"]]
    ok = [r for r in qs if "error" not in r]
    errs = [r for r in qs if "error" in r]
    mism = [r for r in ok if (r["seed"], r["q"]) in ref and r["digest"] not in ref[(r["seed"], r["q"])]]
    lat = [r["s"] for r in ok]
    secs = L["end"] - L["measure"]
    smp = [r for r in run if r["kind"] == "sample" and r["level"] == lv and L["start"] <= r["ts"] <= L["end"] + 5]
    peak, queued, waited = 0.0, 0, 0
    for s in smp:
        for h, v in s["nodes"].items():
            m = v.get("lakeserve_memory_allocated_bytes", v.get("MemoryTracking", v.get("MemoryResident", 0)))
            peak = max(peak, m / 1e9)
            queued = max(queued, v.get("lakeserve_admission_queued", 0))
            waited = max(waited, v.get("lakeserve_admission_waited_total", 0))
    row = dict(users=lv, done=len(ok), qph=len(ok) * 3600 / secs, p50=pct(lat, 50), p95=pct(lat, 95), p99=pct(lat, 99),
               max=max(lat) if lat else 0, errors=len(errs), mismatch=len(mism), mem_peak_gb=peak, queued_max=queued, waited=waited,
               err_examples=sorted({e["error"][:100] for e in errs})[:3], mismatch_q=sorted({r["q"] for r in mism}))
    out.append(row)
    print("%5d %5d %8.0f %6.2f %6.2f %6.2f %6.1f %5d %8d %20.1f %14d / %d" % (lv, len(ok), row["qph"], row["p50"], row["p95"], row["p99"], row["max"], len(errs), len(mism), peak, queued, waited))
    if errs: print("      errors:", row["err_examples"])
    if mism: print("      mismatched:", row["mismatch_q"])
json.dump(out, open(sys.argv[1].replace(".jsonl", ".summary.json"), "w"), indent=1)
