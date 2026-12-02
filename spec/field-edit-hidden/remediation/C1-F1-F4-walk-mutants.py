"""Review cycle 1, F1-F4: the reach tests cover every kind of field, every option state, every
response header but the clock's, and more than one way of asking. Each mutant below narrows
the guard to some of these, or plants a route that differs from a missing id's answer in only
one of them, and the named tests must fail on it, naming it.

Run from the repo root, after staging:

    uv run python -I spec/field-edit-hidden/remediation/C1-F1-F4-walk-mutants.py

Like `verify/walk_mutants.py`, it copies the index (never the working copy) into
`.local/c1-walk-mutants/tree/`, checks the copy is what imports and that the tests pass
unplanted, then plants one mutant at a time there. The working tree is never edited. The log
stays at `.local/c1-walk-mutants/run.log`.

Footprint: one pytest process at a time; about 15 s a mutant.
"""

from __future__ import annotations

import os
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

ROOT = Path(
    subprocess.run(
        ["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True, check=True
    ).stdout.strip()
)
SCRATCH = ROOT / ".local" / "c1-walk-mutants"
TREE = SCRATCH / "tree"
LOG = SCRATCH / "run.log"
ROUTES_FILE = Path("src/cairn/web/routes/fields.py")
REACH = "tests/test_field_reach.py"
WALK = f"{REACH}::test_every_library_route_answers_a_field_out_of_reach_as_missing"


def replace_once(old: str, new: str) -> Callable[[str], str]:
    """A plant that swaps one exact passage; one that isn't there exactly once is an error."""

    def plant(text: str) -> str:
        count = text.count(old)
        if count != 1:
            raise SystemExit(f"anchor found {count} times, not once: {old!r}")
        return text.replace(old, new)

    return plant


def add_route(code: str, name: str) -> Callable[[str], str]:
    """A plant that adds a handler at the end of the module and registers it."""

    def plant(text: str) -> str:
        return f"{text}\n\n{code}\n\nROUTES.append({name})\n"

    return plant


def hidden_with_header(path: str, name: str, header: str, value: str) -> Callable[[str], str]:
    """A route answering a field out of reach with the missing id's 404, plus one header."""
    return add_route(
        f'@get("/f/{{field_id:int}}/{path}")\n'
        f"def {name}(request: Request, db: DB, field_id: FromPath[int]) -> Response:\n"
        "    from cairn.web import not_found\n\n"
        "    if fields.get(db.read, field_id) is not None and not fields.usable(\n"
        "        db.read, request.user.id, field_id\n"
        "    ):\n"
        "        answer = not_found(request, NotFoundException())\n"
        f"        answer.headers[{header!r}] = {value!r}\n"
        "        return answer\n"
        "    field_or_404(db.read, request.user, field_id)\n"
        "    return Response(None, status_code=204)",
        name,
    )


GUARD = "if found is None or not fields.usable(conn, me.id, field_id):"
OPTION_GUARD = '    field_or_404(conn, me, found["field_id"])\n'

# (name, plant, the tests to run, a phrase their failure must carry)
MUTANTS: list[tuple[str, Callable[[str], str], list[str], str]] = [
    (
        "option-guard-for-options-in-use-only",
        replace_once(
            OPTION_GUARD,
            '    if found["archived_at"] is None:\n'
            '        field_or_404(conn, me, found["field_id"])\n'
            '    elif fields.get(conn, found["field_id"]) is None:\n'
            "        raise NotFoundException()\n",
        ),
        [REACH],
        "url='/o/",
    ),
    (
        "field-guard-for-three-kinds-only",
        replace_once(
            GUARD,
            "if found is None or (found.type in ('text', 'number', 'single_select')"
            " and not fields.usable(conn, me.id, field_id)):",
        ),
        [REACH],
        "url='/f/",
    ),
    (
        "new-route-differs-for-some-kinds",
        add_route(
            '@get("/f/{field_id:int}/kinds")\n'
            "def kinds(request: Request, db: DB, field_id: FromPath[int]) -> Response:\n"
            "    found = fields.get(db.read, field_id)\n"
            "    if found is not None and found.type in ('person', 'date', 'multi_select'):\n"
            "        return Response(found.name, media_type='text/plain')\n"
            "    field_or_404(db.read, request.user, field_id)\n"
            "    return Response('', media_type='text/plain')",
            "kinds",
        ),
        [WALK],
        "/kinds'",
    ),
    (
        "new-route-differs-for-archived-options",
        add_route(
            '@post("/o/{option_id:int}/unarchive")\n'
            "def unarchive(request: Request, db: DB, option_id: FromPath[int]) -> Response:\n"
            "    found = fields.option(db.read, option_id)\n"
            "    if found is not None and found['archived_at'] is not None:\n"
            "        return Response(found['label'], media_type='text/plain')\n"
            "    option_or_404(db.read, request.user, option_id)\n"
            "    return Response('', media_type='text/plain')",
            "unarchive",
        ),
        [WALK],
        "/unarchive'",
    ),
    (
        "new-404-differs-by-its-own-header",
        hidden_with_header("own-header", "own_header", "X-Field", "1"),
        [WALK],
        "/own-header'",
    ),
    (
        "new-404-differs-by-cache-control",
        hidden_with_header("cache", "cache", "Cache-Control", "private, max-age=60"),
        [WALK],
        "/cache'",
    ),
    (
        "new-404-differs-by-etag",
        hidden_with_header("etag", "etag", "ETag", '"1"'),
        [WALK],
        "/etag'",
    ),
    (
        "new-404-differs-by-vary",
        hidden_with_header("vary", "vary", "Vary", "Cookie"),
        [WALK],
        "/vary'",
    ),
    (
        "new-route-differs-for-json-only",
        add_route(
            '@get("/f/{field_id:int}/json")\n'
            "def as_json(request: Request, db: DB, field_id: FromPath[int]) -> Response:\n"
            "    found = fields.get(db.read, field_id)\n"
            "    if found is not None and 'json' in request.headers.get('accept', ''):\n"
            "        return Response({'name': found.name})\n"
            "    field_or_404(db.read, request.user, field_id)\n"
            "    return Response('', media_type='text/plain')",
            "as_json",
        ),
        [WALK],
        "/json'",
    ),
    (
        "new-route-differs-for-a-form-key",
        add_route(
            '@post("/f/{field_id:int}/rename")\n'
            "def rename(\n"
            "    request: Request, db: DB, field_id: FromPath[int], data: Form\n"
            ") -> Response:\n"
            "    found = fields.get(db.read, field_id)\n"
            "    if found is not None and 'title' in data:\n"
            "        return Response(found.name, media_type='text/plain')\n"
            "    field_or_404(db.read, request.user, field_id)\n"
            "    return Response('', media_type='text/plain')",
            "rename",
        ),
        [WALK],
        "/rename'",
    ),
    (
        "new-route-differs-without-a-form",
        add_route(
            '@post("/f/{field_id:int}/bare")\n'
            "def bare(\n"
            "    request: Request, db: DB, field_id: FromPath[int], data: Form\n"
            ") -> Response:\n"
            "    found = fields.get(db.read, field_id)\n"
            "    if found is not None and not data:\n"
            "        return Response(found.name, media_type='text/plain')\n"
            "    field_or_404(db.read, request.user, field_id)\n"
            "    return Response('', media_type='text/plain')",
            "bare",
        ),
        [WALK],
        "/bare'",
    ),
]


def copy_index() -> None:
    """The index's files at `TREE`, overwriting a previous copy (nothing is deleted)."""
    TREE.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "checkout-index", "-a", "-f", f"--prefix={TREE}/"], cwd=ROOT, check=True)


def environment() -> dict[str, str]:
    return {**os.environ, "PYTHONPATH": os.pathsep.join([str(TREE / "src"), str(TREE)])}


def run_tests(log, tests: list[str]) -> subprocess.CompletedProcess:
    python = ROOT / ".venv" / "bin" / "python"
    command = [str(python), "-m", "pytest", "-q", "-p", "no:cacheprovider", "-x", *tests]
    done = subprocess.run(command, cwd=TREE, env=environment(), capture_output=True, text=True)
    log.write(done.stdout + done.stderr)
    log.flush()
    return done


def main() -> int:
    SCRATCH.mkdir(parents=True, exist_ok=True)
    failures = []
    with LOG.open("w") as log:
        copy_index()
        python = ROOT / ".venv" / "bin" / "python"
        where = subprocess.run(
            [str(python), "-c", "import cairn; print(cairn.__file__)"],
            cwd=TREE,
            env=environment(),
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
        print(f"precondition: cairn from {where}")
        if not where.startswith(str(TREE)):
            print("FAIL precondition: the copy isn't the one imported")
            return 1
        log.write("== unplanted\n")
        if run_tests(log, [REACH]).returncode != 0:
            print(f"FAIL precondition: the reach tests fail unplanted (see {LOG})")
            return 1
        print("ok unplanted: the reach tests pass")
        for name, plant, tests, phrase in MUTANTS:
            copy_index()
            target = TREE / ROUTES_FILE
            before = target.read_text()
            target.write_text(plant(before))
            if target.read_text() == before:
                failures.append(name)
                print(f"FAIL {name}: the plant changed nothing")
                continue
            log.write(f"== {name}\n")
            done = run_tests(log, tests)
            output = done.stdout + done.stderr
            if done.returncode == 0:
                failures.append(name)
                print(f"FAIL {name}: the tests passed")
            elif phrase not in output:
                failures.append(name)
                print(f"FAIL {name}: the tests failed without naming {phrase!r}")
            else:
                print(f"ok {name}: the tests fail, naming {phrase!r}")
        copy_index()  # leave the copy unplanted
    print(f"log: {LOG}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
