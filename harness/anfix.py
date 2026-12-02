
import json,collections,math
import results
def load(f):
    d=collections.defaultdict(list); dig={}
    for r in results.load(f):
        if r.get('error') or 's' not in r: continue
        d[(r['phase'],r['seed'],r['q'])].append(r['s']); dig.setdefault((r['seed'],r['q']),set()).add(r.get('digest'))
    return d,dig
def med(v): v=sorted(v); n=len(v); return v[n//2] if n%2 else (v[n//2-1]+v[n//2])/2
def st(d,ph): return {k[1:]:(med(v) if ph=='warm' else v[0]) for k,v in d.items() if k[0]==ph}
for sf,pairs,ch in [(1000,[('w4','fix1-w4r'),('w8','fix1-w8'),('w16r','fix1-w16')],'m8gd16'),(100,[('w4','fix1-w4'),('w8','fix1-w8'),('w16','fix1-w16')],'m8gd16')]:
    C,_=load(results.statement(f'2026-11-26-clickhouse-sf{sf}-m8gd16'))
    print('== SF',sf)
    for base,fx in pairs:
        A,da=load(results.statement(f'2026-11-26-lakeserve-sf{sf}-{base}')); B,db=load(results.statement(f'2026-11-26-lakeserve-sf{sf}-{fx}'))
        print(base,'vs',fx,'digest diffs:',sorted(k for k in da if da[k]!=db.get(k)))
        for ph in ['cold','warm','fuzz']:
            a,b,c=st(A,ph),st(B,ph),st(C,ph)
            K=sorted(set(a)&set(b)); KC=sorted(set(K)&set(c))
            g=lambda s,K:math.exp(sum(math.log(max(s[k],1e-3)) for k in K)/len(K))
            print('  %-5s all%3d geo %.3f -> %.3f sum %7.1f -> %7.1f | common-with-CH%3d geo %.3f -> %.3f (CH %.3f) sum %7.1f -> %7.1f (CH %.1f)'%(ph,len(K),g(a,K),g(b,K),sum(a[k] for k in K),sum(b[k] for k in K),len(KC),g(a,KC),g(b,KC),g(c,KC),sum(a[k] for k in KC),sum(b[k] for k in KC),sum(c[k] for k in KC)))
            if ph=='warm':
                rat=sorted(((b[k]/a[k],k,a[k],b[k]) for k in K if max(a[k],b[k])>0.3))
                print('    best',[(k[1],round(x,1),round(y,2)) for r,k,x,y in rat[:6]])
                print('    worst',[(k[1],round(r,2),round(x,2),round(y,2)) for r,k,x,y in rat[-6:]])
                print('    slowest fix',sorted(((round(v,1),k[1]) for k,v in b.items()),reverse=True)[:8])
