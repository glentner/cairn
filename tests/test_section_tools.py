"""A project's sections through `/api/v1` and the MCP: create (at the end, or after another),
rename, move and delete. `tests/test_subtask_tools.py` takes subtasks, with the adapter below.

Each change is one action in `cairn.web.api.write` that the web's route, the API's route and the
MCP's tool all call, so the surfaces must agree: the same rights, the same refusals in the same
words, the same history. Every test that takes `surface` runs once through `/api/v1` with a
bearer token and once through the MCP's tools; only the status code is the API's alone.
"""

# The made-up people and world of tests/test_editing.py are its fixtures, used here by name.
# ruff: noqa: F811

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
from fastmcp.exceptions import ToolError
from msgspec import UNSET

from cairn.db import sections, tasks, views
from cairn.web import mcp
from cairn.web.api import write
from tests.test_editing import api_for, db, people, world  # noqa: F401
from tests.test_mcp import session_for, unchanged
from tests.test_projects import make_project, make_task, sign_in

DOCS = Path(__file__).resolve().parent.parent / "docs"
NOT_FOUND = "not found"
SECTIONS_RULE = "Only this project's editors can change its sections."
SUBTASKS_RULE = (
    "Only the assignee, the owning team and the project's editors can change this task's subtasks."
)
ASSIGN_RULE = "Only the project's editors can change who this task is assigned to."


# Both surfaces, behind one small adapter ---------------------------------------------------


@dataclass
class Answer:
    ok: bool
    data: Any
    error: str | None
    status: int | None  # the API's; None through the MCP


class Api:
    """One person's calls through `/api/v1`, with a key minted in their settings."""

    name = "api"

    def __init__(self, call) -> None:
        self.call = call

    def _answer(self, response) -> Answer:
        body = response.json()
        if response.is_success:
            return Answer(True, body, None, response.status_code)
        return Answer(False, body, body.get("error"), response.status_code)

    def create_section(self, project_id: int, **body: Any) -> Answer:
        return self._answer(self.call("POST", f"/projects/{project_id}/sections", body))

    def update_section(self, section_id: int, **body: Any) -> Answer:
        return self._answer(self.call("PATCH", f"/sections/{section_id}", body))

    def delete_section(self, section_id: int) -> Answer:
        return self._answer(self.call("DELETE", f"/sections/{section_id}"))

    def create_subtask(self, parent_id: int, **body: Any) -> Answer:
        return self._answer(self.call("POST", f"/tasks/{parent_id}/subtasks", body))


class Mcp:
    """One person's calls through the MCP's tools, with a key minted in their settings."""

    name = "mcp"

    def __init__(self, session) -> None:
        self.session = session

    def _answer(self, tool: str, **arguments: Any) -> Answer:
        try:
            return Answer(True, self.session.call(tool, **arguments), None, None)
        except ToolError as refused:
            return Answer(False, None, str(refused), None)

    def create_section(self, project_id: int, **arguments: Any) -> Answer:
        return self._answer("create_section", project_id=project_id, **arguments)

    def update_section(self, section_id: int, **arguments: Any) -> Answer:
        return self._answer("update_section", section_id=section_id, **arguments)

    def delete_section(self, section_id: int) -> Answer:
        return self._answer("delete_section", section_id=section_id)

    def create_subtask(self, parent_id: int, **arguments: Any) -> Answer:
        return self._answer("create_task", parent_id=parent_id, **arguments)


class Surface:
    """`surface("bo")`: Bo's calls through this surface (`name` is "api" or "mcp")."""

    def __init__(self, name: str, client, browser) -> None:
        self.name = name
        self.client = client
        self.browser = browser

    def __call__(self, username: str) -> Api | Mcp:
        if self.name == "api":
            return Api(api_for(self.client, self.browser, username))
        return Mcp(session_for(self.client, self.browser, username))


@pytest.fixture(params=["api", "mcp"])
def surface(request, client, browser) -> Surface:
    return Surface(request.param, client, browser)


def order(db, project_id: int) -> list[str]:
    return [s["name"] for s in sections.of_project(db.read, project_id)]


def project_rows(db, project_id: int) -> list[tuple[str, bool, Any, Any]]:
    """A project's history, oldest first: (field, via_api, before, after)."""
    rows = db.read.execute(
        "SELECT field, via_api, before, after FROM activity WHERE target_kind = 'project'"
        " AND target_id = ? ORDER BY id",
        (project_id,),
    ).fetchall()
    return [
        (r["field"], bool(r["via_api"]), json.loads(r["before"]), json.loads(r["after"]))
        for r in rows
    ]


def activity_count(db) -> int:
    return db.read.execute("SELECT count(*) FROM activity").fetchone()[0]


# Sections ------------------------------------------------------------------------------------


def test_create_a_section_at_the_end_after_another_or_first(db, world, surface):
    w = world
    ada = surface("ada")
    end = ada.create_section(w.conference, name="  Coda  ")
    assert end.ok, end.error
    assert end.data == {"id": end.data["id"], "name": "Coda"}
    after = ada.create_section(w.conference, name="Middle", after_id=w.program)
    first = ada.create_section(w.conference, name="Opening", after_id=None)
    assert after.ok and first.ok, (after.error, first.error)
    if surface.name == "api":
        assert (end.status, after.status, first.status) == (201, 201, 201)
    assert order(db, w.conference) == ["Opening", "Program", "Middle", "Later", "Coda"]
    made = [(f, api, before, a) for f, api, before, a in project_rows(db, w.conference)]
    assert made == [
        ("section", True, None, {"id": end.data["id"], "name": "Coda"}),
        ("section", True, None, {"id": after.data["id"], "name": "Middle"}),
        ("section", True, None, {"id": first.data["id"], "name": "Opening"}),
    ]


def test_after_the_last_section_is_the_end(db, world, surface):
    w = world
    made = surface("ada").create_section(w.conference, name="Coda", after_id=w.later)
    assert made.ok, made.error
    assert order(db, w.conference) == ["Program", "Later", "Coda"]


def test_rename_and_move_a_section(db, world, surface):
    w = world
    ada = surface("ada")
    renamed = ada.update_section(w.later, name="Afterwards")
    assert renamed.ok, renamed.error
    assert renamed.data == {"id": w.later, "name": "Afterwards"}
    moved = ada.update_section(w.later, after_id=None)
    assert moved.ok, moved.error
    assert moved.data == {"id": w.later, "name": "Afterwards"}
    assert order(db, w.conference) == ["Afterwards", "Program"]
    both = ada.update_section(w.later, name="Last", after_id=w.program)
    assert both.ok, both.error
    assert order(db, w.conference) == ["Program", "Last"]
    assert project_rows(db, w.conference) == [
        ("section", True, {"id": w.later, "name": "Later"}, {"id": w.later, "name": "Afterwards"}),
        ("section_order", True, [w.program, w.later], [w.later, w.program]),
        ("section", True, {"id": w.later, "name": "Afterwards"}, {"id": w.later, "name": "Last"}),
        ("section_order", True, [w.later, w.program], [w.program, w.later]),
    ]


def test_a_name_or_place_it_already_has_changes_nothing(db, world, surface, monkeypatch):
    """Nothing is written, not even the same value over itself."""
    w = world
    ada = surface("ada")
    written: list[str] = []
    for name in ("rename", "move"):
        monkeypatch.setattr(sections, name, lambda *a, name=name, **k: written.append(name))
    before = unchanged(db)
    for change in ({"name": "Later"}, {"name": " Later "}, {"after_id": w.program}, {}):
        answer = ada.update_section(w.later, **change)
        assert answer.ok, (change, answer.error)
        assert answer.data == {"id": w.later, "name": "Later"}
    first = ada.update_section(w.program, after_id=None)
    assert first.ok, first.error
    assert written == []
    assert unchanged(db) == before


def test_delete_a_section_keeps_its_tasks(db, people, world, surface):
    ada, bo, *_ = people
    w = world
    loose = make_task(db, ada, w.conference, "Loose end")
    with db.write() as conn:
        tasks.create(conn, title="Under the call", created_by=ada.id, parent_id=w.owned)
        views.set_own(conn, w.conference, bo.id, views.SECTION_FOLDS, [w.program, w.later])
    gone = surface("ada").delete_section(w.program)
    assert gone.ok, gone.error
    assert gone.data["id"] == w.conference
    assert gone.data["sections"] == [{"id": w.later, "name": "Later"}]
    rows = db.read.execute(
        "SELECT h.task_id, h.section_id FROM task_home h JOIN task t ON t.id = h.task_id"
        " WHERE h.project_id = ? AND t.parent_id IS NULL ORDER BY h.position",
        (w.conference,),
    ).fetchall()
    assert [tuple(r) for r in rows] == [(loose, None), (w.owned, None), (w.stray, None)]
    assert sections.get(db.read, w.program) is None
    folds = views.effective(db.read, w.conference, bo.id).values[views.SECTION_FOLDS]
    assert folds == [w.later]
    assert project_rows(db, w.conference)[-1] == (
        "section",
        True,
        {"id": w.program, "name": "Program"},
        None,
    )


def _section_refusals(db, people, world) -> dict[str, tuple]:
    """(who, change, its arguments, the refusal, the API's status)."""
    ada = people[0]
    w = world
    secret = make_project(db, ada, "Secret", visibility="private")
    with db.write() as conn:
        hidden = sections.create(conn, secret, "Hidden")
    elsewhere = make_project(db, ada, "Elsewhere")
    with db.write() as conn:
        other = sections.create(conn, elsewhere, "Other")
    long = "L" * 121
    return {
        "create in a hidden project": ("bo", "create", (secret,), {"name": "x"}, NOT_FOUND, 404),
        "create in a missing project": ("ada", "create", (999999,), {"name": "x"}, NOT_FOUND, 404),
        "create, no editor": ("bo", "create", (w.conference,), {"name": "x"}, SECTIONS_RULE, 403),
        "create, blank": (
            "ada",
            "create",
            (w.conference,),
            {"name": "   "},
            "A section needs a name.",
            400,
        ),
        "create, long": (
            "ada",
            "create",
            (w.conference,),
            {"name": long},
            "Section names stop at 120 characters.",
            400,
        ),
        "create after a section elsewhere": (
            "ada",
            "create",
            (w.conference,),
            {"name": "x", "after_id": other},
            "That section isn't in this project.",
            400,
        ),
        "create after a missing section": (
            "ada",
            "create",
            (w.conference,),
            {"name": "x", "after_id": 999999},
            "That section isn't in this project.",
            400,
        ),
        "update a hidden section": ("bo", "update", (hidden,), {"name": "x"}, NOT_FOUND, 404),
        "update a missing section": ("ada", "update", (999999,), {"name": "x"}, NOT_FOUND, 404),
        "update, no editor": ("bo", "update", (w.later,), {"name": "x"}, SECTIONS_RULE, 403),
        "move, no editor": ("bo", "update", (w.later,), {"after_id": None}, SECTIONS_RULE, 403),
        "rename blank": (
            "ada",
            "update",
            (w.later,),
            {"name": ""},
            "A section needs a name.",
            400,
        ),
        "rename long": (
            "ada",
            "update",
            (w.later,),
            {"name": long},
            "Section names stop at 120 characters.",
            400,
        ),
        "move after itself": (
            "ada",
            "update",
            (w.later,),
            {"after_id": w.later},
            "That section isn't in this project.",
            400,
        ),
        "move after a section elsewhere": (
            "ada",
            "update",
            (w.later,),
            {"name": "Renamed", "after_id": other},
            "That section isn't in this project.",
            400,
        ),
        "move after a hidden section": (
            "ada",
            "update",
            (w.later,),
            {"after_id": hidden},
            "That section isn't in this project.",
            400,
        ),
        "delete a hidden section": ("bo", "delete", (hidden,), {}, NOT_FOUND, 404),
        "delete a missing section": ("ada", "delete", (999999,), {}, NOT_FOUND, 404),
        "delete, no editor": ("bo", "delete", (w.later,), {}, SECTIONS_RULE, 403),
        "create, no editor, blank": (
            "bo",
            "create",
            (w.conference,),
            {"name": " "},
            SECTIONS_RULE,
            403,
        ),
        "create, no editor, after a section elsewhere": (
            "bo",
            "create",
            (w.conference,),
            {"name": "x", "after_id": other},
            SECTIONS_RULE,
            403,
        ),
        "move, no editor, after itself": (
            "bo",
            "update",
            (w.later,),
            {"after_id": w.later},
            SECTIONS_RULE,
            403,
        ),
        "move after an id past the range": (
            "ada",
            "update",
            (w.later,),
            {"after_id": 2**63},
            "That section isn't in this project.",
            400,
        ),
    }


SECTION_CASES = [
    "create in a hidden project",
    "create in a missing project",
    "create, no editor",
    "create, blank",
    "create, long",
    "create after a section elsewhere",
    "create after a missing section",
    "update a hidden section",
    "update a missing section",
    "update, no editor",
    "move, no editor",
    "rename blank",
    "rename long",
    "move after itself",
    "move after a section elsewhere",
    "move after a hidden section",
    "delete a hidden section",
    "delete a missing section",
    "delete, no editor",
    "create, no editor, blank",
    "create, no editor, after a section elsewhere",
    "move, no editor, after itself",
    "move after an id past the range",
]


@pytest.mark.parametrize("case", SECTION_CASES)
def test_a_section_change_refused_changes_nothing(db, people, world, surface, case):
    who, change, path, arguments, refusal, status = _section_refusals(db, people, world)[case]
    caller = surface(who)
    before = unchanged(db)
    if change == "create":
        answer = caller.create_section(*path, **arguments)
    elif change == "update":
        answer = caller.update_section(*path, **arguments)
    else:
        answer = caller.delete_section(*path)
    assert not answer.ok
    assert answer.error == refusal
    if surface.name == "api":
        assert answer.status == status
    assert unchanged(db) == before


def test_the_section_tools_take_arguments_as_sent(db, world, client, browser):
    """`after_id` left out and `after_id: null` differ, as the routes' bodies do; an argument
    the route wouldn't take is refused in the route's words."""
    w = world
    session = session_for(client, browser, "ada")
    with pytest.raises(ToolError, match="unknown field `colour`"):
        session.call("create_section", project_id=w.conference, name="x", colour="mint")
    with pytest.raises(ToolError, match="name"):
        session.call("update_section", section_id=w.later, name=None)
    with pytest.raises(ToolError, match=NOT_FOUND):
        session.call("delete_section", section_id=True)
    session.call("update_section", section_id=w.later, name="Then")
    assert order(db, w.conference) == ["Program", "Then"]
    session.call("update_section", section_id=w.later, after_id=None)
    assert order(db, w.conference) == ["Then", "Program"]


def test_the_section_tools_describe_themselves(client, browser, people):
    """Creating adds; updating and deleting overwrite or take away, so a client may ask first.
    Each says who may call it, and how a place is named."""
    session = session_for(client, browser, "ada")
    tools = {t.name: t for t in session.run(lambda s: s.list_tools())}
    create, update, delete = (
        tools[n] for n in ("create_section", "update_section", "delete_section")
    )
    assert create.annotations.read_only_hint is not True
    assert create.annotations.destructive_hint is False
    assert update.annotations.destructive_hint is True
    assert delete.annotations.destructive_hint is True
    for tool in (create, update, delete):
        assert "editors" in tool.description, tool.name
    for tool in (create, update):
        assert "after_id" in json.dumps(tool.inputSchema), tool.name
        assert "first" in tool.description, tool.name
    assert "no section" in delete.description
    # A client that sends every argument at its default must not move a section first.
    for tool, names in ((create, ["after_id"]), (update, ["after_id", "name"])):
        for name in names:
            assert "default" not in tool.inputSchema["properties"][name], (tool.name, name)
    assert "update_section" in mcp.INSTRUCTIONS


def test_the_docs_list_the_section_tools_and_routes():
    mcp_doc = " ".join((DOCS / "mcp.md").read_text().split())
    api_doc = " ".join((DOCS / "api.md").read_text().split())
    for phrase in (
        "`create_section(project_id, name, after_id?)`",
        "`update_section(section_id, name?, after_id?)`",
        "`delete_section(section_id)`",
    ):
        assert phrase in mcp_doc, phrase
    for phrase in ("`PATCH /sections/{id}`", "`DELETE /sections/{id}`", "`after_id`"):
        assert phrase in api_doc, phrase


def test_the_web_makes_section_changes_through_the_same_actions(db, world, browser, monkeypatch):
    """The list's section controls hand their change to the actions the API and the MCP call,
    and write nothing themselves: with the actions only recording, nothing changes. Each
    reads its form the forgiving way (a long name cut to 120, a drop's neighbour above)."""
    w = world
    called: list[tuple] = []
    monkeypatch.setattr(
        write, "add_section", lambda db, me, who, project, name: called.append(("add", name)) or 1
    )
    monkeypatch.setattr(
        write,
        "change_section",
        lambda db, me, who, section, changes: called.append(
            ("change", section["id"], changes.name, changes.after_id)
        ),
    )
    monkeypatch.setattr(
        write,
        "delete_section",
        lambda db, me, who, section: called.append(("delete", section["id"])),
    )
    sign_in(browser, "ada")
    before = unchanged(db)
    assert browser.post(f"/p/{w.conference}/sections", {"name": "M" * 200}, htmx=True).is_success
    assert browser.post(f"/s/{w.later}", {"name": " Then "}, htmx=True).status_code == 204
    moved = browser.post(f"/s/{w.later}/move", {"above": "", "below": str(w.program)}, htmx=True)
    assert moved.status_code == 204
    moved = browser.post(f"/s/{w.program}/move", {"above": str(w.later), "below": ""}, htmx=True)
    assert moved.status_code == 204
    assert browser.post(f"/s/{w.program}/delete", {}, htmx=True).is_success
    assert called == [
        ("add", "M" * 120),
        ("change", w.later, "Then", UNSET),
        ("change", w.later, UNSET, None),
        ("change", w.program, UNSET, w.later),
        ("delete", w.program),
    ]
    assert unchanged(db) == before


def test_the_web_keeps_its_forgiving_section_controls(db, world, browser):
    """A blank name does nothing and a long one is cut to 120; each change is logged as the
    web's, not through the API."""
    w = world
    sign_in(browser, "ada")
    assert browser.post(f"/p/{w.conference}/sections", {"name": "   "}, htmx=True).is_success
    assert browser.post(f"/p/{w.conference}/sections", {"name": "M" * 200}, htmx=True).is_success
    assert order(db, w.conference) == ["Program", "Later", "M" * 120]
    assert browser.post(f"/s/{w.later}", {"name": ""}, htmx=True).status_code == 204
    assert browser.post(f"/s/{w.later}", {"name": "Then"}, htmx=True).status_code == 204
    moved = browser.post(f"/s/{w.later}/move", {"above": "", "below": str(w.program)}, htmx=True)
    assert moved.status_code == 204
    assert order(db, w.conference) == ["Then", "Program", "M" * 120]
    assert browser.post(f"/s/{w.program}/delete", {}, htmx=True).is_success
    assert order(db, w.conference) == ["Then", "M" * 120]
    rows = [r[:2] for r in project_rows(db, w.conference)]
    assert rows == [
        ("section", False),
        ("section", False),
        ("section_order", False),
        ("section", False),
    ]


def test_a_name_is_stored_with_its_spaces_folded(db, world, surface):
    """Runs of spaces fold to one, and the 120-character cap is on the folded name."""
    w = world
    ada = surface("ada")
    made = ada.create_section(w.conference, name="  Load   in \t and  out ")
    assert made.ok, made.error
    assert made.data["name"] == "Load in and out"
    renamed = ada.update_section(w.later, name="Wrap    up")
    assert renamed.ok, renamed.error
    assert renamed.data["name"] == "Wrap up"
    full = "x" * 60 + "    " + "y" * 59  # 123 as sent, 120 folded
    longest = ada.create_section(w.conference, name=full)
    assert longest.ok, longest.error
    assert longest.data["name"] == "x" * 60 + " " + "y" * 59
    assert order(db, w.conference) == [
        "Program",
        "Wrap up",
        "Load in and out",
        "x" * 60 + " " + "y" * 59,
    ]


# A drop on the page sends the sections drawn above and below the dropped one, either of
# which may have gone meanwhile (deleted by someone else, or a stale page). The page keeps the
# meaning those two neighbours always had: each case's order, moving C among A to E, is the
# order the drop gave before the shared action took over.
DROPS = {
    "between A and B": ("A", "B", "ACBDE"),
    "top (below A)": ("", "A", "CABDE"),
    "end (above E)": ("E", "", "ABDEC"),
    "same place (above B, below D)": ("B", "D", "ABCDE"),
    "above deleted meanwhile, below B": ("GONE", "B", "ACBDE"),
    "above A, below deleted meanwhile": ("A", "GONE", "ABCDE"),
    "above deleted meanwhile, below E": ("GONE", "E", "ABCDE"),
    "neither": ("", "", "ACBDE"),
    "nothing sent": (None, None, "ACBDE"),
    "above itself, below D": ("C", "D", "ABCDE"),
    "stale page: above A, below E": ("A", "E", "ABCDE"),
    "above another project's section, below B": ("OTHER", "B", "ACBDE"),
    "only below B": (None, "B", "ACBDE"),
    "only above D": ("D", None, "ABDCE"),
    # Positions an earlier drop left: C first at 0 (below A), so A is 1, B 2, C 0.
    "a tie goes to the older section": ("GONE", "B", "ACBDE", ("C", None, "A")),
    # A tied with B at 2 (moved with only C below it): no room between them until renumbered.
    "neighbours too close are spread first": ("A", "B", "ACBDE", ("A", None, "C")),
}


@pytest.mark.parametrize("case", list(DROPS))
def test_a_drop_keeps_what_its_two_neighbours_meant(db, people, browser, case):
    ada = people[0]
    above, below, expected, *earlier = DROPS[case]
    project = make_project(db, ada, "Drops")
    elsewhere = make_project(db, ada, "Elsewhere")
    with db.write() as conn:
        ids = {name: sections.create(conn, project, name) for name in "ABCDE"}
        ids["GONE"] = sections.create(conn, project, "Gone")
        sections.delete(conn, ids["GONE"])  # deleted while the page was open
        ids["OTHER"] = sections.create(conn, elsewhere, "Other")
        for moved, lo, hi in earlier:
            sections.move(conn, ids[moved], above=lo and ids[lo], below=hi and ids[hi])
    names = {i: n for n, i in ids.items()}
    start = "".join(names[s["id"]] for s in sections.of_project(db.read, project))
    data = {}
    for key, name in (("above", above), ("below", below)):
        if name is not None:
            data[key] = str(ids[name]) if name else ""
    sign_in(browser, "ada")
    assert browser.post(f"/s/{ids['C']}/move", data, htmx=True).status_code == 204
    got = "".join(names[s["id"]] for s in sections.of_project(db.read, project))
    assert got == expected
    rows = [r for r in project_rows(db, project) if r[0] == "section_order"]
    if expected == start:
        assert rows == []
    else:
        ((_, via_api, before, after),) = rows
        assert not via_api
        assert "".join(names[i] for i in before) == start
        assert "".join(names[i] for i in after) == expected
