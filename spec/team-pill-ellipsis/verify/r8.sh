#!/bin/sh
# R8: a pill that fits looks as it does on the cycle's base. Runs pill_probe.py --short (every
# name short, so every pill fits) on a detached worktree of the base and on this tree, then
# compares every pill's x, y, width and height: exit 0 only when none moved by more than half a
# pixel, none is on one side only, and at least 100 were compared.
#
#     sh spec/team-pill-ellipsis/verify/r8.sh        # from the cycle worktree's root
#
# The base is ${GATE_BASE:-$(git merge-base HEAD origin/main)}. Footprint: one `cairn serve` and
# one headless Chromium at a time, two runs in turn, about 300 MB and four minutes. Logs and both
# pills.json stay in .local/team-pill-ellipsis/r8/; the base worktree is removed at exit.
main() {
  set -eu
  here=$(pwd)
  probe="$here/spec/team-pill-ellipsis/verify/pill_probe.py"
  out="$here/.local/team-pill-ellipsis/r8"
  tree="$out/base-tree"
  base=${GATE_BASE:-$(git merge-base HEAD origin/main)}
  mkdir -p "$out"
  if [ -d "$tree" ]; then git worktree remove --force "$tree"; fi
  git worktree add --detach "$tree" "$base" > /dev/null
  trap 'git -C "$here" worktree remove --force "$tree"' EXIT
  echo "r8: base $base"
  (cd "$tree" && UV_PYTHON=3.14 uv run python -I "$probe" --short --port 9206 --out "$out/base") > "$out/base.log" 2>&1
  UV_PYTHON=3.14 uv run python -I "$probe" --short --port 9207 --out "$out/head" > "$out/head.log" 2>&1
  status=0
  uv run python -I "$probe" --compare "$out/base/pills.json" "$out/head/pills.json" \
    > "$out/compare.log" 2>&1 || status=$?
  cat "$out/compare.log"
  return "$status"
}
main "$@"; exit $?
