"""Gate for the cycle that drops `RateLimit.blocked()`.

Usage: python -I spec/rate-limit-blocked-unused/verify/limiter-unchanged.py MODE
MODE is one of: structure, surface, words, tests-kept, spec-ids, all.

Reads committed state: the index (stage before running) against the base,
`${GATE_BASE:-$(git merge-base HEAD origin/main)}`. Squash-safe: no branch commit is named.
Footprint: one Python process and a handful of short `git` children; no network, a few MB.

- structure: the only file under `src/` that differs from the base is
  `src/cairn/auth/limits.py`, and its syntax tree, with every docstring dropped and the base's
  `RateLimit.blocked` removed, is identical to the base's. Comments are not in the tree. So the
  five limiters' numbers, `allow`, `forgive`, the sweep, and every caller are as on the base.
- surface: `RateLimit` defines exactly `__init__`, `allow`, `forgive`, `_sweep`, `__len__`
  and `reset`, and nothing under `src/` or `tests/` names `.blocked(`.
- words: the limiter module and the four docs say how wrong keys count, in client terms (the
  phrases are listed in WORDS), and the stale phrases in BANNED are gone.
- tests-kept: every change under `tests/` against the base is an added file, and no added line
  skips or expects a failure.
- spec-ids: no line the cycle adds under `src/` or `tests/` carries a spec id (a capital R, P or
  Q and a number). It reads added lines only: `tests/test_field_tools.py` already carries one on
  the base, and the cycle may not edit an existing test.
"""

from __future__ import annotations

import ast
import os
import re
import subprocess
import sys

LIMITS = "src/cairn/auth/limits.py"
SPEC_ID = re.compile(r"\b[RPQ][0-9]+\b")
METHODS = {"__init__", "allow", "forgive", "_sweep", "__len__", "reset"}

# Each file must hold one phrase from every group, case-insensitive, line breaks read as spaces.
# The groups are the four things a client sees: only wrong keys count, a right key costs
# nothing, counting is per address, and a burst meets the same limit as tries one at a time.
CLAUSES = [
    ("only wrong", "only misses count"),
    ("costs nothing",),
    ("per address", "from one address", "per client address"),
    ("one at a time",),
]
WORDS = {
    path: CLAUSES
    for path in (LIMITS, "docs/api.md", "docs/mcp.md", "docs/deploy.md", "docs/architecture.md")
}
BANNED = {
    LIMITS: ["blocked", "only failures are counted", "without recording"],
    "docs/mcp.md": ["never slowed"],
    "docs/deploy.md": ["doors, api tokens and"],
}


def git(*args: str) -> str:
    return subprocess.run(["git", *args], check=True, capture_output=True, text=True).stdout


def base() -> str:
    explicit = os.environ.get("GATE_BASE")
    return explicit or git("merge-base", "HEAD", "origin/main").strip()


def at_base(rev: str, path: str) -> str:
    return git("show", f"{rev}:{path}")


def staged(path: str) -> str:
    return git("show", f":{path}")


def changed(rev: str, *paths: str, status: bool = False) -> list[str]:
    flag = "--name-status" if status else "--name-only"
    return [line for line in git("diff", "--cached", flag, rev, "--", *paths).splitlines() if line]


def stripped(source: str, drop_blocked: bool) -> str:
    """The module's tree with docstrings dropped (and `RateLimit.blocked` too, if asked)."""
    tree = ast.parse(source)
    for node in ast.walk(tree):
        body = getattr(node, "body", None)
        if not isinstance(body, list):
            continue
        if isinstance(node, ast.ClassDef) and node.name == "RateLimit" and drop_blocked:
            body[:] = [
                n for n in body if not (isinstance(n, ast.FunctionDef) and n.name == "blocked")
            ]
        if (
            body
            and isinstance(body[0], ast.Expr)
            and isinstance(body[0].value, ast.Constant)
            and isinstance(body[0].value.value, str)
            and isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef))
        ):
            body.pop(0)
            if not body:
                body.append(ast.Pass())
    return ast.dump(tree, include_attributes=False)


def structure(rev: str) -> list[str]:
    problems = []
    others = [path for path in changed(rev, "src") if path != LIMITS]
    if others:
        problems.append(f"src files other than {LIMITS} differ from the base: {others}")
    before = at_base(rev, LIMITS)
    if "def blocked(" not in before:
        problems.append(f"the base {rev[:9]} has no RateLimit.blocked: wrong base?")
    if stripped(before, drop_blocked=True) != stripped(staged(LIMITS), drop_blocked=False):
        problems.append(f"{LIMITS}: code differs from the base beyond dropping blocked()")
    return problems


def surface(rev: str) -> list[str]:
    problems = []
    tree = ast.parse(staged(LIMITS))
    [cls] = [n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "RateLimit"]
    names = {n.name for n in cls.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
    if names != METHODS:
        problems.append(f"RateLimit defines {sorted(names)}, expected {sorted(METHODS)}")
    hits = subprocess.run(
        ["git", "grep", "--cached", "-n", r"\.blocked(", "--", "src", "tests"],
        capture_output=True,
        text=True,
    ).stdout
    if hits:
        problems.append(f"something still calls .blocked(:\n{hits}")
    return problems


def words(rev: str) -> list[str]:
    problems = []
    for path in sorted(set(WORDS) | set(BANNED)):
        text = re.sub(r"\s+", " ", staged(path)).lower()
        for group in WORDS.get(path, []):
            if not any(phrase in text for phrase in group):
                problems.append(f"{path}: missing any of {group!r}")
        for phrase in BANNED.get(path, []):
            if phrase in text:
                problems.append(f"{path}: still says {phrase!r}")
    return problems


def tests_kept(rev: str) -> list[str]:
    problems = []
    for line in changed(rev, "tests", status=True):
        status, _, path = line.partition("\t")
        if status != "A":
            problems.append(f"existing test file changed ({status}): {path}")
    added = git("diff", "--cached", "-U0", rev, "--", "tests")
    for line in added.splitlines():
        skips = re.search(r"\b(skip|skipif|xfail|importorskip)\b", line)
        if line.startswith("+") and not line.startswith("+++") and skips:
            problems.append(f"added line skips or expects failure: {line}")
    return problems


def spec_ids(rev: str) -> list[str]:
    added = git("diff", "--cached", "-U0", rev, "--", "src", "tests")
    return [
        f"added line carries a spec id: {line}"
        for line in added.splitlines()
        if line.startswith("+") and not line.startswith("+++") and SPEC_ID.search(line)
    ]


MODES = {
    "structure": structure,
    "surface": surface,
    "words": words,
    "tests-kept": tests_kept,
    "spec-ids": spec_ids,
}


def main(argv: list[str]) -> int:
    if len(argv) != 2 or argv[1] not in (*MODES, "all"):
        print(__doc__, file=sys.stderr)
        return 2
    rev = base()
    chosen = list(MODES) if argv[1] == "all" else [argv[1]]
    failed = False
    for name in chosen:
        problems = MODES[name](rev)
        for problem in problems:
            print(f"FAIL {name}: {problem}")
        if not problems:
            print(f"ok {name}")
        failed = failed or bool(problems)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
