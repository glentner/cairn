"""Editing rights settled before rendering: the list pages and the fragments that redraw a row.

A page that draws task rows asks the editing rule once, in its handler, for every row it is
about to draw, and its templates read those answers. These tests watch SQLite to show it:
a trace callback on every connection marks each statement as the rule's when a frame from
`cairn/db/editing.py` is on the stack, and as the render's when a template's frame is.
Handlers run on worker threads and templates render later on the event loop's thread, each
with its own reader, so readers opened later get the callback too.

The answers themselves are pinned in `tests/test_row_html.py`, against the rule as it was.
"""

from __future__ import annotations

import ast
import re
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from jinja2 import pass_context

import cairn.db
from cairn.db import fields, projects, sections, tasks, teams
from cairn.web import filters, http
from cairn.web.routes import mine as mine_routes
from tests.test_projects import HTMX, sign_in
from tests.test_row_html import (
    CASES,
    FIELD_ACTIONS,
    PROJECT_ACTIONS,
    TASK_ACTIONS,
    TODAY,
    matrix,
    pinned_rights,
    targets,
)

SRC = Path(cairn.db.__file__).resolve().parents[1]  # src/cairn
EDITING = str(SRC / "db" / "editing.py")
DEPENDENCIES = str(SRC / "db" / "dependencies.py")
TEMPLATES = SRC / "web" / "templates"

# The task pane and what it alone draws: these still ask the rule while they render. A row
# or a branch of rows (`components/task_branch.html`) is never the pane's, even inside the
# pane's out-of-band copy.
PANE = (
    "components/task_detail.html",
    "components/detail_title.html",
    "components/done_button.html",
    "components/notes.html",
    "components/task_homes.html",
    "components/task_people.html",
    "components/team_field.html",
    "components/assignee_note.html",
    "components/task_fields.html",
    "components/subtask.html",
    "components/task_comments.html",
    "components/comment.html",
    "components/task_history.html",
    "components/attachments.html",
    "attachments/changed.html",
    "fields/picker.html",
)
ROW = ("components/task_row.html", "components/task_branch.html")


@pytest.fixture(autouse=True)
def fixed_today(monkeypatch):
    monkeypatch.setattr(filters, "today", lambda: TODAY)
    monkeypatch.setattr(mine_routes, "today", lambda: TODAY)


@pytest.fixture
def db(client):
    return client.app.state.db


@pytest.fixture
def world(db):
    return matrix(db)


@dataclass(frozen=True)
class Statement:
    sql: str
    rights: bool  # the editing rule ran it
    templates: tuple[str, ...]  # the templates rendering when it ran, innermost first
    counts: bool = False  # a count of blockers ran it (`cairn.db.dependencies`)


def stack() -> tuple[bool, tuple[str, ...]]:
    """Whether the editing rule is on the caller's stack, and the templates on it."""
    rights, _, templates = frames()
    return rights, templates


def frames() -> tuple[bool, bool, tuple[str, ...]]:
    """Whether the editing rule, and the dependencies module, are on the caller's stack, and
    the templates on it."""
    rights, counts, templates = False, False, []
    frame = sys._getframe(1)
    while frame is not None:
        name = frame.f_code.co_filename
        if name == EDITING:
            rights = True
        elif name == DEPENDENCIES:
            counts = True
        elif name.endswith(".html"):
            templates.append(name)
        frame = frame.f_back
    return rights, counts, tuple(templates)


def shown(templates: tuple[str, ...]) -> str:
    """The innermost template, by its name under `templates/`."""
    return templates[0].rsplit("/templates/", 1)[-1] if templates else "?"


def is_the_panes(templates: tuple[str, ...]) -> bool:
    on = lambda name: any(t.endswith(name) for t in templates)  # noqa: E731
    return any(on(name) for name in PANE) and not any(on(name) for name in ROW)


@contextmanager
def statements(database, monkeypatch) -> Iterator[list[Statement]]:
    """Every statement run on any of the app's connections, as `Statement`s."""
    seen: list[Statement] = []

    def spy(sql: str) -> None:
        rights, counts, templates = frames()
        seen.append(Statement(sql, rights, templates, counts))

    real = cairn.db.connect

    def connect(*args, **kwargs):
        conn = real(*args, **kwargs)  # its pragmas run before the spy is on
        conn.set_trace_callback(spy)
        return conn

    connections = [database._writer, *database._readers]
    for conn in connections:
        conn.set_trace_callback(spy)
    monkeypatch.setattr(cairn.db, "connect", connect)
    try:
        yield seen
    finally:
        monkeypatch.setattr(cairn.db, "connect", real)
        for conn in [database._writer, *database._readers]:
            conn.set_trace_callback(None)


# A page's statements don't grow with its rows --------------------------------------------------


def more_rows(db, w: SimpleNamespace, page: str, start: int, stop: int) -> None:
    """Rows `start` to `stop` of one page's mix, each one drawn row.

    The Volunteers list (Ted edits it, through the Stewards): owned by the Crew, by no one,
    assigned to Ivy, in sections and loose, some with a value. The Floor's page and Oz's My
    Tasks (Oz is on the Floor): its tasks at the top level, some assigned to Asa (so editable
    for her and view-only otherwise), a subtask, and a sub-subtask held only by the Floor.
    Oz's page: the same mix, every row assigned to Oz. Every row waits on another task
    (`waits`).
    """
    with db.write() as conn:
        for k in range(start, stop):
            if page == "project":
                section = (w.extra["a"], w.extra["b"], None, w.extra["a"])[k % 4]
                made = tasks.create(
                    conn,
                    title=f"Row {k}",
                    created_by=w.people["owen"].id,
                    project_id=w.extra["rows"],
                    section_id=section,
                )
                crew, ivy = {"team_id": w.teams["crew"]}, {"assignee_id": w.people["ivy"].id}
                tasks.update(conn, made, (crew, {}, ivy, crew)[k % 4])
                if k % 4 == 3:
                    fields.set_value(conn, made, fields.get(conn, w.fields["venue"]), f"Room {k}")
                waits(conn, w, made, k)
                continue
            floor = {"team_id": w.extra["floor"]}
            if page == "person":  # every row Oz's, so all of them are on his page
                floor["assignee_id"] = w.people["oz"].id

            def top(title: str) -> int:
                return tasks.create(
                    conn, title=title, created_by=w.people["owen"].id, project_id=w.extra["store"]
                )

            def sub(title: str, parent: int) -> int:
                return tasks.create(
                    conn, title=title, created_by=w.people["owen"].id, parent_id=parent
                )

            match k % 4:
                case 0:
                    shift = top(f"Shift {k}")
                case 1:
                    shift = top(f"Shift {k}")
                    floor["assignee_id"] = floor.get("assignee_id", w.people["asa"].id)
                case 2:
                    shift = sub(f"Shift {k}", top(f"Carrier {k}"))
                case 3:
                    shift = sub(f"Shift {k}", sub(f"Middle {k}", top(f"Carrier {k}")))
            tasks.update(conn, shift, floor)
            waits(conn, w, shift, k)


def waits(conn, w: SimpleNamespace, task_id: int, k: int) -> None:
    """Row `k` waits on one of four blockers in turn: an open one, a done one, one in the
    trash and one only Owen and Ada see; every fifth row waits on one more open one, and is a
    milestone that also waits on the one only Owen and Ada see, so its count has a blocker
    its viewer sees and one they don't. A read per milestone would grow with the rows."""
    blockers = (w.tasks["stray"], w.extra["done"], w.tasks["binned"], w.tasks["hidden"])
    conn.execute(
        "INSERT INTO dependency (task_id, blocker_id) VALUES (?, ?)", (task_id, blockers[k % 4])
    )
    if k % 5 == 0:
        for blocker in (w.tasks["badges"], w.tasks["hidden"]):
            conn.execute(
                "INSERT INTO dependency (task_id, blocker_id) VALUES (?, ?) ON CONFLICT DO NOTHING",
                (task_id, blocker),
            )
        tasks.update(conn, task_id, {"milestone": True})


@pytest.fixture
def counted(db, world):
    """The matrix, with a project, a team and a store for the counted pages' rows."""
    w = world
    with db.write() as conn:
        owen = w.people["owen"].id
        rows = projects.create(conn, name="Volunteers", owner_id=owen, visibility="public")
        projects.add_editor(conn, rows, added_by=owen, team_id=w.teams["stewards"])
        store = projects.create(conn, name="Store", owner_id=owen, visibility="public")
        floor = teams.create(conn, name="Floor", colour="sand")
        teams.add_member(conn, floor, w.people["oz"].id)
        a, b = sections.create(conn, rows, "A"), sections.create(conn, rows, "B")
        fields.add_column(conn, rows, w.fields["venue"])
        fields.add_column(conn, rows, w.fields["stage"])
        done = tasks.create(conn, title="Done already", created_by=owen, project_id=store)
        tasks.set_done(conn, done, True)
    w.extra = {"rows": rows, "store": store, "floor": floor, "a": a, "b": b, "done": done}
    return w


PAGES = {
    "project": ("ted", lambda w: f"/p/{w.extra['rows']}"),
    "team": ("asa", lambda w: f"/teams/{w.extra['floor']}"),
    "mine": ("oz", lambda w: "/"),
    "person": ("asa", lambda w: f"/people/{w.people['oz'].id}"),
}


@pytest.mark.parametrize("page", PAGES)
def test_a_list_spends_the_same_statements_for_2_rows_and_40(
    client, browser, db, counted, monkeypatch, page
):
    """A list's rights, and all its statements, cost the same for 2 rows and for 40: the
    handler asks for every row at once, and nothing is read per row."""
    w = counted
    viewer, url = PAGES[page]
    sign_in(browser, viewer)

    def measure(rows: int) -> tuple[int, int]:
        with statements(db, monkeypatch) as seen:
            response = browser.get(url(w), headers=HTMX)
        assert response.status_code == 200
        assert len(re.findall(r'id="task-[0-9]+"', response.text)) == rows
        return sum(s.rights for s in seen), len(seen)

    more_rows(db, w, page, 0, 2)
    browser.get(url(w), headers=HTMX)  # once unmeasured: every reader opened
    rights_2, total_2 = measure(2)
    more_rows(db, w, page, 2, 40)
    rights_40, total_40 = measure(40)
    assert rights_2 >= 1, "the rule was never asked"
    assert (rights_2, total_2) == (rights_40, total_40)


# Every answer a row reads was settled before rendering -----------------------------------------


@contextmanager
def unsettled_asks(client) -> Iterator[list[tuple[str, Any, str]]]:
    """Every answer a template asks for outside the pane that its handler didn't settle.

    The keys the handler settled are read at the first ask of the request, before any ask
    made while rendering can add to them."""
    env = client.app.template_engine.engine
    real, real_blockers = env.globals["can_edit"], env.globals["blockers"]
    settled: list[frozenset] = []
    counted: list[frozenset] = []
    missed: list[tuple[str, Any, str]] = []

    @pass_context
    def checking(context, target, action):
        request = context.get("request")
        if not settled:
            settled.append(frozenset(request.scope.get("cairn.can_edit", {})))
        _, templates = stack()
        if not is_the_panes(templates) and (action, target) not in settled[0]:
            missed.append((action, target, shown(templates)))
        return real(context, target, action)

    @pass_context
    def counting(context, task_id):
        request = context.get("request")
        if not counted:
            counted.append(frozenset(request.scope.get(http.BLOCKERS, {})))
        _, templates = stack()
        if not is_the_panes(templates) and task_id not in counted[0]:
            missed.append(("blockers", task_id, shown(templates)))
        return real_blockers(context, task_id)

    env.globals["can_edit"] = checking
    env.globals["blockers"] = counting
    try:
        yield missed
    finally:
        env.globals["can_edit"] = real
        env.globals["blockers"] = real_blockers


@pytest.mark.parametrize("case", CASES, ids=lambda case: case.name)
def test_a_row_reads_answers_settled_before_rendering(
    client, browser, db, world, monkeypatch, case
):
    """Each list page and each fragment that redraws a row: every answer a row or page asks
    for (its rights, its blockers) was settled by the handler, and neither the rule nor a count
    of blockers runs a statement while they render. The pane may still ask while it renders."""
    made = case.prepare(db, world) if case.prepare else {}
    sign_in(browser, case.viewer)
    with unsettled_asks(client) as missed, statements(db, monkeypatch) as seen:
        response = case.run(browser, world, made)
    assert response.status_code == 200, response.text
    assert not missed, missed
    rendering = [
        s for s in seen if (s.rights or s.counts) and s.templates and not is_the_panes(s.templates)
    ]
    assert not rendering, [(shown(s.templates), s.sql[:60]) for s in rendering]


# The rule's set form --------------------------------------------------------------------------


@pytest.mark.parametrize("action", (*TASK_ACTIONS, *PROJECT_ACTIONS, *FIELD_ACTIONS))
def test_the_set_form_answers_as_the_rule_did(client, db, world, monkeypatch, action):
    """`can_edit_many` gives, for any mix of targets at once, the answers the rule gave one
    at a time; an empty set costs nothing."""
    from cairn.db.editing import can_edit_many

    pinned = pinned_rights()
    named = targets(world, action)
    mixed = [*named.values(), *reversed(named.values())]  # every target twice
    for person, user in world.people.items():
        allowed = can_edit_many(db.read, user, mixed, action)
        for name, target in named.items():
            got = target is not None and int(target) in allowed
            assert got == pinned[person][action.value][name], (person, action, name)
        with statements(db, monkeypatch) as seen:
            assert can_edit_many(db.read, user, [], action) == frozenset()
        assert not seen


# Nothing but the rule decides --------------------------------------------------------------


# A test of who the viewer is inside a template tag, which would decide a control by hand.
VIEWER_TESTS = re.compile(
    r"\bme\.id\b|\bme\.is_admin\b|\brequest\.user\b|\bowner_id\b|\bauthor_id\b|\bcreated_by\b"
    r"|\b(?:assignee_id|team_id)\s*[!=]=\s*me\b|\bme\b[.\w]*\s*[!=]=\s*\S*(?:assignee_id|team_id)"
)
# Where a template may test the viewer: the sidebar's link to /admin, guarded where it lives.
VIEWER_TESTS_ALLOWED = {("components/sidebar.html", "{% if me.is_admin %}")}


def test_only_the_rule_decides_who_may_edit():
    """No template decides a control from who the viewer is; no module outside
    `cairn.db.editing` reaches into the rule or writes its own; the request's answers are
    written only in `cairn.web.http`, and only as the rule gave them."""
    found = set()
    for path in sorted(TEMPLATES.rglob("*.html")):
        name = path.relative_to(TEMPLATES).as_posix()
        for tag in re.findall(r"\{%.*?%\}", path.read_text(), flags=re.S):
            if VIEWER_TESTS.search(tag):
                found.add((name, tag))
    assert found == VIEWER_TESTS_ALLOWED, found - VIEWER_TESTS_ALLOWED

    for path in sorted(SRC.rglob("*.py")):
        name = path.relative_to(SRC).as_posix()
        text = path.read_text()
        if name != "db/editing.py":
            assert not re.search(r"\bediting\._\w", text), name
            assert "project_editor(" not in text, name
        if name != "web/http.py":
            assert "cairn.can_edit" not in text, name

    def defined(path: Path, name: str) -> ast.FunctionDef | None:
        tree = ast.parse(path.read_text())
        return next(
            (n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == name), None
        )

    def names(node: ast.AST) -> set[str]:
        found = {n.id for n in ast.walk(node) if isinstance(n, ast.Name)}
        return found | {n.attr for n in ast.walk(node) if isinstance(n, ast.Attribute)}

    many = defined(SRC / "db" / "editing.py", "can_edit_many")
    settle = defined(SRC / "web" / "http.py", "settle")
    for function in (f for f in (many, settle) if f is not None):
        assert "can_edit" not in names(function), function.name  # a route's ask, never this
    if settle is not None:
        results = {
            target.id
            for node in ast.walk(settle)
            if isinstance(node, ast.Assign)
            and isinstance(node.value, ast.Call)
            and "can_edit_many" in names(node.value.func)
            for target in node.targets
            if isinstance(target, ast.Name)
        }
        writes = [
            node
            for node in ast.walk(settle)
            if isinstance(node, ast.Assign)
            and any(isinstance(t, ast.Subscript) for t in node.targets)
        ]
        assert results and writes
        for node in writes:
            value = node.value
            assert (
                isinstance(value, ast.Compare)
                and [type(op) for op in value.ops] == [ast.In]
                and isinstance(value.comparators[0], ast.Name)
                and value.comparators[0].id in results
            ), ast.unparse(node)
        calls = {
            n.func.attr
            for n in ast.walk(settle)
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
        }
        assert not calls & {"update", "__setitem__"}, calls
