#!/usr/bin/env python3
"""ch-load.py SUITE SF [ice|replicated]: ClickHouse tables for one suite at one scale factor, on the node it runs on,
from the Iceberg tables Lakeserve reads (s3://$BUCKET/iceberg/lakeserve_suites_*.db, scripts/data/rewrite_suites.py).

  suites_<suite>_ice_sf<SF>  (suites_clickbench_ice)   IcebergS3 tables over each table's S3 location
  suites_<suite>_sf<SF>      (suites_clickbench)       MergeTree copies on local NVMe, loaded from those Iceberg tables;
                                                        with `replicated`, ReplicatedMergeTree on the `bench` cluster
                                                        (ClickHouse Keeper), loaded once here, every replica checked
  `ice` makes only the Iceberg tables.

MergeTree schemas:
  TPC-H       every column NOT NULL as the specification defines, dates as Date; lineitem ordered by
              (l_shipdate, l_orderkey, l_linenumber) and orders by (o_orderdate, o_orderkey), the order the Iceberg
              files are sorted in; other tables by their primary key
  TPC-DS      primary-key columns NOT NULL, the rest keep their NULLs (TPC-DS data has them); fact tables ordered by their
              date key then primary key, as the Iceberg files are sorted; dimensions by primary key
  ClickBench  ClickBench's own create.sql (pinned commit), unchanged
Prints each table's row count beside the Iceberg source's (TABLES=a,b reloads only those tables after a failed load).
"""
import os
import subprocess
import sys
import urllib.request

SUITE, SF = sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else "1"
ICE_ONLY = len(sys.argv) > 3 and sys.argv[3] == "ice"   # only the Iceberg tables (single node shows no MergeTree)
# replicated: run on one node of the `bench` cluster (ClickHouse Keeper); the MergeTree copies are ReplicatedMergeTree,
# loaded once here, and every replica fetches the same parts, as parallel replicas need.
REPLICATED = len(sys.argv) > 3 and sys.argv[3] == "replicated"
ON = " ON CLUSTER bench" if REPLICATED else ""
ENGINE = "ReplicatedMergeTree('/clickhouse/tables/{database}/{table}', '{replica}')" if REPLICATED else "MergeTree"
S3 = f"https://{os.environ['BUCKET']}.s3.{os.environ.get('REGION', 'us-west-2')}.amazonaws.com/iceberg"
CB_COMMIT = "44da44eb6d8b19a369ef9cf16ef2c12fadd9ca43"
TPCH_KEYS = {"lineitem": ["l_shipdate", "l_orderkey", "l_linenumber"], "orders": ["o_orderdate", "o_orderkey"],
             "customer": ["c_custkey"], "part": ["p_partkey"], "partsupp": ["ps_partkey", "ps_suppkey"],
             "supplier": ["s_suppkey"], "nation": ["n_nationkey"], "region": ["r_regionkey"]}
TPCDS_PK = {"call_center": ["cc_call_center_sk"], "catalog_page": ["cp_catalog_page_sk"],
            "catalog_returns": ["cr_item_sk", "cr_order_number"], "catalog_sales": ["cs_item_sk", "cs_order_number"],
            "customer": ["c_customer_sk"], "customer_address": ["ca_address_sk"], "customer_demographics": ["cd_demo_sk"],
            "date_dim": ["d_date_sk"], "household_demographics": ["hd_demo_sk"], "income_band": ["ib_income_band_sk"],
            "inventory": ["inv_date_sk", "inv_item_sk", "inv_warehouse_sk"], "item": ["i_item_sk"],
            "promotion": ["p_promo_sk"], "reason": ["r_reason_sk"], "ship_mode": ["sm_ship_mode_sk"], "store": ["s_store_sk"],
            "store_returns": ["sr_item_sk", "sr_ticket_number"], "store_sales": ["ss_item_sk", "ss_ticket_number"],
            "time_dim": ["t_time_sk"], "warehouse": ["w_warehouse_sk"], "web_page": ["wp_web_page_sk"],
            "web_returns": ["wr_item_sk", "wr_order_number"], "web_sales": ["ws_item_sk", "ws_order_number"],
            "web_site": ["web_site_sk"]}
TPCDS_DATE = {"store_sales": "ss_sold_date_sk", "catalog_sales": "cs_sold_date_sk", "web_sales": "ws_sold_date_sk",
              "store_returns": "sr_returned_date_sk", "catalog_returns": "cr_returned_date_sk",
              "web_returns": "wr_returned_date_sk"}


def q(sql, fmt=None):
    # insert_deduplicate=0: a ReplicatedMergeTree would otherwise drop an inserted block identical to an earlier one.
    args = ["clickhouse-client", "--s3_allow_server_credentials_in_user_queries=1", "--max_insert_threads=64",
            "--max_threads=64", "--insert_deduplicate=0", "--enable_filesystem_cache=0", "--receive_timeout=86400",
            "--distributed_ddl_task_timeout=7200", "-q", sql]
    return subprocess.run(args, check=True, capture_output=True, text=True).stdout.strip()


def strip_nullable(t):
    return t[len("Nullable("):-1] if t.startswith("Nullable(") else t


def main():
    if SUITE == "clickbench":
        src, ice, mt, tables = "lakeserve_suites_clickbench", "suites_clickbench_ice", "suites_clickbench", ["hits"]
    else:
        src, ice, mt = f"lakeserve_suites_{SUITE}_sf{SF}", f"suites_{SUITE}_ice_sf{SF}", f"suites_{SUITE}_sf{SF}"
        tables = list(TPCH_KEYS if SUITE == "tpch" else TPCDS_PK)
    q(f"CREATE DATABASE IF NOT EXISTS {ice}")
    q(f"CREATE DATABASE IF NOT EXISTS {mt}{ON}")
    # TABLES (comma-separated): load only those (after a failed load); every table is still counted below.
    only = set(os.environ["TABLES"].split(",")) if os.environ.get("TABLES") else None
    for t in tables:
        q(f"CREATE TABLE IF NOT EXISTS {ice}.{t} ENGINE = IcebergS3('{S3}/{src}.db/{t}/')")
        if ICE_ONLY or (only and t not in only):
            continue
        if q(f"EXISTS TABLE {mt}.{t}") == "1":
            q(f"DROP TABLE {mt}.{t}{ON} SYNC")
        if SUITE == "clickbench":
            ddl = urllib.request.urlopen(f"https://raw.githubusercontent.com/ClickHouse/ClickBench/{CB_COMMIT}/clickhouse/create.sql").read().decode()
            ddl = ddl.replace("CREATE OR REPLACE TABLE hits", f"CREATE TABLE {mt}.hits{ON}").replace("CREATE TABLE hits", f"CREATE TABLE {mt}.hits{ON}")
            ddl = ddl.replace("ENGINE = MergeTree", f"ENGINE = {ENGINE}")
            subprocess.run(["clickhouse-client", "--multiquery"], input=ddl, check=True, text=True)
        else:
            cols = [line.split("\t")[:2] for line in q(f"DESCRIBE TABLE {ice}.{t} FORMAT TSV").splitlines()]
            if SUITE == "tpch":
                order, nullable_key = TPCH_KEYS[t], False
                defs = [f"`{c}` {strip_nullable(ty).replace('Date32', 'Date')}" for c, ty in cols]
            else:
                order = ([TPCDS_DATE[t]] if t in TPCDS_DATE else []) + TPCDS_PK[t]
                nullable_key = t in TPCDS_DATE
                defs = [f"`{c}` {strip_nullable(ty) if c in TPCDS_PK[t] else ty}" for c, ty in cols]
            settings = " SETTINGS allow_nullable_key = 1" if nullable_key else ""
            q(f"CREATE TABLE {mt}.{t}{ON} ({', '.join(defs)}) ENGINE = {ENGINE} ORDER BY ({', '.join(order)}){settings}")
        q(f"INSERT INTO {mt}.{t} SELECT * FROM {ice}.{t}")
    while q("SELECT count() FROM system.merges") != "0":
        subprocess.run(["sleep", "10"])
    for t in tables:
        n_ice = q(f"SELECT count() FROM {ice}.{t}")
        if REPLICATED:
            q(f"SYSTEM SYNC REPLICA{ON} {mt}.{t}")
            counts = set(q(f"SELECT count() FROM clusterAllReplicas('bench', {mt}.{t}) GROUP BY hostName()").split())
            n_mt = counts.pop() if len(counts) == 1 else "replicas-differ:" + ",".join(sorted(counts))
        else:
            n_mt = n_ice if ICE_ONLY else q(f"SELECT count() FROM {mt}.{t}")
        print(f"{mt}.{t}\t{n_mt}\t{n_ice}", flush=True)


if __name__ == "__main__":
    main()
