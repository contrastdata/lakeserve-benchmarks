import collections, csv, json, math, statistics, sys

import results

runs = {"ls_w4": "lakeserve-sf100-w4", "ls_w8": "lakeserve-sf100-w8", "ls_w16": "lakeserve-sf100-w16", "ch": "clickhouse-sf100-m8gd16"}
runs = {k: results.statement(f"2026-11-26-{v}") for k, v in runs.items()}
d = {k: collections.defaultdict(lambda: collections.defaultdict(list)) for k in runs}
err = {k: {} for k in runs}
for k, f in runs.items():
    for r in results.load(f):
        if r["phase"] not in ("cold", "warm", "fuzz"): continue
        if "error" in r: err[k][r["q"]] = r["error"][:90]; continue
        d[k][r["phase"]][r["q"]].append(r["s"])
qs = sorted(set(q for k in runs for p in d[k] for q in d[k][p]) | set(q for k in err for q in err[k]))
w = csv.writer(open(sys.argv[1], "w"))
hdr = ["q"] + [f"{k}_{p}" for k in runs for p in ("cold", "warm", "fuzz")]
w.writerow(hdr)
geo = lambda v: math.exp(sum(math.log(max(x, 0.001)) for x in v) / len(v))
md = ["| q | LS 4w cold | LS 4w warm | LS 4w fuzz | LS 8w warm | LS 16w warm | LS 16w fuzz | CH cold | CH warm | CH fuzz |", "|---|---|---|---|---|---|---|---|---|---|"]
for q in qs:
    row = [q]
    cell = {}
    for k in runs:
        for p in ("cold", "warm", "fuzz"):
            v = d[k][p].get(q)
            x = None if not v or (p == "fuzz" and len(v) < 4) else (v[0] if p == "cold" else statistics.median(v) if p == "warm" else geo(v))
            row.append("" if x is None else f"{x:.3f}")
            cell[(k, p)] = "ERR" if (x is None and q in err[k]) else ("" if x is None else f"{x:.2f}")
    w.writerow(row)
    md.append("| " + " | ".join([q] + [cell[c] for c in [("ls_w4","cold"),("ls_w4","warm"),("ls_w4","fuzz"),("ls_w8","warm"),("ls_w16","warm"),("ls_w16","fuzz"),("ch","cold"),("ch","warm"),("ch","fuzz")]]) + " |")
open(sys.argv[2], "w").write("\n".join(md) + "\n")
print(json.dumps({k: sorted(err[k].items()) for k in err})[:1500])
