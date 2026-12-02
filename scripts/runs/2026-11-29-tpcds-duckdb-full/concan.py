import collections, json, statistics, sys
for path in sys.argv[1:]:
    lv = {}; q = collections.defaultdict(list); errs = collections.Counter(); dig = collections.defaultdict(set)
    for l in open(path):
        r = json.loads(l)
        if r["kind"] == "level": lv[r["level"]] = r; continue
        if r["kind"] != "query": continue
        if "error" in r: errs[(r["level"], r["error"][:80])] += 1; continue
        dig[(r["seed"], r["q"])].add(r.get("digest"))
        if r.get("measured"): q[r["level"]].append(r["s"])
    print(path.rsplit("/",1)[-1])
    for L in sorted(lv):
        v = sorted(q[L]); win = lv[L]["end"] - lv[L]["measure"]
        pc = lambda p: v[min(len(v)-1, int(p*len(v)))]
        print(f"  users={L:4} n={len(v):6} QPH={len(v)*3600/win:9.0f} p50={pc(.5):.3f} p95={pc(.95):.3f} p99={pc(.99):.3f} max={v[-1]:.2f}")
    multi = {k: d for k, d in dig.items() if len(d) > 1}
    print("  errors:", dict(errs) or 0, " statements with >1 digest:", len(multi), sorted(multi)[:6])
