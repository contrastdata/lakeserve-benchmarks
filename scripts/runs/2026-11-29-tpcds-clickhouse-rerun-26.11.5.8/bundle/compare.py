"""compare.py RESULTS_ROOT REF ENGINE SF: per statement, does ENGINE's kept answer equal REF's? Prints mismatches."""
import pathlib, sys
root, ref, eng, sf = sys.argv[1:5]
R = pathlib.Path(root)
same = close = diff = missing = 0


def num(x):
    try:
        return float(x)
    except ValueError:
        return None


def near(a, b, tol=1e-4):
    if len(a) != len(b):
        return False
    for x, y in zip(a, b):
        fx, fy = x.split("|"), y.split("|")
        if len(fx) != len(fy):
            return False
        for u, v in zip(fx, fy):
            if u == v:
                continue
            nu, nv = num(u), num(v)
            if nu is None or nv is None or abs(nu - nv) > tol * max(abs(nu), abs(nv)):
                return False
    return True

for f in sorted((R / ref / f"sf{sf}").glob("*/*.txt")):
    g = R / eng / f"sf{sf}" / f.parent.name / f.name
    if not g.exists():
        missing += 1
        continue
    a, b = f.read_text().splitlines(), g.read_text().splitlines()
    if a == b:
        same += 1
    elif near(a, b):
        close += 1
    else:
        diff += 1
        sa, sb = set(a), set(b)
        print(f"DIFF {f.parent.name}/{f.stem}: ref {len(a)} rows, {eng} {len(b)} rows, {len(sa - sb)} ref-only, {len(sb - sa)} {eng}-only")
        for x, y in list(zip(sorted(sa - sb), sorted(sb - sa)))[:2]:
            print("   ref:", x[:160]); print("   got:", y[:160])
print(f"{eng} vs {ref} sf{sf}: {same} identical, {close} within 1e-4, {diff} differ, {missing} missing")
