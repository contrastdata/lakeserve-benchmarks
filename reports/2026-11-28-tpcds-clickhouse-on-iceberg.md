# TPC-DS SF100 and SF1000: ClickHouse reading Lakeserve's Iceberg tables from S3 (EMBB-113, 2026-11-28)

**Question:** in the earlier TPC-DS ladder, ClickHouse read its own MergeTree tables on local NVMe. How does it do when it reads the same Iceberg tables in S3 that Lakeserve reads, with no loading step?

## Setup

- **ClickHouse:** 26.11.4.11 (official apt `stable`; the earlier run used 26.11.2.4) on one m8gd.16xlarge (64 vCPU, 256 GB, 2 NVMe in RAID0) at $3.69/h, the same instance type and price as the MergeTree run.
  - **Tables:** `IcebergS3` tables (`tpcds_ice_sf100`, `tpcds_ice_sf1000`) over each Glue table's location in `s3://lakeserve-bench-289473115160-usw2/tpcds-bench/iceberg/lakeserve_tpcds_bench_sf{100,1000}.db/`. These are the Iceberg v2 tables Lakeserve reads (zstd Parquet, 256 MB target files). Access is through the instance role, with `s3_allow_server_credentials_in_user_queries=1`.
  - **Cache:** filesystem cache `s3_cache` on the NVMe RAID, with `max_size` 2000 GiB so that all of SF1000 fits. `enable_filesystem_cache=1` and `iceberg_metadata_staleness_ms=60000`, as in Lakeserve's `bench/clickhouse` baseline.
  - **Session settings:** the same as the MergeTree run: `use_query_cache=0`, `join_use_nulls=1`, `union_default_mode=DISTINCT`, `aggregate_functions_null_for_empty=1`, `cast_keep_nullable=1`, `prefer_column_name_to_alias=1` and `max_memory_usage=0`.
- **Client:** a separate m8gd.xlarge in us-west-2a. Same harness (`tpcds_bench.py`, now with `CH_DATABASE`), same statements (`queries/clickhouse`) and same `ladder.sh`.
- **Protocol:**
  - **Cold:** stop the server, wipe the filesystem cache, drop the page cache, then one pass over `qual`.
  - **Warm and fuzz:** 3 warm passes and fuzz seeds 11/23/37/59 at SF100 (900 s timeout); 2 warm passes and seeds 11/23 at SF1000 (1800 s timeout). This matches the MergeTree records.
- **Aborted attempt:** a first SF1000 attempt with a 900 s timeout was stopped after its cold pass and one warm pass (q14b and q50 timed out). It is kept as `aborted-t900-*` and not used.
- **Times:** SF100 ran 03:54–04:25 UTC and SF1000 06:15–13:16 UTC.
- **Lakeserve comparison:** the recorded fix1 runs (e93bfb87 + 2bb9d68d) on 4/8/16× m8gd.4xlarge from the ladder record. Their SF1000 q23b answers are wrong because of #364.

## Results (94 common statements, client wall time; warm is the median of passes; fuzz is the geomean over seeds per statement; from `summarize.py`)

| SF100 | $/h | cold geo | cold sum | warm geo | warm sum | fuzz geo | fuzz sum |
|---|--:|--:|--:|--:|--:|--:|--:|
| Lakeserve fix1 4w | 3.92 | 0.455 | 69.3 | 0.275 | 50.1 | 0.291 | 51.6 |
| Lakeserve fix1 16w | 15.0 | 0.299 | 48.4 | 0.151 | 24.2 | 0.166 | 26.5 |
| ClickHouse MergeTree (2026-11-26) | 3.69 | 0.331 | 191.8 | 0.321 | 203.7 | 0.327 | 221.2 |
| **ClickHouse IcebergS3** | 3.69 | 0.642 | 225.0 | 0.455 | 197.1 | 0.480 | 220.0 |

| SF1000 | $/h | cold geo | cold sum | warm geo | warm sum | fuzz geo | fuzz sum |
|---|--:|--:|--:|--:|--:|--:|--:|
| Lakeserve fix1 4w | 3.92 | 2.381 | 557.8 | 2.051 | 543.7 | 2.592 | 707.8 |
| Lakeserve fix1 8w | 7.61 | 1.404 | 285.0 | 1.182 | 266.9 | 1.195 | 276.5 |
| Lakeserve fix1 16w | 15.0 | 0.948 | 173.9 | 0.706 | 150.8 | 0.752 | 157.2 |
| ClickHouse MergeTree (2026-11-26) | 3.69 | 2.240 | 2764.0 | 2.172 | 2954.9 | 2.246 | 3080.3 |
| **ClickHouse IcebergS3** | 3.69 | 3.873 | 4834.0 | 3.264 | 4935.9 | 3.428 | 5022.3 |

These geomeans come from `summarize.py`, so Lakeserve 4w's SF1000 warm geo is 2.051 here and 2.081 in the Databricks record, which used a different statistic.

**Lakeserve 4w against ClickHouse on Iceberg, at matched price:**

| | SF100 | SF1000 |
|---|--:|--:|
| warm geo | 1.65× faster | 1.59× faster |
| warm sum | 3.9× faster | 9.1× faster |
| cold geo | 1.41× faster | 1.63× faster |
| cold sum | 3.2× faster | 8.7× faster |

At SF1000, a warm suite costs $5.06 on ClickHouse on Iceberg against $0.59 on Lakeserve 4w (8.5×).

**Selected SF1000 warm medians (s):**

| statement | Lakeserve 4w | ClickHouse MergeTree | ClickHouse Iceberg |
|---|--:|--:|--:|
| q95 | 1.5 | 609.5 | 394.6 |
| q14b | 27.1 | 1498.1 | 1135.0 |
| q67 | 56.3 | 431.8 | 449.2 |
| q72 | 2.7 | 23.6 | 65.6 |
| q04 | 22.7 | 32.5 | 18.9 |
| q78 | 139.2 | 20.7 | 20.6 |
| q22 | 2.5 | 0.6 | 0.8 |

ClickHouse on Iceberg is faster than on MergeTree for some large joins (q95, q14b, q88), but it is slower on most statements. Its warm geomean is 1.50× (SF1000) and 1.42× (SF100) its MergeTree figure. Lakeserve still loses q78 and q22.

## Correctness and errors

- **Answers:** identical counts to the MergeTree run. Against DuckDB with NULLS LAST, SF100 has 392 identical, 11 within 1e-4, 67 differ and 45 missing. SF1000 has 221 identical, 17 within 1e-4, 44 differ and 27 missing.
- **Errors:** the same 9 statements fail on every seed (q14a, q33, q47, q56, q57, q58, q60, q71, q75), with the same analyzer errors as before. There were no timeouts in the counted runs.

## Cost

The two instances ran from 03:50 to about 13:20 UTC, 9.45 h at $3.92/h, so about $37. That brings the EMBB-113 total, which is not billing-confirmed, to about $340.

## Caveats

- **ClickHouse version:** 26.11.4.11 against 26.11.2.4 for the MergeTree run, a patch-level difference.
- **Lakeserve numbers are recorded, not rerun:** they come from the 2026-11-26 runs on 4–16× m8gd.4xlarge. They were not rerun in the same window.
- **Cache:** ClickHouse's filesystem cache is sized to hold the whole dataset, the same allowance Lakeserve's NVMe block cache gets. Warm passes therefore read mostly from local NVMe after the cold pass.

## Raw data

- [results/statements/2026-11-28-tpcds-clickhouse-iceberg-sf100.csv](../results/statements/2026-11-28-tpcds-clickhouse-iceberg-sf100.csv) (raw records: `2026-11-28-tpcds-clickhouse-iceberg-sf100.jsonl.gz` in the raw-data release, [raw/MANIFEST.csv](../raw/MANIFEST.csv))
- [results/statements/2026-11-28-tpcds-clickhouse-iceberg-sf1000.csv](../results/statements/2026-11-28-tpcds-clickhouse-iceberg-sf1000.csv) (raw records: `2026-11-28-tpcds-clickhouse-iceberg-sf1000.jsonl.gz` in the raw-data release, [raw/MANIFEST.csv](../raw/MANIFEST.csv))
- Full answers on Research: `/mnt/flowbuild/agents/capy-jacob/tpcds-rerun/res-ice/clickhouse/`
