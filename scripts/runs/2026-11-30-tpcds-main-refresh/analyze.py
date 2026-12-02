"""analyze.py DATA: Main (4de1fb93 + DF 540b93a4) on 4 workers against the published
candidate (d0967874) 4-worker rung of 2026-11-29. DATA holds runs/*.jsonl and metrics/*.txt pulled from the client.
Statistic as published: warm = median over the warm passes per statement, cold and fuzz = the single pass.
Writes DATA/summary.json, DATA/perq-<sf>.csv and prints Markdown."""
import collections, csv, json, math, os, pathlib, statistics, sys
D = pathlib.Path(sys.argv[1])
RAW = pathlib.Path(os.environ["RAW_DIR"])
COORD = open(pathlib.Path(__file__).parent / "nodes.txt").readline().strip()
geo = lambda xs: math.exp(sum(math.log(max(x, 0.01)) for x in xs) / len(xs)) if xs else float("nan")
def recs(p): return [json.loads(l) for l in open(p)] if p.exists() else []
pub = collections.defaultdict(list)
for l in open(RAW / "2026-11-29-tpcds-candidate-ladder.jsonl"):
    r = json.loads(l)
    if "-cand-w4-" in r["run"]: pub[r["run"].split("-cand-w4-")[0].replace("lakeserve-sf", "") + "/" + r["run"].split("-cand-w4-")[1]].append(r)
pubcsv = {}
for r in csv.DictReader(open(RAW / "2026-11-29-tpcds-candidate-ladder-perq.csv", newline="")):
    if r["workers"] == "4": pubcsv[(r["sf"].lstrip("sf").lstrip("f"), r["q"])] = r
ch94 = {q for (sf, q), r in pubcsv.items() if r["ch94"] == "1"}
def stat_of(rs, phase, seed="qual"):
    d = collections.defaultdict(list); err = {}
    for r in rs:
        if r["phase"] != phase or r["seed"] != seed: continue
        if "error" in r: err[r["q"]] = r["error"][:120]; continue
        d[r["q"]].append(r["s"])
    return {q: (statistics.median(v) if phase == "warm" else v[0]) for q, v in d.items()}, err
def summ(v):
    c = [q for q in v if q in ch94]
    return dict(n94=len(c), geo94=geo([v[q] for q in c]), sum94=sum(v[q] for q in c), n=len(v), geo=geo(list(v.values())), sum=sum(v.values()))
def fuzz_summ(rs, seeds):
    v94, va = [], []
    for s in seeds:
        v, _ = stat_of(rs, "fuzz", s); v94 += [v[q] for q in v if q in ch94]; va += list(v.values())
    return dict(n94=len(v94), geo94=geo(v94), sum94=sum(v94), n=len(va), geo=geo(va), sum=sum(va))
def counters(f):
    if not f.exists(): return None
    c = collections.defaultdict(float)
    for l in open(f):
        p = l.split()
        if len(p) == 3:
            try: c[("coord" if p[0] == COORD else "workers", p[1])] += float(p[2])
            except ValueError: pass
    return c
def s3(sf, tag):
    pre, post = counters(D / f"metrics/sf{sf}-main-w4-{tag}-pre.txt"), counters(D / f"metrics/sf{sf}-main-w4-{tag}-post.txt")
    if pre is None or post is None: return None
    g = lambda role, n: post.get((role, "lakeserve_" + n), 0) - pre.get((role, "lakeserve_" + n), 0)
    return dict(w_gets=g("workers", "object_store_get_requests_total"), w_gb=g("workers", "object_store_get_bytes_total") / 1e9,
                c_gets=g("coord", "object_store_get_requests_total"), c_gb=g("coord", "object_store_get_bytes_total") / 1e9)
PH = (("s3cold", "cold"), ("warm", "warm"), ("fuzz", "fuzz"), ("nvmecold", "cold"), ("warmnoreuse", "warm"))
out = {}
print("| SF | protocol | main geo 94 / 103 | main sum 94 / 103 | published geo 94 / 103 | published sum 94 / 103 | geo94 change | sum94 change | errors | worker S3 GETs (GB) | coord S3 GETs (GB) |")
print("|---|---|--:|--:|--:|--:|--:|--:|---|--:|--:|")
for sf in (1000, 100):
    seeds = ["11", "23"] if sf == 1000 else ["11", "23", "37", "59"]
    for tag, ph in PH:
        rs = recs(D / f"runs/lakeserve-sf{sf}-main-w4-{tag}.jsonl")
        if not rs: continue
        errs = [f"{r['seed']}/{r['q']}" for r in rs if "error" in r]
        m = fuzz_summ(rs, seeds) if tag == "fuzz" else summ(stat_of(rs, ph)[0])
        p = fuzz_summ(pub[f"{sf}/{tag}"], seeds) if tag == "fuzz" else summ(stat_of(pub[f"{sf}/{tag}"], ph)[0])
        c = s3(sf, tag)
        out[f"sf{sf}-{tag}"] = dict(main=m, pub=p, errors=errs, s3=c)
        cs = f"{c['w_gets']:.0f} ({c['w_gb']:.1f}) | {c['c_gets']:.0f} ({c['c_gb']:.2f})" if c else "- | -"
        print(f"| {sf} | {tag} | {m['geo94']:.3f} / {m['geo']:.3f} | {m['sum94']:.1f} / {m['sum']:.1f} | {p['geo94']:.3f} / {p['geo']:.3f} | {p['sum94']:.1f} / {p['sum']:.1f} | {m['geo94']/p['geo94']-1:+.1%} | {m['sum94']/p['sum94']-1:+.1%} | {len(errs)} {errs[:5]} | {cs} |")
(D / "summary.json").write_text(json.dumps(out, indent=1))
for sf in (1000, 100):
    cols = {}
    for tag, ph in PH:
        if tag == "fuzz": continue
        cols[tag] = stat_of(recs(D / f"runs/lakeserve-sf{sf}-main-w4-{tag}.jsonl"), ph)[0]
    qs = sorted(cols["warm"])
    with open(D / f"perq-{sf}.csv", "w", newline="") as fh:
        w = csv.writer(fh); w.writerow(["q", "ch94", "main_warm", "pub_warm", "main_s3cold", "pub_s3cold", "main_nvmecold", "pub_nvmecold", "main_warmnoreuse", "pub_warmnoreuse"])
        for q in qs:
            pr = pubcsv[(str(sf), q)]
            w.writerow([q, int(q in ch94)] + sum([[f"{cols[t].get(q, float('nan')):.4f}", pr["cand_" + t]] for t in ("warm", "s3cold", "nvmecold", "warmnoreuse")], []))
    fl, fast = [], []
    for q in qs:
        c, p = cols["warm"][q], float(pubcsv[(str(sf), q)]["cand_warm"])
        if c > 1.1 * p and c - p > 0.25: fl.append(f"{q} {p:.2f}->{c:.2f}")
        if c < p / 1.1 and p - c > 0.1: fast.append(f"{q} {p:.2f}->{c:.2f}")
    print(f"\nSF{sf} warm flags (>10% and >0.25 s slower than published): {fl}")
    print(f"SF{sf} warm faster (>10% and >0.1 s): {len(fast)} {fast}")
    for tag in ("s3cold", "nvmecold", "warmnoreuse"):
        f2 = [f"{q} {float(pubcsv[(str(sf), q)]['cand_'+tag]):.2f}->{cols[tag][q]:.2f}" for q in qs if q in cols[tag] and pubcsv[(str(sf), q)]["cand_"+tag] and cols[tag][q] > 1.1 * float(pubcsv[(str(sf), q)]["cand_"+tag]) and cols[tag][q] - float(pubcsv[(str(sf), q)]["cand_"+tag]) > 0.25]
        print(f"SF{sf} {tag} flags: {f2}")
# fuzz per statement flags (single pass each)
for sf in (1000, 100):
    seeds = ["11", "23"] if sf == 1000 else ["11", "23", "37", "59"]
    fl = []
    for s in seeds:
        m, _ = stat_of(recs(D / f"runs/lakeserve-sf{sf}-main-w4-fuzz.jsonl"), "fuzz", s); p, _ = stat_of(pub[f"{sf}/fuzz"], "fuzz", s)
        fl += [f"{s}/{q} {p[q]:.2f}->{m[q]:.2f}" for q in m if q in p and m[q] > 1.1 * p[q] and m[q] - p[q] > 0.25]
    print(f"SF{sf} fuzz flags: {fl}")
# digests: main vs published, first answer per (seed, q, protocol); and stability
print()
for sf in (1000, 100):
    md, pd_ = collections.defaultdict(set), collections.defaultdict(set); rows = collections.defaultdict(set)
    for tag, _ in PH:
        for r in recs(D / f"runs/lakeserve-sf{sf}-main-w4-{tag}.jsonl"):
            if "digest" in r: md[(r["seed"], r["q"])].add(r["digest"]); rows[(r["seed"], r["q"])].add(r["rows"])
        for r in pub[f"{sf}/{tag}"]:
            if "digest" in r: pd_[(r["seed"], r["q"])].add(r["digest"])
    same = [k for k in md if md[k] == pd_.get(k)]
    diff = {f"{k[0]}/{k[1]}": (sorted(md[k]), sorted(pd_.get(k, []))) for k in md if md[k] != pd_.get(k)}
    unstable = [f"{k[0]}/{k[1]}" for k in md if len(md[k]) > 1]
    q23 = {k[0]: sorted(rows[k]) for k in rows if k[1] == "q23b"}
    print(f"SF{sf}: {len(md)} statements; digest sets identical to published on {len(same)}; differ {diff}; unstable within main {unstable}; q23b rows {q23}")
