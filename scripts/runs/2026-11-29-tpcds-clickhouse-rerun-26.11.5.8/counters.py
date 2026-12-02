"""counters.py FILE...: S3 and cache traffic per timed pass from chcounters snapshots (after minus before)."""
import json, sys
K = ["S3GetObject", "S3ReadRequestsCount", "ReadBufferFromS3Bytes", "CachedReadBufferReadFromSourceBytes", "CachedReadBufferReadFromCacheBytes", "OSReadBytes"]
for f in sys.argv[1:]:
    recs = [json.loads(l) for l in open(f)]
    snaps = {r["label"]: r for r in recs}
    print(f)
    print("| pass | S3 GETs | S3 read req | S3 bytes (GB) | cache miss→S3 (GB) | from fs cache (GB) | OS read (GB) | fs cache after (GB) | page cache before (GB) | uptime before→after (s) |")
    print("|---|--:|--:|--:|--:|--:|--:|--:|--:|--:|")
    for ph in ["cold", "warm", "fuzz", "coldlocal"]:
        b, a = snaps.get(ph + "-before"), snaps.get(ph + "-after")
        if not b or not a:
            continue
        cb, ca = b.get("ch", {}), a.get("ch", {})
        d = {k: ca.get(k, 0) - (cb.get(k, 0) if ca.get("uptime_s", 0) >= cb.get("uptime_s", 0) else 0) for k in K}
        pc = next((x for x in b["host"] if x.startswith("Cached:")), "Cached: 0 kB").split()[1]
        print(f"| {ph} | {d['S3GetObject']:,} | {d['S3ReadRequestsCount']:,} | {d['ReadBufferFromS3Bytes']/1e9:.2f} | {d['CachedReadBufferReadFromSourceBytes']/1e9:.2f} | "
              f"{d['CachedReadBufferReadFromCacheBytes']/1e9:.2f} | {d['OSReadBytes']/1e9:.2f} | {ca.get('fs_cache_bytes', 0)/1e9:.1f} | {int(pc)/1e6:.1f} | {cb.get('uptime_s')}→{ca.get('uptime_s')} |")
