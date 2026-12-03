"""sf-prep.py [STEP...]: Snowflake's copies of the benchmark tables, laid out as the Iceberg tables the other engines
read: Snowflake-managed Iceberg tables in SNOWFLAKE_DATABASE.ICE, each sorted as the others (TPC-H lineitem on
l_shipdate and orders on o_orderdate, TPC-DS fact tables on their date key, ClickBench on CounterID, EventDate), loaded
in that order and clustered on it. Then one schema of views per suite and scale (S_TPCH_SF100.LINEITEM ->
ICE.TPCH_SF100_LINEITEM, ...) so the statements name plain tables.

  tpch        TPC-H SF=1, 10, 100, 1000 from Snowflake's own SNOWFLAKE_SAMPLE_DATA.TPCH_SF<N> (the same dbgen data)
  tpcds       TPC-DS SF=1, 10, 100, 1000 from the Parquet export (scripts/data/export-parquet.py), through the stage
              SNOWFLAKE_STAGE over s3://$EXPORT_BUCKET/parquet (made with your storage integration)
  clickbench  ClickBench's hits from the same export
  views       the schemas of views, and every table's row count

Runs on SNOWFLAKE_WAREHOUSE, set to Large (harness/sfq.py connects; scripts/config.env).
"""
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "harness"))
from sfq import connect  # noqa: E402

TPCH = ["LINEITEM", "ORDERS", "CUSTOMER", "PART", "PARTSUPP", "SUPPLIER", "NATION", "REGION"]
TPCH_SORT = {"LINEITEM": "L_SHIPDATE", "ORDERS": "O_ORDERDATE"}
TPCDS = """CALL_CENTER CATALOG_PAGE CATALOG_RETURNS CATALOG_SALES CUSTOMER CUSTOMER_ADDRESS CUSTOMER_DEMOGRAPHICS
DATE_DIM HOUSEHOLD_DEMOGRAPHICS INCOME_BAND INVENTORY ITEM PROMOTION REASON SHIP_MODE STORE STORE_RETURNS STORE_SALES
TIME_DIM WAREHOUSE WEB_PAGE WEB_RETURNS WEB_SALES WEB_SITE""".split()
TPCDS_SORT = {"STORE_SALES": "SS_SOLD_DATE_SK", "CATALOG_SALES": "CS_SOLD_DATE_SK", "WEB_SALES": "WS_SOLD_DATE_SK",
              "STORE_RETURNS": "SR_RETURNED_DATE_SK", "CATALOG_RETURNS": "CR_RETURNED_DATE_SK",
              "WEB_RETURNS": "WR_RETURNED_DATE_SK", "INVENTORY": "INV_DATE_SK"}
SCALES = ("1", "10", "100", "1000")
DB = os.environ.get("SNOWFLAKE_DATABASE", "BENCH")
WH = os.environ["SNOWFLAKE_WAREHOUSE"]
STAGE = os.environ.get("SNOWFLAKE_STAGE", f"{DB}.ICE.EXPORT")

cur = connect(warehouse=WH).cursor()


def run(sql):
    t0 = time.time()
    cur.execute(sql)
    print(f"{time.time() - t0:6.0f}s  {' '.join(sql.split())[:110]}", flush=True)
    try:
        return cur.fetchall()
    except Exception:  # noqa: BLE001
        return []


def iceberg(target, select, sort):
    cluster = f" CLUSTER BY ({sort})" if sort else ""
    order = f" ORDER BY {sort}" if sort else ""
    run(f"CREATE OR REPLACE ICEBERG TABLE {target} CATALOG = 'SNOWFLAKE' EXTERNAL_VOLUME = 'SNOWFLAKE_MANAGED'{cluster} "
        f"AS SELECT * FROM ({select}){order}")


def from_export(path, table):
    """A temporary table with the Parquet files' schema, loaded from the export."""
    loc = f"@{STAGE}/{path}/"
    run(f"CREATE OR REPLACE TEMPORARY TABLE LOAD_{table} USING TEMPLATE (SELECT ARRAY_AGG(OBJECT_CONSTRUCT(*)) "
        f"FROM TABLE(INFER_SCHEMA(LOCATION => '{loc}', FILE_FORMAT => '{DB}.ICE.PARQUET')))")
    run(f"COPY INTO LOAD_{table} FROM {loc} FILE_FORMAT = (FORMAT_NAME = '{DB}.ICE.PARQUET') "
        "MATCH_BY_COLUMN_NAME = CASE_INSENSITIVE")
    return f"SELECT * FROM LOAD_{table}"


def main():
    steps = sys.argv[1:] or ["tpch", "tpcds", "clickbench", "views"]
    run(f"ALTER WAREHOUSE {WH} SET WAREHOUSE_SIZE = 'LARGE'")
    run(f"CREATE SCHEMA IF NOT EXISTS {DB}.ICE")
    run(f"USE SCHEMA {DB}.ICE")
    run(f"CREATE FILE FORMAT IF NOT EXISTS {DB}.ICE.PARQUET TYPE = PARQUET")
    if "tpch" in steps:
        for sf in SCALES:
            for t in TPCH:
                iceberg(f"{DB}.ICE.TPCH_SF{sf}_{t}", f"SELECT * FROM SNOWFLAKE_SAMPLE_DATA.TPCH_SF{sf}.{t}", TPCH_SORT.get(t))
    if "tpcds" in steps:
        for sf in SCALES:
            for t in TPCDS:
                iceberg(f"{DB}.ICE.TPCDS_SF{sf}_{t}", from_export(f"tpcds-sf{sf}/{t.lower()}", t), TPCDS_SORT.get(t))
    if "clickbench" in steps:
        iceberg(f"{DB}.ICE.HITS", from_export("clickbench/hits", "HITS"), '"CounterID", "EventDate"')
    if "views" in steps:
        sets = [(f"TPCH_SF{sf}", TPCH) for sf in SCALES] + [(f"TPCDS_SF{sf}", TPCDS) for sf in SCALES] + \
               [("CLICKBENCH", ["HITS"])]
        for name, tables in sets:
            run(f"CREATE SCHEMA IF NOT EXISTS {DB}.S_{name}")
            for t in tables:
                source = f"{DB}.ICE.HITS" if name == "CLICKBENCH" else f"{DB}.ICE.{name}_{t}"
                run(f"CREATE OR REPLACE VIEW {DB}.S_{name}.{t} AS SELECT * FROM {source}")
        for name, tables in sets:
            for t in tables:
                n = run(f"SELECT COUNT(*) FROM {DB}.S_{name}.{t}")[0][0]
                print(f"rows {name}.{t} {n}", flush=True)
    run(f"ALTER WAREHOUSE {WH} SUSPEND")


if __name__ == "__main__":
    main()
