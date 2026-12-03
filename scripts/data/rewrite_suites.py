"""rewrite_suites.py SUITE SF...: writes the well-kept Iceberg copy of a suite through a running Lakeserve, the way
rewrite.py does (Lakeserve's own writer, each sorted table written in ranges of its leading sort column
so the ranges in order are the global sort, compute_table_stats for Puffin statistics, every column's checksum compared
with the source), into lakeserve_suites_<suite>_sf<SF> (lakeserve_suites_clickbench).

Sort orders: TPC-H as the reference lakeserve_tpch_sf100 (lineitem l_shipdate, orders o_orderdate; dimensions as
written), ClickBench as the reference hits (CounterID, EventDate), TPC-DS fact tables on their date key. TPC-H tables
take the reference SF100 schema at every scale, so every scale has the same types.

Environment: LAKESERVE (sc://host:15002/;password=...), CHUNK_ROWS (rows per sorted range, default 300000000).
Lakeserve must use the `glue` catalog type (scripts/setup.sh), as rewrite.py requires. BUCKET from scripts/config.env.
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault("CHUNK_ROWS", "300000000")
import rewrite  # scripts/data/rewrite.py
from pyiceberg.catalog import load_catalog
from pyiceberg.table.sorting import SortField, SortOrder
from pyiceberg.transforms import IdentityTransform
from pyspark.sql import SparkSession

TPCH = ["region", "nation", "supplier", "customer", "part", "partsupp", "orders", "lineitem"]
TPCDS_SORT = {"store_sales": "ss_sold_date_sk", "catalog_sales": "cs_sold_date_sk", "web_sales": "ws_sold_date_sk",
              "store_returns": "sr_returned_date_sk", "catalog_returns": "cr_returned_date_sk",
              "web_returns": "wr_returned_date_sk", "inventory": "inv_date_sk"}
TPCDS = """call_center catalog_page catalog_returns catalog_sales customer customer_address customer_demographics
date_dim household_demographics income_band inventory item promotion reason ship_mode store store_returns store_sales
time_dim warehouse web_page web_returns web_sales web_site""".split()
PROPS = {"format-version": "2", "write.parquet.compression-codec": "zstd", "write.target-file-size-bytes": "268435456",
         "write.metadata.delete-after-commit.enabled": "true", "write.metadata.previous-versions-max": "1"}
BUCKET = f"s3://{os.environ['BUCKET']}/iceberg"


def plan(suite, sf):
    """(source table, schema-reference table or None, sort columns) per table name."""
    if suite == "clickbench":
        return {"hits": ("lakeserve_clickbench.hits", None, ["CounterID", "EventDate"])}
    if suite == "tpch":
        src = f"lakeserve_tpch_sf{sf}"
        return {t: (f"{src}.{t}", f"lakeserve_tpch_sf100.{t}",
                    {"lineitem": ["l_shipdate"], "orders": ["o_orderdate"]}.get(t, [])) for t in TPCH}
    src = f"lakeserve_tpcds_sf{sf}" if sf in ("1", "10") else f"lakeserve_tpcds_bench_sf{sf}"
    return {t: (f"{src}.{t}", None, [TPCDS_SORT[t]] if t in TPCDS_SORT else []) for t in TPCDS}


def main():
    suite, scales = sys.argv[1], sys.argv[2:] or ["1"]
    catalog = load_catalog("glue", **{"type": "glue", "glue.region": os.environ.get("REGION", "us-west-2")})
    spark = SparkSession.builder.remote(os.environ["LAKESERVE"]).getOrCreate()
    spark.conf.set("lakeserve.reuse.enabled", "false")
    for sf in scales:
        db = "lakeserve_suites_clickbench" if suite == "clickbench" else f"lakeserve_suites_{suite}_sf{sf}"
        if db not in [n[0] for n in catalog.list_namespaces()]:
            catalog.create_namespace(db)
        only = set(os.environ["TABLES"].split(",")) if os.environ.get("TABLES") else None   # resume a partial rewrite
        for table, (src, ref, sort) in plan(suite, sf).items():
            if only and table not in only:
                continue
            start = time.perf_counter()
            source = catalog.load_table(src)
            schema = catalog.load_table(ref).schema() if ref else source.schema()
            target = f"{db}.{table}"
            if catalog.table_exists(target):
                catalog.drop_table(target)
            order = SortOrder(*[SortField(source_id=schema.find_field(c).field_id, transform=IdentityTransform()) for c in sort])
            props = dict(PROPS, **({"write.distribution-mode": "range"} if sort else {}))
            if suite == "clickbench":
                props.update({k: v for k, v in source.properties.items() if k.startswith("write.")})
            catalog.create_table(target, schema=schema, sort_order=order, location=f"{BUCKET}/{db}.db/{table}", properties=props)
            cols = [f.name for f in schema.fields]
            select = ", ".join(f"CAST(`{c}` AS {t.simpleString()}) AS `{c}`" for c, t in
                               zip(cols, [spark.table(f"glue.{target}").schema[c].dataType for c in cols]))
            view = f"src_{table}"
            spark.sql(f"CREATE OR REPLACE TEMPORARY VIEW {view} AS SELECT {select} FROM glue.{src}").collect()
            rewrite.write(spark, view, f"glue.{target}", sort)
            if sort and len(rewrite.ranges(spark, view, sort[0])) > 1:
                # rewrite.py's ranges (col >= lo AND col < hi) leave out rows whose sort column is NULL, which TPC-DS
                # fact tables have; write them last, as NULLS LAST puts them.
                spark.sql(f"INSERT INTO glue.{target} SELECT * FROM {view} WHERE {sort[0]} IS NULL").collect()
            spark.sql(f"CALL glue.system.compute_table_stats(table => 'glue.{target}')").collect()
            if rewrite.checksums(spark, view, cols) != rewrite.checksums(spark, f"glue.{target}", cols):
                sys.exit(f"{target}: rows differ from {src}")
            print(f"{target}: {time.perf_counter() - start:.0f} s, rows identical, sort {sort or '-'}", flush=True)


if __name__ == "__main__":
    main()
