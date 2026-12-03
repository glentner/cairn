#!/bin/sh
# The phase gates of pane-rights-before-render. Run from the worktree root:
#   sh spec/pane-rights-before-render/verify/gate.sh p1|p2
# Footprint: one process tree at a time (ruff; pytest, about 1 GB; two probe runs in turn,
# under 300 MB each; then, in p2, the browser smoke under the shared smoke lock).
# Logs: .local/pane-rights-before-render/gate/<mode>-*.log, kept.

main() {
  mode=$1
  case "$mode" in p1 | p2) ;; *) echo "usage: gate.sh p1|p2" >&2; return 2 ;; esac
  here=spec/pane-rights-before-render/verify
  logs=.local/pane-rights-before-render/gate
  mkdir -p "$logs"
  uv run ruff check . && uv run ruff format --check . || return 1
  echo "ok ruff"
  if [ "$mode" = p1 ]; then
    uv run pytest -q -p no:cacheprovider > "$logs/p1-suite.log" 2>&1 || { tail -30 "$logs/p1-suite.log"; return 1; }
  else
    PYTHONPATH="$here" uv run pytest -q -p no:cacheprovider -p asks_plugin \
      --asks-out "$logs/p2-asks.json" > "$logs/p2-suite.log" 2>&1 || { tail -30 "$logs/p2-suite.log"; return 1; }
  fi
  tail -1 "$logs/$mode-suite.log"
  echo "ok suite"
  if [ "$mode" = p2 ]; then
    uv run python -I -c 'import json, sys; rows = json.load(open(sys.argv[1])); print(rows[:5]) if rows else None; sys.exit(1 if rows else 0)' \
      "$logs/p2-asks.json" || return 1
    echo "ok census-empty"
  fi
  uv run python -I "$here/pane_gate.py" > "$logs/$mode-probe.log" 2>&1
  status=$?
  cat "$logs/$mode-probe.log"
  [ "$status" -eq 0 ] || return 1
  if [ "$mode" = p2 ]; then
    lock="$(git rev-parse --path-format=absolute --git-common-dir)/../.local/foreman/smokelock.py"
    python3 "$lock" uv run python -m tests.browser.smoke > "$logs/p2-smoke.log" 2>&1 || { tail -30 "$logs/p2-smoke.log"; return 1; }
    tail -1 "$logs/p2-smoke.log"
    echo "ok smoke"
  fi
  echo "ok gate $mode"
}

main "$@"; exit $?
