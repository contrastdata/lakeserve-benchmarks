#!/usr/bin/env python3
"""The nightly Lakeserve run, from the machine that starts it (the Nightly workflow): README.md has the order.

  orchestrate.py prepare --run RUN --sha SHA --plan PLAN [--ref REF]
      Writes the run's input under s3://DATA/nightly/runs/RUN/input: meta.env (what to measure and how), secrets.env (a
      password and mesh secret for this run's servers), the client's SSH key and host.sh.
  orchestrate.py phase --run RUN --topology single|multi
      Starts the topology's hosts on demand, tells them each other's addresses (hosts.json), waits for the client's DONE
      or any host's FAILED, fetches the output into work/RUN/TOPOLOGY, and terminates the hosts whatever happened.
  orchestrate.py terminate --run RUN
      Terminates every host of the run that is still up, and deletes the run's secrets and SSH key.
  orchestrate.py import --tag TAG --date ISO --results GLOB [--measured ISO] [--subject TEXT]
      Publishes a release measured before the nightly runs began, on the same hardware, tables and protocol
      (scripts/run.sh), as a run of its own, from its raw runs (SUITE-sfSF-TARGET.jsonl) or results CSVs. A release
      without a commit in the public history is placed at its release date.
  orchestrate.py publish --run RUN
      Turns the run's output into runs/RUN.json and adds the run to index.json under the plan's public prefix of the
      public bucket (https://lakeserve.contrastdb.com/bench/nightly/), which the site reads.

Needs the aws and gh commands with credentials, and NIGHTLY_AWS: JSON naming the data bucket (Iceberg tables, Glue
catalog, the runs), the public bucket and its region, the security group, the subnet and the hosts' instance profile:

  {"data_bucket": "...", "public_bucket": "...", "public_region": "us-east-1", "security_group": "sg-...",
   "subnet": "subnet-...", "instance_profile": "lakeserve-bench-nightly-host"}
"""
import argparse
import base64
import json
import math
import os
import re
import pathlib
import secrets
import shlex
import statistics
import subprocess
import sys
import time

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent
CONFIG = json.loads((HERE / "config.json").read_text())
REGION = CONFIG["region"]
TAG = "lakeserve-bench-nightly"
WORK = pathlib.Path("work")
UBUNTU_AMI = "/aws/service/canonical/ubuntu/server/24.04/stable/current/arm64/hvm/ebs-gp3/ami-id"


def env_aws():
    aws = json.loads(os.environ["NIGHTLY_AWS"])
    for key in ("data_bucket", "public_bucket", "public_region", "security_group", "subnet", "instance_profile"):
        if not aws.get(key):
            raise SystemExit(f"NIGHTLY_AWS names no {key}: see nightly/README.md")
    return aws


def sh(*cmd, check=True, input=None):
    r = subprocess.run(cmd, capture_output=True, text=True, input=input)
    if check and r.returncode:
        raise SystemExit(f"{' '.join(cmd)}\n{r.stdout}{r.stderr}")
    return r


def aws(*args, region=REGION, **kw):
    return sh("aws", "--region", region, *args, **kw)


def run_s3(a):
    return f"s3://{env_aws()['data_bucket']}/nightly/runs/{a.run}"


def exists(uri):
    return aws("s3", "ls", uri, check=False).returncode == 0


# ---------- prepare ----------

def prepare(a):
    plan = CONFIG["plans"][a.plan]
    data = env_aws()["data_bucket"]
    out = WORK / a.run / "input"
    out.mkdir(parents=True, exist_ok=True)
    jobs = " ".join(f"{suite}:{sf}" for suite, sf in plan)
    bench_sha = sh("git", "-C", str(ROOT), "rev-parse", "HEAD").stdout.strip()
    meta = {
        "RUN": a.run, "PLAN": a.plan, "JOBS": jobs, "LS_SHA": a.sha, "LS_REF": a.ref or a.sha,
        "BENCH_SHA": bench_sha, "BENCH_REPO": os.environ.get("GITHUB_REPOSITORY", "contrastdata/lakeserve-benchmarks"),
        "LS_REPO": CONFIG["lakeserve_repo"], "RUST_TOOLCHAIN": CONFIG["rust_toolchain"], "TIMEOUT": str(CONFIG["timeout_s"]),
        "COLD_PASSES": str(CONFIG.get("cold_passes", 1)), "COLD_EACH": "1" if CONFIG.get("cold_each") else "0",
        "REGION": REGION, "BUCKET": data,
    }
    # host.sh sources this file: quoted, so JOBS (several jobs, space-separated) stays one value.
    (out / "meta.env").write_text("".join(f"{k}={shlex.quote(str(v))}\n" for k, v in meta.items()))
    (out / "secrets.env").write_text(f"LS_PASSWORD={secrets.token_hex(24)}\nMESH_SECRET={secrets.token_hex(32)}\n")
    key = out / "client_key"
    key.unlink(missing_ok=True)
    sh("ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", f"nightly-{a.run}", "-f", str(key))
    (out / "host.sh").write_text((HERE / "host.sh").read_text())
    aws("s3", "cp", "--only-show-errors", "--recursive", str(out), f"{run_s3(a)}/input")
    (WORK / a.run / "meta.json").write_text(json.dumps({**meta, "created": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}))
    print(json.dumps({k: v for k, v in meta.items() if k not in ("BUCKET",)}, indent=1))


# ---------- a phase ----------

def hosts_of(a, topology):
    plan = CONFIG["smoke_hosts" if a.plan == "smoke" else "hosts"][topology]
    if topology == "single":
        return [("standalone", plan["standalone"]), ("client", plan["client"])]
    return ([("coordinator", plan["coordinator"])] + [("worker", plan["worker"])] * plan["workers"]
            + [("client", plan["client"])])


def user_data(a, topology, role):
    script = f"""#!/bin/bash
# Whatever happens, this host does not outlive the watchdog.
shutdown -h +{CONFIG['watchdog_minutes']}
export PATH=$PATH:/snap/bin RUN_S3={run_s3(a)} TOPOLOGY={topology} ROLE={role} AWS_DEFAULT_REGION={REGION}
snap install aws-cli --classic
aws s3 cp $RUN_S3/input/host.sh /root/host.sh && bash /root/host.sh
"""
    return base64.b64encode(script.encode()).decode()


def launch(a, topology):
    cfg = env_aws()
    image = aws("ssm", "get-parameter", "--name", UBUNTU_AMI, "--query", "Parameter.Value", "--output", "text").stdout.strip()
    started = []
    patience = time.monotonic() + CONFIG["capacity_wait_minutes"] * 60
    wanted = list(enumerate(hosts_of(a, topology)))
    while wanted:
        i, (role, itype) = wanted[0]
        name = f"{TAG}-{topology}-{role}" + (f"-{i}" if role == "worker" else "")
        r = aws("ec2", "run-instances", "--image-id", image, "--instance-type", itype,
                "--subnet-id", cfg["subnet"], "--security-group-ids", cfg["security_group"],
                "--associate-public-ip-address", "--iam-instance-profile", f"Name={cfg['instance_profile']}",
                "--instance-initiated-shutdown-behavior", "terminate", "--metadata-options", "HttpTokens=required",
                "--block-device-mappings", "DeviceName=/dev/sda1,Ebs={VolumeSize=60,VolumeType=gp3,DeleteOnTermination=true}",
                "--user-data", user_data(a, topology, role),
                "--tag-specifications",
                f"ResourceType=instance,Tags=[{{Key=Application,Value={TAG}}},{{Key=Name,Value={name}}},"
                f"{{Key=Run,Value={a.run}}},{{Key=Topology,Value={topology}}},{{Key=Role,Value={role}}}]",
                "--query", "Instances[0].[InstanceId,PrivateIpAddress]", "--output", "text", check=False)
        if r.returncode and CAPACITY.search(r.stderr) and time.monotonic() < patience:
            # The account's vCPU limit is shared with other work, and a zone runs out of a type at times: wait.
            print(f"no capacity for the {role} ({itype}) yet; trying again in a minute", flush=True)
            time.sleep(60)
            continue
        if r.returncode:
            terminate_ids([h["id"] for h in started])
            raise SystemExit(f"could not start the {role} ({itype}): {r.stderr.strip().splitlines()[-1][:300]}")
        iid, ip = r.stdout.split()
        print(f"::add-mask::{iid}", flush=True)
        started.append({"id": iid, "ip": ip, "role": role, "type": itype})
        print(f"started the {role} ({itype})", flush=True)
        wanted.pop(0)
    hosts = {"standalone": [h["ip"] for h in started if h["role"] == "standalone"],
             "coordinator": [h["ip"] for h in started if h["role"] == "coordinator"],
             "workers": [h["ip"] for h in started if h["role"] == "worker"],
             "client": [h["ip"] for h in started if h["role"] == "client"],
             "types": {h["role"]: h["type"] for h in started}}
    local = WORK / a.run / topology
    local.mkdir(parents=True, exist_ok=True)
    (local / "hosts.json").write_text(json.dumps(hosts))
    aws("s3", "cp", "--only-show-errors", str(local / "hosts.json"), f"{run_s3(a)}/{topology}/hosts.json")
    return started


def states(ids):
    if not ids:
        return {}
    r = aws("ec2", "describe-instances", "--instance-ids", *ids, "--query",
            "Reservations[].Instances[].[InstanceId,State.Name]", "--output", "text", check=False)
    return dict(line.split() for line in r.stdout.splitlines() if line.strip())


def terminate_ids(ids, wait=False):
    if ids:
        aws("ec2", "terminate-instances", "--instance-ids", *ids, check=False)
    # A host shutting down still counts against the vCPU limit: the next phase waits until this one's are gone.
    deadline = time.monotonic() + 600
    while wait and ids and time.monotonic() < deadline:
        if all(s == "terminated" for s in states(ids).values()):
            break
        time.sleep(10)


CAPACITY = re.compile(r"VcpuLimitExceeded|InsufficientInstanceCapacity")


def phase(a):
    topology = a.topology
    if topology == "multi" and not exists(f"{run_s3(a)}/bin/lakeserve-linux-aarch64.tar.gz"):
        raise SystemExit("no Lakeserve build for this run: the single-node phase builds it")
    started = launch(a, topology)
    ids = [h["id"] for h in started]
    client = next(h["id"] for h in started if h["role"] == "client")
    output = f"{run_s3(a)}/{topology}/output"
    local = WORK / a.run / topology
    deadline = time.monotonic() + CONFIG["watchdog_minutes"] * 60
    outcome = None
    try:
        while time.monotonic() < deadline:
            listing = aws("s3", "ls", f"{output}/", check=False).stdout
            names = [line.split()[-1] for line in listing.splitlines() if line.strip()]
            if "DONE" in names:
                outcome = "done"
                break
            failed = [n for n in names if n.startswith("FAILED")]
            if failed:
                # FAILED-<role>-<host name>: the role says which host; its name is a private address.
                outcome = "failed: the " + ", ".join(sorted({n.split("-")[1] for n in failed})) + " failed"
                break
            st = states(ids)
            if st.get(client, "gone") not in ("pending", "running"):
                time.sleep(30)  # its last uploads may still be landing
                if exists(f"{output}/DONE"):
                    outcome = "done"
                    break
                outcome = "failed: the client stopped without a result"
                break
            gone = [h["role"] for h in started if st.get(h["id"], "gone") not in ("pending", "running")]
            if gone:
                outcome = f"failed: the {', '.join(gone)} stopped before the run ended"
                break
            time.sleep(30)
        else:
            outcome = "failed: did not finish before the watchdog"
    finally:
        local.mkdir(parents=True, exist_ok=True)
        aws("s3", "cp", "--only-show-errors", "--recursive", output, str(local), check=False)
        terminate_ids(ids, wait=True)
    (local / "outcome.txt").write_text(outcome + "\n")
    # The hosts' logs name private addresses: they stay in the run's output in the data bucket, out of this log.
    print(f"{topology}: {outcome}; logs under nightly/runs/{a.run}/{topology}/output/ in the data bucket", flush=True)
    if not outcome.startswith("done"):
        raise SystemExit(1)


def terminate(a):
    r = aws("ec2", "describe-instances", "--filters", f"Name=tag:Application,Values={TAG}", f"Name=tag:Run,Values={a.run}",
            "Name=instance-state-name,Values=pending,running,stopping,stopped",
            "--query", "Reservations[].Instances[].InstanceId", "--output", "text", check=False)
    ids = r.stdout.split()
    for i in ids:
        print(f"::add-mask::{i}", flush=True)
    terminate_ids(ids)
    print(f"terminated {len(ids)} host(s)")
    # The servers' password and mesh secret and the client's SSH key served only these hosts: they go with them.
    for name in ("secrets.env", "client_key", "client_key.pub"):
        aws("s3", "rm", "--only-show-errors", f"{run_s3(a)}/input/{name}", check=False)


# ---------- publish ----------

TARGET = {"single": "ls-single", "multi": "ls-4w"}


def qkey(q):
    digits = "".join(c for c in q if c.isdigit())
    return (int(digits or 0), q)


def geomean(xs):
    return math.exp(sum(math.log(max(x, 0.001)) for x in xs) / len(xs)) if xs else None


PRIVATE = re.compile(r"\b(?:ip-\d+-\d+-\d+-\d+(?:\.[\w.-]+)?|\d{1,3}(?:\.\d{1,3}){3}(?::\d+)?|\d{12})\b")


def scrub(text):
    """Text for the public files, without private addresses, host names or account numbers."""
    return PRIVATE.sub("<host>", text)


def cell_of(path, timeout_s):
    """Per statement: the cold time, the warm times and their median, the answer's digest, or the error.

    With several cold passes (config.json's cold_passes, each on servers started afresh with their caches emptied),
    cold is still the first, the one the published protocol has, cold_runs is every pass, and cold_median is the median
    of the passes after the first: the first reads objects that S3 hasn't served for a day, which is slower by an amount
    that varies from night to night, so the over-time page charts cold_median.

    With config.json's cold_each, cold_each is the time of a last pass with every server restarted, its caches and the
    OS page cache emptied, before each statement (as ClickBench's cold runs are); a statement that failed only there
    keeps its other times, with cold_each_error."""
    cold, warm, cold_each, errors, digests = {}, {}, {}, {}, {}
    for line in path.read_text().splitlines():
        if not line.strip():
            continue
        r = json.loads(line)
        if "q" not in r or r.get("seed", "qual") != "qual":
            continue
        q, phase = r["q"], r.get("phase")
        err = r.get("error")
        if not err and float(r.get("s", 0)) > timeout_s:
            err = f"timed out: {float(r['s']):,.0f} s, over the {timeout_s} s timeout"
        if err:
            errors.setdefault(phase, {})[q] = scrub(str(err))[:300]
            continue
        if phase == "cold":
            cold.setdefault(q, {})[int(r.get("pass", 0))] = float(r["s"])
        elif phase == "warm":
            warm.setdefault(q, []).append(float(r["s"]))
        elif phase == "cold_each":
            cold_each[q] = float(r["s"])
        if r.get("digest"):
            digests.setdefault(q, set()).add(r["digest"])
    statements = {}
    for q in sorted(set(cold) | set(warm) | set(cold_each) | {q for e in errors.values() for q in e}, key=qkey):
        s = {}
        if q in cold and 0 in cold[q]:
            s["cold"] = round(cold[q][0], 4)
        if q in cold and len(cold[q]) > 1:
            runs = [cold[q][i] for i in sorted(cold[q])]
            s["cold_runs"] = [round(x, 4) for x in runs]
            if 0 in cold[q]:
                s["cold_median"] = round(statistics.median(runs[1:]), 4)
        if q in warm and q not in errors.get("warm", {}):
            s["warm"] = round(statistics.median(warm[q]), 4)
            s["warm_runs"] = [round(x, 4) for x in warm[q]]
        if q in cold_each and q not in errors.get("cold_each", {}):
            s["cold_each"] = round(cold_each[q], 4)
        err = errors.get("warm", {}).get(q) or errors.get("cold", {}).get(q)
        if err:
            s["error"] = err
        elif q in errors.get("cold_each", {}):
            s["cold_each_error"] = errors["cold_each"][q]
        if q in digests:
            s["digests"] = sorted(digests[q])
        statements[q] = s

    def totals(phase):
        xs = [s[phase] for s in statements.values() if phase in s]
        return {"sum": round(sum(xs), 4), "geo": round(geomean(xs), 5) if xs else None, "n": len(xs)}

    out = {"statements": statements, "cold": totals("cold"), "warm": totals("warm")}
    for extra in ("cold_median", "cold_each"):
        if any(extra in st for st in statements.values()):
            out[extra] = totals(extra)
    return {**out, "errors": sorted((q for q, s in statements.items() if "error" in s), key=qkey)}


def history_entry(run, cell):
    """A run's statements in a cell's history: per statement [cold, warm median, fastest warm, slowest warm], then, for a
    run with several cold passes, [cold_median, fastest, slowest of the passes after the first], then, for a run with
    cold_each, [cold_each] at index 7; a value null where the run has none, or the error."""
    out = {}
    for q, st in cell["statements"].items():
        if "error" in st:
            out[q] = {"error": st["error"][:120]}
        else:
            w = st.get("warm_runs") or []
            out[q] = [st.get("cold"), st.get("warm"), min(w) if w else None, max(w) if w else None]
            later = (st.get("cold_runs") or [])[1:]
            if "cold_median" in st and later:
                out[q] += [st["cold_median"], min(later), max(later)]
            if "cold_each" in st:
                out[q] += [None] * (7 - len(out[q])) + [st["cold_each"]]
    return {"run": run["run"], "sha": run["sha"], "ref": run["ref"], "commit_date": run["commit_date"], "date": run["date"],
            "plan": run["plan"], "q": out}


def gh_json(path):
    r = sh("gh", "api", path, check=False)
    return json.loads(r.stdout) if r.returncode == 0 and r.stdout.strip() else None


def releases():
    out = []
    for rel in gh_json(f"repos/{CONFIG['lakeserve_repo']}/releases?per_page=100") or []:
        if rel.get("draft") or rel.get("prerelease"):
            continue
        tag = rel["tag_name"]
        commit = gh_json(f"repos/{CONFIG['lakeserve_repo']}/commits/{tag}") or {}
        out.append({"tag": tag, "date": rel.get("published_at"), "sha": commit.get("sha"),
                    "commit_date": ((commit.get("commit") or {}).get("committer") or {}).get("date")})
    # Releases from before the public history, which GitHub doesn't list: at their release date, without a commit.
    tags = {r["tag"] for r in out}
    out += [{"tag": r["tag"], "date": r["date"], "sha": None, "commit_date": r["date"]}
            for r in CONFIG.get("releases_before_public_history", []) if r["tag"] not in tags]
    return sorted(out, key=lambda r: r["commit_date"] or r["date"] or "")


PUBLIC_URL = "https://lakeserve.contrastdb.com"


def publish(a):
    """With --to DIR, the files are written under DIR instead, merged with what the site has published (read over
    HTTPS), for a look at a run before or instead of publishing it: serve DIR and open nightly.html?nightly=URL."""
    to = getattr(a, "to", None)
    cfg = None if to else env_aws()
    meta = json.loads((WORK / a.run / "meta.json").read_text())
    plan = meta["PLAN"]
    prefix = CONFIG["public_prefix"][plan]
    commit = (gh_json(f"repos/{CONFIG['lakeserve_repo']}/commits/{meta['LS_SHA']}") or {}) if meta["LS_SHA"] else {}
    info = commit.get("commit") or {}
    cells, phases = {}, {}
    for topology in ("single", "multi"):
        local = WORK / a.run / topology
        outcome = (local / "outcome.txt").read_text().strip() if (local / "outcome.txt").exists() else "not run"
        types = {}
        if (local / "hosts.json").exists():
            types = json.loads((local / "hosts.json").read_text()).get("types", {})
        phases[topology] = {"outcome": scrub(outcome), "hosts": types}
        for job in meta["JOBS"].split():
            suite, sf = job.split(":")
            raw = local / f"{suite}-sf{sf}-{TARGET[topology]}.jsonl"
            if raw.exists() and raw.stat().st_size:
                cells[f"{topology}/{suite}/{sf}"] = cell_of(raw, CONFIG["timeout_s"])
    if not cells:
        raise SystemExit("nothing to publish: no topology produced results")
    run = {
        "run": a.run, "plan": plan, "date": meta["created"], "sha": meta["LS_SHA"] or None, "ref": meta["LS_REF"],
        "commit_date": (info.get("committer") or {}).get("date") or meta.get("COMMIT_DATE"),
        "subject": ((info.get("message") or "").splitlines()[0][:200] if info.get("message") else meta.get("SUBJECT", "")),
        "bench_sha": meta["BENCH_SHA"], "phases": phases, "cells": cells,
    }
    work = WORK / a.run
    (work / "run.json").write_text(json.dumps(run, separators=(",", ":")))
    if to:
        publish_to(pathlib.Path(to), prefix, run, cells, work)
        return
    public = f"s3://{cfg['public_bucket']}/{prefix}"
    pr = cfg["public_region"]
    # The public bucket is write-once but for the index (DenyReplacingReleases in its policy): a run's file is created
    # only if no object has its name, so a published run never changes.
    put = aws("s3api", "put-object", "--bucket", cfg["public_bucket"], "--key", f"{prefix}/runs/{a.run}.json",
              "--body", str(work / "run.json"), "--content-type", "application/json",
              "--cache-control", "public, max-age=31536000, immutable", "--if-none-match", "*", region=pr, check=False)
    if put.returncode and "PreconditionFailed" not in put.stderr:
        raise SystemExit(f"could not publish runs/{a.run}.json: {put.stderr.strip()[-300:]}")
    existing = aws("s3", "cp", f"{public}/index.json", "-", region=pr, check=False)
    index = with_run(json.loads(existing.stdout) if existing.returncode == 0 and existing.stdout.strip() else None,
                     run, cells, meta)
    (work / "index.json").write_text(json.dumps(index, separators=(",", ":")))
    aws("s3", "cp", "--only-show-errors", "--content-type", "application/json", "--cache-control", "public, max-age=300",
        str(work / "index.json"), f"{public}/index.json", region=pr)
    # Every statement of every cell over time: history/TOPOLOGY/SUITE/SF.json, one file a cell, so the site charts a
    # statement across all the runs without fetching every run's file.
    for key, cell in cells.items():
        name = f"history/{key}.json"
        got = aws("s3", "cp", f"{public}/{name}", "-", region=pr, check=False)
        history = with_entry(json.loads(got.stdout) if got.returncode == 0 and got.stdout.strip() else None,
                             key, run, cell)
        local = work / "history" / f"{key}.json"
        local.parent.mkdir(parents=True, exist_ok=True)
        local.write_text(json.dumps(history, separators=(",", ":")))
        aws("s3", "cp", "--only-show-errors", "--content-type", "application/json", "--cache-control",
            "public, max-age=300", str(local), f"{public}/{name}", region=pr)
    # A copy beside the run's raw results, in the data bucket.
    aws("s3", "cp", "--only-show-errors", str(work / "run.json"), f"{run_s3(a)}/run.json", check=False)
    ok = sum(1 for p in phases.values() if p["outcome"].startswith("done"))
    print(f"published {len(cells)} cells of {a.run} ({ok}/2 topologies finished) to {prefix}/; "
          f"{len(index['runs'])} runs in the index")


def with_run(index, run, cells, meta):
    """index.json (None where there is none yet) with the run in it, in place of an earlier copy of it."""
    index = index or {"runs": []}
    summary = {k: v for k, v in run.items() if k not in ("cells", "bench_sha")}
    summary["cells"] = {key: {**{p: c[p] for p in ("cold", "warm", "cold_median", "cold_each") if p in c},
                              "errors": len(c["errors"])}
                        for key, c in cells.items()}
    index["runs"] = [r for r in index["runs"] if r["run"] != run["run"]] + [summary]
    index["runs"].sort(key=lambda r: (r.get("commit_date") or r["date"], r["date"]))
    index.update({
        "updated": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "lakeserve_repo": f"https://github.com/{CONFIG['lakeserve_repo']}",
        "bench_repo": f"https://github.com/{meta['BENCH_REPO']}",
        "releases": releases(),
        "topologies": {"single": "1 × m8gd.16xlarge, standalone (lakeserve start)",
                       "multi": "1 m8gd.xlarge coordinator + 4 × m8gd.4xlarge workers"},
        "timeout_s": CONFIG["timeout_s"],
    })
    return index


def with_entry(history, key, run, cell):
    """A cell's history (None where there is none yet) with the run's entry in it."""
    history = history or {"key": key, "runs": []}
    history["runs"] = [r for r in history["runs"] if r["run"] != run["run"]] + [history_entry(run, cell)]
    history["runs"].sort(key=lambda r: (r.get("commit_date") or r["date"], r["date"]))
    return history


def publish_to(out, prefix, run, cells, work):
    """publish --to: the run, the index and the histories under out, from what PUBLIC_URL serves and the run."""
    import urllib.request

    def get(name):
        try:
            with urllib.request.urlopen(f"{PUBLIC_URL}/{prefix}/{name}", timeout=60) as r:
                return json.loads(r.read())
        except Exception:  # noqa: BLE001 (nothing published yet)
            return None

    def put(name, doc):
        path = out / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(doc, separators=(",", ":")))

    meta = json.loads((work / "meta.json").read_text())
    put(f"runs/{run['run']}.json", run)
    index = with_run(get("index.json"), run, cells, meta)
    # The runs the index names, so that the page shows each against the run before it.
    for r in index["runs"]:
        if r["run"] != run["run"] and not (out / "runs" / f"{r['run']}.json").exists():
            doc = get(f"runs/{r['run']}.json")
            if doc:
                put(f"runs/{r['run']}.json", doc)
    put("index.json", index)
    for key, cell in cells.items():
        put(f"history/{key}.json", with_entry(get(f"history/{key}.json"), key, run, cell))
    # The other cells' histories as published (SF 1000 for a daily run).
    for key in {k for r in index["runs"] for k in r["cells"]} - set(cells):
        doc = get(f"history/{key}.json")
        if doc:
            put(f"history/{key}.json", doc)
    print(f"wrote {len(cells)} cells of {run['run']} and {len(index['runs'])} runs in the index under {out}")


def import_release(a):
    """A release's published results as a run: raw results per topology as the client uploads them, then publish."""
    sys.path.insert(0, str(ROOT / "harness"))
    import glob
    import results
    files = sorted(glob.glob(str(ROOT / a.results)))
    if not files:
        raise SystemExit(f"no results match {a.results}")
    tag = a.tag if a.tag.startswith("v") else "v" + a.tag
    jobs = []
    run = f"{a.date[:10].replace('-', '')}-{tag}-release"
    for f in files:
        # results/statements/DATE-SUITE-sfSF-TARGET.csv, or a raw run, SUITE-sfSF-TARGET.jsonl
        name = pathlib.Path(f).name.split(".")[0]
        suite, sf, target = re.match(r"(?:\d{4}-\d{2}-\d{2}-)?(\w+)-sf(\d+)-(ls-single|ls-4w)$", name).groups()
        topology = {v: k for k, v in TARGET.items()}[target]
        records = [r for r in results.load(f) if r.get("q")]
        out = WORK / run / topology / f"{suite}-sf{sf}-{target}.jsonl"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text("".join(json.dumps({**r, "suite": suite, "sf": int(sf)}) + "\n" for r in records))
        (out.parent / "outcome.txt").write_text("done\n")
        types = CONFIG["hosts"][topology]
        (out.parent / "hosts.json").write_text(json.dumps({"types": {k: v for k, v in types.items() if k != "workers"}}))
        if f"{suite}:{sf}" not in jobs:
            jobs.append(f"{suite}:{sf}")
    bench_sha = sh("git", "-C", str(ROOT), "rev-parse", "HEAD").stdout.strip()
    created = a.measured or a.date
    meta = {"RUN": run, "PLAN": "weekly" if any(j.endswith(":1000") for j in jobs) else "daily", "JOBS": " ".join(jobs),
            "LS_SHA": a.sha or "", "LS_REF": tag, "BENCH_SHA": bench_sha,
            "BENCH_REPO": os.environ.get("GITHUB_REPOSITORY", "contrastdata/lakeserve-benchmarks"),
            "created": created, "COMMIT_DATE": a.date,
            "SUBJECT": a.subject or f"Release {tag[1:]}"}
    (WORK / run / "meta.json").write_text(json.dumps(meta))
    print(f"{run}: {len(files)} results files, jobs {meta['JOBS']}")
    a.run = run
    publish(a)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("prepare")
    p.add_argument("--run", required=True)
    p.add_argument("--sha", required=True)
    p.add_argument("--ref")
    p.add_argument("--plan", required=True, choices=sorted(CONFIG["plans"]))
    p = sub.add_parser("phase")
    p.add_argument("--run", required=True)
    p.add_argument("--topology", required=True, choices=["single", "multi"])
    p.add_argument("--plan", required=True, choices=sorted(CONFIG["plans"]))
    sub.add_parser("terminate").add_argument("--run", required=True)
    p = sub.add_parser("publish")
    p.add_argument("--run", required=True)
    p.add_argument("--to", help="a directory to write the files to instead of the public bucket (publish's docstring)")
    p = sub.add_parser("import")
    p.add_argument("--tag", required=True)
    p.add_argument("--date", required=True, help="the release's date, ISO 8601: where the run is placed")
    p.add_argument("--results", required=True, help="glob, from the repository root, of the release's results CSVs")
    p.add_argument("--sha", help="the release's commit, where the public history has it")
    p.add_argument("--measured", help="when the results were measured, ISO 8601 (by default --date)")
    p.add_argument("--subject", help="what the run is, shown beside it")
    a = ap.parse_args()
    {"prepare": prepare, "phase": phase, "terminate": terminate, "publish": publish, "import": import_release}[a.cmd](a)


if __name__ == "__main__":
    main()
