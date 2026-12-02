"""analyze.py DATA: Summaries per rung and protocol for the candidate, against the published
fix1 ladder and the 2026-11-28 cold-fairness fix1/main runs. DATA holds runs/*.jsonl and metrics/*.txt fetched from the client.
Prints Markdown tables; writes DATA/perq-<sf>-w<n>.csv (per statement) and DATA/summary.json."""
import collections, csv, json, math, os, pathlib, statistics, sys
D = pathlib.Path(sys.argv[1])
PUB = pathlib.Path(os.environ["PUB_DIR"])
COORD = os.environ["COORD_IP"]
PRICE = {4: 3.92, 8: 7.61, 16: 15.00}
geo = lambda xs: math.exp(sum(math.log(max(x, 0.01)) for x in xs) / len(xs)) if xs else float("nan")
def recs(p):
    return [json.loads(l) for l in open(p)] if p.exists() else []
ch = {sf: {r["q"] for r in recs(PUB / f"runs/client/clickhouse-sf{sf}-m8gd16.jsonl") if r["seed"] == "qual" and "error" not in r} for sf in (100, 1000)}
def stat_of(rs, phase, seed="qual"):
    """per statement: warm -> median over passes; cold/fuzz -> first pass."""
    d = collections.defaultdict(list); err = {}
    for r in rs:
        if r["phase"] != phase or r["seed"] != seed: continue
        if "error" in r: err[r["q"]] = r["error"][:120]; continue
        d[r["q"]].append(r["s"])
    return {q: (statistics.median(v) if phase == "warm" else v[0]) for q, v in d.items()}, err
def summ(vals, sf):
    c = [q for q in vals if q in ch[sf]]
    return dict(n94=len(c), geo94=geo([vals[q] for q in c]), sum94=sum(vals[q] for q in c), n=len(vals), geo=geo(list(vals.values())), sum=sum(vals.values()))
def fuzz_summ(rs, sf, seeds):
    v94, vall = [], []
    for s in seeds:
        vals, _ = stat_of(rs, "fuzz", s)
        v94 += [vals[q] for q in vals if q in ch[sf]]; vall += list(vals.values())
    return dict(n94=len(v94), geo94=geo(v94), sum94=sum(v94), n=len(vall), geo=geo(vall), sum=sum(vall))
def counters(f):
    if not f.exists(): return None
    c = collections.defaultdict(float)
    for l in open(f):
        p = l.split()
        if len(p) == 3:
            try: c[("coord" if p[0] == COORD else "workers", p[1])] += float(p[2])
            except ValueError: pass
    return c
def s3(sf, cfg, tag):
    pre, post = counters(D / f"metrics/sf{sf}-{cfg}-{tag}-pre.txt"), counters(D / f"metrics/sf{sf}-{cfg}-{tag}-post.txt")
    if pre is None or post is None: return None
    g = lambda role, n: post.get((role, "lakeserve_" + n), 0) - pre.get((role, "lakeserve_" + n), 0)
    return dict(w_gets=g("workers", "object_store_get_requests_total"), w_gb=g("workers", "object_store_get_bytes_total") / 1e9,
                c_gets=g("coord", "object_store_get_requests_total"), c_gb=g("coord", "object_store_get_bytes_total") / 1e9,
                bc_read_gb=g("workers", "block_cache_disk_read_bytes_total") / 1e9)
out = {}
fmt = lambda s: f"{s['geo94']:.3f} | {s['geo']:.3f} | {s['sum94']:.1f} | {s['sum']:.1f}"
print("| rung | protocol | geo 94 | geo all | sum 94 | sum all | errors | worker S3 GETs (GB) | coord S3 GETs (GB) |")
print("|---|---|--:|--:|--:|--:|---|--:|--:|")
for n in (4, 8, 16):
    for sf in (1000, 100):
        cfg = f"cand-w{n}"
        seeds = ["11", "23"] if sf == 1000 else ["11", "23", "37", "59"]
        for tag, phase in (("s3cold", "cold"), ("warm", "warm"), ("fuzz", "fuzz"), ("nvmecold", "cold"), ("warmnoreuse", "warm")):
            rs = recs(D / f"runs/lakeserve-sf{sf}-{cfg}-{tag}.jsonl")
            if not rs: continue
            errs = [f"{r['seed']}/{r['q']}" for r in rs if "error" in r]
            s = fuzz_summ(rs, sf, seeds) if tag == "fuzz" else summ(stat_of(rs, phase)[0], sf)
            c = s3(sf, cfg, tag)
            out[f"sf{sf}-w{n}-{tag}"] = dict(s, errors=errs, s3=c)
            cs = f"{c['w_gets']:.0f} ({c['w_gb']:.1f}) | {c['c_gets']:.0f} ({c['c_gb']:.2f})" if c else "- | -"
            print(f"| SF{sf} {n}w | {tag} | {fmt(s)} | {len(errs)} {errs[:6]} | {cs} |")
# published fix1 ladder and cold-fairness
print("\n| reference | protocol | geo 94 | geo all | sum 94 | sum all |\n|---|---|--:|--:|--:|--:|")
ref = {}
for n in (4, 8, 16):
    for sf in (1000, 100):
        f = PUB / f"runs/client/lakeserve-sf{sf}-fix1-w{n}{'r' if (n, sf) == (4, 1000) else ''}.jsonl"
        rs = recs(f)
        if not rs: continue
        seeds = ["11", "23"] if sf == 1000 else ["11", "23", "37", "59"]
        for ph in ("cold", "warm", "fuzz"):
            s = fuzz_summ(rs, sf, seeds) if ph == "fuzz" else summ(stat_of(rs, ph)[0], sf)
            ref[f"pub-fix1-sf{sf}-w{n}-{ph}"] = s
            print(f"| published fix1 SF{sf} {n}w | {ph} | {fmt(s)} |")
cf = collections.defaultdict(list)
for r in recs(PUB / "reports/raw/2026-11-28-tpcds-cold-fairness-lakeserve.jsonl"): cf[r["run"]].append(r)
for run, rs in sorted(cf.items()):
    sf = rs[0]["sf"]; ph = rs[0]["phase"]
    s = summ(stat_of(rs, ph)[0], sf); ref["cf-" + run] = s
    print(f"| {run.replace('lakeserve-', '')} | {ph} | {fmt(s)} |")
(D / "summary.json").write_text(json.dumps(dict(cand=out, ref=ref), indent=1))
# per statement CSV: cand vs published fix1 vs cold-fairness fix1/main (4w)
for n in (4, 8, 16):
    for sf in (1000, 100):
        cfg = f"cand-w{n}"
        if not (D / f"runs/lakeserve-sf{sf}-{cfg}-warm.jsonl").exists(): continue
        cols = {}
        for tag, ph in (("s3cold", "cold"), ("warm", "warm"), ("nvmecold", "cold"), ("warmnoreuse", "warm")):
            cols["cand_" + tag] = stat_of(recs(D / f"runs/lakeserve-sf{sf}-{cfg}-{tag}.jsonl"), ph)[0]
        pf = recs(PUB / f"runs/client/lakeserve-sf{sf}-fix1-w{n}{'r' if (n, sf) == (4, 1000) else ''}.jsonl")
        cols["pubfix1_cold"] = stat_of(pf, "cold")[0]; cols["pubfix1_warm"] = stat_of(pf, "warm")[0]
        if n == 4:
            for b in ("fix1", "main"):
                for tag, ph in (("s3cold", "cold"), ("warm", "warm"), ("nvmecold", "cold")):
                    cols[f"cf{b}_{tag}"] = stat_of(cf.get(f"lakeserve-sf{sf}-{b}-w4-{tag}", []), ph)[0]
        qs = sorted(set().union(*[set(v) for v in cols.values()]))
        with open(D / f"perq-sf{sf}-w{n}.csv", "w", newline="") as fh:
            w = csv.writer(fh); w.writerow(["q", "ch94"] + list(cols))
            for q in qs: w.writerow([q, int(q in ch[sf])] + [("%.4f" % cols[k][q]) if q in cols[k] else "" for k in cols])
        # flags: warm slower than published fix1 warm by >10% and >0.1 s (and the cold-fairness fix1 warm at 4w)
        fl = []
        for q in qs:
            c = cols["cand_warm"].get(q)
            for k in ("pubfix1_warm", "cffix1_warm"):
                b = cols.get(k, {}).get(q)
                if c and b and c > 1.1 * b and c - b > 0.1: fl.append(f"{q} {k} {b:.2f}->{c:.2f}")
        print(f"\nSF{sf} {n}w warm flags (>10% and >0.1 s slower): {fl}")
