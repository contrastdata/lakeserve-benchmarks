# Sourced by the shell scripts that need the CI's hosts: exports each value of internal.env
# (beside this file, as the control host installs them, or in its parent) that the environment
# does not set already.
lakeserve_internal_env() {
  local here file line
  here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
  for file in "$here/internal.env" "$here/../internal.env"; do
    [ -f "$file" ] && break
  done
  if [ ! -f "$file" ]; then
    echo "internal.env not found beside $here or in its parent" >&2
    return 1
  fi
  while IFS= read -r line || [ -n "$line" ]; do
    [[ $line =~ ^([A-Z][A-Z0-9_]*)=(.*)$ ]] || continue
    [[ -v ${BASH_REMATCH[1]} ]] || export "${BASH_REMATCH[1]}=${BASH_REMATCH[2]}"
  done < "$file"
}
lakeserve_internal_env
