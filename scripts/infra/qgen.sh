#!/bin/bash
# qgen.sh [OUT]: regenerates queries/dsqgen/ with tpcds-kit's dsqgen and compares the result with the committed copy.
#   OUT/qual/query_0.sql   the qualification parameters (-QUALIFY Y: templates in order 1..99)
#   OUT/<seed>/query_0.sql one stream per seed, -RNGSEED 11, 23, 37 and 59 (stream 0: templates in the stream's order)
# Then `python harness/qsplit.py OUT queries` writes the per-engine statements.
#
# The run did not record the dsqgen command line. What the repository shows: the files are dsqgen's query_0.sql
# (one stream, stream 0), netezza dialect (the 2026-11-26 SF100 record; `limit` syntax), the standard template set,
# qual in template order and the seeds in a permuted order. The flags below are the ones that produce that layout.
# Two things are inferred and checked only by the diff at the end:
#   - the scale argument: the same texts serve SF100 and SF1000, so QGEN_SCALE is passed only when set
#     (dsqgen's default otherwise);
#   - how the seed was passed: -RNGSEED.
# Environment: KIT (a tpcds-kit checkout; default /mnt/nvme/tpcds-kit, the one gen.sh builds), QGEN_SCALE.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
OUT=${1:-/tmp/dsqgen}
KIT=${KIT:-/mnt/nvme/tpcds-kit}
TPCDS_KIT_COMMIT=5a3a81796992b725c2a8b216767e142609966752
[ -d "$KIT" ] || git clone -q https://github.com/gregrahn/tpcds-kit.git "$KIT"
git -C "$KIT" checkout -q $TPCDS_KIT_COMMIT
[ -x "$KIT/tools/dsqgen" ] || (cd "$KIT/tools" && make -s OS=LINUX CC='gcc -fcommon' >/dev/null)
T=$KIT/query_templates
scale=(); [ -n "${QGEN_SCALE:-}" ] && scale=(-SCALE "$QGEN_SCALE")
gen() {
  local dir=$1; shift
  rm -rf "$OUT/$dir" && mkdir -p "$OUT/$dir"
  (cd "$KIT/tools" && ./dsqgen -DIRECTORY "$T" -INPUT "$T/templates.lst" -DIALECT netezza -OUTPUT_DIR "$OUT/$dir" \
    -VERBOSE N "${scale[@]}" "$@")
}
gen qual -QUALIFY Y
for seed in 11 23 37 59; do gen $seed -RNGSEED $seed; done
rc=0
for d in qual 11 23 37 59; do
  if cmp -s "$OUT/$d/query_0.sql" "$here/../../queries/dsqgen/$d/query_0.sql"; then echo "same  $d"; else echo "DIFFERS $d"; rc=1; fi
done
exit $rc
