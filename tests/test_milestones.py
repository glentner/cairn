"""Milestones: a task marked as the end of a stretch of work, set and cleared from the pane,
`/api/v1` and the MCP under the rule for a task's content, each change one row in its history.

A milestone is a task with one more yes/no, so these tests hold the mark to the task's own edit
path: who may set it, what it writes, and that it changes nothing else."""

from __future__ import annotations

import json

import pytest

from cairn.db import tasks
from tests import test_editing
from tests.test_dependency_pane import history_of, pane
from tests.test_editing import api_for, snapshot
from tests.test_mcp import session_for
from tests.test_projects import sign_in

people = test_editing.people
world = test_editing.world

CONTENT = "Only the assignee, the owning team and the project's editors can change this task."


@pytest.fixture
def db(client):
    return client.app.state.db


def marked(db, task_id: int) -> bool:
    return bool(tasks.get(db.read, task_id)["milestone"])


def logged(db, task_id: int) -> list[tuple]:
    """The task's milestone rows in its history, oldest first: (before, after, via_api)."""
    rows = db.read.execute(
        "SELECT before, after, via_api FROM activity WHERE target_kind = 'task'"
        " AND target_id = ? AND field = 'milestone' ORDER BY id",
        (task_id,),
    ).fetchall()
    marks = [(json.loads(r["before"]), json.loads(r["after"]), bool(r["via_api"])) for r in rows]
    # Booleans either side, never 0 or 1 (which compare equal to them).
    assert all(type(was) is bool and type(now) is bool for was, now, _ in marks), [
        tuple(r) for r in rows
    ]
    return marks


def everything_else(db, task_id: int) -> dict:
    """What a person sets on a task, besides the mark: its own columns but the mark and the
    time it last changed, its homes, its people and what it waits on, from both ends."""
    row = dict(tasks.get(db.read, task_id))
    for name in ("milestone", "updated_at"):
        row.pop(name, None)

    def rows(sql: str) -> list[tuple]:
        return [tuple(r) for r in db.read.execute(sql, (task_id,) * sql.count("?"))]

    return {
        "task": row,
        "homes": rows("SELECT * FROM task_home WHERE task_id = ? ORDER BY project_id"),
        "people": rows("SELECT * FROM task_person WHERE task_id = ? ORDER BY user_id"),
        "waits": rows(
            "SELECT * FROM dependency WHERE task_id = ? OR blocker_id = ?"
            " ORDER BY task_id, blocker_id"
        ),
    }


# Setting and clearing it -------------------------------------------------------------------


def test_the_api_marks_and_unmarks_a_task_with_one_row_each(client, db, people, world, browser):
    w = world
    ada = api_for(client, browser, "ada")
    assert ada("GET", f"/tasks/{w.stray}").json()["milestone"] is False

    on = ada("PATCH", f"/tasks/{w.stray}", {"milestone": True})
    assert on.status_code == 200, on.text
    assert on.json()["milestone"] is True and marked(db, w.stray)
    again = ada("PATCH", f"/tasks/{w.stray}", {"milestone": True})
    assert again.status_code == 200 and again.json()["milestone"] is True
    off = ada("PATCH", f"/tasks/{w.stray}", {"milestone": False})
    assert off.status_code == 200 and off.json()["milestone"] is False
    assert not marked(db, w.stray)
    # A repeat writes nothing; booleans either side, through the API.
    assert logged(db, w.stray) == [(False, True, True), (True, False, True)]


def test_a_task_can_be_made_a_milestone(client, db, people, world, browser):
    w = world
    ada = api_for(client, browser, "ada")
    made = ada(
        "POST", f"/projects/{w.conference}/tasks", {"title": "Venue chosen", "milestone": True}
    )
    assert made.status_code == 201, made.text
    task_id = made.json()["id"]
    assert made.json()["milestone"] is True and marked(db, task_id)
    fields = [
        r["field"]
        for r in db.read.execute(
            "SELECT field FROM activity WHERE target_kind = 'task' AND target_id = ? ORDER BY id",
            (task_id,),
        )
    ]
    assert fields == ["created", "milestone"]
    assert logged(db, task_id) == [(False, True, True)]

    # An ordinary new task is no milestone, and logs no mark.
    plain = ada("POST", f"/projects/{w.conference}/tasks", {"title": "Book coaches"})
    assert plain.status_code == 201 and plain.json()["milestone"] is False
    assert logged(db, plain.json()["id"]) == []


def test_the_mcp_sets_and_clears_it(client, db, people, world, browser):
    w = world
    session = session_for(client, browser, "ada")
    made = session.call(
        "create_task", project_id=w.conference, title="Call published", milestone=True
    )
    assert made["milestone"] is True and marked(db, made["id"])
    assert session.call("update_task", task_id=made["id"], title="Call out")["milestone"] is True
    cleared = session.call("update_task", task_id=made["id"], milestone=False)
    assert cleared["milestone"] is False and not marked(db, made["id"])
    assert logged(db, made["id"]) == [(False, True, True), (True, False, True)]
    plain = session.call("create_task", project_id=w.conference, title="Print badges")
    assert plain["milestone"] is False


def test_the_pane_marks_and_unmarks_it(db, people, world, browser):
    w = world
    sign_in(browser, "ada")
    on = browser.post(f"/t/{w.stray}", {"milestone": "1"}, htmx=True)
    assert on.is_success, on.text
    assert marked(db, w.stray)
    assert browser.post(f"/t/{w.stray}", {"milestone": "1"}, htmx=True).is_success
    off = browser.post(f"/t/{w.stray}", {"milestone": "0"}, htmx=True)
    assert off.is_success, off.text
    assert not marked(db, w.stray)
    assert logged(db, w.stray) == [(False, True, False), (True, False, False)]


def test_the_history_says_so(db, people, world, browser):
    w = world
    sign_in(browser, "ada")
    browser.post(f"/t/{w.stray}", {"milestone": "1"}, htmx=True)
    browser.post(f"/t/{w.stray}", {"milestone": "0"}, htmx=True)
    seen = history_of(pane(browser, w.stray))
    assert "marked it a milestone" in seen
    assert "unmarked it as a milestone" in seen
    # The pane's own control undoes a mark, so its lines offer no restore.
    rows = [
        r["id"]
        for r in db.read.execute(
            "SELECT id FROM activity WHERE target_id = ? AND field = 'milestone'", (w.stray,)
        )
    ]
    assert len(rows) == 2
    for row in rows:
        assert f"/history/{row}/restore" not in seen


@pytest.mark.parametrize("value", [None, "yes", "maybe"])
def test_the_api_refuses_anything_but_true_or_false(client, db, people, world, browser, value):
    w = world
    ada = api_for(client, browser, "ada")
    before = snapshot(db)
    answer = ada("PATCH", f"/tasks/{w.stray}", {"milestone": value})
    assert answer.status_code == 400, answer.text
    assert snapshot(db) == before
    made = ada("POST", f"/projects/{w.conference}/tasks", {"title": "Odd", "milestone": value})
    assert made.status_code == 400, made.text


@pytest.mark.parametrize("value", ["yes", "", "2", "true"])
def test_the_pane_refuses_anything_but_one_or_zero(db, people, world, browser, value):
    w = world
    sign_in(browser, "ada")
    before = snapshot(db)
    answer = browser.post(f"/t/{w.stray}", {"milestone": value}, htmx=True)
    assert answer.status_code == 400 and answer.text == "A milestone is yes or no."
    assert snapshot(db) == before


def test_the_mcp_refuses_null_by_leaving_it(client, db, people, world, browser):
    """The MCP's `None` is "not given", as for every other argument: nothing changes."""
    w = world
    session = session_for(client, browser, "ada")
    session.call("update_task", task_id=w.stray, milestone=True)
    assert session.call("update_task", task_id=w.stray, title="Book it")["milestone"] is True


# Who may --------------------------------------------------------------------------------------


def test_a_viewer_who_may_not_change_the_task_is_refused(client, db, people, world, browser):
    """Cy sees the public project but is neither its editor, the assignee, nor on the team."""
    w = world
    cy = api_for(client, browser, "cy")
    before = snapshot(db)
    refused = cy("PATCH", f"/tasks/{w.owned}", {"milestone": True})
    assert refused.status_code == 403, refused.text
    assert snapshot(db) == before
    sign_in(browser, "cy")
    answer = browser.post(f"/t/{w.owned}", {"milestone": "1"}, htmx=True)
    assert answer.status_code == 403 and CONTENT in answer.text
    assert snapshot(db) == before
    session = session_for(client, browser, "cy")
    assert CONTENT in session.refusal("update_task", task_id=w.owned, milestone=True)
    assert not marked(db, w.owned)


def test_the_assignee_who_is_no_editor_may(client, db, people, world, browser):
    """Changing a task's content is its assignee's too, while its assignments are its
    projects' editors' alone: marking is content."""
    ada, _bo, cy, _di = people
    w = world
    with db.write() as conn:
        tasks.update(conn, w.stray, {"assignee_id": cy.id})
    api = api_for(client, browser, "cy")
    assert api("PATCH", f"/tasks/{w.stray}", {"assignee_id": ada.id}).status_code == 403
    on = api("PATCH", f"/tasks/{w.stray}", {"milestone": True})
    assert on.status_code == 200, on.text
    assert logged(db, w.stray) == [(False, True, True)]
    sign_in(browser, "cy")
    off = browser.post(f"/t/{w.stray}", {"milestone": "0"}, htmx=True)
    assert off.is_success, off.text
    assert logged(db, w.stray) == [(False, True, True), (True, False, False)]
    # The team's member, for the task the team owns.
    sign_in(browser, "bo")
    assert browser.post(f"/t/{w.owned}", {"milestone": "1"}, htmx=True).is_success
    assert marked(db, w.owned)


# Nothing else -----------------------------------------------------------------------------------


def test_marking_changes_nothing_else(client, db, people, world, browser):
    ada, bo, _cy, di = people
    w = world
    with db.write() as conn:
        tasks.update(
            conn,
            w.stray,
            {"assignee_id": bo.id, "start_date": "2026-05-01", "due_date": "2026-05-09"},
        )
        tasks.set_person(conn, w.stray, di.id, "interested")
        tasks.add_home(conn, w.stray, w.inbox[ada.id], None)
        tasks.set_done(conn, w.owned, True)
        conn.execute(
            "INSERT INTO dependency (task_id, blocker_id) VALUES (?, ?)", (w.stray, w.owned)
        )
    third = api_for(client, browser, "ada")(
        "POST", f"/projects/{w.conference}/tasks", {"title": "Print the programme"}
    ).json()["id"]
    with db.write() as conn:
        conn.execute("INSERT INTO dependency (task_id, blocker_id) VALUES (?, ?)", (third, w.stray))
    before = everything_else(db, w.stray)
    assert before["waits"] and before["people"] and len(before["homes"]) == 2  # not vacuous

    sign_in(browser, "ada")
    assert browser.post(f"/t/{w.stray}", {"milestone": "1"}, htmx=True).is_success
    assert marked(db, w.stray)
    assert everything_else(db, w.stray) == before
    # Unmarking keeps the dependencies too.
    assert browser.post(f"/t/{w.stray}", {"milestone": "0"}, htmx=True).is_success
    assert everything_else(db, w.stray) == before


# Reading it -------------------------------------------------------------------------------------


def test_every_read_says_whether_a_task_is_one(client, db, people, world, browser):
    w = world
    with db.write() as conn:
        tasks.update(conn, w.owned, {"milestone": True})
    bo = api_for(client, browser, "bo")  # on the team that owns "Draft the call"
    reads = {
        "get_task": [bo("GET", f"/tasks/{w.owned}").json()],
        "list_tasks": bo("GET", f"/projects/{w.conference}/tasks").json(),
        "my_tasks": bo("GET", "/my-tasks").json(),
    }
    session = session_for(client, browser, "bo")
    tools = {
        "get_task": [session.call("get_task", task_id=w.owned)],
        "list_tasks": session.call("list_tasks", project_id=w.conference),
        "my_tasks": session.call("my_tasks"),
    }
    for door in (reads, tools):
        for name, found in door.items():
            by_id = {t["id"]: t["milestone"] for t in found}
            assert by_id.get(w.owned) is True, name
            assert all(v is (k == w.owned) for k, v in by_id.items()), (name, by_id)
    assert {t["id"] for t in reads["list_tasks"]} >= {w.owned, w.stray}
