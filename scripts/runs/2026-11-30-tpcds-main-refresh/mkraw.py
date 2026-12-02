"""mkraw.py DATA OUT: raw files for the record. OUT/2026-11-30-tpcds-main-refresh.jsonl holds every ladder and repeat
record (field run = file name); OUT/2026-11-30-tpcds-main-refresh-perq.csv has the columns of the 2026-11-29 candidate perq
CSV, workers=4, with the cand_* columns holding this run (main 4de1fb93 + DataFusion 540b93a4) and the reference columns
(pubfix1_*, cffix1_*, cfmain_*) copied from that CSV."""
import collections, csv, glob, json, os, pathlib, statistics, sys
D, O = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2])
RAW = pathlib.Path(os.environ["RAW_DIR"])
O.mkdir(parents=True, exist_ok=True)
with open(O / "2026-11-30-tpcds-main-refresh.jsonl", "w") as out:
    for f in sorted(glob.glob(str(D / "runs/lakeserve-sf*.jsonl"))):
        run = os.path.basename(f)[:-6]
        for l in open(f):
            r = json.loads(l); r["run"] = run; out.write(json.dumps(r) + "\n")
ref = {}
for r in csv.DictReader(open(RAW / "2026-11-29-tpcds-candidate-ladder-perq.csv", newline="")):
    if r["workers"] == "4": ref[(r["sf"].lstrip("sf").lstrip("f"), r["q"])] = r
cols = ["sf", "workers", "q", "ch94", "cand_s3cold", "cand_warm", "cand_nvmecold", "cand_warmnoreuse", "pubfix1_cold", "pubfix1_warm",
        "cffix1_s3cold", "cffix1_warm", "cffix1_nvmecold", "cfmain_s3cold", "cfmain_warm", "cfmain_nvmecold"]
with open(O / "2026-11-30-tpcds-main-refresh-perq.csv", "w", newline="") as fh:
    w = csv.writer(fh); w.writerow(cols)
    for sf in ("100", "1000"):
        vals = {}
        for tag, ph in (("s3cold", "cold"), ("warm", "warm"), ("nvmecold", "cold"), ("warmnoreuse", "warm")):
            d = collections.defaultdict(list)
            for l in open(D / f"runs/lakeserve-sf{sf}-main-w4-{tag}.jsonl"):
                r = json.loads(l)
                if r["seed"] == "qual" and "error" not in r: d[r["q"]].append(r["s"])
            vals[tag] = {q: (statistics.median(v) if ph == "warm" else v[0]) for q, v in d.items()}
        for q in sorted(vals["warm"]):
            rr = ref[(sf, q)]
            w.writerow([sf, 4, q, rr["ch94"]] + ["%.4f" % vals[t][q] for t in ("s3cold", "warm", "nvmecold", "warmnoreuse")] + [rr[c] for c in cols[8:]])
print(sum(1 for _ in open(O / "2026-11-30-tpcds-main-refresh.jsonl")), "jsonl rows")
