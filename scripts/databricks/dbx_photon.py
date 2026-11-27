import json, glob
for f in sorted(glob.glob("runs-dbx/history-sf*-*.jsonl")):
    task = ph = n = low = 0
    lows = []
    for l in open(f):
        q = json.loads(l); m = q.get("metrics", {})
        t, p = m.get("task_total_time_ms", 0), m.get("photon_total_time_ms", 0)
        if t < 1000: continue
        n += 1; task += t; ph += p
        if p / t < 0.8: low += 1; lows.append(round(p / t, 2))
    print(f, "statements", n, "photon share of task time %.1f%%" % (100 * ph / max(task, 1)), "statements under 80%:", low, sorted(lows)[:5])
