"""repan.py FILE...: alternating repeats. Per statement and build: median over every pass but pass 0 of every session
(pass 0 follows the restart a binary switch makes). Ratios against pub (the published 2026-11-29 build) and against main."""
import collections, json, statistics, sys
d = collections.defaultdict(list); sess = collections.defaultdict(list)
for f in sys.argv[1:]:
    for l in open(f):
        r = json.loads(l)
        if "error" in r: print("ERR", r["q"], r["config"], r["error"][:100]); continue
        b = r["config"].split("-")[1]; rnd = r["config"].split("-")[2]
        if r["pass"] == 0: continue
        d[(r["sf"], r["q"], b)].append(r["s"]); sess[(r["sf"], r["q"], b, rnd)].append(r["s"])
builds = [b for b in ("main", "pub", "no119", "no103") if any(k[2] == b for k in d)]
keys = sorted({k[:2] for k in d}, key=lambda k: (-k[0], k[1]))
print("| SF | q | " + " | ".join(f"{b} median (n)" for b in builds) + " | main/pub | " + " | ".join(f"{b}/main" for b in builds if b not in ("main", "pub")) + " | session medians main; pub |")
print("|---|---|" + "--:|" * (len(builds) + 1 + len([b for b in builds if b not in ("main", "pub")])) + "---|")
for k in keys:
    m = {b: statistics.median(d[k + (b,)]) for b in builds if d.get(k + (b,))}
    sm = lambda b: ", ".join(f"{statistics.median(v):.2f}" for kk, v in sorted(sess.items()) if kk[:3] == k + (b,))
    print(f"| {k[0]} | {k[1]} | " + " | ".join(f"{m[b]:.3f} ({len(d[k + (b,)])})" for b in builds) + f" | {m['main']/m['pub']:.3f} | " + " | ".join(f"{m[b]/m['main']:.3f}" for b in builds if b not in ("main", "pub")) + f" | {sm('main')}; {sm('pub')} |")
