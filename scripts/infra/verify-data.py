"""verify-data.py SF SOURCE: checks a regenerated TPC-DS copy's row counts, table by table.

SOURCE is one of
  a rowcounts.txt that gen.sh wrote ("<table> <rows>" per line), as a local path or an s3:// URI (read with the aws CLI);
  --parquet DIR   the Parquet tree gen.sh wrote (DIR/<table>/*.parquet), counted with DuckDB.

The expected counts are those of the TPC-DS specification for SF100 and SF1000. They match what the records give:
store_sales 287,997,024 (SF100) and 2,879,987,999 (SF1000), and 959,037,905 and 6,347,386,005 rows over the 24 tables
(the Databricks copies). Exits 1 on any difference.
"""
import subprocess
import sys

EXPECTED = {
    100: dict(call_center=30, catalog_page=20400, catalog_returns=14404374, catalog_sales=143997065, customer=2000000,
              customer_address=1000000, customer_demographics=1920800, date_dim=73049, household_demographics=7200,
              income_band=20, inventory=399330000, item=204000, promotion=1000, reason=55, ship_mode=20, store=402,
              store_returns=28795080, store_sales=287997024, time_dim=86400, warehouse=15, web_page=2040,
              web_returns=7197670, web_sales=72001237, web_site=24),
    1000: dict(call_center=42, catalog_page=30000, catalog_returns=143996756, catalog_sales=1439980416, customer=12000000,
               customer_address=6000000, customer_demographics=1920800, date_dim=73049, household_demographics=7200,
               income_band=20, inventory=783000000, item=300000, promotion=1500, reason=65, ship_mode=20, store=1002,
               store_returns=287999764, store_sales=2879987999, time_dim=86400, warehouse=20, web_page=3000,
               web_returns=71997522, web_sales=720000376, web_site=54),
}
TOTALS = {100: 959037905, 1000: 6347386005}


def from_rowcounts(src):
    text = subprocess.check_output(["aws", "s3", "cp", src, "-"], text=True) if src.startswith("s3://") else open(src).read()
    return {t: int(n) for t, n in (line.split() for line in text.splitlines() if line.strip())}


def from_parquet(root):
    import duckdb

    con = duckdb.connect()
    return {t: con.execute(f"SELECT count(*) FROM read_parquet('{root}/{t}/*.parquet')").fetchone()[0]
            for t in EXPECTED[100]}


def main():
    if len(sys.argv) < 3 or int(sys.argv[1]) not in EXPECTED:
        sys.exit(__doc__)
    sf = int(sys.argv[1])
    got = from_parquet(sys.argv[3]) if sys.argv[2] == "--parquet" else from_rowcounts(sys.argv[2])
    want = EXPECTED[sf]
    assert sum(want.values()) == TOTALS[sf]
    good = 0
    for t, n in sorted(want.items()):
        g = got.get(t)
        good += g == n
        print(f"{'ok' if g == n else 'MISMATCH':8} {t:24} expected {n:>13,} got {'missing' if g is None else format(g, ','):>13}")
    extra = sorted(set(got) - set(want))
    for t in extra:
        print(f"{'EXTRA':8} {t}")
    print(f"sf{sf}: {good}/{len(want)} tables match; expected total {TOTALS[sf]:,}, got {sum(got.values()):,}")
    sys.exit(0 if good == len(want) and not extra else 1)


if __name__ == "__main__":
    main()
