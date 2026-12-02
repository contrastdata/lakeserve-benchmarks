"""diag.py SF Q...: for each statement, in one fresh process per storage mode: run it twice (warm-up and warm),
record wall time and bytes received for each, then EXPLAIN ANALYZE it (DuckDB's profile includes the operator tree
and, for remote reads, its HTTP stats). Writes diag/<storage>-<q>.txt."""
import argparse, os, sys, time, pathlib
import tpcds_bench as tb

sf, qs = int(sys.argv[1]), sys.argv[2:]
storage = os.environ["DUCKDB_STORAGE"]
e = tb.DuckDB(argparse.Namespace(sf=sf, timeout=1800))
out = pathlib.Path("diag"); out.mkdir(exist_ok=True)
tag = os.environ.get("DIAG_TAG", storage.split()[0])
print(e.version, flush=True)
for q in qs:
    sql = open(f"queries/duckdb/qual/{q}.sql").read()
    lines = [e.version]
    for i in range(2):
        rx = tb.net_rx(); t0 = time.perf_counter(); e.sql(sql)
        lines.append(f"run {i}: {time.perf_counter() - t0:.2f} s, {(tb.net_rx() - rx) / 1e6:.1f} MB received")
    rx = tb.net_rx(); t0 = time.perf_counter()
    plan = e.con.execute("EXPLAIN ANALYZE " + sql).fetchall()
    lines.append(f"explain analyze: {time.perf_counter() - t0:.2f} s, {(tb.net_rx() - rx) / 1e6:.1f} MB received")
    lines += [row[-1] for row in plan]
    (out / f"{tag}-sf{sf}-{q}.txt").write_text("\n".join(lines) + "\n")
    print(q, *lines[1:4], flush=True)
