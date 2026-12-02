#!/usr/bin/env bash
# Downloads raw files of the raw-data release into raw/files/ and checks each against
# raw/MANIFEST.csv. With no arguments it fetches every file; otherwise the named assets.
#
# Usage: scripts/fetch-raw.sh [ASSET...]
# Environment: REPO (contrastdata/lakeserve-benchmarks), TAG (raw-2026-11). Uses the gh CLI when
# it is installed and signed in, and otherwise downloads the release's public URLs with curl.
set -euo pipefail

cd "$(dirname "$0")/.."
REPO=${REPO:-contrastdata/lakeserve-benchmarks}
TAG=${TAG:-raw-2026-11}
mkdir -p raw/files

want=("$@")
fetch() {
  local asset=$1
  if command -v gh >/dev/null && gh auth status >/dev/null 2>&1; then
    gh release download "$TAG" -R "$REPO" -p "$asset" -D raw/files --clobber
  else
    curl -fsSL -o "raw/files/$asset" "https://github.com/$REPO/releases/download/$TAG/$asset"
  fi
}

found=0
while IFS=, read -r asset bytes sha256 _; do
  [ "$asset" = asset ] && continue
  if [ ${#want[@]} -gt 0 ] && ! printf '%s\n' "${want[@]}" | grep -qxF "$asset"; then
    continue
  fi
  found=$((found + 1))
  if [ -f "raw/files/$asset" ] && echo "$sha256  raw/files/$asset" | sha256sum -c --status; then
    echo "have  $asset"
    continue
  fi
  fetch "$asset"
  if ! echo "$sha256  raw/files/$asset" | sha256sum -c --status; then
    echo "checksum mismatch: $asset" >&2
    exit 1
  fi
  echo "ok    $asset ($bytes bytes)"
done < raw/MANIFEST.csv

if [ ${#want[@]} -gt 0 ] && [ "$found" -ne ${#want[@]} ]; then
  echo "not in raw/MANIFEST.csv: some of ${want[*]}" >&2
  exit 1
fi
