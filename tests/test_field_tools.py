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
from urllib.parse import quote

import pytest
from fastmcp.exceptions import ToolError

from cairn.db import fields, tasks
from cairn.web import mcp
from tests.test_editing import api_for, db, people, world  # noqa: F401
from tests.test_field_activity import entries
from tests.test_fields import add_field, option_ids
from tests.test_mcp import history, session_for, unchanged
from tests.test_projects import make_project, on_list, sign_in

DOCS = Path(__file__).resolve().parent.parent / "docs"
# The field types and option colours a person can pick, as the tools must offer them, written
# out rather than read from the code they check.
TYPES = ["text", "number", "date", "datetime", "single_select", "multi_select", "person", "team"]
COLOURS = [
    "sky",
    "lilac",
    "rose",
    "peach",
    "butter",
    "mint",
    "sage",
    "teal",
    "lavender",
    "coral",
    "sand",
    "slate",
]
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

    def get_task(self, task_id: int) -> Answer:
        return self._answer(self.call("GET", f"/tasks/{task_id}"))

    def list_tasks(self, project_id: int) -> Answer:
        return self._answer(self.call("GET", f"/projects/{project_id}/tasks"))

    def my_tasks(self) -> Answer:
        return self._answer(self.call("GET", "/my-tasks"))

    def list_fields(self, project_id: int | None = None) -> Answer:
        url = "/fields" if project_id is None else f"/projects/{project_id}/fields"
        return self._answer(self.call("GET", url))

    def add_field(self, project_id: int, field_id: int) -> Answer:
        body = {"field_id": field_id}
        return self._answer(self.call("POST", f"/projects/{project_id}/fields", body))

    def create_field(self, **body: Any) -> Answer:
        return self._answer(self.call("POST", "/fields", body))

    def add_field_as_sent(self, **arguments: Any) -> Answer:
        """The tool's arguments as its route takes them: the project in the path, the rest
        the body."""
        project = in_path(arguments.pop("project_id"))
        return self._answer(self.call("POST", f"/projects/{project}/fields", arguments))

    def search(self, query: str | None = None, **arguments: Any) -> Answer:
        """`GET /search`, the query as `q` and the rest as they are, in the query string."""
        given = {"q": query, **arguments}
        sent = "&".join(f"{k}={quote(str(v))}" for k, v in given.items() if v is not None)
        return self._answer(self.call("GET", f"/search?{sent}"))

    def list_fields_as_sent(self, **arguments: Any) -> Answer:
        """The project in the path, if any; anything else as the query, which the route
        ignores."""
        project = arguments.pop("project_id", None)
        url = "/fields" if project is None else f"/projects/{in_path(project)}/fields"
        query = "&".join(f"{key}={in_path(value)}" for key, value in arguments.items())
        return self._answer(self.call("GET", f"{url}?{query}" if query else url))


def in_path(value: Any) -> str:
    """A JSON value as a URL carries it."""
    return json.dumps(value) if isinstance(value, bool) or value is None else str(value)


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

    def get_task(self, task_id: int) -> Answer:
        return self._answer("get_task", task_id=task_id)

    def list_tasks(self, project_id: int) -> Answer:
        return self._answer("list_tasks", project_id=project_id)

    def my_tasks(self) -> Answer:
        return self._answer("my_tasks")

    def list_fields(self, project_id: int | None = None) -> Answer:
        if project_id is None:
            return self._answer("list_fields")
        return self._answer("list_fields", project_id=project_id)

    def add_field(self, project_id: int, field_id: int) -> Answer:
        return self._answer("add_field_to_project", project_id=project_id, field_id=field_id)

    def create_field(self, **arguments: Any) -> Answer:
        return self._answer("create_field", **arguments)

    def add_field_as_sent(self, **arguments: Any) -> Answer:
        return self._answer("add_field_to_project", **arguments)

    def list_fields_as_sent(self, **arguments: Any) -> Answer:
        return self._answer("list_fields", **arguments)

    def search(self, query: str | None = None, **arguments: Any) -> Answer:
        given = {"query": query, **arguments} if query is not None else arguments
        return self._answer("search", **given)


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

    # an option's id as a number, as digits with spaces around them, as the object read back
    for value, option in (
        (w.draft, w.draft),
        (f" {w.final} ", w.final),
        ({"id": w.review, "label": "Review"}, w.review),
    ):
        again = api("PATCH", f"/tasks/{w.owned}", {"fields": {str(w.stage): value}})
        assert again.status_code == 200, again.text
        assert again.json()["fields"]["Stage"]["id"] == option, value
    assert again.json()["fields"]["Stage"] == {"id": w.review, "label": "Review"}


def test_a_key_of_digits_is_an_id_first(db, people, fields_world, surface):
    """A key of digits that is one of the task's fields' ids is that field, even when another
    field is named with those digits; that one is shown, and reached, as `Name #<id>`, or by its
    own id. A select's label of digits that is none of its options' ids is a label."""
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
    keyed = f"{w.venue} #{digits}"  # its bare name would be Venue's id
    assert venue.data["field_ids"][keyed] == digits
    assert str(w.venue) not in venue.data["field_ids"]
    assert venue.data["fields"][keyed] is None

    own = ada.update_task(w.owned, fields={keyed: "By its key"})
    assert own.ok, own.error
    assert own.data["fields"][keyed] == "By its key"
    assert own.data["fields"]["Venue"] == "Hall C"
    by_id = ada.update_task(w.owned, fields={str(digits): "By its own id"})
    assert by_id.ok, by_id.error
    assert by_id.data["fields"][keyed] == "By its own id"

    label = ada.update_task(w.owned, fields={"Stage": "2026"})
    assert label.ok, label.error
    assert label.data["fields"]["Stage"] == {"id": year, "label": "2026"}


def test_a_key_of_digits_that_is_no_id_is_a_name(db, people, fields_world, surface):
    """A field named with digits that are none of the task's fields' ids is reached by that
    name: only digits that are an id are taken as one."""
    ada_user, *_ = people
    w = fields_world
    with db.write() as conn:
        year = fields.create(conn, name="2026", type="text", created_by=ada_user.id)
        fields.add_column(conn, w.conference, year)
    assert 2026 not in {f.id for f in fields.of_task(db.read, ada_user.id, w.owned)}

    named = surface("ada").update_task(w.owned, fields={"2026": "By its name"})
    assert named.ok, named.error
    assert named.data["fields"]["2026"] == "By its name"
    assert field_rows(db, w.owned) == [(f"field:{year}", True, "By its name")]


def test_a_key_of_other_digits_is_a_name(db, people, fields_world, surface):
    """A key of digits that aren't ASCII (here Arabic-Indic, spelling Venue's id) is a name:
    only ASCII digits are an id."""
    ada_user, *_ = people
    w = fields_world
    spelled = str(w.venue).translate(str.maketrans("0123456789", "٠١٢٣٤٥٦٧٨٩"))
    with db.write() as conn:
        other = fields.create(conn, name=spelled, type="text", created_by=ada_user.id)
        fields.add_column(conn, w.conference, other)

    named = surface("ada").update_task(w.owned, fields={spelled: "By its name"})
    assert named.ok, named.error
    assert named.data["fields"][spelled] == "By its name"
    assert named.data["fields"]["Venue"] is None
    assert field_rows(db, w.owned) == [(f"field:{other}", True, "By its name")]


def test_a_field_in_a_home_you_cant_see_has_no_key(db, fields_world, surface):
    """The task is also in Ada's private Sketches, which shows Mood. Bo may change the task's
    values but can't see Sketches: Mood's name, id and `Mood #<id>` each name none of the
    task's fields, and nothing changes."""
    w = fields_world
    with db.write() as conn:
        tasks.add_home(conn, w.owned, w.sketches)
    bo_surface = surface("bo")
    seen = bo_surface.update_task(w.owned, fields={"Venue": "Hall B"})
    assert seen.ok, seen.error
    assert "Mood" not in seen.data["field_ids"]
    before, logged = unchanged(db), activity_count(db)

    for key in ("Mood", str(w.mood), f"Mood #{w.mood}"):
        refused = bo_surface.update_task(w.owned, fields={key: "Peeked"})
        assert not refused.ok, key
        assert refused.error == f"fields: {key} isn't one of this task's fields."
        if surface.name == "api":
            assert refused.status == 400
    assert unchanged(db) == before
    assert activity_count(db) == logged


def test_every_key_a_read_shows_writes_its_field(
    client, browser, db, people, fields_world, surface
):
    """The task is in Conference and Beta. Conference shows Stage, a text field named exactly
    "Stage #<Stage's id>", and one named with Venue's id; Beta shows a second Stage and a text
    field named "Stage #<the second Stage's id>". Every read of the task (itself, each home's
    list, My Tasks) shows each field it shows once, by one key wherever it is read, never the
    bare shared "Stage"; and every key, written back, changes exactly the field it was shown
    for."""
    ada_user, bo, *_ = people
    w = fields_world
    beta = make_project(db, ada_user, "Beta")
    with db.write() as conn:
        literal = fields.create(conn, name=f"Stage #{w.stage}", type="text", created_by=ada_user.id)
        digits = fields.create(conn, name=str(w.venue), type="text", created_by=ada_user.id)
        second = fields.create(conn, name="Stage", type="text", created_by=ada_user.id)
        shadow = fields.create(conn, name=f"Stage #{second}", type="text", created_by=ada_user.id)
        for fld in (literal, digits):
            fields.add_column(conn, w.conference, fld)
        for fld in (shadow, second):  # the lookalike first, as a list's order may have it
            fields.add_column(conn, beta, fld)
        tasks.add_home(conn, w.owned, beta)
        tasks.update(conn, w.owned, {"assignee_id": ada_user.id})
    kinds = {f.id: f.type for f in fields.of_task(db.read, ada_user.id, w.owned)}
    # Two values of each type, taken in turn, so every write changes its field.
    values = {
        "number": (3, 4),
        "date": ("2026-12-15", "2026-12-16"),
        "person": (bo.id, ada_user.id),
        "single_select": ("Review", "Final"),
        "multi_select": (["AV"], ["Catering"]),
    }
    turns: dict[int, int] = {}
    ada = surface("ada")

    def row(answer: Answer) -> dict[str, Any]:
        assert answer.ok, answer.error
        data = answer.data
        return data if isinstance(data, dict) else next(t for t in data if t["id"] == w.owned)

    reads = {
        "task": lambda: row(ada.get_task(w.owned)),
        "Conference": lambda: row(ada.list_tasks(w.conference)),
        "Beta": lambda: row(ada.list_tasks(beta)),
        "mine": lambda: row(ada.my_tasks()),
    }
    shown = {name: read()["field_ids"] for name, read in reads.items()}
    everything = shown["task"]
    assert sorted(everything.values()) == sorted(kinds)  # each field once
    assert "Stage" not in everything
    assert everything[f"Stage #{w.stage}"] == w.stage
    assert everything[f"Stage #{second}"] == second
    assert shown["mine"] == everything
    for home, project in (("Conference", w.conference), ("Beta", beta)):
        assert sorted(shown[home].values()) == sorted(columns(db, project))
        assert shown[home] == {k: i for k, i in everything.items() if i in columns(db, project)}

    for name, keys in shown.items():
        for key, field_id in keys.items():
            turn = turns[field_id] = turns.get(field_id, -1) + 1
            kind = kinds[field_id]
            sent = f"{name}: {key}" if kind == "text" else values[kind][turn % 2]
            before = len(field_rows(db, w.owned))
            answer = ada.update_task(w.owned, fields={key: sent})
            assert answer.ok, (name, key, answer.error)
            assert answer.data["field_ids"] == everything, (name, key)
            written = [r[0] for r in field_rows(db, w.owned)[before:]]
            assert written == [f"field:{field_id}"], (name, key)


def test_a_field_you_cant_see_changes_no_key(db, people, fields_world, surface):
    """Ada's private Sketches shows a second Venue. Ada, who sees both, reads each as
    `Venue #<id>`. Bo, who can't see Sketches, reads Conference's as "Venue" on the task, on
    Conference's list and on My Tasks (the task is his team's), and writes it by that name, or
    by `Venue #<id>`, which still reaches a field whose name is its own."""
    ada_user, *_ = people
    w = fields_world
    with db.write() as conn:
        hidden = fields.create(conn, name="Venue", type="text", created_by=ada_user.id)
        fields.add_column(conn, w.sketches, hidden)
        tasks.add_home(conn, w.owned, w.sketches)
    ada, bo = surface("ada"), surface("bo")

    ada_keys = ada.get_task(w.owned).data["field_ids"]
    assert ada_keys[f"Venue #{w.venue}"] == w.venue and ada_keys[f"Venue #{hidden}"] == hidden
    assert "Venue" not in ada_keys
    reads = [
        bo.get_task(w.owned).data,
        next(t for t in bo.list_tasks(w.conference).data if t["id"] == w.owned),
        next(t for t in bo.my_tasks().data if t["id"] == w.owned),
    ]
    for read in reads:
        assert read["field_ids"]["Venue"] == w.venue
        assert not any(key.startswith("Venue #") for key in read["field_ids"])
    for key in ("Venue", f"Venue #{w.venue}"):
        written = bo.update_task(w.owned, fields={key: f"By {key}"})
        assert written.ok, (key, written.error)
    assert field_rows(db, w.owned) == [
        (f"field:{w.venue}", True, "By Venue"),
        (f"field:{w.venue}", True, f"By Venue #{w.venue}"),
    ]


def test_a_shared_name_that_reads_as_a_name_hash_id_is_refused(db, people, fields_world, surface):
    """Conference shows Venue and two text fields both named "Venue #<Venue's id>". Each of the
    two reads as `Venue #<Venue's id> #<id>`, and Venue keeps its name. The bare "Venue #<id>"
    is a name two fields have, so it is refused, naming their keys; it never writes Venue."""
    ada_user, *_ = people
    w = fields_world
    alias = f"Venue #{w.venue}"
    with db.write() as conn:
        one = fields.create(conn, name=alias, type="text", created_by=ada_user.id)
        two = fields.create(conn, name=alias, type="text", created_by=ada_user.id)
        for fld in (one, two):
            fields.add_column(conn, w.conference, fld)
    ada = surface("ada")
    shown = ada.get_task(w.owned).data["field_ids"]
    assert shown["Venue"] == w.venue
    assert shown[f"{alias} #{one}"] == one and shown[f"{alias} #{two}"] == two
    assert alias not in shown
    before, logged = unchanged(db), activity_count(db)

    refused = ada.update_task(w.owned, fields={alias: "Which?"})
    assert not refused.ok
    assert refused.error == (
        f'fields: {alias}: more than one of this task\'s fields is named "{alias}"; give the one'
        f' you mean as "{alias} #{one}" or "{alias} #{two}", or by its id.'
    )
    assert unchanged(db) == before
    assert activity_count(db) == logged


def test_names_like_shown_keys_are_keyed_in_turn(db, people, fields_world, surface):
    """Two Notes are each `Note #<id>`; a field named like the first's key is then keyed long
    too, and so is one named like that field's key. Each field is shown once and written back
    by its key."""
    ada_user, *_ = people
    w = fields_world
    with db.write() as conn:
        first = fields.create(conn, name="Note", type="text", created_by=ada_user.id)
        second = fields.create(conn, name="Note", type="text", created_by=ada_user.id)
        like = fields.create(conn, name=f"Note #{first}", type="text", created_by=ada_user.id)
        again = fields.create(
            conn, name=f"Note #{first} #{like}", type="text", created_by=ada_user.id
        )
        for fld in (first, second, like, again):
            fields.add_column(conn, w.conference, fld)
    ada = surface("ada")
    shown = ada.get_task(w.owned).data["field_ids"]
    expected = {
        f"Note #{first}": first,
        f"Note #{second}": second,
        f"Note #{first} #{like}": like,
        f"Note #{first} #{like} #{again}": again,
    }
    assert {k: i for k, i in shown.items() if k.startswith("Note")} == expected
    for key, field_id in expected.items():
        written = ada.update_task(w.owned, fields={key: f"By {key}"})
        assert written.ok, (key, written.error)
        assert field_rows(db, w.owned)[-1] == (f"field:{field_id}", True, f"By {key}")


def test_a_name_like_another_fields_name_hash_id_keeps_its_name(db, people, fields_world, surface):
    """Conference shows Note and a text field named exactly "Note #<Note's id>", each the only
    field of its name. Both keep their names, and "Note #<Note's id>" writes the field named
    that: a field's own name wins over reading the text as `Name #<id>`."""
    ada_user, *_ = people
    w = fields_world
    with db.write() as conn:
        note = fields.create(conn, name="Note", type="text", created_by=ada_user.id)
        alike = fields.create(conn, name=f"Note #{note}", type="text", created_by=ada_user.id)
        fields.add_column(conn, w.conference, note)
        fields.add_column(conn, w.conference, alike)
    ada = surface("ada")
    shown = ada.get_task(w.owned).data["field_ids"]
    assert shown == {**shown, "Note": note, f"Note #{note}": alike}

    for key, field_id in (("Note", note), (f"Note #{note}", alike)):
        written = ada.update_task(w.owned, fields={key: f"By {key}"})
        assert written.ok, (key, written.error)
        assert field_rows(db, w.owned)[-1] == (f"field:{field_id}", True, f"By {key}")


def test_a_key_read_before_a_new_home_writes_the_same_field_after(
    db, people, fields_world, surface
):
    """Bo reads Conference's text field named "Note #<Note's id>" by that name while Note
    itself is only in Ada's private Sketches. The task then gains a public home whose list shows
    Note. The key Bo read still writes the field he read it for, never Note."""
    ada_user, *_ = people
    w = fields_world
    beta = make_project(db, ada_user, "Beta")
    with db.write() as conn:
        note = fields.create(conn, name="Note", type="text", created_by=ada_user.id)
        alike = fields.create(conn, name=f"Note #{note}", type="text", created_by=ada_user.id)
        fields.add_column(conn, w.sketches, note)
        fields.add_column(conn, beta, note)
        fields.add_column(conn, w.conference, alike)
        tasks.add_home(conn, w.owned, w.sketches)
    bo = surface("bo")
    key = f"Note #{note}"
    assert bo.get_task(w.owned).data["field_ids"][key] == alike

    with db.write() as conn:
        tasks.add_home(conn, w.owned, beta)
    written = bo.update_task(w.owned, fields={key: "Read before, written after"})
    assert written.ok, written.error
    assert field_rows(db, w.owned) == [(f"field:{alike}", True, "Read before, written after")]
    assert written.data["field_ids"] == {**written.data["field_ids"], key: alike, "Note": note}


def test_a_field_named_with_its_own_id_keeps_its_name(db, people, fields_world, surface):
    """A field whose name is its own id is keyed by that name, which, as its id, writes it."""
    ada_user, *_ = people
    w = fields_world
    with db.write() as conn:
        own = fields.create(conn, name="placeholder", type="text", created_by=ada_user.id)
        fields.update(conn, own, name=str(own), settings={})
        fields.add_column(conn, w.conference, own)
    ada = surface("ada")
    assert ada.get_task(w.owned).data["field_ids"][str(own)] == own
    written = ada.update_task(w.owned, fields={str(own): "Its own"})
    assert written.ok, written.error
    assert field_rows(db, w.owned) == [(f"field:{own}", True, "Its own")]


def test_an_archived_field_is_in_no_read(db, people, fields_world, surface):
    """An archived field Conference still lists as a column is in no read of the task, and
    doesn't share its name with the live Venue: Venue keeps its bare key everywhere."""
    ada_user, *_ = people
    w = fields_world
    with db.write() as conn:
        gone = fields.create(conn, name="Venue", type="text", created_by=ada_user.id)
        fields.add_column(conn, w.conference, gone)
        conn.execute("UPDATE field SET archived_at = '2026-01-01T00:00:00Z' WHERE id = ?", (gone,))
        tasks.update(conn, w.owned, {"assignee_id": ada_user.id})
    ada = surface("ada")
    reads = [
        ada.get_task(w.owned).data,
        next(t for t in ada.list_tasks(w.conference).data if t["id"] == w.owned),
        next(t for t in ada.my_tasks().data if t["id"] == w.owned),
    ]
    for read in reads:
        assert read["field_ids"]["Venue"] == w.venue
        assert gone not in read["field_ids"].values()


def test_a_hash_key_names_its_own_field_only(db, fields_world, surface):
    """`Name #<id>` reaches a field only when the name is that field's: "Venue #<Stage's id>"
    names none of the task's fields, and nothing changes."""
    w = fields_world
    ada = surface("ada")
    before, logged = unchanged(db), activity_count(db)

    for key in (f"Venue #{w.stage}", f"Stage #{w.venue}"):
        refused = ada.update_task(w.owned, fields={key: "Draft"})
        assert not refused.ok, key
        assert refused.error == f"fields: {key} isn't one of this task's fields."
        if surface.name == "api":
            assert refused.status == 400
    assert unchanged(db) == before
    assert activity_count(db) == logged


def test_empty_text_clears_but_a_blank_label_is_refused(
    db, people, fields_world, surface, subtests
):
    """`""` clears a text, number, date or person value, as it always has; a blank label
    names no option of a select, so it is refused and changes nothing; null clears any
    value."""
    _ada, bo, *_ = people
    w = fields_world
    ada = surface("ada")
    full = {
        "Venue": "Hall B",
        "Stage": w.draft,
        "Hours": 2,
        "Decide by": "2026-12-15",
        "Lead": bo.id,
        "Tags": [w.tag["AV"]],
    }
    assert ada.update_task(w.owned, fields=full).ok

    emptied = ada.update_task(
        w.owned, fields=dict.fromkeys(("Venue", "Hours", "Decide by", "Lead"), "")
    )
    assert emptied.ok, emptied.error
    assert all(emptied.data["fields"][k] is None for k in ("Venue", "Hours", "Decide by", "Lead"))
    assert emptied.data["fields"]["Stage"]["id"] == w.draft

    before, logged = unchanged(db), activity_count(db)
    for key, blank in (
        ("Stage", ""),
        ("Stage", "   "),
        ("Tags", [""]),
        ("Tags", [" "]),
        ("Tags", ""),
    ):
        with subtests.test(key=key, blank=blank):
            refused = ada.update_task(w.owned, fields={key: blank})
            assert not refused.ok
            assert refused.error == f'fields: {key}: no option is labelled "".'
            if surface.name == "api":
                assert refused.status == 400
            assert unchanged(db) == before
            assert activity_count(db) == logged

    assert ada.update_task(w.owned, fields=full).ok
    cleared = ada.update_task(w.owned, fields=dict.fromkeys(full))
    assert cleared.ok, cleared.error
    assert cleared.data["fields"] == {**dict.fromkeys(full), "Tags": []}


def test_objects_read_back_are_taken(db, people, fields_world, surface):
    """The objects a task reads back are taken as values: a person's `{id, name}` and a
    select's `{id, label}` (a list of them for a multi select)."""
    _ada, bo, *_ = people
    w = fields_world
    read_back = {
        "Lead": {"id": bo.id, "name": "Bo Example"},
        "Stage": {"id": w.review, "label": "Review"},
        "Tags": [{"id": w.tag["AV"], "label": "AV"}],
    }

    answer = surface("ada").update_task(w.owned, fields=read_back)
    assert answer.ok, answer.error
    assert answer.data["fields"]["Lead"] == {"id": bo.id, "name": "Bo Example"}
    assert answer.data["fields"]["Stage"] == {"id": w.review, "label": "Review"}
    assert answer.data["fields"]["Tags"] == [{"id": w.tag["AV"], "label": "AV"}]


def test_fields_is_taken_as_sent(db, fields_world, surface):
    """`fields` itself reaches the API's conversion as sent on both surfaces: null, a list or
    text is refused in the API's words, and nothing changes."""
    w = fields_world
    ada = surface("ada")
    before, logged = unchanged(db), activity_count(db)

    for sent, kind in ((None, "null"), (["Venue"], "array"), ("Venue", "str")):
        refused = ada.update_task(w.owned, title="Renamed", fields=sent)
        assert not refused.ok, sent
        assert refused.error == f"fields: Expected `object`, got `{kind}`"
        if surface.name == "api":
            assert refused.status == 400
    assert unchanged(db) == before
    assert activity_count(db) == logged


def test_a_name_two_fields_share_is_refused(client, browser, db, people, fields_world, surface):
    """A task in two projects, each showing a text field named Note: every read keys each as
    `Note #<id>`, Beta's list included, though Beta shows only one. The bare name is refused,
    naming those keys, and changes nothing; the id or `Note #<id>` reaches either field."""
    ada_user, *_ = people
    w = fields_world
    beta = make_project(db, ada_user, "Beta")
    with db.write() as conn:
        note_a = fields.create(conn, name="Note", type="text", created_by=ada_user.id)
        note_b = fields.create(conn, name="Note", type="text", created_by=ada_user.id)
        fields.add_column(conn, w.conference, note_a)
        fields.add_column(conn, beta, note_b)
        tasks.add_home(conn, w.owned, beta)
    listed = api_for(client, browser, "ada")("GET", f"/projects/{beta}/tasks").json()
    (in_beta,) = [t for t in listed if t["id"] == w.owned]
    assert in_beta["field_ids"] == {f"Note #{note_b}": note_b}  # as the task keys it
    ada = surface("ada")
    before, logged = unchanged(db), activity_count(db)

    bare = ada.update_task(w.owned, title="Renamed", fields={"Note": "For Beta"})
    assert not bare.ok
    assert bare.error == (
        'fields: Note: more than one of this task\'s fields is named "Note"; give the one you'
        f' mean as "Note #{note_a}" or "Note #{note_b}", or by its id.'
    )
    if surface.name == "api":
        assert bare.status == 400
    assert unchanged(db) == before
    assert activity_count(db) == logged

    keyed = ada.update_task(
        w.owned, fields={f"Note #{note_b}": "For Beta", f"Note #{note_a}": "For Conference"}
    )
    assert keyed.ok, keyed.error
    by_id = ada.update_task(w.owned, fields={str(note_b): "Beta, by id"})
    assert by_id.ok, by_id.error
    assert field_rows(db, w.owned) == [
        (f"field:{note_b}", True, "For Beta"),
        (f"field:{note_a}", True, "For Conference"),
        (f"field:{note_b}", True, "Beta, by id"),
    ]


# Each refused value, and the error that names its key. The good value and the title beside it
# show that the whole request rolls back.
REFUSED = {
    "unknown-name": (
        lambda w: {"Nowhere": "x"},
        "fields: Nowhere isn't one of this task's fields.",
    ),
    "name-in-another-case": (
        lambda w: {"venue": "x"},
        "fields: venue isn't one of this task's fields.",
    ),
    "refused-under-its-id": (
        lambda w: {str(w.hours): "lots"},
        lambda w: f"fields: {w.hours}: That isn't a number.",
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
    expected = expected(w) if callable(expected) else expected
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


# What Cy sends: a good value, and values that would be refused for anyone who may change them.
NOT_HIS = {
    "good": lambda w: {str(w.venue): "Hall Z"},
    "wrong-shape": lambda w: {"Stage": {"label": "Review"}},
    "unknown-key": lambda w: {"Nowhere": "x"},
}


@pytest.mark.parametrize("case", list(NOT_HIS))
def test_values_need_the_right(db, fields_world, surface, case):
    """Cy sees the task but may not change it: the rule's sentence, whatever he sends, since
    the rule is asked before any value is looked at; and nothing changes."""
    w = fields_world
    cy = surface("cy")
    before, logged = unchanged(db), activity_count(db)

    refused = cy.update_task(w.owned, fields=NOT_HIS[case](w))
    assert not refused.ok
    assert refused.error == VALUES_RULE
    if surface.name == "api":
        assert refused.status == 403
    assert unchanged(db) == before
    assert activity_count(db) == logged


# Each field's type against the shapes it doesn't take: an object without its id or with other
# keys, a list where one value is expected, true, and a number where text is expected.
TAKES_TEXT = "this field takes text, or null to clear it."
TAKES_OPTION = "this field takes an option's id or label, or null to clear it."
TAKES_OPTIONS = "this field takes a list of its options' ids or labels, or null to clear it."
TAKES_NUMBER = "this field takes a number, or null to clear it."
TAKES_DATE = "this field takes a date, YYYY-MM-DD, or null to clear it."
TAKES_PERSON = "this field takes a person's id, or null to clear it."
WRONG_SHAPES = {
    "select-object-without-id": ("Stage", lambda w: {"label": "Review"}, TAKES_OPTION),
    "select-object-null-id": ("Stage", lambda w: {"id": None}, TAKES_OPTION),
    "select-object-extra-key": (
        "Stage",
        lambda w: {"id": w.review, "label": "Review", "colour": "lilac"},
        TAKES_OPTION,
    ),
    "select-list": ("Stage", lambda w: [w.review], TAKES_OPTION),
    "select-true": ("Stage", lambda w: True, TAKES_OPTION),
    "text-object": ("Venue", lambda w: {"text": "Hall C"}, TAKES_TEXT),
    "text-object-with-id": ("Venue", lambda w: {"id": 1}, TAKES_TEXT),
    "text-list": ("Venue", lambda w: ["Hall C"], TAKES_TEXT),
    "text-number": ("Venue", lambda w: 12, TAKES_TEXT),
    "text-true": ("Venue", lambda w: True, TAKES_TEXT),
    "number-object": ("Hours", lambda w: {"id": 2}, TAKES_NUMBER),
    "number-list": ("Hours", lambda w: [2], TAKES_NUMBER),
    "number-true": ("Hours", lambda w: True, TAKES_NUMBER),
    "date-number": ("Decide by", lambda w: 20261215, TAKES_DATE),
    "date-object": ("Decide by", lambda w: {"date": "2026-12-15"}, TAKES_DATE),
    "person-object-without-id": ("Lead", lambda w: {"name": "Bo Example"}, TAKES_PERSON),
    "person-object-extra-key": (
        "Lead",
        lambda w: {"id": w.bo, "name": "Bo Example", "role": "lead"},
        TAKES_PERSON,
    ),
    "person-list": ("Lead", lambda w: [w.bo], TAKES_PERSON),
    "multi-object-without-id": ("Tags", lambda w: [{"label": "AV"}], TAKES_OPTIONS),
    "multi-null-item": ("Tags", lambda w: [None], TAKES_OPTIONS),
    "multi-nested-list": ("Tags", lambda w: [[w.tag["AV"]]], TAKES_OPTIONS),
    "multi-true": ("Tags", lambda w: True, TAKES_OPTIONS),
}


def test_a_value_of_the_wrong_shape_is_refused(db, people, fields_world, surface, subtests):
    """A value of a shape its field's type doesn't take is refused, naming the key; it never
    clears or changes the value stored, and nothing is logged. Only null clears. (One world
    for every shape, as subtests: each refusal leaves it as it was.)"""
    _ada, bo, *_ = people
    w = SimpleNamespace(**vars(fields_world), bo=bo.id)
    ada = surface("ada")
    stored = ada.update_task(
        w.owned,
        fields={
            "Venue": "Hall B",
            "Stage": w.draft,
            "Hours": 2,
            "Decide by": "2026-12-15",
            "Lead": bo.id,
            "Tags": [w.tag["AV"]],
        },
    )
    assert stored.ok, stored.error
    before, logged = unchanged(db), activity_count(db)

    for case, (key, value, takes) in WRONG_SHAPES.items():
        with subtests.test(case=case):
            refused = ada.update_task(w.owned, fields={key: value(w)})
            assert not refused.ok
            assert refused.error == f"fields: {key}: {takes}"
            if surface.name == "api":
                assert refused.status == 400
            assert unchanged(db) == before
            assert activity_count(db) == logged


def test_update_task_describes_fields(client, browser, people):
    """The tool list says what `fields` takes, and so do both docs."""
    session = session_for(client, browser, "ada")
    tools = {t.name: t for t in session.run(lambda s: s.list_tools())}
    update = tools["update_task"]
    described = update.input_schema["properties"]["fields"]["description"]
    for phrase in ("id or its name", "get_task's field_ids", "id or label", "multi select"):
        assert phrase in described, phrase
    for phrase in ("null", "Name #<id>", "refused"):
        assert phrase in described, phrase
    assert "custom-field values" in update.description
    assert "get_task's field_ids" in update.description
    # Every tool or text that says which names to use says whose: get_task's.
    assert "get_task's field_ids" in tools["list_fields"].description
    assert "get_task's field_ids" in " ".join(mcp.INSTRUCTIONS.split())

    for doc in ("api.md", "mcp.md"):
        text = " ".join((DOCS / doc).read_text().split())
        for phrase in ("a field's id or its name", "an option's id or its label", "Name #<id>"):
            assert phrase in text, (doc, phrase)
    assert "`get_task`'s `field_ids`" in " ".join((DOCS / "mcp.md").read_text().split())
    assert "(`GET /tasks/{id}`" in " ".join((DOCS / "api.md").read_text().split())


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


def test_options_are_listed_in_display_order(db, fields_world, surface):
    """A select's options are listed in the order a person set, not the order they were made:
    after Final moves above Review, Stage lists Draft, Final, Review, in the library and on a
    project alike."""
    w = fields_world
    with db.write() as conn:
        fields.move_option(conn, w.final, -1)
    ada = surface("ada")

    for listed in (ada.list_fields().data, ada.list_fields(w.conference).data):
        (stage,) = [f for f in listed if f["id"] == w.stage]
        assert [o["label"] for o in stage["options"]] == ["Draft", "Final", "Review"]


# list_fields' arguments as JSON can send them, and how its routes take them: the project in the
# path (digits are its id; anything else is no route, "not found"), nothing else read.
LISTING_AS_SENT = {
    "project-true": ({"project_id": True}, "not found"),
    "project-float": ({"project_id": 1.0}, "not found"),
    "project-digits": ({"project_id": "{conference}"}, "conference"),
    "project-null": ({"project_id": None}, "library"),
    "unknown-argument": ({"project_id": "{conference}", "extra": 1}, "conference"),
}


def test_list_fields_takes_arguments_as_sent(db, fields_world, surface, subtests):
    """list_fields takes what its routes take, and refuses the rest in their words."""
    w = fields_world
    ada = surface("ada")
    library = [f["id"] for f in ada.list_fields().data]
    shown = [f["id"] for f in ada.list_fields(w.conference).data]
    for case, (arguments, expected) in LISTING_AS_SENT.items():
        with subtests.test(case=case):
            sent = {
                k: str(w.conference) if v == "{conference}" else v for k, v in arguments.items()
            }
            answer = ada.list_fields_as_sent(**sent)
            if expected == "not found":
                assert not answer.ok
                assert answer.error == "not found"
                if surface.name == "api":
                    assert answer.status == 404
                continue
            assert answer.ok, answer.error
            ids = [f["id"] for f in answer.data]
            assert ids == (library if expected == "library" else shown)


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
    "not-an-editor-unseen-field": (
        lambda w, bo: (w.conference, w.mood),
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


def private_field(db, owner, name: str) -> tuple[int, int]:
    """A private project of `owner`'s showing a text field they made: (project, field)."""
    project = make_project(db, owner, f"{name}'s home", visibility="private")
    with db.write() as conn:
        made = fields.create(conn, name=name, type="text", created_by=owner.id)
        fields.add_column(conn, project, made)
    return project, made


def test_a_field_outside_an_admins_library_is_not_found(db, people, fields_world, surface):
    """Ada is an admin, but a field only Cy's private project shows is outside her library:
    adding it, to her Inbox or to Conference, answers as a field that doesn't exist, and
    nothing is shown or logged."""
    ada, _bo, cy, _di = people
    w = fields_world
    _diary, weather = private_field(db, cy, "Weather")
    ada_surface = surface("ada")
    before, logged = unchanged(db), activity_count(db)

    for project_id in (w.inbox[ada.id], w.conference):
        missing = ada_surface.add_field(project_id, 999999)
        refused = ada_surface.add_field(project_id, weather)
        assert not refused.ok
        assert refused.error == missing.error == "not found"
        assert refused.status == missing.status
        if surface.name == "api":
            assert refused.status == 404
    assert unchanged(db) == before
    assert activity_count(db) == logged


@pytest.mark.parametrize("who", ["bo", "ada"])
def test_a_value_for_a_field_out_of_reach_is_refused_as_a_missing_id(
    db, people, fields_world, surface, who
):
    """The task is also in Cy's private Diary, which shows Weather. Neither Bo, who may change
    the task's values, nor Ada, an admin, can see Diary: Weather's id, its name and
    `Weather #<id>` are each refused in the words an id that doesn't exist gets, naming the key
    as it was sent."""
    cy = people[2]
    w = fields_world
    diary, weather = private_field(db, cy, "Weather")
    with db.write() as conn:
        tasks.add_home(conn, w.owned, diary)
    caller = surface(who)
    before, logged = unchanged(db), activity_count(db)

    missing = caller.update_task(w.owned, fields={"999999": "Peeked"})
    assert not missing.ok
    for key in (str(weather), "Weather", f"Weather #{weather}"):
        refused = caller.update_task(w.owned, fields={key: "Peeked"})
        assert not refused.ok, key
        assert refused.error == missing.error.replace("999999", key)
        assert refused.status == missing.status
    assert unchanged(db) == before
    assert activity_count(db) == logged


# add_field_to_project's arguments as JSON can send them (given Hours' id and Bo's Inbox): the
# project as its route's path takes it, the field as its body does (converted, not strictly:
# digits and 1.0 are an id, true is not), and anything else refused in the route's words.
ADDING_AS_SENT = {
    "field-true": (lambda h, i: {"field_id": True}, "field_id: Expected `int`, got `bool`"),
    "field-null": (lambda h, i: {"field_id": None}, "field_id: Expected `int`, got `null`"),
    "field-name": (lambda h, i: {"field_id": "Hours"}, "field_id: Expected `int`, got `str`"),
    "field-digits": (lambda h, i: {"field_id": str(h)}, None),
    "field-float": (lambda h, i: {"field_id": float(h)}, None),
    "unknown-argument": (
        lambda h, i: {"field_id": h, "extra": 1},
        "Object contains unknown field `extra`",
    ),
    "project-true": (lambda h, i: {"project_id": True, "field_id": h}, "not found"),
    "project-float": (lambda h, i: {"project_id": float(i), "field_id": h}, "not found"),
    "project-digits": (lambda h, i: {"project_id": str(i), "field_id": h}, None),
}


def test_add_field_to_project_takes_arguments_as_sent(db, people, fields_world, surface, subtests):
    """add_field_to_project takes what its route takes and refuses the rest in its words; a
    refusal shows and logs nothing."""
    _ada, bo, *_ = people
    w = fields_world
    inbox = w.inbox[bo.id]
    bo_surface = surface("bo")
    for case, (arguments, expected) in ADDING_AS_SENT.items():
        with subtests.test(case=case):
            sent = {"project_id": inbox, **arguments(w.hours, inbox)}
            before, logged = unchanged(db), activity_count(db)
            answer = bo_surface.add_field_as_sent(**sent)
            if expected is None:
                assert answer.ok, answer.error
                assert [f["id"] for f in answer.data] == [w.hours]
                continue
            assert not answer.ok
            assert answer.error == expected
            if surface.name == "api":
                assert answer.status == (404 if expected == "not found" else 400)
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
        "Pick a kind of field: text, number, date, datetime, single_select, multi_select,"
        " person or team.",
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
    "repeated-label-in-capitals": (
        "ada",
        {"name": "X", "type": "multi_select", "options": ["seed", "SEED"]},
        "conference",
        'options[1]: "SEED" is already an option.',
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
    "unit-on-text": (
        "ada",
        {"name": "X", "type": "text", "unit": "h"},
        "conference",
        "Only a number has a unit.",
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


def test_a_field_holds_up_to_its_options(db, fields_world, surface):
    """Exactly as many options as a field holds is taken, in order."""
    w = fields_world
    labels = [f"Option {n}" for n in range(fields.OPTIONS_MAX)]

    made = surface("ada").create_field(
        project_id=w.conference, name="Full", type="multi_select", options=labels
    )
    assert made.ok, made.error
    assert [o["label"] for o in made.data["options"]] == labels


# Arguments as JSON can send them. Each reaches the API's own conversion as it was sent,
# through either surface: what the API takes (digits for a number, a null colour) both take,
# and what it refuses both refuse in its words, with nothing made.
CREATING_AS_SENT = {
    "places-true": (
        {"type": "number", "precision": True},
        "precision: Expected `int | null`, got `bool`",
    ),
    "places-digits": ({"type": "number", "precision": "2"}, {"precision": 2}),
    "project-digits": ({"type": "text", "project_id": "{conference}"}, {"type": "text"}),
    "colour-null": (
        {"type": "single_select", "options": [{"label": "A", "colour": None}]},
        {"options": [("A", COLOURS[0])]},
    ),
    "label-number": (
        {"type": "single_select", "options": [5]},
        "options[0]: Expected `str | object`, got `int`",
    ),
    "label-key-number": (
        {"type": "single_select", "options": [{"label": 5}]},
        "options[0].label: Expected `str`, got `int`",
    ),
    "colour-number": (
        {"type": "single_select", "options": [{"label": "A", "colour": 5}]},
        "options[0].colour: Expected `str | null`, got `int`",
    ),
    "options-text": (
        {"type": "single_select", "options": "A"},
        "options: Expected `array`, got `str`",
    ),
    "project-true": (
        {"type": "text", "project_id": True},
        "project_id: Expected `int`, got `bool`",
    ),
    "name-number": ({"type": "text", "name": 5}, "name: Expected `str`, got `int`"),
    "type-number": ({"type": 5}, "type: Expected `str`, got `int`"),
    "unit-number": ({"type": "number", "unit": 5}, "unit: Expected `str | null`, got `int`"),
    "places-null": ({"type": "number", "precision": None}, {"precision": 0}),
    "unit-null": ({"type": "number", "unit": None}, {"unit": None}),
    "project-float": ({"type": "text", "project_id": "{conference}.0"}, {"type": "text"}),
    "options-null": (
        {"type": "single_select", "options": None},
        "options: Expected `array`, got `null`",
    ),
    "name-null": ({"type": "text", "name": None}, "name: Expected `str`, got `null`"),
    "type-null": ({"type": None}, "type: Expected `str`, got `null`"),
    "unknown-argument": (
        {"type": "text", "colour": "mint"},
        "Object contains unknown field `colour`",
    ),
}


def test_create_field_takes_arguments_as_sent(db, fields_world, surface, subtests):
    """Every argument reaches the API's own conversion uncoerced by the MCP's layer, so both
    surfaces take the same arguments and refuse the same ones in the same words; a refusal
    makes nothing. (One world for every case, as subtests; each field made has its own name.)"""
    w = fields_world
    ada = surface("ada")
    for case, (sent, expected) in CREATING_AS_SENT.items():
        with subtests.test(case=case):
            body = {"project_id": w.conference, "name": f"Made {case}", **sent}
            if body["project_id"] == "{conference}":
                body["project_id"] = str(w.conference)
            if body["project_id"] == "{conference}.0":
                body["project_id"] = float(w.conference)
            counted = library_counts(db)

            answer = ada.create_field(**body)
            if isinstance(expected, str):
                assert not answer.ok
                assert answer.error == expected
                if surface.name == "api":
                    assert answer.status == 400
                assert library_counts(db) == counted
                continue
            assert answer.ok, answer.error
            made = answer.data
            for key, value in expected.items():
                got = made[key]
                if key == "options":
                    got = [(o["label"], o["colour"]) for o in got]
                assert got == value, key
            assert columns(db, w.conference)[-1] == made["id"]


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
    answer = browser.post(
        f"/p/{w.conference}/fields", form, htmx=True, headers=on_list(f"/p/{w.conference}")
    )
    assert answer.status_code == 200, answer.text
    (second,) = [f.id for f in fields.columns(db.read, w.conference) if f.id != w.stage][-1:]
    assert fields.get(db.read, second).name == "Stage"
    assert list(option_ids(db, second)) == ["A", "B"]
    names = [f.name for f in fields.columns(db.read, w.conference)]
    assert names.count("Stage") == 2


def advertises_null(schema: dict[str, Any]) -> bool:
    """Whether an argument's schema offers null: as its type, one of its choices, or its
    default."""
    choices = [schema, *schema.get("anyOf", [])]
    return any(c.get("type") == "null" for c in choices) or (
        "default" in schema and schema["default"] is None
    )


def test_the_tool_list_offers_null_only_where_it_is_taken(client, browser, db, fields_world):
    """For every argument of the tools this cycle adds or changes, the tool list a client reads
    offers null exactly where an explicit null is taken: an argument that may be left out but
    not sent as null (update_task's fields, create_field's options) is optional, with no null
    in its type and no null default."""
    w = fields_world
    session = session_for(client, browser, "ada")
    tools = {t.name: t for t in session.run(lambda s: s.list_tools())}
    calls = {
        "update_task": {"task_id": w.owned},
        "create_field": {"project_id": w.conference, "name": "Seats", "type": "number"},
        "add_field_to_project": {"project_id": w.conference, "field_id": w.venue},
        "list_fields": {},
    }
    offered, taken = {}, {}
    for name, call in calls.items():
        schema = tools[name].input_schema
        for argument, described in schema["properties"].items():
            offered[name, argument] = advertises_null(described)
            sent = {**call, argument: None}
            if name == "create_field":
                sent["name"] = f"Seats {argument}" if argument != "name" else None
            try:
                session.call(name, **sent)
                taken[name, argument] = True
            except ToolError:
                taken[name, argument] = False
    assert offered == taken
    for name, argument in (("update_task", "fields"), ("create_field", "options")):
        schema = tools[name].input_schema
        assert argument not in schema["required"]
        assert "default" not in schema["properties"][argument]
        assert not offered[name, argument]
    assert taken["create_field", "precision"] and taken["list_fields", "project_id"]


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
    assert arguments["type"]["enum"] == TYPES
    assert arguments["options"]["type"] == "array"
    item = arguments["options"]["items"]
    option = next(choice for choice in item["anyOf"] if choice.get("type") == "object")
    colour = option["properties"]["colour"]
    assert colour["enum"] == [*COLOURS, None]  # null takes the next colour, as left out does
    assert advertises_null(colour)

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
