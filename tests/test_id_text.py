"""Ids that only look like digits: text `str.isdigit` takes but no row id can be.

"²" passes `isdigit` and `int()` refuses it; 5000 ASCII digits pass and `int()` refuses them
past its 4300-digit limit; 2**63 reads fine and SQLite refuses to bind it. Each place that
reads an id from request text answers all three exactly as it answers a well-formed id that
names no row, and changes nothing that id wouldn't change. Ids read through `cairn.ids`.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest

from cairn import ids
from cairn.db import fields
from cairn.web.mcp import NOT_FOUND
from tests.test_editing import api_for, db, people, snapshot, world  # noqa: F401
from tests.test_mcp import session_for, unchanged
from tests.test_projects import sign_in

ODD = {"superscript": "²", "5000 digits": "9" * 5000, "2**63": str(2**63)}
MISSING = "999999"  # well formed, and no row has it


# Each site: a name, and a function that sends `raw` where the site reads an id, given the
# browser and the world, and returns the response.
Send = Callable[[Any, Any, str], Any]


def _post(path: str, data: Callable[[Any, str], dict[str, str]]) -> Send:
    return lambda browser, w, raw: browser.post(path.format(w=w), data(w, raw), htmx=True)


SITES: dict[str, Send] = {
    "a task's assignee": _post("/t/{w.owned}", lambda w, raw: {"assignee_id": raw}),
    "a task's owning team": _post("/t/{w.owned}", lambda w, raw: {"team_id": raw}),
    "a new task's section": _post(
        "/p/{w.conference}/tasks", lambda w, raw: {"title": "Print the badges", "section": raw}
    ),
    "a drop's project": _post("/t/{w.stray}/move", lambda w, raw: {"project": raw}),
    "a drop's section": _post(
        "/t/{w.stray}/move", lambda w, raw: {"project": str(w.conference), "section": raw}
    ),
    "a drop's task above": _post(
        "/t/{w.stray}/move",
        lambda w, raw: {"project": str(w.conference), "section": str(w.program), "above": raw},
    ),
    "a drop's task below": _post(
        "/t/{w.stray}/move",
        lambda w, raw: {"project": str(w.conference), "section": str(w.program), "below": raw},
    ),
    "a home's place": _post("/t/{w.owned}/homes", lambda w, raw: {"place": f"{raw}:"}),
    "a home's place section": _post(
        "/t/{w.owned}/homes", lambda w, raw: {"place": f"{w.inbox[w.ada]}:{raw}"}
    ),
    "a home's project": _post("/t/{w.owned}/homes", lambda w, raw: {"project": raw}),
    "a home's section": _post(
        "/t/{w.owned}/homes", lambda w, raw: {"project": str(w.inbox[w.ada]), "section": raw}
    ),
    "a person on a task": _post("/t/{w.owned}/people", lambda w, raw: {"user": raw}),
    "a blocker": _post("/t/{w.owned}/blockers", lambda w, raw: {"blocker": raw}),
    "a team's new member": _post(
        "/admin/teams/{w.committee}/members", lambda w, raw: {"user": raw}
    ),
    "a dropped section's neighbour above": _post(
        "/s/{w.later}/move", lambda w, raw: {"above": raw}
    ),
    "a dropped section's neighbour below": _post(
        "/s/{w.later}/move", lambda w, raw: {"below": raw}
    ),
    "a project's new editor": _post(
        "/p/{w.conference}/editors", lambda w, raw: {"editor": f"user:{raw}"}
    ),
    "a project's new editor team": _post(
        "/p/{w.conference}/editors", lambda w, raw: {"editor": f"team:{raw}"}
    ),
    "a fold's section": _post(
        "/p/{w.conference}/view/fold", lambda w, raw: {"section": raw, "folded": "1"}
    ),
    "a grouping's field": _post("/p/{w.conference}/view", lambda w, raw: {"group": f"field:{raw}"}),
    "a lane's grouping field": _post(
        "/p/{w.conference}/tasks",
        lambda w, raw: {"title": "Print the badges", "group": f"field:{raw}", "value": "1"},
    ),
}


@pytest.fixture
def signed_in(db, people, world, browser):  # noqa: F811
    w = world
    w.ada = people[0].id
    sign_in(browser, "ada")
    return w


def _answer(response) -> tuple[int, str]:
    return response.status_code, response.text


@pytest.mark.parametrize("raw", ODD.values(), ids=ODD.keys())
@pytest.mark.parametrize("site", SITES.keys())
def test_odd_id_text_answers_as_a_missing_id(db, signed_in, browser, site, raw):  # noqa: F811
    send = SITES[site]
    status, text = _answer(send(browser, signed_in, MISSING))
    assert status < 500
    after_missing = snapshot(db)
    # A refusal may quote what was sent, so the missing id's answer is read with `raw` in it.
    assert _answer(send(browser, signed_in, raw)) == (status, text.replace(MISSING, raw))
    assert snapshot(db) == after_missing


def test_the_api_reads_an_assignee_and_team_past_the_range_as_missing(
    client,
    db,  # noqa: F811
    people,  # noqa: F811
    world,  # noqa: F811
    browser,
):
    api = api_for(client, browser, "ada")
    for key in ("assignee_id", "team_id"):
        expected = api("PATCH", f"/tasks/{world.owned}", {key: int(MISSING)})
        assert expected.status_code == 400, expected.text
        before = snapshot(db)
        got = api("PATCH", f"/tasks/{world.owned}", {key: 2**63})
        assert (got.status_code, got.json()) == (400, expected.json()), key
        assert snapshot(db) == before


@pytest.mark.parametrize("raw", ODD.values(), ids=ODD.keys())
def test_a_lane_past_the_range_is_refused(db, signed_in, browser, raw):  # noqa: F811
    w = signed_in
    lane = f"team/{raw}"
    before = snapshot(db)
    got = browser.post(
        f"/p/{w.conference}/view/fold",
        {"section": str(w.program), "lane": lane, "folded": "1"},
        htmx=True,
    )
    assert got.status_code == 400
    assert got.text == f"lane: \"{lane}\" isn't one of this list's lanes."
    assert snapshot(db) == before


@pytest.mark.parametrize("raw", ODD.values(), ids=ODD.keys())
def test_a_number_s_places_that_are_no_number_are_refused(db, signed_in, browser, raw):  # noqa: F811
    w = signed_in
    with db.write() as conn:
        hours = fields.create(conn, name="Hours", type="number", created_by=w.ada)
        fields.add_column(conn, w.conference, hours)
    before = snapshot(db)
    for path, data in (
        (f"/p/{w.conference}/fields", {"name": "Cost", "type": "number"}),
        (f"/f/{hours}", {}),
    ):
        expected = browser.post(path, {**data, "precision": "7"}, htmx=True)
        assert "Decimal places go from 0 to 6." in expected.text, path
        got = browser.post(path, {**data, "precision": raw}, htmx=True)
        assert _answer(got) == _answer(expected), path
    assert snapshot(db) == before


def test_a_well_formed_id_still_reads_with_leading_zeros(db, people, signed_in, browser):  # noqa: F811
    w = signed_in
    bo = people[1]
    got = browser.post(f"/t/{w.owned}", {"assignee_id": f"00{bo.id}"}, htmx=True)
    assert got.status_code < 300, got.text
    assignee = db.read.execute("SELECT assignee_id FROM task WHERE id = ?", (w.owned,))
    assert assignee.fetchone()[0] == bo.id
    got = browser.post(
        f"/p/{w.conference}/view/fold",
        {"section": f"0{w.program}", "lane": f"team/00{w.committee}", "folded": "1"},
        htmx=True,
    )
    assert got.status_code == 204, got.text


def test_the_reader():
    assert ids.read("42") == 42
    assert ids.read("0042") == 42
    assert ids.read("0") == 0
    assert ids.read(str(ids.ID_MAX)) == ids.ID_MAX
    assert ids.read("0" * 5000 + "7") == 7
    # What `isdigit` refuses is no id, as it always was.
    for text in (None, "", " 4", "4 ", "+4", "-4", "4.0", "1_0", "four"):
        assert ids.read(text) is None, text
    # What it takes and no row id can be is an id no row has.
    for text in ("²", "٣", "9" * 5000, str(ids.ID_MAX + 1)):
        assert ids.read(text) == ids.NOWHERE, text


# Ids the frameworks hand over as integers: a path segment, an API body, a tool's argument. One
# past SQLite's largest names no row, and answers as one that doesn't exist.

BIG = 2**63


@pytest.mark.parametrize(
    "path",
    ["/t/{id}", "/p/{id}", "/c/{id}/edit", "/teams/{id}"],
)
@pytest.mark.parametrize("htmx", [False, True], ids=["page", "htmx"])
def test_a_path_id_past_the_range_answers_as_a_missing_one(signed_in, browser, path, htmx):
    headers = {"hx-request": "true"} if htmx else {}
    expected = browser.get(path.format(id=MISSING), headers=headers)
    assert expected.status_code == 404
    got = browser.get(path.format(id=BIG), headers=headers)
    assert _answer(got) == _answer(expected)


def test_a_posted_path_id_past_the_range_changes_nothing(db, signed_in, browser):  # noqa: F811
    before = snapshot(db)
    expected = browser.post(f"/t/{MISSING}", {"title": "Renamed"}, htmx=True)
    got = browser.post(f"/t/{BIG}", {"title": "Renamed"}, htmx=True)
    assert expected.status_code == 404
    assert _answer(got) == _answer(expected)
    assert snapshot(db) == before


API_PATHS = [
    ("GET", "/tasks/{id}", None),
    ("PATCH", "/tasks/{id}", {"title": "Renamed"}),
    ("GET", "/projects/{id}/tasks", None),
    ("POST", "/tasks/{id}/blocked-by", {"blocked_by": 1}),
    ("DELETE", "/comments/{id}", None),
    ("GET", "/attachments/{id}", None),
]


@pytest.mark.parametrize("method,path,body", API_PATHS, ids=[f"{m} {p}" for m, p, _ in API_PATHS])
def test_an_api_path_id_past_the_range_answers_as_a_missing_one(
    client,
    db,  # noqa: F811
    people,  # noqa: F811
    world,  # noqa: F811
    browser,
    method,
    path,
    body,
):
    api = api_for(client, browser, "ada")
    expected = api(method, path.format(id=MISSING), body)
    assert expected.status_code == 404
    before = snapshot(db)
    got = api(method, path.format(id=BIG), body)
    assert (got.status_code, got.json()) == (404, expected.json())
    assert snapshot(db) == before


def _api_bodies(w) -> dict[str, tuple[str, str, dict]]:
    return {
        "a new task's section": (
            "POST",
            f"/projects/{w.conference}/tasks",
            {"title": "x", "section_id": BIG},
        ),
        "a task's new section": ("PATCH", f"/tasks/{w.owned}", {"section_id": BIG}),
        "a home's project": ("POST", f"/tasks/{w.owned}/homes", {"project_id": BIG}),
        "a home's section": (
            "POST",
            f"/tasks/{w.owned}/homes",
            {"project_id": w.conference, "section_id": BIG},
        ),
        "a blocker": ("POST", f"/tasks/{w.owned}/blocked-by", {"blocked_by": BIG}),
        "a column's field": ("POST", f"/projects/{w.conference}/fields", {"field_id": BIG}),
        "a new field's project": (
            "POST",
            "/fields",
            {"project_id": BIG, "name": "Cost", "type": "text"},
        ),
    }


def test_an_api_body_id_past_the_range_is_not_found(client, db, people, world, browser):  # noqa: F811
    api = api_for(client, browser, "ada")
    for name, (method, path, body) in _api_bodies(world).items():
        before = snapshot(db)
        got = api(method, path, body)
        assert (got.status_code, got.json()) == (404, {"error": "not found"}), name
        assert snapshot(db) == before, name


def _tools(w) -> dict[str, tuple[str, dict]]:
    return {
        "get_task": ("get_task", {"task_id": BIG}),
        "list_tasks": ("list_tasks", {"project_id": BIG}),
        "list_attachments": ("list_attachments", {"task_id": BIG}),
        "update_task's task": ("update_task", {"task_id": BIG, "title": "Renamed"}),
        "update_task's section": ("update_task", {"task_id": w.owned, "section_id": BIG}),
        "create_task's section": (
            "create_task",
            {"project_id": w.conference, "title": "x", "section_id": BIG},
        ),
        "add_dependency's task": ("add_dependency", {"task_id": BIG, "blocked_by": w.stray}),
        "add_dependency's blocker": ("add_dependency", {"task_id": w.owned, "blocked_by": BIG}),
        "remove_dependency's blocker": (
            "remove_dependency",
            {"task_id": w.owned, "blocked_by": BIG},
        ),
        "add_field_to_project's field": (
            "add_field_to_project",
            {"project_id": w.conference, "field_id": BIG},
        ),
        "add_field_to_project's project": (
            "add_field_to_project",
            {"project_id": BIG, "field_id": w.venue},
        ),
    }


@pytest.mark.parametrize("as_digits", [False, True], ids=["number", "digits"])
def test_a_tool_id_past_the_range_is_not_found(client, db, people, world, browser, as_digits):  # noqa: F811
    session = session_for(client, browser, "ada")
    before = unchanged(db)
    for name, (tool, arguments) in _tools(world).items():
        sent = {k: str(v) if as_digits and v == BIG else v for k, v in arguments.items()}
        assert session.refusal(tool, **sent) == NOT_FOUND, name
    assert unchanged(db) == before


def test_a_tool_reads_an_assignee_and_team_past_the_range_as_missing(
    client,
    db,  # noqa: F811
    people,  # noqa: F811
    world,  # noqa: F811
    browser,
):
    session = session_for(client, browser, "ada")
    before = unchanged(db)
    for key in ("assignee_id", "team_id"):
        expected = session.refusal("update_task", task_id=world.owned, **{key: int(MISSING)})
        assert session.refusal("update_task", task_id=world.owned, **{key: BIG}) == expected
    assert unchanged(db) == before


def test_a_tool_path_id_of_odd_text_is_not_found(client, db, people, world, browser):  # noqa: F811
    session = session_for(client, browser, "ada")
    for raw in ODD.values():
        got = session.refusal("add_field_to_project", project_id=raw, field_id=world.venue)
        assert got == NOT_FOUND, raw[:12]
        got = session.refusal("remove_dependency", task_id=world.owned, blocked_by=raw)
        assert got == NOT_FOUND, raw[:12]
