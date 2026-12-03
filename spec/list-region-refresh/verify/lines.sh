#!/bin/sh
# The size check: production lines under src/ in the index are no more than at the cycle's base.
# The vendored scripts are excluded by exact path; tests, goldens and spec are outside src/.
# The base is GATE_BASE, else where this branch left origin/main (squash-safe: no branch commit
# is named). Runs from the repo root whatever the caller's directory.
# Footprint: two git processes, a few MB; no servers.
VENDORED="src/cairn/web/static/js/htmx.min.js src/cairn/web/static/js/Sortable.min.js src/cairn/web/static/js/idiomorph-ext.min.js"
main() {
  cd "$(git rev-parse --show-toplevel)" || return 2
  base=${GATE_BASE:-$(git merge-base HEAD origin/main)}
  git rev-parse --verify --quiet "${base}^{commit}" >/dev/null || { echo "red: no base ($base)"; return 2; }
  set --
  for path in $VENDORED; do set -- "$@" ":(exclude)$path"; done
  stat=$(git diff --cached --numstat "$base" -- src "$@") || { echo "red: git diff failed"; return 2; }
  printf '%s\n' "$stat" | awk -v base="$base" '
    $1 != "-" && NF >= 3 { added += $1; removed += $2 }
    END {
      net = added - removed
      printf "src (vendored excluded) since %s: +%d -%d, net %+d\n", base, added, removed, net
      if (net > 0) { print "red: production lines grew"; exit 1 }
      print "ok lines"
    }'
}
main "$@"; exit $?
