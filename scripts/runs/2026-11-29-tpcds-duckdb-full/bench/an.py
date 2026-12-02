"""an.py RUN.jsonl...: per run and phase, geomean and sum over the 94 statements ClickHouse also answers (and over all
answered), with errors listed. cold = the single pass; warm = median of passes; fuzz = geomean over seeds."""
import collections, json, math, statistics, sys
CH_FAIL = {"q14a", "q33", "q47", "q56", "q57", "q58", "q60", "q71", "q75"}
for path in sys.argv[1:]:
    d = collections.defaultdict(lambda: collections.defaultdict(list)); errs = []
    for l in open(path):
        r = json.loads(l)
        if "error" in r:
            errs.append((r["phase"], r["seed"], r["q"], r["s"], r["error"][:100])); continue
        d[r["phase"]][r["q"]].append(max(r["s"], 0.01))
    for ph, qs in d.items():
        stat = {"warm": statistics.median, "fuzz": lambda v: math.exp(sum(map(math.log, v)) / len(v))}.get(ph, lambda v: v[0])
        vals = {q: stat(v) for q, v in qs.items()}
        c94 = {q: v for q, v in vals.items() if q not in CH_FAIL}
        g = lambda x: math.exp(sum(map(math.log, x.values())) / len(x))
        print(f"{path.rsplit('/',1)[-1]:40} {ph:6} n94={len(c94)} geo94={g(c94):.3f} sum94={sum(c94.values()):.1f}  all n={len(vals)} geo={g(vals):.3f} sum={sum(vals.values()):.1f}")
    for e in errs:
        print("  ERROR", *e)
