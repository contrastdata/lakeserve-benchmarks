"""dbx_an.py SF SIZE [SIZE...]: summary + correctness for Databricks ladder runs (runs-dbx/databricks-sfSF-SIZE.jsonl)."""
import collections, json, math, pathlib, sys
sys.path.insert(0, ".")
HERE = pathlib.Path(".")
sf, sizes = sys.argv[1], sys.argv[2:]

def num(x):
    try: return float(x)
    except ValueError: return None

def near(a, b, tol=1e-4):
    if len(a) != len(b): return False
    for x, y in zip(a, b):
        fx, fy = x.split("|"), y.split("|")
        if len(fx) != len(fy): return False
        for u, v in zip(fx, fy):
            if u == v: continue
            nu, nv = num(u), num(v)
            if nu is None or nv is None or abs(nu - nv) > tol * max(abs(nu), abs(nv)): return False
    return True

def med(v):
    v = sorted(v); n = len(v)
    return v[n // 2] if n % 2 else (v[n // 2 - 1] + v[n // 2]) / 2

def geo(xs): return math.exp(sum(math.log(max(x, 1e-3)) for x in xs) / len(xs))

for size in sizes:
    T = collections.defaultdict(list); dig = collections.defaultdict(set); err = []
    hist = {}
    hp = HERE / f"runs-dbx/history-sf{sf}-{size}.jsonl"
    if hp.exists():
        for l in open(hp):
            q = json.loads(l); hist[q["query_id"]] = q
    S = collections.defaultdict(list)
    fromcache = 0
    for l in open(HERE / f"runs-dbx/databricks-sf{sf}-{size}.jsonl"):
        r = json.loads(l)
        if r["phase"] not in ("cold", "warm", "fuzz"): continue
        if r.get("error"): err.append((r["phase"], r["seed"], r["q"], r["error"][:100])); continue
        T[(r["phase"], r["seed"], r["q"])].append(r["s"]); dig[(r["seed"], r["q"])].add(r["digest"])
        h = hist.get(r.get("query_id"))
        if h:
            m = h.get("metrics", {})
            S[r["phase"]].append((h.get("duration", 0) / 1000, m.get("read_bytes", 0), m.get("read_cache_bytes", 0), m.get("read_remote_bytes", 0)))
            fromcache += bool(m.get("result_from_cache"))
    same = close = diff = missing = 0; bad = []
    for seed_dir in sorted((HERE / "res/duckdb_sp" / f"sf{sf}").iterdir()):
        for f in sorted(seed_dir.glob("*.txt")):
            g = HERE / "answers" / f"databricks-{size}" / f"sf{sf}" / seed_dir.name / f.name
            if not g.exists(): missing += 1; continue
            a, b = f.read_text().splitlines(), g.read_text().splitlines()
            if a == b: same += 1
            elif near(a, b): close += 1
            else: diff += 1; bad.append(f"{seed_dir.name}/{f.stem}")
    drift = [k for k, v in dig.items() if len(v) > 1]
    print(f"== Databricks {size} sf{sf}: answers same {same} close {close} DIFF {diff} missing {missing}; drift across passes {drift}; errors {len(err)}; history rows result_from_cache {fromcache}")
    if bad: print("   mismatches:", bad)
    for e in err: print("   error", e)
    for ph in ("cold", "warm", "fuzz"):
        st = {k[1:]: (med(v) if ph == "warm" else v[0]) for k, v in T.items() if k[0] == ph}
        if not st: continue
        xs = list(st.values())
        hs = S.get(ph, [])
        rb = sum(x[1] for x in hs); cb = sum(x[2] for x in hs)
        print(f"   {ph:5s} n={len(xs):3d} geo {geo(xs):.3f} s  sum {sum(xs):8.1f} s  max {max(xs):6.1f} s  server-sum {sum(x[0] for x in hs):8.1f} s  read {rb/1e9:7.1f} GB  disk-cache share {cb/max(rb,1):.0%}")
