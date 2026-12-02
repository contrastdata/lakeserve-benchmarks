"""analyze.py SF: new ClickHouse runs (MergeTree, Iceberg) against the published ones, 94 common statements."""
import collections, json, math, os, statistics, sys, pathlib
SF = int(sys.argv[1])
W = pathlib.Path(__file__).resolve().parent
T = pathlib.Path(os.environ["RERUN_DIR"])
PRICE = 3.69
RUNS = {
    "MT new 26.11.5.8": W / f"data/mt/clickhouse-sf{SF}-m8gd16.jsonl",
    "MT pub 26.11.2.4": T / f"runs-ec2/clickhouse-sf{SF}-m8gd16.jsonl",
    "ICE new 26.11.5.8": W / f"data/ice/clickhouse-sf{SF}-iceberg.jsonl",
    "ICE pub 26.11.4.11": T / f"runs-chice/clickhouse-sf{SF}-iceberg.jsonl",
}
PH = ["cold", "coldlocal", "warm", "fuzz"]
stat = {"cold": lambda v: v[0], "coldlocal": lambda v: v[0], "warm": statistics.median,
        "fuzz": lambda v: math.exp(sum(map(math.log, v)) / len(v))}
data, errs, digs = {}, {}, {}
for name, p in RUNS.items():
    if not p.exists():
        continue
    d = collections.defaultdict(lambda: collections.defaultdict(list)); e = collections.defaultdict(list)
    dg = collections.defaultdict(set)
    for l in open(p):
        r = json.loads(l)
        if r["phase"] not in PH:
            continue
        if "error" in r:
            e[r["phase"]].append((r["seed"], r["q"], r["pass"], r["s"], r["error"][:90]))
            continue
        d[r["phase"]][r["q"]].append(max(r["s"], 0.01))
        dg[(r["seed"], r["q"])].add(r["digest"])
    data[name], errs[name], digs[name] = d, e, dg
allq = [set(q for p in d.values() for q in p) for d in data.values()]
errq = set(q for e in errs.values() for p in e.values() for (_, q, *_r) in p)
common = sorted(set.intersection(*allq) - errq)
print(f"SF{SF}: {len(common)} common statements; failing anywhere: {sorted(errq)}")
per = {}
print(f"| run | phase | geo | sum | $/suite | n | errors |")
print("|---|---|--:|--:|--:|--:|--:|")
for name, d in data.items():
    for ph in PH:
        if ph not in d:
            continue
        qs = [q for q in common if q in d[ph]]
        vals = {q: stat[ph](d[ph][q]) for q in qs}
        per[(name, ph)] = vals
        g = math.exp(sum(math.log(v) for v in vals.values()) / len(vals))
        s = sum(vals.values())
        print(f"| {name} | {ph} | {g:.3f} | {s:.1f} | {s*PRICE/3600:.2f} | {len(vals)} | {len(errs[name][ph])} |")
for mode in ["MT", "ICE"]:
    new = [n for n in data if n.startswith(mode + " new")]; pub = [n for n in data if n.startswith(mode + " pub")]
    if not new or not pub:
        continue
    a, b = new[0], pub[0]
    for ph in ["cold", "warm", "fuzz"]:
        if (a, ph) not in per or (b, ph) not in per:
            continue
        va, vb = per[(a, ph)], per[(b, ph)]
        qs = [q for q in va if q in vb]
        ga = math.exp(sum(math.log(va[q]) for q in qs) / len(qs)); gb = math.exp(sum(math.log(vb[q]) for q in qs) / len(qs))
        sa, sb = sum(va[q] for q in qs), sum(vb[q] for q in qs)
        print(f"\n{mode} {ph}: new/pub geo {ga:.3f}/{gb:.3f} = {ga/gb:.3f}x, sum {sa:.1f}/{sb:.1f} = {sa/sb:.3f}x")
        big = sorted(((va[q] / vb[q], q) for q in qs if abs(va[q] / vb[q] - 1) > 0.10), reverse=True)
        print(f"  >10% deltas ({len(big)}): " + ", ".join(f"{q} {vb[q]:.2f}->{va[q]:.2f} ({x-1:+.0%})" for x, q in big))
for name in data:
    print(f"\nerrors {name}:")
    c = collections.Counter((q, e[:70]) for ph in errs[name] for (_, q, _p, _s, e) in errs[name][ph])
    for (q, e), n in sorted(c.items()):
        print(f"  {q} x{n}: {e}")
    unstable = [k for k, v in digs[name].items() if len(v) > 1]
    print(f"  statements whose digest changed between passes: {sorted(unstable)}")
