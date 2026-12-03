# Reproducing the published results

This file lists, for each headline result in [README.md](README.md), exactly what was run: records, raw files, builds, versions, hardware, prices, data, commands and answer checks. It only states what the records and scripts in this repository say. Where something was not recorded, it says "not recorded"; where a command was reconstructed from the scripts and records, it says so. What is still missing for a full rerun is collected in [Remaining gaps](#remaining-gaps).

The workload here is derived from TPC-DS and is not comparable to published TPC-DS Benchmark results. Lakeserve's own benchmarks and nightly checks live in github.com/contrastdata/lakeserve under `bench/` and `ci/`, and are not covered here.

## Lakeserve to rerun with: v0.1.10

The published Lakeserve numbers were measured on builds of main between releases (the entries below give their commits and the binaries' sha256), which cannot be downloaded. A rerun uses Lakeserve **v0.1.10**, released 2026-12-02 (commit `d25e8ad1b8148af2c2dbde6067ee3ecc8d84cf81`), whose binaries anyone can download; the Lakeserve rows will be remeasured on it, and until then the numbers in README.md stay those of the earlier builds.

| Platform | Download | sha256 |
|---|---|---|
| Linux ARM64 (the benchmark hosts) | https://lakeserve.contrastdb.com/0.1.10/lakeserve-linux-aarch64.tar.gz | `85fc323b3f764b5804f9304caa652123f5a5e79cc4289dbcbd8a0615a9969e94` |
| Linux x86-64 | https://lakeserve.contrastdb.com/0.1.10/lakeserve-linux-x86_64.tar.gz | `1cc8d796a21d98ea48e0ed4c1abae4450583e5abffe3524cc993d4a89ce82097` |
| macOS ARM64 | https://lakeserve.contrastdb.com/0.1.10/lakeserve-macos-aarch64.tar.gz | `b3114e3064414814addf00478a441c6d52b9a6a684524e47ad67a9e35218084d` |

Each archive's `.sha256` sits beside it. `curl -fsSL https://lakeserve.contrastdb.com | LAKESERVE_VERSION=0.1.10 sh` installs it on one machine; [scripts/infra/cluster.sh](scripts/infra/cluster.sh) installs it on a cluster's nodes with `LAKESERVE_VERSION=0.1.10` (the version without a leading `v`, as the download paths have it) and checks every node against that sha256.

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

## Scripts each run used

Every published run's own scripts are in [scripts/runs/](scripts/runs/), one directory per record, each with a README giving the run order, the environment variables and which files are identical to ones in `harness/` or `scripts/`. They are the files the runs used. The only changes are these: account IDs, network IDs, IPs and internal paths became environment variables (the ClickHouse servers read their VPC's CIDR from instance metadata), and the internal AWS profile, ticket IDs and staff names were removed.

| Record | Scripts | Entries |
|---|---|---|
| [2026-11-28 cold fairness](reports/2026-11-28-tpcds-cold-fairness-nvme-cold.md) | [scripts/runs/2026-11-28-tpcds-cold-fairness-nvme-cold/](scripts/runs/2026-11-28-tpcds-cold-fairness-nvme-cold/README.md) | E2 (main before the changes) |
| [2026-11-29 candidate ladder and many users](reports/2026-11-29-tpcds-candidate-ladder-many-users.md) | [scripts/runs/2026-11-29-tpcds-candidate-ladder-many-users/](scripts/runs/2026-11-29-tpcds-candidate-ladder-many-users/README.md) | E2, E6 |
| [2026-11-29 ClickHouse rerun](reports/2026-11-29-tpcds-clickhouse-rerun-26.11.5.8.md) | [scripts/runs/2026-11-29-tpcds-clickhouse-rerun-26.11.5.8/](scripts/runs/2026-11-29-tpcds-clickhouse-rerun-26.11.5.8/README.md) | E3, E6 |
| [2026-11-29 Databricks rerun](reports/2026-11-29-tpcds-databricks-serverless-ladder-rerun.md) | [scripts/runs/2026-11-29-tpcds-databricks-serverless-ladder-rerun/](scripts/runs/2026-11-29-tpcds-databricks-serverless-ladder-rerun/README.md) | E4 |
| [2026-11-29 DuckDB](reports/2026-11-29-tpcds-duckdb-full.md) | [scripts/runs/2026-11-29-tpcds-duckdb-full/](scripts/runs/2026-11-29-tpcds-duckdb-full/README.md) | E5, E6 |
| [2026-11-30 main refresh](reports/2026-11-30-tpcds-main-refresh.md) | [scripts/runs/2026-11-30-tpcds-main-refresh/](scripts/runs/2026-11-30-tpcds-main-refresh/README.md) | E1 |

## Shared setup (E1–E6)

All entries share this setup. Each entry lists only what differs.

### Data

The data is not hosted publicly. The runs read it from private S3 buckets: Parquet and Iceberg in us-west-2, and a Parquet copy and Delta tables in us-east-2. To rerun, regenerate it into your own bucket. dsdgen is deterministic for a given kit and scale factor, so the rows are the same. The number and size of the Parquet files depend on the converting host's thread count.

| Step | What the repo records | Script |
|---|---|---|
| Generate | `dsdgen` from `gregrahn/tpcds-kit`, built with the flags in the script, run `$(nproc)`-way parallel (the SF100 record says 16-way). The run did not record the kit's commit. It used the HEAD of the time, which has been `5a3a81796992b725c2a8b216767e142609966752` (2020-03-11) since 2020; gen.sh now pins that commit. Datagen instance type: **not recorded**. | [scripts/infra/gen.sh](scripts/infra/gen.sh) `SF` (host setup: [scripts/infra/datagen-ud.sh](scripts/infra/datagen-ud.sh)) |
| Convert to Parquet | DuckDB `COPY ... (FORMAT PARQUET, COMPRESSION ZSTD, PER_THREAD_OUTPUT true, FILE_SIZE_BYTES '256MB', ROW_GROUP_SIZE 1048576)`; `rowcounts.txt` written beside the tables. The DuckDB version used for the conversion was **not recorded**. datagen-ud.sh now pins DuckDB 2.0.1 (the oracle's version) and pyarrow 21.0.0. | same script |
| Row counts | store_sales 287,997,024 at SF100 and 2,879,987,999 at SF1000. SF1000 Parquet is 235 GB. Databricks' copy totals 959,037,905 rows (SF100) and 6,347,386,005 (SF1000) over 24 tables. | records E3, E4, [2026-11-26 SF1000 ladder](reports/2026-11-26-tpcds-sf1000-ladder-lakeserve-clickhouse.md); check a copy with [scripts/infra/verify-data.py](scripts/infra/verify-data.py) `SF rowcounts.txt` (per-table counts from the TPC-DS specification, which sum to the totals above) |
| Iceberg | Iceberg v2 in Glue databases `lakeserve_tpcds_bench_sf100` / `_sf1000` (us-west-2), written by Spark 4.1.4 / Iceberg 1.12 CTAS, ZSTD, 256 MB target files, unpartitioned. | [scripts/infra/ice.sh](scripts/infra/ice.sh) `SF`, which installs Spark 4.1.4 and Iceberg 1.12.0 and runs [scripts/infra/spark.sh](scripts/infra/spark.sh) with [scripts/infra/tpcds.sql](scripts/infra/tpcds.sql) (both copied from Lakeserve at `63af502591201596d109c6e289905994156a5e05`; which revision the data runs used was not recorded) |
| ClickHouse MergeTree | `ORDER BY` each table's TPC-DS primary key, `allow_nullable_key=1`, loaded from the Parquet; the script waits for merges. | [scripts/infra/ch-load.sh](scripts/infra/ch-load.sh) `SF` |
| DuckDB native | `CREATE OR REPLACE TABLE t AS SELECT * FROM read_parquet(...)`, no sort, no keys, then `CHECKPOINT`. | [scripts/duckdb/load_native.py](scripts/duckdb/load_native.py) `SF` |
| Databricks Delta | Parquet copied to us-east-2, then plain CTAS, `ANALYZE ... FOR ALL COLUMNS`, predictive optimization disabled, row counts checked. | [scripts/databricks/s3copy.sh](scripts/databricks/s3copy.sh) `SF`, [scripts/databricks/dbx-setup.sh](scripts/databricks/dbx-setup.sh), [scripts/databricks/dbx-load.sh](scripts/databricks/dbx-load.sh) `SF WAREHOUSE_ID` |

Regenerating, with `BENCH_BUCKET` (and optionally `BENCH_REGION`, default us-west-2) naming your bucket:

```sh
scripts/infra/gen.sh 100                     # on a host set up by datagen-ud.sh; then 1000
python3 scripts/infra/verify-data.py 100 s3://$BENCH_BUCKET/tpcds-bench/parquet/sf100/rowcounts.txt
scripts/infra/ice.sh 100                     # same host: Glue database lakeserve_tpcds_bench_sf100
scripts/infra/ch-load.sh 100                 # on the ClickHouse server
python3 load_native.py 100                   # on the DuckDB host, beside tpcds_bench.py
BENCH_BUCKET_USE2=... scripts/databricks/s3copy.sh 100 && scripts/databricks/dbx-setup.sh && scripts/databricks/dbx-load.sh 100 WAREHOUSE_ID
```

### Queries

- dsqgen output for the qualification set and seeds 11, 23, 37 and 59 is in [queries/dsqgen/](queries/dsqgen/)`<set>/query_0.sql`. The 2026-11-26 SF100 record says it used the netezza dialect.
- [scripts/infra/qgen.sh](scripts/infra/qgen.sh) regenerates it with the pinned tpcds-kit and compares the result with `queries/dsqgen/`. The run did not record the dsqgen command line. qgen.sh uses the flags that produce the committed layout: netezza dialect, `templates.lst`, `-QUALIFY Y` for qual, and one stream per seed. Two things are inferred: that seeds were passed as `-RNGSEED`, and that no scale argument was passed (the same texts serve both scale factors). qgen.sh's final comparison checks both.
- [harness/qsplit.py](harness/qsplit.py) splits it into one file per statement, in each engine's syntax: `python qsplit.py queries/dsqgen queries`. This writes `queries/<engine>/<set>/qNN.sql` for lakeserve, databricks, clickhouse and duckdb, 103 statements per set.
- Parameter sets: 100 GB runs use qual + 11, 23, 37, 59; 1 TB runs use qual + 11, 23.
- "94" is the set ClickHouse answers: the 103 minus q14a, q33, q47, q56, q57, q58, q60, q71 and q75.

### Reference answers (oracle)

- DuckDB 2.0.1 over the Parquet files, on an i8g.4xlarge (per the 2026-11-26 SF1000 ladder record). It ran twice:
  - `duckdb_sp`, with Spark's NULL order: the reference for Lakeserve and Databricks;
  - `duckdb_nl`, with NULLS LAST: the reference for ClickHouse and DuckDB.
- Archives: `duckdb_sp-sf100.tar.zst`, `duckdb_sp-sf1000.tar.zst` and `duckdb_nl-sf100-sf1000.tar.zst`, all in the raw-data release ([raw/MANIFEST.csv](raw/MANIFEST.csv); [scripts/fetch-raw.sh](scripts/fetch-raw.sh) downloads them).
- The runs that produced them: `results/statements/2026-11-26-duckdb_{sp,nl}-sf{100,1000}[-fuzz].csv` ([results/statements/](results/statements/)), rows with `phase` `oracle`.
- Harness path: `tpcds_bench.py duckdb` with `DUCKDB_STORAGE=parquet` (the default), reading `/mnt/nvme/pq/sf<SF>/`. `DUCKDB_NULL_ORDER` sets the NULL order. The exact oracle command lines and the `DUCKDB_NULL_ORDER` value of each archive were **not recorded**.

### Harness

- **Runner:** [harness/tpcds_bench.py](harness/tpcds_bench.py). It times each statement on the client, digests every answer, and keeps the first answer of each statement under `--keep`.
  - Lakeserve sessions run `SET lakeserve.reuse.rows = false`.
  - ClickHouse requests send `use_query_cache=0`, `join_use_nulls=1`, `union_default_mode=DISTINCT`, `aggregate_functions_null_for_empty=1`, `cast_keep_nullable=1`, `prefer_column_name_to_alias=1` and `max_execution_time` equal to the timeout.
- **Revision per run.** Each run's own copy is in its `scripts/runs/` directory. sha256 before the substitutions:

  | sha256 | Runs |
  |---|---|
  | `d8940ebed7a1c1c964dbe4ee14779e6aa8179a8135c14948499511779e2f7cc3` | 2026-11-28 cold fairness, 2026-11-29 candidate, 2026-11-30 main refresh. Adds `LS_REUSE_OFF`, which sets `lakeserve.reuse.enabled = false` per session (the reuse-off step). |
  | `f1eb36f169cb06c49fce1cd96874e54f9bb8ee62c0eb9ee731d3b365e5e14306` | 2026-11-29 ClickHouse rerun (its record cites `f1eb36f1…14306`) and Databricks rerun |
  | `575f27b7fe2bca1658bcc881c83a4f1874f86fc8a92fc9015b98f597ae460d7f` | 2026-11-29 DuckDB run (adds the native and Iceberg storage modes and the timeout interrupt) |

  `harness/tpcds_bench.py` is the DuckDB run's revision with the `--keep` default changed from `results/` to `answers/`. It has no `LS_REUSE_OFF`; for the reuse-off step, use a Lakeserve run's copy.
- **Client packages:** [harness/requirements.txt](harness/requirements.txt). The records or the runs' setup scripts name duckdb 2.0.1, pyspark-client 4.1.4, databricks-sql-connector 4.10.0 and databricks-sdk 0.171.0. httpx, pyarrow and pandas were installed without a version, so the pins for them are chosen.
- **Answer check:** [harness/compare.py](harness/compare.py) `RESULTS_ROOT REF ENGINE SF`. An answer matches if it is equal, or if every number is within a relative 1e-4. Lakeserve's "either NULL order" check is `oracle_check.py` ([E7](#e7-correctness)).
- **Ladder protocol (cold → warm → fuzz):** [scripts/drivers/ladder.sh](scripts/drivers/ladder.sh) `ENGINE SF CONFIG [STEPS]`, with `WARM_PASSES`, `FUZZ_SEEDS` and `TIMEOUT`. It issues, per step:
  ```
  python tpcds_bench.py ENGINE --sf SF --config CONFIG --timeout TIMEOUT --out runs/ENGINE-sfSF-CONFIG.jsonl --phase cold --seeds qual --passes 1
  python tpcds_bench.py ENGINE --sf SF --config CONFIG --timeout TIMEOUT --out ... --phase warm --seeds qual --passes WARM_PASSES
  python tpcds_bench.py ENGINE --sf SF --config CONFIG --timeout TIMEOUT --out ... --phase fuzz --seeds FUZZ_SEEDS --passes 1
  ```
  SF100 uses the defaults (`WARM_PASSES=3`, `FUZZ_SEEDS=11,23,37,59`, `TIMEOUT=900`). SF1000 uses `WARM_PASSES=2 FUZZ_SEEDS=11,23 TIMEOUT=1800`. The published Lakeserve runs used `rung.sh` (or `coldfair.sh`), which adds the NVMe-cold and reuse-off steps and counter scrapes. The ClickHouse rerun used `chladder.sh`, which adds a keep-cache cold step and counter snapshots. Databricks used `dbx-ladder.sh`.
- **Statistics:**
  - typical = geometric mean over the 94 statements;
  - suite = sum over the 94;
  - warm = per-statement median of the warm passes;
  - fuzz = per-statement geometric mean over seeds;
  - cost = suite seconds × hourly price.

  [harness/summarize.py](harness/summarize.py) computes the geometric means; each run's `analyze.py` (or `ana.py`, `an.py`, `p2build.py`) computed the figures in its record. [harness/figures.py](harness/figures.py) recomputes the README's Scoreboard and per-engine tables from `results/` ([Remaining gaps](#remaining-gaps), item 5).

`scripts/client/` used to hold an older copy of `tpcds_bench.py` and `conc.py`, which no record cites. Both are in git history, for example `git show 1cea7ae:scripts/client/tpcds_bench.py`.

### Lakeserve cluster

- **Cluster:** [scripts/infra/cluster.sh](scripts/infra/cluster.sh) launches, grows and terminates it, and switches builds (`launch`, `grow`, `publish NAME BINARY`, `use NAME`, `status`, `env`, `terminate`). Each run's copy is in its `scripts/runs/` directory.
  - It needs `SUBNET`, `CLUSTER_SG` (shared by the cluster's members), `EXTRA_SG` (one more group every instance joins), `BENCH_BUCKET`, `LAKESERVE_RELEASE_ROOT`, an instance profile `lakeserve-node` and a key pair `tpcds-bench`.
  - It creates the Glue database named by `GLUE_DB` (default `lakeserve_tpcds_bench_sf100`) if it is missing, and keeps the password in Secrets Manager.
  - The published runs resolved Canonical's `current` Ubuntu 24.04 arm64 image at launch; the exact image was not recorded. cluster.sh now uses the image named by `AMI_NAME` (default `ubuntu/images/hvm-ssd-gp3/ubuntu-noble-24.04-arm64-server-20261202`, looked up per region with `aws ec2 describe-images --owners 099720109477`; for example ami-0d24b58e95742be7b in us-west-2, ami-0be898529f509a358 in us-east-1, ami-0f91cbccbff52d54b in us-east-2).
- **Node settings** written by cluster.sh:
  - the Glue Iceberg REST catalog as the default catalog;
  - `LAKESERVE_BLOCK_CACHE__DISK__PATH=/mnt/nvme/cache`, with `LAKESERVE_BLOCK_CACHE__DISK__SIZE` at 60% of the NVMe volume;
  - `LAKESERVE_MEMORY__FRACTION=0.85`.
- **Client:** connects over Spark Connect on port 15002 (`LAKESERVE_URL`, `LAKESERVE_PASSWORD`). The runs' `client-ud.sh` installed pyspark-client 4.1.4; [scripts/infra/client-ud.sh](scripts/infra/client-ud.sh) installs the pins of harness/requirements.txt.
- **Build** (as recorded for E1 and E2): `cargo build --locked --profile fast-release -p lakeserve`, from GitHub tarballs (`git archive`) of the three exact commits placed side by side (`lakeserve/`, `datafusion/`, `arrow-rs/`). Rust 1.99.0, aarch64, on an m8gd.8xlarge. Before each run, every node's binary was checked with `sha256sum`. [scripts/infra/build-lakeserve.sh](scripts/infra/build-lakeserve.sh) `LAKESERVE_SHA DATAFUSION_SHA ARROW_SHA` does this build; whether it reproduces the recorded sha256 byte for byte has not been tested.
- **Source repositories:** github.com/contrastdata/lakeserve is private until its public release. The forks contrastdata/datafusion and contrastdata/arrow-rs are public.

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
| Figures | [harness/figures.py](harness/figures.py) recomputes this entry's README figures ([Remaining gaps](#remaining-gaps), item 5) |
| Scripts | [scripts/runs/2026-11-30-tpcds-main-refresh/](scripts/runs/2026-11-30-tpcds-main-refresh/README.md) |
| Raw | [results/reports/2026-11-30-tpcds-main-refresh-perq.csv](results/reports/2026-11-30-tpcds-main-refresh-perq.csv) (columns `cand_*` = this run), [results/statements/2026-11-30-tpcds-main-refresh.csv](results/statements/2026-11-30-tpcds-main-refresh.csv) (raw: `2026-11-30-tpcds-main-refresh.jsonl.gz`) (every timed statement, field `run`). |
| Lakeserve | `4de1fb93cf4d6479614b8c5f640a1af194874fba` (main, #370) |
| DataFusion fork | `540b93a448b7eed0bb6f57ada47c0bd701e724d6` (branch `lakeserve`) |
| arrow-rs fork | `7d1954ae4e063c12ce189c8600d9df315e6a89b2` (branch `lakeserve`) |
| Profile, toolchain | fast-release, aarch64, Rust 1.99.0 |
| Binary sha256 | `67239a55dfe03de96c4096d7407b07f68442ceaa3fd5004c811bf9a6245e2c34` |
| Compared against ("pub") | the 2026-11-29 candidate binary of E2, Lakeserve `d096787403a1219972a4a71cbdc1dd05f3c86124` (tree identical to main `226351043489f21dae34d9f309ea6c907eb782e6`, #368), DataFusion `919bb6aee9460df866a77524707ad9234e3f7c5a` (tree identical to `lakeserve` `85cee2cfa1be85abef90b3a90f9792a8b8951632`). Between pub and main: Lakeserve `f32314c60c1ed7ce4aff2b94b76ade61800c1aa7` (#369, release scripts only) and `4de1fb93cf4d6479614b8c5f640a1af194874fba` (#370). |
| Settings | `lakeserve.reuse.rows=false` on every session (set by the harness). Block cache and join-build reuse as shipped. Reuse-off control pass: `lakeserve.reuse.enabled=false`, set through the harness's `LS_REUSE_OFF`. Node settings: see [Lakeserve cluster](#lakeserve-cluster). |
| Hardware | us-west-2. Coordinator m8gd.xlarge on-demand, 4 × m8gd.4xlarge workers on Spot (no reclaim), client m8gd.xlarge on-demand in the same subnet. Priced at $3.92/h on-demand. |
| Data | Glue `lakeserve_tpcds_bench_sf100` / `_sf1000`, Iceberg v2 ([Data](#data)) |
| Timeouts | 900 s at SF100, 1800 s at SF1000 |

**Commands, in run order** (SF1000 first, then SF100; each step on the same cluster). Steps 1–5 are one `rung.sh` call per scale factor (`s3cold,warm,fuzz,nvmecold,warmnoreuse`), issued by `drive.sh rung:...`; step 6 is `drive.sh rep:...`. The exact arguments are in the scripts' README.
1. **Cold, first read from S3** (`s3cold`): stop every node, wipe the block cache, drop the page cache, start, one `qual` pass.
2. **Warm** (`warm`): 2 passes (SF1000) or 3 (SF100); median per statement.
3. **Fuzz** (`fuzz`): one pass per seed (11, 23 at SF1000; 11, 23, 37, 59 at SF100), same processes.
4. **Cold, data on local disk** (`nvmecold`): stop, keep the block cache, drop the page cache, start, one `qual` pass.
5. **Reuse off** (`warmnoreuse`): one warm pass with `lakeserve.reuse.enabled=false`.
6. **Repeats:** alternating repeats of the flagged statements, in sessions main, pub, no119, no103 × 2 (SF1000) or main, pub × 2 (SF100). Each session ran 4 passes; pass 0 was dropped and the median of the remaining 6 runs kept (`repan.py`).

`rung.sh` scrapes S3 and block-cache counters from every node before and after each step.

**Answers:** first answer of every statement in every protocol, compared with the DuckDB oracle accepting either NULL order (`oracle_check.py`), and with the 2026-11-29 published build by row digest (`analyze.py`).

**Not published:** the kept answers. The record cites `2026-11-30-tpcds-catalog-revalidate-ab.md`, which is not in `reports/` (see [Remaining gaps](#remaining-gaps)).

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
| Scripts | [scripts/runs/2026-11-29-tpcds-candidate-ladder-many-users/](scripts/runs/2026-11-29-tpcds-candidate-ladder-many-users/README.md) | [scripts/runs/2026-11-28-tpcds-cold-fairness-nvme-cold/](scripts/runs/2026-11-28-tpcds-cold-fairness-nvme-cold/README.md) |
| Raw | [results/statements/2026-11-29-tpcds-candidate-ladder.csv](results/statements/2026-11-29-tpcds-candidate-ladder.csv) (raw: `2026-11-29-tpcds-candidate-ladder.jsonl.gz`), [results/reports/2026-11-29-tpcds-candidate-ladder-perq.csv](results/reports/2026-11-29-tpcds-candidate-ladder-perq.csv) | [results/statements/2026-11-28-tpcds-cold-fairness-lakeserve.csv](results/statements/2026-11-28-tpcds-cold-fairness-lakeserve.csv) (raw: `2026-11-28-tpcds-cold-fairness-lakeserve.jsonl.gz`), `2026-11-28-tpcds-cold-fairness-counters.txt` (raw-data release, [raw/MANIFEST.csv](raw/MANIFEST.csv)) |
| Lakeserve | `d096787403a1219972a4a71cbdc1dd05f3c86124` (head of lakeserve#368; contains main `e93bfb877759d097da2a5b7d4b6f6ef04875f9f6` and the #367 head, recorded only as `2bb9d68d7a2fb5a60ee3b3952af722d2f957fd4f`) | `e93bfb877759d097da2a5b7d4b6f6ef04875f9f6` |
| DataFusion fork | `919bb6aee9460df866a77524707ad9234e3f7c5a` (datafusion#126: branch `lakeserve` at `7473479b8c075b9ce8c0b378d31f4e580cc4ec98` plus one commit) | `7473479b8c075b9ce8c0b378d31f4e580cc4ec98` |
| arrow-rs fork | `7d1954ae4e063c12ce189c8600d9df315e6a89b2` (branch `lakeserve`) | `7d1954ae4e063c12ce189c8600d9df315e6a89b2` |
| Profile | fast-release, aarch64, Rust 1.99.0 | fast-release, aarch64 |
| Binary sha256 | `09d8decfb2a9acd3de57dceace84789f7374ee6ed3afd309c741530ac6207494` | `6ee45d532163cb7101f55be2149aebf292de6c42087a3ef4c3b0fcbb50b97932` |
| Pre-run check | `cargo test --locked -j 3 -p lakeserve-distributed` (412 passed; `test.sh`) | not recorded |
| Settings | as E1 | as E1 |
| Hardware | us-west-2. m8gd.xlarge coordinator on-demand + 4, 8 or 16 m8gd.4xlarge Spot workers; m8gd.xlarge client. $3.92 / $7.61 / $15.00 per hour. | 4 workers, as E1 |

The comparison build "fix1" in both records is `e93bfb877759d097da2a5b7d4b6f6ef04875f9f6` plus `2bb9d68d7a2fb5a60ee3b3952af722d2f957fd4f` (#367), binary sha256 `a94baa283d5a4f7b1af830d811c17e13e4a24382b0ae75d8e654d42c98c57bae`.

**Commands (candidate, in run order),** through the run's driver (`drive.sh`, `drive2.sh` and `drive3.sh` are successive versions; steps `rung`, `bi`, `grow`, `rep`, `shrink`):
1. 4 workers: SF1000 rung, SF100 rung, many users at SF100, many users at SF1000, repeats.
2. Grow to 8: SF1000 rung, SF100 rung.
3. Grow to 16: SF1000 rung, SF100 rung, many users at SF100 and SF1000, repeats.
4. Shrink to 8: repeats.

Each rung is E1 steps 1–4 (`rung.sh`); step 5 (reuse off) ran at 4 workers only. Repeats alternate cand, fix1, cand, fix1, with 4 passes per round, pass 0 dropped and the median of 6 kept. The exact arguments were reconstructed from the record and the raw run names; they are in the scripts' README.

**Commands (main before the changes):** `drive.sh`, `handoff.sh` and `rep.sh` run `coldfair.sh` for each build and scale factor: S3-cold, then warm, then NVMe-cold (record section "2. Fair protocol"), plus the reuse-off warm and the `fix1r` second sample on fix1.

**Answers:** as E1: the oracle with either NULL order (`oracle_check.py`), plus digest stability across protocols (`analyze.py`, `targets.py`).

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
| Figures | [harness/figures.py](harness/figures.py) recomputes this entry's README figures ([Remaining gaps](#remaining-gaps), item 5) |
| Scripts | [scripts/runs/2026-11-29-tpcds-clickhouse-rerun-26.11.5.8/](scripts/runs/2026-11-29-tpcds-clickhouse-rerun-26.11.5.8/README.md) |
| Raw | [results/reports/2026-11-29-tpcds-clickhouse-rerun-perq.csv](results/reports/2026-11-29-tpcds-clickhouse-rerun-perq.csv); `2026-11-29-tpcds-clickhouse-rerun.tgz` (raw-data release, [raw/MANIFEST.csv](raw/MANIFEST.csv)) (ladder jsonl per mode and scale factor, counters, many-users jsonl, version A/B, logs, part listings) |
| Earlier published runs (superseded, reproduced within ±5%) | ClickHouse 26.11.2.4 MergeTree: `results/statements/2026-11-26-clickhouse-sf{100,1000}-m8gd16.csv`. ClickHouse 26.11.4.11 on Iceberg: `results/statements/2026-11-28-tpcds-clickhouse-iceberg-sf{100,1000}.csv` and [reports/2026-11-28-tpcds-clickhouse-on-iceberg.md](reports/2026-11-28-tpcds-clickhouse-on-iceberg.md). |
| Version | ClickHouse 26.11.5.8 from the official apt `stable` channel, pinned with `apt-get install clickhouse-{common-static,server,client}=26.11.5.8` in the run's `ud-mt.sh` and `ud-ice.sh` (and now in [scripts/infra/ch-ud.sh](scripts/infra/ch-ud.sh) and [scripts/infra/ch-ice-ud.sh](scripts/infra/ch-ice-ud.sh)). `SELECT version()` is recorded on every row. |
| Session settings | see [Harness](#harness) (`use_query_cache=0` plus the five standard-SQL settings), `max_memory_usage=0` |
| Iceberg server only | filesystem cache `s3_cache` on the NVMe RAID, `max_size` 2000 GiB, `enable_filesystem_cache=1`, `iceberg_metadata_staleness_ms=60000`, `s3_allow_server_credentials_in_user_queries=1` (`ud-ice.sh`) |
| MergeTree server | `ud-mt.sh`: RAID0 of the NVMe disks at `/var/lib/clickhouse` |
| Hardware | us-west-2a, on-demand. One m8gd.16xlarge per mode (64 vCPU, 256 GB, 2 NVMe in RAID0), $3.69/h. One m8gd.xlarge client per server, over HTTP, one statement at a time. |
| Data | MergeTree: [scripts/infra/ch-load.sh](scripts/infra/ch-load.sh) (SF100 2.6 min, 36.5 GB; SF1000 38 min, 357.4 GB). Iceberg: `IcebergS3` tables over Lakeserve's Iceberg tables, created from the run's `bundle/ice-ddl.sql`. |

**Commands, in run order (per server):**
- **MergeTree** (`mt-run.sh`, then `ab.sh`):
  1. `ch-load.sh 100`.
  2. SF100: `chladder.sh 100 m8gd16 cold,warm,fuzz` (cold = restart + page-cache drop, warm × 3, fuzz 11/23/37/59), then `conc.py clickhouse --sf 100 --users 1,16,32,64 --seconds 300 --warmup 60`.
  3. `ch-load.sh 1000`.
  4. SF1000: `TIMEOUT=1800 WARM_PASSES=2 FUZZ_SEEDS=11,23 chladder.sh 1000 m8gd16 cold,warm,fuzz`, then `conc.py clickhouse --sf 1000 --users 1,16,32 --seconds 300 --warmup 60`.
  5. Version A/B after the runs: 26.11.5.8 → 26.11.2.4 → 26.11.5.8 on the MergeTree box (`ab.sh`).
- **Iceberg** (`chladder.sh`):
  1. SF100: S3-cold (cache wiped), warm × 3, fuzz × 4, then local-cold (`lcold`: cache kept; waits until `system.filesystem_cache` stops growing).
  2. SF1000: the same, with warm × 2, fuzz 11/23 and `TIMEOUT=1800`.

  The Iceberg client's driver was not recovered; the `chladder.sh` lines in the scripts' README follow from the record and from the file names `analyze.py` reads.

**Answers:** `python compare.py res duckdb_nl <engine> SF` against the NULLS LAST oracle, on the first answer of each statement and seed.

---

## E4. Databricks SQL Serverless Medium, Large, X-Large (TPC-DS)

**Backs:**
- Scoreboard row 3 (Databricks side);
- the Databricks rows and the "Where Databricks wins" figures in "vs Databricks" (1 TB: M 3.43 s / 450 s, L 2.44 / 303, XL 2.04 / 243; 100 GB: M 1.22 / 137, L 1.19 / 133, XL 1.13 / 124; the new-parameters and cold columns);
- the Databricks row of Correctness.

| | |
|---|---|
| Record | [reports/2026-11-29-tpcds-databricks-serverless-ladder-rerun.md](reports/2026-11-29-tpcds-databricks-serverless-ladder-rerun.md) (second sample). First sample: [reports/2026-11-27-tpcds-databricks-serverless-ladder.md](reports/2026-11-27-tpcds-databricks-serverless-ladder.md). |
| Figures | [harness/figures.py](harness/figures.py) recomputes this entry's README figures ([Remaining gaps](#remaining-gaps), item 5) |
| Scripts | [scripts/runs/2026-11-29-tpcds-databricks-serverless-ladder-rerun/](scripts/runs/2026-11-29-tpcds-databricks-serverless-ladder-rerun/README.md) |
| Raw | [results/reports/2026-11-29-tpcds-databricks-rerun.csv](results/reports/2026-11-29-tpcds-databricks-rerun.csv), [results/reports/2026-11-29-tpcds-databricks-rerun-summary.csv](results/reports/2026-11-29-tpcds-databricks-rerun-summary.csv), [results/reports/2026-11-29-tpcds-databricks-rerun-deltas.csv](results/reports/2026-11-29-tpcds-databricks-rerun-deltas.csv). First sample: `results/statements/2026-11-27-databricks-*.csv` (every timed statement per size) and `results/reports/2026-11-27-tpcds-databricks-*.csv` (client and server time per statement). |
| Version | dbsql 2026.46. u_build_hash `977caddbb1f5c46019706353401a32b8cbbd0466`, r_build_hash `f4d566620bd900e1856140b34f3a97cd992e1aac` (from `current_version()`). Photon is always on. |
| Warehouses | Serverless PRO, 1 cluster (min = max = 1), 5-minute auto-stop, spot policy COST_OPTIMIZED. Medium 24 DBU/h, Large 40, X-Large 80. Premium workspace, Unity Catalog, AWS us-east-2. Created by hand; [scripts/databricks/dbx-setup.sh](scripts/databricks/dbx-setup.sh) creates them with these settings. |
| Settings | `SET use_cached_result = false` per session; `result_from_cache = false` was checked on all 4,017 timed statements. Disk cache as shipped. `STATEMENT_TIMEOUT` 900 s. |
| Client | m8g.large in us-east-2a, Ubuntu 24.04 arm64. databricks-sql-connector 4.10.0, databricks-sdk 0.171.0, no pyarrow, OAuth M2M service principal. |
| Statistic | server-side `total_time_ms` from query history ([scripts/databricks/dbx_hist.py](scripts/databricks/dbx_hist.py), [scripts/databricks/dbx_srv.py](scripts/databricks/dbx_srv.py)) |
| Prices | $0.70 per DBU, list price: $16.80 / $28 / $56 per hour. DBU use is estimated from running time, because the service principal could not read `system.billing.usage`. |
| Data | managed Delta `tpcds_bench.sf100` / `sf1000`, built 2026-11-27 by [scripts/databricks/dbx-load.sh](scripts/databricks/dbx-load.sh) from the us-east-2 Parquet copy ([scripts/databricks/s3copy.sh](scripts/databricks/s3copy.sh)). Unchanged since then, checked with `information_schema` and with `count(*)` against `rowcounts.txt`. |

**Commands, in run order:** the three warehouses ran at the same time, one `run-size.sh SIZE WAREHOUSE_ID` each on the client:

```
WARM_PASSES=3 FUZZ_SEEDS=11,23,37,59 ./dbx-ladder.sh 100 SIZE WAREHOUSE_ID     # cold, warm x3, fuzz 11,23,37,59
WARM_PASSES=2 FUZZ_SEEDS=11,23 ./dbx-ladder.sh 1000 SIZE WAREHOUSE_ID          # cold, warm x2, fuzz 11,23
./dbxp.sh POST /api/2.0/sql/warehouses/WAREHOUSE_ID/stop '{}'                  # then wait for STOPPED
```

`stopwatch.sh` on the driver host repeated the stop for Medium and Large until they reported STOPPED. In `dbx-ladder.sh`, cold means: stop the warehouse, wait for STOPPED plus 30 s, start it, wait for RUNNING, ping, then run one `qual` pass.

**Answers:** `compare.py` against `duckdb_sp` (exact, or within a relative 1e-4). Digests were also compared across passes and with the first sample (`dbx_an.py`, `ana.py`).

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
| Figures | [harness/figures.py](harness/figures.py) recomputes this entry's README figures ([Remaining gaps](#remaining-gaps), item 5) |
| Scripts | [scripts/runs/2026-11-29-tpcds-duckdb-full/](scripts/runs/2026-11-29-tpcds-duckdb-full/README.md) |
| Raw | [results/statements/2026-11-29-tpcds-duckdb-full-ladder.csv](results/statements/2026-11-29-tpcds-duckdb-full-ladder.csv) (raw: `2026-11-29-tpcds-duckdb-full-ladder.jsonl.gz`) (every TPC-DS statement on both boxes; m8gd.48xlarge configs end in `-48xl`), [results/reports/2026-11-29-tpcds-duckdb-full-perq.csv](results/reports/2026-11-29-tpcds-duckdb-full-perq.csv) |
| Version | DuckDB `v2.0.1`, source id `8d78114e90a53823803660bf821f6073ac87da8c` (the commit of tag v2.0.1), from PyPI, embedded in Python. Extensions: iceberg `f979b5b28a`, httpfs `f71cfdb4bf`, aws `9ba41b09a0`, avro `4176191c96` (short ids, as DuckDB reports them; the full ids were not recorded). Version, extensions and settings are recorded on every row. |
| Box A (matched price) | m8gd.16xlarge on-demand, us-west-2, 64 vCPU, 256 GB, 2 × 1.9 TB NVMe RAID0, $3.69/h. `DUCKDB_THREADS=64`, `DUCKDB_MEMORY_LIMIT=200GiB`, temp dir `/mnt/nvme/duck-tmp`, `enable_external_file_cache=true`. |
| Box B (price ladder) | m8gd.48xlarge, us-west-2a, 192 vCPU, 768 GiB, 6 × 1.9 TB NVMe RAID0. Ran as Spot, priced at the on-demand $11.07/h. `threads=192`, `memory_limit=600GiB`. SF1000 only. |
| Configurations | `DUCKDB_STORAGE=native` (local file); `DUCKDB_STORAGE=iceberg` with `DUCKDB_ICEBERG_STALENESS='60 seconds'` (primary); `iceberg` with no staleness (shipped default); `iceberg` with staleness + `DUCKDB_SPILL=1` (`external_file_cache_spill=true`) |
| Data | Iceberg: the same Glue tables as Lakeserve, read only. Native: [scripts/duckdb/load_native.py](scripts/duckdb/load_native.py) (SF100 37 s, 30.8 GB file; SF1000 174 s, 301.8 GB file, on box A). Box B loaded its own SF1000 file the same way (`p2b.sh`, step `load1000`). |
| Timeouts | 900 s (SF100) and 1800 s (SF1000), enforced by `interrupt()` |

**Commands, in run order:** `p2a.sh` on box A and `p2b.sh` on box B, in parallel. Each step is one `duck-ladder.sh STORAGE SF PROTOCOL` call: a fresh process with the page cache dropped first, all phases in that process through `--protocol`. For example (the `native100` and `native1000` steps):

```
./duck-ladder.sh native 100 "cold=qual*1;warm=qual*3;fuzz=11,23,37,59*1"
TIMEOUT=1800 ./duck-ladder.sh native 1000 "cold=qual*1;warm=qual*2;fuzz=11,23*1"
```

1. Box A: load SF100 and SF1000, then per scale factor native, native cold repeat (`-r`), Iceberg with staleness, its cold repeat, Iceberg as shipped (cold and warm only); then the SF1000 spill configuration and `diag.py`.
2. Then many users ([E6](#e6-many-users-at-once)).
3. Box B: load SF1000, then native and Iceberg with staleness at SF1000.

**Answers:** `compare.py res duckdb_nl <config> SF`. Native and Iceberg answers were also compared with each other.

---

## E6. Many users at once

**Backs:** the whole "Many users at once" table and text, and the many-users rows in the ClickHouse and DuckDB tables. Figures:
- Lakeserve: 24.6k / 2.7k QPH, 17.9 s p95; on 16 workers, 77.8k / 10.4k;
- ClickHouse: 13.2k / 1.5k, 41.8 s;
- DuckDB native: 64.7k / 7.1k, 8.7 s;
- DuckDB on Iceberg: 23.8k, 31.3 s.

| Engine | Record | Raw | Build, hardware | Driver |
|---|---|---|---|---|
| Lakeserve 4 and 16 workers | [reports/2026-11-29-tpcds-candidate-ladder-many-users.md](reports/2026-11-29-tpcds-candidate-ladder-many-users.md) | [results/concurrency/2026-11-29-tpcds-candidate-bi-conc.csv](results/concurrency/2026-11-29-tpcds-candidate-bi-conc.csv) (raw: `2026-11-29-tpcds-candidate-bi-conc.jsonl.gz`) | candidate build of E2 | the driver's `bi:...` step with the run's `conc.py` ([scripts](scripts/runs/2026-11-29-tpcds-candidate-ladder-many-users/README.md)) |
| ClickHouse MergeTree | [reports/2026-11-29-tpcds-clickhouse-rerun-26.11.5.8.md](reports/2026-11-29-tpcds-clickhouse-rerun-26.11.5.8.md) | inside `2026-11-29-tpcds-clickhouse-rerun.tgz` (raw-data release, [raw/MANIFEST.csv](raw/MANIFEST.csv)) | E3 | `mt-run.sh` with the run's `bundle/conc.py` ([scripts](scripts/runs/2026-11-29-tpcds-clickhouse-rerun-26.11.5.8/README.md)) |
| DuckDB native and on Iceberg | [reports/2026-11-29-tpcds-duckdb-full.md](reports/2026-11-29-tpcds-duckdb-full.md) | [results/concurrency/2026-11-29-tpcds-duckdb-full-bi-conc.csv](results/concurrency/2026-11-29-tpcds-duckdb-full-bi-conc.csv) (raw: `2026-11-29-tpcds-duckdb-full-bi-conc.jsonl.gz`) | E5 box A | `p2a.sh` steps `conc100n`, `conc100i`, `conc1000n` with [harness/conc.py](harness/conc.py) ([scripts](scripts/runs/2026-11-29-tpcds-duckdb-full/README.md)) |

The Lakeserve and ClickHouse runs used the same `conc.py`. `harness/conc.py` is the DuckDB run's version, which adds the DuckDB engine and leaves the other engines' code unchanged.

The earlier, superseded many-users runs (Lakeserve fix1 and ClickHouse 26.11.2.4, [reports/2026-11-26-tpcds-concurrency-bi-lakeserve-clickhouse.md](reports/2026-11-26-tpcds-concurrency-bi-lakeserve-clickhouse.md)) are in `results/concurrency/2026-11-26-bi-conc-*.csv` ([results/concurrency/](results/concurrency/)).

- **Workload:** each simulated user runs `MIX` (21 statements: q03 q07 q19 q27 q34 q42 q43 q46 q52 q53 q55 q59 q63 q68 q73 q79 q89 q96 q98 q13 q48) over `SEEDS` (qual, 11, 23, 37, 59) back to back. Each level has 60 s of warm-up, then 300 s measured, one sample. Memory is sampled every 2 s.
- **Levels:** 1/16/32/64 users at SF100; 1/16/32 at SF1000 (DuckDB native also ran 64 at SF1000). DuckDB on Iceberg ran SF100 only.

**Commands** (as the drivers issue them):

```
python conc.py lakeserve  --sf SF --users 1,16,32,64 --seconds 300 --warmup 60 --config cand-wN --out runs/conc-lakeserve-sfSF-cand-wN.jsonl   # 1,16,32 at SF1000
python conc.py clickhouse --sf 100  --users 1,16,32,64 --seconds 300 --warmup 60 --config ch-mt-sf100  --out runs/conc-clickhouse-sf100.jsonl
python conc.py clickhouse --sf 1000 --users 1,16,32    --seconds 300 --warmup 60 --config ch-mt-sf1000 --out runs/conc-clickhouse-sf1000.jsonl
DUCKDB_STORAGE=native DUCKDB_MEMORY_LIMIT=200GiB python conc.py duckdb --sf 100 --users 1,16,32,64 --seconds 300 --warmup 60 --config native --out runs/conc-duckdb-sf100-native.jsonl
```

Analysis: [harness/conc_an.py](harness/conc_an.py) (the runs used their own `conc_an.py` or `concan.py`).

**Run order:**
- Lakeserve: right after the SF100 rung, at 4 and at 16 workers, with the processes still warm (E2).
- ClickHouse: right after each scale factor's ladder.
- DuckDB: after its ladder on box A.

**Answers:** every answer had to equal its single-user digest (or the published many-users digest), with one digest per statement across all users and levels.

---

## E7. Correctness

**Backs:** the Correctness table and text, and the q23b warning.

| README row | Source | Tool and reference |
|---|---|---|
| Lakeserve 507/515, 296/309; q23b | E1 record, section Correctness | [oracle_check.py](scripts/runs/2026-11-30-tpcds-main-refresh/oracle_check.py), `duckdb_sp` or `duckdb_nl`, either NULL order |
| Databricks 507/515, 299/309 | E4 rerun record, section Correctness | [harness/compare.py](harness/compare.py) against `duckdb_sp` |
| ClickHouse 401/515 (MergeTree), 402/515 (Iceberg), 238/309 | E3 record, section Correctness (identical + within 1e-4) | `compare.py res duckdb_nl <engine> SF` |
| DuckDB 511/515, 306/309 | E5 record, section Correctness | `compare.py` against `duckdb_nl` |
| Many users | E6 | [harness/conc_an.py](harness/conc_an.py) |

**To recheck one engine's answers:**
1. Unpack the oracle as in README "Rerunning a benchmark".
2. Run the harness with `--keep res`.
3. Run `python compare.py res duckdb_sp lakeserve 100` (use `duckdb_nl` for ClickHouse and DuckDB), or for Lakeserve `ORACLE=<dir with nl/ and sp/> python oracle_check.py res 100`.

---

## Environment of the run scripts

The scripts in `scripts/` were run from one host and keep its layout as defaults, now set from the environment: `WORK` (the working directory, `~/tpcds`), `CACHE`, `PY`, `LAKESERVE` and `DATAFUSION` (checkouts), `BENCH_BUCKET` and `BENCH_BUCKET_USE2`, and for `cluster.sh` `SUBNET`, `CLUSTER_SG`, `EXTRA_SGS` and `LAKESERVE_VERSION`. The two EC2 user-data scripts (`scripts/infra/main13-userdata.sh`, `devbox-ud.sh`) take the account ID in place of `ACCOUNT` in their bucket names. None of this is documented per script yet.

## Remaining gaps

1. **Lakeserve source.** github.com/contrastdata/lakeserve is private until its public release, so a reader cannot yet obtain the benchmarked Lakeserve commits (`4de1fb93cf4d6479614b8c5f640a1af194874fba`, `d096787403a1219972a4a71cbdc1dd05f3c86124`, `e93bfb877759d097da2a5b7d4b6f6ef04875f9f6` and the comparison builds above) or build them with [scripts/infra/build-lakeserve.sh](scripts/infra/build-lakeserve.sh). The forks contrastdata/datafusion and contrastdata/arrow-rs are public.
2. **Binaries.** The Lakeserve binaries benchmarked (sha256 above) are kept privately; reruns use the published v0.1.10 binaries ([Lakeserve to rerun with](#lakeserve-to-rerun-with-v0110)), and the Lakeserve rows are to be remeasured on them.
3. **Kept answers and plans.** The runs' kept answers, query plans and most counters were kept privately and are not published. Every run's timings are in [results/](results/README.md), its raw records in the raw-data release ([raw/README.md](raw/README.md)), and the oracle's answers in that release.
4. **Records that do not back a published number.** Decide which of these stay as published history:
   - investigations and A/B tests: `2026-11-25-tpcds-sf10-*`, `2026-11-26-tpcds-report-lakeserve-gap-profile`, `2026-11-26-tpcds-sf100-fix1-coordinator-builds-ab`, `2026-11-28-tpcds-q78-deep-profile`, `2026-11-29-tpcds-q78-drain-fix-ab`, `2026-11-29-tpcds-union-to-workers-{ab,design}`;
   - superseded runs: the other `2026-11-26-*` ladder and concurrency records;
   - the smoke run `2026-11-29-tpcds-duckdb-design-and-smoke`;
   - the main-refresh record cites `2026-11-30-tpcds-catalog-revalidate-ab.md`, which is not in the repository.
5. **Figures outside the tables.** `python3 harness/figures.py` recomputes the Scoreboard, the ClickHouse, Databricks and DuckDB tables (with the bigger machine) and the "without its N slowest" table from the per-statement CSVs in `results/`, and every figure it prints matches README.md. It does not cover the "before the three changes" table, the many-users table or numbers quoted in running text.

Not recorded, and therefore reconstructed or pinned after the fact (each place above says so): the tpcds-kit commit, the converting DuckDB's version, the dsqgen command line, the exact Ubuntu image, the versions of httpx, pyarrow and pandas, the revision of spark.sh and tpcds.sql the data runs used, the drivers' exact arguments, the ClickHouse Iceberg client's driver, the oracle command lines, the full ids of DuckDB's extensions.
