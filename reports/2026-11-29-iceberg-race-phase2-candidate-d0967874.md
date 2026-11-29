# Iceberg race, like-for-like, on the candidate build: Lakeserve vs ClickHouse, DuckDB and Databricks (phase 2)

Recorded 2026-11-29 from EMBB-113 (race stream, phase 2). This run supersedes the 2026-11-20 recording (`2026-11-20-iceberg-race-lakeserve-clickhouse-duckdb-databricks.md`) as the like-for-like comparison. The 2026-11-20 numbers stay as they were, since they may already have been quoted. **Snowflake has not run yet**: it waits for the BENCH_MONITOR quota and will be added as a dated section.

**Question:** on the compare page's 10 Iceberg dashboard presets, with every result cache off, ClickHouse given an NVMe cache, and each engine alone on an identical host, how much faster is Lakeserve's candidate build than ClickHouse, DuckDB and Databricks, warm, fuzzed and cold?

## Setup

The setup is the same harness and protocol as the smoke run (`2026-11-29-iceberg-race-smoke-own-hosts.md`, with full details). Only the differences and the exact builds are listed here.

- **Lakeserve candidate:** contrastdata/lakeserve **d096787403a1219972a4a71cbdc1dd05f3c86124** (the head of lakeserve#368, capy/union-to-workers; it contains origin/main e93bfb87 and the head of lakeserve#367, 2bb9d68d).
  - DataFusion fork contrastdata/datafusion **919bb6aee9460df866a77524707ad9234e3f7c5a** (datafusion#126: branch lakeserve 7473479b plus the q78 ordered-aggregate drain fix). arrow-rs fork **7d1954ae4e063c12ce189c8600d9df315e6a89b2**.
  - Profile fast-release, Rust 1.99.0, aarch64, built 2026-11-29T07:54:58Z on the dev box.
  - Binary `s3://lakeserve-bench-289473115160-usw2/tmp/embb113-candidate/d0967874/lakeserve`, sha256 **09d8decfb2a9acd3de57dceace84789f7374ee6ed3afd309c741530ac6207494**. The node's binary was checked against this sha256 before the run, and the run recorded it. It reports `lakeserve 0.1.8`.
  - Single node (`lakeserve start`, block cache on NVMe) with **`LAKESERVE_SESSION__LAKESERVE__REUSE__ENABLED=false`**, which turns off all cross-query reuse. The reuse check passed again: at the server's defaults no reuse appeared in 3 EXPLAIN ANALYZE runs, and in a control session with reuse on it appeared from the second run.
  - #367 and #368 change distributed plans, which a single node doesn't use. datafusion#126 changes ordered aggregation.
- **ClickHouse 26.11.5.8**: icebergS3 with a 150 GiB NVMe filesystem cache and `use_query_cache=0`. Warm rounds read 0 bytes from S3.
- **DuckDB 2.0.1**: iceberg f979b5b28a and aws 9ba41b09a0 extensions, Glue attach, 4 threads, 12.2 GiB memory limit.
- **Databricks:** Serverless SQL **Small**, warehouse `embb113-race-S` (427f9084e3fab66c, dbsql 2026.46, Photon, our own). It read its loaded Delta copy `tpcds_bench.embb113_race.{lake_events,users,hr_events}`, whose row counts equal the Iceberg tables exactly (see the smoke record's addendum). `use_cached_result = false` was set in every statement, and query history shows `result_from_cache = false` on every measured statement. The client ran on the DuckDB host (us-east-1) after DuckDB finished. Times are the client's Statement Execution API round trips; server times from query history are given below.
- **Hosts:** three new on-demand m8gd.xlarge in us-east-1a at $0.23064/h: Lakeserve i-0b6912ab3cf369d44, ClickHouse i-076a837c6ad98af75 and DuckDB/Databricks client i-0e344165e01289c2d. Data: Glue `strand_demo.*_iceberg` in `s3://embrasure-engine-compare-289473115160/iceberg/`, read in place, read-only.
- **Order:** one engine at a time: Lakeserve 07:58, ClickHouse 08:00, DuckDB 08:13, Databricks 08:14 (aborted, see below), Databricks warm and fuzz rerun 09:00 UTC.
- **Statistic:** warm is the median of 5 rounds after one discarded warm-up; fuzz is the median over 5 fuzzed rounds (seed 113, the same 50 texts for every engine, none repeated); cold and s3cold are one run per preset.

## Results (client wall-clock ms)

### warm (median ms, 5 rounds after 1 discarded warm-up)

| Preset | lakeserve | clickhouse | duckdb | databricks |
|---|--:|--:|--:|--:|
| campaign_revenue | 162.2 | 351.5 | 331.4 | 1109.8 |
| campaign_week | 144.5 | 564.8 | 499.0 | 1123.0 |
| attrition_2025 | 37.0 | 161.9 | 216.5 | 874.3 |
| engagement_trend | 75.9 | 211.7 | 240.0 | 848.6 |
| time_off | 62.5 | 219.6 | 285.0 | 923.5 |
| team_adoption | 142.5 | 235.9 | 361.3 | 937.8 |
| spend_by_plan | 601.1 | 1737.2 | 829.6 | 965.3 |
| by_event | 891.2 | 997.4 | 1196.0 | 1532.1 |
| incident_week | 65.6 | 232.4 | 298.1 | 926.7 |
| model_spend | 503.3 | 1551.8 | 676.4 | 896.9 |
| **Sum** | **2686** | **6264** | **4933** | **10138** |

clickhouse vs lakeserve: geomean ratio 2.71x, total ratio 2.33x, per-query 1.12-4.38x (10 presets)

duckdb vs lakeserve: geomean ratio 2.65x, total ratio 1.84x, per-query 1.34-5.85x (10 presets)

databricks vs lakeserve: geomean ratio 6.28x, total ratio 3.77x, per-query 1.61-23.63x (10 presets)

### fuzz (median ms, 5 fuzzed rounds, every text new)

| Preset | lakeserve | clickhouse | duckdb | databricks |
|---|--:|--:|--:|--:|
| campaign_revenue | 113.9 | 592.2 | 627.8 | 1241.4 |
| campaign_week | 178.0 | 774.8 | 674.2 | 1118.1 |
| attrition_2025 | 48.5 | 161.2 | 223.7 | 815.1 |
| engagement_trend | 63.0 | 204.1 | 231.7 | 864.3 |
| time_off | 91.8 | 200.3 | 289.5 | 927.3 |
| team_adoption | 96.3 | 374.6 | 480.6 | 881.1 |
| spend_by_plan | 350.3 | 1189.4 | 744.3 | 919.9 |
| by_event | 425.0 | 655.0 | 868.4 | 1271.9 |
| incident_week | 67.0 | 229.9 | 304.3 | 947.4 |
| model_spend | 376.5 | 1398.8 | 911.8 | 902.6 |
| **Sum** | **1810** | **5780** | **5356** | **9889** |

clickhouse vs lakeserve: geomean ratio 3.27x, total ratio 3.19x, per-query 1.54-5.20x (10 presets)

duckdb vs lakeserve: geomean ratio 3.49x, total ratio 2.96x, per-query 2.04-5.51x (10 presets)

databricks vs lakeserve: geomean ratio 7.23x, total ratio 5.46x, per-query 2.40-16.81x (10 presets)

### cold (median ms, one run after restart + page-cache drop)

| Preset | lakeserve | clickhouse | duckdb | databricks |
|---|--:|--:|--:|--:|
| campaign_revenue | 500.8 | 536.5 | 1023.5 | – |
| campaign_week | 354.5 | 750.0 | 926.2 | – |
| attrition_2025 | 260.9 | 292.2 | 497.3 | – |
| engagement_trend | 329.3 | 391.9 | 619.4 | – |
| time_off | 295.5 | 333.1 | 405.7 | – |
| team_adoption | 380.1 | 346.7 | 621.0 | – |
| spend_by_plan | 919.1 | 1949.9 | 1074.5 | – |
| by_event | 1123.7 | 1276.4 | 1374.4 | – |
| incident_week | 285.7 | 570.8 | 487.7 | – |
| model_spend | 801.6 | 2002.0 | 1046.1 | – |
| **Sum** | **5251** | **8450** | **8076** | **0** |

clickhouse vs lakeserve: geomean ratio 1.44x, total ratio 1.61x, per-query 0.91-2.50x (10 presets)

duckdb vs lakeserve: geomean ratio 1.64x, total ratio 1.54x, per-query 1.17-2.61x (10 presets)

### s3cold (median ms, one run after restart + page-cache drop + local caches wiped)

| Preset | lakeserve | clickhouse | duckdb | databricks |
|---|--:|--:|--:|--:|
| campaign_revenue | 990.8 | 2322.3 | 737.7 | – |
| campaign_week | 565.9 | 1968.2 | 826.9 | – |
| attrition_2025 | 390.6 | 1135.3 | 433.1 | – |
| engagement_trend | 614.4 | 1249.0 | 526.5 | – |
| time_off | 320.1 | 1156.7 | 440.0 | – |
| team_adoption | 674.6 | 1863.4 | 490.0 | – |
| spend_by_plan | 1265.5 | 3369.2 | 1113.3 | – |
| by_event | 1359.7 | 2169.7 | 1526.3 | – |
| incident_week | 455.8 | 1035.2 | 681.1 | – |
| model_spend | 1161.0 | 3284.2 | 1208.2 | – |
| **Sum** | **7798** | **19553** | **7983** | **0** |

clickhouse vs lakeserve: geomean ratio 2.58x, total ratio 2.51x, per-query 1.60-3.61x (10 presets)

duckdb vs lakeserve: geomean ratio 1.05x, total ratio 1.02x, per-query 0.73-1.49x (10 presets)

### Answers


370 answer pairs checked against lakeserve, 0 mismatched; 0 errors.

### Published race (2026-11-20, through the demo service) vs this warm median

| Preset | lakeserve published | lakeserve now | clickhouse published | clickhouse now | duckdb published | duckdb now | databricks published | databricks now |
|---|--:|--:|--:|--:|--:|--:|--:|--:|
| campaign_revenue | 192.6 | 162.2 | 1806.3 | 351.5 | 416.3 | 331.4 | 1065.2 | 1109.8 |
| campaign_week | 175.5 | 144.5 | 1575.7 | 564.8 | 581.2 | 499.0 | 1155.9 | 1123.0 |
| attrition_2025 | 41.8 | 37.0 | 847.2 | 161.9 | 223.2 | 216.5 | 895.0 | 874.3 |
| engagement_trend | 114.4 | 75.9 | 862.4 | 211.7 | 236.0 | 240.0 | 955.3 | 848.6 |
| time_off | 70.8 | 62.5 | 804.4 | 219.6 | 240.8 | 285.0 | 974.9 | 923.5 |
| team_adoption | 174.2 | 142.5 | 2155.2 | 235.9 | 358.7 | 361.3 | 917.5 | 937.8 |
| spend_by_plan | 646.1 | 601.1 | 3803.4 | 1737.2 | 810.2 | 829.6 | 1009.3 | 965.3 |
| by_event | 976.3 | 891.2 | 1825.4 | 997.4 | 1168.3 | 1196.0 | 1492.6 | 1532.1 |
| incident_week | 73.5 | 65.6 | 975.1 | 232.4 | 295.6 | 298.1 | 931.8 | 926.7 |
| model_spend | 535.8 | 503.3 | 3373.7 | 1551.8 | 707.5 | 676.4 | 1015.8 | 896.9 |

published clickhouse vs lakeserve: geomean 8.36x, total 6.01x

published duckdb vs lakeserve: geomean 2.31x, total 1.68x

published databricks vs lakeserve: geomean 5.54x, total 3.47x

**Databricks server time** (query history `total_time_ms`, median):
- warm: campaign_revenue 882, campaign_week 845, attrition_2025 598, engagement_trend 612, time_off 676, team_adoption 657, spend_by_plan 714, by_event 1258, incident_week 690, model_spend 637. That sums to 7,569 ms against 10,138 ms at the client.
- fuzz: 1001, 858, 598, 595, 663, 633, 623, 1008, 710, 681 in the same order.

Using server time, Databricks' warm total is 2.8× Lakeserve's client time, so the gap stays large either way.

**Databricks s3cold: partial, not rerun by decision. These log-only times are kept out of every ratio, table and headline.** The reason: the run aborted when its token expired (see below), and a rerun would cost about $7. From the aborted run's log, with answers not checked: each preset ran after the warehouse was stopped and started again (new compute, no local cache). Client times were campaign_revenue 5629, campaign_week 6377, attrition_2025 4311, engagement_trend 4793, time_off 4105, team_adoption 4651, spend_by_plan 3965 and by_event 4852 ms. incident_week and model_spend did not run. These times include the first query on fresh compute and are not comparable to a process restart.

## Against the smoke run (main e93bfb87) and the published race

- **Lakeserve, candidate vs main** (same hosts and protocol, different instances): warm sum 2686 vs 2722 ms (−1.3%), fuzz 1810 vs 1826 ms, s3cold 7798 vs 8197 ms, and cold 5251 vs 5803 ms (one run each, noisy). Every warm preset is within ±3%. **No regression.**
- **ClickHouse warm geomean gap:** published 8.36× → now **2.71×** (total 6.01× → 2.33×). The change is ClickHouse's own cache and version, not Lakeserve.
- **DuckDB:** 2.31× → **2.65×** geomean.
- **Databricks:** 5.54× → **6.28×** geomean (total 3.47× → 3.77×); its own times are within a few percent of the published ones.
- **Fuzzed** (no text repeats): ClickHouse 3.27×, DuckDB 3.49× and Databricks 7.23× slower than Lakeserve by geomean.
- **Cold, local caches kept:** ClickHouse 1.44× and DuckDB 1.64× slower than Lakeserve. **s3cold:** ClickHouse 2.58×, and DuckDB **ties** Lakeserve (1.05× geomean, 1.02× total; DuckDB wins 4 of 10 presets).

## Correctness

370 answer pairs were compared against Lakeserve on the same SQL text: warm and fuzz for all four engines, cold and s3cold for the three self-hosted ones. Rows were compared in order, numbers within a relative 1e-9 and text exactly. There were **0 mismatches and 0 errors or timeouts** in the measured runs, and every engine answered each repeated text the same way.

## Failed and abandoned run (kept, not counted)

- **Databricks, 08:14–08:59 UTC, aborted.** Warm and fuzz finished in about 2 minutes, with client times within 5% of the rerun's. Then each s3cold step (warehouse stop, then start) took about 5.7 minutes, because the serverless warehouse took that long to reach STOPPED. The OAuth token minted at 07:58 expired one hour later, after 8 of 10 presets. The query-history lookup then failed, and before the fix that failure also lost the output file, so the answers and server times of that run are gone; only its log survives (`results-p2/p2-databricks-aborted.log`).
  - **Fix:** the harness now writes its output even if the history lookup fails, and the warm and fuzz rerun used a freshly minted token. Databricks s3cold was not rerun: another 10 stop/start cycles would cost about $7 at 5.7 minutes each, which is beyond the phase 2 budget.

## Caveats

- **Snowflake is missing** and waits for its quota.
- **Different storage for Databricks:** it reads a loaded Delta copy, not the Iceberg table. Its client time includes the API's polling overhead, about 0.25 s per query (client minus server); the server times above remove it.
- **Noisy cold numbers:** cold and s3cold are one run per preset.
- **The engines' own cache designs:** Lakeserve and ClickHouse keep data on NVMe across restarts, and DuckDB keeps none, so s3cold is the symmetric cold comparison.
- **Small data:** about 1 GB of Parquet, so these are latency-bound dashboard queries on 4 vCPUs, not a throughput test.
- **No tuning:** every engine ran with defaults apart from the cache settings listed. The SQL is the published presets, unchanged.

## Files

- Raw: `raw/2026-11-29-iceberg-race-p2-{lakeserve,clickhouse,duckdb,databricks}.json`, plus `raw/2026-11-29-iceberg-race-p2-databricks-aborted.log`.
- Harness: `~/.capy/work/embb113/race/harness/` (`phase2.sh` is the run loop), mirrored to `s3://lakeserve-bench-289473115160-usw2/tmp/embb113-race/harness/`.

## Cost (list price)

- **EC2:** three m8gd.xlarge, 07:57–09:04 UTC (1.11 h each) × $0.23064/h = **$0.77**. All three were terminated at 09:03:48 UTC, and termination was verified.
- **Databricks, aborted run:** the warehouse was RUNNING, or stopping and starting again, from 08:14:47 to 08:59:40 (44.9 min). At most 44.9 min × $8.40/h = **$6.29**. That is an upper bound, because billing during the 5.7-minute stop windows is unclear.
- **Databricks warm and fuzz rerun:** 09:00:26–09:03, stopped by hand right after. About **$0.40**.
- **Phase 2 prep:** about **$1.33** (Databricks load and adapter smoke, plus the loader host; see the smoke record's addendum).
- **Phase 2 total so far: up to about $8.79** of the $10 phase 2 budget. Most of it is the aborted s3cold lane. The warehouse embb113-race-S is STOPPED and kept for the Snowflake-era rerun, should one be needed.
