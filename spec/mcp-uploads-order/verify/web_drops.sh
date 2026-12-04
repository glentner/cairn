#!/bin/sh
# The web's task drop is byte-for-byte the base's: run `web_drops.py` against the base tree's
# `src/` and against this tree's, and compare everything but the first line (the tree's path).
#
# Run from the worktree root:  sh spec/mcp-uploads-order/verify/web_drops.sh
# Base: ${GATE_BASE:-$(git merge-base HEAD origin/main)}; the drop's route and `db.tasks.move`
# are the same there as on the stacked branch this cycle starts from.
# `-P`, not `-I`: the base run needs PYTHONPATH, and `-P` still keeps this directory off sys.path.
# Footprint: two Python processes, one after the other, ~150 MB each, ~10 s each.
# Log and outputs: .local/mcp-uploads-order/gate-drops/ (kept).

main() {
  here=$(pwd)
  out="$here/.local/mcp-uploads-order/gate-drops"
  base=${GATE_BASE:-$(git merge-base HEAD origin/main)}
  mkdir -p "$out/base"
  git archive "$base" src | tar -x -C "$out/base" || return 1
  script="$here/spec/mcp-uploads-order/verify/web_drops.py"
  PYTHONPATH="$out/base/src" UV_PYTHON=3.14 uv run python -P "$script" >"$out/base.jsonl" 2>"$out/base.err" || return 1
  UV_PYTHON=3.14 uv run python -P "$script" >"$out/head.jsonl" 2>"$out/head.err" || return 1
  grep -q "base/src/cairn" "$out/base.jsonl" || { echo "base run did not import the base tree"; return 1; }
  grep -q "base/src/cairn" "$out/head.jsonl" && { echo "head run imported the base tree"; return 1; }
  grep -q "renumbered [1-9]" "$out/base.err" || { echo "the walk never renumbered"; return 1; }
  tail -n +2 "$out/base.jsonl" >"$out/base.cmp"
  tail -n +2 "$out/head.jsonl" >"$out/head.cmp"
  if cmp -s "$out/base.cmp" "$out/head.cmp"; then
    echo "ok web drops: $(wc -l <"$out/head.cmp" | tr -d ' ') lines alike, $(cat "$out/head.err")"
  else
    echo "web drops differ:"; diff "$out/base.cmp" "$out/head.cmp" | head -20; return 1
  fi
}
main "$@"; exit $?
