"""export-parquet.py [SUITE:SF ...]: copies the source Iceberg tables to Parquet in the bucket Databricks and Snowflake
load from (s3://$EXPORT_BUCKET/parquet/<suite>-sf<SF>/<table>/, scripts/dbx.py load and scripts/sf-prep.py), reading
each table's current snapshot through Glue with DuckDB's iceberg extension as the copier."""
import os
import sys
import time

import duckdb

DST = f"s3://{os.environ['EXPORT_BUCKET']}/parquet"
TPCH = "lineitem orders customer partsupp supplier nation region part".split()
TPCDS = """call_center catalog_page catalog_returns catalog_sales customer customer_address customer_demographics
date_dim household_demographics income_band inventory item promotion reason ship_mode store store_returns store_sales
time_dim warehouse web_page web_returns web_sales web_site""".split()
JOBS = sys.argv[1:] or ["clickbench:1"] + [f"{s}:{sf}" for s in ("tpch", "tpcds") for sf in (1, 10, 100, 1000)]

con = duckdb.connect(config={"threads": 16, "memory_limit": "48GB", "temp_directory": "/mnt/nvme/duck-tmp"})
for ext in ("httpfs", "aws", "iceberg"):
    con.execute(f"INSTALL {ext}; LOAD {ext}")
con.execute(f"CREATE SECRET src (TYPE s3, PROVIDER credential_chain, REGION '{os.environ.get('REGION', 'us-west-2')}')")
con.execute(f"CREATE SECRET dst (TYPE s3, PROVIDER credential_chain, REGION '{os.environ.get('EXPORT_REGION', 'us-east-2')}', "
            f"SCOPE 's3://{os.environ['EXPORT_BUCKET']}')")
con.execute(f"ATTACH '{os.environ['AWS_ACCOUNT_ID']}' AS glue (TYPE iceberg, ENDPOINT_TYPE glue)")
for job in JOBS:
    suite, sf = job.split(":")
    if suite == "clickbench":
        db, tables, name = "lakeserve_clickbench", ["hits"], "clickbench"
    elif suite == "tpch":
        db, tables, name = f"lakeserve_tpch_sf{sf}", TPCH, f"tpch-sf{sf}"
    else:
        db = f"lakeserve_tpcds_sf{sf}" if sf in ("1", "10") else f"lakeserve_tpcds_bench_sf{sf}"
        tables, name = TPCDS, f"tpcds-sf{sf}"
    for t in tables:
        t0 = time.time()
        con.execute(f"COPY (SELECT * FROM glue.{db}.{t}) TO '{DST}/{name}/{t}' "
                    "(FORMAT PARQUET, COMPRESSION ZSTD, PER_THREAD_OUTPUT true, FILE_SIZE_BYTES '256MB', OVERWRITE_OR_IGNORE true)")
        n = con.execute(f"SELECT count(*) FROM glue.{db}.{t}").fetchone()[0]
        print(f"{name}.{t} {n} rows {time.time() - t0:.0f}s", flush=True)
