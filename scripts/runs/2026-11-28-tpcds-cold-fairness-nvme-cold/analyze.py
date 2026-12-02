"""analyze.py DIR SF BUILD...: geomeans over the statements ClickHouse also answered, per protocol, plus S3 counters.
DIR holds runs/*.jsonl and metrics/*.txt fetched from the client."""
import collections, json, math, os, pathlib, statistics, sys
D = pathlib.Path(sys.argv[1]); SF = sys.argv[2]; builds = sys.argv[3:]
PUB = pathlib.Path(os.environ["PUB_DIR"]) / "runs"
def load(p):
    d = collections.defaultdict(list); err = []
    for l in open(p):
        r = json.loads(l)
        if r["phase"] not in ("cold", "warm"): continue
        if "error" in r: err.append(r["q"]); continue
        d[r["q"]].append((max(r["s"], 0.01), r.get("digest")))
    return d, err
ch = {"100": PUB / "ec2/clickhouse-sf100-m8gd16.jsonl", "1000": PUB / "ec2/clickhouse-sf1000-m8gd16.jsonl"}[SF]
chd, _ = load(ch)
chc = {q for q, v in chd.items()}
pubf = {"100": PUB / "client/lakeserve-sf100-fix1-w4.jsonl", "1000": PUB / "client/lakeserve-sf1000-fix1-w4r.jsonl"}[SF]
pub = collections.defaultdict(lambda: collections.defaultdict(list))
for l in open(pubf):
    r = json.loads(l)
    if r["seed"] == "qual" and "error" not in r and r["phase"] in ("cold", "warm"): pub[r["phase"]][r["q"]].append((r["s"], r["digest"]))
geo = lambda xs: math.exp(sum(map(math.log, xs)) / len(xs))
def counters(f):
    c = collections.defaultdict(float)
    if not f.exists(): return None
    for l in open(f):
        p = l.split()
        if len(p) == 3:
            role = "coord" if p[0] == os.environ["COORD_IP"] else "workers"
            c[(role, p[1])] += float(p[2])
    return c
rows = []
for b in builds:
    for tag in ("s3cold", "warm", "nvmecold", "warmnoreuse", "nvmecold2"):
        f = D / f"runs/lakeserve-sf{SF}-{b}-w4-{tag}.jsonl"
        if not f.exists(): continue
        d, err = load(f)
        stat = (lambda v: statistics.median(x for x, _ in v)) if tag.startswith("warm") else (lambda v: v[0][0])
        common = sorted(q for q in d if q in chc)
        vals = {q: stat(d[q]) for q in common}
        ref = "warm" if tag.startswith("warm") else "cold"
        same = sum(1 for q in d if pub[ref].get(q) and all(dg == pub[ref][q][0][1] for _, dg in d[q]))
        diffq = sorted(q for q in d if pub[ref].get(q) and any(dg != pub[ref][q][0][1] for _, dg in d[q]))
        pre, post = counters(D / f"metrics/sf{SF}-{b}-w4-{tag}-pre.txt"), counters(D / f"metrics/sf{SF}-{b}-w4-{tag}-post.txt")
        dl = {k: post[k] - pre.get(k, 0) for k in post} if pre is not None and post is not None else {}
        g = lambda role, n: dl.get((role, "lakeserve_" + n), float("nan"))
        rows.append((b, tag, len(common), geo(vals.values()), sum(vals.values()), len(err), err, same, diffq,
                     g("workers", "object_store_get_requests_total"), g("workers", "object_store_get_bytes_total") / 1e9,
                     g("coord", "object_store_get_requests_total"), g("coord", "object_store_get_bytes_total") / 1e9,
                     g("workers", "block_cache_disk_read_bytes_total") / 1e9))
print(f"SF{SF}: published fix1 4w over the same statements:")
for ph in ("cold", "warm"):
    stat = (lambda v: statistics.median(x for x, _ in v)) if ph == "warm" else (lambda v: v[0][0])
    common = sorted(q for q in pub[ph] if q in chc)
    print(f"  published {ph}: n={len(common)} geo={geo([stat(pub[ph][q]) for q in common]):.3f} sum={sum(stat(pub[ph][q]) for q in common):.1f}")
chp = collections.defaultdict(lambda: collections.defaultdict(list))
for l in open(ch):
    r = json.loads(l)
    if r["seed"] == "qual" and "error" not in r and r["phase"] in ("cold", "warm"): chp[r["phase"]][r["q"]].append(max(r["s"], 0.01))
for ph in ("cold", "warm"):
    v = [chp[ph][q][0] if ph == "cold" else statistics.median(chp[ph][q]) for q in sorted(chp[ph])]
    print(f"  clickhouse MergeTree {ph}: n={len(v)} geo={geo(v):.3f} sum={sum(v):.1f}")
print("build tag n geo sum errors digest_same digest_diff worker_GETs worker_GB coord_GETs coord_GB worker_blockcache_disk_GB")
for r in rows:
    print(" ".join(f"{x:.3f}" if isinstance(x, float) else str(x) for x in r))
