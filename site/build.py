#!/usr/bin/env python3
"""Builds the benchmark site from the normalized results in results/.

    python3 site/build.py                                  # writes site/dist/
    python3 site/build.py --print tpch 100 single warm     # one comparison as a table, no site
    python3 site/build.py --serve [PORT]                   # builds, then serves site/dist/
    python3 site/build.py --base /bench/                   # for serving under a path (contrastdb.com/bench)

Three suites (TPC-H, TPC-DS, ClickBench) at scale factors 1 to 1000, two hardware classes, three protocols:

  single   one machine with 64 vCPU (m8gd.16xlarge) per engine, every engine reading Iceberg in S3 (ClickHouse on its own
           local MergeTree is not shown here: it skips the S3 work that dominates small queries); Snowflake and
           Databricks at the warehouse size estimated to have about the same compute
  multi    about 64 vCPU over several machines: Lakeserve 1 m8gd.xlarge + 4 m8gd.4xlarge, ClickHouse 4 m8gd.4xlarge;
           DuckDB runs on one machine only and is not in this class
  cold     every process restarted with its caches and the OS page cache emptied; one pass
  warm     then 3 more passes (2 at SF=1000); the median per statement
  cold_each  every process restarted with its caches and the OS page cache emptied before each statement (DuckDB: a
           new process), as ClickBench's cold runs are; measured apart (results/statements/cold-each/, run.sh
           COLD_EACH=only) for Lakeserve, ClickHouse and DuckDB at SF 1 to 100 and ClickBench

Every number in data.json is computed here from the CSVs under results/statements. A comparison covers the
statements every engine of its hardware class answers cold and warm at that suite and scale; a statement over TIMEOUT_S counts as
timed out. In the browser, app.js replaces Lakeserve's numbers with those of its latest whole nightly (SF 1000: weekly) run of each suite, scale
and topology (published at --nightly) and recomputes every comparison the same way; --print shows data.json's.
"""

import argparse
import collections
import csv
import functools
import hashlib
import html
import http.server
import json
import math
import os
import pathlib
import re
import shutil
import statistics
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
SITE = ROOT / "site"
DIST = SITE / "dist"
REPO_URL = "https://github.com/contrastdata/lakeserve-benchmarks"
# Where the Nightly workflow publishes its runs (nightly/README.md): the page reads index.json and runs/ from there.
NIGHTLY_URL = "https://lakeserve.contrastdb.com/bench/nightly/"

SUITES = {
    "tpch": {"label": "TPC-H", "scales": ["1", "10", "100", "1000"], "statements": "22 queries"},
    "tpcds": {"label": "TPC-DS", "scales": ["1", "10", "100", "1000"], "statements": "99 templates, 103 statements"},
    "clickbench": {"label": "ClickBench", "scales": ["1"], "statements": "43 queries over 100M rows"},
}
CLASSES = {
    "single": {"label": "Single node", "detail": "One machine with 64 vCPU per engine"},
    "multi": {"label": "Multi-node", "detail": "About 64 vCPU over several machines"},
}
PHASES = {"cold": "Cold", "warm": "Warm", "cold_each": "Cold, each statement"}
# The protocols whose answers decide the statements a comparison covers: cold_each was measured apart, for some engines.
COMPARED = ("cold", "warm")
FAMILIES = {
    "lakeserve": {"label": "Lakeserve", "slot": 1},
    "clickhouse": {"label": "ClickHouse", "slot": 2},
    "duckdb": {"label": "DuckDB", "slot": 3},
    "databricks": {"label": "Databricks", "slot": 4},
    "snowflake": {"label": "Snowflake", "slot": 4},
}
M16 = {"vcpu": 64, "mem_gib": 256, "nodes": "1 × m8gd.16xlarge"}
CLUSTER4 = {"vcpu": 64, "mem_gib": 256, "nodes": "4 × m8gd.4xlarge"}
LS4 = {"vcpu": 68, "mem_gib": 272, "nodes": "1 m8gd.xlarge + 4 × m8gd.4xlarge"}

# One target is one engine set up one way on one class of hardware. "lake": it reads an open table format in object
# storage (the Iceberg tables, or Databricks' Delta copy of them), so the site's theoretical best (app.js) counts it;
# ClickHouse's MergeTree on local disk doesn't. A Lakeserve target's commit, where the build has one
# in the public history of contrastdata/lakeserve, is linked beside the results: 0.1.10 predates that history.
TARGETS = {
    "ls-single": {"label": "Lakeserve", "family": "lakeserve", "class": "single", "lake": True, **M16, "version": "0.1.10", "commit": None,
                  "storage": "Standalone database (lakeserve start); Iceberg in S3 (Glue), block cache on local NVMe"},
    "ch-ice-single": {"label": "ClickHouse on Iceberg", "family": "clickhouse", "class": "single", "lake": True, **M16,
                      "version": "26.11.5.8", "storage": "Iceberg in S3, NVMe cache, metadata reused 60 s"},
    "duck-single": {"label": "DuckDB on Iceberg", "family": "duckdb", "class": "single", "lake": True, **M16,
                    "version": "2.0.1", "storage": "Iceberg in S3 (Glue), 64 threads, 200 GiB memory limit; "
                                                   "metadata reused for 60 s, file cache spills to NVMe"},
    "ls-4w": {"label": "Lakeserve", "family": "lakeserve", "class": "multi", "lake": True, **LS4, "version": "0.1.10", "commit": None,
              "storage": "Iceberg in S3 (Glue), block cache on local NVMe"},
    # Shown from SF=100 only: below that, MergeTree on local disk skips the object-storage round trips that dominate
    # every other engine's time, so the comparison says little.
    "ch-mt-4n": {"label": "ClickHouse", "family": "clickhouse", "class": "multi", "lake": False, **CLUSTER4, "version": "26.11.5.8",
                 "min_sf": 100,
                 "storage": "ReplicatedMergeTree on local NVMe (ClickHouse Keeper), parallel replicas; SF=100 and up"},
    "ch-ice-4n": {"label": "ClickHouse on Iceberg", "family": "clickhouse", "class": "multi", "lake": True, **CLUSTER4,
                  "version": "26.11.5.8", "storage": "Iceberg in S3 through icebergS3Cluster (each statement's largest table spread over the 4 nodes), NVMe cache per node"},
    "sf-large": {"label": "Snowflake", "family": "snowflake", "class": "both", "lake": True, "vcpu": None, "mem_gib": None,
                 "nodes": "Large warehouse", "version": "Snowflake (Standard edition)",
                 "storage": "Snowflake-managed Iceberg, sorted and clustered as the others (us-west-2)"},
    "dbx-medium": {"label": "Databricks", "family": "databricks", "class": "both", "lake": True, "vcpu": None, "mem_gib": None,
                   "nodes": "SQL Serverless Medium", "version": "SQL Serverless (Photon)",
                   "storage": "Its own managed Delta copy (us-east-2); server-side times from query history"},

}

# Runs stopped before they finished, shown as failed with this note.
DID_NOT_FINISH = {
    ("tpch", "1000", "ch-ice-single"): "Stopped during the cold pass: q03, q05, q07, q08 and q09 each ran past the 300 s "
                                       "timeout (754 s, over 30 minutes, 819 s, 1,773 s and 871 s).",
    ("tpcds", "1000", "ch-ice-single"): "Stopped during the warm passes: the cold pass alone took 77 minutes (q14b 1,141 s, "
                                        "q50 970 s, q93 805 s).",
    ("tpch", "1000", "ch-ice-4n"): "Not run: ClickHouse on Iceberg didn't finish SF=1000 on one node.",
    ("tpcds", "1000", "ch-ice-4n"): "Not run: ClickHouse on Iceberg didn't finish SF=1000 on one node.",
}

# A statement that takes longer than this counts as timed out, in every engine's results. scripts/run.sh stops a
# statement at this limit; the runs shown were made with limits of 900 s (1,800 s at SF=1000) and are held to it here.
TIMEOUT_S = 300

RUN_DATE = "2026-12-02"
COLD_EACH_DATE = "2026-12-07"


@functools.lru_cache(maxsize=None)
def read_csv(rel):
    with open(ROOT / rel, newline="") as f:
        return list(csv.DictReader(f))


def qkey(q):
    digits = "".join(c for c in q if c.isdigit())
    return (int(digits or 0), q)


def geomean(values):
    values = list(values)
    return math.exp(sum(math.log(max(v, 0.01)) for v in values) / len(values)) if values else None


def source(suite, sf, target):
    """The results file of a target at a suite and scale, and the row filter, or None."""
    rel = f"results/statements/{RUN_DATE}-{suite}-sf{sf}-{target}.csv"
    return (rel, {"sf": sf}) if (ROOT / rel).exists() else None


def cold_each_source(suite, sf, target):
    """The results file of a target's cold_each pass, measured apart, or None."""
    rel = f"results/statements/cold-each/{COLD_EACH_DATE}-{suite}-sf{sf}-{target}.csv"
    return rel if (ROOT / rel).exists() else None


def collect(suite, sf, target):
    """Per protocol: per statement value (cold: the one pass; warm: median of passes), errors, rows used."""
    src = source(suite, sf, target)
    if suite != "clickbench" and int(sf) < TARGETS[target].get("min_sf", 0):
        return None
    if not src:
        return None
    rel, where = src
    samples = {p: collections.defaultdict(list) for p in PHASES}
    errors = {p: {} for p in PHASES}
    digests = collections.defaultdict(set)
    rows = 0
    each = cold_each_source(suite, sf, target)
    each_rows = read_csv(each) if each else []
    for r in read_csv(rel) + each_rows:
        if any(r[k] != v for k, v in where.items()) or r["phase"] not in PHASES or r["seed"] != "qual":
            continue
        rows += 1
        if not r["error"] and float(r["seconds"]) > TIMEOUT_S:
            r = {**r, "error": f"timed out: {float(r['seconds']):,.0f} s, over the {TIMEOUT_S} s timeout"}
        if r["error"]:
            errors[r["phase"]][r["query"]] = r["error"][:300]
            continue
        samples[r["phase"]][r["query"]].append(float(r["seconds"]))
        if r["digest"]:
            digests[r["query"]].add(r["digest"])
    values = {}
    for p in PHASES:
        v = {q: (statistics.median(s) if p == "warm" else s[0]) for q, s in samples[p].items() if q not in errors[p]}
        if v:
            values[p] = {q: round(x, 4) for q, x in sorted(v.items(), key=lambda kv: qkey(kv[0]))}
    out = {"file": rel, "where": where, "rows": rows, "values": values, "errors": errors,
           "digests": {q: sorted(d) for q, d in digests.items()}}
    if each:
        # The build that measured it, when it isn't the one of the cold and warm passes (Lakeserve: a nightly-style run of main).
        out["cold_each_file"], out["cold_each_version"] = each, each_rows[0]["version"] if each_rows else None
    return out


def build_suite(suite):
    out = {"label": SUITES[suite]["label"], "statements": SUITES[suite]["statements"], "scales": {}}
    for sf in SUITES[suite]["scales"]:
        targets = {t: c for t in TARGETS if (c := collect(suite, sf, t))}
        if not targets:
            continue
        # Per hardware class: the statements every engine of that class answers, and each engine's totals over them.
        common, summary = {}, {}
        for cls in CLASSES:
            members = {t: c for t, c in targets.items() if TARGETS[t]["class"] in (cls, "both")}
            answered = [set(v) for c in members.values() for p, v in c["values"].items() if p in COMPARED]
            common[cls] = sorted(set.intersection(*answered), key=qkey) if answered else []
            summary[cls] = {}
            for t, c in members.items():
                summary[cls][t] = {}
                for p, vals in c["values"].items():
                    xs = [vals[q] for q in common[cls] if q in vals]
                    if len(xs) == len(common[cls]):
                        summary[cls][t][p] = {"geo": geomean(xs), "sum": sum(xs)}
        dnf = {t: note for (s, f, t), note in DID_NOT_FINISH.items() if s == suite and f == sf and t not in targets}
        out["scales"][sf] = {"common": common, "targets": targets, "summary": summary, "dnf": dnf}
    return out


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


def git(*args):
    try:
        return subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return ""



# ---------- the pages without JavaScript ----------
# app.js and nightly.js draw the pages in the browser from data.json. A reader that doesn't run them (a search engine,
# an AI assistant fetching the page, a terminal) gets the same numbers as HTML written here: the results page as
# tables, the methodology page's tables in full. app.js replaces the results tables with its charts once it renders.

def esc(text):
    return html.escape(str(text), quote=True)


def fmt_s(s):
    """app.js fmtS()."""
    if s is None:
        return "–"
    if s < 10:
        return f"{s:.{3 if s < 1 else 2}f} s"
    if s < 100:
        return f"{s:.1f} s"
    return f"{round(s):,} s"


def hw_text(t):
    """app.js hwText() for a measured target."""
    s = TARGETS[t]
    return f"{s['nodes']} · size not published" if s["vcpu"] is None else f"{s['nodes']} · {s['vcpu']} vCPU · {s['mem_gib']} GiB"


def table(head, rows):
    th = "".join(f"<th>{esc(h)}</th>" for h in head)
    body = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows)
    return f"<thead><tr>{th}</tr></thead><tbody>{body}</tbody>"


def failure_notes(sc, members):
    notes = []
    for t in members:
        for p, errs in sc["targets"][t]["errors"].items():
            if not errs:
                continue
            qs = sorted(errs, key=qkey)
            timed_out = [q for q in qs if re.search(r"time(d)?[ _]?out", errs[q], re.I)]
            failed = [q for q in qs if q not in timed_out]
            parts = ([f"timed out on {', '.join(timed_out)}"] if timed_out else []) + ([f"failed {', '.join(failed)}"] if failed else [])
            notes.append(f"{TARGETS[t]['label']}, {PHASES[p].lower()}: {'; '.join(parts)}. Left out of every total here.")
    return notes


def results_html(data):
    m = data["meta"]
    out = [f'<div class="doc static-results"><p>Every comparison on this page as a table: TPC-H, TPC-DS and ClickBench, '
           f'single node and multi-node, cold and warm, in seconds. These are the runs in '
           f'<a href="{esc(m["repo"])}/tree/{esc(m["commit"])}/results">results/ at {esc(m["commit_short"])}</a> '
           f'({esc(m["commit_date"])}). In a browser the page draws them as charts '
           f'and shows Lakeserve from its <a href="nightly.html">latest nightly run</a>. Cold is one pass with every '
           f'process restarted and every cache emptied; warm is the median of the passes after it. A total is over the '
           f'statements every engine of that hardware class answers; the geometric mean is over the same statements. '
           f'<a href="methodology.html">Methodology</a> · <a href="data.json">data.json</a></p>']
    for suite, s in data["suites"].items():
        out.append(f'<h2>{esc(s["label"])}</h2><p>{esc(s["statements"])}.</p>')
        for sf, sc in s["scales"].items():
            for cls, c in CLASSES.items():
                members = [t for t in sc["summary"][cls] if t in sc["targets"]]
                dnf = {t: n for t, n in sc["dnf"].items() if TARGETS[t]["class"] in (cls, "both")}
                if not members and not dnf:
                    continue
                summ = sc["summary"][cls]
                cell = lambda t, p, k: fmt_s(summ[t].get(p, {}).get(k))
                key = lambda t: tuple(summ[t].get(p, {}).get("sum", math.inf) for p in ("warm", "cold"))
                rows = [[esc(TARGETS[t]["label"]), esc(hw_text(t)), esc(TARGETS[t]["version"]),
                         cell(t, "cold", "sum"), cell(t, "cold", "geo"), cell(t, "warm", "sum"), cell(t, "warm", "geo")]
                        for t in sorted(members, key=key)]
                rows += [[esc(TARGETS[t]["label"]), esc(hw_text(t)), esc(TARGETS[t]["version"]), "did not finish", "", "", ""]
                         for t in dnf]
                title = s["label"] if len(s["scales"]) == 1 else f"{s['label']} SF={sf}"
                files = sorted({sc["targets"][t]["file"] for t in members})
                links = ", ".join(f'<a href="{esc(f)}">{esc(f.rsplit("/", 1)[-1])}</a>' for f in files)
                notes = failure_notes(sc, members) + [f"{TARGETS[t]['label']}: {n}" for t, n in dnf.items()]
                out.append(f'<h3>{esc(title)}, {esc(c["label"].lower())}</h3>'
                           f'<p>{esc(c["detail"])}. Over the {len(sc["common"][cls])} statements every engine answers. '
                           f'Per-statement times: {links}.</p>'
                           f'<div class="scroll"><table>{table(["Engine", "Machines", "Version", "Cold total", "Cold geometric mean", "Warm total", "Warm geometric mean"], rows)}</table></div>'
                           + "".join(f"<p>{esc(n)}</p>" for n in notes))
    out.append("</div>")
    return "".join(out)


def engines_html(data):
    """app.js methodologyPage(): the engines table."""
    return table(["Class", "Engine", "Version", "Machines", "Data"],
                 [[esc("Both" if s["class"] == "both" else CLASSES[s["class"]]["label"]), esc(s["label"]), esc(s["version"]),
                   esc(hw_text(t)), esc(s["storage"])] for t, s in TARGETS.items()])


def sources_html(data):
    """app.js methodologyPage(): the sources table."""
    m = data["meta"]
    return table(["File", "SHA-256"], [[f'<a href="{esc(m["repo"])}/blob/{esc(m["commit"])}/{esc(f)}">{esc(f)}</a>',
                                        esc(info["sha256"])] for f, info in data["files"].items()])


def fill(page, slots):
    """Writes HTML into the empty elements of a page, each found by its markup."""
    text = page.read_text()
    for empty, full in slots.items():
        if text.count(empty) != 1:
            raise SystemExit(f"{page.name}: expected one {empty!r}")
        text = text.replace(empty, full)
    page.write_text(text)


def prerender(data):
    m = data["meta"]
    repo = f'<a id="repo-link" href="{esc(m["repo"])}" rel="noopener">'
    source = (f'<a href="{esc(m["repo"])}/tree/{esc(m["commit"])}/results">results/ at {esc(m["commit_short"])}</a>'
              f' · {esc(m["commit_date"])}')
    fill(DIST / "index.html", {
        '<a id="repo-link" href="#" rel="noopener">': repo,
        '<div id="groups"></div>': f'<div id="groups">{results_html(data)}</div>',
        '<p class="meta" id="meta"></p>': f'<p class="meta" id="meta">Computed from {source} · <a href="methodology.html">Methodology</a></p>',
    })
    fill(DIST / "methodology.html", {
        '<a id="repo-link" href="#" rel="noopener">': repo,
        '<table id="engines"></table>': f'<table id="engines">{engines_html(data)}</table>',
        '<pre id="repro"></pre>': f'<pre id="repro">git clone {esc(m["repo"])}\ncd lakeserve-benchmarks\n'
                                  f'python3 site/build.py --print tpch 100 single warm\npython3 site/build.py --serve</pre>',
        '<table id="sources"></table>': f'<table id="sources">{sources_html(data)}</table>',
        '<p class="meta" id="meta"></p>': f'<p class="meta" id="meta">data {source}</p>',
    })
    index = f'{m["nightly"].rstrip("/")}/index.json' if m["nightly"] else None
    fill(DIST / "nightly.html", {
        '<a id="repo-link" href="#" rel="noopener">': repo,
        '<p class="lede" id="nightly-note"></p>':
            '<p class="lede" id="nightly-note">Lakeserve&#x27;s main, built and measured every night on the hardware and '
            'Iceberg tables of the <a href="./">published results</a>. In a browser this page charts every run'
            + (f'; the runs are published as JSON: <a href="{esc(index)}">index.json</a> lists each run with its totals per '
               f'suite, scale and hardware class, and runs/&lt;run&gt;.json holds its per-statement times.' if index else '.')
            + f' <a href="{esc(m["repo"])}/tree/main/nightly">How it runs</a></p>',
    })


def build(base=None, nightly=NIGHTLY_URL):
    suites = {s: build_suite(s) for s in SUITES}
    files = sorted({f for s in suites.values() for sc in s["scales"].values() for c in sc["targets"].values()
                    for f in (c["file"], c.get("cold_each_file")) if f})
    commit = git("log", "-1", "--format=%H", "--", "results")
    data = {
        "meta": {"commit": commit, "commit_short": commit[:7], "commit_date": git("log", "-1", "--format=%cs", "--", "results"),
                 "repo": REPO_URL, "nightly": nightly, "lakeserve_repo": "https://github.com/contrastdata/lakeserve"},
        "suites": suites, "classes": CLASSES, "phases": PHASES, "families": FAMILIES, "targets": TARGETS,
        "files": {rel: {"sha256": sha256(ROOT / rel), "bytes": (ROOT / rel).stat().st_size} for rel in files},
    }
    DIST.mkdir(parents=True, exist_ok=True)
    for child in DIST.iterdir():
        shutil.rmtree(child) if child.is_dir() else child.unlink()
    for name in ("index.html", "methodology.html", "nightly.html", "app.js", "nightly.js", "style.css", "build.py"):
        shutil.copy(SITE / name, DIST / name)
    prerender(data)
    if base:
        # Relative links resolve under BASE however the page's own URL is spelled (/bench or /bench/).
        for name in ("index.html", "methodology.html", "nightly.html"):
            page = DIST / name
            html = page.read_text().replace("<head>", f'<head>\n<base href="{base}">', 1)
            # The index page by its own path, without the redirect a trailing slash may cost.
            html = html.replace('href="./"', f'href="{base.rstrip("/") or "/"}"')
            # In-page links too, which the base would otherwise send to BASE, another URL than the page's.
            page.write_text(re.sub(r'href="#(?=\w)', f'href="{base.rstrip("/") or "/"}#', html))
    for rel in files:
        (DIST / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / rel, DIST / rel)
    (DIST / "data.json").write_text(json.dumps(data, separators=(",", ":")))
    shown = sum(len(sc["targets"]) for s in suites.values() for sc in s["scales"].values())
    print(f"site/dist: {shown} engine runs from {len(files)} files")
    return True


def print_table(suite, sf, cls, phase):
    s = build_suite(suite)["scales"][sf]
    print(f"{SUITES[suite]['label']} SF={sf}, {CLASSES[cls]['label']}, {phase}, over the {len(s['common'][cls])} statements every engine answers")
    rows = [(t, s["summary"][cls][t][phase]) for t in s["summary"][cls] if phase in s["summary"][cls][t]]
    rows.sort(key=lambda r: r[1]["geo"])
    best_g, best_s = rows[0][1]["geo"], min(r[1]["sum"] for r in rows)
    for t, m in rows:
        print(f"  {TARGETS[t]['label']:24} {TARGETS[t]['nodes']:34} {m['geo']:9.3f} s {m['geo'] / best_g:6.2f}x {m['sum']:10.1f} s {m['sum'] / best_s:6.2f}x")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--print", nargs=4, metavar=("SUITE", "SF", "CLASS", "PHASE"))
    ap.add_argument("--serve", nargs="?", const=8321, type=int, metavar="PORT")
    ap.add_argument("--base", help="the path the site is served under, such as /bench/")
    ap.add_argument("--nightly", default=NIGHTLY_URL, help="where the page reads the nightly runs (index.json, runs/)")
    args = ap.parse_args()
    if args.print:
        print_table(*args.print)
        return
    ok = build(args.base, args.nightly)
    if args.serve:
        handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(DIST))
        print(f"serving http://localhost:{args.serve}/")
        http.server.ThreadingHTTPServer(("0.0.0.0", args.serve), handler).serve_forever()
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
