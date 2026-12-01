"""Custom fields through `/api/v1` and the MCP: a task's values by the names and labels a person
sees as well as by ids, listing the field library and a project's fields, showing a library field
on a project, and creating a field there.

Each MCP tool is the API's action called as the key's owner, so the two surfaces must answer
alike: the same rights, the same refusals in the same words, the same history. Every test that
takes `surface` runs twice, once through `/api/v1` with a bearer token and once through the
MCP's tools, and asserts the same things of both; only the status code is the API's alone.
"""

# The made-up people and world of tests/test_editing.py are its fixtures, used here by name.
# ruff: noqa: F811

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from fastmcp.exceptions import ToolError

from cairn.db import fields
from cairn.web import mcp
from cairn.web.filters import COLOURS
from tests.test_editing import api_for, db, people, world  # noqa: F401
from tests.test_field_activity import entries
from tests.test_fields import add_field, option_ids
from tests.test_mcp import history, session_for, unchanged
from tests.test_projects import make_project, sign_in

DOCS = Path(__file__).resolve().parent.parent / "docs"
VALUES_RULE = (
    "Only the assignee, the owning team and the project's editors can change this task's fields."
)


# Both surfaces, behind one small adapter ---------------------------------------------------


@dataclass
class Answer:
    ok: bool
    data: Any
    error: str | None
    status: int | None  # the API's; None through the MCP


class Api:
    """One person's calls through `/api/v1`, with a key minted in their settings."""

    def __init__(self, call) -> None:
        self.call = call

    def _answer(self, response) -> Answer:
        body = response.json()
        if response.is_success:
            return Answer(True, body, None, response.status_code)
        return Answer(False, body, body.get("error"), response.status_code)

    def update_task(self, task_id: int, **changes: Any) -> Answer:
        return self._answer(self.call("PATCH", f"/tasks/{task_id}", changes))

    def list_fields(self, project_id: int | None = None) -> Answer:
        url = "/fields" if project_id is None else f"/projects/{project_id}/fields"
        return self._answer(self.call("GET", url))

    def add_field(self, project_id: int, field_id: int) -> Answer:
        body = {"field_id": field_id}
        return self._answer(self.call("POST", f"/projects/{project_id}/fields", body))

    def create_field(self, **body: Any) -> Answer:
        return self._answer(self.call("POST", "/fields", body))


class Mcp:
    """One person's calls through the MCP's tools, with a key minted in their settings."""

    def __init__(self, session) -> None:
        self.session = session

    def _answer(self, tool: str, **arguments: Any) -> Answer:
        try:
            return Answer(True, self.session.call(tool, **arguments), None, None)
        except ToolError as refused:
            return Answer(False, None, str(refused), None)

    def update_task(self, task_id: int, **changes: Any) -> Answer:
        return self._answer("update_task", task_id=task_id, **changes)

    def list_fields(self, project_id: int | None = None) -> Answer:
        if project_id is None:
            return self._answer("list_fields")
        return self._answer("list_fields", project_id=project_id)

    def add_field(self, project_id: int, field_id: int) -> Answer:
        return self._answer("add_field_to_project", project_id=project_id, field_id=field_id)

    def create_field(self, **arguments: Any) -> Answer:
        return self._answer("create_field", **arguments)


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


@pytest.fixture
def fields_world(db, people, world):
    """`world`, with Conference showing a field of every other kind: Hours (a number, one
    place, in h), Decide by (a date), Lead (a person) and Tags (a multi select with two live
    options labelled alike but for case, and an archived one). Stage gains Review and Final.
    Ada's private Sketches project shows Mood, a field no one else can reach."""
    ada, *_ = people
    w = world
    sketches = make_project(db, ada, "Sketches", visibility="private")
    with db.write() as conn:
        review = fields.add_option(conn, w.stage, "Review", "lilac")
        final = fields.add_option(conn, w.stage, "Final", "mint")
        hours = fields.create(
            conn,
            name="Hours",
            type="number",
            created_by=ada.id,
            settings={"precision": 1, "unit": "h"},
        )
        decide = fields.create(conn, name="Decide by", type="date", created_by=ada.id)
        lead = fields.create(conn, name="Lead", type="person", created_by=ada.id)
        tags = fields.create(conn, name="Tags", type="multi_select", created_by=ada.id)
        tag = {
            label: fields.add_option(conn, tags, label, colour)
            for label, colour in (
                ("Catering", "peach"),
                ("AV", "teal"),
                ("Signage", "butter"),
                ("Badges", "rose"),
                ("badges", "coral"),
                ("Posters", "sand"),
            )
        }
        fields.archive_option(conn, tag["Posters"])
        for fld in (hours, decide, lead, tags):
            fields.add_column(conn, w.conference, fld)
        mood = fields.create(conn, name="Mood", type="text", created_by=ada.id)
        fields.add_column(conn, sketches, mood)
    return SimpleNamespace(
        **vars(w),
        review=review,
        final=final,
        hours=hours,
        decide=decide,
        lead=lead,
        tags=tags,
        tag=tag,
        sketches=sketches,
        mood=mood,
    )


def field_rows(db, task_id: int) -> list[tuple[str, bool, Any]]:
    """The task's custom-field history, oldest first: (field:<id>, via_api, after)."""
    return [row for row in history(db, task_id) if row[0].startswith("field:")]


def activity_count(db) -> int:
    return db.read.execute("SELECT count(*) FROM activity").fetchone()[0]


def columns(db, project_id: int) -> list[int]:
    return [f.id for f in fields.columns(db.read, project_id)]


def column_rows(db, project_id: int) -> list[tuple[bool, Any, Any]]:
    """A project's column history, oldest first: (via_api, before, after)."""
    rows = db.read.execute(
        "SELECT via_api, before, after FROM activity WHERE target_kind = 'project'"
        " AND target_id = ? AND field = 'column' ORDER BY id",
        (project_id,),
    ).fetchall()
    return [(bool(r["via_api"]), json.loads(r["before"]), json.loads(r["after"])) for r in rows]


# Values --------------------------------------------------------------------------------------


def test_values_by_id_name_and_label(db, people, fields_world, surface):
    """A value by its field's name or id; a single select's option by its label (case and
    extra spaces aside) or its id; a person by id; null clears. Each value that changes is one
    row in the task's history, made through the API."""
    _ada, bo, *_ = people
    w = fields_world
    ada = surface("ada")

    named = ada.update_task(
        w.owned,
        fields={
            "Venue": "Hall B",
            str(w.hours): 7.5,
            "Decide by": "2026-12-15",
            "Stage": "  review ",
            "Lead": bo.id,
        },
    )
    assert named.ok, named.error
    shown = named.data["fields"]
    assert shown["Venue"] == "Hall B"
    assert shown["Hours"] == 7.5
    assert shown["Decide by"] == "2026-12-15"
    assert shown["Stage"] == {"id": w.review, "label": "Review"}
    assert shown["Lead"] == {"id": bo.id, "name": "Bo Example"}

    by_id = ada.update_task(w.owned, fields={"Stage": w.draft})
    assert by_id.ok, by_id.error
    assert by_id.data["fields"]["Stage"] == {"id": w.draft, "label": "Draft"}

    cleared = ada.update_task(w.owned, fields={"Venue": None, "Lead": None})
    assert cleared.ok, cleared.error
    assert cleared.data["fields"]["Venue"] is None and cleared.data["fields"]["Lead"] is None

    assert field_rows(db, w.owned) == [
        (f"field:{w.venue}", True, "Hall B"),
        (f"field:{w.hours}", True, 7.5),
        (f"field:{w.decide}", True, "2026-12-15"),
        (f"field:{w.stage}", True, w.review),
        (f"field:{w.lead}", True, bo.id),
        (f"field:{w.stage}", True, w.draft),
        (f"field:{w.venue}", True, None),
        (f"field:{w.lead}", True, None),
    ]


def test_a_multi_select_takes_labels_and_replaces_the_set(db, fields_world, surface):
    """A multi select takes a list of labels or ids, mixed, and replaces the whole set."""
    w = fields_world
    ada = surface("ada")

    first = ada.update_task(w.owned, fields={"Tags": ["catering", " AV "]})
    assert first.ok, first.error
    assert [t["label"] for t in first.data["fields"]["Tags"]] == ["Catering", "AV"]

    mixed = ada.update_task(w.owned, fields={"Tags": [w.tag["AV"], "signage"]})
    assert mixed.ok, mixed.error
    assert [t["label"] for t in mixed.data["fields"]["Tags"]] == ["AV", "Signage"]

    emptied = ada.update_task(w.owned, fields={"Tags": []})
    assert emptied.ok, emptied.error
    assert emptied.data["fields"]["Tags"] == []

    assert field_rows(db, w.owned) == [
        (f"field:{w.tags}", True, sorted([w.tag["Catering"], w.tag["AV"]])),
        (f"field:{w.tags}", True, sorted([w.tag["AV"], w.tag["Signage"]])),
        (f"field:{w.tags}", True, None),
    ]


def test_ids_keep_working_as_before(client, browser, db, fields_world):
    """Every body that worked before names and labels means what it meant: a field by its id
    as a string key, an option by its id (a number, or digits), the `{id, …}` object a task
    reads back, and a multi select's ids in a list."""
    w = fields_world
    api = api_for(client, browser, "ada")

    by_ids = api(
        "PATCH",
        f"/tasks/{w.owned}",
        {
            "fields": {
                str(w.venue): "Hall B",
                str(w.stage): str(w.final),
                str(w.tags): [w.tag["AV"], str(w.tag["Catering"])],
            }
        },
    )
    assert by_ids.status_code == 200, by_ids.text
    shown = by_ids.json()["fields"]
    assert shown["Venue"] == "Hall B"
    assert shown["Stage"] == {"id": w.final, "label": "Final"}
    assert [t["label"] for t in shown["Tags"]] == ["Catering", "AV"]

    for value in (w.draft, {"id": w.review, "label": "Review"}):
        again = api("PATCH", f"/tasks/{w.owned}", {"fields": {str(w.stage): value}})
        assert again.status_code == 200, again.text
    assert again.json()["fields"]["Stage"] == {"id": w.review, "label": "Review"}


def test_a_key_of_digits_is_an_id_first(db, people, fields_world, surface):
    """A key of digits that is one of the task's fields' ids is that field, even when another
    field is named with those digits; that one is reached by its own id. A select's label of
    digits that is none of its options' ids is a label."""
    ada_user, *_ = people
    w = fields_world
    with db.write() as conn:
        digits = fields.create(conn, name=str(w.venue), type="text", created_by=ada_user.id)
        fields.add_column(conn, w.conference, digits)
        year = fields.add_option(conn, w.stage, "2026", "sand")
    assert 2026 not in {o["id"] for o in fields.options(db.read, w.stage, archived=True)}
    ada = surface("ada")

    venue = ada.update_task(w.owned, fields={str(w.venue): "Hall C"})
    assert venue.ok, venue.error
    assert venue.data["fields"]["Venue"] == "Hall C"
    assert venue.data["field_ids"][str(w.venue)] == digits
    assert venue.data["fields"][str(w.venue)] is None

    own = ada.update_task(w.owned, fields={str(digits): "By its own id"})
    assert own.ok, own.error
    assert own.data["fields"][str(w.venue)] == "By its own id"
    assert own.data["fields"]["Venue"] == "Hall C"

    label = ada.update_task(w.owned, fields={"Stage": "2026"})
    assert label.ok, label.error
    assert label.data["fields"]["Stage"] == {"id": year, "label": "2026"}


# Each refused value, and the error that names its key. The good value and the title beside it
# show that the whole request rolls back.
REFUSED = {
    "unknown-name": (
        lambda w: {"Nowhere": "x"},
        "fields: Nowhere isn't one of this task's fields.",
    ),
    "unknown-label": (
        lambda w: {"Stage": "Bloom"},
        'fields: Stage: no option is labelled "Bloom".',
    ),
    "shared-label": (
        lambda w: {"Tags": ["badges"]},
        'fields: Tags: more than one option is labelled "badges"; give its id.',
    ),
    "archived-label": (
        lambda w: {"Tags": ["Posters"]},
        'fields: Tags: "Posters" is archived.',
    ),
    "archived-id": (
        lambda w: {"Tags": [w.tag["Posters"]]},
        "fields: Tags: That isn't one of this field's options.",
    ),
    "wrong-type": (lambda w: {"Hours": "lots"}, "fields: Hours: That isn't a number."),
}


@pytest.mark.parametrize("case", list(REFUSED))
def test_a_refused_value_changes_and_logs_nothing(db, fields_world, surface, case):
    """Any value refused refuses the whole request: nothing changes, nothing is logged, and
    the answer names the key it refused."""
    w = fields_world
    values, expected = REFUSED[case]
    ada = surface("ada")
    before, logged = unchanged(db), activity_count(db)

    refused = ada.update_task(
        w.owned, title="Renamed", fields={"Venue": "Rolled back", **values(w)}
    )
    assert not refused.ok
    assert refused.error == expected
    if surface.name == "api":
        assert refused.status == 400
    assert unchanged(db) == before
    assert activity_count(db) == logged


def test_values_need_the_right(db, fields_world, surface):
    """Cy sees the task but may not change it: the rule's sentence, and nothing changes."""
    w = fields_world
    cy = surface("cy")
    before, logged = unchanged(db), activity_count(db)

    refused = cy.update_task(w.owned, fields={str(w.venue): "Hall Z"})
    assert not refused.ok
    assert refused.error == VALUES_RULE
    if surface.name == "api":
        assert refused.status == 403
    assert unchanged(db) == before
    assert activity_count(db) == logged


def test_update_task_describes_fields(client, browser, people):
    """The tool list says what `fields` takes, and so do both docs."""
    session = session_for(client, browser, "ada")
    tools = {t.name: t for t in session.run(lambda s: s.list_tools())}
    update = tools["update_task"]
    described = update.input_schema["properties"]["fields"]["description"]
    for phrase in ("id or its name", "field_ids", "id or label", "multi select", "null"):
        assert phrase in described, phrase
    assert "custom-field values" in update.description

    for doc in ("api.md", "mcp.md"):
        text = " ".join((DOCS / doc).read_text().split())
        for phrase in ("a field's id or its name", "an option's id or its label"):
            assert phrase in text, (doc, phrase)


# Listing fields ------------------------------------------------------------------------------


def test_list_fields(db, people, fields_world, surface):
    """The library by name, and a project's fields in column order. Each field carries its
    id, name and type, a number's places and unit, and a select's live options in order with
    their ids, labels and colours. A private project's field stays out of reach of anyone
    who can't see that project."""
    ada_user, *_ = people
    w = fields_world
    with db.write() as conn:  # a field Ada made that no project shows yet, a number with no unit
        seats = fields.create(
            conn, name="Seats", type="number", created_by=ada_user.id, settings={"precision": 0}
        )
    ada, bo = surface("ada"), surface("bo")

    library = ada.list_fields()
    assert library.ok, library.error
    if surface.name == "api":
        assert library.status == 200
    by_name = {f["name"]: f for f in library.data}
    assert [f["name"] for f in library.data] == [
        "Decide by",
        "Hours",
        "Lead",
        "Mood",
        "Seats",
        "Stage",
        "Tags",
        "Venue",
    ]
    assert by_name["Stage"] == {
        "id": w.stage,
        "name": "Stage",
        "type": "single_select",
        "precision": None,
        "unit": None,
        "options": [
            {"id": w.draft, "label": "Draft", "colour": "sky"},
            {"id": w.review, "label": "Review", "colour": "lilac"},
            {"id": w.final, "label": "Final", "colour": "mint"},
        ],
    }
    assert by_name["Hours"] == {
        "id": w.hours,
        "name": "Hours",
        "type": "number",
        "precision": 1,
        "unit": "h",
        "options": [],
    }
    assert by_name["Seats"] == {
        "id": seats,
        "name": "Seats",
        "type": "number",
        "precision": 0,
        "unit": None,
        "options": [],
    }
    assert by_name["Venue"]["type"] == "text" and by_name["Venue"]["options"] == []
    assert by_name["Venue"]["precision"] is None and by_name["Venue"]["unit"] is None
    assert [o["label"] for o in by_name["Tags"]["options"]] == [
        "Catering",
        "AV",
        "Signage",
        "Badges",
        "badges",
    ]  # Posters is archived

    project = ada.list_fields(w.conference)
    assert project.ok, project.error
    assert [f["id"] for f in project.data] == [
        w.venue,
        w.stage,
        w.hours,
        w.decide,
        w.lead,
        w.tags,
    ]
    assert project.data[1] == by_name["Stage"]

    # Bo can't see Sketches: its field isn't in his library, and its list is "not found".
    assert not {"Mood", "Seats"} & {f["name"] for f in bo.list_fields().data}
    hidden = bo.list_fields(w.sketches)
    assert not hidden.ok and hidden.error == "not found"
    if surface.name == "api":
        assert hidden.status == 404


# Adding a library field to a project ---------------------------------------------------------


def test_add_field_to_project(db, people, fields_world, surface):
    """A field from the caller's library becomes the project's last column, the project's
    history says so through the API, and the answer is the project's fields."""
    _ada, bo, *_ = people
    w = fields_world
    inbox = w.inbox[bo.id]
    bo_surface = surface("bo")

    hours = bo_surface.add_field(inbox, w.hours)
    assert hours.ok, hours.error
    if surface.name == "api":
        assert hours.status == 201
    assert [f["id"] for f in hours.data] == [w.hours]
    assert hours.data[0]["unit"] == "h"

    stage = bo_surface.add_field(inbox, w.stage)
    assert stage.ok, stage.error
    assert [f["name"] for f in stage.data] == ["Hours", "Stage"]
    assert stage.data[1]["options"][0] == {"id": w.draft, "label": "Draft", "colour": "sky"}
    assert columns(db, inbox) == [w.hours, w.stage]
    assert column_rows(db, inbox) == [
        (True, None, {"field": w.hours}),
        (True, None, {"field": w.stage}),
    ]


def test_adding_a_shown_field_changes_nothing(db, fields_world, surface):
    """Adding a field the project already shows changes nothing and logs nothing; the answer
    is the project's fields, as they were."""
    w = fields_world
    ada = surface("ada")
    listed = ada.list_fields(w.conference)
    before, logged = unchanged(db), activity_count(db)

    again = ada.add_field(w.conference, w.venue)
    assert again.ok, again.error
    if surface.name == "api":
        assert again.status == 201
    assert again.data == listed.data
    assert unchanged(db) == before
    assert activity_count(db) == logged


# Bo sees Conference but doesn't edit it, and can't see Ada's private Sketches. The rule is
# asked before the field is looked up, so a field id tells someone who can't edit nothing.
ADDING_REFUSED = {
    "unseen-project": (lambda w, bo: (w.sketches, w.venue), "not found", 404),
    "unseen-field": (lambda w, bo: (w.inbox[bo.id], w.mood), "not found", 404),
    "missing-field": (lambda w, bo: (w.inbox[bo.id], 999999), "not found", 404),
    "not-an-editor": (
        lambda w, bo: (w.conference, w.venue),
        "Only this project's editors can change its columns.",
        403,
    ),
    "not-an-editor-missing-field": (
        lambda w, bo: (w.conference, 999999),
        "Only this project's editors can change its columns.",
        403,
    ),
}


@pytest.mark.parametrize("case", list(ADDING_REFUSED))
def test_adding_refused(db, people, fields_world, surface, case):
    """A project the caller can't see, or a field outside their library, is "not found", as
    one that doesn't exist; a project they see but don't edit is the web's sentence. Nothing
    is shown or logged."""
    _ada, bo, *_ = people
    w = fields_world
    where, expected, status = ADDING_REFUSED[case]
    project_id, field_id = where(w, bo)
    bo_surface = surface("bo")
    before, logged = unchanged(db), activity_count(db)

    refused = bo_surface.add_field(project_id, field_id)
    assert not refused.ok
    assert refused.error == expected
    if surface.name == "api":
        assert refused.status == status
    assert unchanged(db) == before
    assert activity_count(db) == logged


def test_list_and_add_describe_themselves(client, browser, people):
    """The tool list says what each tool takes, who may call it and what it answers, and marks
    listing read-only and adding as a change that isn't destructive and can be repeated. Both
    docs name the tools and the routes."""
    session = session_for(client, browser, "ada")
    tools = {t.name: t for t in session.run(lambda s: s.list_tools())}

    listing, adding = tools["list_fields"], tools["add_field_to_project"]
    assert listing.annotations.read_only_hint is True
    assert adding.annotations.read_only_hint is not True
    assert adding.annotations.destructive_hint is False
    assert adding.annotations.idempotent_hint is True
    for phrase in ("library", "column order", "options", "precision", "unit", "project_id"):
        assert phrase in listing.description, phrase
    for phrase in ("last column", "editors", "library", "already", "list_fields"):
        assert phrase in adding.description, phrase
    assert listing.input_schema["properties"]["project_id"]["description"]
    for argument in ("project_id", "field_id"):
        assert adding.input_schema["properties"][argument]["description"], argument
    assert set(adding.input_schema["required"]) == {"project_id", "field_id"}

    mcp_doc = (DOCS / "mcp.md").read_text()
    for name in ("list_fields(project_id?)", "add_field_to_project(project_id, field_id)"):
        assert name in mcp_doc, name
    api_doc = (DOCS / "api.md").read_text()
    for route in ("GET /fields", "GET /projects/{id}/fields", "POST /projects/{id}/fields"):
        assert route in api_doc, route


# Creating a field ----------------------------------------------------------------------------


def library_counts(db) -> tuple[int, ...]:
    """How many fields, options, columns and log rows (both logs) the database holds."""
    tables = ("field", "field_option", "project_field", "activity", "field_activity")
    return tuple(db.read.execute(f"SELECT count(*) FROM {table}").fetchone()[0] for table in tables)


def test_create_field(db, fields_world, surface):
    """A project's editor makes a field there: it joins the library and shows as the
    project's last column, its options in the order given, each in the colour given or the
    next one round the wheel. The answer is the field as a list of fields shows it."""
    w = fields_world
    ada = surface("ada")

    phase = ada.create_field(
        project_id=w.conference,
        name="  Phase ",
        type="single_select",
        options=["Seed", {"label": "Bloom", "colour": "mint"}, {"label": "Fruit"}],
    )
    assert phase.ok, phase.error
    if surface.name == "api":
        assert phase.status == 201
    made = phase.data
    labels = option_ids(db, made["id"])
    assert made == {
        "id": made["id"],
        "name": "Phase",
        "type": "single_select",
        "precision": None,
        "unit": None,
        "options": [
            {"id": labels["Seed"], "label": "Seed", "colour": COLOURS[0]},
            {"id": labels["Bloom"], "label": "Bloom", "colour": "mint"},
            {"id": labels["Fruit"], "label": "Fruit", "colour": COLOURS[2]},
        ],
    }

    budget = ada.create_field(
        project_id=w.conference, name="Budget", type="number", precision=2, unit="EUR"
    )
    assert budget.ok, budget.error
    assert (budget.data["precision"], budget.data["unit"], budget.data["options"]) == (
        2,
        "EUR",
        [],
    )
    assert columns(db, w.conference)[-2:] == [made["id"], budget.data["id"]]
    listed = {f["name"]: f for f in ada.list_fields().data}
    assert listed["Phase"] == made and listed["Budget"] == budget.data


def test_creating_logs_as_the_web_does(db, browser, people, fields_world, surface):
    """A field made through the API writes the library entries the "+" dialog writes for the
    same field (the field, then each option), and the project's history its new column, every
    row marked as made through the API."""
    _ada, bo, *_ = people
    w = fields_world
    sign_in(browser, "bo")  # Bo makes the same field in his Inbox, through the dialog
    by_web = add_field(browser, w.inbox[bo.id], "Phase", "single_select", options="Seed\nBloom")
    browser.client.cookies.clear()
    ada = surface("ada")

    made = ada.create_field(
        project_id=w.conference, name="Phase", type="single_select", options=["Seed", "Bloom"]
    )
    assert made.ok, made.error
    field_id = made.data["id"]

    def plain(field: int) -> list[tuple]:
        names = {v: k for k, v in option_ids(db, field).items()}
        return [(names.get(o), what, b, a) for o, what, b, a in entries(db, field)]

    assert plain(field_id) == plain(by_web)
    assert [what for _, what, _, _ in plain(field_id)] == ["created"] * 3
    via = db.read.execute(
        "SELECT via_api FROM field_activity WHERE field_id = ?", (field_id,)
    ).fetchall()
    assert [r["via_api"] for r in via] == [1, 1, 1]
    assert column_rows(db, w.conference)[-1] == (True, None, {"field": field_id})


TOO_MANY = [f"Option {n}" for n in range(fields.OPTIONS_MAX + 1)]
# (who, the arguments besides project_id, Conference or Sketches, the answer, the API's status)
CREATING_REFUSED = {
    "unseen-project": ("bo", {"name": "X", "type": "text"}, "sketches", "not found", 404),
    "not-an-editor": (
        "bo",
        {"name": "X", "type": "text"},
        "conference",
        "Only this project's editors can change its columns.",
        403,
    ),
    "not-an-editor-bad-body": (
        "bo",
        {"name": " ", "type": "nonsense"},
        "conference",
        "Only this project's editors can change its columns.",
        403,
    ),
    "blank-name": (
        "ada",
        {"name": "  ", "type": "text"},
        "conference",
        "A field needs a name.",
        400,
    ),
    "long-name": (
        "ada",
        {"name": "x" * 61, "type": "text"},
        "conference",
        "Names stop at 60 characters.",
        400,
    ),
    "unknown-type": (
        "ada",
        {"name": "X", "type": "rating"},
        "conference",
        "Pick a kind of field: text, number, date, datetime, single_select, multi_select or"
        " person.",
        400,
    ),
    "options-on-text": (
        "ada",
        {"name": "X", "type": "text", "options": ["A"]},
        "conference",
        "Only a select has options.",
        400,
    ),
    "unknown-colour": (
        "ada",
        {"name": "X", "type": "single_select", "options": [{"label": "A", "colour": "gold"}]},
        "conference",
        "options[0]: Pick a colour: " + ", ".join(COLOURS) + ".",
        400,
    ),
    "blank-label": (
        "ada",
        {"name": "X", "type": "multi_select", "options": ["A", " "]},
        "conference",
        "options[1]: An option needs a name.",
        400,
    ),
    "repeated-label": (
        "ada",
        {"name": "X", "type": "single_select", "options": ["Seed", {"label": " seed"}]},
        "conference",
        'options[1]: "seed" is already an option.',
        400,
    ),
    "too-many-options": (
        "ada",
        {"name": "X", "type": "single_select", "options": TOO_MANY},
        "conference",
        f"A field holds up to {fields.OPTIONS_MAX} options.",
        400,
    ),
    "unknown-option-key": (
        "ada",
        {"name": "X", "type": "single_select", "options": [{"label": "A", "shade": "x"}]},
        "conference",
        "options[0]: Object contains unknown field `shade`",
        400,
    ),
    "seven-places": (
        "ada",
        {"name": "X", "type": "number", "precision": 7},
        "conference",
        "Decimal places go from 0 to 6.",
        400,
    ),
    "long-unit": (
        "ada",
        {"name": "X", "type": "number", "unit": "kilograms"},
        "conference",
        "Units stop at 8 characters.",
        400,
    ),
    "places-on-text": (
        "ada",
        {"name": "X", "type": "text", "precision": 2},
        "conference",
        "Only a number has decimal places.",
        400,
    ),
}


@pytest.mark.parametrize("case", list(CREATING_REFUSED))
def test_creating_refused(db, fields_world, surface, case):
    """A project the caller can't see is "not found"; one they see but don't edit is the web's
    sentence, whatever else is wrong with the request; a value that can't be stored is a 400
    with the reason. In every case nothing is created, shown or logged."""
    w = fields_world
    who, body, where, expected, status = CREATING_REFUSED[case]
    caller = surface(who)
    before, counted = unchanged(db), library_counts(db)

    refused = caller.create_field(project_id=getattr(w, where), **body)
    assert not refused.ok
    assert refused.error == expected
    if surface.name == "api":
        assert refused.status == status
    assert unchanged(db) == before
    assert library_counts(db) == counted


def test_a_name_in_the_library_is_refused(db, people, fields_world, surface):
    """A name a field in the caller's library already has, case and extra spaces aside, is
    refused (409) with the existing field's id, so the caller can add that one instead.
    Nothing is made."""
    _ada, bo, *_ = people
    w = fields_world
    ada, bo_surface = surface("ada"), surface("bo")
    before, counted = unchanged(db), library_counts(db)

    stage = ada.create_field(project_id=w.conference, name="  stage ", type="text")
    assert not stage.ok
    assert stage.error == (
        f'There\'s already a field named "Stage" in your library (id {w.stage}): add that one'
        " to the project instead."
    )
    # Hours is shown by Conference, a project Bo sees: it's in his library.
    hours = bo_surface.create_field(project_id=w.inbox[bo.id], name="HOURS", type="number")
    assert not hours.ok
    assert f"(id {w.hours})" in hours.error
    if surface.name == "api":
        assert (stage.status, stage.data["field_id"]) == (409, w.stage)
        assert (hours.status, hours.data["field_id"]) == (409, w.hours)
    assert unchanged(db) == before
    assert library_counts(db) == counted

    # Mood is in no library but Ada's, so Bo may use the name.
    mood = bo_surface.create_field(project_id=w.inbox[bo.id], name="Mood", type="text")
    assert mood.ok, mood.error


def test_the_web_still_shares_names_and_drops_blank_labels(db, browser, fields_world):
    """The "+" dialog is unchanged: it lets two fields share a name, and drops blank and
    repeated labels without a word."""
    w = fields_world
    sign_in(browser, "ada")
    form = {"name": "Stage", "type": "single_select", "options": "A\n\nA\nB"}
    answer = browser.post(f"/p/{w.conference}/fields", form, htmx=True)
    assert answer.status_code == 200, answer.text
    (second,) = [f.id for f in fields.columns(db.read, w.conference) if f.id != w.stage][-1:]
    assert fields.get(db.read, second).name == "Stage"
    assert list(option_ids(db, second)) == ["A", "B"]
    names = [f.name for f in fields.columns(db.read, w.conference)]
    assert names.count("Stage") == 2


def test_create_field_describes_itself(client, browser, people):
    """The tool list says what create_field takes, who may call it and what it answers, with
    the types and colours it takes as enums; it changes data but isn't destructive. The
    server's instructions say how custom fields work, and the docs name the tool and route."""
    session = session_for(client, browser, "ada")
    tools = {t.name: t for t in session.run(lambda s: s.list_tools())}
    create = tools["create_field"]
    assert create.annotations.read_only_hint is not True
    assert create.annotations.destructive_hint is False
    assert create.annotations.idempotent_hint is None
    for phrase in ("editors", "last column", "options", "list_fields", "add_field_to_project"):
        assert phrase in create.description, phrase
    arguments = create.input_schema["properties"]
    assert set(create.input_schema["required"]) == {"project_id", "name", "type"}
    for name in ("project_id", "name", "type", "options", "precision", "unit"):
        assert arguments[name]["description"], name
    assert arguments["type"]["enum"] == list(fields.TYPES)
    item = next(
        choice for choice in arguments["options"]["anyOf"] if choice.get("type") == "array"
    )["items"]
    option = next(choice for choice in item["anyOf"] if choice.get("type") == "object")
    assert option["properties"]["colour"]["enum"] == list(COLOURS)

    async def served(client) -> str | None:  # what a connecting client is told
        return client.instructions

    instructions = mcp.INSTRUCTIONS
    assert session.run(served) == instructions
    for phrase in ("list_fields", "create_field", "add_field_to_project", "update_task(fields"):
        assert phrase in instructions, phrase
    assert "A project's columns" in instructions

    mcp_doc = (DOCS / "mcp.md").read_text()
    assert "create_field(project_id, name, type, options?, precision?, unit?)" in mcp_doc
    api_doc = (DOCS / "api.md").read_text()
    assert "POST /fields" in api_doc and "409" in api_doc
