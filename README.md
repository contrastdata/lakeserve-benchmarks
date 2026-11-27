# lakeserve-benchmarks

Benchmarks of Lakeserve against ClickHouse, Databricks SQL serverless and Snowflake: the harness, the TPC-DS statements every engine ran, the DuckDB reference answers, the raw per-statement runs and the written records. Private.

Every number here is also recorded in the Embrasure org drive under `benchmarks/`; `reports/` is a copy of the Lakeserve records from there as of 2026-11-27. When a record and this README disagree, the record wins.

## Headline results (TPC-DS, EMBB-113)

Warm geomean is over the statements every engine answered (94 of 103 for the three-way table). Warm sum is the total of the per-statement warm times. Complete-result caches are off on every engine.

| SF1000 | $/h | warm geomean | warm sum | cold geomean |
|---|---|---|---|---|
| Lakeserve fix1, 4x m8gd.4xlarge | 3.92 | 2.08 s | 548 s | 2.38 s |
| Lakeserve fix1, 16x m8gd.4xlarge | | 0.71 s | | |
| ClickHouse 26.11.2.4, 1x m8gd.16xlarge | 3.69 | 2.17 s | 2955 s | 2.24 s |
| Databricks serverless M (Photon) | 16.80 | 3.31 s | 439 s | 3.91 s |
| Databricks serverless L | 28.00 | 2.42 s | 301 s | 3.04 s |
| Databricks serverless XL | 56.00 | 2.04 s | 242 s | 2.87 s |

| SF100 | warm geomean | warm sum | cold geomean |
|---|---|---|---|
| Lakeserve fix1, 4 workers | 0.275 s | 50 s | 0.455 s |
| ClickHouse | 0.321 s | 204 s | 0.331 s |
| Databricks M / L / XL | 1.28 / 1.21 / 1.14 s | 144 / 133 / 126 s | 1.72 / 1.60 / 1.64 s |

- **Cost per warm SF1000 suite:** Lakeserve about $0.56–0.63, Databricks $2.05 (M), $2.34 (L), $3.76 (XL).
- **Concurrency/BI at matched price:** Lakeserve 4w sustained 23.6k vs ClickHouse 13.5k queries/hour at SF100 and 2.7k vs 1.4k at SF1000.
- **Correctness:** Lakeserve and Databricks match the DuckDB oracle on 507/515 SF100 answers; the exceptions are q49 and q54 (semantics), where both engines return identical answers. At SF1000 the remaining differences are ties under LIMIT (q65, and q18 on one seed for Databricks L/XL). ClickHouse fails 9 statements on every seed.
- **Known gaps:** coordinator-bound UNION plans (q75, q05), per-row CPU on q78, latency on small statements (q22, q39), cold S3 reads. Lakeserve main e93bfb87 returns wrong SF1000 q23b answers, bisected to lakeserve#364.

Databricks numbers are server-side durations from query history; the others are client wall time from a client in the same AZ. Databricks ran on managed Delta in us-east-2; Lakeserve read Iceberg on S3 in us-west-2; ClickHouse read MergeTree on local NVMe. See each record for the exact builds, settings and caveats.

## Protocol

- **Data:** dsdgen (gregrahn/tpcds-kit) to Parquet through DuckDB (`scripts/infra/gen.sh`), loaded once per engine. Row counts checked against the TPC-DS row counts on every engine.
- **Statements:** dsqgen streams for the `qual` parameters plus seeds 11, 23, 37 and 59 (`queries/dsqgen/`), split into 103 statements per seed and translated to each dialect by `harness/qsplit.py`. Only syntax changes between engines.
- **Cold:** every node restarted with block and page caches dropped, then one pass over `qual`.
- **Warm:** 3 passes at SF100 (median), 2 at SF1000 (mean), `qual` parameters.
- **Fuzz:** the other seeds, one pass each, so no statement text repeats.
- **Correctness:** each result is digested (rows sorted, numbers to 6 significant digits) and the first result is kept in full. `harness/compare.py` diffs every engine against DuckDB 2.0.1 over the same Parquet, run once with each NULL ordering.
- **Build pinning:** Lakeserve builds are checked by sha256 on every node before each run, and a worker-count guard runs before and after each rung (Spot evictions were caught and rerun).

## Layout

| Path | What |
|---|---|
| `harness/` | `tpcds_bench.py` (runner for duckdb, lakeserve, clickhouse, databricks), `compare.py`, `summarize.py`, `conc.py` / `conc_an.py` (concurrency/BI), `abn.py` (interleaved A/B of N builds), analysis scripts |
| `scripts/infra/` | cluster bring-up (`cluster.sh`, `start.sh`), data generation, ClickHouse load, EC2 user-data |
| `scripts/drivers/` | the ladder, A/B and BI drivers as they were run |
| `scripts/databricks/` | Premium workspace REST and Statement Execution helpers, Delta load, ladder, query-history and Photon analysis |
| `scripts/client/` | the client-host copies of the harness and its q23/placement probes |
| `queries/<engine>/<seed>/qNN.sql` | the statements each engine ran; `queries/dsqgen/` holds the raw dsqgen streams |
| `oracle/` | DuckDB answers as zstd tarballs, `res/<variant>/sf<N>/<seed>/qNN.txt` once extracted |
| `runs/` | raw per-statement JSONL/CSV and logs: `ec2/` (Lakeserve and ClickHouse ladders), `c2/` (ClickHouse BI), `datagen/` (DuckDB oracle runs), `databricks/`, `client/`, `sf10/` |
| `reports/` | the written records and their `raw/` data, one Markdown file per run; `reports/README.md` is the index |

Per-engine full answers (about 1 GB uncompressed) are not in the repo; the digests in `runs/` and the comparisons in the records cover them.

## Rerunning

The scripts ran from one flat working directory on the Research box, so put `harness/*.py` beside `queries/` (the runner reads `queries/` next to itself and keeps answers in `results/`):

```bash
mkdir -p res/duckdb_sp && tar -C res/duckdb_sp -xf oracle/duckdb_sp-sf100.tar.zst --zstd
python harness/tpcds_bench.py lakeserve --sf 100 --seeds qual --passes 3 --phase warm --out runs/x.jsonl
python harness/compare.py res duckdb_sp lakeserve 100
```

Engine endpoints and credentials come from the environment (`LAKESERVE_URL` / `LAKESERVE_PASSWORD`, `CLICKHOUSE_URL`, `DATABRICKS_SERVER_HOSTNAME` / `DATABRICKS_HTTP_PATH` with `DATABRICKS_CLIENT_ID` / `DATABRICKS_CLIENT_SECRET` or `DATABRICKS_TOKEN`). Nothing secret is committed: `cluster.sh` keeps the Lakeserve password in AWS Secrets Manager and `dbxp.sh` reads the client secret from an ignored `.dbxp-secret` file.

Data lives in `s3://lakeserve-bench-289473115160-usw2/tpcds-bench/` (Parquet and Iceberg, us-west-2) and `s3://lakeserve-bench-289473115160-use2/tpcds-bench/` (Parquet and Delta, us-east-2).
