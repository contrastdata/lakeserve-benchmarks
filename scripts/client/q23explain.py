import sys,types
sys.path.insert(0,'/opt/bench')
import tpcds_bench as tb
e=tb.Lakeserve(types.SimpleNamespace(sf=1000))
q=open('/opt/bench/queries/lakeserve/11/q23b.sql').read().strip().rstrip(';')
for r in e.sql('EXPLAIN '+q): print('\n'.join(str(x) for x in r))
