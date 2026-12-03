"""timeouts.py RAW.jsonl warm-list | record-skipped PASSES: the statements of a run's cold pass that timed out.

  warm-list STATEMENTS     prints the comma-separated statements to run warm: STATEMENTS without those that timed out
                           cold (they would time out again)
  record-skipped PASSES    appends, for each warm pass, a timed-out record for each statement that timed out cold, so
                           the run holds every statement of every pass
"""
import json
import sys
import time


def timed_out_cold(path):
    out = []
    for line in open(path):
        r = json.loads(line)
        err = (r.get("error") or "").lower()
        if r["phase"] == "cold" and ("timed out" in err or "timeout" in err):
            out.append(r["q"])
    return out


def main():
    path, cmd = sys.argv[1], sys.argv[2]
    skip = timed_out_cold(path)
    if cmd == "warm-list":
        print(",".join(q for q in sys.argv[3].split(",") if q not in skip))
    elif cmd == "record-skipped":
        base = json.loads(open(path).readline())
        with open(path, "a") as f:
            for i in range(int(sys.argv[3])):
                for q in skip:
                    r = {k: base[k] for k in ("engine", "suite", "config", "sf", "seed", "version")}
                    r.update({"q": q, "pass": i, "phase": "warm", "ts": time.time(), "s": 0.0,
                              "error": "timed out in the cold pass, not rerun warm"})
                    f.write(json.dumps(r) + "\n")


if __name__ == "__main__":
    main()
