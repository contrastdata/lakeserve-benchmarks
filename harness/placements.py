import os, glob, re, sys
from urllib.parse import quote
from pyspark.sql import SparkSession
host = os.environ["LAKESERVE_URL"].split("//")[1].split(":")[0]
s = SparkSession.builder.remote(f"sc://{host}:15002/;password={quote(os.environ['LAKESERVE_PASSWORD'], safe='')}").create()
s.sql("SET lakeserve.reuse.rows = false")
s.sql(f"USE lakeserve_tpcds_bench_sf{sys.argv[1]}")
for f in sorted(glob.glob("queries/lakeserve/qual/q*.sql")):
    q = open(f).read().rstrip().rstrip(";")
    txt = "\n".join(str(v) for r in s.sql("EXPLAIN " + q).collect() for v in r)
    pl = [l.strip() for l in txt.splitlines() if l.strip().startswith("Placement:")]
    left = sum(m.group(1).count("DataSourceExec") for p in pl for m in [re.search(r"partial \((.*)\)", p)] if m)
    print(os.path.basename(f)[:-4], "scans_on_coordinator=%d" % left, "|", pl[0][:120] if pl else "none", flush=True)
