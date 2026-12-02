# Reproducing the published results

This file lists, for each headline result in [README.md](README.md), exactly what was run: records, raw files, builds, versions, hardware, prices, data, commands and answer checks. It only states what the records and scripts in this repository say. Where something was not recorded, it says "not recorded". Where a step was manual or its script is not in this repository, the entry has a **Gaps** line. Everything still missing for a full rerun is collected in [Gaps to close before publishing](#gaps-to-close-before-publishing).

The workload here is derived from TPC-DS and is not comparable to published TPC-DS Benchmark results. Lakeserve's own benchmarks and nightly checks live in github.com/contrastdata/lakeserve under `bench/` and `ci/`, and are not covered here.

## Which entry backs which README section

| README section | Entries |
|---|---|
| Scoreboard, row "ClickHouse, on the same Iceberg data in S3" | [E1](#e1-lakeserve-4-workers-tpc-ds-100-gb-and-1-tb-main-as-of-2026-11-30), [E3](#e3-clickhouse-261158-on-its-own-storage-and-on-iceberg-tpc-ds) |
| Scoreboard, row "ClickHouse, on its own storage" | E1, E3, [E6](#e6-many-users-at-once) (many users) |
| Scoreboard, row "Databricks SQL Serverless" | [E2](#e2-lakeserve-8-and-16-workers-and-main-before-the-three-changes-tpc-ds), [E4](#e4-databricks-sql-serverless-medium-large-x-large-tpc-ds) |
| Scoreboard, rows "DuckDB" (both) | E1, [E5](#e5-duckdb-201-tpc-ds), E6 (many users) |
| "What these comparisons looked like before the three changes" | E2, E3, E5 |
| vs ClickHouse | E1, E3; many-users row: E6 |
| vs Databricks | E1, E2, E4 |
| vs DuckDB | E1, E2 (16-worker row), E5; many-users rows: E6 |
| Many users at once | E6 |
| Correctness | [E7](#e7-correctness) |
| Where Lakeserve loses | E1, E2, E3, E4, E5, E6 |
| Known limitations: "Lakeserve still reuses some work" | E1 (reuse-off control pass) |
| Known limitations: "Some numbers are single samples" (385 s and 410 s) | E1, E2 |

## Shared setup (E1–E6)

All entries share this setup. Each entry lists only what differs.

### Data

| Step | What the repo records | Script |
|---|---|---|
| Generate | `dsdgen` from `gregrahn/tpcds-kit`, cloned at whatever HEAD was current (commit **not recorded**), built with the flags in the script, run `$(nproc)`-way parallel. The SF100 record says 16-way. Datagen instance type: **not recorded**. | [scripts/infra/gen.sh](scripts/infra/gen.sh) `SF` (host setup: [scripts/infra/datagen-ud.sh](scripts/infra/datagen-ud.sh)) |
| Convert to Parquet | DuckDB `COPY ... (FORMAT PARQUET, COMPRESSION ZSTD, PER_THREAD_OUTPUT true, FILE_SIZE_BYTES '256MB', ROW_GROUP_SIZE 1048576)`; `rowcounts.txt` written beside the tables. The DuckDB version used for conversion is **not pinned** (`pip install duckdb` in datagen-ud.sh) and **not recorded**. | same script |
| Row counts | store_sales 287,997,024 at SF100 and 2,879,987,999 at SF1000. SF1000 Parquet is 235 GB. Databricks' copy totals 959,037,905 rows (SF100) and 6,347,386,005 (SF1000) over 24 tables. | records E3, E4, [2026-11-26 SF1000 ladder](reports/2026-11-26-tpcds-sf1000-ladder-lakeserve-clickhouse.md) |
| Iceberg | Iceberg v2 in Glue databases `lakeserve_tpcds_bench_sf100` / `_sf1000` (us-west-2), written by Spark 4.1.4 / Iceberg 1.12 CTAS, ZSTD, 256 MB target files, unpartitioned. `cluster.sh launch` creates the Glue database named by `GLUE_DB` (default `lakeserve_tpcds_bench_sf100`) if it is missing. | [scripts/infra/ice.sh](scripts/infra/ice.sh) `SF`. It calls `spark.sh` and `tpcds.sql`, which are **not in this repo**. |
| ClickHouse MergeTree | `ORDER BY` each table's TPC-DS primary key, `allow_nullable_key=1`, loaded from the Parquet; the script waits for merges. | [scripts/infra/ch-load.sh](scripts/infra/ch-load.sh) `SF` |
| DuckDB native | `CREATE OR REPLACE TABLE t AS SELECT * FROM read_parquet(...)`, no sort, no keys, then `CHECKPOINT`. | [scripts/duckdb/load_native.py](scripts/duckdb/load_native.py) `SF` |
| Databricks Delta | Parquet copied to us-east-2, then plain CTAS, `ANALYZE ... FOR ALL COLUMNS`, predictive optimization disabled, row counts checked. | [scripts/databricks/s3copy-sf1000.sh](scripts/databricks/s3copy-sf1000.sh), [scripts/databricks/dbx-load.sh](scripts/databricks/dbx-load.sh) `SF WAREHOUSE_ID` |

**Where it lives:** private S3 buckets in us-west-2 (Parquet, Iceberg) and us-east-2 (Parquet copy, Delta). To rerun, regenerate with gen.sh and ice.sh into your own bucket and Glue databases. Every script above hard-codes the original bucket and must be edited.

**Gaps:**
- The tpcds-kit commit and the converting DuckDB version are not pinned.
- `spark.sh` and `tpcds.sql` (the Iceberg CTAS) are missing.
- There is no script for the SF100 us-east-2 copy (only SF1000), or for creating the Databricks catalog and schemas.

### Queries

- dsqgen output for the qualification set and seeds 11, 23, 37 and 59 is in [queries/dsqgen/](queries/dsqgen/)`<set>/query_0.sql`. The 2026-11-26 SF100 record says it used the netezza dialect.
- [harness/qsplit.py](harness/qsplit.py) splits it into one file per statement, in each engine's syntax: `python qsplit.py queries/dsqgen queries`. This writes `queries/<engine>/<set>/qNN.sql` for lakeserve, databricks, clickhouse and duckdb, 103 statements per set.
- Parameter sets: 100 GB runs use qual + 11, 23, 37, 59; 1 TB runs use qual + 11, 23.
- "94" is the set ClickHouse answers: the 103 minus q14a, q33, q47, q56, q57, q58, q60, q71 and q75.

**Gaps:** the dsqgen command line (template directory, dialect flag, how "seed" was passed, scale argument) is not recorded.

### Reference answers (oracle)

- DuckDB 2.0.1 over the Parquet files, on an i8g.4xlarge (per the 2026-11-26 SF1000 ladder record). It ran twice:
  - `duckdb_sp`, with Spark's NULL order: the reference for Lakeserve and Databricks;
  - `duckdb_nl`, with NULLS LAST: the reference for ClickHouse and DuckDB.
- Archives: [oracle/duckdb_sp-sf100.tar.zst](oracle/duckdb_sp-sf100.tar.zst), [oracle/duckdb_sp-sf1000.tar.zst](oracle/duckdb_sp-sf1000.tar.zst), [oracle/duckdb_nl-sf100-sf1000.tar.zst](oracle/duckdb_nl-sf100-sf1000.tar.zst).
- Run logs: [runs/datagen/](runs/datagen/) (`duckdb_{sp,nl}-sf{100,1000}[-fuzz].{jsonl,log}`, rows with `"phase": "oracle"`).
- Harness path: `tpcds_bench.py duckdb` with `DUCKDB_STORAGE=parquet` (the default), reading `/mnt/nvme/pq/sf<SF>/`. `DUCKDB_NULL_ORDER` sets the NULL order.

**Gaps:** the exact oracle command lines and the `DUCKDB_NULL_ORDER` value used for each archive are not recorded.

### Harness

- **Runner:** [harness/tpcds_bench.py](harness/tpcds_bench.py). It times each statement on the client, digests every answer, and keeps the first answer of each statement under `--keep`.
  - Lakeserve sessions run `SET lakeserve.reuse.rows = false`.
  - ClickHouse requests send `use_query_cache=0`, `join_use_nulls=1`, `union_default_mode=DISTINCT`, `aggregate_functions_null_for_empty=1`, `cast_keep_nullable=1`, `prefer_column_name_to_alias=1` and `max_execution_time` equal to the timeout.
- **Answer check:** [harness/compare.py](harness/compare.py) `RESULTS_ROOT REF ENGINE SF`. An answer matches if it is equal, or if every number is within a relative 1e-4.
- **Ladder protocol (cold → warm → fuzz):** [scripts/drivers/ladder.sh](scripts/drivers/ladder.sh) `ENGINE SF CONFIG [STEPS]`, with `WARM_PASSES`, `FUZZ_SEEDS` and `TIMEOUT`. It issues, per step:
  ```
  python tpcds_bench.py ENGINE --sf SF --config CONFIG --timeout TIMEOUT --out runs/ENGINE-sfSF-CONFIG.jsonl --phase cold --seeds qual --passes 1
  python tpcds_bench.py ENGINE --sf SF --config CONFIG --timeout TIMEOUT --out ... --phase warm --seeds qual --passes WARM_PASSES
  python tpcds_bench.py ENGINE --sf SF --config CONFIG --timeout TIMEOUT --out ... --phase fuzz --seeds FUZZ_SEEDS --passes 1
  ```
  SF100 uses the defaults (`WARM_PASSES=3`, `FUZZ_SEEDS=11,23,37,59`, `TIMEOUT=900`). SF1000 uses `WARM_PASSES=2 FUZZ_SEEDS=11,23 TIMEOUT=1800`, as in [scripts/drivers/fixladder.sh](scripts/drivers/fixladder.sh) and [scripts/client/ch1000.sh](scripts/client/ch1000.sh).
- **Statistics:**
  - typical = geometric mean over the 94 statements;
  - suite = sum over the 94;
  - warm = per-statement median of the warm passes;
  - fuzz = per-statement geometric mean over seeds;
  - cost = suite seconds × hourly price.

  [harness/summarize.py](harness/summarize.py) computes the geometric means.

**Gaps:**
- Per-run copies of the harness were not committed. The 2026-11-29 ClickHouse record says the `tpcds_bench.py` it used (sha256 `f1eb36f1…14306`) was identical to `harness/tpcds_bench.py`. The file in this repo now has sha256 `575f27b7…460d7f`, so the harness changed afterwards.
- `harness/` and `scripts/client/` each hold a different version of `tpcds_bench.py` and of `conc.py`.
- The script that turns the per-statement CSVs into the README figures (ratios, "without its 3 slowest", costs) is not in the repo.

### Lakeserve cluster

- **Cluster:** [scripts/infra/cluster.sh](scripts/infra/cluster.sh) launches, grows and terminates it, and switches builds (`launch`, `grow`, `publish NAME BINARY`, `use NAME`, `status`, `env`, `terminate`). It resolves the current Ubuntu 24.04 arm64 AMI at launch time.
- **Node settings** written by cluster.sh:
  - the Glue Iceberg REST catalog as the default catalog;
  - `LAKESERVE_BLOCK_CACHE__DISK__PATH=/mnt/nvme/cache`, with `LAKESERVE_BLOCK_CACHE__DISK__SIZE` at 60% of the NVMe volume;
  - `LAKESERVE_MEMORY__FRACTION=0.85`.
- **Client:** connects over Spark Connect on port 15002 (`LAKESERVE_URL`, `LAKESERVE_PASSWORD`). Host setup is [scripts/infra/client-ud.sh](scripts/infra/client-ud.sh). That script does not install pyspark, and the pyspark version is **not recorded**.
- **Build** (as recorded for E1 and E2): `cargo build --locked --profile fast-release -p lakeserve`, from GitHub tarballs (`git archive`) of the three exact commits placed side by side (`lakeserve/`, `datafusion/`, `arrow-rs/`). Rust 1.99.0, aarch64, on an m8gd.8xlarge. Before each run, every node's binary was checked with `sha256sum`.
- **Source repositories:** github.com/contrastdata/lakeserve, contrastdata/datafusion and contrastdata/arrow-rs. **All three are currently private.**

**Gaps:**
- No script performs the build. [scripts/infra/main13-userdata.sh](scripts/infra/main13-userdata.sh) builds an older commit from a private tarball.
- The binaries are only in a private bucket.
- **Open item:** a reader must be able to obtain the source of every benchmarked commit. How to provide it has not been decided.

### Prices used

| Item | $/h | Basis |
|---|--:|---|
| m8gd.xlarge | 0.23064 | AWS on-demand list, us-west-2 (records) |
| m8gd.4xlarge | 0.92256 | same |
| m8gd.8xlarge (build host) | 1.84512 | same |
| m8gd.16xlarge | 3.69 (3.69024) | same |
| m8gd.48xlarge | 11.07 (11.07072) | same |
| Lakeserve 4 / 8 / 16 workers + m8gd.xlarge coordinator | 3.92 / 7.61 / 15.00 | sum of the above |
| Databricks Serverless Medium / Large / X-Large | 16.80 / 28 / 56 | $0.70 per DBU × 24 / 40 / 80 DBU/h |

Lakeserve workers and the m8gd.48xlarge ran as Spot where noted, but every price is the on-demand list price.

---

## E1. Lakeserve 4 workers, TPC-DS 100 GB and 1 TB (main as of 2026-11-30)

**Backs:**
- the "Lakeserve, 4 workers" row in the ClickHouse, Databricks and DuckDB TPC-DS tables (1.81 s / 410 s / $0.45 at 1 TB; 0.246 s / 44.2 s / $0.048 at 100 GB; the new-parameters and both cold columns);
- the Lakeserve side of the Scoreboard rows for ClickHouse and DuckDB;
- the Lakeserve per-query times in "Biggest differences at 1 TB" and "Where ClickHouse wins";
- the reuse-off control figures in Known limitations (0.246 → 0.253 s, 1.812 → 1.806 s);
- the Lakeserve row and the q23b warning in Correctness.

| | |
|---|---|
| Record | [reports/2026-11-30-tpcds-main-refresh.md](reports/2026-11-30-tpcds-main-refresh.md) |
| Raw | [reports/raw/2026-11-30-tpcds-main-refresh-perq.csv](reports/raw/2026-11-30-tpcds-main-refresh-perq.csv) (columns `cand_*` = this run), [reports/raw/2026-11-30-tpcds-main-refresh.jsonl](reports/raw/2026-11-30-tpcds-main-refresh.jsonl) (every timed statement, field `run`). Nothing in `runs/`. |
| Lakeserve | `4de1fb93cf4d6479614b8c5f640a1af194874fba` (main, #370) |
| DataFusion fork | `540b93a448b7eed0bb6f57ada47c0bd701e724d6` (branch `lakeserve`) |
| arrow-rs fork | `7d1954ae4e063c12ce189c8600d9df315e6a89b2` (branch `lakeserve`) |
| Profile, toolchain | fast-release, aarch64, Rust 1.99.0 |
| Binary sha256 | `67239a55dfe03de96c4096d7407b07f68442ceaa3fd5004c811bf9a6245e2c34` |
| Settings | `lakeserve.reuse.rows=false` on every session (set by the harness). Block cache and join-build reuse as shipped. Reuse-off control pass: `lakeserve.reuse.enabled=false`. Node settings: see [Lakeserve cluster](#lakeserve-cluster). |
| Hardware | us-west-2. Coordinator m8gd.xlarge on-demand, 4 × m8gd.4xlarge workers on Spot (no reclaim), client m8gd.xlarge on-demand in the same subnet. Priced at $3.92/h on-demand. |
| Data | Glue `lakeserve_tpcds_bench_sf100` / `_sf1000`, Iceberg v2 ([Data](#data)) |
| Timeouts | 900 s at SF100, 1800 s at SF1000 |

**Commands, in run order** (SF1000 first, then SF100; each step on the same cluster):
1. **Cold, first read from S3:** stop every node, wipe the block cache, drop the page cache, start, one `qual` pass.
2. **Warm:** 2 passes (SF1000) or 3 (SF100); median per statement.
3. **Fuzz:** one pass per seed (11, 23 at SF1000; 11, 23, 37, 59 at SF100), same processes.
4. **Cold, data on local disk:** stop, keep the block cache, drop the page cache, start, one `qual` pass.
5. **Reuse off:** one warm pass with `lakeserve.reuse.enabled=false`.
6. **Repeats:** alternating repeats of the flagged statements, in sessions main, pub, no119, no103 × 2 (SF1000) or main, pub × 2 (SF100). Each session ran 4 passes; pass 0 was dropped and the median of the remaining 6 runs kept.

Steps 1–3 match [scripts/drivers/ladder.sh](scripts/drivers/ladder.sh) with the SF settings in [Harness](#harness). S3 and block-cache counters were scraped from every node before and after each step.

**Answers:** first answer of every statement in every protocol, compared with the DuckDB oracle accepting either NULL order (`oracle_check.py`), and with the 2026-11-29 published build by row digest.

**Gaps:**
- The run used `kit/drive.sh`, `rung.sh`, `analyze.py`, `repan.py`, `mkraw.py` and `oracle_check.py` from an internal host. None is in this repo.
- Steps 4–6 and the counter scrapes are not in any script here.
- The harness has no option that sets `lakeserve.reuse.enabled=false`, and how step 5 set it is not recorded.
- [harness/compare.py](harness/compare.py) checks one NULL order only, so it cannot reproduce the "either NULL order" rule.
- The kept answers are not in this repo.
- The record cites `2026-11-30-tpcds-catalog-revalidate-ab.md`, which is not in `reports/`.

---

## E2. Lakeserve 8 and 16 workers, and main before the three changes (TPC-DS)

**Backs:**
- the Lakeserve 8- and 16-worker rows in the Databricks tables (1 TB: 1.07 / 0.643 s, 207 / 123 s; 100 GB: 0.183 / 0.150 s, 29.1 / 22.3 s; the new-parameters and cold columns);
- the Lakeserve side of the Databricks Scoreboard row;
- the Lakeserve 16-worker row in "DuckDB on a bigger machine";
- the q75/q05/q78 figures in "Where Lakeserve loses";
- the q23b 16-worker time in Correctness;
- the first two rows of "What these comparisons looked like before the three changes": with the three changes, 0.253 s / 43.9 s / 1.84 s / 385 s; before them, 0.289 s / 63.1 s / 2.44 s / 825 s.

| | Candidate (8 and 16 workers; first row of the "before" table) | Main before the changes ("before" table) |
|---|---|---|
| Record | [reports/2026-11-29-tpcds-candidate-ladder-many-users.md](reports/2026-11-29-tpcds-candidate-ladder-many-users.md) | [reports/2026-11-28-tpcds-cold-fairness-nvme-cold.md](reports/2026-11-28-tpcds-cold-fairness-nvme-cold.md), row "main (c) warm" |
| Raw | [reports/raw/2026-11-29-tpcds-candidate-ladder.jsonl](reports/raw/2026-11-29-tpcds-candidate-ladder.jsonl), [reports/raw/2026-11-29-tpcds-candidate-ladder-perq.csv](reports/raw/2026-11-29-tpcds-candidate-ladder-perq.csv) | [reports/raw/2026-11-28-tpcds-cold-fairness-lakeserve.jsonl](reports/raw/2026-11-28-tpcds-cold-fairness-lakeserve.jsonl), [reports/raw/2026-11-28-tpcds-cold-fairness-counters.txt](reports/raw/2026-11-28-tpcds-cold-fairness-counters.txt) |
| Lakeserve | `d096787403a1` (**12 characters only**; head of lakeserve#368, contains main e93bfb87 and #367 head 2bb9d68d) | `e93bfb877759d097da2a5b7d4b6f6ef04875f9f6` (full SHA as given in [reports/2026-11-28-tpcds-q78-deep-profile.md](reports/2026-11-28-tpcds-q78-deep-profile.md)) |
| DataFusion fork | `919bb6aee946` (**12 characters only**; datafusion#126) | `7473479b8c075b9ce8c0b378d31f4e580cc4ec98` (same source) |
| arrow-rs fork | `7d1954ae4e06` (recorded as 12 characters; the same commit as E1's `7d1954ae4e063c12ce189c8600d9df315e6a89b2`, branch `lakeserve`) | `7d1954ae4e063c12ce189c8600d9df315e6a89b2` |
| Profile | fast-release, aarch64, Rust 1.99.0 | fast-release, aarch64 |
| Binary sha256 | `09d8decfb2a9acd3de57dceace84789f7374ee6ed3afd309c741530ac6207494` | `6ee45d532163cb7101f55be2149aebf292de6c42087a3ef4c3b0fcbb50b97932` |
| Pre-run check | `cargo test --locked -j 3 -p lakeserve-distributed` (412 passed) | not recorded |
| Settings | as E1 | as E1 |
| Hardware | us-west-2. m8gd.xlarge coordinator on-demand + 4, 8 or 16 m8gd.4xlarge Spot workers; m8gd.xlarge client. $3.92 / $7.61 / $15.00 per hour. | 4 workers, as E1 |

**Commands (candidate, in run order):**
1. 4 workers: SF1000 rung, SF100 rung, many users at SF100, many users at SF1000, repeats.
2. Grow to 8: SF1000 rung, SF100 rung.
3. Grow to 16: SF1000 rung, SF100 rung, many users at SF100 and SF1000, repeats.
4. Shrink to 8: repeats.

Each rung is E1 steps 1–4; step 5 (reuse off) ran at 4 workers only. Repeats alternate cand, fix1, cand, fix1, with 4 passes per round, pass 0 dropped and the median of 6 kept.

**Commands (main before the changes):** for each build and scale factor, S3-cold, then warm, then NVMe-cold (record section "2. Fair protocol").

**Answers:** as E1: the oracle with either NULL order, plus digest stability across protocols.

**Gaps:**
- The drivers used (`rung.sh`, `drive*.sh`, `analyze.py`, `oracle_check.py`, `repan.py`) are in a private S3 tarball, not in this repo.
- The worker-count guard and the grow/shrink sequence exist here only in an older form: [scripts/drivers/fixladder.sh](scripts/drivers/fixladder.sh) and [scripts/drivers/rungs.sh](scripts/drivers/rungs.sh).
- No file in the repo gives the full SHAs of the candidate Lakeserve commit or its DataFusion fork commit.

---

## E3. ClickHouse 26.11.5.8 on its own storage and on Iceberg (TPC-DS)

**Backs:**
- Scoreboard rows 1–2 (ClickHouse side);
- every ClickHouse row in "vs ClickHouse" (1 TB: MergeTree 2.18 s / 3,144 s and Iceberg 3.19 s / 4,845 s; 100 GB: 0.338 s / 216 s and 0.448 s / 195 s; the cold and new-parameters columns);
- "Biggest differences at 1 TB", "Where ClickHouse wins" and the "without its N slowest" table;
- the ClickHouse rows of the "before" table;
- the ClickHouse rows of Correctness.

| | |
|---|---|
| Record | [reports/2026-11-29-tpcds-clickhouse-rerun-26.11.5.8.md](reports/2026-11-29-tpcds-clickhouse-rerun-26.11.5.8.md) |
| Raw | [reports/raw/2026-11-29-tpcds-clickhouse-rerun-perq.csv](reports/raw/2026-11-29-tpcds-clickhouse-rerun-perq.csv); [reports/raw/2026-11-29-tpcds-clickhouse-rerun.tgz](reports/raw/2026-11-29-tpcds-clickhouse-rerun.tgz) (ladder jsonl per mode and scale factor, counters, many-users jsonl, version A/B, logs, part listings) |
| Earlier published runs (superseded, reproduced within ±5%) | ClickHouse 26.11.2.4 MergeTree: [runs/client/](runs/client/) `clickhouse-sf100-m8gd16.jsonl`, `clickhouse-sf1000-m8gd16.jsonl`, `ladder-ch*.log`. ClickHouse 26.11.4.11 on Iceberg: [runs/clickhouse-iceberg/](runs/clickhouse-iceberg/) and [reports/2026-11-28-tpcds-clickhouse-on-iceberg.md](reports/2026-11-28-tpcds-clickhouse-on-iceberg.md). |
| Version | ClickHouse 26.11.5.8 from the official apt `stable` channel, pinned with `apt-get install clickhouse-{common-static,server,client}=26.11.5.8`. `SELECT version()` is recorded on every row. |
| Session settings | see [Harness](#harness) (`use_query_cache=0` plus the five standard-SQL settings), `max_memory_usage=0` |
| Iceberg server only | filesystem cache `s3_cache` on the NVMe RAID, `max_size` 2000 GiB, `enable_filesystem_cache=1`, `iceberg_metadata_staleness_ms=60000`, `s3_allow_server_credentials_in_user_queries=1` ([scripts/infra/ch-ice-ud.sh](scripts/infra/ch-ice-ud.sh)) |
| MergeTree server | [scripts/infra/ch-ud.sh](scripts/infra/ch-ud.sh): RAID0 of the NVMe disks at `/var/lib/clickhouse` |
| Hardware | us-west-2a, on-demand. One m8gd.16xlarge per mode (64 vCPU, 256 GB, 2 NVMe in RAID0), $3.69/h. One m8gd.xlarge client per server, over HTTP, one statement at a time. |
| Data | MergeTree: [scripts/infra/ch-load.sh](scripts/infra/ch-load.sh) (SF100 2.6 min, 36.5 GB; SF1000 38 min, 357.4 GB). Iceberg: `IcebergS3` tables over Lakeserve's Iceberg tables, created from `ice-ddl.sql`. |

**Commands, in run order (per server):**
- **MergeTree:**
  1. `ch-load.sh 100`.
  2. SF100: cold (restart + page-cache drop), warm × 3, fuzz 11/23/37/59, then many users at 1/16/32/64.
  3. `ch-load.sh 1000`.
  4. SF1000: cold, warm × 2, fuzz 11/23, then many users at 1/16/32.
- **Iceberg:**
  1. SF100: S3-cold (cache wiped), warm × 3, fuzz × 4, then local-cold (cache kept; waits until `system.filesystem_cache` stops growing).
  2. SF1000: the same, with warm × 2 and fuzz 11/23.
- **Timeouts:** 900 s at SF100, 1800 s at SF1000.
- **Many users:** [harness/conc.py](harness/conc.py) `clickhouse`, 60 s warm-up and 300 s measured per level.
- **Version A/B** after the runs: 26.11.5.8 → 26.11.2.4 → 26.11.5.8 on the MergeTree box.

The closest scripted forms in this repo:
- MergeTree: `./ladder.sh clickhouse 100 m8gd16` and `WARM_PASSES=2 FUZZ_SEEDS=11,23 TIMEOUT=1800 ./ladder.sh clickhouse 1000 m8gd16` ([scripts/client/ch1000.sh](scripts/client/ch1000.sh)).
- Iceberg: `CH_DATABASE=tpcds_ice_sf100 ./ladder.sh clickhouse 100 iceberg cold,warm,fuzz` and `CH_DATABASE=tpcds_ice_sf1000 WARM_PASSES=2 FUZZ_SEEDS=11,23 ./ladder.sh clickhouse 1000 iceberg cold,warm,fuzz` ([scripts/drivers/chice.sh](scripts/drivers/chice.sh)).

**Answers:** `python compare.py res duckdb_nl <engine> SF` against the NULLS LAST oracle, on the first answer of each statement and seed.

**Gaps:**
- The rerun used `chladder.sh` (ladder.sh plus the keep-cache reset and counter snapshots), `chcounters.py`, `mt-run.sh`, `ab.sh`, `analyze.py`, `counters.py`, `perq.py`, `ud-*.sh` and `ice-ddl.sql`. None of them is in this repo.
- The setup scripts install whatever `stable` is current. The 26.11.5.8 pin and the A/B version switch were manual.
- `chice.sh` sets no `TIMEOUT`, so it would run SF1000 at 900 s, not the 1800 s that was used.
- The exact `conc.py` command line is not recorded.
- The full answers are on an internal host.

---

## E4. Databricks SQL Serverless Medium, Large, X-Large (TPC-DS)

**Backs:**
- Scoreboard row 3 (Databricks side);
- the Databricks rows and the "Where Databricks wins" figures in "vs Databricks" (1 TB: M 3.43 s / 450 s, L 2.44 / 303, XL 2.04 / 243; 100 GB: M 1.22 / 137, L 1.19 / 133, XL 1.13 / 124; the new-parameters and cold columns);
- the Databricks row of Correctness.

| | |
|---|---|
| Record | [reports/2026-11-29-tpcds-databricks-serverless-ladder-rerun.md](reports/2026-11-29-tpcds-databricks-serverless-ladder-rerun.md) (second sample). First sample: [reports/2026-11-27-tpcds-databricks-serverless-ladder.md](reports/2026-11-27-tpcds-databricks-serverless-ladder.md). |
| Raw | [reports/raw/2026-11-29-tpcds-databricks-rerun.csv](reports/raw/2026-11-29-tpcds-databricks-rerun.csv), [reports/raw/2026-11-29-tpcds-databricks-rerun-summary.csv](reports/raw/2026-11-29-tpcds-databricks-rerun-summary.csv), [reports/raw/2026-11-29-tpcds-databricks-rerun-deltas.csv](reports/raw/2026-11-29-tpcds-databricks-rerun-deltas.csv). First sample: [runs/databricks/](runs/databricks/) (bench jsonl, CSV and query history per size), [runs/logs/](runs/logs/) `dbx-*.log`, and [reports/raw/](reports/raw/) `2026-11-27-tpcds-databricks-*.csv`. |
| Version | dbsql 2026.46. u_build_hash `977caddbb1f5c46019706353401a32b8cbbd0466`, r_build_hash `f4d566620bd900e1856140b34f3a97cd992e1aac` (from `current_version()`). Photon is always on. |
| Warehouses | Serverless PRO, 1 cluster (min = max = 1), 5-minute auto-stop, spot policy COST_OPTIMIZED. Medium 24 DBU/h, Large 40, X-Large 80. Premium workspace, Unity Catalog, AWS us-east-2. |
| Settings | `SET use_cached_result = false` per session; `result_from_cache = false` was checked on all 4,017 timed statements. Disk cache as shipped. `STATEMENT_TIMEOUT` 900 s. |
| Client | m8g.large in us-east-2a, Ubuntu 24.04 arm64. databricks-sql-connector 4.10.0, databricks-sdk 0.171.0, no pyarrow, OAuth M2M service principal. |
| Statistic | server-side `total_time_ms` from query history ([scripts/databricks/dbx_hist.py](scripts/databricks/dbx_hist.py), [scripts/databricks/dbx_srv.py](scripts/databricks/dbx_srv.py)) |
| Prices | $0.70 per DBU, list price: $16.80 / $28 / $56 per hour |
| Data | managed Delta `tpcds_bench.sf100` / `sf1000`, built 2026-11-27 by [scripts/databricks/dbx-load.sh](scripts/databricks/dbx-load.sh) from the us-east-2 Parquet copy ([scripts/databricks/s3copy-sf1000.sh](scripts/databricks/s3copy-sf1000.sh)). Unchanged since then, checked with `information_schema` and with `count(*)` against `rowcounts.txt`. |

**Commands, in run order:** the three warehouses ran at the same time, each running SF100, then SF1000, then an explicit stop. Per warehouse:

```
dbx-ladder.sh 100 SIZE WAREHOUSE_ID                                          # cold, warm x3, fuzz 11,23,37,59
WARM_PASSES=2 FUZZ_SEEDS=11,23 dbx-ladder.sh 1000 SIZE WAREHOUSE_ID          # cold, warm x2, fuzz 11,23
```

In [scripts/databricks/dbx-ladder.sh](scripts/databricks/dbx-ladder.sh), cold means: stop the warehouse, wait for STOPPED plus 30 s, start it, wait for RUNNING, ping, then run one `qual` pass.

**Answers:** `compare.py` against `duckdb_sp` (exact, or within a relative 1e-4). Digests were also compared across passes and with the first sample.

**Gaps:**
- The rerun's `run-size.sh`, `ana.py` and `stopwatch.sh` are in a private tarball, not in this repo.
- The SF1000 environment variables above follow the record's protocol (2 warm passes, seeds 11 and 23). The exact rerun command line is not recorded.
- The warehouses were created and configured by hand; no script does it.
- `dbx-ladder.sh` hard-codes an internal path, the workspace host and a service-principal client ID.
- DBU use is estimated from running time, because the service principal could not read `system.billing.usage`.

---

## E5. DuckDB 2.0.1 (TPC-DS)

**Backs:**
- Scoreboard rows 4–5 (DuckDB side);
- every DuckDB row in "vs DuckDB": the TPC-DS 1 TB and 100 GB tables, the cache-spill row and "DuckDB on a bigger machine";
- the DuckDB rows of the "before" table;
- the DuckDB row of Correctness.

| | |
|---|---|
| Record | [reports/2026-11-29-tpcds-duckdb-full.md](reports/2026-11-29-tpcds-duckdb-full.md). Protocol and harness changes: [reports/2026-11-29-tpcds-duckdb-design-and-smoke.md](reports/2026-11-29-tpcds-duckdb-design-and-smoke.md). |
| Raw | [reports/raw/2026-11-29-tpcds-duckdb-full-ladder.jsonl.gz](reports/raw/2026-11-29-tpcds-duckdb-full-ladder.jsonl.gz) (every TPC-DS statement on both boxes; m8gd.48xlarge configs end in `-48xl`), [reports/raw/2026-11-29-tpcds-duckdb-full-perq.csv](reports/raw/2026-11-29-tpcds-duckdb-full-perq.csv) |
| Version | DuckDB `v2.0.1 (8d78114e90)` from PyPI, embedded in Python. Extensions: iceberg `f979b5b28a`, httpfs `f71cfdb4bf`, aws `9ba41b09a0`, avro `4176191c96` (short hashes, as recorded). Version, extensions and settings are recorded on every row. |
| Box A (matched price) | m8gd.16xlarge on-demand, us-west-2, 64 vCPU, 256 GB, 2 × 1.9 TB NVMe RAID0, $3.69/h. `DUCKDB_THREADS=64`, `DUCKDB_MEMORY_LIMIT=200GiB`, temp dir `/mnt/nvme/duck-tmp`, `enable_external_file_cache=true`. |
| Box B (price ladder) | m8gd.48xlarge, us-west-2a, 192 vCPU, 768 GiB, 6 × 1.9 TB NVMe RAID0. Ran as Spot, priced at the on-demand $11.07/h. `threads=192`, `memory_limit=600GiB`. SF1000 only. |
| Configurations | `DUCKDB_STORAGE=native` (local file); `DUCKDB_STORAGE=iceberg` with `DUCKDB_ICEBERG_STALENESS='60 seconds'` (primary); `iceberg` with no staleness (shipped default); `iceberg` with staleness + `DUCKDB_SPILL=1` (`external_file_cache_spill=true`) |
| Data | Iceberg: the same Glue tables as Lakeserve, read only. Native: [scripts/duckdb/load_native.py](scripts/duckdb/load_native.py) (SF100 37 s, 30.8 GB file; SF1000 174 s, 301.8 GB file, on box A). The record does not describe box B's load. |
| Timeouts | 900 s (SF100) and 1800 s (SF1000), enforced by `interrupt()` |

**Commands, in run order (box A):** each configuration ran in a fresh process with the page cache dropped first. The phases run in one process through `--protocol`, for example:

```
python tpcds_bench.py duckdb --sf 100  --protocol 'cold=qual*1;warm=qual*3;fuzz=11,23,37,59*1' ...
python tpcds_bench.py duckdb --sf 1000 --protocol 'cold=qual*1;warm=qual*2;fuzz=11,23*1' ...
```

1. Each cold protocol was run twice (the `-r` repeats, cold only).
2. The shipped-default configuration ran cold and warm only.
3. Then many users ([E6](#e6-many-users-at-once)).

Box B ran the SF1000 ladder in parallel with box A.

**Answers:** `compare.py res duckdb_nl <config> SF`. Native and Iceberg answers were also compared with each other.

**Gaps:**
- The drivers (`duck-ladder.sh`, `p2a.sh`, `p2b.sh`, `an.py`, `diag.py`) are not in this repo.
- The exact command lines, including `--config` names and `--out` paths, are not recorded. The `--protocol` strings above follow the protocol in the record and the example in the harness's `--help`.
- The full answers are only in private S3 tarballs.

---

## E6. Many users at once

**Backs:** the whole "Many users at once" table and text, and the many-users rows in the ClickHouse and DuckDB tables. Figures:
- Lakeserve: 24.6k / 2.7k QPH, 17.9 s p95; on 16 workers, 77.8k / 10.4k;
- ClickHouse: 13.2k / 1.5k, 41.8 s;
- DuckDB native: 64.7k / 7.1k, 8.7 s;
- DuckDB on Iceberg: 23.8k, 31.3 s.

| Engine | Record | Raw | Build, hardware |
|---|---|---|---|
| Lakeserve 4 and 16 workers | [reports/2026-11-29-tpcds-candidate-ladder-many-users.md](reports/2026-11-29-tpcds-candidate-ladder-many-users.md) | [reports/raw/2026-11-29-tpcds-candidate-bi-conc.jsonl.gz](reports/raw/2026-11-29-tpcds-candidate-bi-conc.jsonl.gz) | candidate build of E2 |
| ClickHouse MergeTree | [reports/2026-11-29-tpcds-clickhouse-rerun-26.11.5.8.md](reports/2026-11-29-tpcds-clickhouse-rerun-26.11.5.8.md) | inside [reports/raw/2026-11-29-tpcds-clickhouse-rerun.tgz](reports/raw/2026-11-29-tpcds-clickhouse-rerun.tgz) | E3 |
| DuckDB native and on Iceberg | [reports/2026-11-29-tpcds-duckdb-full.md](reports/2026-11-29-tpcds-duckdb-full.md) | [reports/raw/2026-11-29-tpcds-duckdb-full-bi-conc.jsonl.gz](reports/raw/2026-11-29-tpcds-duckdb-full-bi-conc.jsonl.gz) | E5 box A |

The earlier, superseded many-users runs (Lakeserve fix1 and ClickHouse 26.11.2.4, [reports/2026-11-26-tpcds-concurrency-bi-lakeserve-clickhouse.md](reports/2026-11-26-tpcds-concurrency-bi-lakeserve-clickhouse.md)) are in [runs/tpcds-concurrency/](runs/tpcds-concurrency/), [runs/ec2/](runs/ec2/) and [runs/client/](runs/client/) (`conc-*`).

- **Workload:** [harness/conc.py](harness/conc.py). Each simulated user runs `MIX` (21 statements: q03 q07 q19 q27 q34 q42 q43 q46 q52 q53 q55 q59 q63 q68 q73 q79 q89 q96 q98 q13 q48) over `SEEDS` (qual, 11, 23, 37, 59) back to back. Each level has 60 s of warm-up, then 300 s measured, one sample. Memory is sampled every 2 s.
- **Levels:** 1/16/32/64 users at SF100; 1/16/32 at SF1000 (DuckDB native also ran 64 at SF1000). DuckDB on Iceberg ran SF100 only.

**Commands:** the scripted Lakeserve form is in [scripts/drivers/bi_ls.sh](scripts/drivers/bi_ls.sh), which was used for the earlier fix1 run:

```
python conc.py lakeserve --sf 100  --users 1,16,32,64 --seconds 300 --warmup 60 --config CFG --out runs/conc-lakeserve-sf100.jsonl
python conc.py lakeserve --sf 1000 --users 1,16,32    --seconds 300 --warmup 60 --config CFG --out runs/conc-lakeserve-sf1000.jsonl
```

DuckDB (from the design record): `conc.py duckdb --sf 100 --users 1,16,32,64 --seconds 300 --warmup 60`, with `DUCKDB_STORAGE` set to native or iceberg. Analysis: [harness/conc_an.py](harness/conc_an.py) `RUN.jsonl REF.jsonl`.

**Run order:**
- Lakeserve: right after the SF100 rung, at 4 and at 16 workers, with the processes still warm (E2).
- ClickHouse: right after each scale factor's ladder.
- DuckDB: after its ladder on box A.

**Answers:** every answer had to equal its single-user digest (or the published many-users digest), with one digest per statement across all users and levels.

**Gaps:**
- The candidate's driver (`drive*.sh`) is not in this repo, and the exact command lines of the 2026-11-29 runs are not recorded.
- `harness/conc.py` and `scripts/client/conc.py` differ, and the records do not say which version ran.

---

## E7. Correctness

**Backs:** the Correctness table and text, and the q23b warning.

| README row | Source | Tool and reference |
|---|---|---|
| Lakeserve 507/515, 296/309; q23b | E1 record, section Correctness | `oracle_check.py` (not in this repo), `duckdb_sp` or `duckdb_nl`, either NULL order |
| Databricks 507/515, 299/309 | E4 rerun record, section Correctness | [harness/compare.py](harness/compare.py) against `duckdb_sp` |
| ClickHouse 401/515 (MergeTree), 402/515 (Iceberg), 238/309 | E3 record, section Correctness (identical + within 1e-4) | `compare.py res duckdb_nl <engine> SF` |
| DuckDB 511/515, 306/309 | E5 record, section Correctness | `compare.py` against `duckdb_nl` |
| Many users | E6 | [harness/conc_an.py](harness/conc_an.py) |

**To recheck one engine's answers:**
1. Unpack the oracle as in README "Rerunning a benchmark".
2. Run the harness with `--keep res`.
3. Run `python compare.py res duckdb_sp lakeserve 100` (use `duckdb_nl` for ClickHouse and DuckDB).

**Gaps:**
- Lakeserve's "either NULL order" rule is implemented in `oracle_check.py`, which is not in this repo.
- None of the engines' kept answers from the published runs are in this repo; only the oracle's are.

---

## Gaps to close before publishing

1. **Private source and binaries:**
   - github.com/contrastdata/lakeserve, contrastdata/datafusion and contrastdata/arrow-rs are private.
   - Every benchmarked commit must be obtainable by a reader: Lakeserve 4de1fb93…, d096787403a1 and e93bfb87…, and the fork commits listed above. **Open item; no solution chosen.**
   - The Lakeserve binaries (with recorded sha256) are only in a private bucket.
2. **Short SHAs only:**
   - The candidate Lakeserve commit `d096787403a1` and its DataFusion fork commit `919bb6aee946` (E2) appear only as 12 characters. No file in the repo now has their full SHAs.
   - The E1 record also gives the published build's commits in short form.
   - DuckDB's source id `8d78114e90` and the extension hashes are short (E5).
3. **Scripts used but not in this repo:**
   - E1/E2: `rung.sh`, `drive.sh`, `drive*.sh`, `analyze.py`, `repan.py`, `mkraw.py`, `oracle_check.py`.
   - E3: `chladder.sh`, `chcounters.py`, `mt-run.sh`, `ab.sh` (the rerun's), `analyze.py`, `counters.py`, `perq.py`, `ud-*.sh`, `ice-ddl.sql`.
   - E4: `run-size.sh`, `ana.py`, `stopwatch.sh`.
   - E5: `duck-ladder.sh`, `p2a.sh`, `p2b.sh`, `an.py`, `diag.py`.
   - Data: `spark.sh` and `tpcds.sql`, called by ice.sh.
   - There is also no script that turns the raw data into the README figures.
4. **Steps not captured by any script:**
   - the dsqgen invocation;
   - the Lakeserve build;
   - the SF100 copy to us-east-2;
   - Databricks warehouse creation and settings;
   - the ClickHouse version pin and the A/B switch;
   - the NVMe-cold and reuse-off steps;
   - the alternating repeat sessions.
5. **Unpinned versions:**
   - not recorded at all: the tpcds-kit commit, the DuckDB used for the Parquet conversion, and pyspark on the client;
   - resolved when the scripts run: the Ubuntu AMI (`current`), the ClickHouse `stable` packages and the client's pip packages;
   - recorded but not scripted: Spark 4.1.4 / Iceberg 1.12.
6. **Harness drift:** `harness/tpcds_bench.py` no longer matches the sha256 cited by the 2026-11-29 ClickHouse record. `harness/` and `scripts/client/` hold different versions of `tpcds_bench.py` and `conc.py`. Record which harness revision each run used, or commit it per run.
7. **Private data:** every S3 bucket, Glue database and Delta table is private. The TPC-DS-derived data can be regenerated with gen.sh and ice.sh, once the pins above are fixed.
8. **Raw data layout:**
   - The raw data behind the headline numbers is in `reports/raw/`.
   - `runs/` holds superseded runs (fix1 and main13 ladders, ClickHouse 26.11.2.4 and 26.11.4.11, Databricks 2026-11-27), the oracle generation, the 2026-11-26 many-users runs (`runs/tpcds-concurrency/`) and the SF10 runs (`runs/tpcds-sf10/`).
   - `runs/client/` and `runs/ec2/` contain the same 55 files.
   - Kept answers, query plans and counters exist only in private S3 tarballs or on an internal host.
9. **Internal references in published text:**
   - Thread IDs `EMBB-113` / `EMBB-104` appear in 21 files under `reports/` (including the index) and in 5 files under `harness/` and `scripts/`.
   - `reports/README.md` points to "this drive's AGENTS.md" for the recording rules.
   - Reports and most scripts reference an internal host ("Research"), `~/.capy/...` paths and `/mnt/flowbuild/...` paths.
   - Staff first names appear in reports and scripts.
   - `scripts/infra/cluster.sh` contains an internal worktree path (`root=`) and mentions `bench.py`.
   - Some reports still mention the removed Snowflake stream, e.g. [reports/2026-11-28-tpcds-cold-fairness-nvme-cold.md](reports/2026-11-28-tpcds-cold-fairness-nvme-cold.md) (binary path) and [reports/2026-11-29-tpcds-candidate-ladder-many-users.md](reports/2026-11-29-tpcds-candidate-ladder-many-users.md) (build-host note).
10. **Account identifiers in text:**
    - the AWS account ID inside bucket names (README, reports, scripts, and the default `AWS_ACCOUNT_ID` in `harness/tpcds_bench.py`);
    - Databricks workspace IDs and hostnames, and a service-principal client ID in `scripts/databricks/dbx-ladder.sh`;
    - EC2 instance IDs;
    - subnet and security-group IDs in `cluster.sh`.
11. **Records that do not back a published number:**
    - investigations and A/B tests: `2026-11-25-tpcds-sf10-*`, `2026-11-26-tpcds-report-lakeserve-gap-profile`, `2026-11-26-tpcds-sf100-fix1-coordinator-builds-ab`, `2026-11-28-tpcds-q78-deep-profile`, `2026-11-29-tpcds-q78-drain-fix-ab`, `2026-11-29-tpcds-union-to-workers-{ab,design}`;
    - superseded runs: the other `2026-11-26-*` ladder and concurrency records;
    - the smoke run `2026-11-29-tpcds-duckdb-design-and-smoke`.

    Decide which of these stay as published history. The main-refresh record also cites `2026-11-30-tpcds-catalog-revalidate-ab.md`, which is not in the repo.
