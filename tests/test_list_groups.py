"""Grouping a project's list into lanes inside its sections: the model, driven through
`GET /api/v1/projects/{id}/tasks` and the MCP's `list_tasks`.

The fixture's manual order differs from id, creation and name order; its sections run in an
order their ids don't; its teams and people are made out of name order and share names, two of
them exactly and others only ignoring case; and its single select has an archived option in the
middle of its options. So a grouping that sorts by id, by raw name, drops the archived option to
the end, or merges two values of one name fails.
"""

from __future__ import annotations

import sqlite3

import pytest

from cairn.db import fields, sections, tasks, teams, users, views
from tests import test_api
from tests.test_list_sort import drag
from tests.test_mcp import session_for
from tests.test_projects import make_project

URL = "/api/v1/projects/{}/tasks"
NO_GROUP = "group: \"{}\" isn't one of this list's groupings."

people = test_api.people
bo_api = test_api.bo_api

# Field types that never group, by name. Every other type needs an entry in
# `grouping.FIELD_LANES`, and a value here, or the tests below fail.
NOT_GROUPABLE = {"text", "number", "date", "datetime", "multi_select"}
# A value per groupable type, for the fixture that groups by each one.
LANE_VALUES_BY_TYPE = {"single_select": "Plan", "person": "abby", "team": "alpha"}

# Each top-level task: (section, stage option, assignee, owning team, lead, due, squad).
# People and teams by fixture name: two people are both "Dee Example", two teams both "Ops".
# The squad (a team column) differs from the owning team on every task that has both, so a
# team column's lanes can't pass for the owning team's.
TABLE = {
    "kilo": (None, "Build", "bo", "Beta", None, "2026-03-05", "ops2"),
    "juliet": (None, None, None, None, "abby", None, None),
    "echo": ("First", "Plan", "ada", "ops1", "dee1", "2026-03-04", "alpha"),
    "alpha": ("First", "Ship", "bo", "Beta", "dee2", "2026-03-01", "ops1"),
    "delta": ("First", "Plan", None, "alpha", "abby", "2026-03-02", "Beta"),
    "charlie": ("First", "Old", "abby", "ops2", None, None, None),
    "bravo": ("First", None, "ada", None, "dee1", "2026-03-03", "ops2"),
    "lima": ("First", "Plan", "dee1", "ops1", None, "2026-03-06", "alpha"),
    "mike": ("First", None, "dee2", "ops2", "ada", None, "ops1"),
    "golf": ("Second", "Build", "bo", "ops2", "abby", "2026-03-02", None),
    "hotel": ("Second", "Plan", "ada", None, None, "2026-03-01", "Beta"),
    "foxtrot": ("Second", None, None, "alpha", "dee2", None, "ops2"),
}
# The manual order (as dragged), per section.
DRAGGED = {
    None: ["juliet", "kilo"],
    "First": ["delta", "mike", "bravo", "echo", "lima", "charlie", "alpha"],
    "Second": ["hotel", "foxtrot", "golf"],
}


class Lanes:
    """The fixture's project and the ids a test needs to name things."""

    def __init__(self, **kw) -> None:
        self.__dict__.update(kw)


def _person(conn, username: str, display: str) -> int:
    return users.create(
        conn,
        username=username,
        display_name=display,
        email=f"{username}@example.org",
        password_hash="x",
    )


@pytest.fixture
def lanes(client, db, people, bo_api) -> Lanes:
    ada, bo = people
    project = make_project(db, ada, "Workshop")
    with db.write() as conn:
        who = {
            "ada": ada.id,
            "bo": bo.id,
            "abby": _person(conn, "abby", "abby Example"),
            "dee1": _person(conn, "dee", "Dee Example"),
            "dee2": _person(conn, "dee2", "Dee Example"),
        }
        # Teams made out of name order, the two Ops apart, so their ids don't run by name.
        squads = {
            "Beta": teams.create(conn, name="Beta", colour="sky"),
            "ops1": teams.create(conn, name="Ops", colour="rose"),
            "alpha": teams.create(conn, name="alpha", colour="mint"),
            "ops2": teams.create(conn, name="Ops", colour="sun"),
        }
        # Sections made in one order and shown in the other.
        second = sections.create(conn, project, "Second")
        first = sections.create(conn, project, "First")
        sections.move(conn, first, above=None, below=second)
        where = {None: None, "First": first, "Second": second}

        def column(name: str, kind: str) -> int:
            field_id = fields.create(conn, name=name, type=kind, created_by=ada.id)
            fields.add_column(conn, project, field_id)
            return field_id

        stage = column("Stage", "single_select")
        options = {
            label: fields.add_option(conn, stage, label, colour)
            for label, colour in (
                ("Plan", "sky"),
                ("Old", "rose"),
                ("Build", "sun"),
                ("Ship", "mint"),
            )
        }
        lead = column("Lead", "person")
        lead2 = column("Lead", "person")
        squad = column("Squad", "team")
        tags = column("Tags", "multi_select")
        notes = column("Notes", "text")
        when = column("When", "date")
        # A groupable field that isn't a column here.
        hidden = fields.create(conn, name="Hidden", type="single_select", created_by=ada.id)
        stage_f, lead_f = fields.get(conn, stage), fields.get(conn, lead)
        squad_f = fields.get(conn, squad)
        made: dict[str, int] = {}
        for title, (section, option, assignee, team, person, due, crew) in TABLE.items():
            made[title] = tasks.create(
                conn, title=title, created_by=ada.id, project_id=project, section_id=where[section]
            )
            tasks.update(
                conn,
                made[title],
                {
                    "assignee_id": who[assignee] if assignee else None,
                    "team_id": squads[team] if team else None,
                    "due_date": due,
                },
            )
            if option:
                fields.set_value(conn, made[title], stage_f, str(options[option]))
            if person:
                fields.set_value(conn, made[title], lead_f, str(who[person]))
            if crew:
                fields.set_value(conn, made[title], squad_f, str(squads[crew]))
        # A subtask with values of its own never joins a lane.
        sub = tasks.create(conn, title="echo's step", created_by=ada.id, parent_id=made["echo"])
        fields.set_value(conn, sub, stage_f, str(options["Ship"]))
        fields.archive_option(conn, options["Old"])
    for section, order in DRAGGED.items():
        drag(db, project, [made[t] for t in order], where[section])
    _, _, auth = bo_api
    return Lanes(
        project=project,
        auth=auth,
        who=who,
        squads=squads,
        where=where,
        stage=stage,
        options=options,
        lead=lead,
        lead2=lead2,
        squad=squad,
        tags=tags,
        notes=notes,
        when=when,
        hidden=hidden,
        made=made,
        people=people,
    )


def answer(client, auth, project: int, **params) -> list[dict]:
    got = client.get(URL.format(project), params=params, headers=auth)
    assert got.status_code == 200, got.text
    return got.json()


def refused(client, auth, project: int, group: str) -> str:
    got = client.get(URL.format(project), params={"group": group}, headers=auth)
    assert got.status_code == 400, got.text
    return got.json()["error"]


def runs(listed: list[dict]) -> list[tuple[str | None, str | None, list[str]]]:
    """The answer as lanes: (section, the group's name or None, titles), one per run of tasks
    with one section and one group."""
    out: list[tuple[str | None, str | None, list[str]]] = []
    last = object()
    for task in listed:
        assert "group" in task, task
        here = (task["section"], task["group"]["id"] if task["group"] else None)
        if here != last:
            name = task["group"]["name"] if task["group"] else None
            out.append((task["section"], name, []))
            last = here
        out[-1][2].append(task["title"])
    return out


def in_section(listed: list[dict], section: str | None) -> list[tuple[str | None, list[str]]]:
    return [(name, titles) for s, name, titles in runs(listed) if s == section]


def keys(lanes: Lanes) -> dict[str, int]:
    """Each grouping key, and the TABLE column its value comes from."""
    return {
        "team": 3,
        "assignee": 2,
        f"field:{lanes.stage}": 1,
        f"field:{lanes.lead}": 4,
        f"field:{lanes.squad}": 6,
    }


def value_of(lanes: Lanes, key: str, title: str) -> tuple[int, str] | None:
    """The (id, name) the fixture gave a task for one grouping key, or None."""
    raw = TABLE[title][keys(lanes)[key]]
    if raw is None:
        return None
    if key in ("team", f"field:{lanes.squad}"):
        return lanes.squads[raw], "Ops" if raw.startswith("ops") else raw
    if key == f"field:{lanes.stage}":
        return lanes.options[raw], raw
    name = {"ada": "Ada Example", "bo": "Bo Example", "abby": "abby Example"}.get(
        raw, "Dee Example"
    )
    return lanes.who[raw], name


# what the list groups by --------------------------------------------------------------------------


def test_every_field_type_is_groupable_or_named_not(lanes):
    """Every field type is either in the groupable table or named here as not groupable, and
    each groupable type has a value in this file: a new type (the team field's, say) fails
    here until it is one or the other."""
    from cairn.db import grouping

    assert set(grouping.FIELD_LANES) <= set(fields.TYPES)
    for kind in fields.TYPES:
        assert (kind in grouping.FIELD_LANES) != (kind in NOT_GROUPABLE), kind
    for kind in grouping.FIELD_LANES:
        assert LANE_VALUES_BY_TYPE[kind], kind  # a new groupable type needs a value here


def test_the_choices_are_exactly_the_groupable_columns(client, db, lanes):
    """None, owning team, assignee, then each single-select, person and team column by name in
    column order (a second of one name told apart by its id); no multi select, text, date or
    field that isn't a column. Each choice is accepted; the answer to `none` has no `group`."""
    from cairn.db import grouping

    choices = grouping.choices(fields.columns(db.read, lanes.project))
    assert choices == [
        ("none", "None"),
        ("team", "Owning team"),
        ("assignee", "Assignee"),
        (f"field:{lanes.stage}", "Stage"),
        (f"field:{lanes.lead}", "Lead"),
        (f"field:{lanes.lead2}", f"Lead #{lanes.lead2}"),
        (f"field:{lanes.squad}", "Squad"),
    ]
    for key, _ in choices:
        listed = answer(client, lanes.auth, lanes.project, group=key)
        assert len(listed) == len(TABLE), key
        if key == "none":
            assert all("group" not in t for t in listed)
        else:
            assert all("group" in t for t in listed), key


# lanes and their order ----------------------------------------------------------------------------


def test_every_task_lands_once_in_its_sections_lane(client, lanes):
    """Grouped by each key, every top-level task appears once, in its own section, under the
    group of its own value; each lane is one run (never split); no lane is empty; the tasks in
    no section are grouped too, and come first."""
    for key in keys(lanes):
        listed = answer(client, lanes.auth, lanes.project, group=key)
        assert sorted(t["title"] for t in listed) == sorted(TABLE), key
        for task in listed:
            assert task["section"] == TABLE[task["title"]][0], (key, task["title"])
            value = value_of(lanes, key, task["title"])
            if value is None:
                assert task["group"] is None, (key, task["title"])
            else:
                assert task["group"] == {"key": key, "id": value[0], "name": value[1]}, key
        seen = [(s, name, titles) for s, name, titles in runs(listed)]
        lane_ids = [(t["section"], t["group"]["id"] if t["group"] else None) for t in listed]
        assert len({*lane_ids}) == len(seen), f"{key}: a lane is split"
        assert all(titles for _, _, titles in seen)
        assert next(s for s, _, _ in seen) is None, key
        assert [s for s, _, _ in seen].index("First") < [s for s, _, _ in seen].index("Second")


def test_lanes_run_in_option_order_with_the_archived_option_in_its_place(client, db, lanes):
    """A single select's lanes follow its options' order, an archived option keeping its
    place among them; moving an option moves its lane; "No value" is last. Inside a lane the
    tasks keep their manual order within the section."""
    stage = f"field:{lanes.stage}"
    listed = answer(client, lanes.auth, lanes.project, group=stage)
    assert in_section(listed, "First") == [
        ("Plan", ["delta", "echo", "lima"]),
        ("Old", ["charlie"]),
        ("Ship", ["alpha"]),
        (None, ["mike", "bravo"]),
    ]
    assert in_section(listed, None) == [("Build", ["kilo"]), (None, ["juliet"])]
    assert in_section(listed, "Second") == [
        ("Plan", ["hotel"]),
        ("Build", ["golf"]),
        (None, ["foxtrot"]),
    ]
    with db.write() as conn:
        for _ in range(3):
            fields.move_option(conn, lanes.options["Ship"], -1)
    listed = answer(client, lanes.auth, lanes.project, group=stage)
    assert [name for name, _ in in_section(listed, "First")] == ["Ship", "Plan", "Old", None]


def test_named_lanes_run_by_name_ignoring_case_then_by_id(client, lanes):
    """Owning team, assignee, a person field and a team field order their lanes by name ignoring
    case, two values of one name as two lanes (the older first); "No value" last."""
    listed = answer(client, lanes.auth, lanes.project, group="team")
    first = in_section(listed, "First")
    assert first == [
        ("alpha", ["delta"]),
        ("Beta", ["alpha"]),
        ("Ops", ["echo", "lima"]),
        ("Ops", ["mike", "charlie"]),
        (None, ["bravo"]),
    ]
    team_ids = [t["group"]["id"] for t in listed if t["section"] == "First" and t["group"]]
    assert team_ids[2:] == [lanes.squads["ops1"]] * 2 + [lanes.squads["ops2"]] * 2
    listed = answer(client, lanes.auth, lanes.project, group="assignee")
    assert in_section(listed, "First") == [
        ("abby Example", ["charlie"]),
        ("Ada Example", ["bravo", "echo"]),
        ("Bo Example", ["alpha"]),
        ("Dee Example", ["lima"]),
        ("Dee Example", ["mike"]),
        (None, ["delta"]),
    ]
    listed = answer(client, lanes.auth, lanes.project, group=f"field:{lanes.lead}")
    assert in_section(listed, "First") == [
        ("abby Example", ["delta"]),
        ("Ada Example", ["mike"]),
        ("Dee Example", ["bravo", "echo"]),
        ("Dee Example", ["alpha"]),
        (None, ["lima", "charlie"]),
    ]
    squad = f"field:{lanes.squad}"
    listed = answer(client, lanes.auth, lanes.project, group=squad)
    assert in_section(listed, "First") == [
        ("alpha", ["echo", "lima"]),
        ("Beta", ["delta"]),
        ("Ops", ["mike", "alpha"]),
        ("Ops", ["bravo"]),
        (None, ["charlie"]),
    ]
    squad_ids = [t["group"]["id"] for t in listed if t["section"] == "First" and t["group"]]
    assert squad_ids[3:] == [lanes.squads["ops1"]] * 2 + [lanes.squads["ops2"]]
    assert in_section(listed, "Second") == [
        ("Beta", ["hotel"]),
        ("Ops", ["foxtrot"]),
        (None, ["golf"]),
    ]


def test_inside_a_lane_the_sort_decides(client, lanes):
    """Under a sort, each lane holds its tasks in the sort's order (no value last), lanes still
    in their own order."""
    listed = answer(
        client, lanes.auth, lanes.project, group=f"field:{lanes.stage}", sort="due:desc"
    )
    assert in_section(listed, "First") == [
        ("Plan", ["lima", "echo", "delta"]),
        ("Old", ["charlie"]),
        ("Ship", ["alpha"]),
        (None, ["bravo", "mike"]),
    ]
    listed = answer(client, lanes.auth, lanes.project, group="assignee", sort="due")
    assert in_section(listed, "First")[1] == ("Ada Example", ["bravo", "echo"])
    assert in_section(listed, "Second") == [
        ("Ada Example", ["hotel"]),
        ("Bo Example", ["golf"]),
        (None, ["foxtrot"]),
    ]


# the answer's order and group, on both surfaces ---------------------------------------------------


def test_the_mcp_answers_what_the_api_does(client, browser, lanes):
    """`list_tasks` takes the same group and gives the same order and the same `group` member
    (null for "No value", absent when ungrouped)."""
    mcp = session_for(client, browser, "bo")
    for key in (*keys(lanes), "none"):
        api = answer(client, lanes.auth, lanes.project, group=key, sort="due")
        tools = mcp.call("list_tasks", project_id=lanes.project, group=key, sort="due")
        assert [t["title"] for t in tools] == [t["title"] for t in api], key
        assert [("group" in t, t.get("group")) for t in tools] == [
            ("group" in t, t.get("group")) for t in api
        ], key
    nulls = [
        t for t in mcp.call("list_tasks", project_id=lanes.project, group="team") if "group" in t
    ]
    assert any(t["group"] is None for t in nulls)


def test_no_group_means_the_callers_own_view(client, browser, db, lanes):
    """With no group asked, the answer uses the caller's view: ungrouped with nothing set; the
    project's default; their own; their own over the default; never another person's own.
    `none` asks for no grouping whatever is stored."""
    ada, bo = lanes.people
    mcp = session_for(client, browser, "bo")

    def seen() -> set[str] | None:
        """The grouping keys the answer carries, or None when it is ungrouped."""
        listed = answer(client, lanes.auth, lanes.project)
        tools = mcp.call("list_tasks", project_id=lanes.project)
        assert [("group" in t, t.get("group")) for t in tools] == [
            ("group" in t, t.get("group")) for t in listed
        ]
        if not any("group" in t for t in listed):
            return None
        assert all("group" in t for t in listed)
        return {t["group"]["key"] for t in listed if t["group"]}

    assert seen() is None
    with db.write() as conn:
        views.set_own(conn, lanes.project, ada.id, "group", "assignee")
    assert seen() is None  # Ada's own is hers alone
    with db.write() as conn:
        views.set_default(conn, lanes.project, "group", "team", "none")
    assert seen() == {"team"}
    with db.write() as conn:
        views.set_own(conn, lanes.project, bo.id, "group", f"field:{lanes.stage}")
    assert seen() == {f"field:{lanes.stage}"}
    for body in (
        answer(client, lanes.auth, lanes.project, group="none"),
        mcp.call("list_tasks", project_id=lanes.project, group="none"),
    ):
        assert all("group" not in t for t in body)
    with db.write() as conn:
        views.set_own(conn, lanes.project, bo.id, "group", "none")
    assert seen() is None  # an own "none" overrides a grouped default


def test_a_given_group_is_never_stored(client, settings, db, lanes):
    """Asking for a group orders that answer only: nothing is written, and the next answer
    without one is the caller's view again."""
    watcher = sqlite3.connect(settings.database)
    try:
        before = watcher.execute("PRAGMA data_version").fetchone()[0]
        assert answer(client, lanes.auth, lanes.project, group="team")[0]["group"] is not None
        assert watcher.execute("PRAGMA data_version").fetchone()[0] == before
    finally:
        watcher.close()
    _, bo = lanes.people
    assert views.effective(db.read, lanes.project, bo.id).values == {}
    assert all("group" not in t for t in answer(client, lanes.auth, lanes.project))


# a grouping that no longer applies ----------------------------------------------------------------


def test_a_stale_own_grouping_falls_back_to_the_default(client, browser, db, lanes):
    """A person's own grouping on a field that is no longer a column gives the project's
    default grouping, without an error; with no default, an ungrouped answer. The row stays,
    and showing the column again brings the grouping back."""
    _, bo = lanes.people
    mcp = session_for(client, browser, "bo")
    lead = f"field:{lanes.lead}"
    with db.write() as conn:
        views.set_default(conn, lanes.project, "group", "team", "none")
        views.set_own(conn, lanes.project, bo.id, "group", lead)

    def grouped_by() -> set[str] | None:
        listed = answer(client, lanes.auth, lanes.project)
        tools = mcp.call("list_tasks", project_id=lanes.project)
        assert [t.get("group") for t in tools] == [t.get("group") for t in listed]
        if not any("group" in t for t in listed):
            return None
        return {t["group"]["key"] for t in listed if t["group"]}

    assert grouped_by() == {lead}  # the control: not stale yet
    with db.write() as conn:
        fields.remove_column(conn, lanes.project, lanes.lead)
    assert grouped_by() == {"team"}
    with db.write() as conn:
        views.set_default(conn, lanes.project, "group", "none", "none")
    assert grouped_by() is None
    assert views.effective(db.read, lanes.project, bo.id).values == {"group": lead}
    with db.write() as conn:
        fields.add_column(conn, lanes.project, lanes.lead)
    assert grouped_by() == {lead}


def test_a_stale_default_answers_ungrouped(client, browser, db, lanes):
    """The project's default on a field that is no longer a column gives an ungrouped answer,
    for a person with no own grouping and for one whose own is stale too; the default's row
    stays, and showing the column again brings it back."""
    _, bo = lanes.people
    mcp = session_for(client, browser, "bo")
    stage = f"field:{lanes.stage}"
    with db.write() as conn:
        views.set_default(conn, lanes.project, "group", stage, "none")
    assert {t["group"]["key"] for t in answer(client, lanes.auth, lanes.project) if t["group"]} == {
        stage
    }
    with db.write() as conn:
        fields.remove_column(conn, lanes.project, lanes.stage)
    for body in (
        answer(client, lanes.auth, lanes.project),
        mcp.call("list_tasks", project_id=lanes.project),
    ):
        assert all("group" not in t for t in body)
    with db.write() as conn:
        views.set_own(conn, lanes.project, bo.id, "group", f"field:{lanes.hidden}")
    assert all("group" not in t for t in answer(client, lanes.auth, lanes.project))
    assert views.default(db.read, lanes.project, "group") == stage
    with db.write() as conn:
        views.drop_own(conn, lanes.project, bo.id, ["group"])
        fields.add_column(conn, lanes.project, lanes.stage)
    assert all("group" in t for t in answer(client, lanes.auth, lanes.project))


# a group that isn't one of the list's -------------------------------------------------------------


def test_a_group_that_isnt_one_of_the_lists_reads_the_same(client, browser, db, lanes):
    """An unknown id, another project's field, a private project's real field, an archived
    field, a multi select, a text field, malformed forms and the empty string each get a 400
    whose sentence echoes the group as sent and says nothing else, on the API and the MCP
    alike; a private project's real field and an id never used differ only in the id."""
    ada, _ = lanes.people
    other = make_project(db, ada, "Elsewhere", "public")
    private = make_project(db, ada, "Chairs only", "private")
    with db.write() as conn:
        made = {}
        for name, home in (("other", other), ("private", private), ("archived", lanes.project)):
            made[name] = fields.create(conn, name=name, type="single_select", created_by=ada.id)
            fields.add_column(conn, home, made[name])
        conn.execute(
            "UPDATE field SET archived_at = '2026-01-01T00:00:00Z' WHERE id = ?",
            (made["archived"],),
        )
    missing = max(made.values()) + 1000
    mcp = session_for(client, browser, "bo")
    bad = [
        *(f"field:{f}" for f in made.values()),
        f"field:{missing}",
        f"field:{lanes.hidden}",
        f"field:{lanes.tags}",
        f"field:{lanes.notes}",
        f"field:{lanes.when}",
        "field:",
        "field:٣",
        "field:x",
        "Team",
        "owner",
        " team",
        "",
    ]
    for group in bad:
        said = refused(client, lanes.auth, lanes.project, group)
        assert said == NO_GROUP.format(group), group
        assert mcp.refusal("list_tasks", project_id=lanes.project, group=group) == said
    real = refused(client, lanes.auth, lanes.project, f"field:{made['private']}")
    never = refused(client, lanes.auth, lanes.project, f"field:{missing}")
    assert real.replace(str(made["private"]), "N") == never.replace(str(missing), "N")


def test_a_group_on_a_project_you_cant_see_is_not_found(client, browser, db, lanes):
    """Good or bad, a group on a project the caller can't see is a 404, as for one that doesn't
    exist; the same requests on a project they can see answer."""
    ada, _ = lanes.people
    hidden = make_project(db, ada, "Chairs only", "private")
    mcp = session_for(client, browser, "bo")
    for group in ("team", "bogus"):
        got = client.get(URL.format(hidden), params={"group": group}, headers=lanes.auth)
        assert got.status_code == 404, group
        assert mcp.refusal("list_tasks", project_id=hidden, group=group) == "not found"
    got = client.get(URL.format(lanes.project), params={"group": "team"}, headers=lanes.auth)
    assert got.status_code == 200
