import json, math, collections, pathlib, csv, sys
sf, size = sys.argv[1], sys.argv[2]
H = {}
for l in open(f"runs-dbx/history-sf{sf}-{size}.jsonl"):
    q = json.loads(l); H[q["query_id"]] = q
T = collections.defaultdict(list); SV = collections.defaultdict(list)
for l in open(f"runs-dbx/databricks-sf{sf}-{size}.jsonl"):
    r = json.loads(l)
    if r["phase"] not in ("cold","warm","fuzz") or r.get("error"): continue
    T[(r["phase"], r["seed"], r["q"])].append(r["s"])
    h = H.get(r.get("query_id"))
    if h: SV[(r["phase"], r["seed"], r["q"])].append(h["metrics"]["total_time_ms"]/1000)
def med(v):
    v = sorted(v); n = len(v); return v[n//2] if n % 2 else (v[n//2-1]+v[n//2])/2
def geo(x): return math.exp(sum(math.log(max(a,1e-3)) for a in x)/len(x))
for ph in ("cold","warm","fuzz"):
    c = [med(v) if ph=="warm" else v[0] for k,v in T.items() if k[0]==ph]
    s = [med(v) if ph=="warm" else v[0] for k,v in SV.items() if k[0]==ph]
    print(ph, "client geo %.3f sum %.1f | server geo %.3f sum %.1f | n %d/%d" % (geo(c), sum(c), geo(s), sum(s), len(c), len(s)))
with open(f"runs-dbx/databricks-sf{sf}-{size}.csv", "w", newline="") as f:
    w = csv.writer(f); w.writerow(["engine","size","sf","phase","seed","q","client_s","server_s","n"])
    for k in sorted(T):
        ph = k[0]; c = T[k]; s = SV.get(k, [])
        w.writerow(["databricks", size, sf, ph, k[1], k[2], round(med(c) if ph=="warm" else c[0],4), round(med(s) if ph=="warm" else s[0],4) if s else "", len(c)])
