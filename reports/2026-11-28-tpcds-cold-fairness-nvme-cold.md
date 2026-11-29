# TPC-DS SF100 and SF1000: cold-read fairness audit and NVMe-resident cold protocol for Lakeserve (EMBB-113, 2026-11-28)

**Question.** Jacob asked whether the published cold numbers compare like with like. ClickHouse on MergeTree keeps its data on local NVMe, so its "cold" pass reads local NVMe, while Lakeserve's published cold pass reads S3. This record (1) audits every published cold and warm protocol from the scripts and raw logs, (2) defines a fair NVMe-resident cold protocol, and (3) re-runs Lakeserve on 4 workers with S3-cold, NVMe-resident cold and warm passes, with per-node S3 request counters around every timed pass.

Runs: 2026-11-28 23:28 UTC to 2026-11-29 02:24 UTC. Stream "cold", thread EMBB-113.

## 1. Audit: what each published protocol really measured

Sources: `tpcds-rerun/ladder.sh`, `cluster.sh`, `ch-ud.sh`, `ch-ice-ud.sh`, `chice.sh`, `chice-restart.sh`, `dbx-ladder.sh`, `tpcds_bench.py`, the raw ladder logs and jsonl, the Databricks record, and for the Iceberg race `apps/strand-demo/src/strand_demo/{iceberg,engines}.py` and `infra/aws/templates/strand-demo-s3-{lakeserve,clickhouse}.sh.tftpl` in embrasureai/embrasure.

| Engine | Protocol | Where the bytes come from on the timed pass | What is cold | Fair? |
|---|---|---|---|---|
| Lakeserve (TPC-DS) | published cold | **S3** (verified now: 202 GB in 110k worker GETs at SF1000, 24 GB at SF100) | every process restarted (all in-memory caches: Iceberg manifests, Parquet metadata, join-build reuse), NVMe block cache wiped, OS page cache dropped | symmetric with ClickHouse-on-Iceberg and Databricks cold; **not** with ClickHouse MergeTree |
| Lakeserve (TPC-DS) | published warm | NVMe block cache + page cache. Verified now: 0 S3 data GETs at SF1000 and 71 GETs / 63 MB at SF100 on fix1. On main (no #367) the coordinator still fetched 4.5 GB from S3 during warm at SF1000 | nothing; `reuse.rows=false` but join-build and scan-file reuse on | fair; reuse effect measured below (none at SF1000, 4% at SF100) |
| ClickHouse MergeTree | published cold | **local NVMe RAID** (`/var/lib/clickhouse`) | server restarted (mark, uncompressed and index caches empty), page cache dropped | the like-for-like counterpart is a cold Lakeserve process over its NVMe cache, not S3 |
| ClickHouse MergeTree | warm | local NVMe + page cache (256 GB RAM) | nothing | fair |
| ClickHouse on Iceberg | published cold | **S3** | server stopped, 2 TB filesystem cache wiped, page cache dropped, restarted | symmetric with Lakeserve S3-cold. Verified from the logs: the counted SF1000 cold pass has q03 at 9.13 s against 8.97 s on the first attempt's fresh cache and 0.96 s warm, so the wipe worked |
| ClickHouse on Iceberg | warm | NVMe filesystem cache (sized to hold SF1000) | nothing | fair |
| Databricks Serverless | published cold | **S3** (query history: about 23 GB from S3 at SF100 and 250–270 GB at SF1000; the rest of the pass hits the cache it filled itself) | warehouse stopped and restarted on fresh compute, so its disk cache starts empty | symmetric with Lakeserve S3-cold. Caveats as published: us-east-2 Delta copy, server-side timing |
| Databricks Serverless | warm | local SSD disk cache | nothing | fair |
| Iceberg race (2026-11-20) | warm only (median of 5 after one warm-up) | Lakeserve: NVMe block cache. ClickHouse `icebergS3(...)` table function: **S3 every round**, because the host's `s3_cache` is a disk for its MergeTree-on-S3 tables and the session sets no `filesystem_cache_name` | – | **asymmetric in Lakeserve's favour twice**: the race's Lakeserve host runs with the shipped default `lakeserve.reuse.rows=true` (whole-result reuse; nothing in the env file or client turns it off), and ClickHouse re-reads S3 each round. Inferred from config, not observed at runtime |

Smaller asymmetries, all minor: the Lakeserve reset pings with `SELECT count(*) FROM store_sales` before the timed pass (loads that table's Iceberg metadata; ClickHouse's reset only waits for /ping). Lakeserve also calls Glue's REST catalog on every query, warm or cold, which ClickHouse MergeTree never does. That is inherent to reading Iceberg and stays in every number.

**Block cache across restarts.** The bench sets an explicit `LAKESERVE_BLOCK_CACHE__DISK__PATH=/mnt/nvme/cache`. At start, `block_cache/files.rs` `recover()` indexes every block file it finds by name (any path, not only `auto` from #361), keeps objects' metadata beside the blocks, and checks each recovered chunk's CRC on its first read from disk. Footers and page indexes are kept as 64 KiB slices on disk too. Everything else (Iceberg manifest cache, Parquet metadata cache, reuse artifacts) is in memory and goes with the process. Verified empirically: after restart plus page-cache drop the workers made **0 S3 GETs** in the NVMe-cold pass at both scale factors. The coordinator made 69 small GETs (<1 MB), which are Iceberg metadata re-read after the restart.

## 2. Fair protocol

- **(a) S3-cold, "first read from object storage":** stop every node, wipe its block cache, drop the OS page cache, start, ping, one pass of `qual`. This is the published cold. Compare it only with engines that also read object storage cold: ClickHouse on Iceberg with its filesystem cache wiped, and Databricks after a warehouse restart.
- **(b) NVMe-resident cold:** the same, but the block cache is **kept** (populated by the preceding passes and verified: 50–52 GB of block files per worker at SF1000, 5–7 GB at SF100). Every process restarts, so every in-memory cache is empty, and the page cache is dropped. Compare it with ClickHouse MergeTree's published cold.
- **(c) warm:** the published warm (3 passes at SF100 with the median, 2 at SF1000 with the median of 2 = mean), `lakeserve.reuse.rows=false`. As a control, fix1 also ran **warm with `lakeserve.reuse.enabled=false`**, which turns off all cross-query reuse (join builds, planned files).

Order per build and scale factor: (a), (c), (b), then the reuse-off warm on fix1. A second sample of (a) and (b) on fix1 (`fix1r`) ran last; its (b) cache was filled only by its own (a) pass.

## Setup

- **Builds** (fast-release, aarch64; DataFusion fork `lakeserve` 7473479b, arrow-rs fork `lakeserve` 7d1954ae, as pinned by e93bfb87; 2bb9d68d does not change the pins):
  - **fix1** = e93bfb87 + 2bb9d68d (lakeserve#367, open), sha256 `a94baa283d5a4f7b1af830d811c17e13e4a24382b0ae75d8e654d42c98c57bae`. This is the binary behind every published Lakeserve TPC-DS number.
  - **main** = origin/main e93bfb87 (unchanged since 23:10 UTC), sha256 `6ee45d532163cb7101f55be2149aebf292de6c42087a3ef4c3b0fcbb50b97932` (the program's shared build, `s3://…/tmp/embb113-snowflake/main-e93bfb87/`).
  - Every node reported the expected sha before each build's runs (`cluster.sh use`). Binaries staged in `s3://lakeserve-bench-289473115160-usw2/tmp/embb113-cold/bin/`.
- **Hardware:** coordinator m8gd.xlarge (on-demand) + 4 × m8gd.4xlarge workers (Spot), us-west-2, block cache at 60% of each node's NVMe (560 GB per worker). Priced at $3.92/h as published. Client: m8gd.xlarge in the same VPC, one statement at a time. The worker count was checked before and after every run: 4 throughout, no evictions.
- **Data:** Glue `lakeserve_tpcds_bench_sf100` / `_sf1000`, Iceberg v2 in `s3://lakeserve-bench-289473115160-usw2/tpcds-bench/iceberg/`.
- **Statements:** the published `queries/lakeserve/qual` set (103 statements); geomeans and sums are over the 94 that ClickHouse also answers. Timeout 900 s (SF100) and 1800 s (SF1000). Result reuse off (`lakeserve.reuse.rows=false`) on every pass.
- **Counters:** `lakeserve_object_store_get_requests_total` / `get_bytes_total` (they sit below every cache, so they count real S3 requests) scraped from every node right before and after each timed pass.

## Results (4 workers, 94 common statements, client wall time, s)

| | SF100 geo | SF100 sum | SF1000 geo | SF1000 sum | worker S3 GETs in pass (SF1000) |
|---|--:|--:|--:|--:|--:|
| fix1 (a) S3-cold, sample 1 / 2 | 0.401 / 0.405 | 62.8 / 64.2 | 2.312 / 2.353 | 546.8 / 558.9 | 110.7k (201.8 GB) / 109.8k |
| fix1 (b) NVMe-cold, sample 1 / 2 | **0.325 / 0.328** | 54.9 / 55.6 | **2.112 / 2.117** | 532.9 / 540.6 | **0 / 0** |
| fix1 (c) warm | 0.264 | 47.9 | 2.053 | 533.5 | 0 |
| fix1 warm, all reuse off | 0.274 | 49.4 | 2.053 | 532.1 | 0 |
| main (a) S3-cold | 0.440 | 84.8 | 2.736 | 830.4 | 109.6k (+53.7k coordinator, 81.6 GB) |
| main (b) NVMe-cold | 0.357 | 75.0 | 2.497 | 805.5 | 0 |
| main (c) warm | 0.289 | 63.1 | 2.435 | 825.4 | 0 (coordinator 2.8k, 4.5 GB) |
| *published fix1 cold (S3) / warm, 2026-11-26* | *0.455 / 0.275* | *69.3 / 50.1* | *2.381 / 2.081* | *567.0 / 548.1* | – |
| ClickHouse MergeTree cold / warm (published) | 0.331 / 0.321 | 191.8 / 203.7 | 2.240 / 2.172 | 2764 / 2955 | local NVMe |
| ClickHouse on Iceberg cold / warm (published) | 0.642 / 0.455 | 225.0 / 197.1 | 3.873 / 3.264 | 4834 / 4936 | S3-cold |

**Headline.** Measured like for like (a cold process over local NVMe on both sides), Lakeserve 4w and ClickHouse MergeTree are level at SF100: 0.327 s against 0.331 s geomean (Lakeserve 1.01× faster). At SF1000 Lakeserve is 1.06× faster (2.11 s against 2.24 s). Per statement, NVMe-cold Lakeserve beats ClickHouse's cold on 56/94 statements at SF100 and 58/94 at SF1000; S3-cold Lakeserve wins 39/94 and 54/94. The published "ClickHouse 1.06–1.37× faster from a cold start" was a measure of S3 against local disk. On object storage cold, Lakeserve S3-cold beats ClickHouse on Iceberg by 1.59× (SF100) and 1.66× (SF1000).

**What first reads from S3 cost Lakeserve:** S3-cold minus NVMe-cold is +23% geomean at SF100 and +10% at SF1000. NVMe-cold over warm is +24% / +3%, mostly first-statement and small-statement startup. q03, the first statement after the restart, takes 1.07 s S3-cold, 0.55 s NVMe-cold and 0.13 s warm at SF100.

**Noise.** The two samples of each cold protocol agree within 1% (SF100) and 2% (SF1000). Today's S3-cold is 11% faster than the published S3-cold at SF100 (0.403 against 0.455 s, the same binary) and 2% faster at SF1000. The published 0.455 s looks like a slow S3 day or a single-sample outlier; the protocol was identical.

**Reuse control.** Turning all cross-query reuse off changes the warm geomean by +4% at SF100 (0.264 → 0.274 s) and not at all at SF1000. So join-build reuse does not inflate the published warm numbers in any material way.

**Current main against fix1** (main lacks #367): main is slower on every protocol. At SF1000 warm it is 2.435 s against 2.053 s geomean (+19%), and its suite sum is 825 s against 533 s (+55%). At SF100 warm it is +9%. The coordinator-collected joins (q28 104 s, q88 94 s cold at SF1000) also make main's coordinator fetch 82 GB from S3 on the S3-cold pass and 4.5 GB on warm passes. **Every published Lakeserve number depends on unmerged #367;** current main would not reproduce them.

Selected per-statement times (fix1; S3-cold / NVMe-cold / warm, against ClickHouse MergeTree cold):

| SF1000 | S3-cold | NVMe-cold | warm | CH cold |
|---|--:|--:|--:|--:|
| q03 (first) | 3.74 | 1.72 | 0.94 | 0.09 |
| q07 | 4.72 | 3.53 | 3.53 | 4.01 |
| q19 | 1.97 | 1.69 | 2.18 | 0.54 |
| q37 | 0.79 | 0.69 | 0.67 | 0.08 |
| q96 | 1.00 | 0.97 | 1.00 | 1.66 |
| q22 | 2.58 | 2.42 | 2.48 | 0.61 |

ClickHouse's small fact-filtered scans (q03, q37, q82, q92) stay 5–10× faster than Lakeserve on NVMe too, so that gap is not about storage.

## Correctness

- Every pass of every build answered all 103 statements: no errors and no timeouts.
- **Against the DuckDB 2.0.1 oracle** (match if equal to the NULLS LAST or NULLS FIRST answer, exact or within 1e-4):
  - SF100: 101/103 on every pass of both builds. q49 and q54 differ, the known semantics cases.
  - SF1000: 99/103 on every pass of both builds. q49 and q54 differ as above. q65 is the known all-ties-under-LIMIT case. **q23b is wrong on both fix1 and main**: the pre-existing #364 regression, not caused by anything here.
- Every statement's row digest equals the published fix1 4w run's (103/103 at SF100; 102/103 at SF1000, where q65 is the tie case).

## Recommendation for the README

1. Rename the "Typical query, cold" column to **"first read from S3"** for Lakeserve, ClickHouse on Iceberg and Databricks, all of which read object storage on that pass. Compare those rows only with each other.
2. In the ClickHouse-on-own-storage comparison, add a **"cold process, data on local NVMe"** column. Lakeserve 4w: 0.327 s (SF100), 2.11 s (SF1000). ClickHouse MergeTree: 0.331 s, 2.24 s. That is parity at 100 GB (1.01×) and 1.06× in Lakeserve's favour at 1 TB.
3. Delete "Cold start on its own storage: ClickHouse is 1.06–1.37× faster, because it reads local disk while Lakeserve reads S3" from "Where ClickHouse wins". Replace the "faster from a cold start" sentence with: "From a cold process over local NVMe, the two are level (1.01× at 100 GB, 1.06× for Lakeserve at 1 TB). Reading from S3 for the first time adds 10–23% to Lakeserve's typical query."
4. Change "How it was measured → Cold" to: "Every process restarted, so in-memory caches are empty, and the OS page cache dropped. *First read from object storage*: local data caches wiped (Lakeserve block cache, ClickHouse filesystem cache, a fresh Databricks warehouse). *Cold over local NVMe*: Lakeserve's block cache kept on NVMe (0 S3 data requests verified); ClickHouse MergeTree's data is always local."
5. Either keep the published S3-cold numbers (0.455 / 2.38 s) or replace them with today's two-sample means (0.403 / 2.33 s, the same binary). If they are replaced, say why.
6. The Iceberg race needs re-recording with `SET lakeserve.reuse.rows = false` (or `reuse.enabled=false`) on Lakeserve and a `filesystem_cache_name` for ClickHouse's `icebergS3`. Until then it should carry a caveat. Its 8.4× is not a like-for-like warm comparison.
7. Note beside the Lakeserve rows that the numbers are for #367 (open), and that current main is 9% (SF100) and 19% (SF1000) slower on warm geomean.

## Spend (list price, not billing)

Cluster ($3.92/h) and client m8gd.xlarge ($0.2306/h) from 23:21 to about 02:30 UTC, about 3.2 h: **about $13.3**, plus about $0.3 of S3 requests. Total **about $13.6** against the $30 stream budget.

## Caveats

- The ClickHouse numbers are the published ones (2026-11-26 and 2026-11-28), not re-run in this window. The audit found no protocol error in their favour or against them.
- The cold protocols are single passes, two samples on fix1 and one on main, as in the published protocol.
- The NVMe-cold block cache was filled by the passes before it, and the coordinator still re-reads a little Iceberg metadata from S3 after the restart (69 GETs, <1 MB). That is part of the Lakeserve design and is included.
- Spot workers; no evictions.

## Raw data

- Per-statement records: `raw/2026-11-28-tpcds-cold-fairness-lakeserve.jsonl` (field `run` names build, scale and protocol).
- S3 / block-cache counters before and after each pass, plus block-cache sizes and meminfo after each restart: `raw/2026-11-28-tpcds-cold-fairness-counters.txt`.
- Full answers, logs and scripts: `s3://lakeserve-bench-289473115160-usw2/tmp/embb113-cold/cold-results.tgz` and `scripts.tgz`.
