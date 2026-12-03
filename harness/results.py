"""Reads raw runs and writes the normalized results under results/statements/.

results/statements/2026-12-02-<suite>-sf<SF>-<target>.csv holds one row per timed execution of a statement:

  engine, version, config   the engine, its release, and the target (machines, size)
  run                       which repeat of the protocol, where a run had several
  sf                        the scale factor
  phase                     cold or warm
  seed                      the parameter set: qual (the specification's qualification parameters)
  query, pass               the statement (q01 ... q99, with a/b for two-statement templates) and pass
  seconds, rows, digest     wall time seen by the client (Databricks: its server time), result rows, and a hash of the
                            sorted result
  error                     the error, if the statement failed or timed out
  cpu_s, rx_mb              server CPU seconds and bytes received, where recorded

A raw run is what harness/tpcds_bench.py writes: JSON lines, one per timed statement. normalize.py turns one into a
results file.
"""

import csv
import gzip
import json
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
RESULTS = ROOT / "results"

STATEMENT_COLUMNS = [
    "engine", "version", "config", "run", "sf", "phase", "seed", "query", "pass",
    "seconds", "rows", "digest", "error", "cpu_s", "rx_mb",
]
def open_text(path):
    path = str(path)
    return gzip.open(path, "rt") if path.endswith(".gz") else open(path)


def read_jsonl(path):
    with open_text(path) as f:
        return [json.loads(line) for line in f if line.strip()]


def statement(name):
    """The path of results/statements/NAME.csv."""
    return RESULTS / "statements" / f"{name}.csv"


def _cell(value):
    return "" if value is None else str(value)


def statement_row(record):
    """A raw statement record as a results row."""
    return {
        "engine": record.get("engine", ""),
        "version": _cell(record.get("version")),
        "config": _cell(record.get("config")),
        "run": _cell(record.get("run")),
        "sf": _cell(record.get("sf")),
        "phase": record.get("phase", ""),
        "seed": _cell(record.get("seed")),
        "query": record["q"],
        "pass": _cell(record.get("pass")),
        "seconds": _cell(record.get("s")),
        "rows": _cell(record.get("rows")),
        "digest": _cell(record.get("digest")),
        "error": _cell(record.get("error")),
        "cpu_s": _cell(record.get("cpu")),
        "rx_mb": _cell(record.get("rx_mb")),
    }


def _number(text, kind):
    return kind(text) if text != "" else None


def load(path):
    """The statement records of a results CSV or a raw JSON-lines run.

    Records carry the raw runners' keys (engine, version, config, run, sf, phase, seed, q, pass,
    s, rows, digest, error, cpu, rx_mb), so analysis code reads either the same way. A key whose
    value was not recorded is absent.
    """
    path = pathlib.Path(path)
    if not path.name.endswith(".csv"):
        return read_jsonl(path)
    out = []
    with open(path, newline="") as f:
        for row in csv.DictReader(f):
            record = {
                "engine": row["engine"],
                "version": row["version"],
                "config": row["config"],
                "run": row["run"] or None,
                "sf": _number(row["sf"], int),
                "phase": row["phase"],
                "seed": row["seed"],
                "q": row["query"],
                "pass": _number(row["pass"], int),
                "s": _number(row["seconds"], float),
                "rows": _number(row["rows"], int),
                "digest": row["digest"] or None,
                "error": row["error"] or None,
                "cpu": _number(row["cpu_s"], float),
                "rx_mb": _number(row["rx_mb"], float),
            }
            out.append({k: v for k, v in record.items() if v is not None})
    return out


def write_statements(records, path):
    path = pathlib.Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, STATEMENT_COLUMNS, lineterminator="\n")
        w.writeheader()
        for r in records:
            w.writerow(statement_row(r))


def reference_digests(paths):
    """(seed, query) -> the set of digests the given runs gave."""
    ref = {}
    for path in paths:
        for r in load(path):
            if r.get("digest"):
                ref.setdefault((r["seed"], r["q"]), set()).add(r["digest"])
    return ref
