#!/bin/sh
# Red when a spec R, P or Q id appears in src/ or tests/ (AGENTS.md § Conventions), and red when
# git itself fails, so an error can't pass as "no match". Reads the index: stage new files first.
# Footprint: one git process, a few MB. Runs from the repo root wherever it is called.
main() {
    top=$(git rev-parse --show-toplevel) || { echo "red no-spec-ids: not in a git tree"; return 2; }
    cd "$top" || return 2
    git grep -nIP '\b[RPQ][0-9]+\b' -- src tests
    status=$?
    case $status in
        0) echo "red no-spec-ids: spec ids above"; return 1 ;;
        1) echo "ok  no-spec-ids"; return 0 ;;
        *) echo "red no-spec-ids: git grep failed ($status)"; return 2 ;;
    esac
}
main "$@"; exit $?
