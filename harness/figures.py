"""figures.py: recomputes README.md's headline TPC-DS figures from the per-statement CSVs in results/.

  python3 harness/figures.py

Definitions (README "How to read the numbers"):
  typical query  geometric mean of the per-statement times over the 94 statements every engine answers
  whole suite    sum of the per-statement times over the same 94
  cost per run   whole suite x the hourly price
  new parameters geometric mean over the 94 of each statement's geometric mean over the fuzz seeds
Per-statement times: warm = median of the warm passes, cold = the single cold pass (as the perq CSVs give them).
Each x compares an engine with Lakeserve: 4 workers against ClickHouse and DuckDB, 16 workers against Databricks.
"""
import collections
import csv
import math
import pathlib
import statistics

R = pathlib.Path(__file__).resolve().parent.parent / "results"
FAILS = {"q14a", "q33", "q47", "q56", "q57", "q58", "q60", "q71", "q75"}  # the 9 ClickHouse cannot run
MEASURES = ["warm", "fuzz", "coldlocal", "colds3"]


def read(name):
    with open(R / name, newline="") as f:
        return list(csv.DictReader(f))


def col(rows, column, **match):
    """{statement: float} for the rows matching every key=value, skipping empty and failed cells."""
    out = {}
    for r in rows:
        if all(r[k] == v for k, v in match.items()) and r[column] not in ("", "ERR"):
            out[r["q"]] = float(r[column])
    return out


def fuzz(rows, qkey, skey, **match):
    """Per statement, the geometric mean over seeds of one fuzz pass each."""
    per = collections.defaultdict(list)
    for r in rows:
        if all(r[k] == v for k, v in match.items()) and not r.get("error"):
            per[r[qkey]].append(float(r[skey]))
    return {q: geo(v) for q, v in per.items()}


def geo(xs):
    xs = list(xs)
    return math.exp(sum(math.log(max(x, 0.01)) for x in xs) / len(xs))


def engines():
    """name -> (price $/h, {sf: {measure: {statement: seconds}}})"""
    e = collections.defaultdict(lambda: [0.0, collections.defaultdict(dict)])

    def put(name, price, sf, **measures):
        e[name][0] = price
        e[name][1][sf].update(measures)

    main = read("reports/2026-11-30-tpcds-main-refresh-perq.csv")
    main_st = read("statements/2026-11-30-tpcds-main-refresh.csv")
    cand = read("reports/2026-11-29-tpcds-candidate-ladder-perq.csv")
    cand_st = read("statements/2026-11-29-tpcds-candidate-ladder.csv")
    ch = read("reports/2026-11-29-tpcds-clickhouse-rerun-perq.csv")
    duck = read("reports/2026-11-29-tpcds-duckdb-full-perq.csv")
    dbx = read("reports/2026-11-29-tpcds-databricks-rerun.csv")
    for r in cand:
        r["sf"] = r["sf"].lstrip("sf")  # this CSV writes the scale factor as f100 / f1000
    for sf in (1000, 100):
        s = str(sf)
        put("Lakeserve, 4 workers", 3.92, sf, warm=col(main, "cand_warm", sf=s), coldlocal=col(main, "cand_nvmecold", sf=s),
            colds3=col(main, "cand_s3cold", sf=s), fuzz=fuzz(main_st, "query", "seconds", run=f"lakeserve-sf{s}-main-w4-fuzz"))
        for n, price in ((8, 7.61), (16, 15.00)):
            put(f"Lakeserve, {n} workers (2026-11-29)", price, sf, warm=col(cand, "cand_warm", sf=s, workers=str(n)),
                coldlocal=col(cand, "cand_nvmecold", sf=s, workers=str(n)), colds3=col(cand, "cand_s3cold", sf=s, workers=str(n)),
                fuzz=fuzz(cand_st, "query", "seconds", run=f"lakeserve-sf{s}-cand-w{n}-fuzz"))
        put("ClickHouse on its own storage", 3.69, sf, warm=col(ch, "mt_warm", sf=s), fuzz=col(ch, "mt_fuzz", sf=s),
            coldlocal=col(ch, "mt_cold", sf=s))
        put("ClickHouse on the same Iceberg data in S3", 3.69, sf, warm=col(ch, "ice_warm", sf=s), fuzz=col(ch, "ice_fuzz", sf=s),
            coldlocal=col(ch, "ice_coldlocal", sf=s), colds3=col(ch, "ice_cold", sf=s))
        for size, price in (("Medium", 16.80), ("Large", 28.00), ("X-Large", 56.00)):
            z = {"Medium": "M", "Large": "L", "X-Large": "XL"}[size]
            put(f"Databricks {size}", price, sf, warm=col(dbx, "server_s", sf=s, size=z, phase="warm"),
                colds3=col(dbx, "server_s", sf=s, size=z, phase="cold"), fuzz=fuzz(dbx, "q", "server_s", sf=s, size=z, phase="fuzz"))
        for name, cfg, price, cold in (("DuckDB on its own storage", "native", 3.69, "coldlocal"),
                                       ("DuckDB on the same Iceberg data in S3", "iceberg-st60", 3.69, "colds3"),
                                       ("DuckDB on Iceberg, cache spilled to NVMe", "iceberg-st60-spill", 3.69, "colds3"),
                                       ("DuckDB on its own storage, m8gd.48xlarge", "native-48xl", 11.07, "coldlocal"),
                                       ("DuckDB on the same Iceberg data, m8gd.48xlarge", "iceberg-st60-48xl", 11.07, "colds3")):
            if any(r["sf"] == s and r["config"] == cfg for r in duck):
                put(name, price, sf, warm=col(duck, "warm", sf=s, config=cfg), fuzz=col(duck, "fuzz", sf=s, config=cfg),
                    **{cold: col(duck, "cold", sf=s, config=cfg)})
    return e


def summary(price, m):
    """typical per measure, warm suite and cost, over the 94 statements."""
    out = {}
    for k in MEASURES:
        v = m.get(k)
        if v:
            q94 = [q for q in v if q not in FAILS]
            assert len(q94) == 94, (k, len(q94))
            out[k] = geo(v[q] for q in q94)
            if k == "warm":
                out["suite"] = sum(v[q] for q in q94)
                out["cost"] = out["suite"] * price / 3600
    return out


def secs(x):
    """README units: 3 decimals below 1 s, 3 significant figures up to 1,000 s, whole seconds above."""
    if x >= 1000:
        return f"{x:,.0f} s"
    return f"{x:.3f} s" if x < 1 else f"{x:.{2 - math.floor(math.log10(x))}f} s"


def usd(x):
    """Cents above $0.10, two significant figures below."""
    return f"${x:.2f}" if x >= 0.1 else f"${x:.{1 - math.floor(math.log10(x))}f}"


def times(r):
    """Ratios: 2 decimals below 2, 1 decimal below 10, none above."""
    return f"{r:.2f}" if r < 2 else f"{r:.1f}" if r < 10 else f"{r:.0f}"


def vs(x, ref, loses="slower"):
    """How Lakeserve (ref) compares with x: '(1.37×)' when Lakeserve is faster or cheaper, '(2.6× slower)' otherwise."""
    r = x / ref
    if round(r, 2) == 1:
        return "(level)"
    return f"({times(r)}×)" if r > 1 else f"({times(1 / r)}× {loses})"


def table(title, sf, names, ref, e, cols):
    print(f"\n### {title}\n")
    labels = {"warm": "Typical query", "suite": "Whole suite", "fuzz": "New parameters each run",
              "coldlocal": "Cold, data on local disk", "colds3": "Cold, first read from S3", "cost": "Cost per suite"}
    print("| Engine | $/h | " + " | ".join(labels[c] for c in cols) + " |")
    print("|---|--:|" + "--:|" * len(cols))
    base = summary(e[ref][0], e[ref][1][sf])
    for n in names:
        s = summary(e[n][0], e[n][1][sf])
        cells = []
        for c in cols:
            if c not in s:
                cells.append("–")
                continue
            text = usd(s[c]) if c == "cost" else secs(s[c])
            if not n.startswith("Lakeserve") and c in base:
                text += " " + vs(s[c], base[c], "more" if c == "cost" else "slower")
            cells.append(text)
        print(f"| {n} | {e[n][0]:.2f} | " + " | ".join(cells) + " |")


def scoreboard(e):
    print("## Scoreboard (1 TB, then 100 GB)\n")
    print("| Platform | Lakeserve | Typical query | Whole suite | Cost per run |")
    print("|---|---|--:|--:|--:|")
    rows = (("ClickHouse on the same Iceberg data in S3", "Lakeserve, 4 workers", "ClickHouse"),
            ("ClickHouse on its own storage", "Lakeserve, 4 workers", "ClickHouse"),
            ("Databricks Medium", "Lakeserve, 16 workers (2026-11-29)", "Databricks"),
            ("DuckDB on the same Iceberg data in S3", "Lakeserve, 4 workers", "DuckDB"),
            ("DuckDB on its own storage", "Lakeserve, 4 workers", "DuckDB"))
    for other, ls, short in rows:
        cells = []
        for k in ("warm", "suite", "cost"):
            parts = []
            for sf in (1000, 100):
                r = summary(e[other][0], e[other][1][sf])[k] / summary(e[ls][0], e[ls][1][sf])[k]
                word = "cheaper" if k == "cost" else "faster"
                parts.append(f"Lakeserve {times(r)}× {word}" if r >= 1 else f"{short} {times(1 / r)}× {word}")
            cells.append(f"{parts[0]} / {parts[1]}")
        print(f"| {other} | {ls} | " + " | ".join(cells) + " |")


def without_slowest(e):
    print("\n### ClickHouse whole suite without its N slowest statements (× Lakeserve 4 workers, warm)\n")
    print("| Whole suite | All 94 | Without its 3 slowest | Without its 5 slowest | Without its 10 slowest |")
    print("|---|--:|--:|--:|--:|")
    for sf, label in ((1000, "1 TB"), (100, "100 GB")):
        ls = e["Lakeserve, 4 workers"][1][sf]["warm"]
        for name, short in (("ClickHouse on its own storage", "its own storage"), ("ClickHouse on the same Iceberg data in S3", "the same Iceberg data")):
            chw = e[name][1][sf]["warm"]
            order = sorted((q for q in chw if q not in FAILS), key=chw.get, reverse=True)
            cells = [times(sum(chw[q] for q in order[n:]) / sum(ls[q] for q in order[n:])) + "×" for n in (0, 3, 5, 10)]
            print(f"| {label}, ClickHouse on {short} | " + " | ".join(cells) + " |")


def main():
    e = engines()
    scoreboard(e)
    all_cols = ["warm", "suite", "fuzz", "coldlocal", "colds3", "cost"]
    for sf, size in ((1000, "1 TB"), (100, "100 GB")):
        table(f"ClickHouse: TPC-DS {size}", sf, ["Lakeserve, 4 workers", "ClickHouse on its own storage",
              "ClickHouse on the same Iceberg data in S3"], "Lakeserve, 4 workers", e, all_cols)
    for sf, size in ((1000, "1 TB"), (100, "100 GB")):
        table(f"Databricks: TPC-DS {size} (× against 16 workers)", sf,
              ["Lakeserve, 4 workers", "Lakeserve, 8 workers (2026-11-29)", "Lakeserve, 16 workers (2026-11-29)",
               "Databricks Medium", "Databricks Large", "Databricks X-Large"],
              "Lakeserve, 16 workers (2026-11-29)", e, ["warm", "suite", "fuzz", "colds3", "cost"])
    duck = ["Lakeserve, 4 workers", "DuckDB on its own storage", "DuckDB on the same Iceberg data in S3"]
    table("DuckDB: TPC-DS 1 TB", 1000, duck + ["DuckDB on Iceberg, cache spilled to NVMe"], "Lakeserve, 4 workers", e, all_cols)
    table("DuckDB: TPC-DS 100 GB", 100, duck, "Lakeserve, 4 workers", e, all_cols)
    table("DuckDB on a bigger machine, TPC-DS 1 TB", 1000, ["Lakeserve, 16 workers (2026-11-29)",
          "DuckDB on its own storage, m8gd.48xlarge", "DuckDB on the same Iceberg data, m8gd.48xlarge"],
          "Lakeserve, 16 workers (2026-11-29)", e, all_cols)
    without_slowest(e)


if __name__ == "__main__":
    main()
