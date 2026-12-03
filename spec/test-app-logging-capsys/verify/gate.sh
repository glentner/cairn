#!/bin/sh
# Gate for test-app-logging-capsys. Run from the worktree root: sh spec/test-app-logging-capsys/verify/gate.sh p1|p2
#   p1  static checks, src/ untouched, the isolation tests after a file that starts apps under capsys
#   p2  p1's static checks, the workarounds gone, AGENTS.md's suite time, the full suite
# Footprint: one pytest process at a time (~1 GB peak in the full suite); no servers, no ports.
# Base: ${GATE_BASE:-merge-base of HEAD and origin/main}, so it survives the squash. Branch-only
# without GATE_BASE: on main after landing the merge-base is HEAD, and the gate refuses to run.
# Log: .local/test-app-logging-capsys/gate-<mode>.log (git-ignored, kept).

main() {
    set -eu
    mode=${1:?usage: gate.sh p1|p2}
    mkdir -p .local/test-app-logging-capsys
    log=.local/test-app-logging-capsys/gate-$mode.log
    : > "$log"
    say() { printf '%s\n' "$*" | tee -a "$log"; }
    fail() { say "FAIL $*"; exit 1; }

    base=${GATE_BASE:-}
    if [ -z "$base" ]; then
        base=$(git merge-base HEAD origin/main) || fail "no merge-base with origin/main"
        [ "$base" != "$(git rev-parse HEAD)" ] || fail "HEAD is the base: run on the branch, or set GATE_BASE"
    fi

    uv run ruff check . >>"$log" 2>&1 || fail "ruff check"
    uv run ruff format --check . >>"$log" 2>&1 || fail "ruff format"
    say "ok ruff"

    git diff --quiet "$base" -- src/ || fail "src/ differs from base $base"
    test -z "$(git ls-files --others --exclude-standard src/)" || fail "untracked files under src/"
    say "ok src/ untouched"

    grep -q 'litestar\.app\.LoggingConfig' tests/conftest.py || fail "conftest's docstring doesn't name the Litestar name it patches"
    grep -q 'setattr(litestar\.app, "LoggingConfig"' tests/conftest.py || fail "conftest doesn't patch litestar.app.LoggingConfig"
    say "ok conftest names and patches litestar.app.LoggingConfig"

    case $mode in
    p1)
        uv run pytest -p no:cacheprovider -q --junitxml=.local/test-app-logging-capsys/p1.xml \
            tests/test_bucket.py tests/test_isolation.py >>"$log" 2>&1 || fail "pytest (see $log)"
        grep -q 'failures="0"' .local/test-app-logging-capsys/p1.xml || fail "junit failures"
        grep -q 'errors="0"' .local/test-app-logging-capsys/p1.xml || fail "junit errors"
        say "ok isolation after bucket: $(grep -o 'tests="[0-9]*"' .local/test-app-logging-capsys/p1.xml | head -1)"
        ;;
    p2)
        # The objects a workaround reaches, in any test but the fixtures' home and their own tests.
        hits=$(git grep --untracked -n -E 'Application\.exceptions|exceptions"|\.handlers([^_[:alnum:]]|$)|"handlers"|dictConfig|basicConfig|LoggingConfig|caplog\.handler|(add|remove)Handler|No capsys here' \
            -- tests/ ':!tests/conftest.py' ':!tests/test_isolation.py' || true)
        test -z "$hits" || fail "a test saves, restores or re-attaches process state itself: $hits"
        say "ok no workarounds outside tests/conftest.py"

        grep -E '^uv run pytest +# the suite \(~3½ min\)' AGENTS.md >/dev/null || fail "AGENTS.md suite line"
        ! grep -q '~30 s' AGENTS.md || fail "AGENTS.md still says ~30 s"
        say "ok AGENTS.md suite time"

        uv run pytest -p no:cacheprovider -q --junitxml=.local/test-app-logging-capsys/p2.xml \
            >>"$log" 2>&1 || fail "full suite (see $log)"
        grep -q 'failures="0"' .local/test-app-logging-capsys/p2.xml || fail "junit failures"
        grep -q 'errors="0"' .local/test-app-logging-capsys/p2.xml || fail "junit errors"
        say "ok full suite: $(grep -o 'tests="[0-9]*"' .local/test-app-logging-capsys/p2.xml | head -1) $(grep -o 'time="[0-9.]*"' .local/test-app-logging-capsys/p2.xml | head -1)"
        ;;
    *) fail "unknown mode $mode" ;;
    esac
    say "EXIT 0"
}

main "$@"; exit $?
