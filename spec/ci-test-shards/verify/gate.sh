#!/bin/sh
# The ci-test-shards gate, by mode. Run from the root of the tree under test (the cycle worktree,
# or a prototype of it); the script finds its own directory by $0, so a prototype runs this copy.
#
#   sh spec/ci-test-shards/verify/gate.sh MODE [MODE ...]
#
# Modes (each prints `ok <label>` or `FAIL <label>: why`; the script exits 1 on the first FAIL):
#   lint       ruff check . and ruff format --check .
#   unit       tests/test_shards.py alone; at least 20 junit test cases, failures+errors 0
#   shards     each of `uv run pytest --shard I/4`, I = 1..4, run one after another as CI's jobs
#              run them, with tests/shards.py as a plugin (PYTHONPATH=root, since the pytest
#              script doesn't put the root on sys.path) writing the node ids each ran; each
#              exits 0 with as many junit cases as ids; the four id sets are disjoint and their
#              union is exactly the whole suite's collected ids; prints each shard's wall time
#   same       without --shard the branch collects every node id the base collects, and the only
#              ones it adds are tests/test_shards.py's (R6); pyproject.toml and uv.lock unchanged
#   partition  `uv run python -m tests.shards` exits 0, prints `ok:` and four shard lines, and no
#              shard holds more than 75 s by the record (R7)
#   workflow   verify/workflow_check.py (the parsed ci.yml against the base's)
#   mutants    each mutant planted, confirmed planted, the partition check run and required to
#              exit non-zero with its own message, the tree restored and confirmed with cmp:
#                unnamed-dropped  a file the record doesn't name falls out of every shard
#                hook-drops       the --shard hook drops one recorded file's tests
#                hook-twice       the --shard hook keeps one file in every shard
#                matrix-short     ci.yml's matrix runs 1/4..3/4 only
#                matrix-wrong-n   ci.yml's matrix runs 1/4..3/4 and 4/5
#                off-by-one       shard I selects the files of shard I-1
#                extra-args       the tests job's pytest step gains `-k "not api"`
#                exclude          the tests job's matrix excludes 4/4
#              (a backup a stopped run left behind fails the mode first), plus a positive control: a new, unrecorded test file, after which the check still
#              passes and the file's tests are in exactly one shard
#   docs       AGENTS.md's literal lines (commands, the profile's ci row, the release gate, § 9)
#
# The base is $GATE_BASE, else `git merge-base HEAD origin/main`. Logs: .local/ci-test-shards/
# under the tree, kept. Footprint: one pytest process at a time (the shards mode about 4-5 min on
# the development machine, the others under 2 min); no ports of its own beyond what the suite binds.

main() {
    here=$(cd "$(dirname "$0")" && pwd)
    root=$(git rev-parse --show-toplevel) || return 1
    cd "$root" || return 1
    logs="$root/.local/ci-test-shards"
    mkdir -p "$logs"
    base=${GATE_BASE:-$(git merge-base HEAD origin/main)}
    for mode in "$@"; do
        echo "--- mode $mode (base $(echo "$base" | cut -c1-12))"
        "mode_$mode" || return 1
    done
    echo "ok all: $*"
}

ok() { echo "ok $1"; }
fail() { echo "FAIL $1: $2"; return 1; }

junit_count() {  # junit_count FILE -> "cases failures errors"
    # Test cases are the junit <testcase> elements, one per collected test; the suite's own
    # tests= also counts subtests, so it isn't used; a case with no classname (a module-level
    # skip) is not a collected test.
    uv run --no-project python -I -c '
import sys, xml.etree.ElementTree as E
r = E.parse(sys.argv[1]).getroot()
s = r if r.tag == "testsuite" else r.find("testsuite")
print(sum(1 for c in r.iter("testcase") if c.get("classname")), s.get("failures"), s.get("errors"))' "$1"
}

mode_lint() {
    uv run ruff check . > "$logs/gate-lint.log" 2>&1 || { cat "$logs/gate-lint.log"; fail lint "ruff check"; return 1; }
    uv run ruff format --check . >> "$logs/gate-lint.log" 2>&1 || { cat "$logs/gate-lint.log"; fail lint "ruff format"; return 1; }
    ok lint
}

mode_unit() {
    uv run pytest -p no:cacheprovider tests/test_shards.py --junitxml="$logs/unit.xml" > "$logs/gate-unit.log" 2>&1
    code=$?
    set -- $(junit_count "$logs/unit.xml")
    [ "$code" -eq 0 ] && [ "$1" -ge 20 ] && [ "$2" -eq 0 ] && [ "$3" -eq 0 ] \
        || { grep -m1 '^E ' "$logs/gate-unit.log"; fail unit "exit $code, cases=$1 failures=$2 errors=$3"; return 1; }
    ok "unit ($1 tests)"
}

mode_shards() {
    # Each shard runs with tests/shards.py as a plugin, which writes the node ids it ran; the
    # whole suite's are collected the same way. Sets, not counts, are compared.
    for i in 1 2 3 4; do
        start=$(date +%s)
        CAIRN_SHARDS_COLLECTED="$logs/shard-$i.ids" PYTHONPATH="$root" uv run pytest -p no:cacheprovider -p tests.shards \
            --shard "$i/4" --junitxml="$logs/shard-$i.xml" > "$logs/gate-shard-$i.log" 2>&1
        code=$?
        ids=$(wc -l < "$logs/shard-$i.ids" | tr -d ' ')
        set -- $(junit_count "$logs/shard-$i.xml")
        echo "shard $i/4: exit $code, cases=$1 failures=$2 errors=$3, ids $ids, wall $(( $(date +%s) - start )) s"
        [ "$code" -eq 0 ] && [ "$1" -gt 0 ] && [ "$1" -eq "$ids" ] \
            || { grep -m1 '^E ' "$logs/gate-shard-$i.log"; fail "shard $i/4" "exit $code, cases=$1, ids=$ids"; return 1; }
    done
    CAIRN_SHARDS_COLLECTED="$logs/suite.ids" PYTHONPATH="$root" uv run pytest -p no:cacheprovider -p tests.shards --collect-only > /dev/null 2>&1
    uv run --no-project python -I - "$logs" <<'EOF' || { fail shards "the shards' node ids are not the collection"; return 1; }
import sys
from collections import Counter
logs = sys.argv[1]
suite = open(f"{logs}/suite.ids").read().splitlines()
ran = Counter(i for k in range(1, 5) for i in open(f"{logs}/shard-{k}.ids").read().splitlines())
twice = [i for i, c in ran.items() if c > 1]
missing, extra = set(suite) - set(ran), set(ran) - set(suite)
print(f"suite {len(suite)} ids; shards {sum(ran.values())}, twice {len(twice)}, missing {len(missing)}, extra {len(extra)}")
sys.exit(0 if suite and not twice and not missing and not extra else 1)
EOF
    ok "shards (four shards ran every collected test once)"
}

mode_same() {
    scratch="$logs/base-tree-$base"  # kept, like every log here; made once per base
    [ -d "$scratch" ] || { mkdir -p "$scratch" && git archive "$base" tests pyproject.toml | tar -x -C "$scratch"; }
    (cd "$scratch" && "$root/.venv/bin/python" -m pytest --collect-only -q -o addopts= -p no:cacheprovider) \
        | sed '/^$/q' | grep '::' | sort > "$logs/same-base.txt"
    uv run pytest --collect-only -q -o addopts= -p no:cacheprovider | sed '/^$/q' | grep '::' | sort > "$logs/same-head.txt"
    lost=$(comm -23 "$logs/same-base.txt" "$logs/same-head.txt" | wc -l | tr -d ' ')
    added=$(comm -13 "$logs/same-base.txt" "$logs/same-head.txt" | grep -v -c '^tests/test_shards.py::')
    echo "base $(wc -l < "$logs/same-base.txt" | tr -d ' ') ids, head $(wc -l < "$logs/same-head.txt" | tr -d ' '), lost $lost, added outside test_shards.py $added"
    [ -s "$logs/same-base.txt" ] && [ "$lost" -eq 0 ] && [ "$added" -eq 0 ] || { fail same "collection changed"; return 1; }
    git diff --quiet "$base" -- pyproject.toml uv.lock || { fail same "pyproject.toml or uv.lock changed"; return 1; }
    ok "same (collection kept, no dependency added)"
}

mode_partition() {
    uv run python -m tests.shards > "$logs/gate-partition.log" 2>&1 || { cat "$logs/gate-partition.log"; fail partition "exit non-zero"; return 1; }
    cat "$logs/gate-partition.log"
    [ "$(grep -c '^shard [1-4]/4: ' "$logs/gate-partition.log")" -eq 4 ] && grep -q '^ok: ' "$logs/gate-partition.log" \
        || { fail partition "expected four shard lines and ok:"; return 1; }
    heavy=$(sed -n 's/^shard .*, \([0-9.]*\) s recorded$/\1/p' "$logs/gate-partition.log" | sort -n | tail -1)
    awk -v s="$heavy" 'BEGIN { exit !(s != "" && s <= 75) }' || { fail partition "heaviest shard $heavy s > 75 s"; return 1; }
    ok "partition (heaviest shard $heavy s by the record)"
}

mode_workflow() {
    uv run --no-project --with pyyaml python -I "$here/workflow_check.py" || { fail workflow "see above"; return 1; }
    ok workflow
}

# --- mutants ---------------------------------------------------------------------------------

plant() {  # plant LABEL FILE OLD NEW: back FILE up, replace OLD (must occur once) with NEW
    cp "$2" "$logs/backup-$(basename "$2")"
    planted="$2"
    plant_also "$2" "$3" "$4"
}

restore() {
    [ -n "$planted" ] || return 0
    backup="$logs/backup-$(basename "$planted")"
    cp "$backup" "$planted" && touch "$planted"
    cmp -s "$backup" "$planted" || { echo "FAIL restore: $planted"; return 1; }
    mv "$backup" "$logs/restored-$(basename "$planted")"  # a backup left behind marks a stopped run
    planted=
}

expect_red() {  # expect_red LABEL MESSAGE: the check exits non-zero and prints MESSAGE
    uv run python -m tests.shards > "$logs/mutant-$1.log" 2>&1
    code=$?
    restore || return 1
    if [ "$code" -ne 0 ] && grep -q -- "$2" "$logs/mutant-$1.log"; then
        ok "mutant $1 killed: $(grep -m1 -- "$2" "$logs/mutant-$1.log" | cut -c1-110)"
    else
        fail "mutant $1" "survived (exit $code; see $logs/mutant-$1.log)"
    fi
}

mode_mutants() {
    planted=
    probe=tests/test_zz_unrecorded_probe.py
    targets="tests/shards.py tests/conftest.py .github/workflows/ci.yml"
    for stale in "$logs"/backup-*; do
        [ ! -e "$stale" ] || { fail mutants "$stale: a stopped run may have left a mutant in place"; return 1; }
    done
    before=$(cksum $targets)
    trap 'restore; [ ! -f "$root/$probe" ] || mv "$root/$probe" "$logs/"' EXIT
    trap 'exit 1' INT TERM
    printf 'def test_a():\n    pass\n\n\ndef test_b():\n    pass\n' > "$probe"

    uv run python -m tests.shards > "$logs/mutant-control.log" 2>&1 || { mv "$probe" "$logs/"; cat "$logs/mutant-control.log"; fail control "the check failed with a new unrecorded file"; return 1; }
    hits=0
    for i in 1 2 3 4; do
        CAIRN_SHARDS_COLLECTED="$logs/control-$i.ids" PYTHONPATH="$root" uv run pytest -p no:cacheprovider -p tests.shards \
            --shard "$i/4" --collect-only > /dev/null 2>&1
        n=$(grep -c "^$probe::" "$logs/control-$i.ids")
        hits=$((hits + n))
    done
    [ "$hits" -eq 2 ] || { mv "$probe" "$logs/"; fail control "the new file's 2 tests ran $hits times across the shards"; return 1; }
    ok "control (a new unrecorded file: check passes, its 2 tests in exactly one shard)"

    plant unnamed-dropped tests/shards.py \
        'return {name: record.get(name, unnamed) for name in files}' \
        'return {name: record[name] for name in files if name in record}' || return 1
    plant_also tests/shards.py \
        'return {nodeid for nodeid in nodeids if shard[nodeid.split("::")[0]] == i}' \
        'return {nodeid for nodeid in nodeids if shard.get(nodeid.split("::")[0]) == i}' || return 1
    expect_red unnamed-dropped "in no shard" || return 1
    mv "$probe" "$logs/"

    plant hook-drops tests/conftest.py \
        'items[:] = [item for item in items if item.nodeid in keep]' \
        'items[:] = [item for item in items if item.nodeid in keep and "test_api.py" not in item.nodeid]' || return 1
    expect_red hook-drops "in no shard" || return 1

    plant hook-twice tests/conftest.py \
        'items[:] = [item for item in items if item.nodeid in keep]' \
        'items[:] = [item for item in items if item.nodeid in keep or "test_api.py" in item.nodeid]' || return 1
    expect_red hook-twice "in two shards" || return 1

    plant matrix-short .github/workflows/ci.yml 'shard: [1/4, 2/4, 3/4, 4/4]' 'shard: [1/4, 2/4, 3/4]' || return 1
    expect_red matrix-short "not 1/3 to 3/3" || return 1

    plant matrix-wrong-n .github/workflows/ci.yml 'shard: [1/4, 2/4, 3/4, 4/4]' 'shard: [1/4, 2/4, 3/4, 4/5]' || return 1
    expect_red matrix-wrong-n "not 1/4 to 4/4" || return 1

    plant off-by-one tests/shards.py \
        'if shard[nodeid.split("::")[0]] == i}' \
        'if shard[nodeid.split("::")[0]] == i - 1}' || return 1
    expect_red off-by-one "collects no tests" || return 1

    plant extra-args .github/workflows/ci.yml \
        'run: uv run pytest --shard ${{ matrix.shard }}' \
        'run: uv run pytest --shard ${{ matrix.shard }} -k "not api"' || return 1
    expect_red extra-args "not tests/shards.py's JOB" || return 1

    plant exclude .github/workflows/ci.yml \
        'shard: [1/4, 2/4, 3/4, 4/4]' \
        'shard: [1/4, 2/4, 3/4, 4/4]
        exclude:
          - shard: 4/4' || return 1
    expect_red exclude "not tests/shards.py's JOB" || return 1

    trap - EXIT INT TERM
    after=$(cksum $targets)
    [ "$before" = "$after" ] && [ ! -e "$root/$probe" ] || { fail mutants "the tree is not as it was"; return 1; }
    ok "mutants (eight killed, tree restored)"
}

plant_also() {  # a second edit to the file already planted, backed up once
    uv run --no-project python -I - "$1" "$2" "$3" <<'EOF'
import sys
path, old, new = sys.argv[1:]
text = open(path).read()
if text.count(old) != 1:
    sys.exit(f"mutant not planted: {old!r} occurs {text.count(old)} times in {path}")
open(path, "w").write(text.replace(old, new))
EOF
}

mode_docs() {
    for line in \
        'uv run pytest                                           # the suite (~3½ min)' \
        'uv run pytest --shard 2/4                               # one of CI'"'"'s four shards of it' \
        'uv run python -m tests.shards                           # check CI'"'"'s shards run every test once' \
        '*Lint*, *Tests (1/4)* to *Tests (4/4)*, *Browser smoke (§5)* and *Container image* jobs' \
        '    - uv run python -m tests.shards' \
        '- **CI runs every test exactly once,** in four parallel shards of whole test files'
    do
        grep -q -F -- "$line" AGENTS.md || { fail docs "AGENTS.md lacks: $line"; return 1; }
    done
    ! grep -q -F -- '*Lint and tests*' AGENTS.md || { fail docs "AGENTS.md still names *Lint and tests*"; return 1; }
    ok docs
}

main "$@"; exit $?
