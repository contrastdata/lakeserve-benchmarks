"""Writes the results file of a raw run.

Usage:
  python normalize.py statements RAW.jsonl[.gz] OUT.csv
  python normalize.py concurrency RAW.jsonl[.gz] OUT.csv SF
SF is the run's scale factor. An answer that differs from the one the run gave most often for the
same statement counts as a mismatch.

Every timed run is normalized and its results file committed (see results/README.md); the raw
file goes to the raw-data release (raw/README.md).
"""

import sys

import results


def main():
    kind, raw, out = sys.argv[1:4]
    records = results.read_jsonl(raw)
    if kind == "statements":
        results.write_statements([r for r in records if "q" in r], out)
    elif kind == "concurrency":
        results.write_concurrency(results.concurrency_levels(records, int(sys.argv[4])), out)
    else:
        sys.exit(f"unknown kind {kind!r}: statements or concurrency")


if __name__ == "__main__":
    main()
