# Iceberg race: Lakeserve vs ClickHouse, DuckDB and Databricks on the same Iceberg table (recorded 2026-11-20)

Filed 2026-11-28 from EMBB-113. The run itself was recorded by `apps/strand-demo/scripts/record_iceberg_race.py`, and its output is committed in embrasureai/embrasure at `apps/web/src/components/site/engines/recordings/iceberg.json` (last changed in b4d7dd786). This record restates that recording; no new measurements were taken.

**Question:** how fast does each engine answer short dashboard questions when it reads the same Iceberg data in S3, with no loading step?

## Setup

- **Data:** 100M product events and 553k users in Iceberg tables in S3, behind the Glue catalog.
- **Engines and hosts:**
  - Lakeserve: its own AWS m8gd.xlarge (4 vCPUs, 16 GiB, NVMe block cache), through Glue's Iceberg REST catalog, $0.23064/h.
  - ClickHouse 25.8: `icebergS3` on its own m8gd.xlarge, $0.23064/h.
  - DuckDB: the iceberg extension through Glue, 4 threads inside the race service's m8g.xlarge, $0.17952/h.
  - Databricks: Serverless SQL Small, reading its own loaded copy rather than the Iceberg table, $8.40/h (12 DBU at $0.70).
  - Snowflake: X-Small on its own loaded copy. Every query failed because the authentication token had expired.
- **Builds:** the recording doesn't hold the Lakeserve commit. The live demo service's build on 2026-11-20 is described in `infra/aws/strand_demo*.tf`.
- **Protocol:** requests went through https://contrastdb.com/api/public/strand-demo/iceberg. Each engine ran alone, one query at a time. One warm-up round was discarded, then the median of 5 rounds was taken. Result caches were not reported.

## Results (median ms)

| Preset | Lakeserve | ClickHouse | DuckDB | Databricks |
|---|--:|--:|--:|--:|
| Revenue by campaign | 192.6 | 1806.3 | 416.3 | 1065.2 |
| Ads cohort of one week | 175.5 | 1575.7 | 581.2 | 1155.9 |
| 2025 attrition by department | 41.8 | 847.2 | 223.2 | 895.0 |
| Engagement by department and year | 114.4 | 862.4 | 236.0 | 955.3 |
| Time off by location | 70.8 | 804.4 | 240.8 | 974.9 |
| Team seats by country | 174.2 | 2155.2 | 358.7 | 917.5 |
| Agent spend by plan | 646.1 | 3803.4 | 810.2 | 1009.3 |
| Events by type | 976.3 | 1825.4 | 1168.3 | 1492.6 |
| One week of tool errors | 73.5 | 975.1 | 295.6 | 931.8 |
| Model spend | 535.8 | 3373.7 | 707.5 | 1015.8 |
| **Sum** | **3001** | **18029** | **5038** | **10413** |

Compared with Lakeserve:

| Engine | Geomean ratio | Total ratio | Per-query range |
|---|--:|--:|--:|
| ClickHouse | 8.36× slower | 6.01× slower | 1.9–20.3× |
| DuckDB | 2.31× slower | 1.68× slower | 1.2–5.3× |
| Databricks | 5.54× slower | 3.47× slower | 1.5–21.4× |

**Correctness:** `matched` is true on all 10 presets, so every engine that answered returned the same rows.

## Caveats

- **Data size:** the data is small (100M events), so these are latency-bound dashboard queries, not TPC-DS-style joins.
- **Unequal storage:** Databricks reads its own loaded copy, and ClickHouse is shown reading Iceberg, which is not its fast path. The TPC-DS records compare ClickHouse on its own MergeTree storage.
- **Build not pinned:** the Lakeserve build isn't recorded in the output.
