<p align="center">
  <img src="docs/assets/lakeserve-benchmarks-banner.svg" alt="Contrast Lakeserve Benchmarks" width="100%">
</p>

<h1 align="center">Contrast Lakeserve Benchmarks</h1>

<p align="center">
  TPC-DS and sf1 benchmarks of Lakeserve against ClickHouse, Databricks SQL and Snowflake,<br>
  with every statement, reference answer, raw run and written record.
</p>

<p align="center"><strong>Internal.</strong> Numbers are from November 2026 builds; see each record for exact commits.</p>

<p align="center">
  <a href="#results-at-a-glance">Results</a> ·
  <a href="#records">Records</a> ·
  <a href="#methodology">Methodology</a> ·
  <a href="#repository-layout">Layout</a> ·
  <a href="#rerunning">Rerunning</a>
</p>

---

## Results at a glance

### TPC-DS SF1000

Warm and cold columns are geomeans over the 94 statements every engine answered. Warm sum is the total of the per-statement warm times, and cost is that sum at the hourly price.

| Engine | Hardware | $/h | Warm geomean | Warm sum | Cold geomean | $ per warm suite |
|---|---|--:|--:|--:|--:|--:|
| **Lakeserve** fix1 | 4× m8gd.4xlarge | 3.92 | **2.08 s** | **548 s** | 2.38 s | **$0.60** |
| ClickHouse 26.11.2.4 | 1× m8gd.16xlarge | 3.69 | 2.17 s | 2,955 s | 2.24 s | $3.03 |
| Databricks serverless | Medium, Photon | 16.80 | 3.31 s | 439 s | 3.91 s | $2.05 |
| Databricks serverless | Large, Photon | 28.00 | 2.42 s | 301 s | 3.04 s | $2.34 |
| Databricks serverless | X-Large, Photon | 56.00 | 2.04 s | 242 s | 2.87 s | $3.76 |

Lakeserve keeps scaling with workers. Its SF1000 warm geomean is 2.08 s on 4 workers, 1.18 s on 8 and 0.71 s on 16.

### TPC-DS SF100

| Engine | Warm geomean | Warm sum | Cold geomean |
|---|--:|--:|--:|
| **Lakeserve** fix1, 4 workers | **0.275 s** | **50 s** | 0.455 s |
| ClickHouse | 0.321 s | 204 s | **0.331 s** |
| Databricks M / L / XL | 1.28 / 1.21 / 1.14 s | 144 / 133 / 126 s | 1.72 / 1.60 / 1.64 s |

### Concurrency (BI dashboard mix, matched price)

| Queries per hour at saturation | Lakeserve 4w | ClickHouse |
|---|--:|--:|
| SF100 | **23.6k** | 13.5k |
| SF1000 | **2.7k** | 1.4k |

At 64 users on SF100, p95 latency is 4.6 s on Lakeserve with 16 workers, 18 s with 4 workers, and 44 s on ClickHouse.

### sf1 suites vs Snowflake (EMBB-104)

These are the sf1 standard and heavy suites, with totals in seconds and lower being better.

| Comparison | Standard warm | Heavy warm | Standard fuzzed | Heavy fuzzed |
|---|--:|--:|--:|--:|
| Lakeserve main10 4× m8gd.4xlarge vs Snowflake Large | **28.4** vs 52.2 | **98.0** vs 145.8 | **27.0** vs 49.4 | **95.6** vs 169.2 |
| Lakeserve fix18 4× m8gd.16xlarge vs Snowflake 2XL | **10.2** vs 20.4 | **33.1** vs 39.7 | **10.3** vs 19.2 | **32.7** vs 48.2 |

### Correctness

Every answer is checked against DuckDB 2.0.1 run over the same Parquet.

| Engine | SF100 | SF1000 | Notes |
|---|--:|--:|---|
| Lakeserve (main ca6462de) | 507 / 515 | 300 / 309 | q49 and q54 differ on semantics; q65 is a tie under LIMIT |
| Databricks M / L / XL | 507 / 515 | 300 / 299 / 299 | identical to Lakeserve on q49/q54; L and XL also tie under LIMIT on q18, seed 23 |
| ClickHouse | 403 / 515 | 238 / 309 | 9 statements fail on every seed |

> [!WARNING]
> Lakeserve main at e93bfb87 returns wrong SF1000 q23b answers. Bisection puts the cause in lakeserve#364, so every build on top of it, fix1 included, carries the regression. ca6462de predates it and is correct.

### Where Lakeserve still loses

- **Union-heavy plans (q75, q05) are bound by the coordinator.** Their times stay flat from 4 to 16 workers. The fix is to repartition union branches across workers instead of gathering them on the coordinator.
- **q78 spends about 5× ClickHouse's CPU** in its anti-join aggregations.
- **Small statements such as q22 and q39 are latency-bound** at about 1 s, where ClickHouse takes 0.2–0.3 s.
- **Cold S3 reads trail local NVMe** on cold geomean.

The full gap profile is in [the report](reports/2026-11-26-tpcds-report-lakeserve-gap-profile.md).

> [!NOTE]
> Databricks times are server-side durations from query history. The other engines' times are client wall time, measured from a client in the same AZ. Databricks read managed Delta in us-east-2, Lakeserve read Iceberg on S3 in us-west-2, and ClickHouse read MergeTree on local NVMe. Databricks spend is estimated at list price.

## Records

Each run has a written record in [`reports/`](reports/) giving the question it answers, the exact builds, hardware and prices, settings, per-statement numbers, the correctness check and caveats. [`reports/README.md`](reports/README.md) indexes them all.

| Date | Record |
|---|---|
| 2026-11-27 | [Databricks serverless SQL M/L/XL, SF100 and SF1000](reports/2026-11-27-tpcds-databricks-serverless-ladder.md) |
| 2026-11-26 | [Report: scale ladder, fuzzing, concurrency and gap profile](reports/2026-11-26-tpcds-report-lakeserve-gap-profile.md) |
| 2026-11-26 | [SF1000 ladder: Lakeserve 4/8/16 workers vs ClickHouse](reports/2026-11-26-tpcds-sf1000-ladder-lakeserve-clickhouse.md) |
| 2026-11-26 | [SF100 ladder: Lakeserve 4/8/16 workers vs ClickHouse](reports/2026-11-26-tpcds-sf100-ladder-lakeserve-clickhouse.md) |
| 2026-11-26 | [Ladder on the coordinator-build fix (lakeserve#367)](reports/2026-11-26-tpcds-ladder-fix1-coordinator-builds.md) |
| 2026-11-26 | [SF100 A/B: coordinator join builds cut into stages](reports/2026-11-26-tpcds-sf100-fix1-coordinator-builds-ab.md) |
| 2026-11-26 | [Concurrency/BI throughput and memory](reports/2026-11-26-tpcds-concurrency-bi-lakeserve-clickhouse.md) |
| 2026-11-25 | [TPC-DS SF10: main7 vs fix17 vs main8](reports/2026-11-25-tpcds-sf10-main7-fix17-main8.md) |
| 2026-11-25 | sf1 vs Snowflake and build A/Bs: eleven records, `reports/2026-11-25-sf1-*.md` |

## Methodology

| | |
|---|---|
| **Data** | dsdgen ([gregrahn/tpcds-kit](https://github.com/gregrahn/tpcds-kit)) to Parquet through DuckDB ([`gen.sh`](scripts/infra/gen.sh)), loaded once into each engine. Row counts are checked against the TPC-DS counts on every engine. |
| **Statements** | dsqgen streams for the `qual` parameters and seeds 11, 23, 37 and 59 ([`queries/dsqgen/`](queries/dsqgen/)). [`qsplit.py`](harness/qsplit.py) splits them into 103 statements per seed and translates each into the engine's dialect. Only syntax changes; the parameters and logic are dsqgen's. |
| **Cold** | Every node restarted with block and page caches dropped, then one pass over `qual`. |
| **Warm** | 3 passes at SF100 (median) and 2 at SF1000 (mean), over `qual`. |
| **Fuzzed** | The other seeds, one pass each, so no statement text repeats. |
| **Caches** | Complete-result caches are off everywhere. Data caches and Lakeserve's join-build reuse stay as shipped. |
| **Correctness** | Each result is digested (rows sorted, numbers to 6 significant digits) and the first one is kept in full. [`compare.py`](harness/compare.py) checks every engine against DuckDB, run once with each NULL ordering. |
| **Build pinning** | Every node reports the expected Lakeserve sha256 before each run. A worker-count guard runs before and after each rung; runs hit by Spot evictions were rerun. |

## Repository layout

```text
harness/              runner (tpcds_bench.py), compare, summarize, concurrency and A/B tools
scripts/
  infra/              cluster bring-up, data generation, ClickHouse load, EC2 user-data
  drivers/            ladder, A/B and BI drivers as they were run
  databricks/         REST and Statement Execution helpers, Delta load, ladder, history analysis
  client/             client-host copies of the harness and its q23 and placement probes
queries/<engine>/<seed>/qNN.sql    the statements each engine ran
queries/dsqgen/       raw dsqgen streams
oracle/               DuckDB reference answers (zstd tarballs)
runs/                 raw per-statement JSONL/CSV and logs
  ec2/  c2/  datagen/  databricks/  client/  sf10/
reports/              one Markdown record per run, raw data in reports/raw/
docs/assets/          banner
```

Each engine's full answers (about 1 GB uncompressed) are not committed. The digests in `runs/` and the comparisons in the records cover them.

## Rerunning

The scripts were run from one flat working directory. The runner reads `queries/` from next to itself and keeps its answers in `results/`.

```bash
cp harness/*.py . && mkdir -p res/duckdb_sp
tar --zstd -xf oracle/duckdb_sp-sf100.tar.zst -C res/duckdb_sp
python tpcds_bench.py lakeserve --sf 100 --seeds qual --passes 3 --phase warm --out runs/x.jsonl
python compare.py res duckdb_sp lakeserve 100
```

Endpoints and credentials are read from the environment:

| Engine | Variables |
|---|---|
| Lakeserve | `LAKESERVE_URL`, `LAKESERVE_PASSWORD` |
| ClickHouse | `CLICKHOUSE_URL` |
| Databricks | `DATABRICKS_SERVER_HOSTNAME`, `DATABRICKS_HTTP_PATH`, and either `DATABRICKS_CLIENT_ID` + `DATABRICKS_CLIENT_SECRET` or `DATABRICKS_TOKEN` |

No secrets are committed. [`cluster.sh`](scripts/infra/cluster.sh) keeps the Lakeserve password in AWS Secrets Manager, and [`dbxp.sh`](scripts/databricks/dbxp.sh) reads the Databricks client secret from a git-ignored `.dbxp-secret`.

The datasets are in two S3 locations:

| Location | Contents |
|---|---|
| `s3://lakeserve-bench-289473115160-usw2/tpcds-bench/` | Parquet and Iceberg, us-west-2 |
| `s3://lakeserve-bench-289473115160-use2/tpcds-bench/` | Parquet and Delta, us-east-2 |
