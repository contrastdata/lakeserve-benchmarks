# Raw data

The raw files behind [results/](../results/README.md) are not in the repository. They are assets
of the GitHub release `raw-2026-11`, and [MANIFEST.csv](MANIFEST.csv) lists each one: its name,
size and SHA-256, the path it had in the repository before it moved (`was`), and the results file
it was normalized into, if any.

They hold, per run:

- every timed statement or many-users record as the runner wrote it, with its timestamp
  (`*.jsonl.gz`);
- the many-users runs' memory and admission samples from every node;
- abn.py's summaries of the TPC-DS SF10 runs (`2026-11-25-tpcds-sf10-*.json`);
- profiles and counters too large for the repository (flame graphs, `perf` reports, S3 and
  block-cache counters, ClickHouse counter snapshots and part listings);
- DuckDB 2.0.1's full reference answers (`duckdb_*.tar.zst`), one text file per statement, which
  [harness/compare.py](../harness/compare.py) checks other engines' kept answers against.

Server and client logs are not kept, and within each file nodes are named `node1` … `nodeN`
rather than by their addresses.

To fetch them, checked against the manifest:

```bash
scripts/fetch-raw.sh                          # everything, into raw/files/
scripts/fetch-raw.sh duckdb_sp-sf100.tar.zst  # one file
```

To add a run's raw file: gzip it, upload it to the release
(`gh release upload raw-2026-11 FILE`, or a new `raw-YYYY-MM` release with `TAG` set for
fetch-raw.sh), and add its row to MANIFEST.csv with `sha256sum` and `stat -c %s`.
