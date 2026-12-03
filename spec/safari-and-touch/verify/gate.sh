#!/bin/sh
# Gate for safari-and-touch. Run from the worktree root:
#   sh spec/safari-and-touch/verify/gate.sh static          ruff, format, no spec ids in added tests/ lines, pytest
#   sh spec/safari-and-touch/verify/gate.sh smoke ENGINE N  the full smoke in ENGINE: its engine line, all N steps PASS,
#                                                           and the lines the phase expects in that engine (SMOKE_EXPECT,
#                                                           a |-separated list of fixed strings, optional)
#   sh spec/safari-and-touch/verify/gate.sh files           the CI job, docs/iphone.md and its link, AGENTS.md
#   sh spec/safari-and-touch/verify/gate.sh p1|p2           the phase's modes in order (see TECH.md)
# The smoke binds the shared ports 8791-8806: set SMOKE_WRAP to the host's smoke lock command, and
# run the smoke modes alone. Footprint: one pytest or one smoke (a browser and a server) at a time.
# Base: ${GATE_BASE:-merge-base of HEAD and origin/main}, so it survives the squash; branch-only
# without GATE_BASE. Logs: .local/safari-and-touch/gate-<mode>[-<engine>].log (git-ignored, kept).

static() {
    uv run ruff check . >>"$log" 2>&1 || fail "ruff check"
    uv run ruff format --check . >>"$log" 2>&1 || fail "ruff format"
    say "ok ruff"
    added=$(git diff "$base" -- tests/ | grep '^+' | grep -v '^+++' || true)
    ids=$(printf '%s\n' "$added" | grep -nE '(^|[^[:alnum:]_])[RPQ][0-9]+([^[:alnum:]_]|$)' || true)
    test -z "$ids" || fail "spec ids in added tests/ lines: $ids"
    git diff --quiet "$base" -- src/ || fail "src/ differs from base $base"
    say "ok no spec ids added; src/ untouched"
    uv run pytest -p no:cacheprovider -q --junitxml=.local/safari-and-touch/pytest.xml >>"$log" 2>&1 \
        || fail "pytest (see $log)"
    grep -q 'failures="0"' .local/safari-and-touch/pytest.xml || fail "junit failures"
    grep -q 'errors="0"' .local/safari-and-touch/pytest.xml || fail "junit errors"
    say "ok pytest: $(grep -o 'tests="[0-9]*"' .local/safari-and-touch/pytest.xml | head -1)"
}

smoke() {
    engine=$1 steps=$2
    out=.local/safari-and-touch/gate-smoke-$engine.out
    # shellcheck disable=SC2086
    ${SMOKE_WRAP:-} uv run python -m tests.browser.smoke --engine "$engine" >"$out" 2>&1
    status=$?
    cat "$out" >>"$log"
    [ "$status" -eq 0 ] || fail "smoke in $engine exited $status (see $out)"
    grep -q "^engine: $engine " "$out" || fail "no 'engine: $engine' line"
    grep -qx "smoke: all $steps steps passed" "$out" || fail "not 'smoke: all $steps steps passed'"
    test "$(grep -c '^PASS ' "$out")" -eq "$steps" || fail "PASS lines aren't $steps"
    ! grep -q '^\(FAIL\|SKIP\) ' "$out" || fail "a FAIL or SKIP line"
    if [ "$engine" = chromium ]; then
        ! grep -qE '(skip|instead|known) [^:]*\(chromium\)' "$out" || fail "a check made differently in Chromium"
    fi
    printf '%s\n' "${SMOKE_EXPECT:-}" | tr '|' '\n' | while IFS= read -r want; do
        [ -z "$want" ] || grep -qF -- "$want" "$out" || { say "FAIL missing in $engine: $want"; exit 1; }
    done || exit 1
    say "ok smoke $engine: all $steps steps, $(grep -c '' "$out") lines"
}

files() {
    uv run --no-project --with pyyaml python -I - .github/workflows/ci.yml >>"$log" 2>&1 <<'PY' || fail "ci.yml (see $log)"
import sys, yaml
jobs = yaml.safe_load(open(sys.argv[1]))["jobs"]
chromium, webkit = jobs["smoke"], jobs["smoke-webkit"]
runs = lambda job: [s.get("run", "") for s in job["steps"]]
assert any("install --with-deps --only-shell chromium" in r for r in runs(chromium)), runs(chromium)
assert any(r.startswith("uv run python -m tests.browser.smoke") and "--engine" not in r for r in runs(chromium))
assert any("playwright install --with-deps webkit" in r for r in runs(webkit)), runs(webkit)
assert any("tests.browser.smoke --engine webkit" in r for r in runs(webkit)), runs(webkit)
assert webkit["timeout-minutes"] <= 13 and not webkit.get("continue-on-error"), webkit
assert not any(s.get("continue-on-error") for s in webkit["steps"] if "smoke" in s.get("run", ""))
halves = webkit.get("strategy", {}).get("matrix", {}).get("steps", ["1-25"])
covered = sorted(n for h in halves for n in range(int(h.split("-")[0]), int(h.split("-")[1]) + 1))
assert covered == list(range(1, 26)), f"the WebKit halves cover {covered}, not steps 1-25 once"
assert all("--steps ${{ matrix.steps }}" in r for r in runs(webkit) if "tests.browser.smoke" in r)
print("ci.yml: smoke and smoke-webkit as planned")
PY
    say "ok ci.yml"
    test -f docs/iphone.md || fail "no docs/iphone.md"
    grep -q '](iphone.md)' docs/deploy.md || fail "docs/deploy.md doesn't link iphone.md"
    for want in 'Add to Home Screen' 'offline' 'grip' 'keyboard'; do
        grep -qi -- "$want" docs/iphone.md || fail "docs/iphone.md doesn't mention '$want'"
    done
    ! grep -nE '@[a-z0-9.-]+\.(com|edu|net|io)|https?://[a-z]' docs/iphone.md || fail "a real address in docs/iphone.md"
    grep -q 'smoke-webkit\|Browser smoke (§5), WebKit' AGENTS.md || fail "AGENTS.md's ci row doesn't name the WebKit job"
    grep -q 'tests.browser.smoke --engine webkit' AGENTS.md || fail "AGENTS.md Commands lack the WebKit smoke"
    grep -q '8791–8806' AGENTS.md || fail "AGENTS.md ports aren't 8791–8806"
    say "ok docs and AGENTS.md"
}

main() {
    set -u
    mode=${1:?usage: gate.sh static|smoke ENGINE N|files|p1|p2}
    mkdir -p .local/safari-and-touch
    log=.local/safari-and-touch/gate-$mode${2:+-$2}.log
    : >"$log"
    say() { printf '%s\n' "$*" | tee -a "$log"; }
    fail() { say "FAIL $*"; exit 1; }
    base=${GATE_BASE:-}
    if [ -z "$base" ]; then
        base=$(git merge-base HEAD origin/main) || fail "no merge-base with origin/main"
        [ "$base" != "$(git rev-parse HEAD)" ] || fail "HEAD is the base: run on the branch, or set GATE_BASE"
    fi
    known='known drag-scrolled (webkit): issues/safari-drag-scrolls-back.md'
    webkit="$known|skip results scroll inside @phone (webkit)|skip touch drag (webkit)"
    webkit="$webkit|skip swipe scrolls the list (webkit)|instead chevron focus (webkit)"
    webkit="$webkit|instead pages by scroll @phone (webkit)|instead service worker (webkit)"
    webkit="$webkit|touch-drag|PASS 25  2 touch checks"
    chromium='touch-drag|PASS 25  2 touch checks|home-screen icon'
    case $mode in
    static) static ;;
    smoke) smoke "${2:?engine}" "${3:?steps}" ;;
    files) files ;;
    p1)
        static
        SMOKE_EXPECT="$chromium" smoke chromium 25
        SMOKE_EXPECT="$webkit" smoke webkit 25
        ;;
    p2)
        static
        files
        SMOKE_EXPECT="$chromium" smoke chromium 25
        SMOKE_EXPECT="$webkit" smoke webkit 25
        ;;
    *) fail "unknown mode $mode" ;;
    esac
    say "ok $mode"
}
main "$@"; exit $?
