"""Prints the DDL for the ClickHouse baseline: one database per Iceberg namespace with an
IcebergS3 table over each table's location, as its current metadata in Glue records it, plus the
Glue catalog as `glue` for comparison.

The IcebergS3 tables read each table's latest metadata from S3 and, with
`iceberg_metadata_staleness_ms` (users.xml), reuse it for up to 60 s, the bound Lakeserve uses.

Usage: python tables.py | clickhouse-client --multiquery
"""

import boto3

BUCKET = f"lakeserve-bench-{boto3.client('sts').get_caller_identity()['Account']}-usw2"
HTTPS = f"https://{BUCKET}.s3.us-west-2.amazonaws.com/"
S1 = ["customers", "transactions"]
TPCH = ["customer", "lineitem", "nation", "orders", "part", "partsupp", "region", "supplier"]
TABLES = {
    "lakeserve_clickbench": ["hits"],
    **{f"lakeserve_s1_{name}": S1 for name in [
        "1b_date", "1b_date_p1", "1b_date_p8", "1b_id", "1b_id_p1", "1b_id_p8", "1m_date", "1m_id",
    ]},
    "lakeserve_tpch_sf1": TPCH,
    "lakeserve_tpch_sf100": TPCH,
    "lakeserve_tpch_sf1_snappy": ["lineitem"],
    "lakeserve_tpch_sf1_uncompressed": ["lineitem"],
}



def location(glue, database, table):
    """The table's root, from the metadata file Glue points at: a table rewritten under its name
    keeps the files of the namespace it was written in."""
    found = glue.get_table(DatabaseName=database, Name=table)["Table"]["Parameters"]["metadata_location"]
    return found.rsplit("/metadata/", 1)[0].replace(f"s3://{BUCKET}/", HTTPS)


glue = boto3.client("glue", region_name="us-west-2")
print("CREATE DATABASE IF NOT EXISTS glue ENGINE = DataLakeCatalog "
      "SETTINGS catalog_type = 'glue', region = 'us-west-2';")
for database, tables in TABLES.items():
    print(f"CREATE DATABASE IF NOT EXISTS {database};")
    for table in tables:
        print(f"CREATE TABLE IF NOT EXISTS {database}.{table} "
              f"ENGINE = IcebergS3('{location(glue, database, table)}/');")
