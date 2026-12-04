# Baselines

Releases measured before the nightly runs began, kept raw so the history can be checked and published again:

```sh
python3 nightly/orchestrate.py import --tag v0.1.10 --date 2026-12-02T22:18:44Z \
  --results 'nightly/baselines/v0.1.10/*.jsonl' --measured 2026-12-03T02:50:00Z \
  --subject 'Release 0.1.10, measured on 2026-12-03 for the published comparison'
```

| Release | Measured | What |
|---|---|---|
| `v0.1.10` | 2026-12-03, 01:10 to 02:50 UTC | the raw runs (`harness/tpcds_bench.py` JSON lines) of `scripts/run.sh` for every suite and scale, on one m8gd.16xlarge (`ls-single`) and on the 4-worker cluster (`ls-4w`), with the release's download (SHA-256 checked) on every node: the nightly's hardware, tables and protocol |
| `v0.2.0` | 2026-12-04, 08:33 to 09:38 UTC | measured by the nightly's own steps (`orchestrate.py prepare`, `phase`, `publish`) with `ref` v0.2.0 and the weekly plan, before the workflow could run from `main`: runs `20261204-4c5991ec7-weekly-v020` (one node) and `20261204-4c5991ec7-weekly-v020-4w` (the cluster, on the same build; its first attempt found the vCPU limit full), whose raw results are in the published `runs/` files |

0.1.10 has no commit in the public history of contrastdata/lakeserve, which begins after it; the index places it at its
release date. Later releases are measured by the Nightly workflow itself (`ref`: the release's tag).
