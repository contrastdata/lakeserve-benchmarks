import json,collections,os,statistics,pathlib,sys
D=pathlib.Path(sys.argv[1]); PUB=pathlib.Path(os.environ["PUB_DIR"])
def recs(p): return [json.loads(l) for l in open(p)] if p.exists() else []
T="q75 q05 q78 q39a q39b q28 q88 q61 q44 q23b q67 q04 q14a".split()
for sf in (1000,100):
  print(f"\nSF{sf} warm (median of passes): cand 4w/8w/16w | pub fix1 4w/8w/16w | cf main 4w")
  rows={}
  for n in (4,8,16):
    rs=recs(D/f"runs/lakeserve-sf{sf}-cand-w{n}-warm.jsonl")
    d=collections.defaultdict(list)
    for r in rs:
      if r['seed']=='qual' and 'error' not in r: d[r['q']].append(r['s'])
    rows[f'c{n}']={q:statistics.median(v) for q,v in d.items()}
    pf=PUB/f"runs/client/lakeserve-sf{sf}-fix1-w{n}{'r' if (n,sf)==(4,1000) else ''}.jsonl"
    d=collections.defaultdict(list)
    for r in recs(pf):
      if r['seed']=='qual' and r['phase']=='warm' and 'error' not in r: d[r['q']].append(r['s'])
    rows[f'p{n}']={q:statistics.median(v) for q,v in d.items()}
  d=collections.defaultdict(list)
  for r in recs(PUB/"reports/raw/2026-11-28-tpcds-cold-fairness-lakeserve.jsonl"):
    if r['run']==f"lakeserve-sf{sf}-main-w4-warm": d[r['q']].append(r['s'])
  rows['m4']={q:statistics.median(v) for q,v in d.items()}
  print("| q | cand 4w | cand 8w | cand 16w | fix1 4w | fix1 8w | fix1 16w | main 4w |"); print("|---|--:|--:|--:|--:|--:|--:|--:|")
  for q in T:
    print("| "+q+" | "+" | ".join(f"{rows[k].get(q,float('nan')):.2f}" for k in ('c4','c8','c16','p4','p8','p16','m4'))+" |")
# digest stability and q23b rows
print("\nDigest stability within each rung (same seed/q across protocols):")
for n in (4,8,16):
  for sf in (1000,100):
    dg=collections.defaultdict(set); rows=collections.defaultdict(set)
    for f in D.glob(f"runs/lakeserve-sf{sf}-cand-w{n}-*.jsonl"):
      for r in recs(f):
        if 'digest' in r: dg[(r['seed'],r['q'])].add(r['digest']); rows[(r['seed'],r['q'])].add(r['rows'])
    unstable={f"{k[0]}/{k[1]}":sorted(rows[k]) for k,v in dg.items() if len(v)>1}
    q23={k[0]:sorted(rows[k]) for k in rows if k[1]=='q23b'}
    print(f"SF{sf} {n}w: {len(dg)} statements, unstable {unstable}; q23b rows {q23}")
