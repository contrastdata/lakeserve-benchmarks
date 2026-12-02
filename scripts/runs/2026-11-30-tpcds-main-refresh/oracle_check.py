"""oracle_check.py KEPT_ROOT SF: each kept Lakeserve answer against DuckDB 2.0.1 with NULLS LAST (nl) and NULLS FIRST
(sp); a statement matches when it equals either, exactly or within 1e-4 relative. Prints the statements that match neither."""
import pathlib, sys
sys.argv = sys.argv[:1] + ["x", "x", "x", "x"] if False else sys.argv
root, sf = pathlib.Path(sys.argv[1]), sys.argv[2]
import os
O = pathlib.Path(os.environ.get("ORACLE", "/opt/bench/oracle"))
def num(x):
    try: return float(x)
    except ValueError: return None
def near(a, b, tol=1e-4):
    if len(a) != len(b): return False
    for x, y in zip(a, b):
        fx, fy = x.split("|"), y.split("|")
        if len(fx) != len(fy): return False
        for u, v in zip(fx, fy):
            if u == v: continue
            nu, nv = num(u), num(v)
            if nu is None or nv is None or abs(nu - nv) > tol * max(abs(nu), abs(nv)): return False
    return True
ok, bad, noref = 0, [], 0
for g in sorted((root / "lakeserve" / f"sf{sf}").glob("*/*.txt")):
    b = g.read_text().splitlines()
    refs = [O / k / f"sf{sf}" / g.parent.name / g.name for k in ("nl", "sp")]
    refs = [r for r in refs if r.exists()]
    if not refs: noref += 1; continue
    if any(near(r.read_text().splitlines(), b) for r in refs): ok += 1
    else: bad.append(f"{g.parent.name}/{g.stem}")
print(f"{root.name} sf{sf}: {ok} match the oracle, {len(bad)} differ {bad}, {noref} without an oracle answer")
