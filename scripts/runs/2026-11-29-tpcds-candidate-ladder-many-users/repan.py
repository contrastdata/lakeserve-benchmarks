import json,statistics,collections,sys
d=collections.defaultdict(list)
for f in sys.argv[1:]:
  for l in open(f):
    r=json.loads(l)
    if 'error' in r: print('ERR',r); continue
    if r['pass']==0: continue
    b=r['config'].split('-')[1]
    d[(r['sf'],r['seed'],r['q'],b)].append(r['s'])
keys=sorted({k[:3] for k in d})
print('| SF | seed | q | cand median (n) | fix1 median (n) | cand/fix1 |'); print('|---|---|---|--:|--:|--:|')
for k in keys:
  c=d.get(k+('cand',),[]); f=d.get(k+('fix1',),[])
  if c and f: print(f'| {k[0]} | {k[1]} | {k[2]} | {statistics.median(c):.3f} ({len(c)}) | {statistics.median(f):.3f} ({len(f)}) | {statistics.median(c)/statistics.median(f):.2f} |')
