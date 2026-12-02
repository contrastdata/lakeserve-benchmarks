#!/bin/bash
# gen.sh SF: TPC-DS dsdgen -> Parquet (DuckDB) -> s3://${BENCH_BUCKET}/tpcds-bench/parquet/sfSF/
# Environment: BENCH_BUCKET (required), BENCH_REGION (default us-west-2). Host setup: datagen-ud.sh.
# tpcds-kit is pinned to TPCDS_KIT_COMMIT. The published data was generated from the kit's HEAD at the time,
# which has been this commit since 2020-03-11 (the run did not record the commit).
set -euo pipefail
SF=$1; N=$(nproc); R=/mnt/nvme/raw/sf$SF; P=/mnt/nvme/pq/sf$SF; K=/mnt/nvme/tpcds-kit/tools
S3=s3://${BENCH_BUCKET}/tpcds-bench/parquet/sf$SF
export AWS_REGION=${BENCH_REGION:-us-west-2}
TPCDS_KIT_COMMIT=5a3a81796992b725c2a8b216767e142609966752
log() { echo "[$(date -u +%FT%TZ)] $*"; }
if [ ! -x $K/dsdgen ]; then
  cd /mnt/nvme && [ -d tpcds-kit ] || git clone -q https://github.com/gregrahn/tpcds-kit.git
  git -C /mnt/nvme/tpcds-kit checkout -q $TPCDS_KIT_COMMIT
  cd $K && make -s OS=LINUX CFLAGS='-g -Wall -fcommon -DLINUX -D_FILE_OFFSET_BITS=64 -DYYDEBUG' LDFLAGS='-lm' >/dev/null 2>&1 || make OS=LINUX CC='gcc -fcommon' >/dev/null
fi
if [ ! -f $R/.done ]; then
  rm -rf $R; mkdir -p $R; cd $K
  log "dsdgen sf$SF x$N"
  for i in $(seq 1 $N); do ./dsdgen -SCALE $SF -DIR $R -PARALLEL $N -CHILD $i -TERMINATE N -FORCE -QUIET Y & done; wait
  touch $R/.done; log "dsdgen done $(du -sh $R | cut -f1)"
fi
/mnt/nvme/venv/bin/python - $SF $R $P <<'PY'
import duckdb, glob, os, sys, time
sf, raw, out = sys.argv[1:4]
schema = duckdb.connect()
schema.execute("INSTALL tpcds; LOAD tpcds; CALL dsdgen(sf=0)")
tables = [t for (t,) in schema.execute("select table_name from information_schema.tables order by 1").fetchall()]
con = duckdb.connect(config={"memory_limit": "90GB", "temp_directory": "/mnt/nvme/duck-tmp", "preserve_insertion_order": False})
for t in tables:
    if os.path.exists(f"{out}/{t}/.done"):
        continue
    cols = schema.execute(f"select column_name, data_type from information_schema.columns where table_name='{t}' order by ordinal_position").fetchall()
    files = sorted(glob.glob(f"{raw}/{t}_[0-9]*_*.dat")) or sorted(glob.glob(f"{raw}/{t}.dat"))
    if not files:
        raise SystemExit(f"no files for {t}")
    spec = "{" + ", ".join(f"'{c}': '{d}'" for c, d in cols) + "}"
    names = ", ".join(c for c, _ in cols)
    os.system(f"rm -rf {out}/{t}")
    os.makedirs(f"{out}/{t}", exist_ok=True)
    start = time.time()
    con.execute(f"""COPY (SELECT {names} FROM read_csv({files!r}, delim='|', header=false, quote='', escape='', columns={spec}, nullstr=''))
                  TO '{out}/{t}' (FORMAT PARQUET, COMPRESSION ZSTD, PER_THREAD_OUTPUT true, FILE_SIZE_BYTES '256MB', ROW_GROUP_SIZE 1048576)""")
    n = con.execute(f"select count(*) from read_parquet('{out}/{t}/*.parquet')").fetchone()[0]
    open(f"{out}/{t}/.done", "w").write(str(n))
    print(f"{t}: {n} rows in {time.time()-start:.0f}s, {len(files)} input files", flush=True)
PY
log "parquet done $(du -sh $P | cut -f1); uploading"
/snap/bin/aws s3 sync --quiet --exclude '*.done' $P $S3
for d in $P/*/; do t=$(basename $d); echo "$t $(cat $d/.done)"; done > $P/rowcounts.txt
/snap/bin/aws s3 cp --quiet $P/rowcounts.txt $S3/rowcounts.txt
log "uploaded sf$SF"; touch $P/.uploaded
