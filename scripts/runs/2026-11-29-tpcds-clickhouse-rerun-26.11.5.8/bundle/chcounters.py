"""chcounters.py LABEL: one JSON line with ClickHouse S3/cache counters, filesystem cache size and the host's page cache."""
import json, os, subprocess, sys, time
import httpx
q = """SELECT event, value FROM system.events WHERE event LIKE 'S3%' OR event LIKE 'ReadBufferFromS3%' OR event LIKE 'CachedReadBuffer%'
OR event LIKE 'FilesystemCache%' OR event IN ('OSReadBytes','OSReadChars','ReadCompressedBytes','SelectedBytes','DiskReadElapsedMicroseconds')
UNION ALL SELECT 'fs_cache_bytes', toUInt64(sum(size)) FROM system.filesystem_cache
UNION ALL SELECT 'fs_cache_segments', count() FROM system.filesystem_cache
UNION ALL SELECT 'uptime_s', toUInt64(uptime())"""
rec = {"label": sys.argv[1], "ts": time.time(), "db": os.environ.get("CH_DATABASE")}
try:
    r = httpx.post(os.environ["CLICKHOUSE_URL"], params={"default_format": "JSONCompact"}, content=q.encode(), timeout=120).json()
    rec["ch"] = {k: int(v) for k, v in r["data"]}
    rec["version"] = httpx.post(os.environ["CLICKHOUSE_URL"], content=b"SELECT version()").text.strip()
except Exception as e:  # noqa: BLE001
    rec["ch_error"] = str(e)[:200]
ssh = ["ssh", "-i", os.path.expanduser("~/.ssh/tpcds-bench.pem"), "-o", "ConnectTimeout=10", f"ubuntu@{os.environ['CH_HOST']}",
       "grep -E '^(Cached|MemAvailable):' /proc/meminfo; sudo du -sb /mnt/nvme/clickhouse-cache 2>/dev/null | cut -f1; sudo du -sb /var/lib/clickhouse/store 2>/dev/null | cut -f1"]
rec["host"] = subprocess.run(ssh, capture_output=True, text=True, timeout=600).stdout.split("\n")
print(json.dumps(rec), flush=True)
