"""Review cycle 2, N1: the walk sends every key `cairn.js` posts on a drop and every
query-string key a link writes, sends a POST's keys in its query string too, asks through htmx
with `HX-Current-URL` and as a history restore, and compares every response header, `Date`
included. Each mutant below plants a route that differs from a missing id's answer only in
one of these, and the walk must fail on it, naming it.

Run from the repo root, after staging:

    uv run python -I spec/field-edit-hidden/remediation/C2-N1-walk-mutants.py

Like `verify/walk_mutants.py` and `remediation/C1-F1-F4-walk-mutants.py`, it copies the index
(never the working copy) into `.local/c2-walk-mutants/tree/`, checks the copy is what imports
and that the tests pass unplanted, then plants one mutant at a time there. The working tree is
never edited. The log stays at `.local/c2-walk-mutants/run.log`.

Footprint: one pytest process at a time; about 20 s a mutant.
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
SCRATCH = ROOT / ".local" / "c2-walk-mutants"
TREE = SCRATCH / "tree"
LOG = SCRATCH / "run.log"
ROUTES_FILE = Path("src/cairn/web/routes/fields.py")
REACH = "tests/test_field_reach.py"
WALK = f"{REACH}::test_every_library_route_answers_a_field_out_of_reach_as_missing"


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


def differs_when(method: str, path: str, name: str, condition: str) -> Callable[[str], str]:
    """A route answering a field out of reach with its name when `condition` holds, and as a
    missing one otherwise."""
    form = ", data: Form" if method == "post" else ""
    return add_route(
        f'@{method}("/f/{{field_id:int}}/{path}")\n'
        f"def {name}(request: Request, db: DB, field_id: FromPath[int]{form}) -> Response:\n"
        "    found = fields.get(db.read, field_id)\n"
        f"    if found is not None and {condition}:\n"
        "        return Response(found.name, media_type='text/plain')\n"
        "    field_or_404(db.read, request.user, field_id)\n"
        "    return Response('', media_type='text/plain')",
        name,
    )


# (name, plant, the tests to run, a phrase their failure must carry)
MUTANTS: list[tuple[str, Callable[[str], str], list[str], str]] = [
    (
        "new-route-differs-for-a-drag-key",
        differs_when("post", "reorder", "reorder", "'above' in data"),
        [WALK],
        "/reorder'",
    ),
    (
        "new-get-differs-for-a-query-key",
        differs_when("get", "card", "card", "'edit' in request.query_params"),
        [WALK],
        "/card'",
    ),
    (
        "new-post-differs-for-a-query-key",
        differs_when("post", "place", "place", "'where' in request.query_params"),
        [WALK],
        "/place'",
    ),
    (
        "new-route-differs-for-the-current-url",
        differs_when("get", "ctx", "ctx", "bool(request.headers.get('hx-current-url'))"),
        [WALK],
        "/ctx'",
    ),
    (
        "new-route-differs-for-a-history-restore",
        differs_when(
            "get",
            "restore-view",
            "restore_view",
            "bool(request.headers.get('hx-history-restore-request'))",
        ),
        [WALK],
        "/restore-view'",
    ),
    (
        "new-404-differs-by-a-date-header",
        hidden_with_header("stamp", "stamp", "Date", "Thu, 01 Jan 1970 00:00:00 GMT"),
        [WALK],
        "/stamp'",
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
