# TPC-DS SF100 + SF1000 on current Lakeserve main, 4 workers (main-refresh, EMBB-113), 2026-11-30

Thread EMBB-113, stream "main-refresh", 2026-11-30 19:31–22:19 UTC.

## Question

What do the published 4-worker TPC-DS numbers look like on Lakeserve main as of 2026-11-30, which adds lakeserve#370 (catalog revalidation no longer holds up queries), datafusion#127 (cheaper integer IN-list filter in scans) and Victor's datafusion#103 and #119 to the published build? Are all answers still right, and is any statement slower?

## Builds

| Name | Lakeserve (contrastdata/lakeserve) | DataFusion fork | arrow-rs fork | Profile | Binary sha256 |
|---|---|---|---|---|---|
| **main** | 4de1fb93cf4d6479614b8c5f640a1af194874fba (origin/main, #370; unchanged from 19:31 to 22:19 UTC) | 540b93a448b7eed0bb6f57ada47c0bd701e724d6 (branch `lakeserve`) | 7d1954ae4e063c12ce189c8600d9df315e6a89b2 (branch `lakeserve`) | fast-release, aarch64, Rust 1.99.0 | 67239a55dfe03de96c4096d7407b07f68442ceaa3fd5004c811bf9a6245e2c34 |
| pub (published, 2026-11-29 candidate) | d0967874 (tree identical to main 22635104, #368) | 919bb6ae (tree identical to `lakeserve` 85cee2cf) | 7d1954ae | fast-release, Rust 1.99.0 | 09d8decfb2a9acd3de57dceace84789f7374ee6ed3afd309c741530ac6207494 |
| no119 (diagnostic) | 4de1fb93 | 540b93a4 with cff6da46 (#119) reversed | 7d1954ae | fast-release | e078336cdc20a5eec48e135f6655fe142f3164631747f3da0bf1fee67ac75c05 |
| no103 (diagnostic) | 4de1fb93 | 540b93a4 with a5a64bd6 (#103) reversed | 7d1954ae | fast-release | baefb4a3e74fd317e5db131e4cd599987f4d73917f8ad47b24f0aebe4622a285 |

- What differs between pub and main, checked by comparing git trees: Lakeserve f32314c6 (#369, release scripts only, not in the binary) and 4de1fb93 (#370: `table_max_staleness_secs` 60 → 600 s plus two invalidations). DataFusion 85cee2cf..540b93a4: a5a64bd6 (#103, `pre_selection_scatter` copies bitmaps a word at a time), cff6da46 (#119, the exact join-key check is credited only with what it adds to the Bloom test under it), f2b4da6b (#127, range-bitmap IN lists) and five dependabot commits that touch only `.github/workflows` and `docs/pyproject.toml`. After 540b93a4 the branch has only further dependabot CI/docs bumps (head 9f16e3da at 19:10 UTC).
- Main does not pin fork commits; its release workflow builds against the fork branch heads. Built as the published build was: `cargo build --locked --profile fast-release -p lakeserve` from GitHub tarballs (equivalent to `git archive`) of the three exact commits side by side (lakeserve/, datafusion/, arrow-rs/), on dev box i-00cb7ff9a2b3d9ad4 (m8gd.8xlarge), target dir on the instance store (/mnt/b; nothing on /mnt/flowbuild). 5 min 11 s from scratch. The diagnostic variants were built the same way, by reverse-applying the GitHub patch of one commit each.
- No unit tests were run on main; correctness rests on the oracle and the published answers below.
- Binaries: `s3://lakeserve-bench-289473115160-usw2/tmp/embb113-mainref/bin/{main,pub,no119,no103}/lakeserve` (+ `.sha256`); pub is a copy of `tmp/embb113-candidate/d0967874/lakeserve` (sha checked). Every node reported the expected sha256 (sha256sum on each node) and 4 registered workers before every rung and every repeat session.

## Hardware, data, settings (as published)

- **Cluster** `lakeserve-mainref`, us-west-2: coordinator m8gd.xlarge (on-demand, i-0c6142f48029a67a5) + 4 × m8gd.4xlarge workers (Spot: i-05813f61e0c1beb73, i-02e339ccae4b4cc99, i-0bd74df3948dbfccf, i-0910efc338431baad), block cache on NVMe at 60% of the volume. Priced at $3.92/h (on-demand list incl. coordinator). No Spot reclaim (4 workers registered before and after every step).
- **Client:** m8gd.xlarge on-demand (i-09af611b4658aca39), same subnet, Spark Connect, one statement at a time. Nothing else ran on the cluster or client.
- **Data:** Glue `lakeserve_tpcds_bench_sf100` / `_sf1000`, Iceberg v2 at s3://lakeserve-bench-289473115160-usw2/tpcds-bench/iceberg/.
- **Statements:** published `queries/lakeserve` sets: qual (103) and dsqgen seeds 11/23/37/59 (SF100) or 11/23 (SF1000). "94" = the set ClickHouse also answers (`ch94`). Timeout 900 s (SF100), 1800 s (SF1000).
- **Caches:** `lakeserve.reuse.rows=false` on every session. Block cache and join-build reuse as shipped; the reuse-off control sets `lakeserve.reuse.enabled=false`.
- **Protocol per rung** (rung.sh, unchanged from 2026-11-29-tpcds-candidate-ladder-many-users.md), SF1000 first, then SF100: (1) S3-cold: stop every node, wipe the block cache, drop the page cache, start, one qual pass; (2) warm: 2 passes (SF1000) or 3 (SF100), median per statement; (3) fuzz: one pass per seed, same processes; (4) NVMe-cold: stop, keep the block cache, drop the page cache, start, one qual pass; (5) one warm pass with `reuse.enabled=false`. S3 and block-cache counters scraped from every node before and after each step.

## Results (seconds; typical = geomean, suite = sum; 94 / 103)

| SF | protocol | main typical 94 / 103 | main suite 94 / 103 | published typical 94 / 103 | published suite 94 / 103 | typical | suite | worker S3 GETs (GB) | coordinator S3 GETs (GB) |
|---|---|--:|--:|--:|--:|--:|--:|--:|--:|
| 1000 | warm | **1.812** / 1.942 | 409.5 / 485.6 | 1.842 / 1.967 | 384.8 / 457.9 | −1.6% | +6.4% | 0 | 0 |
| 1000 | new parameters (188 / 206) | 1.891 / 2.024 | 859.0 / 1012.3 | 1.907 / 2.029 | 810.0 / 954.4 | −0.8% | +6.0% | 12.1k (21.2) | 0 |
| 1000 | cold, local disk | 1.895 / 2.015 | 401.3 / 475.1 | 1.895 / 2.007 | 385.7 / 455.6 | 0.0% | +4.0% | **0** | 69 (<1 MB) |
| 1000 | cold, first read from S3 | 2.163 / 2.278 | 428.0 / 502.8 | 2.101 / 2.208 | 397.1 / 464.7 | +2.9% | +7.8% | 110.4k (201.7) | 4.5k (0.43) |
| 1000 | warm, all reuse off | 1.806 / 1.933 | 403.7 / 480.4 | 1.826 / 1.948 | 385.0 / 457.6 | −1.1% | +4.9% | 0 | 0 |
| 100 | warm | **0.246** / 0.259 | 44.2 / 51.5 | 0.253 / 0.267 | 43.9 / 51.1 | −2.9% | +0.7% | 62 (0.1) | 0 |
| 100 | new parameters (376 / 412) | 0.259 / 0.271 | 186.0 / 213.4 | 0.264 / 0.276 | 186.6 / 213.6 | −1.9% | −0.3% | 2.8k (3.3) | 0 |
| 100 | cold, local disk | 0.307 / 0.320 | 51.4 / 59.2 | 0.312 / 0.324 | 50.7 / 58.1 | −1.7% | +1.3% | **0** | 69 |
| 100 | cold, first read from S3 | 0.407 / 0.414 | 63.1 / 70.9 | 0.383 / 0.391 | 59.1 / 66.7 | +6.3% | +6.7% | 22.0k (24.8) | 621 (0.06) |
| 100 | warm, all reuse off | 0.253 / 0.267 | 45.1 / 52.8 | 0.260 / 0.274 | 44.7 / 52.1 | −2.6% | +1.0% | 0 | 0 |

Cost per warm suite (94, $3.92/h): SF1000 $0.446 (published $0.419), SF100 $0.0481 ($0.0478). "Published" = the 4-worker rung of the 2026-11-29 candidate record (`cand_*` columns).

**Reading it.** The typical query got 2–3% faster warm at both sizes. The short statements gained, as #370 and #127 predicted: SF1000 q21 0.26 → 0.11 s, q91 0.28 → 0.14, q15 0.66 → 0.46, q26 0.82 → 0.58, q40 0.34 → 0.28, q84 0.37 → 0.31; SF100 q03 0.145 → 0.079. The SF1000 suite is 6% longer because about a dozen long statements ran 10–15% slower in every protocol on this cluster. The alternating repeats below show that is the machines, not the build: on the same nodes main and the published build run those statements equally fast, and the published build itself was 3–10% slower on them than in its own 2026-11-29 ladder. The catalog-revalidate A/B on 2026-11-30 saw the same spread for the published code (SF1000 suite 389.5–398.3 s on two clusters against 384.8 published).

## Regressions: alternating repeats on the same nodes

Rule: a statement more than 10% and 0.25 s slower in warm than published `cand_warm`. Flagged at SF1000: q11 11.62 → 12.84, q13 2.84 → 3.12, q22 2.36 → 2.93, q23a 34.32 → 38.16, q23b 29.46 → 33.52, q24b 3.78 → 4.29, q28 6.76 → 7.48, q47 10.60 → 11.86, q50 2.32 → 2.58, q59 5.12 → 5.89, q79 2.66 → 2.93 (q14b and q74 were flagged in the first warm pass). At SF100: q04 2.49 → 2.76.

Repeat protocol: sessions in the order main, pub, no119, no103, main, pub, no119, no103 (SF1000; 2 rounds) or main, pub, main, pub (SF100); each switch restarts all 5 nodes; each session runs the listed statements 4 passes, pass 0 dropped; statistic median of the 6 remaining runs; control q42. q13 and q50 (≤0.3 s over the threshold) were not repeated.

| SF | q | main | pub | no119 | no103 | main/pub | no119/main | no103/main |
|---|---|--:|--:|--:|--:|--:|--:|--:|
| 1000 | q11 | 12.627 | 12.613 | 12.721 | 12.411 | 1.00 | 1.01 | 0.98 |
| 1000 | q14b | 26.641 | 26.866 | 27.105 | 26.544 | 0.99 | 1.02 | 1.00 |
| 1000 | q22 | 2.862 | 3.049 | 2.913 | 2.853 | 0.94 | 1.02 | 1.00 |
| 1000 | q23a | 36.042 | 37.085 | 36.544 | 35.805 | 0.97 | 1.01 | 0.99 |
| 1000 | q24b | 5.168 | 5.916 | 5.420 | 5.488 | 0.87 | 1.05 | 1.06 |
| 1000 | q28 | 6.910 | 6.889 | 6.869 | 6.732 | 1.00 | 0.99 | 0.97 |
| 1000 | q47 | 11.509 | 11.590 | 11.727 | 11.362 | 0.99 | 1.02 | 0.99 |
| 1000 | q59 | 5.757 | 5.831 | 5.861 | 5.764 | 0.99 | 1.02 | 1.00 |
| 1000 | q74 | 8.363 | 8.546 | 8.465 | 8.355 | 0.98 | 1.01 | 1.00 |
| 1000 | q79 | 2.704 | 2.827 | 2.718 | 2.727 | 0.96 | 1.01 | 1.01 |
| 1000 | q42 (control) | 1.769 | 1.780 | 1.722 | 1.752 | 0.99 | 0.97 | 0.99 |
| 100 | q04 | 2.592 | 2.596 | | | 1.00 | | |
| 100 | q11 | 1.467 | 1.445 | | | 1.02 | | |
| 100 | q23a | 3.497 | 3.512 | | | 1.00 | | |
| 100 | q42 (control) | 0.115 | 0.124 | | | 0.93 | | |

**Verdict: no real slowdown.** Every flagged statement is within ±2% of the published binary on the same nodes, or faster (q24b 0.87, q22 0.94); q24b is bimodal from session to session (main 4.86 / 5.48, pub 5.88 / 5.95). Removing #119 or #103 changes nothing outside ±2% (q24b ±6%, the same bimodality). So neither of Victor's changes has a measurable cost on these statements, and no measurable gain either. The flags in the single-pass cold and new-parameter runs are the same long statements (q09, q22, q23a/b, q24a/b, q28, q47, q59, q93…) and were not repeated separately. SF100 S3-cold q13 (0.77 → 1.83 s) and q09 (1.15 → 1.60 s) are single-pass S3-read outliers; their warm and NVMe-cold times are unchanged.

## Correctness

- **Errors and timeouts:** none in any pass or repeat.
- **Oracle** (DuckDB 2.0.1, NULLS LAST or NULLS FIRST, exact or within 1e-4; oracle_check.py), first answer of every statement in every protocol:
  - SF100: 101/103 qual in all four qual protocols, 406/412 fuzz. q49 and q54 differ (known semantics cases).
  - SF1000: 99/103 qual in every protocol, 197/206 fuzz. q49, q54; q65 (ties under LIMIT) and seed 23 q18 (ties).
  - **q23b at SF1000 is still wrong** on every protocol and seed (#364): rows returned qual 100 (wrong set), seed 11 9, seed 23 10 (correct: 100, 100, 97). The same counts as the published 4-worker rung. Its warm time (33.5 s) is in the geomeans.
- **Against the published build's answers** (row digests, every protocol): SF100 515/515 identical; SF1000 306/309 identical, the exceptions being q65 on qual, 11 and 23, whose digest also varies between passes of the same build (LIMIT ties). Repeat answers identical between all four builds.
- **Nothing new is wrong.** The mismatch set equals the published one.

## Caveats

- Different Spot hosts and day from the published rung. On these hosts, long SF1000 statements ran 3–10% slower for both builds, so the suite comparison with the published ladder is biased against main by about that much; the typical query is dominated by short statements and is less affected.
- Cold and new-parameter numbers are single passes; warm is the median of 3 (SF100) or 2 (SF1000). The SF100 S3-cold figure (0.407) is within the spread seen for the published build (0.383 on 2026-11-29, 0.401–0.405 on 2026-11-28, 0.455 on 2026-11-26).
- The SF100 run is 46–55 s per pass, under the old 60 s revalidation limit, so #370 does not change SF100; at SF1000 a pass is ~470 s and #370 applies (see 2026-11-30-tpcds-catalog-revalidate-ab.md).
- `drive.sh` was edited while its first invocation ran; bash failed on the edit after both rungs had finished and been pulled. No measurement was affected.

## Spend (list price)

| Item | Hours | Cost |
|---|--:|--:|
| Workers 4 × m8gd.4xlarge ($0.92256/h), 19:35–22:19 | 4 × 2.73 | $10.1 |
| Coordinator m8gd.xlarge ($0.23064/h) | 2.73 | $0.63 |
| Client m8gd.xlarge | 2.73 | $0.63 |
| Dev box m8gd.8xlarge ($1.84512/h): 19:31–19:38 build, 19:57–20:06 variants | 0.27 | $0.50 |
| S3 requests (~0.3M GETs) | | $0.1 |
| **Total** | | **about $11.9** of the $20 cap |

Teardown: cluster and client terminated at 22:19 UTC and confirmed with `aws ec2 describe-instances` (all six `terminated`); client security group and the `lakeserve/mainref` secret deleted; dev box i-00cb7ff9a2b3d9ad4 `stopped` (since 20:06 UTC). Nothing else was touched.

## Files

- [results/reports/2026-11-30-tpcds-main-refresh-perq.csv](../results/reports/2026-11-30-tpcds-main-refresh-perq.csv): same columns as the candidate perq CSV, workers=4, `sf` written as 100 / 1000. The `cand_*` columns hold **this run (main)**; `pubfix1_*`, `cffix1_*`, `cfmain_*` are copied from the candidate CSV for reference. The published-build comparison values are the candidate CSV's `cand_*` columns at workers=4.
- [results/statements/2026-11-30-tpcds-main-refresh.csv](../results/statements/2026-11-30-tpcds-main-refresh.csv) (raw records: `2026-11-30-tpcds-main-refresh.jsonl.gz` in the raw-data release, [raw/MANIFEST.csv](../raw/MANIFEST.csv)): every timed statement (ladder and repeats, field `run`).
- Kit, logs, counters and kept answers: Research `~/.capy/work/embb113/main-refresh/` (kit/drive.sh, rung.sh, analyze.py, repan.py, mkraw.py, oracle_check.py; kit/pulled/latest.tgz).
