#!/bin/sh
# No spec ids (R1, P2, Q5, ...) in the lines this cycle adds under src/ and tests/.
#
# It scans added lines only, not whole files: main already carries one such id in a comment
# (tests/test_field_tools.py, "GOAL R3 and Q5"), which this cycle doesn't touch, so a
# whole-tree `git grep` is red on the base itself. The base is the merge-base with
# origin/main, or GATE_BASE when set (squash-safe: no branch commit is named).
# It reads the working tree against that base, so stage new files before running it.
#
# Footprint: one git and one perl process, a few MB. Log: .local/verify/no-spec-ids.log.
# Run from the worktree root: sh spec/field-unit-clear/verify/no-spec-ids.sh

main() {
    base="${GATE_BASE:-$(git merge-base HEAD origin/main)}" || return 2
    [ -n "$base" ] || { echo "no-spec-ids: no base" >&2; return 2; }
    mkdir -p .local/verify
    log=.local/verify/no-spec-ids.log
    git diff -U0 --no-color --no-ext-diff "$base" -- src tests \
        | perl -ne 'next if m{^\+\+\+ (?:[ab]/|/dev/null)}; print if /^\+/ && /\b[RPQ][0-9]+\b/' \
        > "$log"
    if [ -s "$log" ]; then
        echo "no-spec-ids: spec ids in added lines (base ${base}):" >&2
        cat "$log" >&2
        return 1
    fi
    echo "ok no-spec-ids (base ${base})"
}

main "$@"; exit $?
