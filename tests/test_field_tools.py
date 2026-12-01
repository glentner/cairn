"""Custom fields through `/api/v1` and the MCP: a task's values by the names and labels a person
sees, as well as by ids.

Each MCP tool is the API's action called as the key's owner, so the two surfaces must answer
alike: the same rights, the same refusals in the same words, the same history. Every test that
takes `surface` runs twice, once through `/api/v1` with a bearer token and once through the
MCP's tools, and asserts the same things of both; only the status code is the API's alone.
"""

# The made-up people and world of tests/test_editing.py are its fixtures, used here by name.
# ruff: noqa: F811

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from fastmcp.exceptions import ToolError

from cairn.db import fields
from tests.test_editing import api_for, db, people, world  # noqa: F401
from tests.test_mcp import history, session_for, unchanged
from tests.test_projects import make_project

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
        return Answer(False, None, body.get("error"), response.status_code)

    def update_task(self, task_id: int, **changes: Any) -> Answer:
        return self._answer(self.call("PATCH", f"/tasks/{task_id}", changes))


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
