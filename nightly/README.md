# The nightly run

Every night the `Nightly` workflow (`.github/workflows/nightly.yml`) builds Lakeserve's `main`, measures it on the
hardware of the published results, and publishes the results that the site's **Lakeserve over time** section charts
(contrastdb.com/bench, `#nightly`): every suite by commit, with the releases marked. Only Lakeserve runs; the other
engines' results are the published ones, rerun by hand when their versions change.

The comparison on the site's front page (`/bench`) shows Lakeserve from these runs too, as bench.vortex.dev shows its
latest commit: for each suite, scale and topology, the newest run (by commit) of `main` or of a release that has the
whole cell, every statement timed cold and warm or failed. SF 1, 10 and 100 and ClickBench therefore show the latest
nightly run and SF 1000 the latest weekly one, with its commit and date beside the comparison. A cell a job left part
way (it still uploads what it ran) falls back to the run before; a run of another branch, measured by hand, is charted
on Over time but never shown there.

On Over time, one statement's chart (`?q=q64`) also draws the other engines' published times for that statement, on
the same hardware class, scale and protocol, as dashed level lines: they aren't measured nightly, so each is one value.
An engine over 3 times Lakeserve's slowest run there is named in the legend rather than drawn, so Lakeserve's line keeps
its scale.

## What runs

| Plan | When | Jobs (each on one node and on a cluster) |
|---|---|---|
| `daily` | every night at 09:17 UTC | ClickBench; TPC-H and TPC-DS at SF 1, 10 and 100 |
| `weekly` | the scheduled run on Mondays (UTC) | the same, and TPC-H and TPC-DS at SF 1000 |
| `smoke` | by hand | TPC-H SF 1 on smaller hosts, published apart, under `bench/nightly-smoke/` |

Each job is `scripts/run.sh`, the protocol of the published results with more cold passes: every server restarted
with its caches and the OS page cache emptied, one cold pass, and that 4 times (`cold_passes` in `config.json`), then 3
warm passes (2 at SF 1000) in the same processes; the median warm time per statement; a statement over 300 s counts as
timed out, and isn't run again. The tables are the Iceberg tables of the published results
(`scripts/data/rewrite_suites.py`), in S3 through the Glue catalog.

Cold is read from S3, which serves an object it hasn't served for a day more slowly, by an amount that varies from
night to night: the first cold pass of the same build moves by a few tenths of a second per statement from one night
to the next. So a run keeps every cold pass and its cold time over time (**Cold** on the site) is the median of the
passes after the first, which all read objects S3 served minutes before; the first pass alone (**Cold, first run**)
is the published protocol, which the comparison with the other engines shows. Runs before 2026-12-05 have one cold
pass, and only the first.

After the warm passes, each job runs every statement once more with every server restarted, its caches and the OS
page cache emptied, before each one (`cold_each` in `config.json`, `COLD_EACH` in `run.sh`), as ClickBench's cold runs
are: no statement finds what the one before it read. The site shows it as **Cold, each statement**. A restart takes a
few seconds (`restart()` in `run.sh`). The passes before it are unchanged, as it runs last.

The two topologies run one after the other, so they never read the same tables from S3 at the same time, each on
hosts started for the run (on demand, `us-west-2`, beside the data) and terminated after it:

| Topology | Servers | Client |
|---|---|---|
| `single` | 1 × m8gd.16xlarge, standalone (`lakeserve start`) | 1 × m8gd.xlarge |
| `multi` | 1 × m8gd.xlarge coordinator, 4 × m8gd.4xlarge workers | 1 × m8gd.xlarge |

The single-node server first builds Lakeserve at the night's commit, as the release workflow builds it
(`cargo build --profile fast-release -p lakeserve`, Rust from `config.json`), and keeps the build under the run's
`bin/` for the cluster. The build's files and memory are cleared before the run starts.

## Order

`orchestrate.py` runs on the workflow's runner; `host.sh` on every host (its user data starts it).

1. `prepare`: what to measure (the commit `main` is at, or the `ref` input) and how (the plan), a password and mesh
   secret for the run's servers, and an SSH key for its client, under `s3://DATA/nightly/runs/RUN/input`.
2. `phase single`, then `phase multi`: starts the hosts, writes their addresses to `TOPOLOGY/hosts.json`, waits for
   the client's `DONE` (or any host's `FAILED-<role>-<host>`), fetches `TOPOLOGY/output`, and terminates the hosts.
   The client uploads each job's raw results (`SUITE-sfSF-TARGET.jsonl`) and log as the job finishes, so a phase that
   fails part way publishes what it finished.
3. `publish`: under `bench/nightly/` of the public bucket, which `https://lakeserve.contrastdb.com/bench/nightly/`
   serves:
   - `runs/RUN.json`: the run's every statement (cold time, every cold pass and the median of those after the first,
     warm times and their median, errors, answer digests);
   - `history/TOPOLOGY/SUITE/SF.json`: every run's statements of one cell (cold, warm median, fastest and slowest
     warm run, then the median of the cold passes after the first and the fastest and slowest of them), which the
     site charts one statement over time from;
   - `index.json`: every run's totals per cell, its commit, and the releases of Lakeserve with their commits.
4. `terminate`: whatever happened, every host of the run, and the run's password, mesh secret and SSH key.

Every host shuts itself down when its part ends and at the latest after `watchdog_minutes`.

The hosts' logs and raw results stay in the run's prefix of the data bucket, which is private: they name private
addresses, and this repository's workflow logs are public. The published files hold no addresses, host names or
account numbers (`orchestrate.py` scrubs error messages).

## Running it by hand

Actions → Nightly → Run workflow: `ref` measures another commit, tag or branch of Lakeserve (a release, to place it
on the chart), `plan` chooses the jobs, and `publish` off keeps the results out of the site.

To see a run on the page before (or instead of) publishing it, `orchestrate.py publish --run RUN --to DIR` writes its
files under `DIR`, merged with what the site has published, read over HTTPS. Serve the site with `DIR` beside it and
open `nightly.html?nightly=DIR/`. `smoke` tries a change
to the run itself on small hosts in about 40 minutes.

## AWS

The templates in `aws/` are the policies in place; fill them in with `envsubst`. The repository's OIDC tokens use
GitHub's immutable subject (`gh api repos/OWNER/REPO/actions/oidc/customization/sub` shows its prefix), so
`SUBJECT_REPOSITORY` is `contrastdata@<owner id>/lakeserve-benchmarks@<repository id>` beside `REPOSITORY`:

| Template | For |
|---|---|
| `role-trust.json`, `role-policy.json` | `lakeserve-bench-nightly-github`, the role the workflow assumes (GitHub OIDC, this repository's `main` only, so a pushed branch cannot): starts and terminates instances tagged `Application=lakeserve-bench-nightly` of the three types, passes the host role, reads and writes `nightly/` in the data bucket (deleting only a run's secrets) and `bench/nightly*/` in the public bucket |
| `host-trust.json`, `host-policy.json` | `lakeserve-bench-nightly-host` (and its instance profile): reads the tables and the Glue catalog, writes `nightly/runs/` |
| `cloudfront-cors.md` | the `/bench/*` behaviour of the `lakeserve.contrastdb.com` distribution |

The security group `lakeserve-bench-nightly` allows traffic only between its own members (SSH from the client,
Spark Connect, the cluster's mesh). The repository's secrets `NIGHTLY_ROLE` (the role's ARN) and `NIGHTLY_AWS` name
the rest:

```json
{"data_bucket": "...", "public_bucket": "...", "public_region": "us-east-1", "security_group": "sg-...",
 "subnet": "subnet-...", "instance_profile": "lakeserve-bench-nightly-host"}
```

A run needs up to 72 vCPUs of on-demand capacity at a time (the single-node phase: 64 + 4; the cluster: 4 + 64 + 4).
