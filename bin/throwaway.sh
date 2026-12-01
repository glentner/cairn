#!/usr/bin/env bash
# throwaway.sh <cmd...>: run <cmd...> against a disposable Cairn, built from this tree.
# AGENTS.md § Throwaway environment is the contract it keeps.
#
# Run from the repo (or a worktree) root. It:
#   - syncs this tree's uv environment, so `cairn` is the code in front of you;
#   - drops every inherited CAIRN_* variable, then points CAIRN_DATA and CAIRN_CONFIG into a fresh
#     temporary directory, in development mode with a throwaway secret, and removes it all on exit;
#   - runs the command inside that directory, with the repo's .venv/bin first on PATH.
# Inside, REPO_ROOT names the tree and CAIRN_DATA the empty data directory (run `cairn init`, or
# let `cairn serve` make it). The helper's own output goes to stderr; the command's exit status is
# passed through.
#
#   bin/throwaway.sh sh -c 'cairn init && cairn fixtures && cairn serve --port 8800'

set -euo pipefail

say() { printf 'throwaway: %s\n' "$*" >&2; }

[[ $# -gt 0 ]] || { say 'usage: bin/throwaway.sh <cmd...>'; exit 2; }
[[ -f pyproject.toml && -f bin/throwaway.sh && -d src/cairn ]] || {
  say 'run from the repo or worktree root'
  exit 2
}

REPO_ROOT=$(pwd -P)

STATE=$(mktemp -d "${TMPDIR:-/tmp}/cairn-throwaway.XXXXXX")
cleanup() { rm -rf "$STATE"; }  # the one place this repo deletes with rm: its own mktemp
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

say "syncing $REPO_ROOT"
uv sync --locked --quiet --project "$REPO_ROOT" >&2

while IFS= read -r name; do unset "$name"; done < <(env | sed -n 's/^\(CAIRN_[A-Za-z0-9_]*\)=.*/\1/p')

export REPO_ROOT
export CAIRN_MODE=development
export CAIRN_DATA="$STATE/data"
export CAIRN_CONFIG="$STATE/cairn.toml"  # never read: no such file, so no stray cairn.toml applies
export CAIRN_SECRET="throwaway-$(od -An -N16 -tx1 /dev/urandom | tr -d ' \n')"
export PATH="$REPO_ROOT/.venv/bin:$PATH"

say "state in $STATE"
cd "$STATE"
set +e
"$@"
status=$?
set -e
say "exit $status; removing $STATE"
exit "$status"
