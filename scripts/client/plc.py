import os,sys,types,re
sys.path.insert(0,'/opt/bench')
import tpcds_bench as tb
e=tb.Lakeserve(types.SimpleNamespace(sf=1000))
for q in sys.argv[1:]:
    txt="\n".join(str(v) for r in e.sql('EXPLAIN '+open(f'/opt/bench/queries/lakeserve/qual/{q}.sql').read().strip().rstrip(';')) for v in r)
    open(f'/tmp/explain-{q}.txt','w').write(txt)
    pl=[l.strip() for l in txt.splitlines() if 'Placement' in l or 'Gather' in l or 'Stage' in l]
    print('==',q,len(txt.splitlines()),'lines'); print('\n'.join(p[:220] for p in pl[:12]))
