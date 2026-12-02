import collections, csv, glob, json, math, os, statistics
W = os.environ["WORK_DIR"]; B = os.environ["PUB_DIR"]
CH_FAIL = {"q14a", "q33", "q47", "q56", "q57", "q58", "q60", "q71", "q75"}
g = lambda x: math.exp(sum(math.log(max(v, 0.01)) for v in x) / len(x))
cand = collections.defaultdict(dict)
for r in csv.DictReader(open(f"{B}/raw/2026-11-29-tpcds-candidate-ladder-perq.csv")):
    cand[(r["sf"].lstrip("sf").lstrip("f"), r["workers"])][r["q"]] = r
rows = []; per = {}
for f in sorted(glob.glob(f"{W}/[ab]/runs/duckdb-*.jsonl")):
    name = os.path.basename(f)[7:-6]; sf = name.split("-")[0][2:]; cfg = name.split("-", 1)[1]
    d = collections.defaultdict(lambda: collections.defaultdict(list)); rx = collections.defaultdict(float)
    for l in open(f):
        r = json.loads(l)
        if "error" in r: continue
        d[r["phase"]][r["q"]].append(max(r["s"], 0.01)); rx[(r["phase"], r["q"])] += r.get("rx_mb", 0)
    stat = {"warm": statistics.median, "fuzz": g}
    v = {ph: {q: stat.get(ph, lambda x: x[0])(x) for q, x in qs.items()} for ph, qs in d.items()}
    per[(sf, cfg)] = v
    for q in sorted(v["cold"]):
        rows.append({"sf": sf, "config": cfg, "q": q, "ch94": int(q not in CH_FAIL), **{ph: f"{v[ph][q]:.4f}" for ph in ("cold", "warm", "fuzz") if ph in v and q in v[ph]},
                     **{f"rx_mb_{ph}": f"{rx[(ph, q)]:.0f}" for ph in ("cold", "warm", "fuzz") if (ph, q) in rx}})
with open(f"{W}/perq.csv", "w", newline="") as fh:
    w = csv.DictWriter(fh, ["sf", "config", "q", "ch94", "cold", "warm", "fuzz", "rx_mb_cold", "rx_mb_warm", "rx_mb_fuzz"]); w.writeheader(); w.writerows(rows)
print("perq rows", len(rows))
def cmpc(sf, cfg, ph, workers, col):
    c = cand[(sf, workers)]; v = per[(sf, cfg)][ph]
    qs = [q for q in v if q in c and c[q].get(col)]
    faster = sum(v[q] < float(c[q][col]) for q in qs)
    return f"{faster}/{len(qs)}"
for sf in ("100", "1000"):
    for cfg in ("native", "iceberg-st60", "iceberg-st60-spill", "native-48xl", "iceberg-st60-48xl"):
        if (sf, cfg) not in per: continue
        print(sf, cfg, "faster than cand warm 4w", cmpc(sf, cfg, "warm", "4", "cand_warm"), "16w", cmpc(sf, cfg, "warm", "16", "cand_warm"))
    print(sf, "keys", list(cand)[:6])
price = {"48xl": 11.07072}
for (sf, cfg), v in sorted(per.items()):
    p = 11.07072 if cfg.endswith("48xl") else 3.69024
    print(f"cost {sf} {cfg}: " + " ".join(f"{ph} ${sum(x.values())*p/3600:.3f}" for ph, x in v.items()))
for f in sorted(glob.glob(f"{W}/a/runs/conc-*.jsonl")):
    pk = collections.defaultdict(lambda: [0, 0, 1e18])
    for l in open(f):
        r = json.loads(l)
        if r["kind"] != "sample": continue
        n = r["nodes"]["duckdb"]; p = pk[r["level"]]
        p[0] = max(p[0], n["VmRSS"]); p[1] = max(p[1], n["duckdb_memory_bytes"]); p[2] = min(p[2], n["MemAvailable"])
    print(os.path.basename(f), {L: f"RSS {a/1e9:.1f} GB, duckdb {b/1e9:.1f} GB, min avail {c/1e9:.0f} GB" for L, (a, b, c) in sorted(pk.items())})
for s in ("heavy-warm", "std-warm", "heavy-fuzz", "std-fuzz", "heavy-fuzzx", "std-fuzzx"):
    import re
    def tot(p, col):
        t = 0
        for l in open(p):
            m = re.findall(r"\| ([0-9.]+) s \(([0-9.]+) s\)", l)
            if m and len(m) > col: t += float(m[col][0])
        return t
    ref = f"{os.environ['SF1_RESULTS_DIR']}/sf1-{s.split('-')[0]}-main-e93bfb87-{s.split('-')[1]}/results.md"
    print(f"sf1 {s}: duckdb {tot(f'{W}/a/sf1/results/sf1-{s}/results.md', 0):.1f} s, lakeserve {tot(ref, 0):.1f} s, snowflake {tot(ref, 1):.1f} s")
