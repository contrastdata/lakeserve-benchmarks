# Concurrency/BI throughput and memory: Lakeserve 4w/16w vs ClickHouse, TPC-DS SF100 and SF1000 (EMBB-113)

**Question:** when 1–64 users run a dashboard mix at the same time, what throughput and latency does each engine sustain? How does memory behave as concurrency rises? Do the answers stay correct?

## Builds and hardware
- **Lakeserve fix1:** `e93bfb87` + `2bb9d68d` (lakeserve#367), the same build as [the fix1 ladder](2026-11-26-tpcds-ladder-fix1-coordinator-builds.md). Coordinator m8gd.xlarge (4 vCPU, 16 GB) plus 4 or 16 m8gd.4xlarge workers (16 vCPU, 64 GB each), at $3.92/h and $15.0/h.
- **ClickHouse:** 26.11.2.4 on one m8gd.16xlarge (64 vCPU, 256 GB) at $3.69/h, with the ladder's settings and `use_query_cache=0`.
- **Clients:** Lakeserve was driven from the bench client (m8gd.xlarge). ClickHouse was driven from a second m8gd.xlarge in the same AZ, so the two runs never shared a client. The ClickHouse runs finished at 09:51, while the Lakeserve ladder was running on its own hardware.

## Workload (`conc.py`)
- **Users:** N users, each with its own session: Spark Connect for Lakeserve, an HTTP client for ClickHouse. Each user runs statements back to back.
- **Statement pool:** each user draws at random from 21 BI-style store-sales queries (q03 q07 q13 q19 q27 q34 q42 q43 q46 q48 q52 q53 q55 q59 q63 q68 q73 q79 q89 q96 q98) over the 5 dsqgen parameter sets, 105 statements in all. The seed is fixed per user, so the same texts repeat across users, as dashboard queries do.
- **Levels:** 1, 16, 32 and 64 users at SF100; 1, 16 and 32 at SF1000. Each level runs 60 s of warm-up and then 300 s of measurement. Throughput is completed queries per hour in the measurement window.
- **Caching:** complete-result reuse is off (`lakeserve.reuse.rows=false`, `use_query_cache=0`). The block cache, join-build reuse and the page and mark caches stay on.
- **Memory sampling:** every 2 s, from every Lakeserve node's `/metrics` (`lakeserve_memory_allocated_bytes`, query held and reserved memory, reclaims, memory cancellations, admission running, queued and waited counts) and from ClickHouse's `system.metrics` MemoryTracking.
- **Correctness:** every answer's digest is checked against the same statement's digest in the single-user ladder runs.

## Results

| SF100 | users | QPH | p50 | p95 | p99 |
|---|---|---|---|---|---|
| Lakeserve 16w | 1 | 27,792 | 0.09 | 0.28 | 0.34 |
| | 16 | 72,084 | 0.75 | 1.29 | 1.60 |
| | 32 | 76,200 | 1.45 | 2.30 | 2.71 |
| | 64 | 74,724 | 2.72 | 4.63 | 5.25 |
| Lakeserve 4w | 1 | 12,972 | 0.22 | 0.46 | 0.73 |
| | 16 | 23,760 | 2.11 | 5.01 | 7.64 |
| | 32 | 23,664 | 4.23 | 9.96 | 14.07 |
| | 64 | 23,568 | 9.21 | 18.16 | 22.84 |
| ClickHouse | 1 | 10,380 | 0.24 | 0.73 | 0.79 |
| | 16 | 13,344 | 3.21 | 9.55 | 10.41 |
| | 32 | 13,284 | 7.21 | 19.11 | 22.72 |
| | 64 | 13,548 | 12.54 | 44.20 | 62.63 |

| SF1000 | users | QPH | p50 | p95 | p99 |
|---|---|---|---|---|---|
| Lakeserve 16w | 1 | 6,312 | 0.48 | 0.87 | 1.83 |
| | 16 | 10,824 | 5.11 | 9.30 | 14.99 |
| | 32 | 10,884 | 10.54 | 18.34 | 23.50 |
| Lakeserve 4w | 1 | 2,088 | 1.55 | 3.05 | 4.58 |
| | 16 | 2,532 | 17.23 | 36.32 | 130.29 |
| | 32 | 2,688 | 33.36 | 84.25 | 149.56 |
| ClickHouse | 1 | 1,236 | 2.81 | 6.27 | 6.68 |
| | 16 | 1,284 | 38.72 | 87.79 | 91.73 |
| | 32 | 1,416 | 61.25 | 146.96 | 177.91 |

Latencies are in seconds.

**Matched price, 4 workers against ClickHouse.** Lakeserve's saturated throughput is 1.8× ClickHouse's at SF100 (23.6k against 13.5k QPH) and 1.9× at SF1000 (2.7k against 1.4k). Both engines saturate from about 16 users. Beyond that point, latency grows linearly with the number of users while throughput stays flat. At SF1000 with 32 users, Lakeserve 4w has a heavier tail (p99 150 s, max 290 s) than its median suggests. The tail comes from q59, which takes a median 110 s under load against 4.6 s alone. ClickHouse's slowest statements at the same level (q13, q46, q48, q79) take 140–180 s each.

## Memory

| Lakeserve, coordinator / worker peak / worker mean (GB) | 1 user | 16 users | 32 users | 64 users |
|---|---|---|---|---|
| SF100 16w | 2.3 / 5.5 / 3.6 | 2.3 / 7.0 / 4.1 | 2.4 / 8.0 / 4.6 | 2.5 / 13.3 / 5.5 |
| SF100 4w | 0.1 / 5.2 / 3.8 | 0.1 / 7.1 / 4.8 | 0.2 / 8.7 / 5.3 | 0.3 / 11.8 / 6.2 |
| SF1000 16w | 2.7 / 13.8 / 10.5 | 3.1 / 17.5 / 12.2 | 3.2 / 18.5 / 13.2 | |
| SF1000 4w | 0.4 / 18.9 / 15.3 | 0.6 / 24.2 / 18.9 | 0.8 / 26.4 / 21.0 | |

ClickHouse MemoryTracking peaks:

| ClickHouse | 1 user | 16 users | 32 users | 64 users |
|---|---|---|---|---|
| SF100 | 6.9 GB | 13.6 GB | 16.6 GB | 52.0 GB |
| SF1000 | 21.9 GB | 33.7 GB | 53.1 GB | |

- **Lakeserve memory grows slowly with concurrency, and nothing ever came under pressure.** Worker peaks stayed at or below 41% of a worker's 64 GB (26.4 GB at SF1000, 4 workers, 32 users). Every level recorded zero memory reclaims, zero memory cancellations and zero admission queueing or refusals; every query was admitted at once.
- **The coordinator stays small at every level.** It held 0.1–0.8 GB after a restart, and 2.3–3.2 GB on the 16-worker cluster, which had been running the ladder for hours beforehand.
- **ClickHouse memory grows faster.** At SF100 it went from 16.6 GB at 32 users to 52 GB at 64, with no errors.

## Correctness
- **No errors** on either engine at any level.
- **Every answer matched:** each Lakeserve answer matched its single-user digest, and so did each ClickHouse answer.
- **Not checked:** q23b, which has the #364 regression, is not part of the BI mix.

## Raw data
- **Per level:** `results/concurrency/2026-11-26-bi-conc-{lakeserve,clickhouse}-sf{100,1000}.csv` ([results](../results/concurrency/)).
- **Every query and memory sample:** `2026-11-26-bi-conc-{lakeserve,clickhouse}-sf{100,1000}.jsonl.gz` in the raw-data release ([raw/MANIFEST.csv](../raw/MANIFEST.csv)).
- **Scripts:** `conc.py` and `conc_an.py` in `/mnt/flowbuild/agents/capy-jacob/tpcds-rerun/` on the Research host.

## Caveats
- **Measurement window:** 300 s per level, each measured once.
- **Fixed mix:** the mix uses only store-sales dashboard queries, and their texts repeat. That favours join-build reuse, which counts as subquery-level caching here and stays on.
- **Restart before 4w:** the Lakeserve cluster was restarted between the 16-worker and 4-worker levels, after it shrank, so the 4-worker coordinator figures start from a fresh process.
- **Client:** one Python client process drives all users of an engine. At 64 users the client's own CPU (4 vCPU) may add queueing to both engines; it was not measured.
