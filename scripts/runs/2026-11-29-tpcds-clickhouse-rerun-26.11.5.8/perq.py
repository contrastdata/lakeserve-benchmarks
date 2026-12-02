"""perq.py SF [csv]: per-statement table of the new runs plus the published warm numbers."""
import collections, json, math, os, statistics, sys, pathlib
SF = int(sys.argv[1]); W = pathlib.Path(__file__).resolve().parent; T = pathlib.Path(os.environ["RERUN_DIR"])
src = {"mt": W / f"data/mt/clickhouse-sf{SF}-m8gd16.jsonl", "ice": W / f"data/ice/clickhouse-sf{SF}-iceberg.jsonl",
       "mtpub": T / f"runs-ec2/clickhouse-sf{SF}-m8gd16.jsonl", "icepub": T / f"runs-chice/clickhouse-sf{SF}-iceberg.jsonl"}
stat = {"cold": lambda v: v[0], "coldlocal": lambda v: v[0], "warm": statistics.median, "fuzz": lambda v: math.exp(sum(map(math.log, v)) / len(v))}
V = {}
qs = set()
for k, p in src.items():
    d = collections.defaultdict(lambda: collections.defaultdict(list)); err = set()
    for l in open(p):
        r = json.loads(l)
        if r["phase"] not in stat: continue
        qs.add(r["q"])
        if "error" in r: err.add((r["phase"], r["q"])); continue
        d[r["phase"]][r["q"]].append(max(r["s"], 0.01))
    for ph in d:
        for q, v in d[ph].items(): V[(k, ph, q)] = stat[ph](v)
    for ph, q in err: V[(k, ph, q)] = "ERR"
cols = [("mt", "cold"), ("mt", "warm"), ("mt", "fuzz"), ("mtpub", "warm"), ("ice", "cold"), ("ice", "coldlocal"), ("ice", "warm"), ("ice", "fuzz"), ("icepub", "warm")]
names = ["MT cold (local disk)", "MT warm", "MT fuzz", "MT warm pub", "ICE cold, first read from S3", "ICE cold, local disk", "ICE warm", "ICE fuzz", "ICE warm pub"]
fmt = lambda x: "ERR" if x == "ERR" else ("" if x is None else (f"{x:.2f}" if x < 100 else f"{x:.0f}"))
if len(sys.argv) > 2:
    print("sf,q," + ",".join(f"{a}_{b}" for a, b in cols))
    for q in sorted(qs): print(f"{SF},{q}," + ",".join(str(V.get((a, b, q), "")) for a, b in cols))
else:
    print("| q | " + " | ".join(names) + " |"); print("|---|" + "--:|" * len(cols))
    for q in sorted(qs): print(f"| {q} | " + " | ".join(fmt(V.get((a, b, q))) for a, b in cols) + " |")
