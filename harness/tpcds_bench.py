"""TPC-DS runner for the EMBB-113 scale ladder: one engine, a list of parameter seeds, N passes.

  python tpcds_bench.py ENGINE --sf 100 --seeds qual,11 --passes 1 --phase cold --out runs/x.jsonl [--queries q01,q05]

Engines: duckdb (oracle, local Parquet), lakeserve (HTTP /query), clickhouse (HTTP), databricks (SQL connector).
Each statement's wall time is taken in this client, which sits in the same AZ as the engine (Databricks excepted:
its server-side duration is recorded from query history too). Every result is digested (rows sorted, numbers to
6 significant digits) and the first result of each statement is kept in full for cross-engine diffs.
Full-result caches are off in every engine; data caches (block, page, disk) and Lakeserve's hash-join build reuse
stay as each engine ships them.
"""

import argparse
import datetime as dt
import decimal
import hashlib
import json
import os
import pathlib
import re
import sys
import time
import uuid

HERE = pathlib.Path(__file__).resolve().parent
NUM = re.compile(r"^-?\d+(\.\d+)?([eE][-+]?\d+)?$")
TABLES = """call_center catalog_page catalog_returns catalog_sales customer customer_address customer_demographics
date_dim household_demographics income_band inventory item promotion reason ship_mode store store_returns store_sales
time_dim warehouse web_page web_returns web_sales web_site""".split()


def norm(v):
    if v is None:
        return "NULL"
    if isinstance(v, bool):
        return str(v).lower()
    if isinstance(v, (int, float, decimal.Decimal)):
        f = float(v)
        return "0" if f == 0 else f"{f:.6g}"
    if isinstance(v, (dt.date, dt.datetime)):
        return v.isoformat()[:10]
    s = str(v).rstrip()
    if NUM.match(s):
        f = float(s)
        return "0" if f == 0 else f"{f:.6g}"
    return s


def digest(rows):
    lines = sorted("|".join(norm(v) for v in r) for r in rows)
    return hashlib.sha1("\n".join(lines).encode()).hexdigest()[:16], lines


class DuckDB:
    """DUCKDB_STORAGE picks where the tables are:
      parquet  the oracle: views over the dsdgen Parquet copied to /mnt/nvme/pq/sfSF (as published)
      iceberg  the Glue Iceberg tables Lakeserve reads, through the iceberg extension (read only, S3 every first read)
      native   DuckDB's own database file on local NVMe (DUCKDB_DB, default /mnt/nvme/db/tpcds_sfSF.duckdb), loaded
               from the same dsdgen Parquet as ClickHouse's MergeTree tables, opened read only
    DuckDB has no result cache. Its in-memory external file cache (S3 bytes) and buffer pool are what warm means."""

    def __init__(self, a, con=None):
        import duckdb

        self.storage = os.environ.get("DUCKDB_STORAGE", "parquet")
        self.timeout = a.timeout
        if con is not None:
            self.con = con.cursor()
        else:
            config = {"memory_limit": os.environ.get("DUCKDB_MEMORY_LIMIT", "100GB"), "temp_directory": "/mnt/nvme/duck-tmp",
                      "threads": int(os.environ.get("DUCKDB_THREADS", os.cpu_count()))}
            if self.storage == "native":
                path = os.environ.get("DUCKDB_DB", f"/mnt/nvme/db/tpcds_sf{a.sf}.duckdb")
                self.con = duckdb.connect(path, read_only=True, config=config)
            else:
                self.con = duckdb.connect(config=config)
            if self.storage == "iceberg":
                for ext in ("httpfs", "aws", "iceberg"):
                    self.con.execute(f"INSTALL {ext}; LOAD {ext}")
                self.con.execute("CREATE SECRET glue_s3 (TYPE s3, PROVIDER credential_chain, REGION 'us-west-2')")
                stale = os.environ.get("DUCKDB_ICEBERG_STALENESS")
                self.con.execute(f"ATTACH '{os.environ.get('AWS_ACCOUNT_ID', '289473115160')}' AS glue "
                                 f"(TYPE iceberg, ENDPOINT_TYPE glue{f', MAX_TABLE_STALENESS {stale!r}' if stale else ''})")
                self.storage += f" max_table_staleness={stale or 'default'}"
                db = os.environ.get("DUCKDB_GLUE_DB", f"lakeserve_tpcds_bench_sf{a.sf}")
                for t in TABLES:
                    self.con.execute(f"CREATE VIEW memory.main.{t} AS SELECT * FROM glue.{db}.{t}")
            elif self.storage == "parquet":
                for t in TABLES:
                    self.con.execute(f"CREATE VIEW {t} AS SELECT * FROM read_parquet('/mnt/nvme/pq/sf{a.sf}/{t}/*.parquet')")
            if os.environ.get("DUCKDB_NULL_ORDER"):
                self.con.execute(f"SET default_null_order = '{os.environ['DUCKDB_NULL_ORDER']}'")
            if os.environ.get("DUCKDB_SPILL") == "1":
                self.con.execute("SET external_file_cache_spill = true")
        self.root = con if con is not None else self.con
        ver = self.con.execute("select version(), source_id from pragma_version()").fetchone()
        exts = self.con.execute("select extension_name, extension_version from duckdb_extensions() where loaded "
                                "and extension_name in ('iceberg', 'httpfs', 'aws', 'avro') order by 1").fetchall()
        settings = dict(self.con.execute("select name, value from duckdb_settings() where name in "
                                         "('threads', 'memory_limit', 'temp_directory', 'enable_external_file_cache', 'external_file_cache_spill', "
                                         "'max_temp_directory_size')").fetchall())
        self.version = f"{ver[0]} ({ver[1]}) {self.storage} " + " ".join(f"{n}={v}" for n, v in exts) + \
            " " + " ".join(f"{k}={v}" for k, v in sorted(settings.items()))

    def sql(self, q):
        import threading

        timer = threading.Timer(self.timeout, self.con.interrupt)
        timer.start()
        t0 = time.perf_counter()
        try:
            return self.con.execute(q).fetchall()
        except Exception as e:  # noqa: BLE001
            if time.perf_counter() - t0 >= self.timeout - 1:
                raise RuntimeError(f"TIMEOUT after {self.timeout} s: {e}") from e
            raise
        finally:
            timer.cancel()


class Lakeserve:
    """Spark Connect, which returns every row (the HTTP endpoint stops at 10,000)."""

    def __init__(self, a):
        from urllib.parse import quote

        from pyspark.sql import SparkSession

        host = os.environ["LAKESERVE_URL"].split("//")[1].split(":")[0]
        pw = quote(os.environ.get("LAKESERVE_PASSWORD", ""), safe="")
        self.s = SparkSession.builder.remote(f"sc://{host}:15002/;password={pw}").create()
        self.sql("SET lakeserve.reuse.rows = false")
        self.sql(f"USE lakeserve_tpcds_bench_sf{a.sf}")
        self.version = os.environ.get("LAKESERVE_BUILD", "?")

    def sql(self, q):
        return [tuple(r) for r in self.s.sql(q).collect()]


class ClickHouse:
    def __init__(self, a):
        import httpx

        self.c = httpx.Client(base_url=os.environ.get("CLICKHOUSE_URL", "http://127.0.0.1:8123"),
                              timeout=httpx.Timeout(a.timeout + 60, connect=10))
        self.params = {"database": os.environ.get("CH_DATABASE", f"tpcds_sf{a.sf}"), "default_format": "JSONCompact", "use_query_cache": "0",
                       "max_execution_time": str(a.timeout), "join_use_nulls": "1", "union_default_mode": "DISTINCT",
                       "aggregate_functions_null_for_empty": "1", "cast_keep_nullable": "1", "prefer_column_name_to_alias": "1"}
        self.version = self.sql("SELECT version()")[0][0]

    def sql(self, q):
        r = self.c.post("/", params=self.params, content=q.encode())
        if r.status_code != 200:
            raise RuntimeError(r.text[:500])
        return r.json()["data"]


class Databricks:
    def __init__(self, a):
        from databricks import sql as dbsql

        host, path = os.environ["DATABRICKS_SERVER_HOSTNAME"], os.environ["DATABRICKS_HTTP_PATH"]
        if os.environ.get("DATABRICKS_CLIENT_ID"):
            from databricks.sdk.core import Config, oauth_service_principal

            cfg = Config(host=f"https://{host}", client_id=os.environ["DATABRICKS_CLIENT_ID"],
                         client_secret=os.environ["DATABRICKS_CLIENT_SECRET"])
            self.con = dbsql.connect(server_hostname=host, http_path=path,
                                     credentials_provider=lambda: oauth_service_principal(cfg))
        else:
            self.con = dbsql.connect(server_hostname=host, http_path=path, access_token=os.environ["DATABRICKS_TOKEN"])
        self.cur = self.con.cursor()
        self.cur.execute("SET use_cached_result = false")
        self.cur.execute(f"SET STATEMENT_TIMEOUT = {a.timeout}")
        self.cur.execute(f"USE tpcds_bench.sf{a.sf}")
        self.version = "serverless"

    def sql(self, q):
        self.cur.execute(q)
        self.last_id = getattr(self.cur, "query_id", None)
        return self.cur.fetchall()


def main():
    p = argparse.ArgumentParser()
    p.add_argument("engine", choices=["duckdb", "lakeserve", "clickhouse", "databricks"])
    p.add_argument("--sf", type=int, required=True)
    p.add_argument("--seeds", default="qual")
    p.add_argument("--queries")
    p.add_argument("--passes", type=int, default=1)
    p.add_argument("--phase", required=True)
    p.add_argument("--config", default="")
    p.add_argument("--timeout", type=int, default=900)
    p.add_argument("--out", required=True)
    p.add_argument("--keep", default=str(HERE / "answers"))
    p.add_argument("--ping", action="store_true")
    p.add_argument("--name", help="label for the kept results, by default the engine")
    p.add_argument("--protocol", help="phases run one after another in this process, for an embedded engine whose caches "
                   "die with it: 'cold=qual*1;warm=qual*3;fuzz=11,23,37,59*1' (overrides --phase/--seeds/--passes)")
    if "--ping" in sys.argv:
        sys.argv += ["--phase", "ping", "--out", "/dev/null"]
    a = p.parse_args()
    eng = {"duckdb": DuckDB, "lakeserve": Lakeserve, "clickhouse": ClickHouse, "databricks": Databricks}[a.engine](a)
    if a.ping:
        eng.sql("SELECT count(*) FROM store_sales")
        return
    qroot = HERE / "queries" / ("duckdb" if a.engine == "duckdb" else a.engine)
    want = set(a.queries.split(",")) if a.queries else None
    out = open(a.out, "a")
    a.progress = open(a.out + ".progress", "a")
    steps = [(a.phase, a.seeds, a.passes)]
    if a.protocol:
        steps = []
        for part in a.protocol.split(";"):
            phase, rest = part.split("=")
            seeds, passes = rest.split("*")
            steps.append((phase, seeds, int(passes)))
    for a.phase, a.seeds, a.passes in steps:
        run_phase(a, eng, qroot, want, out)


def net_rx():
    """Bytes received on every non-loopback interface: on the DuckDB host that is S3 and Glue traffic."""
    total = 0
    for line in open("/proc/net/dev").readlines()[2:]:
        name, rest = line.split(":", 1)
        if name.strip() != "lo":
            total += int(rest.split()[0])
    return total


def run_phase(a, eng, qroot, want, out):
    for ps in range(a.passes):
        for seed in a.seeds.split(","):
            for f in sorted((qroot / seed).glob("q*.sql")):
                qid = f.stem
                if want and qid not in want and qid.rstrip("ab") not in want:
                    continue
                rec = {"engine": a.engine, "config": a.config, "sf": a.sf, "seed": seed, "q": qid, "pass": ps,
                       "phase": a.phase, "version": eng.version, "ts": time.time()}
                a.progress.write(f"{time.time():.0f} start {a.phase} p{ps} {seed} {qid}\n")
                a.progress.flush()
                rx0 = net_rx()
                t0 = time.perf_counter()
                try:
                    rows = eng.sql(f.read_text())
                    rec["s"] = round(time.perf_counter() - t0, 4)
                    rec["rx_mb"] = round((net_rx() - rx0) / 1e6, 1)
                    rec["rows"] = len(rows)
                    rec["digest"], lines = digest(rows)
                    keep = pathlib.Path(a.keep) / (a.name or a.engine) / f"sf{a.sf}" / seed / f"{qid}.txt"
                    if not keep.exists():
                        keep.parent.mkdir(parents=True, exist_ok=True)
                        keep.write_text("\n".join(lines) + "\n")
                except Exception as e:  # noqa: BLE001
                    rec["s"] = round(time.perf_counter() - t0, 4)
                    rec["error"] = str(e)[:400]
                if getattr(eng, "last_id", None):
                    rec["query_id"] = eng.last_id
                out.write(json.dumps(rec) + "\n")
                out.flush()
                print(f"{a.engine} sf{a.sf} {a.phase} p{ps} {seed} {qid} {rec['s']:.2f}s {rec.get('rows', 'ERR')} {rec.get('error', '')[:120]}", flush=True)


if __name__ == "__main__":
    main()
