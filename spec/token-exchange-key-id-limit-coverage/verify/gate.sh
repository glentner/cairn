#!/bin/sh
# The phase gate for token-exchange-key-id-limit-coverage. Run from the worktree root, after
# staging (code-build Step 6), as `sh spec/token-exchange-key-id-limit-coverage/verify/gate.sh MODE`.
#
# Modes, each usable alone:
#   scope   no spec ids in the lines added to src or tests; the diff against the base (renames
#           split) touches only tests/, spec/, this cycle's seed in issues/ and ROADMAP.md
#   plants  plants.py: a limit keyed on the key id, at 21, 1,000 and 1,000,000, turns the token
#           tests red; the unplanted copy passes
#   time    the tests this cycle adds take at most 5 s together, read from the junit file the
#           last `full` (or `suite`) run wrote
#   suite   the profile's verify: ruff, pytest (writing that junit file), the browser smoke
#   full    the tree is fully staged, then suite, scope, time and plants
#
# Footprint: one process tree at a time (pytest, or the smoke's Chromium); about 1 GB at peak.
# The base is ${GATE_BASE:-$(git merge-base HEAD origin/main)}, so a squash leaves it working.
# Logs and the junit file stay in .local/token-exchange-key-id-limit-coverage/ (git-excluded).

SLUG=token-exchange-key-id-limit-coverage
OUT=.local/$SLUG
JUNIT=$OUT/suite.xml
BUDGET=5.0

scope() {
    base=${GATE_BASE:-$(git merge-base HEAD origin/main)} || return 1
    # Only the lines this cycle adds: origin/main already carries one hit, in a comment that
    # landed with #7 (tests/test_field_tools.py), which this cycle doesn't own.
    hits=$(git diff --cached --no-renames -U0 "$base" -- src tests | grep '^+[^+]' \
        | grep -E '(^|[^[:alnum:]_])[RPQ][0-9]+([^[:alnum:]_]|$)')
    case $? in
        0) echo "$hits"; echo "FAIL scope: spec ids in the lines added to src or tests"; return 1 ;;
        1) ;;
        *) echo "FAIL scope: the spec-id scan itself failed"; return 1 ;;
    esac
    changed=$(git diff --cached --no-renames --name-only "$base") || return 1
    echo "$changed" | sed 's/^/  changed: /'
    bad=$(echo "$changed" | grep -vE "^(tests/|spec/|issues/$SLUG\\.md\$|ROADMAP\\.md\$)" | grep -v '^$')
    if [ -n "$bad" ]; then
        echo "FAIL scope: outside tests/, spec/, the seed and ROADMAP.md:"; echo "$bad"; return 1
    fi
    echo "ok scope"
}

added_time() {
    base=${GATE_BASE:-$(git merge-base HEAD origin/main)} || return 1
    [ -f "$JUNIT" ] || { echo "FAIL time: no $JUNIT; run the suite mode first"; return 1; }
    if [ "$(cat "$JUNIT.tree" 2>/dev/null)" != "$(git write-tree)" ]; then
        echo "FAIL time: $JUNIT was written for another tree; run the suite mode again"; return 1
    fi
    UV_PYTHON=3.14 uv run --no-project python -I - "$base" "$JUNIT" "$BUDGET" <<'EOF'
import re, subprocess, sys
import xml.etree.ElementTree as ET

base, junit, budget = sys.argv[1], sys.argv[2], float(sys.argv[3])
DEF = re.compile(r"^[ \t]*(?:async )?def (test_\w+)", re.M)  # a test in a class shows as missing


def names(paths, read):
    return {(p, n) for p in paths if p.endswith(".py") for n in DEF.findall(read(p))}


def git(*args):
    return subprocess.check_output(["git", *args], text=True)


before = names(git("ls-tree", "-r", "--name-only", base, "tests").split(),
               lambda p: git("show", f"{base}:{p}"))
after = names(git("ls-files", "tests").split(), lambda p: git("show", f":{p}"))
added = after - before
if not added:
    print("FAIL time: no added tests found"); sys.exit(1)
times = {}
for case in ET.parse(junit).getroot().iter("testcase"):
    path = case.get("classname", "").replace(".", "/") + ".py"
    name = case.get("name", "").split("[")[0]
    if (path, name) in added:
        times[(path, name)] = times.get((path, name), 0.0) + float(case.get("time", 0))
missing = added - times.keys()
for (path, name), t in sorted(times.items()):
    print(f"  {t:6.3f} s  {path}::{name}")
if missing:
    print(f"FAIL time: added tests not in the junit file: {sorted(missing)}"); sys.exit(1)
total = sum(times.values())
print(f"  {total:6.3f} s  in all, budget {budget} s")
sys.exit(0 if total <= budget else 1)
EOF
    status=$?
    [ $status -eq 0 ] && echo "ok time" || echo "FAIL time"
    return $status
}

suite() {
    git write-tree >"$JUNIT.tree" || return 1
    uv run ruff check . && uv run ruff format --check . \
        && uv run pytest --junitxml="$JUNIT" && uv run python -m tests.browser.smoke \
        && echo "ok suite"
}

staged() {
    # suite runs the working tree; scope, time and plants read the index. They must agree.
    untracked=$(git ls-files --others --exclude-standard -- src tests)
    if ! git diff --quiet || [ -n "$untracked" ]; then
        echo "FAIL staged: unstaged changes or untracked files in src/ or tests/; stage first"
        git diff --stat; echo "$untracked"; return 1
    fi
}

plants() {
    UV_PYTHON=3.14 uv run --no-project python -I "$PWD/spec/$SLUG/verify/plants.py"
}

main() {
    case "$1" in
        scope) scope ;;
        plants) plants ;;
        time) added_time ;;
        suite) suite ;;
        full) staged && suite && scope && added_time && plants && echo "ok full" ;;
        *) echo "usage: gate.sh scope|plants|time|suite|full" >&2; return 2 ;;
    esac
}

mkdir -p "$OUT"
{ main "$@"; echo $? >"$OUT/gate.status"; } 2>&1 | tee "$OUT/gate-${1:-none}.log"
exit "$(cat "$OUT/gate.status")"
