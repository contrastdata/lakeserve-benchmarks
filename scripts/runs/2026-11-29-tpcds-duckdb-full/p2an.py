import collections, glob, json, math, statistics, subprocess, os
W = os.environ["WORK_DIR"]
CH_FAIL = {"q14a", "q33", "q47", "q56", "q57", "q58", "q60", "q71", "q75"}
g = lambda x: math.exp(sum(math.log(max(v, 0.01)) for v in x) / len(x))
print("run phase n94 geo94 sum94 | n103 geo103 sum103 | errors | GB received")
for f in sorted(glob.glob(f"{W}/[ab]/runs/duckdb-*.jsonl")):
    d = collections.defaultdict(lambda: collections.defaultdict(list)); errs = []; rx = collections.defaultdict(float)
    for l in open(f):
        r = json.loads(l)
        rx[r["phase"]] += r.get("rx_mb", 0)
        if "error" in r:
            errs.append((r["phase"], r["seed"], r["q"], r["error"][:80])); continue
        d[r["phase"]][(r["seed"], r["q"])].append(r["s"])
    for ph, qs in d.items():
        per = collections.defaultdict(list)
        for (seed, q), v in qs.items():
            per[q].append(statistics.median(v))
        vals = {q: (g(v) if ph == "fuzz" else v[0]) for q, v in per.items()}
        c94 = [v for q, v in vals.items() if q not in CH_FAIL]
        print(f"{os.path.basename(f)[7:-6]:28} {ph:5} {len(c94)} {g(c94):.3f} {sum(c94):7.1f} | {len(vals)} {g(vals.values()):.3f} {sum(vals.values()):7.1f} | {len(errs)} | {rx[ph]/1000:.1f}")
    for e in errs: print("   ERROR", e)
