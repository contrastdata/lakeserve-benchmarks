import json, os, statistics, sys, collections
P=os.path.join(os.environ["PUB_DIR"], "runs/ec2/")
def load(f, ph):
    d=collections.defaultdict(list)
    for l in open(f):
        r=json.loads(l)
        if r.get("seed","qual")=="qual" and r["phase"]==ph and "error" not in r: d[r["q"]].append(r["s"])
    return {q:(v[0] if ph=="cold" else statistics.median(v)) for q,v in d.items()}
for sf in ("100","1000"):
    s3=load(f"data/runs/lakeserve-sf{sf}-fix1-w4-s3cold.jsonl","cold"); nv=load(f"data/runs/lakeserve-sf{sf}-fix1-w4-nvmecold.jsonl","cold"); w=load(f"data/runs/lakeserve-sf{sf}-fix1-w4-warm.jsonl","warm")
    cc=load(P+f"clickhouse-sf{sf}-m8gd16.jsonl","cold"); cw=load(P+f"clickhouse-sf{sf}-m8gd16.jsonl","warm")
    print("SF",sf)
    for q in ["q03","q07","q19","q37","q42","q52","q55","q82","q92","q96","q22","q39a"]:
        if q in s3: print(f"  {q} s3cold {s3[q]:.2f} nvmecold {nv[q]:.2f} warm {w[q]:.2f} | CH cold {cc.get(q,float('nan')):.2f} warm {cw.get(q,float('nan')):.2f}")
    com=[q for q in s3 if q in cc]
    lw=sum(1 for q in com if nv[q]<cc[q]); print(f"  NVMe-cold Lakeserve faster than CH cold on {lw}/{len(com)}; S3-cold faster on {sum(1 for q in com if s3[q]<cc[q])}/{len(com)}")
