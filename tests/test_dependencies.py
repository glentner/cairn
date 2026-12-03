"""Tasks that wait on other tasks, through `/api/v1` and the MCP: one stored relation, read from
both ends, under the visibility rule (both tasks seen, neither in the trash) and the editing
rule (who may change the waiting task), never closing a loop, each change in the waiting
task's history."""

from __future__ import annotations

import json
import re
from types import SimpleNamespace

import pytest

from cairn.db import tasks
from tests import test_editing
from tests.test_editing import api_for, snapshot
from tests.test_mcp import session_for, unchanged
from tests.test_projects import make_editor, make_project, make_task

people = test_editing.people
world = test_editing.world

WAITS_ON = (
    "Only the assignee, the owning team and the project's editors can change what this task"
    " waits on."
)


@pytest.fixture
def db(client):
    return client.app.state.db


def wait(db, task_id: int, blocker_id: int) -> None:
    """Store "task_id waits on blocker_id" directly, as a seed."""
    with db.write() as conn:
        conn.execute(
            "INSERT INTO dependency (task_id, blocker_id) VALUES (?, ?)", (task_id, blocker_id)
        )


def logged(db, task_id: int) -> list[tuple]:
    """The task's dependency rows in its history, oldest first: (before, after, via_api)."""
    rows = db.read.execute(
        "SELECT before, after, via_api FROM activity WHERE target_kind = 'task'"
        " AND target_id = ? AND field = 'blocked_by' ORDER BY id",
        (task_id,),
    ).fetchall()
    return [(json.loads(r["before"]), json.loads(r["after"]), bool(r["via_api"])) for r in rows]


def entry(db, task_id: int) -> dict:
    found = tasks.get(db.read, task_id)
    return {"id": task_id, "title": found["title"], "completed": found["completed_at"] is not None}


@pytest.fixture
def more(db, people, world):
    """A third task in Conference; Ada's private project and a task only there; Cy listed as
    one of Conference's editors (who can't see the private project)."""
    ada, _bo, cy, _di = people
    private = make_project(db, ada, "Chairs only", "private")
    make_editor(db, world.conference, cy)
    return SimpleNamespace(
        third=make_task(db, ada, world.conference, "Print the programme", world.program),
        private=private,
        hidden=make_task(db, ada, private, "Pick the hotel"),
    )


# Reading and changing ----------------------------------------------------------------------


def test_a_dependency_is_stored_once_and_read_from_both_ends(client, db, people, world, browser):
    w = world
    bo = api_for(client, browser, "bo")  # Bo's committee owns "Draft the call"

    added = bo("POST", f"/tasks/{w.owned}/blocked-by", {"blocked_by": w.stray})
    assert added.status_code == 201, added.text
    assert added.json()["blocked_by"] == [entry(db, w.stray)]
    assert added.json()["blocking"] == []
    other = bo("GET", f"/tasks/{w.stray}").json()
    assert other["blocking"] == [entry(db, w.owned)] and other["blocked_by"] == []
    rows = db.read.execute("SELECT task_id, blocker_id FROM dependency").fetchall()
    assert [tuple(r) for r in rows] == [(w.owned, w.stray)]

    # Completion shows on the entry.
    with db.write() as conn:
        tasks.set_done(conn, w.stray, True)
    assert bo("GET", f"/tasks/{w.owned}").json()["blocked_by"][0]["completed"] is True

    # Adding it again changes nothing and is no error; one row, one history line.
    before = snapshot(db)
    again = bo("POST", f"/tasks/{w.owned}/blocked-by", {"blocked_by": w.stray})
    assert again.status_code == 201 and again.json()["blocked_by"] == [entry(db, w.stray)]
    assert snapshot(db) == before
    assert logged(db, w.owned) == [(None, {"task": w.stray}, True)]
    assert logged(db, w.stray) == []  # never on the blocker

    gone = bo("DELETE", f"/tasks/{w.owned}/blocked-by/{w.stray}")
    assert gone.status_code == 200, gone.text
    assert gone.json()["blocked_by"] == [] and gone.json()["blocking"] == []
    assert bo("GET", f"/tasks/{w.stray}").json()["blocking"] == []
    # Removing one that isn't there changes nothing either.
    before = snapshot(db)
    assert bo("DELETE", f"/tasks/{w.owned}/blocked-by/{w.stray}").status_code == 200
    assert snapshot(db) == before
    assert logged(db, w.owned) == [
        (None, {"task": w.stray}, True),
        ({"task": w.stray}, None, True),
    ]


def test_the_lists_are_in_get_task_only(client, db, people, world, browser):
    w = world
    wait(db, w.owned, w.stray)
    bo = api_for(client, browser, "bo")
    detail = bo("GET", f"/tasks/{w.owned}").json()
    assert detail["blocked_by"] == [entry(db, w.stray)]
    listed = bo("GET", f"/projects/{w.conference}/tasks").json()
    mine = bo("GET", "/my-tasks").json()
    assert listed and mine  # not vacuous
    for row in [*listed, *mine]:
        assert "blocked_by" not in row and "blocking" not in row, row


def test_a_loop_is_refused_naming_only_the_two_tasks(client, db, people, world, more, browser):
    w = world
    ada = api_for(client, browser, "ada")
    before = snapshot(db)
    itself = ada("POST", f"/tasks/{w.owned}/blocked-by", {"blocked_by": w.owned})
    assert itself.status_code == 400 and itself.json() == {"error": "A task can't wait on itself."}
    assert snapshot(db) == before

    # Draft waits on Book, Book waits on Print: Print may not wait on Draft.
    wait(db, w.owned, w.stray)
    wait(db, w.stray, more.third)
    before = snapshot(db)
    loop = ada("POST", f"/tasks/{more.third}/blocked-by", {"blocked_by": w.owned})
    assert loop.status_code == 400
    assert loop.json() == {"error": "“Draft the call” already waits on “Print the programme”."}
    assert snapshot(db) == before

    # A task in the trash still closes the loop, so restoring it can't bring one back.
    with db.write() as conn:
        tasks.trash(conn, w.stray)
    before = snapshot(db)
    assert ada("POST", f"/tasks/{more.third}/blocked-by", {"blocked_by": w.owned}).status_code == (
        400
    )
    assert snapshot(db) == before


def test_a_loop_through_a_hidden_task_names_neither_it_nor_its_title(
    client, db, people, world, more, browser
):
    """Cy edits Conference and can't see the private project: Draft waits on the hidden
    task, which waits on Print."""
    w = world
    wait(db, w.owned, more.hidden)
    wait(db, more.hidden, more.third)
    cy = api_for(client, browser, "cy")
    assert cy("GET", f"/tasks/{w.owned}").json()["blocked_by"] == []  # hidden: not there
    before = snapshot(db)
    loop = cy("POST", f"/tasks/{more.third}/blocked-by", {"blocked_by": w.owned})
    assert loop.status_code == 400, loop.text
    assert loop.json() == {"error": "“Draft the call” already waits on “Print the programme”."}
    assert "hotel" not in loop.text
    assert snapshot(db) == before


def test_long_titles_are_cut_so_the_refusal_stays_short(client, db, people, world, browser):
    w = world
    with db.write() as conn:
        tasks.update(conn, w.owned, {"title": "D" * 500})
        tasks.update(conn, w.stray, {"title": "B" * 500})
    wait(db, w.owned, w.stray)
    ada = api_for(client, browser, "ada")
    loop = ada("POST", f"/tasks/{w.stray}/blocked-by", {"blocked_by": w.owned})
    message = loop.json()["error"]
    assert message == f"“{'D' * 59}…” already waits on “{'B' * 59}…”."
    assert len(message) < 240


def test_a_hidden_trashed_or_missing_end_is_not_found(client, db, people, world, more, browser):
    """For an editor (Cy) and for someone who can't change the task (Bo, on "Book the hall"):
    404 before any 403, in the path and in the body, adding and removing."""
    w = world
    with db.write() as conn:
        trashed = tasks.create(
            conn, title="Old idea", created_by=people[0].id, project_id=w.conference
        )
        tasks.trash(conn, trashed)
    wait(db, w.stray, more.hidden)
    wait(db, w.stray, trashed)
    callers = {name: api_for(client, browser, name) for name in ("cy", "bo")}
    before = snapshot(db)
    for name, call in callers.items():
        for blocked, blocker in (
            (w.stray, more.hidden),
            (more.hidden, w.stray),
            (w.stray, trashed),
            (trashed, w.stray),
            (w.stray, 99999),
            (99999, w.stray),
        ):
            added = call("POST", f"/tasks/{blocked}/blocked-by", {"blocked_by": blocker})
            assert added.status_code == 404, (name, blocked, blocker, added.text)
            removed = call("DELETE", f"/tasks/{blocked}/blocked-by/{blocker}")
            assert removed.status_code == 404, (name, blocked, blocker, removed.text)
    assert snapshot(db) == before


def test_only_who_may_change_the_task_changes_what_it_waits_on(client, db, people, world, browser):
    w = world
    wait(db, w.stray, w.owned)
    bo = api_for(client, browser, "bo")
    before = snapshot(db)
    refused = bo("POST", f"/tasks/{w.stray}/blocked-by", {"blocked_by": w.owned})
    assert refused.status_code == 403 and refused.json() == {"error": WAITS_ON}
    refused = bo("DELETE", f"/tasks/{w.stray}/blocked-by/{w.owned}")
    assert refused.status_code == 403 and refused.json() == {"error": WAITS_ON}
    assert snapshot(db) == before
    # The blocker need only be visible: Bo may make his own task wait on one he can't change.
    caterer = make_task(db, people[0], w.conference, "Hire the caterer")
    assert bo("POST", f"/tasks/{w.owned}/blocked-by", {"blocked_by": caterer}).status_code == 201


def test_a_body_is_checked_as_any_other(client, db, people, world, browser):
    w = world
    ada = api_for(client, browser, "ada")
    for body in ({}, {"blocked_by": "x"}, {"blocked_by": w.stray, "kind": "start"}):
        assert ada("POST", f"/tasks/{w.owned}/blocked-by", body).status_code == 400, body


def test_the_trash_hides_a_dependency_and_a_restore_brings_it_back(
    client, db, people, world, browser
):
    w = world
    wait(db, w.owned, w.stray)
    bo = api_for(client, browser, "bo")
    for trashed in (w.stray, w.owned):
        with db.write() as conn:
            tasks.trash(conn, trashed)
        live = w.owned if trashed == w.stray else w.stray
        shown = bo("GET", f"/tasks/{live}").json()
        assert shown["blocked_by"] == [] and shown["blocking"] == [], trashed
        with db.write() as conn:
            tasks.restore(conn, trashed)
        assert bo("GET", f"/tasks/{w.owned}").json()["blocked_by"] == [entry(db, w.stray)]
        assert bo("GET", f"/tasks/{w.stray}").json()["blocking"] == [entry(db, w.owned)]


# The MCP ------------------------------------------------------------------------------------


def test_the_tools_add_and_remove_as_the_api_does(client, db, people, world, more, browser):
    w = world
    bo_mcp = session_for(client, browser, "bo")
    added = bo_mcp.call("add_dependency", task_id=w.owned, blocked_by=w.stray)
    assert added["blocked_by"] == [entry(db, w.stray)] and added["attachments"] == []
    assert bo_mcp.call("add_dependency", task_id=w.owned, blocked_by=w.stray)["blocked_by"] == [
        entry(db, w.stray)
    ]
    assert bo_mcp.call("get_task", task_id=w.stray)["blocking"] == [entry(db, w.owned)]

    ada_mcp = session_for(client, browser, "ada")
    before = unchanged(db)
    assert ada_mcp.refusal("add_dependency", task_id=w.stray, blocked_by=w.owned) == (
        "“Draft the call” already waits on “Book the hall”."
    )
    assert ada_mcp.refusal("add_dependency", task_id=w.stray, blocked_by=w.stray) == (
        "A task can't wait on itself."
    )
    assert bo_mcp.refusal("add_dependency", task_id=w.stray, blocked_by=more.third) == WAITS_ON
    assert bo_mcp.refusal("add_dependency", task_id=w.owned, blocked_by=more.hidden) == (
        "not found"
    )
    # Taken as sent: an id is a number or its digits, never `true`.
    assert bo_mcp.refusal("add_dependency", task_id=w.owned, blocked_by=True) == (
        "blocked_by: Expected `int`, got `bool`"
    )
    assert bo_mcp.refusal("remove_dependency", task_id=w.owned, blocked_by=True) == "not found"
    assert unchanged(db) == before

    removed = bo_mcp.call("remove_dependency", task_id=w.owned, blocked_by=str(w.stray))
    assert removed["blocked_by"] == []
    assert bo_mcp.call("remove_dependency", task_id=w.owned, blocked_by=w.stray)["blocked_by"] == []
    assert logged(db, w.owned) == [
        (None, {"task": w.stray}, True),
        ({"task": w.stray}, None, True),
    ]


# The store ----------------------------------------------------------------------------------


def test_the_count_answers_every_task_asked(db, people, world, more):
    from cairn.db import dependencies

    ada, bo, _cy, _di = people
    w = world
    with db.write() as conn:
        done = tasks.create(conn, title="Booked", created_by=ada.id, project_id=w.conference)
        tasks.set_done(conn, done, True)
        trashed = tasks.create(conn, title="Old", created_by=ada.id, project_id=w.conference)
        tasks.trash(conn, trashed)
    for blocker in (w.stray, more.third, done, trashed, more.hidden):
        wait(db, w.owned, blocker)
    wait(db, trashed, w.stray)  # a task in the trash counts nothing
    asked = [w.owned, w.stray, trashed, more.third]

    seen = dependencies.blockers(db.read, bo.id, asked)
    assert set(seen) == set(asked)
    assert (seen[w.owned].done, seen[w.owned].total, seen[w.owned].open) == (1, 3, 2)
    # Which ones, too: the graph's arrows are drawn from the same read.
    assert seen[w.owned].ids == frozenset({w.stray, more.third, done})
    for quiet in (w.stray, trashed, more.third):
        assert (seen[quiet].done, seen[quiet].total, seen[quiet].open) == (0, 0, 0), quiet
        assert seen[quiet].ids == frozenset(), quiet
    # Ada sees the private blocker too.
    assert dependencies.blockers(db.read, ada.id, [w.owned])[w.owned].open == 3
    assert dependencies.blockers(db.read, bo.id, []) == {}


def test_the_reads_and_the_loop_check_use_indexes(db, people, world):
    """Every statement here runs per page or per change, so its lookups must be index searches:
    a plan may scan only what the query builds itself (its `WITH` tables, `json_each`'s ids)."""
    from cairn.db import dependencies

    _, bo, _, _ = people
    w = world
    for blocker in range(30):
        wait(db, make_task(db, people[0], w.conference, f"Step {blocker}"), w.owned)
    params = {"me": bo.id, "task": w.owned, "blocker": w.stray, "ids": json.dumps([w.owned])}
    for query in (dependencies._OF_TASK, dependencies._BLOCKERS, dependencies._WALK):
        plan = [r["detail"] for r in db.read.execute(f"EXPLAIN QUERY PLAN {query}", params)]
        built = {"json_each", *re.findall(r"\b(\w+)(?:\([\w\s,]*\))? AS \(", query)}
        scans = re.findall(r"\bSCAN (?!CONSTANT ROW)(?:TABLE )?(\w+)", "\n".join(plan))
        scanned = set(scans) - built
        assert plan and not scanned, f"scans {sorted(scanned)}:\n" + "\n".join(plan)
