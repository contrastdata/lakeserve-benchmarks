import collections, json, math, statistics, sys
CH_FAIL = {"q14a", "q33", "q47", "q56", "q57", "q58", "q60", "q71", "q75"}
ls = collections.defaultdict(lambda: collections.defaultdict(list))
for l in open(sys.argv[1]):
    r = json.loads(l)
    if "error" in r or r.get("seed") != "qual": continue
    ls[(r.get("run"), r["sf"], r["phase"])][r["q"]].append(r["s"])
print("lakeserve runs:", sorted({k for k in ls}, key=str)[:40])
def load(p, ph):
    d = collections.defaultdict(list)
    for l in open(p):
        r = json.loads(l)
        if r["phase"] == ph and "error" not in r: d[r["q"]].append(r["s"])
    return {q: statistics.median(v) for q, v in d.items()}
for sf, run, lsph, path, ph in [(100, None, "warm", "smoke/runs/duckdb-sf100-native.jsonl", "warm"), (100, None, "warm", "smoke/runs/duckdb-sf100-iceberg-st60.jsonl", "warm"),
                               (1000, None, "warm", "smoke/runs/duckdb-sf1000-native.jsonl", "warm"), (1000, None, "warm", "smoke/runs/duckdb-sf1000-iceberg-st60.jsonl", "warm")]:
    k = (f"lakeserve-sf{sf}-fix1-w4-warm", sf, "warm")
    L = {q: statistics.median(v) for q, v in ls[k].items()}
    D = load(path, ph)
    qs = [q for q in D if q in L and q not in CH_FAIL]
    wins = sum(D[q] < L[q] for q in qs)
    worst = sorted(qs, key=lambda q: D[q] / L[q])[-5:]
    best = sorted(qs, key=lambda q: D[q] / L[q])[:5]
    g = lambda x: math.exp(sum(math.log(max(v, .01)) for v in x) / len(x))
    print(f"sf{sf} {path.split('/')[-1]} vs {k}: n={len(qs)} duck geo {g([D[q] for q in qs]):.3f} ls geo {g([L[q] for q in qs]):.3f}; duckdb faster on {wins}/{len(qs)}; duck slowest vs ls:",
          [(q, round(D[q], 2), round(L[q], 2)) for q in worst], "best:", [(q, round(D[q], 2), round(L[q], 2)) for q in best])
