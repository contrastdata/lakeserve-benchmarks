# Results

The measured results of every run, normalized, in three directories. Each written record in
[reports/](../reports) cites the files it was computed from. The raw runs behind them (every
record with its timestamp, memory samples, profiles, the reference answers) are in the raw-data
release: see [raw/README.md](../raw/README.md).

## statements/

One CSV per run, one row per timed execution of a statement. Columns (see
[harness/results.py](../harness/results.py)):

| Column | Meaning |
|---|---|
| `engine`, `version`, `config` | the engine, its build or release, and how it was set up (workers, size, storage) |
| `run` | which repeat or variant of the protocol, where a file holds several |
| `sf` | the TPC-DS scale factor |
| `phase` | `cold`, `warm`, `fuzz` (new parameters each pass), `oracle`, or a run's own label (`validate`, `rep`, `ab-…`) |
| `seed` | the parameter set: `qual`, a dsqgen seed, or `datafusion` for DataFusion's fixed query texts |
| `query`, `pass` | the statement (`q01` … `q99`, `a`/`b` for two-statement templates) and the pass |
| `seconds`, `rows`, `digest` | wall time seen by the client, result rows, and a hash of the sorted result |
| `error` | the error if the statement failed; `seconds` is then the time to fail |
| `cpu_s`, `rx_mb` | server CPU seconds and MB read from object storage, where the run recorded them |

Warm results are reported as the median of the warm passes, cold as the single cold pass and
fuzz as the geometric mean over the seeds; [harness/summarize.py](../harness/summarize.py)
computes all three for any set of files.

## concurrency/

One CSV per many-users run, one row per level: `config`, `sf`, `users`, the length of the
measured window (`measured_s`), statements `completed` in it and `qph`, latency percentiles
(`p50_s`, `p95_s`, `p99_s`, `max_s`), `errors`, `mismatches` (answers that differ from the answer
the run gave most often for the same statement), and the busiest node's `mem_peak_gb`,
`queued_max` and `waited` (admission control). [harness/conc_an.py](../harness/conc_an.py) prints
one.

## reports/

The tables and text a report quotes, as the report's analysis wrote them: per-statement
comparisons (`*-perq.csv`, `*-ladder.csv`), Databricks' client and server time per statement,
profiles and operator sums.

## Which run backs which report

| Report | Results |
|---|---|
| [TPC-DS SF10, main7 / fix17 / main8](../reports/2026-11-25-tpcds-sf10-main7-fix17-main8.md) | `statements/2026-11-25-tpcds-sf10-*` |
| [SF100](../reports/2026-11-26-tpcds-sf100-ladder-lakeserve-clickhouse.md) and [SF1000](../reports/2026-11-26-tpcds-sf1000-ladder-lakeserve-clickhouse.md) ladders, Lakeserve and ClickHouse | `statements/2026-11-26-lakeserve-sf{100,1000}-w*`, `statements/2026-11-26-clickhouse-sf{100,1000}-m8gd16`, the `-validate*` and `-chk` checks; `reports/2026-11-26-tpcds-sf{100,1000}-ladder.csv` |
| [fix1 ladder](../reports/2026-11-26-tpcds-ladder-fix1-coordinator-builds.md) and [fix1 A/B](../reports/2026-11-26-tpcds-sf100-fix1-coordinator-builds-ab.md) | `statements/2026-11-26-lakeserve-sf{100,1000}-fix1-*`, `-ab-*`, `-ab2`, `-q23chk`; `reports/2026-11-26-tpcds-fix1-ladder.csv`, `reports/2026-11-26-tpcds-sf100-fix1-ab.csv` |
| [Many users, Lakeserve and ClickHouse](../reports/2026-11-26-tpcds-concurrency-bi-lakeserve-clickhouse.md) | `concurrency/2026-11-26-bi-conc-*` |
| [Databricks ladder](../reports/2026-11-27-tpcds-databricks-serverless-ladder.md) | `statements/2026-11-27-databricks-*`; `reports/2026-11-27-tpcds-databricks-*` (with server time) |
| [ClickHouse on Iceberg](../reports/2026-11-28-tpcds-clickhouse-on-iceberg.md) | `statements/2026-11-28-tpcds-clickhouse-iceberg-*`, `statements/2026-11-28-aborted-t900-clickhouse-sf1000-iceberg` |
| [Cold fairness](../reports/2026-11-28-tpcds-cold-fairness-nvme-cold.md) | `statements/2026-11-28-tpcds-cold-fairness-lakeserve` |
| [q78 profile](../reports/2026-11-28-tpcds-q78-deep-profile.md) and [q78 drain fix](../reports/2026-11-29-tpcds-q78-drain-fix-ab.md) | `reports/2026-11-28-tpcds-q78-*`, `reports/2026-11-29-tpcds-q78-drain-fix-ab.csv` |
| [Candidate ladder and many users](../reports/2026-11-29-tpcds-candidate-ladder-many-users.md) | `statements/2026-11-29-tpcds-candidate-ladder`, `concurrency/2026-11-29-tpcds-candidate-bi-conc`, `reports/2026-11-29-tpcds-candidate-ladder-perq.csv` |
| [ClickHouse rerun](../reports/2026-11-29-tpcds-clickhouse-rerun-26.11.5.8.md) | `statements/2026-11-29-clickhouse-rerun-*`, `concurrency/2026-11-29-clickhouse-rerun-*`, `reports/2026-11-29-tpcds-clickhouse-rerun-perq.csv` |
| [Databricks rerun](../reports/2026-11-29-tpcds-databricks-serverless-ladder-rerun.md) | `reports/2026-11-29-tpcds-databricks-rerun*.csv` |
| [DuckDB design and smoke](../reports/2026-11-29-tpcds-duckdb-design-and-smoke.md) | `statements/2026-11-29-tpcds-duckdb-smoke`, `concurrency/2026-11-29-tpcds-duckdb-smoke-conc` |
| [DuckDB full](../reports/2026-11-29-tpcds-duckdb-full.md) | `statements/2026-11-29-tpcds-duckdb-full-ladder`, `concurrency/2026-11-29-tpcds-duckdb-full-bi-conc`, `reports/2026-11-29-tpcds-duckdb-full-perq.csv` |
| [Union branches on the workers](../reports/2026-11-29-tpcds-union-to-workers-ab.md) | `reports/2026-11-29-tpcds-union-to-workers-ab.csv` |
| [Main refresh](../reports/2026-11-30-tpcds-main-refresh.md) | `statements/2026-11-30-tpcds-main-refresh`, `reports/2026-11-30-tpcds-main-refresh-perq.csv` |
| Every correctness check | `statements/2026-11-26-duckdb_{nl,sp}-*`: the DuckDB 2.0.1 runs that produced the reference answers, with their digests. The answers themselves are `duckdb_*.tar.zst` in the raw-data release. |

## Adding a run

A runner writes a raw run to `runs/` (ignored by git). Then:

```bash
python harness/normalize.py statements runs/x.jsonl results/statements/DATE-NAME.csv
python harness/normalize.py concurrency runs/conc-x.jsonl results/concurrency/DATE-NAME.csv SF
```

and add the raw file to the raw-data release and its manifest ([raw/README.md](../raw/README.md)).
