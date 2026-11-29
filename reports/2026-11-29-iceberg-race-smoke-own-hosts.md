# Iceberg race on our own hosts: smoke run of the like-for-like harness (Lakeserve, ClickHouse, DuckDB)

Recorded 2026-11-29 from EMBB-113 (race stream, phase 1). **This is a smoke run** of a new harness on the current main binary, not the phase 2 race on the final candidate build. Numbers here should not replace the published race; they show the harness works and roughly how much the published 8.4× moves once the protocol is fair.

**Question:** when Lakeserve, ClickHouse and DuckDB each run the compare page's 10 Iceberg race presets on their own identical host, with result caches off on every engine and ClickHouse given a local NVMe cache, how do they compare? How does that differ from the published race (2026-11-20, through the live demo service)?

## Setup

- **Questions:** the 10 presets of the compare page's race, copied verbatim from `apps/strand-demo/src/strand_demo/iceberg.py` (embrasureai/embrasure main 8101ec186). They are the same SQL as in `apps/web/src/components/site/engines/recordings/iceberg.json`.
- **Data:** Glue (us-east-1) `strand_demo.events_iceberg` (100,137,865 rows, 2026-08-01..08-30, 887 MB in 33 objects), `strand_demo.users_iceberg` (553,000 rows, 7 MB) and `strand_demo.hr_events_iceberg` (158 MB). All are Iceberg (Parquet, ZSTD) in `s3://embrasure-engine-compare-289473115160/iceberg/` (us-east-1), the same tables the demo reads. Every engine read them in place, read-only (the host role has only GetObject/ListBucket there, plus Glue reads on `strand_demo`).
- **Hosts:** three on-demand **m8gd.xlarge** (4 Graviton4 vCPUs, 16 GiB, 237 GB NVMe), one per engine, in us-east-1a (the data's region), Ubuntu 24.04 arm64 (ami-04512f58a86d569d1), at **$0.23064/h** each. Instances: Lakeserve i-040e9b3c74bfcb34b, ClickHouse i-0465c61b908becf8d, DuckDB i-04f9048cff7aeeb42. The production demo service was not used or loaded.
- **Engines:**
  - **Lakeserve** main **e93bfb87** (origin/main at 06:37 UTC; DataFusion fork 7473479b, arrow-rs fork 7d1954a, fast-release profile, per the 2026-11-28 records). Binary `s3://lakeserve-bench-289473115160-usw2/tmp/embb113-snowflake/main-e93bfb87/lakeserve`, sha256 `6ee45d532163cb7101f55be2149aebf292de6c42087a3ef4c3b0fcbb50b97932`, reports `lakeserve 0.1.8`. It ran as a single node: `lakeserve start --data-dir /mnt/nvme/lakeserve` (block cache and spills on NVMe), with the Glue Iceberg REST catalog configured as on the demo host. **`LAKESERVE_SESSION__LAKESERVE__REUSE__ENABLED=false`** turns off all cross-query reuse: complete results, join builds and planned files. That is stricter than `reuse.rows=false`. The demo host's `--maintenance-interval-secs 0` no longer exists on main, and the role cannot write, so it was dropped.
  - **ClickHouse 26.11.5.8** (apt `stable` channel, the latest stable today), reading `icebergS3('https://…/iceberg/<table>/')`. It has a 150 GiB filesystem cache on NVMe (`filesystem_cache_name=s3_cache`, `enable_filesystem_cache=1`) and `use_query_cache=0`. The query log confirms the warm rounds read **0 bytes from S3** (6.6 GB from the cache, 60 small S3 GETs for Iceberg metadata).
  - **DuckDB 2.0.1** with iceberg f979b5b28a, aws 9ba41b09a0, httpfs f71cfdb4bf and avro 4176191c96. It attaches Glue (`TYPE iceberg, ENDPOINT_TYPE glue`) as the demo does, with a credential-chain S3 secret, 4 threads, the default memory_limit of 12.2 GiB, and the in-memory external file cache on (the default; a data cache, not a result cache). DuckDB has no result cache.
- **Client:** the harness ran on each engine's own host. Lakeserve and ClickHouse were reached over loopback HTTP; DuckDB ran in process. Each time is wall clock from sending the SQL to holding every row.
- **Protocol:** one engine at a time; the other two hosts sat idle while it ran.
  - **warm:** one warm-up round, discarded, then 5 rounds of the 10 presets; the median per preset is reported.
  - **fuzz:** 5 rounds of fuzzed presets. Each round draws new time windows and same-cost labels (signup channel, exit reasons, PTO type), so none of the 50 texts equals a published preset or another variant. The median per preset over the 5 variants is reported. Plans and event types stay as published.
  - **cold:** for each preset, restart the engine (in-memory caches go) and drop the OS page cache, then run once. Local data caches stay: Lakeserve's NVMe block cache and ClickHouse's NVMe filesystem cache. DuckDB keeps nothing on disk, so its "cold" read S3.
  - **s3cold:** as cold, but local caches are wiped too (Lakeserve block-cache files deleted, ClickHouse `SYSTEM DROP FILESYSTEM CACHE`), so every engine read S3.
- **Reuse check (Lakeserve):** EXPLAIN ANALYZE of `by_event` was run 3 times in one session at the server's defaults, and no reuse operator or metric appeared (`[False, False, False]`). In a control session that set `lakeserve.reuse.enabled = true`, reuse appeared from the second run (`[False, True, True]`), so the check can detect it. `SET lakeserve.reuse.enabled` without a value is not supported ("show property"), so the setting can't be printed directly.

## Results

### warm (median ms, 5 rounds after 1 discarded warm-up)

| Preset | lakeserve | clickhouse | duckdb |
|---|--:|--:|--:|
| campaign_revenue | 164.0 | 382.6 | 321.0 |
| campaign_week | 145.2 | 505.0 | 481.2 |
| attrition_2025 | 37.6 | 164.1 | 256.6 |
| engagement_trend | 75.3 | 218.8 | 265.3 |
| time_off | 63.3 | 211.1 | 264.7 |
| team_adoption | 144.3 | 230.8 | 328.8 |
| spend_by_plan | 609.7 | 1652.2 | 781.1 |
| by_event | 915.0 | 915.3 | 1152.6 |
| incident_week | 65.6 | 235.0 | 276.9 |
| model_spend | 502.3 | 1462.1 | 680.5 |
| **Sum** | **2722** | **5977** | **4809** |

clickhouse vs lakeserve: geomean ratio 2.62x, total ratio 2.20x, per-query 1.00-4.36x (10 presets)

duckdb vs lakeserve: geomean ratio 2.59x, total ratio 1.77x, per-query 1.26-6.82x (10 presets)

### fuzz (median ms, 5 fuzzed rounds, every text new)

| Preset | lakeserve | clickhouse | duckdb |
|---|--:|--:|--:|
| campaign_revenue | 113.5 | 586.9 | 628.7 |
| campaign_week | 185.1 | 740.1 | 649.6 |
| attrition_2025 | 48.3 | 153.6 | 233.2 |
| engagement_trend | 64.1 | 194.9 | 217.5 |
| time_off | 83.4 | 197.4 | 322.3 |
| team_adoption | 95.4 | 364.4 | 559.6 |
| spend_by_plan | 358.3 | 1106.2 | 695.1 |
| by_event | 433.1 | 634.2 | 849.2 |
| incident_week | 67.6 | 217.3 | 312.7 |
| model_spend | 377.2 | 1350.3 | 889.4 |
| **Sum** | **1826** | **5545** | **5357** |

clickhouse vs lakeserve: geomean ratio 3.14x, total ratio 3.04x, per-query 1.46-5.17x (10 presets)

duckdb vs lakeserve: geomean ratio 3.53x, total ratio 2.93x, per-query 1.94-5.87x (10 presets)

### cold (median ms, one run after restart + page-cache drop)

| Preset | lakeserve | clickhouse | duckdb |
|---|--:|--:|--:|
| campaign_revenue | 435.2 | 910.2 | 991.3 |
| campaign_week | 464.5 | 1161.8 | 871.1 |
| attrition_2025 | 242.0 | 592.3 | 516.2 |
| engagement_trend | 474.8 | 564.7 | 626.9 |
| time_off | 276.7 | 627.9 | 444.3 |
| team_adoption | 404.1 | 708.4 | 503.4 |
| spend_by_plan | 1146.5 | 2388.2 | 1055.5 |
| by_event | 1136.6 | 1598.2 | 1305.4 |
| incident_week | 329.0 | 663.4 | 515.7 |
| model_spend | 893.6 | 2273.2 | 966.7 |
| **Sum** | **5803** | **11488** | **7796** |

clickhouse vs lakeserve: geomean ratio 1.98x, total ratio 1.98x, per-query 1.19-2.54x (10 presets)

duckdb vs lakeserve: geomean ratio 1.46x, total ratio 1.34x, per-query 0.92-2.28x (10 presets)

### s3cold (median ms, one run after restart + page-cache drop + local caches wiped)

| Preset | lakeserve | clickhouse | duckdb |
|---|--:|--:|--:|
| campaign_revenue | 969.3 | 2267.3 | 605.3 |
| campaign_week | 562.4 | 1971.1 | 889.4 |
| attrition_2025 | 345.4 | 1050.0 | 452.3 |
| engagement_trend | 660.4 | 1070.9 | 489.0 |
| time_off | 357.7 | 1109.3 | 446.5 |
| team_adoption | 847.9 | 1788.0 | 489.2 |
| spend_by_plan | 1330.2 | 3638.3 | 1156.9 |
| by_event | 1377.0 | 2396.5 | 1514.6 |
| incident_week | 452.3 | 1052.4 | 601.7 |
| model_spend | 1294.7 | 3520.2 | 966.8 |
| **Sum** | **8197** | **19864** | **7612** |

clickhouse vs lakeserve: geomean ratio 2.46x, total ratio 2.42x, per-query 1.62-3.50x (10 presets)

duckdb vs lakeserve: geomean ratio 0.96x, total ratio 0.93x, per-query 0.58-1.58x (10 presets)

### Answers


260 answer pairs checked against lakeserve, 0 mismatched; 0 errors.

### Published race (2026-11-20, through the demo service) vs this warm median

| Preset | lakeserve published | lakeserve now | clickhouse published | clickhouse now | duckdb published | duckdb now |
|---|--:|--:|--:|--:|--:|--:|
| campaign_revenue | 192.6 | 164.0 | 1806.3 | 382.6 | 416.3 | 321.0 |
| campaign_week | 175.5 | 145.2 | 1575.7 | 505.0 | 581.2 | 481.2 |
| attrition_2025 | 41.8 | 37.6 | 847.2 | 164.1 | 223.2 | 256.6 |
| engagement_trend | 114.4 | 75.3 | 862.4 | 218.8 | 236.0 | 265.3 |
| time_off | 70.8 | 63.3 | 804.4 | 211.1 | 240.8 | 264.7 |
| team_adoption | 174.2 | 144.3 | 2155.2 | 230.8 | 358.7 | 328.8 |
| spend_by_plan | 646.1 | 609.7 | 3803.4 | 1652.2 | 810.2 | 781.1 |
| by_event | 976.3 | 915.0 | 1825.4 | 915.3 | 1168.3 | 1152.6 |
| incident_week | 73.5 | 65.6 | 975.1 | 235.0 | 295.6 | 276.9 |
| model_spend | 535.8 | 502.3 | 3373.7 | 1462.1 | 707.5 | 680.5 |

published clickhouse vs lakeserve: geomean 8.36x, total 6.01x

published duckdb vs lakeserve: geomean 2.31x, total 1.68x

(Each preset's published figure is the demo service's median of 5 after one warm-up. It went through the race service over the VPC network, with ClickHouse 25.8 icebergS3 without a filesystem cache, Lakeserve 0.1.2 with the shipped default of whole-result reuse on, and DuckDB inside the race service's m8g.xlarge with a 6 GB limit.)

## What changed against the published race

- **ClickHouse** is the big change: its warm total went from 18.0 s to 6.0 s. Its NVMe filesystem cache now serves the reads (0 S3 bytes in warm), and it runs 26.11 instead of 25.8 on its own host. The warm geomean gap to Lakeserve falls from **8.36× to 2.62×**, and the total gap from 6.01× to 2.20×.
- **Lakeserve** with all reuse off (main, not 0.1.2) is slightly *faster* than published (2.72 s vs 3.00 s total). Whole-result reuse in the demo did not visibly inflate its warm numbers, or main's gains offset it.
- **DuckDB** is about where it was (4.81 s vs 5.04 s total). The geomean ratio to Lakeserve is 2.59× now vs 2.31× published.
- **Fuzzed** rounds (no repeated text) keep the same order: ClickHouse is 3.14× and DuckDB 3.53× slower than Lakeserve by geomean.
- **Cold** with local caches kept: ClickHouse is 1.98× and DuckDB 1.46× slower than Lakeserve. With every engine reading S3 (s3cold), DuckDB ties Lakeserve (0.96× geomean, 0.93× total) and ClickHouse is 2.46× slower.

## Correctness

260 answer pairs (warm, fuzz, cold and s3cold, same SQL text) were compared against Lakeserve's: rows in order, numbers within a relative 1e-9, text exact. There were **0 mismatches and 0 errors or timeouts**. Every engine also gave the same answer each time it ran the same text.

## Failed and abandoned attempts (kept, not counted)

- 06:13 UTC: Lakeserve's first run aborted at its 6th cold restart. systemd's start-rate limit refused `systemctl start` ("start request repeated too quickly"). Its warm and fuzz numbers matched the later run (warm sum within 3%); its logs are in `results/attempt1/` beside the harness. Fix: `StartLimitIntervalSec=0` on both services, and the harness calls `reset-failed` before each start.
- 06:13 UTC: ClickHouse's first run aborted at the first s3cold step, because `SYSTEM DROP FILESYSTEM CACHE` returns an empty body that the client tried to parse as JSON. This was fixed in the client. Both engines were then rerun in full (Lakeserve 06:22, ClickHouse 06:23); the numbers above come from those reruns. DuckDB's first run (06:20) completed and is used.

## Caveats

- **Smoke, not final:** this is the current main, not the phase 2 candidate build. Databricks and Snowflake did not run.
- **Cold numbers are one run per preset**, so they are noisy. For example, DuckDB's campaign_revenue was 991 ms cold but 605 ms s3cold, though both read S3.
- **Small data:** about 1 GB on disk, so warm runs fit in memory and the page cache on every engine. These are latency-bound dashboard queries.
- **Data-cache asymmetry is the engines' own:** Lakeserve and ClickHouse keep data on NVMe across restarts, while DuckDB has no disk cache. The s3cold row is the symmetric comparison.
- The fuzz windows were drawn from profiled value domains (seed 113). Fuzzed medians are over different variants, so they compare engines on the same five texts, not against warm.

## Files

- Harness: `~/.capy/work/embb113/race/harness/` on Research (`race.py`, `presets.py`, `compare.py`, `smoke.sh`, `userdata/`), mirrored to `s3://lakeserve-bench-289473115160-usw2/tmp/embb113-race/harness/`.
- Raw: `raw/2026-11-29-iceberg-race-smoke-{lakeserve,clickhouse,duckdb}.json` (every run, with answers).

## Cost

Three m8gd.xlarge on demand for 06:08 to 06:38 UTC (0.50 h each) × $0.23064/h = **$0.35**, plus about $0.01 for copying the 189 MB binary three times from us-west-2. EBS and S3 requests are negligible. **Total about $0.36.** All three instances were terminated at 06:38 UTC, and termination was verified. The security group sg-0a039adb348a94d9f, the key pair embb113-race (us-east-1) and the IAM role/instance profile embb113-race-host are kept for phase 2; they cost nothing.

## Addendum (2026-11-29 06:40–06:50 UTC): Databricks lane prep and adapter smoke

This is phase 2 prep, not a race result: one warm-up round plus **one** measured round, only to prove the Databricks adapter works and answers correctly.

- **Our own copy:** `apps/strand-demo/src/strand_demo/load_databricks.py` (embrasure main 8101ec186, unmodified) loaded the copy into **`tpcds_bench.embb113_race`**, a schema in the catalog our principal (lakeserve-bench) owns, on our own warehouse. Victor's warehouse 4eaad79d1b801b00 and `workspace.strand_demo` were not touched.
  - **Input:** the script's inputs were built from the same Iceberg tables every other engine reads, with DuckDB 2.0.1 on a loader host (m8gd.xlarge i-05cb4eaaaf65363a9, now terminated). The events table holds ts as epoch milliseconds, which is the script's input format, and the source has 0 rows with sub-millisecond ts, so nothing was truncated. Users and hr_events went in as Parquet, ordered by key.
  - **Row counts:** Delta tables `lake_events` 100,137,865, `users` 553,000 and `hr_events` 18,142,890 equal the Iceberg sources exactly (the script's own check, and recounted with DuckDB against Glue). The load also built `events` (the same rows, ts as BIGINT), which the race doesn't read. It took 207 s.
- **Warehouse:** **embb113-race-S** (id 427f9084e3fab66c), Serverless SQL PRO, Small, 1 cluster, Photon, auto-stop 5 min, tags Owner=capy-jacob and Stream=embb113-race; dbsql 2026.46. A warehouse has no result-cache switch, so the adapter turns the result cache off per statement, as the race service does: `BEGIN EXECUTE IMMEDIATE 'SET use_cached_result = false'; <query>; END`. Query history shows **`result_from_cache = false` on all 20 statements**.
- **Client:** `race.py databricks --phases warm --rounds 1` ran from the loader host in us-east-1. Client time is the Statement Execution API round trip, including polling. Server time is query history `total_time_ms`, which the harness now collects.

| Preset | Databricks client ms | Databricks server ms | Lakeserve warm median (smoke) |
|---|--:|--:|--:|
| campaign_revenue | 1079.2 | 852 | 164.0 |
| campaign_week | 1153.0 | 920 | 145.2 |
| attrition_2025 | 817.0 | 583 | 37.6 |
| engagement_trend | 881.4 | 605 | 75.3 |
| time_off | 942.8 | 692 | 63.3 |
| team_adoption | 924.0 | 651 | 144.3 |
| spend_by_plan | 903.3 | 688 | 609.7 |
| by_event | 1520.1 | 1289 | 915.0 |
| incident_week | 927.8 | 675 | 65.6 |
| model_spend | 839.4 | 642 | 502.3 |

**Correctness:** the 20 answers (warm-up and measured round) are identical to Lakeserve's smoke answers for the same texts, with 0 errors.

**Cost:** the warehouse ran 06:40:30–06:49:45 (creation start, load, smoke, then stopped by hand). That is 9.3 min × $8.40/h (12 DBU × $0.70) ≈ **$1.30**. The loader host ran 0.125 h × $0.23064 ≈ $0.03. Prep total ≈ **$1.33**.

**Not done yet:** Snowflake waits for BENCH_MONITOR quota. The full phase 2 race waits for the candidate build.
