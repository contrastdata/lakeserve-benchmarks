"""ana.py: new Databricks ladder (this dir) vs published ($RERUN_DIR/runs-dbx). Server-side = query history total_time_ms; client = wall time on the us-east-2 client."""
import csv, json, math, collections, os, sys, pathlib
S = pathlib.Path(os.environ["RERUN_DIR"])
EX = {"q14a","q33","q56","q60","q71","q47","q57","q58","q75"}
PRICE = {"M": 16.8, "L": 28.0, "XL": 56.0}
def med(v):
    v = sorted(v); n = len(v); return v[n//2] if n % 2 else (v[n//2-1]+v[n//2])/2
def geo(x): return math.exp(sum(math.log(max(a,1e-3)) for a in x)/len(x)) if x else float("nan")
def load_new(sf, size):
    H = {}
    for l in open(f"runs-dbx/history-sf{sf}-{size}.jsonl"):
        q = json.loads(l); H[q["query_id"]] = q
    C = collections.defaultdict(list); SV = collections.defaultdict(list); errs = []; fromcache = 0; nohist = 0
    rb = collections.Counter(); cb = collections.Counter(); remote = collections.Counter()
    for l in open(f"runs-dbx/databricks-sf{sf}-{size}.jsonl"):
        r = json.loads(l)
        if r["phase"] not in ("cold","warm","fuzz"): continue
        if r.get("error"): errs.append((r["phase"], r["seed"], r["q"], r["error"][:150])); continue
        k = (r["phase"], r["seed"], r["q"]); C[k].append(r["s"])
        h = H.get(r.get("query_id"))
        if not h: nohist += 1; continue
        m = h.get("metrics", {})
        SV[k].append(m["total_time_ms"]/1000); fromcache += bool(m.get("result_from_cache"))
        rb[r["phase"]] += m.get("read_bytes", 0); cb[r["phase"]] += m.get("read_cache_bytes", 0); remote[r["phase"]] += m.get("read_remote_bytes", 0)
    agg = lambda D: {k: (med(v) if k[0] == "warm" else v[0]) for k, v in D.items()}
    return agg(C), agg(SV), errs, fromcache, nohist, rb, cb, remote, sum(len(v) for v in C.values())
def load_pub(sf, size):
    P = {}
    for r in csv.DictReader(open(S / f"runs-dbx/databricks-sf{sf}-{size}.csv")):
        if r["server_s"]: P[(r["phase"], r["seed"], r["q"])] = float(r["server_s"])
    return P
rows = []; deltas = []
for sf in (100, 1000):
    for size in ("M","L","XL"):
        try: C, SV, errs, fc, nh, rb, cb, remote, ntimed = load_new(sf, size)
        except FileNotFoundError: continue
        P = load_pub(sf, size)
        print(f"== sf{sf} {size}: timed statements {ntimed}, errors {len(errs)}, result_from_cache true {fc}, missing from history {nh}")
        for e in errs: print("   ERROR", e)
        for ph in ("cold","warm","fuzz"):
            ks = [k for k in SV if k[0] == ph]
            k94 = [k for k in ks if k[2] not in EX]
            if not ks: continue
            s94 = [SV[k] for k in k94]; c94 = [C[k] for k in k94]; p94 = [P[k] for k in k94 if k in P]
            sall = [SV[k] for k in ks]
            rows.append(dict(sf=sf, size=size, phase=ph, n94=len(k94), srv_geo94=geo(s94), srv_sum94=sum(s94), cli_geo94=geo(c94), cli_sum94=sum(c94),
                             pub_geo94=geo(p94), pub_sum94=sum(p94), n_all=len(ks), srv_geo_all=geo(sall), srv_sum_all=sum(sall),
                             usd_per_suite=sum(s94)*PRICE[size]/3600, pub_usd_per_suite=sum(p94)*PRICE[size]/3600,
                             read_gb=rb[ph]/1e9, cache_share=cb[ph]/max(rb[ph],1), remote_gb=remote[ph]/1e9))
            r = rows[-1]
            print(f"   {ph:5s} n94 {len(k94):3d} server geo {r['srv_geo94']:.3f} (pub {r['pub_geo94']:.3f}, {r['srv_geo94']/r['pub_geo94']-1:+.1%}) sum {r['srv_sum94']:.1f} (pub {r['pub_sum94']:.1f}, {r['srv_sum94']/r['pub_sum94']-1:+.1%}) | client geo {r['cli_geo94']:.3f} sum {r['cli_sum94']:.1f} | all {len(ks)} geo {r['srv_geo_all']:.3f} sum {r['srv_sum_all']:.1f} | read {r['read_gb']:.1f} GB, disk-cache {r['cache_share']:.0%}, remote {r['remote_gb']:.1f} GB | \$/suite {r['usd_per_suite']:.2f} (pub {r['pub_usd_per_suite']:.2f})")
            for k in sorted(k94):
                if k in P:
                    d = SV[k]/P[k]-1
                    if abs(d) > 0.10: deltas.append(dict(sf=sf, size=size, phase=k[0], seed=k[1], q=k[2], new_s=round(SV[k],3), pub_s=round(P[k],3), delta=round(d,3)))
with open("summary.csv","w",newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); [w.writerow({k:(round(v,4) if isinstance(v,float) else v) for k,v in r.items()}) for r in rows]
with open("deltas.csv","w",newline="") as f:
    w = csv.DictWriter(f, fieldnames=["sf","size","phase","seed","q","new_s","pub_s","delta"]); w.writeheader(); [w.writerow(d) for d in deltas]
cnt = collections.Counter((d["sf"], d["size"], d["phase"], "slower" if d["delta"]>0 else "faster") for d in deltas)
for k in sorted(cnt): print("deltas>10%", k, cnt[k])
