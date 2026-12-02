import os, sys
p = os.environ["INDEX_README"]; t = open(p).read(); m = "|---|---|---|---|---|---|\n"
line = open(os.environ["INDEX_LINE"]).read().strip()
assert m in t and "2026-11-29-tpcds-duckdb-full.md" not in t
open(p, "w").write(t.replace(m, m + line + "\n", 1)); print("inserted")
