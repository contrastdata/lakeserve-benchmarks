
import json,collections,math,subprocess
import results
cfgs=[('lakeserve','w16r','Lakeserve 16w',15.0),('lakeserve','w8','Lakeserve 8w',7.61),('lakeserve','w4','Lakeserve 4w',3.92),('lakeserve','w16','Lakeserve 15w (evicted)',14.1),('clickhouse','m8gd16','ClickHouse m8gd.16xlarge',3.69)]
D={};DIG={};ERR={}
for e,c,n,p in cfgs:
    d=collections.defaultdict(list); dig={}; err=[]
    for r in results.load(results.statement(f'2026-11-26-{e}-sf1000-{c}')):
        if r.get('error') or 's' not in r: err.append((r['phase'],r['seed'],r['q'],str(r.get('error'))[:60])); continue
        d[(r['phase'],r['seed'],r['q'])].append(r['s']); dig.setdefault((r['seed'],r['q']),set()).add(r.get('digest'))
    D[c]=d;DIG[c]=dig;ERR[c]=err
for c in ['w8','w4','w16']:
    print('digest diffs w16r vs',c,[k for k in DIG['w16r'] if DIG['w16r'][k]!=DIG[c].get(k)])
print('CH errors',len(ERR['m8gd16']),sorted({(p,q) for p,s,q,_ in ERR['m8gd16'] if s=='qual'}))
print('CH fuzz errors',sorted({(s,q) for p,s,q,_ in ERR['m8gd16'] if p=='fuzz'}))
print('CH timeouts',[x for x in ERR['m8gd16'] if 'imeout' in x[3] or 'TIMEOUT' in x[3]])
def st(c,ph):
    return {k[1:]:(sorted(v)[len(v)//2] if len(v)%2 else sum(sorted(v)[len(v)//2-1:len(v)//2+1])/2) if ph=='warm' else v[0] for k,v in D[c].items() if k[0]==ph}
# common sets: statements that succeeded on every engine in that phase
for ph in ['cold','warm','fuzz']:
    S={c:st(c,ph) for _,c,_,_ in cfgs}
    allk=set.intersection(*[set(s) for s in S.values()])
    lsk=set.intersection(*[set(S[c]) for c in ['w16r','w8','w4']])
    print(ph,'common',len(allk),'lakeserve-all',len(lsk))
    for e,c,n,p in cfgs:
        s=S[c]; g=lambda K:math.exp(sum(math.log(max(s[k],1e-3)) for k in K)/len(K))
        print('  %-26s geo(common) %.3f sum(common) %8.1f | geo(all-ls) %s sum %s'%(n,g(allk),sum(s[k] for k in allk), '%.3f'%g(lsk) if lsk<=set(s) else '-', '%.1f'%sum(s[k] for k in lsk) if lsk<=set(s) else '-'))
# per-query where CH beats LS16 by most (warm)
w16=st('w16r','warm'); ch=st('m8gd16','warm'); w4=st('w4','warm')
r=sorted(((ch[k]/w4[k],k,w4[k],ch[k]) for k in set(ch)&set(w4)))
print('CH faster than 4w (warm):',[(k[1],round(a,2),round(b,2)) for x,k,a,b in r[:10]])
print('4w faster than CH (warm):',[(k[1],round(a,2),round(b,2)) for x,k,a,b in r[-8:]])
print('slowest 16w warm:',sorted(((v,k[1]) for k,v in w16.items()),reverse=True)[:10])
print('slowest 4w warm:',sorted(((v,k[1]) for k,v in w4.items()),reverse=True)[:10])
# scaling
for k in ['q28','q88','q67','q14a','q23a','q72','q04','q78']:
    print(k,[round(st(c,'warm').get(('qual',k),-1),2) for c in ['w4','w8','w16r','m8gd16']])
