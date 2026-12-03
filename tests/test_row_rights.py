"""Editing rights settled before rendering, on every page and fragment.

A handler asks the editing rule, before it renders, for every answer its templates will read:
a page that draws task rows asks once for all of them, the pane for its task, its subtasks,
homes and comments, and each smaller fragment for what it draws. The template globals only
read those answers, and an answer nobody settled fails the render. These tests watch SQLite
to show it:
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
from cairn.db import attachments, comments, fields, projects, sections, tasks, teams, views
from cairn.db.activity import Actor
from cairn.web import filters, http
from cairn.web.routes import mine as mine_routes
from tests.test_projects import HTMX, on_list, sign_in
from tests.test_row_html import (
    CASES,
    FIELD_ACTIONS,
    PROJECT_ACTIONS,
    TASK_ACTIONS,
    TODAY,
    Case,
    answers_used,
    assert_the_rules,
    full_get,
    htmx_get,
    htmx_post,
    in_list,
    matrix,
    pinned_rights,
    targets,
    task_url,
)

SRC = Path(cairn.db.__file__).resolve().parents[1]  # src/cairn
EDITING = str(SRC / "db" / "editing.py")
DEPENDENCIES = str(SRC / "db" / "dependencies.py")
TEMPLATES = SRC / "web" / "templates"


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
    (`waits`). The board is the Volunteers' rows as Ted's board by Stage draws them.
    """
    with db.write() as conn:
        if page == "board":  # by Stage, so a column per option, "No value" included
            ted = w.people["ted"].id
            views.set_own(conn, w.extra["rows"], ted, "layout", "board")
            views.set_own(conn, w.extra["rows"], ted, "group", f"field:{w.fields['stage']}")
        if page == "graph":
            views.set_own(conn, w.extra["rows"], w.people["ted"].id, "layout", "graph")
        for k in range(start, stop):
            if page in ("project", "board", "graph"):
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
                if page == "graph":  # dated, and waiting on the row before: arrows grow too
                    if k % 6 != 5:
                        tasks.update(conn, made, {"due_date": f"2026-12-{1 + k * 7 % 28:02d}"})
                    if previous := w.extra.get("previous"):
                        conn.execute(
                            "INSERT INTO dependency (task_id, blocker_id) VALUES (?, ?)",
                            (made, previous),
                        )
                    w.extra["previous"] = made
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
    "board": ("ted", lambda w: f"/p/{w.extra['rows']}"),
    "graph": ("ted", lambda w: f"/p/{w.extra['rows']}"),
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
        if page == "graph":
            assert len(re.findall(r'id="dep-[0-9]+-[0-9]+"', response.text)) == rows - 1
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
    """Every answer a template asks for that its handler didn't settle.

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
        if (action, target) not in settled[0]:
            missed.append((action, target, shown(templates)))
        return real(context, target, action)

    @pass_context
    def counting(context, task_id):
        request = context.get("request")
        if not counted:
            counted.append(frozenset(request.scope.get(http.BLOCKERS, {})))
        _, templates = stack()
        if task_id not in counted[0]:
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
    of blockers runs a statement while they render."""
    made = case.prepare(db, world) if case.prepare else {}
    sign_in(browser, case.viewer)
    with unsettled_asks(client) as missed, statements(db, monkeypatch) as seen:
        response = case.run(browser, world, made)
    assert response.status_code == 200, response.text
    assert not missed, missed
    rendering = [s for s in seen if (s.rights or s.counts) and s.templates]
    assert not rendering, [(shown(s.templates), s.sql[:60]) for s in rendering]


# Every other page and fragment: the pane, and what it alone draws ------------------------------


def talk(db, w: SimpleNamespace) -> dict[str, Any]:
    """On the call (the Crew's): a comment by Tom and one by Oz, a link on the call and one on
    the Conference."""
    who = Actor(w.people["owen"].id)
    with db.write() as conn:
        mine = comments.add(conn, w.tasks["owned"], w.people["tom"].id, "Drafted")
        theirs = comments.add(conn, w.tasks["owned"], w.people["oz"].id, "Looks good")
        on_task = attachments.add_link(
            conn, who, attachments.Target("task", w.tasks["owned"]), "https://example.org/a", "A"
        )
        on_project = attachments.add_link(
            conn,
            who,
            attachments.Target("project", w.projects["conference"]),
            "https://example.org/b",
            "B",
        )
    return {"tom": mine, "oz": theirs, "task_link": on_task, "project_link": on_project}


def call(suffix: str = "") -> Any:
    return lambda w, *_: f"/t/{w.tasks['owned']}{suffix}"


def made_url(fmt: str, key: str) -> Any:
    return lambda w, made: fmt.format(made[key])


def htmx_get_made(url: Any) -> Any:
    return lambda browser, w, made: browser.get(url(w, made), headers=HTMX)


def htmx_post_made(url: Any, data: dict[str, str], *, pane: str | None = None) -> Any:
    def run(browser, w, made):
        headers = on_list(f"/p/{w.projects['conference']}", pane and f"/t/{w.tasks[pane]}")
        return browser.post(url(w, made), data, htmx=True, headers=headers)

    return run


PICK = "/t/{}/fields/{}/pick?where=pane"

SURFACES = (
    # The pane, as htmx asks for it and on a direct load, for people the rule answers apart: the
    # owning team, an outsider, an admin, a listed editor; and a subtask's, whose homes are its
    # parent's and offer nothing.
    *(Case(f"pane.{who}", htmx_get(call()), prepare=talk) for who in ("tom", "oz", "ada", "uma")),
    Case("pane-subtask.asa", htmx_get(task_url("child")), prepare=talk),
    # A task in two projects, for editors of one of them: they may assign it, not delete it.
    *(Case(f"pane-two-homes.{who}", htmx_get(task_url("shared"))) for who in ("ivy", "uma")),
    Case("pane-full.tom", full_get(call()), prepare=talk),
    # A change with the pane open: the list and the pane, redrawn.
    Case(
        "pane-redraw.tom",
        htmx_post(call(), lambda w: in_list(w, title="Draft the call again"), pane_open="owned"),
        prepare=talk,
    ),
    # The conversation, and one comment: shown, its editor, changed, deleted.
    Case(
        "comment-add.oz",
        lambda browser, w, made: browser.post(call("/comments")(w), {"body": "Agreed"}, htmx=True),
        prepare=talk,
    ),
    Case("comment-show.tom", htmx_get_made(made_url("/c/{}", "tom")), prepare=talk),
    Case("comment-show.oz", htmx_get_made(made_url("/c/{}", "tom")), prepare=talk),
    Case("comment-editor.tom", htmx_get_made(made_url("/c/{}/edit", "tom")), prepare=talk),
    Case(
        "comment-edit.tom", htmx_post_made(made_url("/c/{}", "tom"), {"body": "Done"}), prepare=talk
    ),
    Case("comment-delete.oz", htmx_post_made(made_url("/c/{}/delete", "oz"), {}), prepare=talk),
    # Notes, read and edited; the people on a task.
    Case("notes.oz", htmx_get(call("/notes"))),
    Case("notes-editor.tom", htmx_get(call("/notes?edit=1"))),
    Case("notes-save.tom", htmx_post_made(call("/notes"), {"notes": "Two pages"})),
    Case(
        "people-set.uma",
        lambda browser, w, _: browser.post(
            call("/people")(w), {"user": str(w.people["ivy"].id), "role": "involved"}, htmx=True
        ),
    ),
    Case(
        "people-remove.uma",
        lambda browser, w, _: browser.post(
            call(f"/people/{w.people['ivy'].id}/remove")(w), {}, htmx=True
        ),
    ),
    # Attachments: a task's list, a project's sheet, the viewer on each, a change to each.
    Case("attachments-task.oz", htmx_get(call("/attachments")), prepare=talk),
    Case(
        "attachments-project.oz",
        htmx_get(lambda w: f"/p/{w.projects['conference']}/attachments"),
        prepare=talk,
    ),
    Case("viewer-task.tom", htmx_get_made(made_url("/a/{}", "task_link")), prepare=talk),
    Case("viewer-project.uma", htmx_get_made(made_url("/a/{}", "project_link")), prepare=talk),
    Case(
        "viewer-page.oz",
        lambda browser, w, made: browser.get(f"/a/{made['task_link']}"),
        prepare=talk,
    ),
    Case(
        "link-task.tom",
        htmx_post_made(call("/links"), {"url": "https://example.org/c"}, pane="owned"),
        prepare=talk,
    ),
    Case(
        "link-project.uma",
        lambda browser, w, _: browser.post(
            f"/p/{w.projects['conference']}/links", {"url": "https://example.org/d"}, htmx=True
        ),
        prepare=talk,
    ),
    Case(
        "rename.tom",
        htmx_post_made(made_url("/a/{}", "task_link"), {"name": "Draft"}),
        prepare=talk,
    ),
    # A project's settings, for its owner and for an editor who may not change its visibility,
    # and sent back with a mistake.
    *(
        Case(f"project-form.{who}", htmx_get(lambda w: f"/p/{w.projects['conference']}/edit"))
        for who in ("owen", "uma")
    ),
    Case(
        "project-form-error.owen",
        lambda browser, w, _: browser.post(
            f"/p/{w.projects['conference']}", {"name": "", "colour": "sky"}, htmx=True
        ),
    ),
    # A select's picker in the pane, for the Crew and for an editor of the Conference.
    *(
        Case(
            f"picker.{who}",
            htmx_get(lambda w: PICK.format(w.tasks["owned"], w.fields["stage"])),
        )
        for who in ("tom", "uma")
    ),
)


# A comment's editor is a box and its buttons: it draws no control the rule decides.
ASKS_NOTHING = {"comment-editor.tom"}
# What draws no task row, tick or complete control, and so no task's blockers.
COUNTS_NOTHING = (
    "comment-",
    "notes",
    "people-",
    "attachments-",
    "viewer-",
    "link-project.",
    "rename.",
    "project-form",
    "picker.",
)


@pytest.mark.parametrize("case", SURFACES, ids=lambda case: case.name)
def test_every_surface_reads_answers_settled_before_rendering(
    client, browser, db, world, monkeypatch, case
):
    """The pane and every fragment of it, the attachments, the project form and the field
    picker: every answer a template asks for was settled by its handler and is the rule's,
    and neither the rule nor a count of blockers runs a statement while they render."""
    made = case.prepare(db, world) if case.prepare else {}
    sign_in(browser, case.viewer)
    with (
        unsettled_asks(client) as missed,
        answers_used(client) as used,
        statements(db, monkeypatch) as seen,
    ):
        response = case.run(browser, world, made)
    assert response.status_code == 200, response.text
    assert not missed, missed
    rendering = [s for s in seen if (s.rights or s.counts) and s.templates]
    assert not rendering, [(shown(s.templates), s.sql[:60]) for s in rendering]
    assert used or case.name in ASKS_NOTHING, "no template asked the rule"
    if case.name.startswith(COUNTS_NOTHING):
        assert not [s for s in seen if s.counts], "counted blockers nothing draws"
    assert_the_rules(db, used, "")


def test_a_pane_spends_the_same_statements_for_2_subtasks_and_20(
    client, browser, db, world, monkeypatch
):
    """The pane settles its task and every subtask line at once: its rights, and the blockers
    its ticks ask about, cost the same for 2 subtasks and for 20."""
    w = world
    sign_in(browser, "tom")  # the Crew's call: every line is a tick that asks its blockers

    def add(start: int, stop: int) -> None:
        with db.write() as conn:
            for k in range(start, stop):
                made = tasks.create(
                    conn,
                    title=f"Step {k}",
                    created_by=w.people["owen"].id,
                    parent_id=w.tasks["owned"],
                )
                conn.execute(
                    "INSERT INTO dependency (task_id, blocker_id) VALUES (?, ?)",
                    (made, w.tasks["stray"]),
                )

    def measure(lines: int) -> tuple[int, int]:
        with statements(db, monkeypatch) as seen:
            response = browser.get(f"/t/{w.tasks['owned']}", headers=HTMX)
        assert response.status_code == 200
        assert response.text.count('<li class="subtask') >= lines
        return sum(s.rights for s in seen), sum(s.counts for s in seen)

    add(0, 1)  # with Proofread the call, 2 lines
    browser.get(f"/t/{w.tasks['owned']}", headers=HTMX)  # once unmeasured: every reader opened
    two = measure(2)
    add(1, 19)
    twenty = measure(20)
    assert two[0] >= 1, "the rule was never asked"
    assert two == twenty


# An answer nobody settled -----------------------------------------------------------------------


def test_an_answer_nobody_settled_fails_and_reads_nothing(db, world):
    """The globals read what the handler settled and nothing else. One nobody settled is a
    mistake in the handler, and says so: the request carries no database here, so a global that
    went to read one would fail some other way."""
    request = SimpleNamespace(scope={"user": world.people["tom"], http.ANSWERS: {}})
    context = {"request": request}
    owned = world.tasks["owned"]
    with pytest.raises(LookupError, match=rf"can_edit\({owned}, 'task'\).*settle"):
        http.can_edit(context, owned, "task")
    with pytest.raises(LookupError, match=rf"blockers\({owned}\).*settle"):
        http.blockers(context, owned)
    request.scope[http.ANSWERS][("task", owned)] = True
    request.scope[http.BLOCKERS] = {owned: "settled"}
    assert http.can_edit(context, owned, "task") is True
    assert http.blockers(context, owned) == "settled"


def test_a_request_asks_each_question_once(client, db, world, monkeypatch):
    """Settling what a request already has asks nothing, and a pane's asks settled with the
    list around it cost what the new ones alone cost: the rule and the count each run once for
    a question, however many parts of the page draw it."""
    owned, stray = world.tasks["owned"], world.tasks["stray"]

    def request() -> SimpleNamespace:
        return SimpleNamespace(scope={"user": world.people["tom"]}, app=client.app)

    def spent(asking: SimpleNamespace, *drawn: dict, **asked: list) -> tuple[int, int]:
        with statements(db, monkeypatch) as seen:
            http.settle(asking, *drawn, **asked)
        return sum(s.rights for s in seen), sum(s.counts for s in seen)

    alone = request()
    new = spent(alone, task=[stray], blockers=[stray], assign=[stray])
    assert new[0] >= 1 and new[1] == 1
    both = request()
    spent(both, task=[owned], blockers=[owned])
    pane = {"task": [stray, owned], "blockers": [stray, owned], "assign": [stray]}
    assert spent(both, pane, task=[stray, None, owned], blockers=[stray], assign=[stray]) == new
    assert spent(both, pane, task=[owned, stray], blockers=[owned]) == (0, 0)
    assert both.scope[http.ANSWERS][("task", stray)] == alone.scope[http.ANSWERS][("task", stray)]
    assert both.scope[http.BLOCKERS][stray] == alone.scope[http.BLOCKERS][stray]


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
