import json
s=json.load(open('data/summary.json'))
P={4:3.92,8:7.61,16:15.0}
for n in (4,8,16):
  for sf in (1000,100):
    c=s['cand'].get('sf%d-w%d-warm'%(sf,n)); p=s['ref'].get('pub-fix1-sf%d-w%d-warm'%(sf,n))
    if c and p: print('SF%d %dw warm suite cost (all 103): cand %.3f USD (sum %.1f s) vs fix1 %.3f (sum %.1f s); 94: %.3f vs %.3f' % (sf,n,c['sum']*P[n]/3600,c['sum'],p['sum']*P[n]/3600,p['sum'],c['sum94']*P[n]/3600,p['sum94']*P[n]/3600))
