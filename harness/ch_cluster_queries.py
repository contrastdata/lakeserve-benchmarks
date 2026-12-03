"""ch_cluster_queries.py [OUT]: ClickHouse's statements for ClickHouse on Iceberg on 4 nodes, as ClickHouse documents for
a cluster reading a data lake: each statement reads its largest table through the icebergS3Cluster table function, which
spreads that table's files over the nodes of cluster `bench`; the other tables stay the IcebergS3 tables of the
statement's database. Statements ClickHouse rejects that way (FALLBACK) read their tables as Iceberg tables.

Writes OUT (default queries/generated/clickhouse-cluster)/<suite>-sf<SF>/qual/qNN.sql from the statements the other
ClickHouse runs use: queries/tpcds/clickhouse, and queries/generated/{tpch-sf<SF>,clickbench}/clickhouse from
harness/suites.py. BUCKET and REGION (scripts/config.env) name where the Iceberg tables are.
"""
import os
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
S3 = f"https://{os.environ['BUCKET']}.s3.{os.environ.get('REGION', 'us-west-2')}.amazonaws.com/iceberg"
# Largest first: the statement's first of these is the one spread over the nodes.
SIZE_ORDER = {
    "tpch": ["lineitem", "orders", "partsupp", "part", "customer", "supplier", "nation", "region"],
    "tpcds": ["store_sales", "catalog_sales", "web_sales", "inventory", "store_returns", "catalog_returns",
              "web_returns", "customer_demographics", "customer", "customer_address", "item", "date_dim", "time_dim"],
    "clickbench": ["hits"],
}
# Statements ClickHouse 26.11 rejects with icebergS3Cluster ("Correlated subqueries are not supported with remote
# tables", and a few that fail to analyze once rewritten), found with EXPLAIN on every statement: they read their
# tables as Iceberg tables on the coordinating node, as a ClickHouse user would run them.
FALLBACK = {
    "tpch": {"q02", "q04", "q17", "q20", "q21", "q22"},
    "tpcds": {"q01", "q06", "q10", "q14a", "q16", "q30", "q32", "q35", "q41", "q47", "q49", "q57", "q58", "q66", "q69",
              "q75", "q81", "q92", "q94"},
    "clickbench": set(),
}
KEYWORDS = {"where", "group", "order", "join", "inner", "left", "right", "full", "cross", "on", "limit", "union",
            "having", "as", "using", "settings", "window", "qualify", "intersect", "except", "semi", "anti", "any", "all"}


def source(suite, sf):
    if suite == "tpcds":
        return ROOT / "queries" / "tpcds" / "clickhouse" / "qual"
    if suite == "tpch":
        return ROOT / "queries" / "generated" / f"tpch-sf{sf}" / "clickhouse" / "qual"
    return ROOT / "queries" / "generated" / "clickbench" / "clickhouse" / "qual"


def rewrite(sql, suite, sf):
    db = "lakeserve_suites_clickbench" if suite == "clickbench" else f"lakeserve_suites_{suite}_sf{sf}"
    for table in SIZE_ORDER[suite]:
        # a reference to the table in a FROM list or JOIN: after FROM, JOIN or a comma
        m = re.search(rf"(\bfrom\b|\bjoin\b|,)(\s+){table}\b(?!\s*\()", sql, flags=re.IGNORECASE)
        if not m:
            continue
        start, end = m.end(2), m.end()
        func = f"icebergS3Cluster('bench', '{S3}/{db}.db/{table}/')"
        nxt = re.match(r"\s+(\w+)", sql[end:])
        has_alias = nxt and nxt.group(1).lower() not in KEYWORDS
        return sql[:start] + func + ("" if has_alias else f" AS {table}") + sql[end:], table
    return sql, None


def main():
    out = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "queries" / "generated" / "clickhouse-cluster"
    sets = [("clickbench", "1")] + [(s, sf) for s in ("tpch", "tpcds") for sf in ("1", "10", "100", "1000")]
    for suite, sf in sets:
        src = source(suite, sf)
        dst = out / f"{suite}-sf{sf}" / "qual"
        dst.mkdir(parents=True, exist_ok=True)
        missing = []
        for f in sorted(src.glob("*.sql")):
            if f.stem in FALLBACK[suite]:
                (dst / f.name).write_text(f.read_text())
                continue
            sql, table = rewrite(f.read_text(), suite, sf)
            if table is None:
                missing.append(f.stem)
            (dst / f.name).write_text(sql)
        print(f"{suite} sf{sf}: {len(list(dst.glob('*.sql')))} statements" + (f", none rewritten: {missing}" if missing else ""))


if __name__ == "__main__":
    main()
