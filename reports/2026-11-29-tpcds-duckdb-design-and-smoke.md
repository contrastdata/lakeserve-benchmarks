# DuckDB to the ClickHouse standard: design, harness and smoke test (EMBB-113, 2026-11-29) — SMOKE

**Status: smoke test (phase 1).** These are single-sample smoke numbers that check the harness and set the phase 2 plan. They are not the publishable comparison. Phase 2 runs the full suites below after the parent confirms the budget ($30 allotted).

**Question.** The README lists DuckDB only for the dashboard race, and that result is provisional. How does DuckDB do under the standards the ClickHouse comparison used: matched-price hardware, the same Iceberg tables and its own native storage, TPC-DS SF100 and SF1000 with the published statements and parameter sets, the published cold, warm and fuzzed protocols, the sf1 Snowflake comparison suite, and the many-users BI mix?

Stream "duckdb", thread EMBB-113. Smoke ran from 06:07 to 07:33 UTC on 2026-11-29.

## Design (for phase 2)

### Engine and host

- **DuckDB 2.0.1**, the latest stable on PyPI on 2026-11-29 (newer builds are `.dev` pre-releases only). The Python package reports `v2.0.1 (8d78114e90)`. Extensions: iceberg `f979b5b28a`, httpfs `f71cfdb4bf`, aws `9ba41b09a0`, avro `4176191c96`. This is the same release as the TPC-DS oracle.
- **Host:** one m8gd.16xlarge (64 vCPU Graviton4, 256 GB, 2 × 1.9 TB NVMe in RAID0), on-demand, us-west-2a, **$3.69/h** (AWS price list: $3.69024). This is the box and the price ClickHouse got, against Lakeserve 4 workers at $3.92/h. Ubuntu 24.04, ext4 on md0 at `/mnt/nvme`.
- **Settings, all recorded per statement:** `threads=64` (all vCPUs), `memory_limit=200GiB` (81% of the 247 GiB the OS reports; DuckDB's default is 80%), `temp_directory=/mnt/nvme/duck-tmp` on the NVMe RAID, `enable_external_file_cache=true` (default). Nothing else is changed from DuckDB's defaults, except the Iceberg metadata staleness below.
- **No result cache.** DuckDB has no query result cache, so there is nothing to turn off. On a warm pass, data comes from DuckDB's buffer pool. For a native file, it also comes from the OS page cache. For Iceberg, it comes from the in-memory external file cache, which holds S3 bytes inside `memory_limit`.
- **Client:** DuckDB is embedded, so the harness runs in the same process on the box, and each statement's wall time includes fetching every row into Python. The other engines were timed from a client in the same zone over HTTP or Spark Connect. Result sets are at most a few thousand rows (q64 and q49 are the largest), so the missing network hop is small but in DuckDB's favour. This is a caveat for publication.

### Storage modes, mirroring ClickHouse

| Mode | What DuckDB reads | Counterpart |
|---|---|---|
| **Iceberg** | Glue `lakeserve_tpcds_bench_sf100` / `_sf1000` (and `lakeserve_sfbench` for sf1), read only. `ATTACH '289473115160' AS glue (TYPE iceberg, ENDPOINT_TYPE glue, MAX_TABLE_STALENESS '60 seconds')`, S3 secret from the instance role, one view per table. These are the same Iceberg v2 files Lakeserve and ClickHouse-on-Iceberg read. | ClickHouse `IcebergS3` |
| **Native** | `/mnt/nvme/db/tpcds_sfSF.duckdb`, opened read only, loaded with plain `CREATE TABLE AS SELECT * FROM read_parquet('s3://…/tpcds-bench/parquet/sfSF/<table>/*.parquet')`. These are the dsdgen Parquet files ClickHouse's MergeTree tables were loaded from. File order, no sort, no keys, no indexes. Loading takes 37 s at SF100 (30.8 GB file) and 178 s at SF1000 (301.8 GB). | ClickHouse MergeTree |

**Metadata staleness, a parity setting.** ClickHouse-on-Iceberg ran with `iceberg_metadata_staleness_ms=60000`, so it reused Iceberg metadata for up to 60 s. DuckDB's equivalent is `MAX_TABLE_STALENESS '60 seconds'` on the ATTACH. Without it, DuckDB fetches the Glue table, the metadata JSON, the manifest list and the manifests again on every statement. That adds about 0.2–0.5 s of binding time per statement even when the data is cached: q03 at SF100 binds in 0.22 s and takes 0.33 s warm, against 0.12 s with staleness. The primary Iceberg configuration (`iceberg-st60`) therefore uses 60 s, as ClickHouse did. The shipped default is reported as a second row. Turning off external file cache validation (`NO_VALIDATION`) made no difference, so it stays at the default.

### Suites and protocols

All protocols are the published ones (`ladder.sh`, the cold-fairness record). The only change is that DuckDB is embedded: its caches die with its process, so cold, warm and fuzz for one configuration run in **one** process, one after another (`tpcds_bench.py --protocol`). A server engine keeps its state between `ladder.sh` steps in the same way.

| Protocol | DuckDB native | DuckDB on Iceberg |
|---|---|---|
| **Cold over local disk** | page cache dropped, fresh process (empty buffer pool), one `qual` pass. Reads local NVMe. Counterpart: ClickHouse MergeTree cold, Lakeserve NVMe-cold. | n/a: DuckDB keeps no local copy of S3 data between processes |
| **Cold, first read from S3** | n/a | page cache dropped, fresh process (empty external file cache, no metadata), one `qual` pass. Counterpart: ClickHouse-on-Iceberg cold, Lakeserve S3-cold, Databricks cold |
| **Warm** | 3 passes at SF100, 2 at SF1000, after the cold pass; median per statement | same |
| **Fuzzed** | dsqgen seeds 11, 23, 37, 59 at SF100 and 11, 23 at SF1000; geomean over seeds per statement | same |

- **TPC-DS statements:** exactly the published `queries/duckdb` (qual plus 4 fuzz seeds, 103 statements each, the dialect the oracle used). No other changes.
- **Timeouts:** 900 s at SF100 and 1800 s at SF1000, as published. They are enforced by `connection.interrupt()` from a timer and recorded as `TIMEOUT` errors. DuckDB raises `OutOfMemoryException` for a query that does not fit, and that is recorded as an error. If the OS kills the process, the driver logs the exit code, the last statement started (`.progress` file) and the kernel's OOM line. Every failure, timeout and OOM is reported separately.
- **Repeats (phase 2):** each cold protocol twice, as in the cold-fairness record.
- **sf1 Snowflake comparison suite:** `bench.py run --engines duckdb-iceberg --runs 5` (6 rounds, the first shown separately, median of rounds 2–6) for std and heavy, warm, fuzzed (variants 0–5) and fuzzed-extended (`--fuzz-offset 6`, variants 6–11). It reads Glue `lakeserve_sfbench` Iceberg, read only, with a 3600 s statement timeout (the clients' HTTP timeout in the earlier runs).
- **Many users (BI mix):** `conc.py duckdb --sf 100 --users 1,16,32,64 --seconds 300 --warmup 60`, the published 21-statement mix across the 5 parameter sets. Each user has its own DuckDB connection (`cursor()`) on one shared database, in both storage modes. Memory (`duckdb_memory()`, process RSS/HWM, MemAvailable) is sampled every 2 s.
- **Correctness:** every TPC-DS answer is digested and compared with the published DuckDB 2.0.1 NULLS LAST oracle (`duckdb_nl`, `compare.py`). Native and Iceberg are also compared with each other. sf1 answers are compared row for row with the recorded Lakeserve e93bfb87 answers (`cmpans.py`), which equal the main10 Snowflake answers, and with this run's Snowflake answers where they exist. The BI mix checks that each statement gives one digest across users.

### Harness changes (copies in `~/.capy/work/embb113/duckdb/bench` and `sf1kit`)

- `tpcds_bench.py`, engine `duckdb`:
  - `DUCKDB_STORAGE=parquet|iceberg|native`. `parquet` is the unchanged oracle path, still at 100GB by default.
  - `DUCKDB_MEMORY_LIMIT`, `DUCKDB_THREADS` and `DUCKDB_ICEBERG_STALENESS`.
  - The version string carries the build, extensions and settings.
  - Timeouts through `interrupt()`.
  - `--protocol 'cold=qual*1;warm=qual*3;fuzz=…'` runs the phases in one process.
  - A `.progress` file names the statement that was running when a process died.
- `duck-ladder.sh STORAGE SF PROTOCOL`: drops the page cache, starts a fresh process and logs abnormal exits.
- `load_native.py SF`: builds the native file.
- `conc.py`: engine `duckdb`, with per-user cursors on a shared database and a memory sampler.
- `sf1kit/bench.py`: engine `duckdb-iceberg`. `cmpans.py` diffs answers against a recorded run.
- `an.py`: geomean and sum over the 94 statements ClickHouse also answers.

## Smoke results (single samples, not for publication)

All TPC-DS statements below are the `qual` set. "geo94" and "sum94" are over the 94 statements ClickHouse answers, client wall time in seconds. Warm is the median of the passes run, which is 2 at SF100 and 1 at SF1000. Lakeserve and ClickHouse rows are the published or recorded numbers, not rerun.

| SF100 | $/h | cold geo | cold sum | warm geo | warm sum |
|---|--:|--:|--:|--:|--:|
| **DuckDB native** (cold = local disk) | 3.69 | 0.117 | 22.1 | **0.099** | **20.1** |
| **DuckDB on Iceberg, staleness 60 s** (cold = first read from S3) | 3.69 | 0.382 | 51.8 | 0.279 | 39.8 |
| DuckDB on Iceberg, shipped default (no staleness) | 3.69 | 0.819 | 90.5 | 0.655 | 72.0 |
| Lakeserve fix1 4w: NVMe-cold / S3-cold / warm (2026-11-28) | 3.92 | 0.325 / 0.401 | 54.9 / 62.8 | 0.264 | 47.9 |
| ClickHouse MergeTree cold / warm | 3.69 | 0.331 | 191.8 | 0.321 | 203.7 |
| ClickHouse on Iceberg cold / warm | 3.69 | 0.642 | 225.0 | 0.455 | 197.1 |

| SF1000 | $/h | cold geo | cold sum | warm geo | warm sum |
|---|--:|--:|--:|--:|--:|
| **DuckDB native** (cold = local disk) | 3.69 | 0.738 | 213.8 | **0.705** | **218.0** |
| **DuckDB on Iceberg, staleness 60 s** (cold = first read from S3) | 3.69 | 2.749 | 596.8 | 2.518 | 519.3 |
| Lakeserve fix1 4w: NVMe-cold / S3-cold / warm (2026-11-28) | 3.92 | 2.112 / 2.312 | 532.9 / 546.8 | 2.053 | 533.5 |
| ClickHouse MergeTree cold / warm | 3.69 | 2.240 | 2764 | 2.172 | 2955 |
| ClickHouse on Iceberg cold / warm | 3.69 | 3.873 | 4834 | 3.264 | 4936 |

**What the smoke says (to be confirmed in phase 2):**

- **DuckDB on its own storage is the fastest engine measured so far at this price.** At SF100 warm it is 2.7× faster than Lakeserve 4w on the typical statement (0.099 s against 0.264 s) and 2.4× faster on the suite (20 s against 48 s). It is faster on 88/94 statements. At SF1000 warm it is 2.9× faster typical (0.705 against 2.053 s) and 2.4× on the suite (218 against 534 s), faster on 91/94. It beats ClickHouse MergeTree by 3.1–3.2× typical at both scale factors, and by 10× (SF100) and 14× (SF1000) on the suite.
- **On the same Iceberg tables, DuckDB is about level with Lakeserve 4w at SF100 and behind at SF1000.**
  - SF100: warm geo 0.279 against 0.264 s (Lakeserve 1.06× faster), but DuckDB's suite is shorter (40 s against 48 s). First read from S3 is 0.382 against 0.401 s (DuckDB 1.05× faster).
  - SF1000: warm geo 2.52 against 2.05 s (Lakeserve 1.23× faster), suite 519 against 534 s (level). S3-cold geo 2.75 against 2.31 s (Lakeserve 1.19× faster).
  - DuckDB on Iceberg beats ClickHouse on Iceberg by 1.6× (SF100) and 1.3× (SF1000) on warm geo.
- **Native against Iceberg inside DuckDB:** Iceberg is 2.8× slower at SF100 and 3.6× at SF1000 on warm geo. At SF1000 the gap is concentrated in a few store_sales statements: q68 51.7 s on Iceberg against 3.5 s native, q79 44.3 against 3.1, q72 26.9 against 3.1, q37 8.5 against about 1. **Not diagnosed yet.** Iceberg warm at SF1000 is barely below cold (2.52 against 2.75 s), so the 254 GB of SF1000 data probably does not stay in the 200 GiB in-memory file cache, and warm passes re-read S3. Missing scan pushdown is the other candidate. Phase 2 starts with a short diagnosis: profiles of q68 and q79, and S3 bytes per warm pass.
- **Biggest wins against Lakeserve (warm):** at SF1000 native, q05 1.24 s against 19.5 s, q39a/b 0.12 s against 2.2–2.4 s, q93 0.99 against 6.81 s, and q78 29.9 s against 135 s (Lakeserve's known q78 bug). On Iceberg at SF1000, q78 is 21.1 s against 135 s and q05 2.9 against 19.5 s.
- **Slowest DuckDB statements:**
  - SF1000 native: q67 32 s, q78 30 s, q23a 22 s, q23b 19 s, q14a 16 s.
  - SF1000 Iceberg: q68 52 s, q23a 48 s, q79 44 s, q14a 30 s, q67 29 s.
  - No statement came near the 1800 s timeout. The temp directory stayed empty after the runs, but spilling during a statement was not monitored.

### sf1 suite (a few statements, DuckDB on Iceberg, staleness 60 s, `--runs 2`: median of 2 timed rounds, first round in parentheses)

| Query | DuckDB on Iceberg | Lakeserve e93bfb87 warm (2026-11-28) | Snowflake Large (main10 run) |
|---|--:|--:|--:|
| q01 | 0.34 s (10.98) | 0.24 s | 0.60 s |
| q05 | 1.27 s (2.49) | 2.20 s | 2.66 s |
| q06 | 11.56 s (11.75) | 5.53 s | 11.97 s |
| q07 | 1.39 s (1.54) | 0.57 s | 2.66 s |
| q10 | 1.96 s (3.91) | 2.14 s | 5.90 s |
| h01 | 6.64 s (13.99) | 6.71 s | 10.77 s (now) |
| h03 | 8.47 s (8.62) | 6.82 s | 12.07 s (now) |

q01's first round, 11 s, is the first read of findings from S3.

### Many users (harness check only)

A 30 s run (10 s warm-up) of the BI mix on DuckDB native SF100 with 1 and 8 users completed 293 and 531 statements: about 35k and 64k statements per hour, with p95 latency of 0.16 s and 0.87 s, no errors, one digest per statement, and peak RSS 14.6 GB. For scale only: Lakeserve 4w saturates at 23.6k per hour and ClickHouse at 13.5k. These numbers are too short to quote.

## Correctness

- **No errors, no timeouts and no OOMs** in any pass: 103/103 statements answered in every pass of every configuration.
- **Against the DuckDB 2.0.1 oracle (`duckdb_nl`):** 102/103 identical on every configuration at both scale factors. The exception is **q65**, the known case of ties under LIMIT 100. Its tied rows differ between runs of the same engine: the oracle itself, native and Iceberg each pick different rows. It is not a wrong answer.
- **Native against Iceberg:** 102/103 identical at SF100 and SF1000, again except q65.
- **q23b at SF1000** matches the oracle on both DuckDB modes. q23b is wrong only on Lakeserve builds with #364. That is a pre-existing Lakeserve failure, unrelated to this stream.
- **sf1:** all 5 std answers equal the recorded Lakeserve e93bfb87 answers, row for row. Both heavy answers (h01, h03) equal Lakeserve's and this run's Snowflake answers (4 of 4 comparisons).
- The Iceberg tables store the TPC-DS surrogate keys as BIGINT, while the dsdgen Parquet uses the kit's types. Every digest still matches, so the type difference does not change any answer.

## Phase 2 estimate (list price, m8gd.16xlarge at $3.69/h; one box does everything, in sequence)

| Protocol block | Box time | Cost |
|---|--:|--:|
| Boot, install, native loads (SF100 37 s, SF1000 178 s), Glue checks | 10 min | $0.60 |
| SF100 native: cold over local disk ×2, warm ×3, fuzz ×4 seeds | 4 min | $0.25 |
| SF100 Iceberg st60: S3-cold ×2, warm ×3, fuzz ×4 (+ shipped-default row: cold + warm ×3) | 14 min | $0.85 |
| SF1000 native: cold over local disk ×2, warm ×2, fuzz ×2 seeds | 25 min | $1.55 |
| SF1000 Iceberg st60: S3-cold ×2, warm ×2, fuzz ×2 | 65 min | $4.00 |
| BI mix SF100, users 1/16/32/64, 300 s + 60 s warm-up, native and Iceberg | 50 min | $3.10 |
| sf1 std + heavy, warm / fuzzed / fuzzed-extended, 6 rounds each | 40 min | $2.45 |
| Iceberg SF1000 diagnosis (q68/q79/q72 profiles, S3 bytes per pass) and an `external_file_cache_spill` A/B (if approved) | 25 min | $1.55 |
| Analysis, transfers, slack | 20 min | $1.25 |
| **Total** | **about 4.2 h** | **about $15.6** |

With 1.5× contingency for reruns, OOM recovery or a slow S3 day, the total is **about $23**, inside the $30 phase 2 budget. No Snowflake credits are needed: sf1 answers are checked against recorded Lakeserve and Snowflake answers, and against the Snowflake stream's rerun answers once they exist. S3 request charges are a few cents. DuckDB's numbers do not depend on the Lakeserve candidate build, so phase 2 can run at any time. Only the side-by-side tables need the redone Lakeserve numbers.

**Decisions for the parent:**
1. Publish DuckDB on Iceberg with `MAX_TABLE_STALENESS '60 seconds'` as the primary row, mirroring ClickHouse's 60 s metadata staleness, with the shipped default as a second row. Recommended.
2. Whether to A/B `external_file_cache_spill` at SF1000. When the in-memory cache evicts a block, this setting keeps it in the NVMe temp directory instead of dropping it. That is the closest DuckDB counterpart of ClickHouse-on-Iceberg's 2 TB NVMe filesystem cache and Lakeserve's NVMe block cache. If it helps, it is arguably the like-for-like setting, but it is not DuckDB's default.

## Spend (list price)

- m8gd.16xlarge i-0df8229031e13eca0, on-demand, 06:07:40 to 07:32:36 UTC (1.42 h × $3.69): **$5.22**. About 11 minutes of that was idle while a polling loop waited on a load that had already finished.
- S3 GET requests (two SF1000 Iceberg passes, about 250 GB each, plus SF100 and sf1) and Glue calls: under $0.20.
- No dev box build time, no Snowflake.
- **Total about $5.4** of the $10 phase 1 budget.

## Caveats

- These are single samples. At SF1000, warm is one pass, not the median of 2.
- The in-process client has no network hop (see Design).
- The native files are loaded in file order with no sort key. ClickHouse MergeTree tables were sorted by each table's primary key, because MergeTree requires a key. No DuckDB-specific tuning was done.
- Lakeserve and ClickHouse figures are recorded numbers from 2026-11-26/28, not rerun in this window. The Lakeserve numbers are for fix1 (#367 unmerged).
- The SF1000 Iceberg anomaly (q68, q79, q72, q37) is not diagnosed. If it is a cache-capacity effect, it bears on decision 2.

## Raw data

- Per-statement records, all TPC-DS smoke runs: `raw/2026-11-29-tpcds-duckdb-smoke.jsonl` (field `run`: `duckdb-sfSF-{native,iceberg,iceberg-st60}`).
- BI mix harness check: `raw/2026-11-29-tpcds-duckdb-smoke-conc.jsonl`.
- Full answers, logs, sf1 results and load logs: `s3://lakeserve-bench-289473115160-usw2/tmp/embb113-duckdb/smoke-results.tgz`. A copy is unpacked on Research at `~/.capy/work/embb113/duckdb/smoke/`.
- Harness copies: `~/.capy/work/embb113/duckdb/bench/` and `sf1kit/`.
