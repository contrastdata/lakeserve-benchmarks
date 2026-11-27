"""Splits dsqgen streams into one file per TPC-DS statement and writes each engine's dialect.

Usage: python qsplit.py QGEN_DIR OUT_DIR
QGEN_DIR holds one directory per parameter seed (qual, 11, ...), each with dsqgen's netezza query_0.sql.
Writes OUT_DIR/<engine>/<seed>/<id>.sql, ids q01..q99 with a/b for the two-statement templates.
Only syntax changes between engines; parameters and logic are those dsqgen chose.
"""

import pathlib
import re
import sys

src, out = map(pathlib.Path, sys.argv[1:3])
MARK = re.compile(r"^-- start query \d+ in stream \d+ using template query(\d+)\.tpl", re.M)
DAYS = re.compile(r"(?<=\))(\s*)([+-])\s*(\d+)\s+days\b")
DATE = re.compile(r"'(\d{4})-(\d{1,2})-(\d{1,2})'")
QUOTED = re.compile(r'"([^"]+)"')


def lower_idents(s):
    """ClickHouse identifiers are case-sensitive and the templates spell a few columns in capitals."""
    parts = re.split(r"('(?:[^']|'')*'|\"[^\"]*\")", s)
    return "".join(p if p[:1] in ("'", '"') else p.lower() for p in parts)


def pad(m):
    return f"'{m[1]}-{int(m[2]):02d}-{int(m[3]):02d}'"


ENGINES = {
    "lakeserve": lambda s: QUOTED.sub(lambda m: "`" + m[1] + "`", DAYS.sub(lambda m: f"{m[1]}{m[2]} INTERVAL '{m[3]} days'", s)),
    "databricks": lambda s: QUOTED.sub(lambda m: "`" + m[1] + "`", DAYS.sub(lambda m: f"{m[1]}{m[2]} INTERVAL {m[3]} DAYS", s)),
    "clickhouse": lambda s: lower_idents(DAYS.sub(lambda m: f"{m[1]}{m[2]} INTERVAL {m[3]} DAY", s)),
    "duckdb": lambda s: DAYS.sub(lambda m: f"{m[1]}{m[2]} INTERVAL {m[3]} DAY", s),
}

for seed_dir in sorted(p for p in src.iterdir() if p.is_dir()):
    text = (seed_dir / "query_0.sql").read_text()
    starts = list(MARK.finditer(text))
    count = 0
    for i, m in enumerate(starts):
        body = text[m.end(): starts[i + 1].start() if i + 1 < len(starts) else len(text)]
        body = re.sub(r"^-- end query.*$", "", body, flags=re.M)
        stmts = [s.strip() for s in body.split(";") if s.strip()]
        n = int(m[1])
        for j, stmt in enumerate(stmts):
            qid = f"q{n:02d}" + ("ab"[j] if len(stmts) > 1 else "")
            stmt = re.sub(r"\)\s+at\s*,", ") at1,", DATE.sub(pad, stmt))
            for engine, tr in ENGINES.items():
                d = out / engine / seed_dir.name
                d.mkdir(parents=True, exist_ok=True)
                (d / f"{qid}.sql").write_text(tr(stmt) + "\n")
            count += 1
    print(seed_dir.name, count)
