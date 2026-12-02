import os, sys
p = os.environ["INDEX_README"]
line = open(sys.argv[1]).read().rstrip("\n")
L = open(p).read().split("\n")
if any("clickhouse-rerun-26.11.5.8" in l for l in L):
    sys.exit("already present")
i = next(k for k, l in enumerate(L) if l.startswith("|---|"))
L.insert(i + 1, line)
open(p, "w").write("\n".join(L))
