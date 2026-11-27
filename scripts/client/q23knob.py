import os,sys,time,types
sys.path.insert(0,'/opt/bench')
import tpcds_bench as tb
e=tb.Lakeserve(types.SimpleNamespace(sf=1000))
for setting in sys.argv[1:]:
    if setting!='default': e.sql('SET '+setting)
    for seed in ['qual','11','23']:
        t=time.time(); rows=e.sql(open(f'/opt/bench/queries/lakeserve/{seed}/q23b.sql').read())
        print(setting, seed, len(rows), tb.digest(rows)[0], round(time.time()-t,1), flush=True)
