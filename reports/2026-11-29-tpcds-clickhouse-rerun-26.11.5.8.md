# TPC-DS SF100 and SF1000: ClickHouse 26.11.5.8 rerun on its own storage (MergeTree) and on Lakeserve's Iceberg tables, every protocol (EMBB-113, 2026-11-29)

**Question.** Do the published ClickHouse TPC-DS numbers (26.11.2.4 on MergeTree, 2026-11-26, and 26.11.4.11 on Iceberg, 2026-11-28) still hold on the latest stable ClickHouse? This run uses one version for both storage modes and the published protocols, and it adds the new cold protocol from the cold-fairness record: cold over local disk for ClickHouse on Iceberg, with its filesystem cache kept.

**Answer.** Yes, within run-to-run noise. On the typical query (geomean over the 94 statements ClickHouse answers):
- **MergeTree:** 26.11.5.8 is within ±5% of the published numbers at both scale factors.
- **Iceberg:** 26.11.5.8 is 0.6–2% faster than published when warm and fuzzed. On the first read from S3 at SF1000 it is 9% faster, but most of that is two statements, q29 and q80, which this time ran in their fast mode. Without them it is 2.7% faster on geomean and 1.6% on the sum.
- **Cold over local disk on Iceberg (new):** 0.508 s at SF100 and 3.14 s at SF1000, against 0.345 s and 2.14 s for MergeTree cold.

Correctness is unchanged:
- The same 9 statements fail with the same analyzer errors.
- The same statements disagree with the DuckDB oracle.
- No statement timed out.

Stream "clickhouse", run 2026-11-29 06:10–15:08 UTC.

## Builds and settings
- **ClickHouse 26.11.5.8**, the newest version in the official apt `stable` channel on 2026-11-29 (`packages.clickhouse.com/deb stable`; the channel lists 26.11.2.4, 26.11.3.10, 26.11.4.11 and 26.11.5.8). It was pinned with `apt-get install clickhouse-{common-static,server,client}=26.11.5.8` on both servers, and `SELECT version()` reported 26.11.5.8 in every timed record.
- **Session settings** are those of the published runs (`tpcds_bench.py`, sha256 `f1eb36f1…14306`, identical to `lakeserve-benchmarks/harness/tpcds_bench.py`):
  - `use_query_cache=0` (the result cache is off; the profile sets it as well);
  - `join_use_nulls=1`, `union_default_mode=DISTINCT`, `aggregate_functions_null_for_empty=1`, `cast_keep_nullable=1`, `prefer_column_name_to_alias=1`;
  - `max_memory_usage=0`;
  - `max_execution_time` equal to the timeout.
- **Iceberg server only:**
  - a filesystem cache `s3_cache` on the NVMe RAID with `max_size` 2000 GiB;
  - `enable_filesystem_cache=1`, `filesystem_cache_name=s3_cache`;
  - `iceberg_metadata_staleness_ms=60000`, `s3_allow_server_credentials_in_user_queries=1`.
  
  These are the published `ch-ice-ud.sh` settings.
- **Statements:** `queries/clickhouse` as published: the qualification set plus seeds 11/23/37/59, 103 statements each. Only the published dialect changes are applied, and no statement was rewritten.

## Hardware, topology and price (us-west-2a, on-demand list)
- **MergeTree server:** i-07f9eaa6871af5961, m8gd.16xlarge (64 vCPU, 256 GB, 2 NVMe in RAID0 mounted at /var/lib/clickhouse), $3.69/h.
- **Iceberg server:** i-01bec7aa08c985903, m8gd.16xlarge, RAID0 at /mnt/nvme holding the filesystem cache, $3.69/h.
- **Clients:** one m8gd.xlarge ($0.2306/h) per server, each used for nothing else: i-0cf1f35fbb8cca2fd for MergeTree and i-004ff16e8000a9f93 for Iceberg. Each talks HTTP to its server, one statement at a time.
- **Why two servers and not one, sequentially:**
  - Splitting the work halves the wall time (about 9 h instead of about 16 h) with the same server-hours.
  - The published MergeTree and Iceberg runs were on separate boxes too, so each mode still has an exclusive server and client.
  - Both servers ran the identical version.
- **On-demand, not Spot:** each server holds hours of state (the loaded MergeTree data, or the populated cache). An eviction would have forced a reload and a rerun, and on-demand pricing would have charged that rerun at full price. Every instance stayed up the whole time; server uptime was checked before and after every timed pass, and none restarted except at the protocol's own restarts.

## Data
- **MergeTree:** `ch-load.sh` (published DDL: `ORDER BY` each table's TPC-DS primary key, `allow_nullable_key=1`) from `s3://lakeserve-bench-289473115160-usw2/tpcds-bench/parquet/sf{100,1000}/`. Every row count matches the published load (store_sales 287,997,024 at SF100). All merges finished before the runs started.

  | | load time | on disk | active parts |
  |---|--:|--:|--:|
  | SF100 | 2.6 min | 36.5 GB | 55 |
  | SF1000 | 38 min | 357.4 GB | 78 |

  The SF1000 table set is larger than RAM (256 GB), so warm SF1000 passes also read NVMe: about 1.08 TB of OS reads per warm pass.
- **Iceberg:** `IcebergS3` tables from the published `ice-ddl.sql` over `s3://…/tpcds-bench/iceberg/lakeserve_tpcds_bench_sf{100,1000}.db/`. These are the Iceberg v2 tables Lakeserve reads (Spark 4.1.4 / Iceberg 1.12, zstd, 256 MB files). store_sales has 2,879,987,999 rows at SF1000.

## Protocol
The order per server:
- **MergeTree:** load SF100, then SF100 cold → warm×3 → fuzz (11, 23, 37, 59) → many users. Then load SF1000, then SF1000 cold → warm×2 → fuzz (11, 23) → many users.
- **Iceberg:** SF100 S3-cold → warm×3 → fuzz×4 → local-cold. Then SF1000 the same with warm×2 and fuzz (11, 23).

The protocols:
- **Cold, data on local disk:**
  - *MergeTree* (the published cold): stop the server, drop the OS page cache, start, then one pass of `qual`. The data lives on local NVMe.
  - *Iceberg* (new): the same, but the filesystem cache is **kept**. The cache index is reloaded at start-up, and the pass waits until `system.filesystem_cache` stops growing (25.4 GB at SF100, 242.3 GB at SF1000).
  - **Verified:** during the pass the cache served everything. There were 0 bytes read from S3 through the cache (`CachedReadBufferReadFromSourceBytes` = 0), and 72 GetObject calls totalling 0.46 MB at SF100 and 1.06 MB at SF1000. Those calls are Iceberg metadata re-read after the restart. The data came off NVMe (22 GB and 442 GB of OS reads with the page cache dropped).
- **Cold, first read from S3 (Iceberg; the published cold):** stop, wipe `/mnt/nvme/clickhouse-cache/*`, drop the page cache, start, one pass.
  - **Verified:** the cache was 0 bytes and 0 segments before the pass.
  - The pass then fetched 23.5 GB in 3,596 GETs at SF100, and 225.4 GB in 32,447 GETs at SF1000.
- **Warm:** right after the cold pass, 3 passes at SF100 (median) or 2 at SF1000 (median of 2 = mean), as published. Iceberg warm passes made 6 GETs (SF100) and 49 GETs / 0.23 GB (SF1000), so they read from the cache.
- **Fuzz:** one pass per seed; the per-statement value is the geomean over seeds. Seeds 11/23/37/59 at SF100 and 11/23 at SF1000, as published. No statement text repeats.
- **Timeout:** 900 s at SF100 and **1800 s at SF1000** (as in the Iceberg run and the SF1000 ladder). None was hit. The slowest statement was MergeTree q14b at SF1000 fuzz seed 11, at 1705 s, which is within 95 s of the limit.
- **Counters:** `system.events` (S3 and cache events), the size of `system.filesystem_cache` and the host's page-cache size were snapshotted before and after every timed pass. The snapshots run between passes, never during one. Scripts: `chladder.sh` (a copy of `ladder.sh` plus the keep-cache reset and the snapshots) and `chcounters.py`.
- **Many users (MergeTree):** `conc.py` unchanged, with the 21-statement BI mix over 5 parameter sets.
  - Levels: 1/16/32/64 users at SF100 and 1/16/32 at SF1000, each with 60 s warm-up and 300 s measured.
  - `use_query_cache=0`, run right after each scale factor's ladder, as published.

## Results: typical query (geomean) and whole suite (sum), 94 common statements, seconds

"Pub" rows are the published runs, recomputed with the same script (`analyze.py`, the same statistic as `summarize.py`). The cost per suite is the warm sum × $3.69/h, the server price only, as published. Fuzz sums add the per-statement geomeans over seeds, as in the Iceberg record. The SF1000 ladder record's 6169 s is instead the sum over both seeds.

**SF100**

| ClickHouse | cold, local disk | cold, first read from S3 | warm | fuzz | warm suite sum | $ per warm suite |
|---|--:|--:|--:|--:|--:|--:|
| MergeTree 26.11.5.8 | **0.345** (200.3) | – | **0.338** | **0.344** (232.7) | 216.2 | 0.22 |
| MergeTree 26.11.2.4 (pub) | 0.331 (191.8) | – | 0.321 | 0.327 (221.2) | 203.7 | 0.21 |
| Iceberg 26.11.5.8 | **0.508** (202.7) | **0.642** (222.5) | **0.448** | **0.477** (219.9) | 194.8 | 0.20 |
| Iceberg 26.11.4.11 (pub) | not measured | 0.642 (225.0) | 0.455 | 0.480 (220.0) | 197.1 | 0.20 |

**SF1000**

| ClickHouse | cold, local disk | cold, first read from S3 | warm | fuzz | warm suite sum | $ per warm suite |
|---|--:|--:|--:|--:|--:|--:|
| MergeTree 26.11.5.8 | **2.144** (2853) | – | **2.184** | **2.175** (3093) | 3144 | 3.22 |
| MergeTree 26.11.2.4 (pub) | 2.240 (2764) | – | 2.172 | 2.246 (3080) | 2955 | 3.03 |
| Iceberg 26.11.5.8 | **3.143** (4593) | **3.512** (4381) | **3.191** | **3.367** (4894) | 4845 | 4.97 |
| Iceberg 26.11.4.11 (pub) | not measured | 3.873 (4834) | 3.264 | 3.428 (5022) | 4936 | 5.06 |

Cold and fuzz cells give the geomean with the suite sum in brackets.

**New against published, geomean (sum):**

| | MergeTree cold | MergeTree warm | MergeTree fuzz | Iceberg S3-cold | Iceberg warm | Iceberg fuzz |
|---|--:|--:|--:|--:|--:|--:|
| SF100 | +4.2% (+4.4%) | +5.1% (+6.2%) | +5.2% (+5.2%) | +0.1% (−1.1%) | −1.5% (−1.2%) | −0.6% (−0.1%) |
| SF1000 | −4.3% (+3.2%) | +0.5% (+6.4%) | −3.2% (+0.4%) | −9.3% (−9.4%) | −2.2% (−1.8%) | −1.8% (−2.6%) |

**What the cold protocols show on Iceberg:**
- **SF100:** cold over local disk is 0.508 s against 0.642 s from S3 (−21%) and 0.448 s warm.
- **SF1000:** local disk is 3.14 s against 3.51 s from S3 (−11%), and 3.19 s warm. Its suite sum is *higher* than S3-cold's (4593 s against 4381 s) only because of q29, which took 5 s on the S3-cold pass and 312 s on the local-disk pass (see anomalies).
- **Against MergeTree cold**, ClickHouse on its own storage stays 1.47× faster cold (SF100) and 1.47× (SF1000).

## Version A/B: is the SF100 MergeTree difference the new version?
MergeTree SF100 is 4–6% slower than published, and the gap is concentrated in four small store_sales scans that are each 50–70% slower: q19 0.10 → 0.17 s, q42 0.05 → 0.08, q52 0.06 → 0.10, q55 0.04 → 0.05. At SF1000 the same statements are 20–28% *faster*.

To separate the version from the box and its loaded data, the MergeTree server was switched to 26.11.2.4 and back after all measurements: 26.11.5.8, then 26.11.2.4, then 26.11.5.8, on the same data, warm. The table gives the median of 6 passes at SF100 and of 3 at SF1000, in seconds.

| statement | 26.11.5.8 (1) | 26.11.2.4 | 26.11.5.8 (2) |
|---|--:|--:|--:|
| SF100 q03 | 0.029 | 0.029 | 0.031 |
| SF100 q19 | 0.157 | 0.157 | 0.161 |
| SF100 q42 | 0.087 | 0.087 | 0.088 |
| SF100 q52 | 0.084 | 0.083 | 0.085 |
| SF100 q55 | 0.043 | 0.043 | 0.044 |
| SF100 q64 | 0.343 | 0.326 | 0.394 |
| SF100 q93 | 0.492 | 0.493 | 0.523 |
| SF1000 q16 | 1.176 | 1.180 | 1.182 |
| SF1000 q18 | 7.396 | 7.483 | 7.383 |
| SF1000 q42 | 0.232 | 0.233 | 0.234 |
| SF1000 q62 | 0.956 | 0.972 | 0.970 |
| SF1000 q72 | 28.47 | 26.58 | 28.28 |
| SF1000 q92 | 0.087 | 0.092 | 0.087 |

The two versions give the same times on the same box and data (within 2%, except q72 at 7%). The SF100 small-scan gap is a property of this load and box, not of the version, and the published 0.10 s for q19 was not reproduced on either version. The likeliest cause is the part layout that each independent load produced; that is not proven.

## Per-statement deltas over 10% against published

At SF100, most deltas are on statements that take under 0.3 s. At SF1000, the large-statement deltas are q95, q72, q67 and q14b on MergeTree warm, and the q29/q80 mode switch on Iceberg.

**SF100**

- **MergeTree cold: new/pub geo 0.345/0.331 = 1.042x, sum 200.3/191.8 = 1.044x** >10% deltas (12): q19 0.11->0.17 (+60%), q42 0.05->0.08 (+60%), q52 0.06->0.10 (+52%), q55 0.04->0.05 (+41%), q03 0.03->0.04 (+23%), q61 0.03->0.03 (+14%), q18 0.91->1.02 (+12%), q98 0.19->0.21 (+11%), q24a 0.41->0.46 (+11%), q23a 2.62->2.89 (+10%), q24b 0.41->0.45 (+10%), q23b 2.65->2.93 (+10%)
- **MergeTree warm: new/pub geo 0.338/0.321 = 1.051x, sum 216.2/203.7 = 1.062x** >10% deltas (11): q19 0.10->0.17 (+72%), q42 0.05->0.08 (+61%), q52 0.06->0.10 (+51%), q55 0.04->0.05 (+38%), q64 0.30->0.36 (+22%), q03 0.02->0.03 (+15%), q98 0.19->0.21 (+13%), q61 0.03->0.03 (+11%), q37 0.04->0.04 (+11%), q23b 2.65->2.92 (+10%), q40 0.10->0.11 (+10%)
- **MergeTree fuzz: new/pub geo 0.344/0.327 = 1.052x, sum 232.7/221.2 = 1.052x** >10% deltas (12): q19 0.09->0.15 (+65%), q42 0.05->0.08 (+60%), q52 0.06->0.10 (+50%), q55 0.05->0.07 (+47%), q64 0.34->0.44 (+29%), q03 0.02->0.03 (+19%), q24a 0.46->0.53 (+15%), q23a 3.10->3.47 (+12%), q22 0.37->0.42 (+12%), q98 0.19->0.21 (+12%), q18 1.03->1.14 (+11%), q23b 3.10->3.45 (+11%)
- **Iceberg cold: new/pub geo 0.642/0.642 = 1.001x, sum 222.5/225.0 = 0.989x** >10% deltas (19): q10 0.54->0.71 (+31%), q77 0.78->1.01 (+30%), q18 1.37->1.74 (+27%), q30 0.47->0.56 (+21%), q45 0.21->0.25 (+18%), q39a 0.34->0.40 (+18%), q37 0.18->0.22 (+17%), q83 0.17->0.19 (+16%), q04 5.28->5.97 (+13%), q17 0.92->1.03 (+12%), q90 0.15->0.16 (+11%), q01 2.15->2.38 (+11%), q03 1.65->1.82 (+10%), q94 0.50->0.44 (-12%), q76 0.40->0.34 (-15%), q26 0.35->0.29 (-17%), q69 0.76->0.59 (-22%), q06 0.63->0.47 (-24%), q12 0.19->0.14 (-27%)
- **Iceberg warm: new/pub geo 0.448/0.455 = 0.985x, sum 194.8/197.1 = 0.988x** >10% deltas (5): q73 0.23->0.26 (+13%), q86 0.11->0.10 (-12%), q90 0.14->0.12 (-13%), q92 0.23->0.20 (-15%), q01 0.24->0.19 (-21%)
- **Iceberg fuzz: new/pub geo 0.477/0.480 = 0.994x, sum 219.9/220.0 = 0.999x** >10% deltas (5): q25 0.54->0.62 (+14%), q94 0.20->0.22 (+12%), q66 0.56->0.48 (-15%), q29 0.89->0.71 (-20%), q17 0.96->0.70 (-27%)

**SF1000**

- **MergeTree cold: new/pub geo 2.144/2.240 = 0.957x, sum 2853.4/2764.0 = 1.032x** >10% deltas (20): q92 0.07->0.10 (+28%), q72 23.71->28.55 (+20%), q95 603.29->696.52 (+15%), q83 0.30->0.33 (+11%), q65 5.83->5.19 (-11%), q03 0.09->0.08 (-12%), q77 3.31->2.85 (-14%), q69 2.72->2.28 (-16%), q26 1.96->1.63 (-17%), q80 5.72->4.63 (-19%), q04 38.91->30.12 (-23%), q16 1.90->1.45 (-24%), q52 0.31->0.23 (-26%), q19 0.54->0.40 (-27%), q42 0.29->0.21 (-28%), q29 6.29->4.52 (-28%), q13 8.60->6.17 (-28%), q68 6.60->4.62 (-30%), q31 8.64->6.04 (-30%), q62 1.82->0.99 (-45%)
- **MergeTree warm: new/pub geo 2.184/2.172 = 1.005x, sum 3144.4/2954.9 = 1.064x** >10% deltas (15): q92 0.07->0.10 (+31%), q72 23.57->29.41 (+25%), q18 6.57->7.92 (+20%), q22 0.57->0.64 (+13%), q95 609.46->685.61 (+12%), q67 431.75->478.87 (+11%), q07 4.72->4.12 (-13%), q37 0.09->0.08 (-13%), q55 0.12->0.10 (-14%), q80 5.91->4.86 (-18%), q20 0.37->0.30 (-20%), q19 0.53->0.42 (-21%), q52 0.31->0.24 (-23%), q42 0.29->0.22 (-25%), q16 2.06->1.46 (-29%)
- **MergeTree fuzz: new/pub geo 2.175/2.246 = 0.968x, sum 3092.5/3080.3 = 1.004x** >10% deltas (17): q92 0.07->0.09 (+27%), q66 2.41->2.84 (+18%), q72 18.76->21.67 (+15%), q26 1.70->1.96 (+15%), q94 1.24->1.40 (+12%), q77 3.47->3.09 (-11%), q37 0.10->0.09 (-13%), q16 2.40->2.08 (-14%), q49 5.20->4.38 (-16%), q55 0.19->0.15 (-21%), q69 2.33->1.82 (-22%), q15 0.75->0.57 (-24%), q42 0.30->0.22 (-25%), q52 0.32->0.23 (-27%), q19 0.47->0.33 (-30%), q40 0.90->0.52 (-43%), q20 0.45->0.25 (-44%)
- **Iceberg cold: new/pub geo 3.512/3.873 = 0.907x, sum 4381.3/4834.0 = 0.906x** >10% deltas (15): q21 1.26->1.84 (+46%), q10 2.05->2.95 (+44%), q94 2.41->3.03 (+26%), q85 2.09->1.87 (-11%), q86 0.63->0.57 (-11%), q66 5.20->4.60 (-12%), q83 0.47->0.41 (-13%), q81 1.79->1.56 (-13%), q15 1.21->1.04 (-14%), q16 2.27->1.92 (-15%), q51 7.88->6.12 (-22%), q39a 0.61->0.39 (-37%), q30 1.89->1.05 (-44%), q80 74.89->6.05 (-92%), q29 315.86->5.01 (-98%)
- **Iceberg warm: new/pub geo 3.191/3.264 = 0.978x, sum 4845.0/4935.9 = 0.982x** >10% deltas (3): q32 1.11->0.97 (-12%), q91 0.23->0.20 (-13%), q23b 40.33->30.18 (-25%)
- **Iceberg fuzz: new/pub geo 3.367/3.428 = 0.982x, sum 4893.8/5022.3 = 0.974x** >10% deltas (3): q55 1.23->1.43 (+17%), q67 472.90->425.17 (-10%), q76 3.07->2.68 (-13%)

## Anomalies
- **Iceberg SF1000 q29 is bimodal, at about 5 s or about 312 s, with identical answers.** This run's S3-cold pass took 5.0 s. Every later pass took 312–340 s (warm, local-cold, fuzz seed 11), and fuzz seed 23 took 164 s. The published S3-cold pass was slow (316 s), but the published aborted attempt's first pass was also slow (317 s). So the fast mode is not caused by an empty cache. It looks like a plan or ordering choice that depends on state the server builds at run time. This was not diagnosed.
- **Iceberg SF1000 q80 is bimodal too:** 6 s on S3-cold, local-cold and fuzz, but 73–77 s on both warm passes. The published run shows the same pattern, except that its S3-cold pass was slow (75 s).
- **Iceberg SF1000 statements that are slower warm than cold, in both runs:** q23a (30.5 s cold, 47 s warm) and q23b on the fuzz seeds. q72 goes the other way (95 s cold and local-cold, 63 s warm). These are engine behaviour, not cache effects. The warm passes read from the cache, with 49 S3 GETs in total.
- **Iceberg SF1000 q93 and q50 take about 780 s and about 1010 s on every pass,** against 4 s and 5 s on MergeTree. The published run is the same. Together they are about 37% of the Iceberg SF1000 suite.
- **MergeTree SF1000 q14b fuzz seed 11 took 1705 s,** close to the 1800 s timeout (published: 1498 s warm).

## Correctness
- **Failing statements:** the same 9 fail on every seed and every pass, with the same analyzer errors as published. No statement was rewritten.
  - **The statements and errors:**
    - q14a: Code 206, a subquery needs an alias.
    - q33, q56 and q60: Code 215, `tmp1.total_sales` is not under aggregation.
    - q71: Code 215, `tmp.ext_price` is not under aggregation.
    - q47 and q57: Code 47, an unknown identifier, from window scoping.
    - q58: Code 207, an ambiguous identifier `item_id`.
    - q75: Code 43, Variant(Decimal(9,2), Float64) inside sum.
  - **Error counts:**

    | | MergeTree | Iceberg |
    |---|--:|--:|
    | SF100 | 72 | 81 |
    | SF1000 | 45 | 54 |

    The Iceberg counts are higher only because of the extra local-cold pass.
- **Timeouts:** none at either scale factor.
- **Against the DuckDB 2.0.1 oracle** with NULLS LAST (`compare.py res duckdb_nl <engine> SF`, checked against the first answer of each statement on each seed):

  | | identical | within 1e-4 | differ | missing (= failing) |
  |---|--:|--:|--:|--:|
  | SF100 MergeTree 26.11.5.8 | 390 | 11 | 69 | 45 |
  | SF100 Iceberg 26.11.5.8 | 391 | 11 | 68 | 45 |
  | SF100 Iceberg 26.11.4.11 (pub) | 392 | 11 | 67 | 45 |
  | SF1000 MergeTree 26.11.5.8 | 221 | 17 | 44 | 27 |
  | SF1000 Iceberg 26.11.5.8 | 221 | 17 | 44 | 27 |
  | SF1000 published (both) | 221 | 17 | 44 | 27 |

  - **Same statements as published.** At SF100 the differing answers fall in the same 17 statements as published: q02, q04, q05, q12, q20, q31, q36, q49, q54, q59, q61, q65, q66, q77, q78, q80 and q98. At SF1000 the 44 differing (seed, statement) pairs are exactly the published pairs, in q02, q05, q11, q12, q20, q31, q36, q49, q54, q59, q61, q65, q77, q78, q80 and q98.
  - **Main cause:** most of these come from ClickHouse's decimal division, which truncates ratios to 2 decimals. q77 and q80 also lose their ROLLUP labels.
  - **q65 is the only change in the counts at SF100:** 2–3 more q65 seeds differ. q65 orders by store and item name under `LIMIT 100` with ties on both keys, and its digest changes between passes on every run, old and new. It is a tie artifact, not a regression.
  - **MergeTree and Iceberg agree with each other on every answer except q65:** 467/470 at SF100 and 279/282 at SF1000.
  - **q23b:** ClickHouse's SF1000 q23b matches the oracle. The #364 problem is Lakeserve's and does not apply here.

## Many users (BI mix, MergeTree, `conc.py`, `use_query_cache=0`)

| SF100 users | QPH | p50 | p95 | p99 | max | memory peak (GB) | published QPH / p50 / p95 / p99 |
|---|--:|--:|--:|--:|--:|--:|---|
| 1 | 10,044 | 0.24 | 0.74 | 0.86 | 0.9 | 5.1 | 10,380 / 0.24 / 0.73 / 0.79 |
| 16 | 12,900 | 3.34 | 9.60 | 10.15 | 11.4 | 10.3 | 13,344 / 3.21 / 9.55 / 10.41 |
| 32 | 12,948 | 7.33 | 18.87 | 20.18 | 25.5 | 14.2 | 13,284 / 7.21 / 19.11 / 22.72 |
| 64 | 13,224 | 13.71 | 41.84 | 61.57 | 73.1 | 32.8 | 13,548 / 12.54 / 44.20 / 62.63 |

| SF1000 users | QPH | p50 | p95 | p99 | max | memory peak (GB) | published QPH / p50 / p95 / p99 |
|---|--:|--:|--:|--:|--:|--:|---|
| 1 | 1,236 | 2.84 | 6.23 | 6.44 | 7.1 | 19.0 | 1,236 / 2.81 / 6.27 / 6.68 |
| 16 | 1,284 | 44.75 | 86.01 | 97.73 | 99.0 | 37.4 | 1,284 / 38.72 / 87.79 / 91.73 |
| 32 | 1,500 | 59.22 | 147.23 | 188.43 | 205.9 | 50.7 | 1,416 / 61.25 / 146.96 / 177.91 |

Latencies are in seconds; memory is `MemoryTracking` or `MemoryResident`, sampled every 2 s.
- **Throughput:** SF100 throughput is 1–3% below published at every level. SF1000 matches at 1 and 16 users and is 6% higher at 32 users (125 against 118 completed statements, a small sample).
- **Errors:** none at any level.
- **Answers:** every measured answer (4,093 at SF100 and 335 at SF1000) matched its digest from this run's single-user ladder or from the published many-users run.

## Spend (list price, on-demand; not billing)

| item | hours | $ |
|---|--:|--:|
| MergeTree server, m8gd.16xlarge, 06:10–12:38 UTC | 6.48 | 23.92 |
| Iceberg server, m8gd.16xlarge, 06:10–15:08 UTC | 8.97 | 33.09 |
| two m8gd.xlarge clients | 15.45 | 3.57 |
| S3 requests (about 40k GET/HEAD/LIST) | – | ≈0.02 |
| **total** | | **≈60.6** (stream budget $90) |

All four instances were terminated:
- MergeTree server and client: terminate requested at 12:38 UTC, both reported shutting-down.
- Iceberg server and client: terminate requested at 15:08 UTC, both confirmed `terminated`.

## Caveats
- **Single samples:** each cold protocol ran once per scale factor and mode. Warm values are medians of 3 (SF100) or 2 (SF1000), and fuzz values are geomeans over 4 or 2 seeds.
- **Different boxes from the published runs:** MergeTree and Iceberg ran on separate, identical servers, as the published runs did. The MergeTree data was reloaded from the same Parquet, so its part layout may differ from the published load; the A/B suggests this explains the SF100 small-scan gap.
- **Order:** on the Iceberg server the local-cold pass came after the fuzz passes, so its cache also held whatever the fuzz seeds had read (242 GB at SF1000).
- **Engine pairing:** these are ClickHouse-only reruns. The Lakeserve, DuckDB and Databricks figures in other records were not rerun in this window.
- **Restart wait:** after each restart the Iceberg pass waits until the filesystem cache index has finished loading. The published reset only waited for `/ping` plus 5 s. With an empty cache (S3-cold) this makes no difference.

## Raw data and scripts
- **Per-statement numbers, new and published side by side:** [results/reports/2026-11-29-tpcds-clickhouse-rerun-perq.csv](../results/reports/2026-11-29-tpcds-clickhouse-rerun-perq.csv).
- **Every timed record:** `2026-11-29-tpcds-clickhouse-rerun.tgz` (raw-data release, [raw/MANIFEST.csv](../raw/MANIFEST.csv)). It holds the ladder, A/B and many-users jsonl for each mode and scale factor, the counter snapshots and the part listings; the logs are not kept. The ladders and A/B runs are normalized as `results/statements/2026-11-29-clickhouse-rerun-*.csv` and the many-users runs as `results/concurrency/2026-11-29-clickhouse-rerun-*.csv`.
- **Full answers, scripts and the oracle comparison output:** `~/.capy/work/embb113/clickhouse/` on Research. The scripts are `chladder.sh`, `chcounters.py`, `mt-run.sh`, `ab.sh`, `analyze.py`, `counters.py` and `perq.py`, plus `ud-*.sh` for instance setup. The full answers are under `res/ch-mt` and `res/ch-ice`, and the oracle diffs are in `compare-*.txt`.

## Per statement (s)

Cold is one pass, warm the median of passes, fuzz the geomean over seeds. "pub" columns are the published warm medians (MergeTree 26.11.2.4, Iceberg 26.11.4.11). ERR = analyzer error.

### SF100

| q | MT cold (local disk) | MT warm | MT fuzz | MT warm pub | ICE cold, first read from S3 | ICE cold, local disk | ICE warm | ICE fuzz | ICE warm pub |
|---|--:|--:|--:|--:|--:|--:|--:|--:|--:|
| q01 | 0.16 | 0.12 | 0.12 | 0.12 | 2.38 | 0.84 | 0.19 | 0.39 | 0.24 |
| q02 | 0.27 | 0.25 | 0.25 | 0.25 | 1.78 | 0.51 | 0.20 | 0.20 | 0.21 |
| q03 | 0.04 | 0.03 | 0.03 | 0.02 | 1.82 | 0.49 | 0.17 | 0.19 | 0.17 |
| q04 | 2.92 | 2.93 | 2.91 | 2.82 | 5.97 | 2.50 | 2.21 | 2.25 | 2.20 |
| q05 | 0.50 | 0.47 | 0.48 | 0.46 | 2.74 | 1.07 | 0.59 | 0.58 | 0.58 |
| q06 | 0.19 | 0.19 | 0.19 | 0.19 | 0.47 | 0.41 | 0.23 | 0.23 | 0.23 |
| q07 | 0.47 | 0.43 | 0.43 | 0.42 | 1.89 | 0.80 | 0.49 | 0.47 | 0.48 |
| q08 | 0.25 | 0.19 | 0.25 | 0.18 | 0.22 | 0.23 | 0.19 | 0.19 | 0.19 |
| q09 | 1.15 | 1.17 | 1.16 | 1.15 | 1.72 | 1.71 | 1.55 | 1.56 | 1.57 |
| q10 | 0.30 | 0.30 | 0.31 | 0.31 | 0.71 | 0.35 | 0.31 | 0.30 | 0.31 |
| q11 | 1.82 | 1.88 | 1.93 | 1.84 | 1.35 | 1.33 | 1.26 | 1.31 | 1.27 |
| q12 | 0.09 | 0.09 | 0.09 | 0.08 | 0.14 | 0.18 | 0.17 | 0.16 | 0.17 |
| q13 | 0.71 | 0.78 | 0.71 | 0.76 | 0.72 | 0.70 | 0.66 | 0.59 | 0.64 |
| q14a | ERR | ERR | ERR | ERR | ERR | ERR | ERR | ERR | ERR |
| q14b | 92.43 | 102 | 118 | 96.55 | 83.20 | 82.68 | 83.14 | 98.92 | 84.07 |
| q15 | 0.11 | 0.11 | 0.11 | 0.10 | 0.30 | 0.18 | 0.17 | 0.18 | 0.17 |
| q16 | 0.32 | 0.28 | 0.24 | 0.27 | 1.29 | 0.36 | 0.24 | 0.33 | 0.24 |
| q17 | 0.50 | 0.48 | 0.50 | 0.50 | 1.03 | 0.78 | 0.79 | 0.70 | 0.79 |
| q18 | 1.02 | 1.03 | 1.14 | 0.94 | 1.74 | 0.95 | 0.92 | 1.01 | 0.96 |
| q19 | 0.17 | 0.17 | 0.15 | 0.10 | 0.36 | 0.36 | 0.35 | 0.36 | 0.35 |
| q20 | 0.08 | 0.08 | 0.08 | 0.08 | 0.07 | 0.06 | 0.09 | 0.08 | 0.09 |
| q21 | 0.05 | 0.05 | 0.05 | 0.05 | 1.39 | 0.33 | 0.10 | 0.14 | 0.10 |
| q22 | 0.34 | 0.32 | 0.42 | 0.30 | 0.82 | 0.44 | 0.38 | 0.55 | 0.38 |
| q23a | 2.89 | 2.89 | 3.47 | 2.65 | 2.84 | 2.79 | 2.84 | 3.86 | 2.86 |
| q23b | 2.93 | 2.92 | 3.45 | 2.65 | 2.81 | 2.76 | 2.82 | 3.83 | 2.84 |
| q24a | 0.46 | 0.44 | 0.53 | 0.41 | 0.85 | 0.86 | 1.54 | 1.12 | 1.54 |
| q24b | 0.45 | 0.45 | 0.48 | 0.41 | 3.17 | 3.17 | 3.13 | 1.28 | 3.29 |
| q25 | 0.48 | 0.47 | 0.46 | 0.48 | 0.67 | 0.67 | 0.64 | 0.62 | 0.68 |
| q26 | 0.21 | 0.21 | 0.21 | 0.20 | 0.29 | 0.19 | 0.22 | 0.25 | 0.23 |
| q27 | 0.83 | 0.83 | 0.84 | 0.77 | 0.83 | 0.85 | 0.83 | 0.85 | 0.83 |
| q28 | 1.00 | 0.95 | 0.95 | 0.93 | 1.65 | 1.41 | 1.35 | 1.36 | 1.36 |
| q29 | 0.54 | 0.54 | 0.53 | 0.56 | 0.85 | 0.82 | 0.80 | 0.71 | 0.83 |
| q30 | 0.12 | 0.12 | 0.12 | 0.11 | 0.56 | 0.23 | 0.20 | 0.21 | 0.20 |
| q31 | 0.80 | 0.79 | 0.79 | 0.78 | 1.09 | 0.86 | 0.79 | 0.85 | 0.81 |
| q32 | 0.06 | 0.06 | 0.06 | 0.07 | 0.16 | 0.17 | 0.17 | 0.17 | 0.19 |
| q33 | ERR | ERR | ERR | ERR | ERR | ERR | ERR | ERR | ERR |
| q34 | 0.41 | 0.41 | 0.40 | 0.40 | 0.31 | 0.30 | 0.29 | 0.30 | 0.29 |
| q35 | 0.36 | 0.36 | 0.36 | 0.35 | 0.38 | 0.38 | 0.37 | 0.41 | 0.37 |
| q36 | 0.30 | 0.30 | 0.30 | 0.29 | 0.40 | 0.40 | 0.39 | 0.39 | 0.39 |
| q37 | 0.04 | 0.04 | 0.04 | 0.04 | 0.22 | 0.13 | 0.13 | 0.15 | 0.13 |
| q38 | 1.58 | 1.62 | 1.60 | 1.57 | 1.50 | 1.52 | 1.49 | 1.51 | 1.52 |
| q39a | 0.16 | 0.16 | 0.16 | 0.15 | 0.40 | 0.20 | 0.17 | 0.18 | 0.17 |
| q39b | 0.15 | 0.14 | 0.14 | 0.14 | 0.15 | 0.15 | 0.16 | 0.15 | 0.15 |
| q40 | 0.12 | 0.11 | 0.13 | 0.10 | 0.32 | 0.12 | 0.10 | 0.11 | 0.11 |
| q41 | 0.04 | 0.04 | 0.04 | 0.04 | 0.04 | 0.04 | 0.03 | 0.04 | 0.03 |
| q42 | 0.08 | 0.08 | 0.08 | 0.05 | 0.22 | 0.23 | 0.23 | 0.23 | 0.23 |
| q43 | 0.23 | 0.23 | 0.23 | 0.23 | 0.21 | 0.21 | 0.20 | 0.20 | 0.20 |
| q44 | 0.35 | 0.33 | 0.35 | 0.32 | 0.52 | 0.52 | 0.52 | 0.52 | 0.51 |
| q45 | 0.10 | 0.09 | 0.09 | 0.09 | 0.25 | 0.12 | 0.11 | 0.11 | 0.11 |
| q46 | 0.53 | 0.53 | 0.53 | 0.53 | 0.39 | 0.40 | 0.37 | 0.39 | 0.39 |
| q47 | ERR | ERR | ERR | ERR | ERR | ERR | ERR | ERR | ERR |
| q48 | 0.53 | 0.53 | 0.53 | 0.52 | 0.59 | 0.59 | 0.59 | 0.60 | 0.60 |
| q49 | 0.53 | 0.52 | 0.51 | 0.50 | 1.13 | 0.72 | 0.70 | 0.65 | 0.69 |
| q50 | 0.59 | 0.59 | 0.60 | 0.58 | 3.12 | 3.30 | 2.38 | 6.22 | 2.52 |
| q51 | 0.97 | 0.79 | 0.79 | 0.78 | 1.32 | 1.29 | 1.10 | 1.16 | 1.10 |
| q52 | 0.10 | 0.10 | 0.10 | 0.06 | 0.25 | 0.25 | 0.25 | 0.25 | 0.25 |
| q53 | 0.23 | 0.22 | 0.22 | 0.22 | 0.29 | 0.29 | 0.27 | 0.29 | 0.28 |
| q54 | 0.33 | 0.33 | 0.32 | 0.32 | 0.34 | 0.37 | 0.35 | 0.35 | 0.34 |
| q55 | 0.05 | 0.05 | 0.07 | 0.04 | 0.21 | 0.21 | 0.20 | 0.24 | 0.21 |
| q56 | ERR | ERR | ERR | ERR | ERR | ERR | ERR | ERR | ERR |
| q57 | ERR | ERR | ERR | ERR | ERR | ERR | ERR | ERR | ERR |
| q58 | ERR | ERR | ERR | ERR | ERR | ERR | ERR | ERR | ERR |
| q59 | 0.77 | 0.73 | 0.77 | 0.70 | 0.51 | 0.51 | 0.53 | 0.49 | 0.54 |
| q60 | ERR | ERR | ERR | ERR | ERR | ERR | ERR | ERR | ERR |
| q61 | 0.03 | 0.03 | 0.06 | 0.03 | 0.05 | 0.05 | 0.05 | 0.10 | 0.05 |
| q62 | 0.13 | 0.12 | 0.13 | 0.12 | 0.41 | 0.31 | 0.19 | 0.18 | 0.20 |
| q63 | 0.23 | 0.23 | 0.23 | 0.22 | 0.29 | 0.30 | 0.28 | 0.29 | 0.28 |
| q64 | 0.37 | 0.36 | 0.44 | 0.30 | 1.86 | 1.39 | 1.23 | 1.64 | 1.24 |
| q65 | 0.73 | 0.71 | 0.69 | 0.67 | 0.79 | 0.80 | 0.78 | 1.70 | 0.78 |
| q66 | 0.47 | 0.30 | 0.30 | 0.31 | 1.16 | 0.66 | 0.34 | 0.48 | 0.34 |
| q67 | 47.87 | 48.94 | 48.35 | 44.72 | 43.80 | 43.95 | 44.04 | 45.28 | 44.64 |
| q68 | 0.55 | 0.53 | 0.54 | 0.53 | 0.82 | 0.58 | 0.53 | 0.53 | 0.53 |
| q69 | 0.33 | 0.31 | 0.30 | 0.30 | 0.59 | 0.41 | 0.40 | 0.23 | 0.41 |
| q70 | 0.44 | 0.44 | 0.44 | 0.43 | 0.43 | 0.43 | 0.41 | 0.42 | 0.40 |
| q71 | ERR | ERR | ERR | ERR | ERR | ERR | ERR | ERR | ERR |
| q72 | 2.35 | 2.38 | 2.40 | 2.17 | 7.74 | 7.60 | 5.12 | 7.62 | 5.07 |
| q73 | 0.35 | 0.36 | 0.35 | 0.35 | 0.25 | 0.25 | 0.26 | 0.26 | 0.23 |
| q74 | 1.19 | 1.22 | 1.21 | 1.16 | 0.98 | 0.97 | 0.90 | 0.97 | 0.88 |
| q75 | ERR | ERR | ERR | ERR | ERR | ERR | ERR | ERR | ERR |
| q76 | 0.35 | 0.34 | 0.35 | 0.34 | 0.34 | 0.35 | 0.36 | 0.40 | 0.34 |
| q77 | 0.38 | 0.38 | 0.38 | 0.38 | 1.01 | 0.45 | 0.34 | 0.35 | 0.34 |
| q78 | 1.70 | 1.65 | 1.70 | 1.61 | 3.32 | 3.32 | 3.29 | 2.79 | 3.27 |
| q79 | 0.51 | 0.51 | 0.56 | 0.51 | 0.33 | 0.33 | 0.32 | 0.41 | 0.32 |
| q80 | 0.62 | 0.61 | 0.61 | 0.61 | 0.71 | 0.65 | 0.63 | 0.62 | 0.64 |
| q81 | 0.18 | 0.17 | 0.16 | 0.16 | 0.52 | 0.19 | 0.18 | 0.20 | 0.18 |
| q82 | 0.06 | 0.06 | 0.06 | 0.06 | 0.18 | 0.19 | 0.19 | 0.20 | 0.19 |
| q83 | 0.10 | 0.11 | 0.09 | 0.10 | 0.19 | 0.17 | 0.16 | 0.17 | 0.16 |
| q84 | 0.05 | 0.05 | 0.05 | 0.05 | 0.34 | 0.12 | 0.17 | 0.20 | 0.19 |
| q85 | 0.19 | 0.19 | 0.19 | 0.19 | 0.79 | 0.41 | 0.41 | 0.41 | 0.41 |
| q86 | 0.07 | 0.07 | 0.07 | 0.07 | 0.10 | 0.16 | 0.10 | 0.13 | 0.11 |
| q87 | 1.64 | 1.65 | 1.66 | 1.61 | 1.57 | 1.57 | 1.53 | 1.57 | 1.56 |
| q88 | 1.54 | 1.54 | 1.55 | 1.52 | 1.23 | 1.22 | 1.12 | 1.14 | 1.13 |
| q89 | 0.25 | 0.25 | 0.26 | 0.25 | 0.35 | 0.35 | 0.32 | 0.34 | 0.33 |
| q90 | 0.12 | 0.12 | 0.12 | 0.12 | 0.16 | 0.17 | 0.12 | 0.13 | 0.14 |
| q91 | 0.06 | 0.06 | 0.06 | 0.06 | 0.11 | 0.10 | 0.10 | 0.10 | 0.09 |
| q92 | 0.04 | 0.04 | 0.04 | 0.04 | 0.20 | 0.21 | 0.20 | 0.22 | 0.23 |
| q93 | 0.47 | 0.48 | 0.22 | 0.48 | 2.00 | 2.05 | 1.49 | 1.48 | 1.54 |
| q94 | 0.16 | 0.17 | 0.16 | 0.17 | 0.44 | 0.25 | 0.27 | 0.22 | 0.28 |
| q95 | 12.42 | 17.89 | 18.24 | 17.41 | 7.28 | 7.21 | 7.10 | 7.21 | 7.23 |
| q96 | 0.19 | 0.19 | 0.19 | 0.19 | 0.15 | 0.15 | 0.14 | 0.14 | 0.14 |
| q97 | 0.57 | 0.57 | 0.59 | 0.56 | 0.59 | 0.60 | 0.58 | 0.62 | 0.59 |
| q98 | 0.21 | 0.21 | 0.21 | 0.19 | 0.31 | 0.31 | 0.31 | 0.30 | 0.31 |
| q99 | 0.21 | 0.21 | 0.21 | 0.20 | 0.16 | 0.17 | 0.17 | 0.18 | 0.16 |

### SF1000

| q | MT cold (local disk) | MT warm | MT fuzz | MT warm pub | ICE cold, first read from S3 | ICE cold, local disk | ICE warm | ICE fuzz | ICE warm pub |
|---|--:|--:|--:|--:|--:|--:|--:|--:|--:|
| q01 | 0.74 | 0.74 | 0.70 | 0.72 | 3.32 | 1.58 | 0.79 | 1.41 | 0.77 |
| q02 | 1.81 | 1.81 | 1.84 | 1.76 | 6.90 | 1.91 | 1.50 | 1.19 | 1.58 |
| q03 | 0.08 | 0.07 | 0.07 | 0.07 | 9.13 | 2.28 | 0.94 | 1.05 | 0.95 |
| q04 | 30.12 | 33.60 | 31.55 | 32.46 | 31.44 | 18.48 | 18.13 | 18.70 | 18.88 |
| q05 | 3.87 | 3.99 | 4.08 | 4.05 | 152 | 145 | 147 | 147 | 150 |
| q06 | 1.20 | 1.25 | 1.23 | 1.22 | 1.90 | 1.64 | 1.47 | 1.47 | 1.46 |
| q07 | 3.99 | 4.12 | 4.45 | 4.72 | 10.04 | 3.69 | 3.36 | 3.30 | 3.33 |
| q08 | 2.76 | 1.48 | 2.54 | 1.51 | 1.49 | 1.48 | 1.50 | 1.36 | 1.51 |
| q09 | 9.99 | 10.19 | 10.27 | 10.09 | 9.74 | 9.83 | 9.89 | 9.99 | 9.98 |
| q10 | 1.97 | 2.11 | 2.02 | 2.09 | 2.95 | 1.52 | 1.43 | 1.47 | 1.49 |
| q11 | 19.01 | 19.90 | 19.67 | 19.28 | 11.08 | 10.99 | 10.99 | 11.08 | 11.05 |
| q12 | 0.32 | 0.33 | 0.34 | 0.31 | 0.42 | 0.42 | 0.40 | 0.42 | 0.40 |
| q13 | 6.17 | 6.68 | 6.43 | 6.50 | 3.40 | 3.40 | 3.34 | 3.36 | 3.31 |
| q14a | ERR | ERR | ERR | ERR | ERR | ERR | ERR | ERR | ERR |
| q14b | 1282 | 1554 | 1600 | 1498 | 1117 | 1111 | 1123 | 1265 | 1135 |
| q15 | 0.70 | 0.73 | 0.57 | 0.69 | 1.04 | 1.09 | 0.86 | 0.81 | 0.91 |
| q16 | 1.45 | 1.46 | 2.08 | 2.06 | 1.92 | 0.51 | 0.40 | 0.82 | 0.42 |
| q17 | 4.33 | 4.30 | 3.96 | 4.31 | 5.61 | 5.09 | 4.37 | 26.07 | 4.68 |
| q18 | 7.78 | 7.92 | 8.05 | 6.57 | 10.81 | 6.75 | 6.95 | 7.48 | 7.35 |
| q19 | 0.40 | 0.42 | 0.33 | 0.53 | 2.08 | 2.09 | 2.05 | 1.98 | 2.09 |
| q20 | 0.28 | 0.30 | 0.25 | 0.37 | 0.18 | 0.18 | 0.20 | 0.31 | 0.21 |
| q21 | 0.07 | 0.07 | 0.08 | 0.07 | 1.84 | 0.40 | 0.13 | 0.22 | 0.14 |
| q22 | 0.66 | 0.64 | 0.69 | 0.57 | 1.16 | 0.82 | 0.72 | 1.04 | 0.80 |
| q23a | 32.82 | 30.46 | 42.18 | 30.67 | 30.50 | 30.61 | 47.03 | 58.43 | 48.79 |
| q23b | 30.82 | 30.07 | 40.30 | 29.87 | 30.42 | 29.98 | 30.18 | 55.92 | 40.33 |
| q24a | 3.14 | 3.08 | 3.56 | 3.15 | 5.95 | 6.07 | 5.47 | 7.36 | 5.75 |
| q24b | 2.97 | 2.97 | 3.09 | 2.97 | 5.61 | 5.41 | 5.74 | 5.84 | 5.67 |
| q25 | 3.56 | 3.54 | 3.59 | 3.73 | 3.54 | 3.50 | 147 | 153 | 152 |
| q26 | 1.63 | 1.66 | 1.96 | 1.73 | 1.23 | 1.00 | 1.36 | 2.64 | 1.41 |
| q27 | 4.51 | 4.72 | 4.70 | 4.71 | 3.81 | 3.64 | 3.66 | 3.80 | 3.74 |
| q28 | 8.40 | 8.57 | 8.43 | 8.52 | 9.45 | 8.90 | 8.92 | 9.00 | 9.02 |
| q29 | 4.52 | 4.67 | 4.58 | 4.25 | 5.01 | 312 | 315 | 236 | 320 |
| q30 | 0.43 | 0.44 | 0.43 | 0.45 | 1.05 | 1.49 | 1.25 | 1.25 | 1.28 |
| q31 | 6.04 | 6.12 | 6.10 | 6.06 | 4.83 | 4.64 | 4.43 | 4.54 | 4.45 |
| q32 | 0.12 | 0.12 | 0.11 | 0.12 | 0.90 | 0.92 | 0.97 | 0.57 | 1.11 |
| q33 | ERR | ERR | ERR | ERR | ERR | ERR | ERR | ERR | ERR |
| q34 | 3.07 | 3.11 | 3.18 | 3.09 | 1.38 | 1.39 | 1.33 | 1.38 | 1.34 |
| q35 | 2.62 | 2.68 | 2.70 | 2.62 | 1.99 | 2.00 | 1.96 | 2.14 | 1.96 |
| q36 | 2.15 | 2.17 | 2.21 | 2.16 | 2.50 | 2.52 | 2.46 | 2.75 | 2.45 |
| q37 | 0.08 | 0.08 | 0.09 | 0.09 | 0.42 | 0.43 | 0.49 | 0.61 | 0.49 |
| q38 | 15.14 | 15.48 | 15.21 | 15.16 | 13.94 | 13.89 | 14.01 | 13.97 | 14.15 |
| q39a | 0.23 | 0.24 | 0.24 | 0.23 | 0.39 | 0.27 | 0.27 | 0.28 | 0.27 |
| q39b | 0.19 | 0.20 | 0.20 | 0.19 | 0.19 | 0.19 | 0.20 | 0.19 | 0.20 |
| q40 | 0.86 | 0.89 | 0.52 | 0.91 | 1.53 | 1.09 | 0.90 | 0.91 | 0.87 |
| q41 | 0.04 | 0.04 | 0.04 | 0.04 | 0.04 | 0.04 | 0.04 | 0.04 | 0.04 |
| q42 | 0.21 | 0.22 | 0.22 | 0.29 | 1.35 | 1.34 | 1.33 | 1.33 | 1.32 |
| q43 | 2.01 | 2.07 | 2.00 | 2.06 | 1.45 | 1.44 | 1.37 | 1.35 | 1.37 |
| q44 | 2.47 | 2.20 | 2.54 | 2.19 | 2.62 | 2.62 | 2.63 | 2.65 | 2.67 |
| q45 | 0.50 | 0.54 | 0.53 | 0.54 | 0.48 | 0.43 | 0.43 | 0.43 | 0.44 |
| q46 | 4.22 | 4.33 | 4.30 | 4.29 | 2.09 | 2.08 | 2.03 | 2.08 | 2.06 |
| q47 | ERR | ERR | ERR | ERR | ERR | ERR | ERR | ERR | ERR |
| q48 | 4.50 | 4.58 | 4.53 | 4.55 | 3.49 | 4.86 | 3.47 | 3.50 | 3.52 |
| q49 | 4.62 | 5.12 | 4.38 | 4.82 | 7.16 | 4.69 | 4.73 | 4.34 | 4.82 |
| q50 | 5.34 | 6.12 | 5.38 | 5.80 | 1010 | 1007 | 1017 | 1012 | 1036 |
| q51 | 4.23 | 3.80 | 3.66 | 3.67 | 6.12 | 5.01 | 6.27 | 6.10 | 6.05 |
| q52 | 0.23 | 0.24 | 0.23 | 0.31 | 1.37 | 1.36 | 1.36 | 1.35 | 1.37 |
| q53 | 1.79 | 1.84 | 1.79 | 1.83 | 1.88 | 1.87 | 1.76 | 1.80 | 1.80 |
| q54 | 2.20 | 2.24 | 2.00 | 2.07 | 1.71 | 1.71 | 1.65 | 1.56 | 1.55 |
| q55 | 0.11 | 0.10 | 0.15 | 0.12 | 1.10 | 1.11 | 1.09 | 1.43 | 1.11 |
| q56 | ERR | ERR | ERR | ERR | ERR | ERR | ERR | ERR | ERR |
| q57 | ERR | ERR | ERR | ERR | ERR | ERR | ERR | ERR | ERR |
| q58 | ERR | ERR | ERR | ERR | ERR | ERR | ERR | ERR | ERR |
| q59 | 6.58 | 6.48 | 6.28 | 6.30 | 3.74 | 3.75 | 4.13 | 3.50 | 4.07 |
| q60 | ERR | ERR | ERR | ERR | ERR | ERR | ERR | ERR | ERR |
| q61 | 4.73 | 4.79 | 4.66 | 5.25 | 3.60 | 3.62 | 3.48 | 3.62 | 3.57 |
| q62 | 0.99 | 1.12 | 0.99 | 1.19 | 1.07 | 0.97 | 0.74 | 0.83 | 0.75 |
| q63 | 1.77 | 1.83 | 1.78 | 1.80 | 1.83 | 1.85 | 1.72 | 1.74 | 1.76 |
| q64 | 0.75 | 0.84 | 1.21 | 0.83 | 8.88 | 7.74 | 7.75 | 9.16 | 7.86 |
| q65 | 5.19 | 5.43 | 5.19 | 5.20 | 4.91 | 4.78 | 8.02 | 10.75 | 8.30 |
| q66 | 2.58 | 2.47 | 2.84 | 2.44 | 4.60 | 2.25 | 1.89 | 2.38 | 2.02 |
| q67 | 456 | 479 | 437 | 432 | 439 | 420 | 433 | 425 | 449 |
| q68 | 4.62 | 5.14 | 4.60 | 5.10 | 2.79 | 2.27 | 2.20 | 2.21 | 2.21 |
| q69 | 2.28 | 2.14 | 1.82 | 2.10 | 1.98 | 1.59 | 1.51 | 0.58 | 1.52 |
| q70 | 3.86 | 4.29 | 3.83 | 3.97 | 2.96 | 2.96 | 2.78 | 2.81 | 2.77 |
| q71 | ERR | ERR | ERR | ERR | ERR | ERR | ERR | ERR | ERR |
| q72 | 28.55 | 29.41 | 21.67 | 23.57 | 95.25 | 95.10 | 62.91 | 77.00 | 65.56 |
| q73 | 2.83 | 3.02 | 2.95 | 2.90 | 1.19 | 1.24 | 1.15 | 1.22 | 1.17 |
| q74 | 11.31 | 12.35 | 11.39 | 13.33 | 7.38 | 7.37 | 7.07 | 7.40 | 7.37 |
| q75 | ERR | ERR | ERR | ERR | ERR | ERR | ERR | ERR | ERR |
| q76 | 2.65 | 2.80 | 2.96 | 2.73 | 2.50 | 2.57 | 2.46 | 2.68 | 2.49 |
| q77 | 2.85 | 3.18 | 3.09 | 3.35 | 2.88 | 2.18 | 2.15 | 2.09 | 2.17 |
| q78 | 22.18 | 21.90 | 21.85 | 20.66 | 20.07 | 20.16 | 20.00 | 20.27 | 20.56 |
| q79 | 4.62 | 4.64 | 5.11 | 4.63 | 1.90 | 1.94 | 1.86 | 2.58 | 1.88 |
| q80 | 4.63 | 4.86 | 5.08 | 5.91 | 6.05 | 6.19 | 75.07 | 5.00 | 76.97 |
| q81 | 0.67 | 0.72 | 0.63 | 0.69 | 1.56 | 0.75 | 0.94 | 1.42 | 0.96 |
| q82 | 0.16 | 0.17 | 0.15 | 0.16 | 0.92 | 0.88 | 0.95 | 0.95 | 0.96 |
| q83 | 0.33 | 0.30 | 0.33 | 0.29 | 0.41 | 0.40 | 0.45 | 0.54 | 0.44 |
| q84 | 0.19 | 0.19 | 0.19 | 0.19 | 2.06 | 1.79 | 1.68 | 1.65 | 1.70 |
| q85 | 1.15 | 1.18 | 1.19 | 1.15 | 1.87 | 1.16 | 1.22 | 1.17 | 1.20 |
| q86 | 0.40 | 0.42 | 0.42 | 0.41 | 0.57 | 0.57 | 0.59 | 0.61 | 0.63 |
| q87 | 14.98 | 15.80 | 15.64 | 15.22 | 13.59 | 13.98 | 13.74 | 13.67 | 14.17 |
| q88 | 13.48 | 13.92 | 13.80 | 13.53 | 6.91 | 6.90 | 6.29 | 6.37 | 6.41 |
| q89 | 1.98 | 2.01 | 1.95 | 1.98 | 2.31 | 2.28 | 2.09 | 2.21 | 2.13 |
| q90 | 0.87 | 0.92 | 0.90 | 0.87 | 0.56 | 0.54 | 0.42 | 0.43 | 0.42 |
| q91 | 0.15 | 0.16 | 0.15 | 0.15 | 0.37 | 0.26 | 0.20 | 0.25 | 0.23 |
| q92 | 0.10 | 0.10 | 0.09 | 0.07 | 0.68 | 0.69 | 0.62 | 0.68 | 0.63 |
| q93 | 4.28 | 4.33 | 4.09 | 4.04 | 785 | 776 | 787 | 777 | 802 |
| q94 | 1.30 | 1.41 | 1.40 | 1.28 | 3.03 | 1.70 | 1.79 | 1.74 | 1.97 |
| q95 | 697 | 686 | 620 | 609 | 388 | 392 | 400 | 388 | 395 |
| q96 | 1.66 | 1.67 | 1.67 | 1.66 | 0.94 | 0.92 | 0.84 | 0.88 | 0.87 |
| q97 | 6.89 | 6.51 | 6.91 | 6.45 | 6.65 | 6.73 | 5.92 | 6.66 | 6.18 |
| q98 | 1.14 | 1.18 | 1.16 | 1.14 | 1.34 | 1.35 | 1.30 | 1.33 | 1.33 |
| q99 | 1.82 | 1.79 | 1.57 | 1.85 | 1.04 | 1.05 | 1.19 | 1.32 | 1.21 |
