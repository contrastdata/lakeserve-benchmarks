"""normalize.py RAW.jsonl OUT.csv: writes the results file of a raw run (harness/results.py describes it).

  python harness/normalize.py runs/tpch-sf100-ls-single.jsonl results/statements/2026-12-02-tpch-sf100-ls-single.csv
"""
import sys

import results


def main():
    raw, out = sys.argv[1:3]
    results.write_statements([r for r in results.read_jsonl(raw) if "q" in r], out)


if __name__ == "__main__":
    main()
