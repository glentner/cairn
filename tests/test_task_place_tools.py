"""A task's place in its section's manual order, through `/api/v1` and the MCP: first, last, or
right before or after another task (`after_id`, `before_id` on `PATCH /tasks/{id}` and
`update_task`), and the web's drop, which goes through the same function.

Every test that takes `surface` runs once through `/api/v1` with a bearer token and once
through the MCP's `update_task`; only the status code is the API's alone. The web's drops keep
their forgiving reading of the page's neighbours, pinned below drop by drop.
"""

# The made-up people and world of tests/test_editing.py are its fixtures, used here by name.
# ruff: noqa: F811

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

import pytest
from fastmcp.exceptions import ToolError

from cairn.db import sections, tasks
from cairn.web.api import write
from tests.test_editing import api_for, db, people, world  # noqa: F401
from tests.test_mcp import session_for, unchanged
from tests.test_projects import make_project, make_task, sign_in

NOT_FOUND = "not found"
ORDER_RULE = "Only this project's editors can change the order of its tasks."
SUBTASK = "A subtask lives where its parent does."
NOT_THERE = "That task isn't in that section."
NOT_BOTH = "Give after_id or before_id, not both."
SEVERAL_TASK = "This task is in several projects: send project_id to say which."
SEVERAL_NEIGHBOUR = "That task is in several projects: send project_id to say which."
NOT_HOME = "The task isn't in that project."


@dataclass
class Answer:
    ok: bool
    data: Any
    error: str | None
    status: int | None  # the API's; None through the MCP


class Api:
    name = "api"

    def __init__(self, call) -> None:
        self.call = call

    def update_task(self, task_id: int, **body: Any) -> Answer:
        response = self.call("PATCH", f"/tasks/{task_id}", body)
        data = response.json()
        if response.is_success:
            return Answer(True, data, None, response.status_code)
        return Answer(False, data, data.get("error"), response.status_code)


class Mcp:
    name = "mcp"

    def __init__(self, session) -> None:
        self.session = session

    def update_task(self, task_id: int, **arguments: Any) -> Answer:
        try:
            return Answer(True, self.session.call("update_task", task_id=task_id, **arguments),
                          None, None)  # fmt: skip
        except ToolError as refused:
            return Answer(False, None, str(refused), None)


class Surface:
    def __init__(self, name: str, client, browser) -> None:
        self.name, self.client, self.browser = name, client, browser

    def __call__(self, username: str) -> Api | Mcp:
        if self.name == "api":
            return Api(api_for(self.client, self.browser, username))
        return Mcp(session_for(self.client, self.browser, username))


@pytest.fixture(params=["api", "mcp"])
def surface(request, client, browser) -> Surface:
    return Surface(request.param, client, browser)


@pytest.fixture
def row(db, people, world):
    """The Conference's Program holds A, B, C, D (then the world's two tasks, last); Later
    holds E. Returns the ids by letter, with the world's."""
    ada = people[0]
    w = world
    made = {name: make_task(db, ada, w.conference, name, w.program) for name in "ABCD"}
    made["E"] = make_task(db, ada, w.conference, "E", w.later)
    with db.write() as conn:  # the world's tasks after D, so A-D are the section's first four
        for task in (w.owned, w.stray):
            tasks.move_to_end(conn, task, project_id=w.conference, section_id=w.program)
    return made


def order(db, project_id: int, section_id: int | None) -> str:
    """A section's top-level tasks in manual order, by their one-letter titles (others '.')."""
    rows = db.read.execute(
        "SELECT t.title FROM task_home h JOIN task t ON t.id = h.task_id WHERE h.project_id = ?"
        " AND h.section_id IS ? AND t.parent_id IS NULL ORDER BY h.position",
        (project_id, section_id),
    ).fetchall()
    return "".join(r[0] if len(r[0]) == 1 else "." for r in rows)


def moves(db, task_id: int) -> list[tuple[bool, Any, Any]]:
    """A task's `position` rows, oldest first: (via_api, before's section, after's section)."""
    rows = db.read.execute(
        "SELECT via_api, before, after, project_id FROM activity WHERE target_kind = 'task'"
        " AND target_id = ? AND field = 'position' ORDER BY id",
        (task_id,),
    ).fetchall()
    return [
        (bool(r["via_api"]), json.loads(r["before"])["section"], json.loads(r["after"])["section"])
        for r in rows
    ]


# Placing -------------------------------------------------------------------------------------


def test_first_last_before_and_after(db, world, row, surface):
    w, t = world, row
    ada = surface("ada")
    steps = [
        ("D", {"after_id": None}, "DABC.."),
        ("D", {"before_id": None}, "ABC..D"),
        ("D", {"after_id": t["A"]}, "ADBC.."),
        ("A", {"before_id": t["C"]}, "DBAC.."),
    ]
    for name, place, expected in steps:
        answer = ada.update_task(t[name], **place)
        assert answer.ok, (name, place, answer.error)
        assert answer.data["id"] == t[name]
        if surface.name == "api":
            assert answer.status == 200
        assert order(db, w.conference, w.program) == expected, (name, place)
    assert moves(db, t["D"]) == [(True, w.program, w.program)] * 3
    project = db.read.execute(
        "SELECT DISTINCT project_id FROM activity WHERE field = 'position'"
    ).fetchall()
    assert [r[0] for r in project] == [w.conference]


def test_a_neighbour_in_another_section_takes_it_there(db, world, row, surface):
    w, t = world, row
    ada = surface("ada")
    across = ada.update_task(t["B"], before_id=t["E"])
    assert across.ok, across.error
    assert order(db, w.conference, w.later) == "BE"
    assert order(db, w.conference, w.program) == "ACD.."
    named = ada.update_task(t["C"], section_id=w.later, after_id=t["E"])
    assert named.ok, named.error
    assert order(db, w.conference, w.later) == "BEC"
    first = ada.update_task(t["D"], section_id=w.later, after_id=None)
    assert first.ok, first.error
    assert order(db, w.conference, w.later) == "DBEC"
    assert moves(db, t["B"]) == [(True, w.program, w.later)]


def test_section_id_alone_still_goes_to_the_end(db, world, row, surface):
    w, t = world, row
    ada = surface("ada")
    assert ada.update_task(t["A"], section_id=w.later).ok
    assert order(db, w.conference, w.later) == "EA"
    before = unchanged(db)
    assert ada.update_task(t["B"], section_id=w.program).ok  # its own: nothing
    assert unchanged(db) == before


def test_a_place_it_already_has_changes_nothing(db, people, world, row, surface, monkeypatch):
    t = row
    last = make_task(db, people[0], world.conference, "Z", world.later)
    ada = surface("ada")
    written: list[str] = []
    for name in ("move", "move_to_end"):
        monkeypatch.setattr(tasks, name, lambda *a, name=name, **k: written.append(name))
    before = unchanged(db)
    for name, place in [
        ("A", {"after_id": None}),
        ("B", {"after_id": t["A"]}),
        ("B", {"before_id": t["C"]}),
        ("A", {"section_id": world.program, "after_id": None}),
        ("Z", {"before_id": None}),
    ]:
        answer = ada.update_task(t.get(name, last), **place)
        assert answer.ok, (name, place, answer.error)
    assert written == []
    assert unchanged(db) == before


def test_a_place_it_has_sees_past_the_trash_and_subtasks(db, people, world, row, surface):
    """A trashed task between a task and its neighbour, and the subtasks after a section's last
    task (they share its parent's section), aren't in the order: the place it has is still the
    place it has, so nothing moves and no history is written."""
    ada, w, t = people[0], world, row
    with db.write() as conn:
        gone = tasks.create(conn, title="Gone", created_by=ada.id, project_id=w.conference,
                            section_id=w.program)  # fmt: skip
        tasks.move(conn, gone, project_id=w.conference, section_id=w.program, above=t["A"],
                   below=t["B"])  # fmt: skip
        tasks.trash(conn, gone)
        for title in ("s1", "s2"):
            tasks.create(conn, title=title, created_by=ada.id, parent_id=w.stray)
    caller = surface("ada")
    before = unchanged(db)
    for task, place in [
        (t["B"], {"after_id": t["A"]}),
        (t["A"], {"before_id": t["B"]}),
        (w.stray, {"section_id": w.program, "before_id": None}),
        (w.owned, {"section_id": w.program, "after_id": t["D"]}),
    ]:
        answer = caller.update_task(task, **place)
        assert answer.ok, (task, place, answer.error)
    assert unchanged(db) == before
    assert order(db, w.conference, w.program) == "A.BCD.."  # Gone still sits between


def test_a_subtask_given_its_own_section_is_refused(db, people, world, row, surface):
    """A subtask's section is its parent's: naming it, even the one it is in, is refused with
    the subtask's sentence, for an editor and for someone who may not order the project."""
    w = world
    with db.write() as conn:
        sub = tasks.create(conn, title="Sub", created_by=people[0].id, parent_id=row["A"])
    before = unchanged(db)
    for who in ("ada", "bo"):
        for section in (w.program, w.later):
            answer = surface(who).update_task(sub, section_id=section)
            assert not answer.ok and answer.error == SUBTASK, (who, section, answer.error)
            assert answer.status in (400, None)
    assert unchanged(db) == before


def test_only_the_project_whose_order_it_is(db, people, world, row, surface):
    ada = people[0]
    w, t = world, row
    side = make_project(db, ada, "Side")
    with db.write() as conn:
        there = sections.create(conn, side, "There")
        tasks.add_home(conn, t["A"], side, there)
        other = tasks.create(conn, title="O", created_by=ada.id, project_id=side, section_id=there)
    caller = surface("ada")
    refused = caller.update_task(t["A"], before_id=None)
    assert not refused.ok and refused.error == SEVERAL_TASK
    placed = caller.update_task(t["A"], project_id=w.conference, before_id=None)
    assert placed.ok, placed.error
    assert order(db, w.conference, w.program) == "BCD..A"
    assert order(db, side, there) == "AO"
    after = caller.update_task(t["A"], after_id=other)  # O is only in Side: Side's order
    assert after.ok, after.error
    assert order(db, side, there) == "OA"
    assert order(db, w.conference, w.program) == "BCD..A"
    by_section = caller.update_task(t["A"], section_id=w.program, after_id=None)
    assert by_section.ok, by_section.error
    assert order(db, w.conference, w.program) == "ABCD.."
    # B joins Side too; A, in both, named as B's neighbour without a project, is ambiguous.
    with db.write() as conn:
        tasks.add_home(conn, t["B"], side, there)
    ambiguous = caller.update_task(t["B"], after_id=t["A"])
    assert not ambiguous.ok and ambiguous.error == SEVERAL_NEIGHBOUR
    chosen = caller.update_task(t["B"], project_id=side, after_id=t["A"])
    assert chosen.ok, chosen.error
    assert order(db, side, there) == "OAB"


def test_a_hidden_home_never_counts(db, people, world, surface):
    ada = people[0]
    w = world
    secret = make_project(db, ada, "Secret", visibility="private")
    with db.write() as conn:
        tasks.add_home(conn, w.owned, secret, None)
    bo = surface("bo")  # Bo owns the task through his team; he can't see Secret
    refused = bo.update_task(w.owned, before_id=None)
    assert not refused.ok and refused.error == ORDER_RULE  # one home seen: Conference's rule


def test_mcp_after_id_null_is_first_and_never_a_default(client, browser, db, world, row):
    session = session_for(client, browser, "ada")
    tools = {tool.name: tool for tool in session.run(lambda s: s.list_tools())}
    schema = tools["update_task"].input_schema["properties"]
    for name in ("after_id", "before_id"):
        assert name in schema, name
        assert "default" not in schema[name], schema[name]
    session.call("update_task", task_id=row["C"], after_id=None)
    assert order(db, world.conference, world.program) == "CABD.."


def test_an_id_reads_as_the_body_reads_it(db, world, row, surface):
    """Digits are an id on both surfaces, as `PATCH`'s body takes them; `true` is not."""
    w, t = world, row
    ada = surface("ada")
    digits = ada.update_task(t["D"], after_id=str(t["A"]))
    assert digits.ok, digits.error
    assert order(db, w.conference, w.program) == "ADBC.."
    refused = ada.update_task(t["D"], before_id=True)
    assert not refused.ok and refused.error == "before_id: Expected `int | null`, got `bool`"


# Refusals ------------------------------------------------------------------------------------


def _refusals(db, people, world, row) -> dict[str, tuple]:
    """(who, task, arguments, the refusal, the API's status)."""
    ada, di = people[0], people[3]
    w, t = world, row
    secret = make_project(db, di, "Secret", visibility="private")  # hidden from Ada and Bo
    elsewhere = make_project(db, ada, "Elsewhere")
    with db.write() as conn:
        hidden = tasks.create(conn, title="H", created_by=di.id, project_id=secret)
        away = tasks.create(conn, title="W", created_by=ada.id, project_id=elsewhere)
        gone = tasks.create(conn, title="G", created_by=ada.id, project_id=w.conference,
                            section_id=w.program)  # fmt: skip
        tasks.trash(conn, gone)
        sub = tasks.create(conn, title="S", created_by=ada.id, parent_id=t["A"])
        trashed = tasks.create(conn, title="T", created_by=ada.id, project_id=w.conference,
                               section_id=w.program)  # fmt: skip
        tasks.trash(conn, trashed)
    return {
        "a missing task": ("ada", 999999, {"after_id": None}, NOT_FOUND, 404),
        "a hidden task": ("ada", hidden, {"after_id": None}, NOT_FOUND, 404),
        "a task in the trash": ("ada", trashed, {"after_id": None}, NOT_FOUND, 404),
        "not an editor": ("bo", w.owned, {"after_id": None}, ORDER_RULE, 403),
        "not an editor, a place it has": ("bo", t["A"], {"after_id": None}, ORDER_RULE, 403),
        "a subtask": ("ada", sub, {"after_id": None}, SUBTASK, 400),
        "a missing neighbour": ("ada", t["B"], {"after_id": 999999}, NOT_THERE, 400),
        "a hidden neighbour": ("ada", t["B"], {"after_id": hidden}, NOT_THERE, 400),
        "a neighbour in the trash": ("ada", t["B"], {"before_id": gone}, NOT_THERE, 400),
        "a subtask neighbour": ("ada", t["B"], {"after_id": sub}, NOT_THERE, 400),
        "itself": ("ada", t["B"], {"after_id": t["B"]}, NOT_THERE, 400),
        "a neighbour in another section": (
            "ada",
            t["B"],
            {"section_id": w.later, "after_id": t["A"]},
            NOT_THERE,
            400,
        ),
        "a neighbour in another project": (
            "ada",
            t["B"],
            {"project_id": w.conference, "after_id": away},
            NOT_THERE,
            400,
        ),
        "a neighbour where the task isn't": ("ada", t["B"], {"after_id": away}, NOT_HOME, 400),
        "a neighbour past SQLite's range": ("ada", t["B"], {"after_id": 2**63}, NOT_THERE, 400),
        "a bad neighbour with a title": (
            "ada",
            t["B"],
            {"title": "Renamed", "after_id": 999999},
            NOT_THERE,
            400,
        ),
        "both": ("ada", t["B"], {"after_id": t["A"], "before_id": t["C"]}, NOT_BOTH, 400),
        "project_id alone": (
            "ada",
            t["B"],
            {"project_id": w.conference},
            "Send project_id only with section_id",
            400,
        ),
    }


CASES = [
    "a missing task",
    "a hidden task",
    "a task in the trash",
    "not an editor",
    "not an editor, a place it has",
    "a subtask",
    "a missing neighbour",
    "a hidden neighbour",
    "a neighbour in the trash",
    "a subtask neighbour",
    "itself",
    "a neighbour in another section",
    "a neighbour in another project",
    "a neighbour where the task isn't",
    "a neighbour past SQLite's range",
    "a bad neighbour with a title",
    "both",
    "project_id alone",
]


@pytest.mark.parametrize("case", CASES)
def test_refusals_change_nothing(db, people, world, row, surface, case):
    who, task, arguments, refusal, status = _refusals(db, people, world, row)[case]
    caller = surface(who)
    before = unchanged(db)
    answer = caller.update_task(task, **arguments)
    assert not answer.ok
    assert answer.error.startswith(refusal), answer.error
    if surface.name == "api":
        assert answer.status == status
    assert unchanged(db) == before


# The web's drop ------------------------------------------------------------------------------


def _drop(browser, task: int, project: int, section: int | None, above, below):
    data = {
        "project": str(project),
        "section": "" if section is None else str(section),
        "above": "" if above is None else str(above),
        "below": "" if below is None else str(below),
    }
    return browser.post(f"/t/{task}/move", data, htmx=True)


# Each drop as the base tree answers it: (task, section, above, below, Program after, Later after).
DROPS = [
    ("D", "program", "A", "B", "ADBC..", "E"),
    ("C", "program", None, "A", "CABD..", "E"),
    ("C", "program", "B", None, "ABCD..", "E"),
    ("C", "program", None, None, "ABD..C", "E"),
    ("D", "program", "E", None, "ABC..D", "E"),  # stale above: to the end
    ("D", "program", "E", "B", "ADBC..", "E"),  # stale above, good below: before B
    ("A", "program", "C", "B", "BCAD..", "E"),  # crossed: right after the one above
    ("D", "later", "E", None, "ABC..", "ED"),
    ("D", "later", None, "D", "ABC..", "ED"),  # itself, not yet there: stale, the end
    ("A", "later", None, "E", "BCD..", "AE"),
]


@pytest.mark.parametrize("drop", DROPS, ids=lambda d: f"{d[0]}-{d[1]}-{d[2]}-{d[3]}")
def test_the_web_drop_lands_where_it_did(db, world, row, browser, drop):
    w, t = world, row
    task, section, above, below, program, later = drop
    sign_in(browser, "ada")
    answer = _drop(browser, t[task], w.conference, getattr(w, section),
                   t.get(above), t.get(below))  # fmt: skip
    assert answer.status_code == 204, answer.text
    assert order(db, w.conference, w.program) == program
    assert order(db, w.conference, w.later) == later
    assert not any(via_api for via_api, *_ in moves(db, t[task]))  # the web's own rows


def test_the_web_drop_goes_through_the_shared_function(db, world, row, browser, monkeypatch):
    w, t = world, row
    calls: list[tuple] = []
    real = write.place_task

    def spy(conn, me, who, task, project_id, section_id, above, below):
        calls.append((task["id"], project_id, section_id, above, below))
        return real(conn, me, who, task, project_id, section_id, above, below)

    monkeypatch.setattr(write, "place_task", spy)
    sign_in(browser, "ada")
    assert _drop(browser, t["D"], w.conference, w.program, t["E"], t["B"]).status_code == 204
    assert calls == [(t["D"], w.conference, w.program, t["E"], t["B"])]


def test_a_crafted_drop_of_a_subtask_is_refused(db, people, world, row, browser):
    ada = people[0]
    w, t = world, row
    with db.write() as conn:
        sub = tasks.create(conn, title="S", created_by=ada.id, parent_id=t["A"])
    sign_in(browser, "ada")
    before = unchanged(db)
    answer = _drop(browser, sub, w.conference, w.later, None, None)
    assert answer.status_code == 400
    assert answer.text == SUBTASK
    assert unchanged(db) == before
    assert tasks.home(db.read, sub, w.conference)["section_id"] == w.program
