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

0.1.10 has no commit in the public history of contrastdata/lakeserve, which begins after it; the index places it at its
release date. Later releases are measured by the Nightly workflow itself (`ref`: the release's tag).
