"""Mutants for the walk over every `/f/…` and `/o/…` route: each plants a route, or loosens
one, that answers a field outside the person's library differently from a missing one (or
changes it), and the walk must fail on it, naming it.

Run from the repo root, after staging:

    uv run python -I spec/field-edit-hidden/verify/walk_mutants.py

It copies the index (committed or staged state, never the working copy) into
`.local/walk-mutants/tree/`, plants one mutant at a time there, and runs only the walk, with
this tree's own virtualenv and the copy first on the path. The working tree is never edited,
so a stopped run leaves nothing to restore. The log stays at `.local/walk-mutants/run.log`.

Footprint: one pytest process at a time (about 300 MB); about 10 s a mutant.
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
SCRATCH = ROOT / ".local" / "walk-mutants"
TREE = SCRATCH / "tree"
LOG = SCRATCH / "run.log"
ROUTES_FILE = Path("src/cairn/web/routes/fields.py")
WALK = "tests/test_field_reach.py::test_every_library_route_answers_a_field_out_of_reach_as_missing"


def replace_once(old: str, new: str) -> Callable[[str], str]:
    """A plant that swaps one exact passage; a passage that isn't there exactly once is an
    error, never a silent no-op."""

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


# (name, plant, a phrase the walk's failure must carry: the failing subtest's url, or the
# walk's own message)
MUTANTS: list[tuple[str, Callable[[str], str], str]] = [
    (
        "field-guard-dropped",
        replace_once(
            "if found is None or not fields.usable(conn, me.id, field_id):",
            "if found is None:",
        ),
        "url='/f/",
    ),
    (
        "option-guard-dropped",
        replace_once(
            '    field_or_404(conn, me, found["field_id"])\n',
            '    if fields.get(conn, found["field_id"]) is None:\n'
            "        raise NotFoundException()\n",
        ),
        "url='/o/",
    ),
    (
        "new-get-shows-the-name",
        add_route(
            '@get("/f/{field_id:int}/peek")\n'
            "def peek(request: Request, db: DB, field_id: FromPath[int]) -> Response:\n"
            "    found = fields.get(db.read, field_id)\n"
            "    if found is None:\n"
            "        raise NotFoundException()\n"
            "    return Response(found.name, media_type='text/plain')",
            "peek",
        ),
        "/peek'",
    ),
    (
        "new-delete-answers-the-rule",
        add_route(
            "from litestar import delete as _delete\n\n\n"
            '@_delete("/f/{field_id:int}/drop", status_code=200)\n'
            "def drop(request: Request, db: DB, field_id: FromPath[int]) -> None:\n"
            "    if fields.get(db.read, field_id) is None:\n"
            "        raise NotFoundException()\n"
            "    editing.require(db.read, request.user, field_id, Action.FIELD)",
            "drop",
        ),
        "/drop'",
    ),
    (
        "new-post-writes-then-hides",
        add_route(
            '@post("/o/{option_id:int}/touch")\n'
            "def touch(request: Request, db: DB, option_id: FromPath[int]) -> None:\n"
            "    if fields.option(db.read, option_id) is not None:\n"
            "        with db.write() as conn:\n"
            "            fields.update_option(conn, option_id, label='Touched')\n"
            "    raise NotFoundException()",
            "touch",
        ),
        "/touch'",
    ),
    (
        "new-get-leaks-on-a-direct-load-only",
        add_route(
            '@get("/f/{field_id:int}/raw")\n'
            "def raw(request: Request, db: DB, field_id: FromPath[int]) -> Response:\n"
            "    found = fields.get(db.read, field_id)\n"
            "    if found is None or request.headers.get('hx-request'):\n"
            "        raise NotFoundException()\n"
            "    return Response(found.name, media_type='text/plain')",
            "raw",
        ),
        "/raw'",
    ),
    (
        "new-route-with-a-second-id",
        add_route(
            '@post("/o/{option_id:int}/to/{place:int}")\n'
            "def to_place(\n"
            "    request: Request, db: DB, option_id: FromPath[int], place: FromPath[int]\n"
            ") -> None:\n"
            "    raise NotFoundException()",
            "to_place",
        ),
        "give this walk a value",
    ),
    (
        "new-route-names-its-id-otherwise",
        add_route(
            '@get("/f/{ident:int}/other")\n'
            "def other(request: Request, db: DB, ident: FromPath[int]) -> None:\n"
            "    raise NotFoundException()",
            "other",
        ),
        "the walk fills only",
    ),
    (
        "number-settings-before-the-guard",
        replace_once(
            "    fld = field_or_404(db.read, request.user, field_id)\n"
            "    editing.require(db.read, request.user, field_id, Action.FIELD)\n",
            "    early = fields.get(db.read, field_id)\n"
            "    if early is not None and early.type == 'number' and 'unit' in data:\n"
            "        with db.write() as conn:\n"
            "            fields.update(\n"
            "                conn, field_id, name=early.name,\n"
            "                settings={**early.settings, 'unit': data['unit']},\n"
            "            )\n"
            "    fld = field_or_404(db.read, request.user, field_id)\n"
            "    editing.require(db.read, request.user, field_id, Action.FIELD)\n",
        ),
        "url='/f/",
    ),
    (
        "new-post-takes-json",
        add_route(
            '@post("/f/{field_id:int}/describe", status_code=204)\n'
            "def describe(\n"
            "    request: Request, db: DB, field_id: FromPath[int], data: dict[str, str]\n"
            ") -> None:\n"
            "    found = fields.get(db.read, field_id)\n"
            "    if found is None:\n"
            "        raise NotFoundException()\n"
            "    with db.write() as conn:\n"
            "        fields.update(conn, field_id, name=data.get('name', found.name),"
            " settings=found.settings)",
            "describe",
        ),
        "the walk's request",
    ),
    (
        "new-get-keyed-on-a-query",
        add_route(
            '@get("/f/{field_id:int}/look")\n'
            "def look(\n"
            "    request: Request, db: DB, field_id: FromPath[int], full: FromQuery[bool] = False\n"
            ") -> Response:\n"
            "    found = fields.get(db.read, field_id) if full else None\n"
            "    if found is None:\n"
            "        raise NotFoundException()\n"
            "    return Response(found.name, media_type='text/plain')",
            "look",
        ),
        "give this walk a value for {'full'}",
    ),
    (
        "new-404-tells-by-a-header",
        add_route(
            '@post("/o/{option_id:int}/hint")\n'
            "def hint(request: Request, db: DB, option_id: FromPath[int]) -> Response:\n"
            "    if fields.option(db.read, option_id) is None:\n"
            "        raise NotFoundException()\n"
            "    return Response(None, status_code=404, headers={'HX-Trigger': 'exists'})",
            "hint",
        ),
        "/hint'",
    ),
    (
        "new-asgi-route",
        add_route(
            "from litestar import asgi as _asgi\n\n\n"
            '@_asgi("/f/{field_id:int}/raw-asgi")\n'
            "async def raw_asgi(scope: Any, receive: Any, send: Any) -> None:\n"
            "    await send({'type': 'http.response.start', 'status': 404, 'headers': []})\n"
            "    await send({'type': 'http.response.body', 'body': b''})",
            "raw_asgi",
        ),
        "the walk can't reach",
    ),
]


def copy_index() -> None:
    """The index's files at `TREE`, overwriting a previous copy (nothing is deleted)."""
    TREE.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "checkout-index", "-a", "-f", f"--prefix={TREE}/"], cwd=ROOT, check=True)


def run_walk(log) -> subprocess.CompletedProcess:
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join([str(TREE / "src"), str(TREE)])
    python = ROOT / ".venv" / "bin" / "python"
    command = [str(python), "-m", "pytest", "-q", "-p", "no:cacheprovider", "-x", WALK]
    done = subprocess.run(command, cwd=TREE, env=env, capture_output=True, text=True)
    log.write(done.stdout + done.stderr)
    log.flush()
    return done


def main() -> int:
    SCRATCH.mkdir(parents=True, exist_ok=True)
    failures = []
    with LOG.open("w") as log:
        # The precondition: the unplanted copy imports from the copy, and the walk passes.
        copy_index()
        env = {**os.environ, "PYTHONPATH": os.pathsep.join([str(TREE / "src"), str(TREE)])}
        python = ROOT / ".venv" / "bin" / "python"
        where = subprocess.run(
            [str(python), "-c", "import cairn; print(cairn.__file__)"],
            cwd=TREE,
            env=env,
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
        print(f"precondition: cairn from {where}")
        if not where.startswith(str(TREE)):
            print("FAIL precondition: the copy isn't the one imported")
            return 1
        log.write("== unplanted\n")
        if run_walk(log).returncode != 0:
            print(f"FAIL precondition: the walk fails unplanted (see {LOG})")
            return 1
        print("ok unplanted: the walk passes")
        for name, plant, phrase in MUTANTS:
            copy_index()
            target = TREE / ROUTES_FILE
            before = target.read_text()
            target.write_text(plant(before))
            if target.read_text() == before:
                failures.append(name)
                print(f"FAIL {name}: the plant changed nothing")
                continue
            log.write(f"== {name}\n")
            done = run_walk(log)
            output = done.stdout + done.stderr
            if done.returncode == 0:
                failures.append(name)
                print(f"FAIL {name}: the walk passed")
            elif phrase not in output:
                failures.append(name)
                print(f"FAIL {name}: the walk failed without naming {phrase!r}")
            else:
                print(f"ok {name}: the walk fails, naming {phrase!r}")
        copy_index()  # leave the copy unplanted
    print(f"log: {LOG}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
