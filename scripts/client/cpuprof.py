import sys,types,time,subprocess
sys.path.insert(0,'/opt/bench')
import tpcds_bench as tb
nodes=open('/opt/bench/nodes.txt').read().split()
S=['ssh','-i','/home/ubuntu/.ssh/tpcds-bench.pem','-o','StrictHostKeyChecking=accept-new']
def cpu():
    out={}
    for h in nodes:
        l=subprocess.run(S+['ubuntu@'+h,'head -1 /proc/stat'],capture_output=True,text=True).stdout.split()
        v=list(map(int,l[1:])); out[h]=(sum(v)-v[3]-v[4])/100.0
    return out
e=tb.Lakeserve(types.SimpleNamespace(sf=int(sys.argv[1])))
for q in sys.argv[2:]:
    sql=open(f'/opt/bench/queries/lakeserve/qual/{q}.sql').read()
    e.sql(sql)
    a=cpu(); t=time.time(); e.sql(sql); dt=time.time()-t; b=cpu()
    d={h:round(b[h]-a[h],1) for h in nodes}
    print(q,'wall %.1fs'%dt,'coordinator cpu-s',d[nodes[0]],'workers cpu-s',[d[h] for h in nodes[1:]],flush=True)
