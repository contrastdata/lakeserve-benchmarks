"""load_native.py SF: DuckDB's own database file on local NVMe, loaded from the dsdgen Parquet in S3 that ClickHouse's
MergeTree tables were loaded from (tpcds-bench/parquet/sfSF). Plain CREATE TABLE AS in file order: no sort, no keys.
Environment: BENCH_BUCKET (required), BENCH_REGION (default us-west-2), DUCKDB_MEMORY_LIMIT."""
import os, sys, time
import duckdb
import tpcds_bench as tb

sf = sys.argv[1]
BENCH_BUCKET = os.environ["BENCH_BUCKET"]
BENCH_REGION = os.environ.get("BENCH_REGION", "us-west-2")
path = f"/mnt/nvme/db/tpcds_sf{sf}.duckdb"
con = duckdb.connect(path, config={"memory_limit": os.environ.get("DUCKDB_MEMORY_LIMIT", "200GiB"),
                                   "temp_directory": "/mnt/nvme/duck-tmp", "threads": os.cpu_count()})
con.execute("INSTALL httpfs; LOAD httpfs")
con.execute(f"CREATE SECRET s3 (TYPE s3, PROVIDER credential_chain, REGION '{BENCH_REGION}')")
t_all = time.time()
for t in tb.TABLES:
    t0 = time.time()
    con.execute(f"CREATE OR REPLACE TABLE {t} AS SELECT * FROM read_parquet("
                f"'s3://{BENCH_BUCKET}/tpcds-bench/parquet/sf{sf}/{t}/*.parquet')")
    n = con.execute(f"SELECT count(*) FROM {t}").fetchone()[0]
    print(f"{t}: {n} rows in {time.time() - t0:.0f} s", flush=True)
con.execute("CHECKPOINT")
con.close()
print(f"loaded sf{sf} in {time.time() - t_all:.0f} s, file {os.path.getsize(path) / 1e9:.1f} GB", flush=True)
