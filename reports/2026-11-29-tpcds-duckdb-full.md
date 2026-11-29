# DuckDB to the ClickHouse standard: full TPC-DS ladder, many users, sf1 suite and price ladder (EMBB-113, 2026-11-29)

Stream "duckdb", thread EMBB-113. This is phase 2: the full run that follows the design and smoke record `2026-11-29-tpcds-duckdb-design-and-smoke.md`. Every protocol, setting and harness change is the one described there, except where this record says otherwise. Phase 2 ran from 07:38:56 to 13:04:59 UTC on 2026-11-29.

**Question.** How does DuckDB do under the standards the ClickHouse comparison used: matched-price hardware, the same Iceberg tables and its own native storage, TPC-DS SF100 and SF1000 with the published statements and parameter sets, the published cold, warm and fuzzed protocols, the many-users BI mix, and the sf1 Snowflake comparison suite? Two follow-ups: why are a few SF1000 Iceberg statements slow, and how does DuckDB do on one m8gd.48xlarge, the closest single box to Lakeserve 16 workers at $15/h?

## Short answer

- **On its own storage, DuckDB is the fastest engine measured at this price.** It is 2.6× faster than the candidate Lakeserve on 4 workers on the typical statement, at SF100 and at SF1000 (warm geomean over 94: 0.098 s against 0.253 s, and 0.703 s against 1.842 s). It runs the whole suite 2.4× faster at SF100 and 1.9× faster at SF1000. It is also faster on 98 of 103 statements at both scale factors. On many users, it has 2.6× Lakeserve 4w's throughput at both scale factors.
- **On the same Iceberg tables, DuckDB is level with Lakeserve 4w at SF100 and behind it at SF1000.** At SF100 warm: 0.260 s against 0.253 s on the typical statement, a shorter suite (42.6 s against 51.1 s), and the same many-users throughput (23.8k against 24.6k statements per hour). At SF1000, Lakeserve is 1.33× faster warm and 1.29× faster on the first read from S3. Spilling the file cache to NVMe narrows the warm gap to 1.08×.
- **The slow SF1000 Iceberg statements come from cache capacity, not from missing pushdown.** DuckDB keeps S3 bytes in memory inside `memory_limit` (200 GiB). The 254 GB of SF1000 Iceberg data does not fit, so every warm pass re-read about 245–250 GB from S3. The same filters and dynamic filters reach `ICEBERG_SCAN` as reach the native scan.
- **On the m8gd.48xlarge ($11.07/h against $15.00/h), DuckDB native beats Lakeserve 16 workers.** Its typical statement is 1.18× faster and its suite takes the same time. DuckDB on Iceberg on the same box is 1.9× slower than Lakeserve 16w.
- **Every answer is right.** No error, timeout or OOM occurred in any pass. Every TPC-DS answer equals the DuckDB 2.0.1 oracle except q65, the known case of ties under LIMIT. Every sf1 answer equals Lakeserve's.

## Builds, hardware, settings

- **DuckDB 2.0.1** `v2.0.1 (8d78114e90)` from PyPI, Python embedded. Extensions: iceberg `f979b5b28a`, httpfs `f71cfdb4bf`, aws `9ba41b09a0`, avro `4176191c96`. This is the same release as the oracle. The version string, extension hashes and settings are recorded on every statement row.
- **Box A, matched price:** m8gd.16xlarge i-0232d1baec3db06d4 (64 vCPU Graviton4, 256 GB, 2 × 1.9 TB NVMe RAID0), on-demand, us-west-2. It is priced at **$3.69/h** (list price $3.69024), the box and price ClickHouse got. Lakeserve 4 workers costs $3.92/h. Settings: `threads=64`, `memory_limit=200GiB`, `temp_directory=/mnt/nvme/duck-tmp`, `enable_external_file_cache=true`. Statement timeouts are 900 s at SF100 and 1800 s at SF1000.
- **Box B, price ladder:** m8gd.48xlarge i-086fdd956b170eca1 (192 vCPU, 768 GiB, 6 × 1.9 TB NVMe RAID0), us-west-2a. Settings: `threads=192`, `memory_limit=600GiB`, timeout 1800 s. **It ran as Spot**, because the account's on-demand vCPU quota (300) did not allow another 192 vCPUs. **It is priced at the on-demand list price, $11.07/h** ($11.07072); Spot was about $3.9/h at the time. Spot does not change the hardware, and the box was not interrupted.
- **Data:** for Iceberg, Glue `lakeserve_tpcds_bench_sf100` / `_sf1000` (Iceberg v2 at s3://lakeserve-bench-289473115160-usw2/tpcds-bench/iceberg/) and `lakeserve_sfbench` for sf1, all read only. These are the same files Lakeserve and ClickHouse-on-Iceberg read. For native, `/mnt/nvme/db/tpcds_sf{100,1000}.duckdb`, loaded with `CREATE TABLE AS SELECT *` from the dsdgen Parquet that ClickHouse MergeTree was loaded from. The tables have no sort key and no indexes. Loading took 37 s at SF100 (30.8 GB file) and 174 s at SF1000 (301.8 GB) on box A.
- **Iceberg configurations:** `iceberg-st60` is the primary row: `MAX_TABLE_STALENESS '60 seconds'`, mirroring ClickHouse's `iceberg_metadata_staleness_ms=60000`. `iceberg-default` is the shipped default, which re-reads metadata on every statement. `iceberg-st60-spill` is st60 plus `SET external_file_cache_spill=true`, so blocks evicted from the in-memory file cache go to the NVMe temp directory instead of being dropped. Spill is not DuckDB's default.
- **No result cache.** DuckDB has none. Warm data comes from the buffer pool, the in-memory external file cache (Iceberg) and the OS page cache (native).
- **Protocols** (as in the smoke record; one process per configuration, run in sequence on an otherwise idle box):
  - Cold: page cache dropped and a fresh process, one `qual` pass. For native this is "cold, data on local disk"; for Iceberg it is "cold, first read from S3".
  - Warm: 3 passes at SF100 and 2 at SF1000; median per statement.
  - Fuzzed: seeds 11/23/37/59 at SF100 and 11/23 at SF1000, one pass each; geomean over seeds per statement.
  - Each cold protocol was run twice (the `-r` runs, cold only). The shipped-default rows ran cold and warm only, as agreed.
  - "geo94" is the geomean over the 94 statements ClickHouse answers, the published geomean set. "suite" is the sum over all 103 statements. Times are client wall time, including fetching every row.
- **S3 bytes:** each statement records the bytes the box received on its network interface (`rx_mb`), which on these boxes is S3 traffic.

## TPC-DS results at matched price (box A, $3.69/h, against Lakeserve 4 workers, $3.92/h)

Lakeserve is the candidate build (main + #367 + #368, DataFusion fork #126) from `2026-11-29-tpcds-candidate-ladder-many-users.md`, which was not rerun here. ClickHouse numbers are the published ones (geo94 only). All times are in seconds, shown as geo94 / geo103 / suite.

**SF1000**

| | cold over local disk | cold, first read from S3 | warm | fuzzed (geo94 / all) |
|---|--:|--:|--:|--:|
| **DuckDB native** | **0.742** / 0.769 / 244.7 (repeat 0.746 / 0.772 / 241.9) | – | **0.703** / 0.732 / **246.4** | **0.734** / 0.764 |
| **DuckDB on Iceberg, staleness 60 s (primary)** | – | 2.715 / 2.784 / 633.1 (repeat 2.765 / 2.835 / 697.6) | 2.454 / 2.547 / 580.4 | 2.638 / 2.723 |
| DuckDB on Iceberg, shipped default | – | 3.164 / 3.234 / 661.4 | 2.827 / 2.928 / 591.9 | – |
| DuckDB on Iceberg, staleness 60 s + file cache spill to NVMe | – | 2.499 / 2.566 / 607.1 | 1.996 / 2.084 / 486.0 | 2.038 / 2.124 |
| Lakeserve candidate 4w | 1.895 / 2.007 / 455.6 | 2.101 / 2.208 / 464.7 | 1.842 / 1.967 / 457.9 | 1.907 / 2.029 |
| ClickHouse MergeTree (published) | 2.240 | – | 2.172 | – |
| ClickHouse on Iceberg (published) | – | 3.873 | 3.264 | – |

**SF100**

| | cold over local disk | cold, first read from S3 | warm | fuzzed (geo94 / all) |
|---|--:|--:|--:|--:|
| **DuckDB native** | **0.113** / 0.116 / 23.3 (repeat 0.114 / 0.116 / 23.3) | – | **0.098** / 0.101 / **21.4** | **0.099** / 0.102 |
| **DuckDB on Iceberg, staleness 60 s (primary)** | – | 0.381 / 0.388 / 56.9 (repeat 0.367 / 0.375 / 55.2) | 0.260 / 0.271 / 42.6 | 0.285 / 0.296 |
| DuckDB on Iceberg, shipped default | – | 0.766 / 0.782 / 93.3 | 0.638 / 0.655 / 78.9 | – |
| Lakeserve candidate 4w | 0.312 / 0.324 / 58.1 | 0.383 / 0.391 / 66.7 | 0.253 / 0.267 / 51.1 | 0.264 / 0.276 |
| ClickHouse MergeTree (published) | 0.331 | – | 0.321 | – |
| ClickHouse on Iceberg (published) | – | 0.642 | 0.455 | – |

- **Native vs Lakeserve 4w.** Warm, DuckDB native is 2.6× faster on the typical statement at both scale factors. It runs the suite 2.4× faster at SF100 and 1.9× faster at SF1000, and is faster on 98/103 statements at both. On cold over local disk, it is 2.8× faster at SF100 (0.113 against 0.312) and 2.6× at SF1000 (0.742 against 1.895). Against ClickHouse MergeTree warm, it is 3.3× (SF100) and 3.1× (SF1000) faster on the typical statement.
- **Iceberg vs Lakeserve 4w.**
  - SF100: level. Warm is 0.260 against 0.253 (Lakeserve 1.03× faster), but DuckDB has the shorter suite (42.6 against 51.1 s). The first read from S3 is the same: 0.381 / 0.367 against 0.383. Fuzzed, Lakeserve is 1.08× faster.
  - SF1000: Lakeserve is 1.33× faster warm (suite 1.27×), 1.29× faster on the first read from S3 and 1.38× fuzzed. DuckDB is faster on 39/103 statements at SF100 and 31/103 at SF1000 (warm).
  - Against ClickHouse on Iceberg warm, DuckDB is 1.75× faster at SF100 and 1.33× at SF1000.
- **Staleness matters at SF100.** The shipped default is 2.5× slower warm (0.638 against 0.260), because every statement fetches the Glue table, the metadata JSON, the manifest list and the manifests again. At SF1000 the difference is 15% (2.827 against 2.454).
- **Repeats:** the second cold pass is within 4% of the first on the typical statement in every configuration. The Iceberg SF1000 suite varies more (633 against 698 s), because the cold pass's own re-reads depend on what the cache evicts (see below).
- **Cost of one warm suite at list price:** DuckDB native $0.022 (SF100) and $0.25 (SF1000); Iceberg st60 $0.044 and $0.60; spill $0.50 at SF1000. Lakeserve 4w is $0.056 and $0.50.

## Price ladder (box B, m8gd.48xlarge at $11.07/h, against Lakeserve 16 workers at $15.00/h), SF1000

| | cold (native: local disk; Iceberg: first read from S3) | warm | fuzzed (geo94 / all) | warm suite cost |
|---|--:|--:|--:|--:|
| **DuckDB native, 48xl** | 0.677 / 0.686 / 170.1 | **0.544** / 0.560 / **138.8** | **0.535** / 0.553 | $0.43 |
| **DuckDB on Iceberg st60, 48xl** | 1.789 / 1.837 / 373.0 | 1.230 / 1.290 / 227.8 | 1.300 / 1.358 | $0.70 |
| Lakeserve candidate 16w | NVMe-cold 0.710 / 0.745 / 148.0; S3-cold 0.856 / 0.890 / 163.2 | 0.643 / 0.681 / 143.3 | 0.676 / 0.718 | $0.60 |

- **Native:** at 26% lower price, DuckDB is 1.18× faster than Lakeserve 16w on the typical warm statement. Its suite is level (138.8 against 143.3 s), and it is faster on 74/103 statements. Fuzzed it is 1.26× faster, and cold over local disk 1.05× faster.
- **Iceberg:** Lakeserve 16w is 1.9× faster warm (suite 1.6×), and 2.1× faster on the first read from S3. DuckDB is faster on 16/103 statements.
- **Scaling from 64 to 192 vCPU:** warm native goes from 0.703 to 0.544 (1.3×) and Iceberg from 2.454 to 1.230 (2.0×). The Iceberg gain is mostly cache capacity: with 600 GiB, both warm passes received 0 GB from S3, against about 245–250 GB each on box A.
- Box B ran SF1000 only, without repeats or many users, as agreed. Its oracle check is the same as box A's (306/309, see Correctness).

## Why the slow SF1000 Iceberg statements are slow (q68, q79, q72)

Method: for each of q68, q79, q72, q37 and q03, a fresh process ran the statement twice (qual seed), then ran `EXPLAIN ANALYZE` on it, recording the S3 bytes received for each run. This was done native and on Iceberg st60 on box A (`diag.py`; output in the S3 tarball under `diag/`).

| Statement | Iceberg run 0 | Iceberg run 1 | native run 0 | native run 1 | Iceberg in the ladder, warm (S3 bytes received in the warm passes) |
|---|--:|--:|--:|--:|--:|
| q68 | 54.4 s, 30.9 GB | 1.85 s, 0 | 4.79 s | 0.42 s | 44.5 s (52 GB) |
| q79 | 5.5 s, 11.5 GB | 2.69 s, 0 | 1.86 s | 0.78 s | 25.6 s (10 GB) |
| q72 | 44.8 s, 14.2 GB | 2.59 s, 0 | 3.15 s | 3.43 s | 29.0 s (24 GB) |
| q37 | 0.90 s, 0.06 GB | 0.41 s, 0 | 0.34 s | 0.15 s | 7.4 s (3 GB) |
| q03 | 7.2 s, 14.2 GB | 1.05 s, 0 | 1.34 s | 0.17 s | 0.90 s (0 GB) |

- **Cache misses.** When a statement's data is in the file cache, q68 on Iceberg takes 1.85 s, against 44.5 s in the ladder's warm passes. In the ladder, the suite's working set (all of SF1000 Iceberg, 254 GB) exceeds `memory_limit` (200 GiB). The cache therefore evicts what later statements need, and each warm pass re-received about 245–250 GB (cold pass 320 GB, warm passes 250.5 and 244.4 GB, fuzz 540 GB over 2 seeds). Even the cold pass reads about 70 GB more than the data's size. Three results confirm capacity as the cause:
  1. With spill to NVMe on box A, the warm passes received 2.3 and 2.0 GB and the cold pass 183 GB.
  2. With 600 GiB on box B, the warm passes received 0 GB and the cold pass 181 GB.
  3. In-cache warm geo drops to 1.996 (spill) and 1.230 (box B).
- **No missing pushdown.** `EXPLAIN ANALYZE` shows the same predicates in `ICEBERG_SCAN` as in the native `Table Scan`. That includes the constant filters (`ss_store_sk IN (…37 stores)`, `d_year`, `d_dom`) and the join-derived dynamic filters (`ss_sold_date_sk IN PRF(d_date_sk)`, `ss_customer_sk IN PRF(c_customer_sk)`, `ss_hdemo_sk IN PRF(hd_demo_sk)`). Neither mode prunes store_sales row groups: q68 scans 1,144/1,144 row groups in 802 Iceberg files, and 24,694/24,694 natively. Neither layout is sorted on the filter columns, and Iceberg is not partitioned on them. Native q72 does prune `inventory` and `catalog_returns` (1,353/6,714 and 263/1,234 row groups), because their native row groups follow the load order; the Iceberg files read in full (16 and 61 files). Pruning is not what makes q72 slow on Iceberg, though: in cache, Iceberg q72 takes 2.59 s, against 3.43 s native.
- **What remains once data is in cache:** q68 on Iceberg is 1.85 s against 0.42 s native (4.4×), and q79 2.69 against 0.78 s. This is Parquet decoding against DuckDB's own format, inferred from the plans showing the same operators and row counts. It was not measured separately.
- No tuning was done around these findings, as agreed.
- **Native also misses at SF1000 on box A.** Native warm (0.703) is barely faster than native cold (0.742), and q68 native takes 3.5 s warm in the ladder against 0.42 s on its second run in a fresh process. The 301.8 GB native file does not fit in the 200 GiB buffer pool, so warm passes read evicted blocks back from NVMe. On box B (600 GiB), native warm is 0.544 against 0.677 cold.

## Spill A/B (`external_file_cache_spill`, SF1000 Iceberg st60, box A)

| | cold: geo94 / suite (S3 GB received) | warm (S3 GB, pass 0 / pass 1) | fuzzed geo94 (S3 GB) |
|---|--:|--:|--:|
| no spill (primary) | 2.715 / 633.1 (320.5) | 2.454 / 580.4 (250.5 / 244.4) | 2.638 (568.1) |
| **spill to NVMe** | **2.499** / 607.1 (183.4) | **1.996** / 486.0 (**2.3 / 2.0**) | **2.038** (30.5) |

- The S3 counters confirm that spill made the warm passes local: 4.3 GB received over two warm passes, against 495 GB without spill. Warm is 19% faster on the typical statement and the suite 16% shorter. It is still 1.6× slower than box B, where the cache stays in memory.
- **There is no "cold, data on local disk" pass for DuckDB on Iceberg, even with spill.** The spill files belong to the process. After the spill process exited, the temp directory held 9.3 MB and no files. DuckDB has no persistent local copy of S3 data, so every new process reads S3 again. A restart therefore costs DuckDB-on-Iceberg a full S3-cold pass, whereas Lakeserve and ClickHouse keep their NVMe caches across restarts.

## Many users (BI mix, box A, 60 s warm-up + 300 s measured per level, one sample each)

This is the published conc.py mix: 21 store-sales statements × 5 parameter sets, with N users each running statements back to back on its own DuckDB cursor in one process. Lakeserve numbers are the candidate's, ClickHouse's are the published ones; neither was rerun. The DuckDB cells show QPH and p50 / p95 / p99 in seconds.

| SF100 | 1 user | 16 users | 32 users | 64 users |
|---|--:|--:|--:|--:|
| **DuckDB native** | 36,840 (0.08 / 0.30 / 0.31) | 62,820 (0.70 / 2.18 / 2.79) | **64,680** (1.30 / 4.05 / 4.89) | 62,496 (2.55 / 8.69 / 10.22) |
| **DuckDB on Iceberg st60** | 13,044 (0.23 / 0.41 / 0.43) | **23,820** (0.95 / 10.03 / 11.85) | 23,676 (1.55 / 15.36 / 18.14) | 23,268 (3.10 / 31.30 / 35.46) |
| Lakeserve candidate 4w | 13,020 | 24,240 (2.07 / 4.74 / 7.31) | 24,636 | 23,904 (8.78 / 17.91 / 23.56) |
| Lakeserve candidate 16w ($15/h) | 27,120 | 73,560 | 77,820 | 77,556 |
| ClickHouse (published) | 10,380 | 13,344 | 13,284 | 13,548 |

| SF1000 | 1 user | 16 users | 32 users | 64 users |
|---|--:|--:|--:|--:|
| **DuckDB native** | 6,168 (0.45 / 1.20 / 2.78) | **7,104** (6.96 / 16.85 / 29.23) | 6,696 (11.77 / 45.09 / 53.22) | 7,032 (31.88 / 65.40 / 86.37) |
| Lakeserve candidate 4w | 2,100 | 2,736 (14.28 / 34.03 / 148.36) | 2,712 (34.44 / 76.96 / 158.45) | – |
| Lakeserve candidate 16w ($15/h) | 6,180 | 10,368 | 10,320 | – |
| ClickHouse (published) | 1,236 | 1,284 | 1,416 | – |

- **DuckDB native saturates at about 63–65k QPH at SF100 and 7k at SF1000.** That is 2.6× Lakeserve 4w at both scale factors and 4.8–5× ClickHouse, all at matched price. At SF100, it reaches 83% of Lakeserve 16 workers' throughput at a quarter of the price. Like the other engines, it saturates from 16 users; beyond that, latency grows linearly with users.
- **DuckDB on Iceberg at SF100 matches Lakeserve 4w's throughput** (23.8k against 24.2k at 16 users), but its latency is bimodal. Its medians are lower (0.95 s against 2.07 s at 16 users), and 17% of its statements at 16 users took over 5 s, so its p95 is twice Lakeserve's (10.0 s against 4.7 s). Every BI statement's median at 16 users is at most 1.6 s, and the slow ones are spread evenly over the window (not at the 60 s metadata refresh). **The cause was not diagnosed.**
- **SF1000 native at 64 users reaches the memory limit.** DuckDB's own memory reached 214.7 GB, which is `memory_limit`; process RSS was 218 GB and the OS had 43 GB available. Nothing failed, but the tail grew (p99 86 s, max 121 s). The slowest statements under load at 32 users were q59 (31.6 s, against 2.8 s alone), q68 (28.3 against 0.43 s) and q89 (23.0 against 0.49 s).
- Peak RSS at SF100: 26.5 GB native and 25.2 GB Iceberg (at 64 users).
- **Errors: none.** Every statement returned one digest across all users and levels (0 statements with more than one digest, in all three runs).
- SF1000 on Iceberg was not run with many users (not in the agreed plan). DuckDB is embedded, so the users share one process with the harness, and there is no client network hop (see Caveats).

## sf1 Snowflake comparison suite (DuckDB on Iceberg st60, box A)

This uses `bench.py run --engines duckdb-iceberg --runs 5`: 6 rounds, median of rounds 2–6, first round in parentheses. The kit (`sf1kit/bench.py`) differs from the Snowflake stream's `phase2-prepared/bench.py` only by the added `DuckDBIceberg` engine class and its selector; the `FUZZ` and `FUZZ_EXTRA` tables are byte-identical. It ran std and heavy, each warm, fuzzed (variants 0–5) and fuzzed-extended (variants 6–11).

Lakeserve is main e93bfb87 on 4 × m8gd.4xlarge + m8gd.large at $3.87/h, and Snowflake is Large, both from `2026-11-28-sf1-main-e93bfb87-vs-snowflake-large-partial.md` (not rerun). Snowflake completed only heavy warm (3 rounds) before its credit cap, so there is no Snowflake number for the other five suites.

| Suite total (s, sum of medians) | DuckDB on Iceberg ($3.69/h) | Lakeserve e93bfb87 ($3.87/h) | Snowflake Large |
|---|--:|--:|--:|
| heavy warm | 258.2 (83.4 without h06) | **71.1** (55.8) | 148.3 (113.3) |
| std warm | 40.1 | **24.1** | – |
| heavy fuzzed | 178.9 | **84.8** | – |
| std fuzzed | 36.6 | **23.9** | – |
| heavy fuzzed-extended | 110.5 | **69.9** | – |
| std fuzzed-extended | 28.2 | **23.2** | – |

Per query, the medians (first round in parentheses) are:

- **heavy warm, DuckDB:** h01 9.77 (15.92), h02 17.35, h03 8.24, h04 9.58, h05 10.47, **h06 174.77 (185.54)**, h07 15.96, h08 12.03.
  - Lakeserve: 6.71, 5.37, 6.82, 17.72, 5.32, 15.29, 10.08, 3.75.
  - Snowflake: 10.77, 12.37, 12.07, 25.66, 10.48, 35.00, 34.88, 7.10.
- **std warm, DuckDB:** q01 0.80 (6.96), q02 1.37, q03 1.16, q04 2.30, q05 1.25, q06 12.03, q07 1.20, q08 11.43, q09 2.77, q10 2.64, q11 3.13.
  - Lakeserve: 0.24, 1.52, 1.63, 2.69, 2.20, 5.53, 0.57, 2.55, 1.99, 2.14, 3.04.
- The full tables for all six suites are in the S3 tarball (`sf1/results/sf1-*/results.md`).

Lakeserve wins every sf1 suite: 1.2–3.6× on the totals, and 1.5× on heavy warm without h06.
- DuckDB beats Snowflake Large on 5 of 8 heavy-warm statements (h01, h03, h04, h05 by 0.01 s, and h07), and is slower on h02, h06 and h08. Without h06, its heavy total is 26% below Snowflake's (83.4 against 113.3 s).
- DuckDB beats Lakeserve on h04 (9.58 s against 17.72 s), q02, q03, q04 and q05.

**Anomalies, not explained:**
- **h06** takes 175 s warm (180 s on the first fuzzed variant, then 37 s median over the variants). At 11:54Z, during heavy warm, the box had 204 GB of memory in use and 83 GB in the temp directory, so h06 spills a large intermediate. Its answer is correct.
- **q06 and q08** take 11–12 s against 2.5–5.5 s on Lakeserve.
- **h01 fuzzed:** the median of 55.3 s against a first round of 14.7 s depends on the variant; Lakeserve shows the same pattern (23.4 s against 6.6 s).

## Correctness

- **Errors, timeouts, OOMs and process deaths: none,** in any pass of any configuration on either box, in the many-users runs and in sf1. Every step's log ended rc=0.
- **Against the DuckDB 2.0.1 oracle (`duckdb_nl`, compare.py):**
  - Configurations with every protocol: native and Iceberg st60 at SF100 had 511/515 identical; native, Iceberg st60 and Iceberg st60-spill at SF1000, on both boxes, had 306/309 identical.
  - qual-only runs: the `-r` repeats and the shipped default had 102/103 identical at both SF.
  - The only differences are **q65**, on every seed where it differs. q65 is the known case of ties under LIMIT 100: tied rows differ between runs of the same engine, the oracle included.
- **Native against Iceberg:** 511/515 identical at SF100 and 306/309 at SF1000, again differing only in q65.
- **q23b at SF1000** is correct in every DuckDB configuration. It is wrong only on Lakeserve builds with #364, which is a Lakeserve issue.
- **sf1:** every answer equals the recorded Lakeserve e93bfb87 answers, round by round (cmpans.py): heavy warm 8/8, std warm 11/11, heavy fuzzed 48/48, std fuzzed 66/66, heavy fuzzed-extended 48/48 and std fuzzed-extended 66/66. Heavy warm also equals Snowflake's answers (8/8). The other suites have no Snowflake answers to compare against.
- **Many users:** one digest per statement across every user and level.

## Caveats

- **Embedded client, no network hop.** DuckDB runs in the harness process. Each statement's time includes fetching every row into Python, but there is no network round trip. Lakeserve (Spark Connect) and ClickHouse (HTTP) were timed from a separate client box in the same zone. The result sets are small, so the advantage is small but in DuckDB's favour. In the many-users runs, it also means users share one process with no connection or protocol cost.
- **The native data is loaded from the same Parquet with no sort key.** No indexes, no constraints and no DuckDB-specific tuning were used. ClickHouse MergeTree tables were sorted by a primary key, because MergeTree requires one.
- **Single node against distributed.** DuckDB is one process on one box: it has no failover and cannot scale past one machine. Its whole working set competes for one box's memory, as the SF1000 cache misses and the many-users memory ceiling show. Lakeserve and ClickHouse were measured as their own deployments.
- The Lakeserve and ClickHouse figures are recorded numbers (candidate build 2026-11-29, ClickHouse 2026-11-26/28). They were not rerun in this window and ran on different hosts.
- Cold and fuzzed are single passes. SF1000 warm is the median of 2 passes. Each BI level is one 300 s sample.
- On box A at SF1000, both the Iceberg warm numbers and the per-statement warm numbers depend on which blocks survived eviction. For example, q23b took 14.4 s cold and 56.8 s warm on Iceberg st60. Per-statement warm numbers at SF1000 Iceberg on box A are therefore noisy. The suite-level numbers repeat within 4% (cold repeat).
- Box B was Spot (priced at on-demand list). Its 192 Spot vCPUs from 07:39 to 08:31 UTC may briefly have limited other streams' Spot launches.
- Box A ran the many-users runs and sf1 after the ladder in the same session. Each configuration started a fresh process with the page cache dropped, but the box itself was not rebooted.

## Spend (list price, on-demand rates)

| Item | Time (UTC) | Hours | Cost |
|---|---|--:|--:|
| Box A m8gd.16xlarge i-0232d1baec3db06d4, on-demand, $3.69/h | 07:38:54 – 13:07 (terminate) | 5.47 | $20.18 |
| Box B m8gd.48xlarge i-086fdd956b170eca1, Spot, priced at $11.07/h | 07:38:56 – 08:31:40 | 0.88 | $9.73 |
| S3 GET requests and Glue calls (about 3 TB received, all in-region) | | | under $0.50 |
| **Phase 2 total** | | | **about $30.4 of the $40 budget** |

Phase 1 (smoke) cost about $5.4, so the stream total is about $35.8. Both instances were terminated, and `aws ec2 wait instance-terminated` confirmed it: box B at 08:31:40Z, box A at 13:08Z. No Snowflake credits were used.

## Raw data

- Per-statement rows from every TPC-DS run on both boxes, with config, seed, pass, phase, version, seconds, rx_mb, rows and digest: `raw/2026-11-29-tpcds-duckdb-full-ladder.jsonl.gz`. 5,253 rows; the 48xl rows have config names ending `-48xl`.
- Per-statement summary: `raw/2026-11-29-tpcds-duckdb-full-perq.csv`. Columns: sf, config, q, ch94, cold, warm (median), fuzz (geomean over seeds), and S3 MB per phase.
- Many-users: `raw/2026-11-29-tpcds-duckdb-full-bi-conc.jsonl.gz`, with every query and the 2 s memory samples.
- Full answers, `EXPLAIN ANALYZE` output (`diag/`), sf1 results and answers, and all logs (load, p2a, per-step): `s3://lakeserve-bench-289473115160-usw2/tmp/embb113-duckdb/p2-16xl-results.tgz` (box A) and `…/p2-48xl-results.tgz` (box B). Copies are unpacked on Research at `~/.capy/work/embb113/duckdb/p2/{a,b}/`.
- Harness: `~/.capy/work/embb113/duckdb/bench/` (tpcds_bench.py, conc.py, load_native.py, duck-ladder.sh, p2a.sh, p2b.sh, an.py, diag.py, compare.py) and `sf1kit/` (bench.py, cmpans.py).
