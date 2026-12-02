import sys, types, pathlib
sys.path.insert(0, "/opt/bench")
import tpcds_bench as tb
sf, out = int(sys.argv[1]), pathlib.Path(sys.argv[2])
out.mkdir(parents=True, exist_ok=True)
e = tb.Lakeserve(types.SimpleNamespace(sf=sf))
for f in sorted(pathlib.Path("/opt/bench/queries/lakeserve/qual").glob("q*.sql")):
    try:
        rows = e.sql("EXPLAIN " + f.read_text().strip().rstrip(";"))
        text = "\n".join(str(v) for r in rows for v in r)
    except Exception as ex:
        text = "ERROR " + str(ex)[:300]
    (out / (f.stem + ".txt")).write_text(text)
