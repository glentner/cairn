"""A task's subtasks through `/api/v1` and the MCP: `POST /tasks/{id}/subtasks` and
`create_task(parent_id=…)`.

Each is the action the web's "Add subtask…" calls (`cairn.web.api.write.add_subtask`), so the
surfaces must agree: the same rights, the same refusals in the same words, the same history.
Every test that takes `surface` runs once through `/api/v1` and once through the MCP
(`tests/test_section_tools.py` holds the adapter).
"""

# The made-up people and world of tests/test_editing.py are its fixtures, used here by name.
# ruff: noqa: F811

from __future__ import annotations

from pathlib import Path

import pytest
from fastmcp.exceptions import ToolError

from cairn.db import tasks
from cairn.web import mcp
from cairn.web.api import write
from tests.test_editing import api_for, db, people, world  # noqa: F401
from tests.test_mcp import history, session_for, unchanged
from tests.test_projects import make_project, make_task, sign_in
from tests.test_section_tools import NOT_FOUND, surface  # noqa: F401

DOCS = Path(__file__).resolve().parent.parent / "docs"
SUBTASKS_RULE = (
    "Only the assignee, the owning team and the project's editors can change this task's subtasks."
)
ASSIGN_RULE = "Only the project's editors can change who this task is assigned to."


# Subtasks ------------------------------------------------------------------------------------


def test_create_a_subtask(db, people, world, surface):
    """Bo's team owns "Draft the call", so Bo may change its subtasks."""
    _ada, bo, *_ = people
    w = world
    made = surface("bo").create_subtask(
        w.owned, title="Pick the speakers", notes="Three, at most.", due_date="2026-12-20",
        milestone=True,
    )  # fmt: skip
    assert made.ok, made.error
    if surface.name == "api":
        assert made.status == 201
    sub = made.data["id"]
    assert made.data["parent_id"] == w.owned
    assert made.data["title"] == "Pick the speakers"
    assert made.data["notes"] == "Three, at most."
    assert made.data["due_date"] == "2026-12-20"
    assert made.data["milestone"] is True
    homes = [(h["project_id"], h["section_id"]) for h in made.data["homes"]]
    assert homes == [(w.conference, w.program)]
    row = tasks.get(db.read, sub)
    assert (row["parent_id"], row["created_by"]) == (w.owned, bo.id)
    created = [(f, api) for f, api, _ in history(db, sub)]
    assert created[0] == ("created", True)
    assert created_project(db, sub) is None  # as the web logs a subtask's creation
    assert history(db, w.owned)[-1] == ("subtask", True, {"id": sub, "title": "Pick the speakers"})


def test_a_subtask_of_a_subtask(db, world, surface):
    w = world
    ada = surface("ada")
    first = ada.create_subtask(w.stray, title="Call the venue")
    second = ada.create_subtask(first.data["id"], title="Ask about the stage")
    assert second.ok, second.error
    assert second.data["parent_id"] == first.data["id"]
    assert [h["project_id"] for h in second.data["homes"]] == [w.conference]


def test_a_subtask_assigned_needs_an_editor(db, people, world, surface):
    """Bo may make a subtask under his team's task, but not assign it: that is for the
    project's editors, as it would be on the subtask once made. Ada may."""
    _ada, _bo, cy, _ = people
    w = world
    before = unchanged(db)
    refused = surface("bo").create_subtask(w.owned, title="Assigned", assignee_id=cy.id)
    assert not refused.ok
    assert refused.error == ASSIGN_RULE
    if surface.name == "api":
        assert refused.status == 403
    assert unchanged(db) == before
    made = surface("ada").create_subtask(w.owned, title="Assigned", assignee_id=cy.id)
    assert made.ok, made.error
    assert made.data["assignee"]["id"] == cy.id
    assert ("assignee_id", True, cy.id) in history(db, made.data["id"])


def created_project(db, task_id: int) -> int | None:
    """The project a task's "created" row names (who sees it, and in which project's feed)."""
    return db.read.execute(
        "SELECT project_id FROM activity WHERE target_kind = 'task' AND target_id = ?"
        " AND field = 'created'",
        (task_id,),
    ).fetchone()[0]


def _subtask_refusals(db, people, world) -> dict[str, tuple]:
    """(who, parent, arguments, the refusal, the API's status)."""
    ada = people[0]
    w = world
    secret = make_project(db, ada, "Secret", visibility="private")
    hidden = make_task(db, ada, secret, "Hidden")
    binned = make_task(db, ada, w.conference, "Binned")
    with db.write() as conn:
        tasks.trash(conn, binned)
    return {
        "a missing parent": ("ada", 999999, {"title": "x"}, NOT_FOUND, 404),
        "a hidden parent": ("bo", hidden, {"title": "x"}, NOT_FOUND, 404),
        "a parent in the trash": ("ada", binned, {"title": "x"}, NOT_FOUND, 404),
        "no right to the parent": ("cy", w.stray, {"title": "x"}, SUBTASKS_RULE, 403),
        "a hidden parent, and a section": (
            "bo",
            hidden,
            {"title": "x", "section_id": w.program},
            NOT_FOUND,
            404,
        ),
        "no right to the parent, and a section": (
            "cy",
            w.stray,
            {"title": "x", "section_id": w.program},
            SUBTASKS_RULE,
            403,
        ),
        "a project": (
            "ada",
            w.stray,
            {"title": "x", "project_id": w.conference},
            "A subtask lives where its parent does.",
            400,
        ),
        "no right to the parent, and a project": (
            "cy",
            w.stray,
            {"title": "x", "project_id": w.conference},
            SUBTASKS_RULE,
            403,
        ),
        "a section": (
            "ada",
            w.stray,
            {"title": "x", "section_id": w.program},
            "A subtask lives where its parent does.",
            400,
        ),
        "a blank title": ("ada", w.stray, {"title": "  "}, "A task needs a title.", 400),
        "a bad date": (
            "ada",
            w.stray,
            {"title": "x", "due_date": "soon"},
            "due_date: Dates are YYYY-MM-DD.",
            400,
        ),
    }


SUBTASK_CASES = [
    "a missing parent",
    "a hidden parent",
    "a parent in the trash",
    "no right to the parent",
    "a hidden parent, and a section",
    "no right to the parent, and a section",
    "a project",
    "no right to the parent, and a project",
    "a section",
    "a blank title",
    "a bad date",
]


@pytest.mark.parametrize("case", SUBTASK_CASES)
def test_a_subtask_refused_changes_nothing(db, people, world, surface, case):
    who, parent, arguments, refusal, status = _subtask_refusals(db, people, world)[case]
    caller = surface(who)
    before = unchanged(db)
    answer = caller.create_subtask(parent, **arguments)
    assert not answer.ok
    assert answer.error == refusal
    if surface.name == "api":
        assert answer.status == status
    assert unchanged(db) == before


def test_create_task_takes_a_project_or_a_parent(db, world, client, browser):
    w = world
    session = session_for(client, browser, "ada")
    before = unchanged(db)
    with pytest.raises(ToolError) as both:
        session.call("create_task", project_id=w.conference, parent_id=w.stray, title="x")
    assert str(both.value) == "A subtask lives where its parent does."
    with pytest.raises(ToolError) as neither:
        session.call("create_task", title="x")
    assert str(neither.value) == "Give project_id, or parent_id for a subtask."
    assert unchanged(db) == before
    top = session.call("create_task", project_id=w.conference, title="Top", section_id=w.later)
    assert top["parent_id"] is None


def test_create_task_describes_parent_id(client, browser, people):
    session = session_for(client, browser, "ada")
    tools = {t.name: t for t in session.run(lambda s: s.list_tools())}
    create = tools["create_task"]
    schema = create.inputSchema
    assert "parent_id" in schema["properties"]
    assert "project_id" not in schema.get("required", [])
    assert "subtask" in create.description
    assert "parent_id" in mcp.INSTRUCTIONS


def test_the_docs_list_subtasks():
    mcp_doc = " ".join((DOCS / "mcp.md").read_text().split())
    api_doc = " ".join((DOCS / "api.md").read_text().split())
    assert "`create_task(project_id or parent_id, title," in mcp_doc
    assert "`POST /tasks/{id}/subtasks`" in api_doc


def test_the_web_makes_a_subtask_through_the_same_action(db, world, browser, monkeypatch):
    """The pane's "Add subtask…" hands its subtask to the action the API and the MCP call, and
    writes nothing itself: with the action only recording, nothing changes."""
    w = world
    called: list[tuple] = []

    def record(db, me, who, parent, new):
        called.append((parent["id"], new.title))
        return w.owned

    monkeypatch.setattr(write, "add_subtask", record)
    sign_in(browser, "ada")
    before = unchanged(db)
    assert browser.post(f"/t/{w.stray}/subtasks", {"title": "Web made"}, htmx=True).is_success
    assert called == [(w.stray, "Web made")]
    assert unchanged(db) == before


def test_the_web_makes_a_subtask_as_it_did(db, people, world, browser):
    """Bo's team owns "Draft the call": he may add a subtask from its pane, as before, though
    he edits no project; a blank title is refused; the history is the web's."""
    w = world
    sign_in(browser, "bo")
    assert browser.post(f"/t/{w.owned}/subtasks", {"title": "Web made"}, htmx=True).is_success
    assert browser.post(f"/t/{w.owned}/subtasks", {"title": " "}, htmx=True).status_code == 400
    (sub,) = tasks.subtasks(db.read, w.owned)
    assert sub["title"] == "Web made"
    assert history(db, sub["id"])[0] == ("created", False, True)
    assert created_project(db, sub["id"]) is None
    assert history(db, w.owned)[-1] == ("subtask", False, {"id": sub["id"], "title": "Web made"})


def test_a_null_project_is_no_project(db, people, world, client, browser):
    """On the API's subtask route, `"project_id": null` is as if it were left out, as
    `"section_id": null` is and as the MCP's create_task takes it; a project is refused."""
    w = world
    api = api_for(client, browser, "ada")
    made = api("POST", f"/tasks/{w.stray}/subtasks", {"title": "Nulls", "project_id": None,
                                                        "section_id": None})  # fmt: skip
    assert made.status_code == 201, made.text
    assert made.json()["parent_id"] == w.stray
    before = unchanged(db)
    refused = api("POST", f"/tasks/{w.stray}/subtasks", {"title": "x", "project_id": w.conference})
    assert (refused.status_code, refused.json()) == (
        400,
        {"error": "A subtask lives where its parent does."},
    )
    assert unchanged(db) == before
