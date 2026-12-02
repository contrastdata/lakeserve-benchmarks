"""summarize.py RUN...: (results/statements/*.csv or raw .jsonl) per run, cold/warm/fuzz geomeans over statements every listed run answered.
warm = median of the three warm passes per statement; fuzz = geomean over the four seeds per statement."""
import collections, json, math, statistics, sys

import results
runs = {}
for path in sys.argv[1:]:
    recs = results.load(path)
    name = path.rsplit("/", 1)[-1].removesuffix(".gz").removesuffix(".jsonl").removesuffix(".csv")
    d = collections.defaultdict(lambda: collections.defaultdict(list))
    err = collections.defaultdict(set)
    for r in recs:
        if r["phase"] not in ("cold", "warm", "fuzz"):
            continue
        if "error" in r:
            err[r["phase"]].add((r["seed"], r["q"]))
            continue
        d[r["phase"]][r["q"]].append(max(r["s"], 0.01))
    runs[name] = (d, err)
phases = ["cold", "warm", "fuzz"]
common = {p: set.intersection(*[set(q for q in d[p]) for d, _ in runs.values()]) for p in phases}
stat = {"cold": lambda v: v[0], "warm": statistics.median, "fuzz": lambda v: math.exp(sum(map(math.log, v)) / len(v))}
print(f"{'run':38} " + " ".join(f"{p+' geo':>10} {p+' sum':>10}" for p in phases) + "  errors(c/w/f)  common=" + "/".join(str(len(common[p])) for p in phases))
per = {}
for name, (d, err) in runs.items():
    cells = []
    for p in phases:
        vals = {q: stat[p](d[p][q]) for q in common[p]}
        per[(name, p)] = vals
        g = math.exp(sum(math.log(v) for v in vals.values()) / max(1, len(vals)))
        cells.append(f"{g:10.3f} {sum(vals.values()):10.1f}")
    print(f"{name:38} " + " ".join(cells) + "  " + "/".join(str(len(err[p])) for p in phases))
if len(runs) == 2:
    a, b = list(runs)
    for p in phases:
        ratio = sorted(((per[(a, p)][q] / per[(b, p)][q]), q) for q in common[p])
        print(f"\n{p}: {a} / {b} worst 8:", ", ".join(f"{q} {x:.2f}x ({per[(a,p)][q]:.2f}s vs {per[(b,p)][q]:.2f}s)" for x, q in ratio[-8:][::-1]))
        print(f"{p}: best 5:", ", ".join(f"{q} {x:.2f}x" for x, q in ratio[:5]))
