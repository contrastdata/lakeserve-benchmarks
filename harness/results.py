"""Reads raw runs and reads and writes the normalized results under results/.

results/statements/NAME.csv holds one row per timed execution of a statement:

  engine, version, config   the engine, its build or release, and how it was set up (workers, size)
  run                       which repeat or variant of the protocol, where a run had several
  sf                        the scale factor
  phase                     cold, warm, fuzz (new parameters each pass), oracle, ...
  seed                      the parameter set: qual, a dsqgen seed, or datafusion for its fixed texts
  query, pass               the statement (q01 ... q99, with a/b for two-statement templates) and pass
  seconds, rows, digest     wall time seen by the client, result rows, and a hash of the sorted result
  error                     the error, if the statement failed (seconds is then the time to fail)
  cpu_s, rx_mb              server CPU seconds and bytes read from object storage, where recorded

results/concurrency/NAME.csv holds one row per level of a many-users run at a scale factor: how many users ran at
once, what completed in the measured window, latency percentiles, errors, answers that differ from
the answer the same statement gave most often in the run (an answer under load that is not the
answer alone), and the peak memory and admission queue of the busiest node.

A raw run is what the runners write (tpcds_bench.py, conc.py, abn.py): JSON lines with a timestamp
per record. normalize.py turns one into a results file; load() reads either kind.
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
CONCURRENCY_COLUMNS = [
    "config", "sf", "users", "measured_s", "completed", "qph", "p50_s", "p95_s", "p99_s", "max_s",
    "errors", "mismatches", "mem_peak_gb", "queued_max", "waited",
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


def _percentile(values, p):
    values = sorted(values)
    return values[min(len(values) - 1, int(round(p / 100 * (len(values) - 1))))] if values else None


def level_windows(records):
    """Each level record of a many-users run with the query records it ran: those of its config
    and user count that started after it and before any later level of the same kind."""
    levels = sorted((r for r in records if r["kind"] == "level"), key=lambda r: r["start"])
    queries = {}
    for r in records:
        if r["kind"] != "query":
            continue
        same = [L for L in levels if L["level"] == r["level"] and L.get("config") == r.get("config") and L["start"] <= r["ts"]]
        if same:
            queries.setdefault(id(same[-1]), []).append(r)
    return [(L, queries.get(id(L), [])) for L in levels]


def concurrency_levels(records, sf=None):
    """Per level of a raw many-users run: the measured window's throughput, latency, errors,
    answers that differ from the statement's usual answer at that scale, and the busiest node's
    peak memory and admission queue.

    sf is the run's scale factor, or a function of a level's query records that tells it, for a
    run that went through several.
    """
    windows = [(L, qs, sf(qs) if callable(sf) else sf) for L, qs in level_windows(records)]
    counts = {}
    for L, qs, scale in windows:
        for r in qs:
            if "error" not in r and r.get("digest"):
                key = (L.get("config"), scale, r["seed"], r["q"])
                counts.setdefault(key, {}).setdefault(r["digest"], 0)
                counts[key][r["digest"]] += 1
    usual = {k: max(v, key=v.get) for k, v in counts.items()}
    out = []
    for level, queries, scale in windows:
        users, config = level["level"], level.get("config")
        measured = [r for r in queries if r["measured"]]
        ok = [r for r in measured if "error" not in r]
        errors = [r for r in measured if "error" in r]
        mismatches = [r for r in ok if r.get("digest") and r["digest"] != usual.get((config, scale, r["seed"], r["q"]))]
        latency = [r["s"] for r in ok]
        seconds = level["end"] - level["measure"]
        samples = [
            r for r in records
            if r["kind"] == "sample" and r["level"] == users and level["start"] <= r["ts"] <= level["end"] + 5
        ]
        peak, queued, waited = 0.0, 0, 0
        for sample in samples:
            for node in sample["nodes"].values():
                memory = node.get("lakeserve_memory_allocated_bytes", node.get("MemoryTracking", node.get("MemoryResident", 0)))
                peak = max(peak, memory / 1e9)
                queued = max(queued, node.get("lakeserve_admission_queued", 0))
                waited = max(waited, node.get("lakeserve_admission_waited_total", 0))
        out.append({
            "config": config or "",
            "sf": scale,
            "users": users,
            "measured_s": seconds,
            "completed": len(ok),
            "qph": len(ok) * 3600 / seconds,
            "p50_s": _percentile(latency, 50),
            "p95_s": _percentile(latency, 95),
            "p99_s": _percentile(latency, 99),
            "max_s": max(latency) if latency else None,
            "errors": len(errors),
            "mismatches": len(mismatches),
            "mem_peak_gb": peak,
            "queued_max": queued,
            "waited": waited,
        })
    return out


def write_concurrency(levels, path):
    path = pathlib.Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, CONCURRENCY_COLUMNS, lineterminator="\n")
        w.writeheader()
        for level in levels:
            w.writerow({k: _cell(v) for k, v in level.items()})


def load_concurrency(path):
    with open(path, newline="") as f:
        return list(csv.DictReader(f))
