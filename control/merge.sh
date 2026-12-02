#!/usr/bin/env bash
# Merges a branch into the main line once CI passed on its head, as a fast-forward.
# Usage: merge.sh REPO BRANCH   (the main line is `main`, or `lakeserve` in the DataFusion fork)
set -euo pipefail
repo=$1 branch=$2
git=(git -C "/srv/git/$repo.git")
main=main; [ "$repo" = datafusion ] && main=lakeserve
sha=$("${git[@]}" rev-parse --verify "refs/heads/$branch")
status=$(cat "/srv/ci/results/$repo/$sha.status" 2> /dev/null || echo pending)
if [ "$status" != pass ]; then
  echo "CI has not passed on $branch ($sha): $status" >&2
  exit 1
fi
if ! "${git[@]}" merge-base --is-ancestor "refs/heads/$main" "$sha"; then
  echo "$branch does not contain $main; rebase it on $main first" >&2
  exit 1
fi
"${git[@]}" update-ref "refs/heads/$main" "$sha"
echo "$repo $main -> $sha"
