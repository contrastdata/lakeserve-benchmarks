"""suites.py: writes the TPC-H and ClickBench statements each engine runs, one file per statement, where
tpcds_bench.py reads them: queries/generated/{tpch-sf<SF>,clickbench}/<engine>/qual/qNN.sql.

  python harness/suites.py

TPC-H: queries/tpch (Apache DataFusion's benchmark texts, Q15 as a CTE), with Q11's FRACTION set to 0.0001 / SF as the
specification says, so there is one directory per scale factor. The text is the same for every engine but for
Snowflake's interval and substring spellings and Q13's outer-join NULLs on ClickHouse; tables are unqualified (each
engine's session names the database).

ClickBench: its 43 queries as each system's own ClickBench entry has them, fetched from a pinned commit (ClickBench is
CC BY-NC-SA 4.0, so they aren't kept here): `spark` for Lakeserve, `clickhouse` for ClickHouse on MergeTree and on
Iceberg (ClickBench's clickhouse-iceberg entry differs only in the table name), `databricks`, `snowflake`,
`duckdb-iceberg` for DuckDB. Statements
are numbered q00 to q42 as ClickBench numbers them.

TPC-DS statements are kept in queries/tpcds/<engine>/qual (dsqgen's qualification parameters, queries/tpcds/dsqgen).
"""
import pathlib
import re
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "queries" / "generated"
ENGINES = ["lakeserve", "clickhouse", "databricks", "snowflake", "duckdb"]
CLICKBENCH_COMMIT = "44da44eb6d8b19a369ef9cf16ef2c12fadd9ca43"
CLICKBENCH_SYSTEM = {"lakeserve": "spark", "clickhouse": "clickhouse", "databricks": "databricks", "snowflake": "snowflake",
                     "duckdb": "duckdb-iceberg"}


def snowflake_dialect(sql):
    """Spark interval and substring spellings in Snowflake's."""
    sql = re.sub(r"(?i)interval\s+'(\d+)'\s+(year|month|day)s?", r"interval '\1 \2'", sql)
    sql = re.sub(r"(?i)interval\s+(\d+)\s+(year|month|day)s?\b", r"interval '\1 \2'", sql)
    return re.sub(r"(?i)substring\((\w+)\s+from\s+(\d+)\s+for\s+(\d+)\)", r"substring(\1, \2, \3)", sql)


def clickbench(system):
    url = f"https://raw.githubusercontent.com/ClickHouse/ClickBench/{CLICKBENCH_COMMIT}/{system}/queries.sql"
    return [line for line in urllib.request.urlopen(url, timeout=60).read().decode().splitlines() if line.strip()]


def write(suite, engine, name, sql):
    path = OUT / suite / engine / "qual" / f"{name}.sql"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(sql.strip().rstrip(";") + "\n")


def main():
    for sf in (1, 10, 100, 1000):
        for n in range(1, 23):
            sql = (ROOT / "queries" / "tpch" / f"q{n}.sql").read_text().strip().rstrip(";")
            if n == 11:
                sql = sql.replace("0.0001", f"{0.0001 / sf:.10f}")  # FRACTION = 0.0001 / SF
            for engine in ENGINES:
                text = snowflake_dialect(sql) if engine == "snowflake" else sql
                if engine == "clickhouse" and n == 13:
                    text = sql + "\nSETTINGS join_use_nulls = 1"  # SQL-standard NULLs from the outer join
                write(f"tpch-sf{sf}", engine, f"q{n:02d}", text)
    for engine, system in CLICKBENCH_SYSTEM.items():
        lines = clickbench(system)
        assert len(lines) == 43, (system, len(lines))
        for i, sql in enumerate(lines):
            if engine == "snowflake":
                sql = sql.replace("test.public.hits2", "hits")
            write("clickbench", engine, f"q{i:02d}", sql)
    print(f"wrote {sum(1 for _ in OUT.glob('tpch-sf*/*/qual/*.sql'))} TPC-H and "
          f"{sum(1 for _ in OUT.glob('clickbench/*/qual/*.sql'))} ClickBench statement files")


if __name__ == "__main__":
    main()
