"""Sorting a project's list: the order, the view-settings store and the upgrade, driven through
`GET /api/v1/projects/{id}/tasks` and the MCP's `list_tasks`.

Every fixture's manual order (the order people dragged) differs from the order any sort gives,
and from id and creation order, so a sort that does nothing, sorts the wrong way, or breaks
ties by id or by creation fails.
"""

from __future__ import annotations

import re
import sqlite3
from pathlib import Path

import pytest
from litestar.testing import TestClient

from cairn.auth import passwords
from cairn.db import Database, fields, migrate, projects, sections, tasks, teams, users
from tests import test_api
from tests.conftest import Browser, make_settings
from tests.test_api import bearer, mint
from tests.test_mcp import session_for
from tests.test_projects import PASSWORD, make_project, make_task, sign_in

URL = "/api/v1/projects/{}/tasks"

# Ada (an admin) and Bo; Bo signed in with an API key.
people = test_api.people
bo_api = test_api.bo_api
BUILT_IN = ("due", "title", "assignee", "team", "start", "created", "completed")


@pytest.fixture
def db(client):
    return client.app.state.db


def listed(client, auth, project: int, sort: str | None = None, *, completed=False) -> list:
    """The titles `GET /projects/{id}/tasks` answers, in its order."""
    params = {"completed": "true"} if completed else {}
    if sort is not None:
        params["sort"] = sort
    answer = client.get(URL.format(project), params=params, headers=auth)
    assert answer.status_code == 200, answer.text
    return [t["title"] for t in answer.json()]


def refused(client, auth, project: int, sort: str) -> str:
    answer = client.get(URL.format(project), params={"sort": sort}, headers=auth)
    assert answer.status_code == 400, answer.text
    return answer.json()["error"]


def drag(db, project: int, ids: list[int], section: int | None = None) -> None:
    """Put these tasks in this manual order, as dragging them there would."""
    with db.write() as conn:
        for task in ids:
            tasks.move_to_end(conn, task, project_id=project, section_id=section)


def stamp(db, task: int, **instants: str) -> None:
    """Set `created_at` or `completed_at`, which are one-second stamps a test would tie."""
    with db.write() as conn:
        for column, value in instants.items():
            conn.execute(f"UPDATE task SET {column} = ? WHERE id = ?", (value, task))


def person(conn, name: str, display: str) -> int:
    return users.create(
        conn, username=name, display_name=display, email=f"{name}@example.org", password_hash="x"
    )


# Three tasks, A < B < C by every key; two more with no value for any key that can be empty.
# Per field type: the raw values A, B and C get, with a select's options named by label.
VALUES_BY_TYPE = {
    "text": ["apple", "Banana", "cherry"],
    "number": ["9", "10", "100"],
    "date": ["2026-05-01", "2026-05-02", "2026-05-03"],
    "datetime": ["2026-05-01T09:00", "2026-05-01T10:00", "2026-05-02T08:00"],
    "single_select": ["X", "Y", "Z"],
    "multi_select": [["X"], ["X", "Y"], ["Y"]],
    "person": ["Ada", "Bo", "Cy"],
    "team": ["Alpha", "beta", "Gamma"],
}


@pytest.fixture
def ranked(client, db, people, bo_api):
    """Ada's project: A, B, C ranked alike by every sort, E1 and E2 empty where a key can be,
    in the manual order C, E2, A, E1, B; every task completed but E1 and E2. Answers
    (project, Bo's auth, the field sorts)."""
    ada, bo = people
    project = make_project(db, ada, "Workshop")
    titles = ["Alpha", "bravo", "Charlie", "delta", "Echo"]
    made = [make_task(db, ada, project, title) for title in titles]
    a, b, c, e1, e2 = made
    with db.write() as conn:
        cy = person(conn, "cy", "Cy Example")
        who = {"Ada": ada.id, "Bo": bo.id, "Cy": cy}
        squads = [teams.create(conn, name=n, colour="lilac") for n in ("Alpha", "beta", "Gamma")]
        squad = dict(zip(("Alpha", "beta", "Gamma"), squads, strict=True))
        sorts = []
        for kind in fields.TYPES:
            values = VALUES_BY_TYPE[kind]  # a new field type needs its values here, and an order
            field_id = fields.create(conn, name=f"F {kind}", type=kind, created_by=ada.id)
            fields.add_column(conn, project, field_id)
            fld = fields.get(conn, field_id)
            options = {}
            if kind in fields.SELECTS:
                options = {x: fields.add_option(conn, field_id, x, "mint") for x in "XYZ"}
            for task, value in zip((a, b, c), values, strict=True):
                if kind in fields.SELECTS:
                    value = ",".join(str(options[x]) for x in value)
                elif kind == "person":
                    value = str(who[value])
                elif kind == "team":
                    value = str(squad[value])
                fields.set_value(conn, task, fld, value)
            sorts.append(f"field:{field_id}")
        for i, task in enumerate((a, b, c)):
            day = f"0{i + 1}"
            tasks.update(
                conn,
                task,
                {
                    "due_date": f"2026-03-{day}",
                    "start_date": f"2026-02-{day}",
                    "assignee_id": (ada.id, bo.id, cy)[i],
                    "team_id": squads[i],
                },
            )
            tasks.set_done(conn, task, True)
    for i, task in enumerate(made):
        stamp(db, task, created_at=f"2026-01-0{i + 1}T12:00:00Z")
    for i, task in enumerate((a, b, c)):
        stamp(db, task, completed_at=f"2026-04-0{i + 1}T12:00:00Z")
    drag(db, project, [c, e2, a, e1, b])
    _, _, auth = bo_api
    return project, auth, sorts


def test_every_sort_takes_both_directions(client, ranked):
    """Every key, built-in and field, sorts ascending (bare or `:asc`) and descending."""
    project, auth, field_sorts = ranked
    assert listed(client, auth, project, completed=True) == [
        "Charlie",
        "Echo",
        "Alpha",
        "delta",
        "bravo",
    ]
    ranks = ("Alpha", "bravo", "Charlie")
    for key in (*BUILT_IN, *field_sorts):
        up = listed(client, auth, project, key, completed=True)
        assert [t for t in up if t in ranks] == ["Alpha", "bravo", "Charlie"], key
        assert listed(client, auth, project, f"{key}:asc", completed=True) == up, key
        down = listed(client, auth, project, f"{key}:desc", completed=True)
        assert [t for t in down if t in ranks] == ["Charlie", "bravo", "Alpha"], key


def test_empty_values_come_last_both_ways(client, ranked):
    """A task with no value for the sort follows every task with one, ascending and descending
    alike, the empty ones in their manual order (E2 was dragged above E1)."""
    project, auth, field_sorts = ranked
    for key in ("due", "assignee", "team", "start", "completed", *field_sorts):
        assert listed(client, auth, project, f"{key}:asc", completed=True) == [
            "Alpha",
            "bravo",
            "Charlie",
            "Echo",
            "delta",
        ], key
        assert listed(client, auth, project, f"{key}:desc", completed=True) == [
            "Charlie",
            "bravo",
            "Alpha",
            "Echo",
            "delta",
        ], key
    # A title and a creation time are never empty: E1 and E2 sort by them like the rest.
    for key in ("title", "created"):
        every = ["Alpha", "bravo", "Charlie", "delta", "Echo"]
        assert listed(client, auth, project, f"{key}:asc", completed=True) == every, key
        assert listed(client, auth, project, f"{key}:desc", completed=True) == every[::-1], key


# Five tasks, by when each was made (so by id): each key's ascending order of them, by place in
# that list. No two keys give the same order either way, and none gives the order they were
# made or dragged in, so a sort by another key, or by id, fails. The second and third were made
# in the same second, and the first made was the last finished.
SPREAD_MANUAL = (3, 0, 4, 2, 1)
SPREAD = {
    "due": (4, 1, 3, 0, 2),
    "title": (2, 0, 4, 1, 3),
    "assignee": (3, 2, 4, 1, 0),
    "team": (1, 4, 2, 0, 3),
    "start": (1, 3, 0, 4, 2),
    "created": (0, 2, 1, 3, 4),  # the tied pair in their dragged order, both ways
    "completed": (2, 4, 1, 3, 0),
    "text": (3, 0, 2, 1, 4),
    "number": (1, 3, 0, 2, 4),
    "date": (1, 0, 4, 2, 3),
    "datetime": (0, 4, 2, 3, 1),
    "single_select": (3, 0, 1, 4, 2),
    "multi_select": (0, 3, 4, 1, 2),
    "person": (3, 4, 0, 2, 1),
    "team field": (0, 1, 2, 4, 3),
}
SPREAD_CREATED_DESC = (4, 3, 2, 1, 0)
MADE_AT = ("09:00:00", "09:00:07", "09:00:07", "09:01:00", "09:02:00")
# Five names, values or labels for each kind of key, ascending.
SPREAD_TITLES = ("Anchor", "beacon", "Compass", "drift", "Ember")
SPREAD_PEOPLE = ("Ari", "bea", "Cal", "dee", "Eve")
SPREAD_TEAMS = ("Aurora", "birch", "Cedar", "delta", "Elm")
SPREAD_VALUES = {
    "text": ["apple", "Banana", "cherry", "Damson", "elder"],
    "number": ["9", "10", "100", "250", "1000"],
    "date": ["2026-05-01", "2026-05-02", "2026-05-03", "2026-05-04", "2026-05-05"],
    "datetime": [
        "2026-05-01T09:00",
        "2026-05-01T10:00",
        "2026-05-02T08:00",
        "2026-05-02T09:30",
        "2026-05-03T07:00",
    ],
    "single_select": [["V"], ["W"], ["X"], ["Y"], ["Z"]],
    "multi_select": [["V"], ["V", "W"], ["W"], ["W", "X"], ["Y"]],
    "person": list(SPREAD_PEOPLE),
    "team": list(SPREAD_TEAMS),
}


@pytest.fixture
def spread(client, db, people, bo_api):
    """Ada's project of five completed tasks that each key puts in its own order (`SPREAD`),
    dragged into `SPREAD_MANUAL`. Answers (project, Bo's auth, each key's sort, the titles in
    the order the tasks were made)."""
    ada, _ = people
    project = make_project(db, ada, "Retreat")

    def rank(key: str, task: int) -> int:
        return SPREAD[key].index(task)

    names = [SPREAD_TITLES[rank("title", i)] for i in range(5)]
    made = [make_task(db, ada, project, name) for name in names]
    with db.write() as conn:
        folk = [person(conn, name.lower(), name) for name in SPREAD_PEOPLE]
        squads = [teams.create(conn, name=n, colour="lilac") for n in SPREAD_TEAMS]
        sorts = {key: key for key in BUILT_IN}
        for kind in fields.TYPES:
            key = f"{kind} field" if kind in BUILT_IN else kind  # a team field beside the team
            values = SPREAD_VALUES[kind]  # a new field type needs five values here, and an order
            field_id = fields.create(conn, name=f"F {kind}", type=kind, created_by=ada.id)
            fields.add_column(conn, project, field_id)
            fld = fields.get(conn, field_id)
            options = {}
            if kind in fields.SELECTS:
                options = {x: fields.add_option(conn, field_id, x, "mint") for x in "VWXYZ"}
            for i, task in enumerate(made):
                value = values[rank(key, i)]
                if kind in fields.SELECTS:
                    value = ",".join(str(options[x]) for x in value)
                elif kind == "person":
                    value = str(folk[SPREAD_PEOPLE.index(value)])
                elif kind == "team":
                    value = str(squads[SPREAD_TEAMS.index(value)])
                fields.set_value(conn, task, fld, value)
            sorts[key] = f"field:{field_id}"
        for i, task in enumerate(made):
            tasks.update(
                conn,
                task,
                {
                    "due_date": f"2026-03-0{rank('due', i) + 1}",
                    "start_date": f"2026-02-0{rank('start', i) + 1}",
                    "assignee_id": folk[rank("assignee", i)],
                    "team_id": squads[rank("team", i)],
                },
            )
            tasks.set_done(conn, task, True)
    for i, task in enumerate(made):
        done = f"2026-04-0{rank('completed', i) + 1}T12:00:00Z"
        stamp(db, task, created_at=f"2026-01-05T{MADE_AT[i]}Z", completed_at=done)
    drag(db, project, [made[i] for i in SPREAD_MANUAL])
    _, _, auth = bo_api
    return project, auth, sorts, names


def test_every_key_sorts_by_itself(client, spread):
    """Each sort, both ways, orders by its own key and by no other: every key ranks the five
    tasks differently from every other key, either way, and from the order they were made in
    and dragged into. Created keeps the two made in the same second in their dragged order
    both ways, and completed puts the first made, finished last, last."""
    project, auth, sorts, names = spread
    orders = {key: [names[i] for i in order] for key, order in SPREAD.items()}
    downs = {key: order[::-1] for key, order in orders.items()}
    downs["created"] = [names[i] for i in SPREAD_CREATED_DESC]
    every = [*orders.values(), *downs.values(), names, [names[i] for i in SPREAD_MANUAL]]
    assert len({tuple(order) for order in every}) == len(every)  # the fixture is as it says
    assert orders["completed"][-1] == names[0]
    assert orders["created"][1:3] == [names[2], names[1]]  # tied, in the dragged order
    assert listed(client, auth, project, completed=True) == [names[i] for i in SPREAD_MANUAL]
    for key, sort in sorts.items():
        assert listed(client, auth, project, f"{sort}:asc", completed=True) == orders[key], key
        assert listed(client, auth, project, f"{sort}:desc", completed=True) == downs[key], key


def test_due_orders_by_date_then_time_as_my_tasks_does(client, db, people, bo_api):
    """Due date by date; on one date, timed tasks by time before the untimed ones."""
    ada, _ = people
    _, _, auth = bo_api
    project = make_project(db, ada, "Workshop")
    dues = {
        "late": ("2026-03-02", None),
        "untimed": ("2026-03-01", None),
        "morning": ("2026-03-01", "09:00"),
        "evening": ("2026-03-01", "18:00"),
        "undated": (None, None),
    }
    made = {}
    for title, (day, time) in dues.items():
        made[title] = make_task(db, ada, project, title)
        with db.write() as conn:
            tasks.update(conn, made[title], {"due_date": day, "due_time": time})
    drag(db, project, [made[t] for t in ("undated", "late", "untimed", "evening", "morning")])
    assert listed(client, auth, project, "due") == [
        "morning",
        "evening",
        "untimed",
        "late",
        "undated",
    ]
    assert listed(client, auth, project, "due:desc") == [
        "late",
        "untimed",
        "evening",
        "morning",
        "undated",
    ]


NAMES = ["zed", "Émile", "adam", "émile", "Bob"]  # in their manual order


@pytest.mark.parametrize("key", ["title", "assignee", "team", "person", "text"])
def test_names_ignore_letter_case(client, db, people, bo_api, key):
    """Titles, assignees, owning teams, person fields and text fields sort by the name shown,
    ignoring case: `Bob` between `adam` and `zed`, and `Émile` and `émile` tied, so they keep
    their manual order in both directions. Where accented letters fall is not claimed."""
    ada, _ = people
    _, _, auth = bo_api
    project = make_project(db, ada, "Workshop")
    titled = [make_task(db, ada, project, f"task {i}") for i in range(len(NAMES))]
    drag(db, project, titled)
    with db.write() as conn:
        fld = None
        if key in ("person", "text"):
            fld = fields.get(conn, fields.create(conn, name="Named", type=key, created_by=ada.id))
            fields.add_column(conn, project, fld.id)
        for i, (task, name) in enumerate(zip(titled, NAMES, strict=True)):
            if key == "title":
                tasks.update(conn, task, {"title": name})
            elif key == "text":
                fields.set_value(conn, task, fld, name)
            elif key == "team":
                tasks.update(conn, task, {"team_id": teams.create(conn, name=name, colour="mint")})
            else:
                someone = person(conn, f"p{i}", name)
                if key == "assignee":
                    tasks.update(conn, task, {"assignee_id": someone})
                else:
                    fields.set_value(conn, task, fld, str(someone))
    by_title = {f"task {i}": name for i, name in enumerate(NAMES)} | {n: n for n in NAMES}
    sort = f"field:{fld.id}" if fld else key
    for direction, plain in (("asc", ["adam", "Bob", "zed"]), ("desc", ["zed", "Bob", "adam"])):
        names = [by_title[t] for t in listed(client, auth, project, f"{sort}:{direction}")]
        assert [n for n in names if n in plain] == plain, direction
        tied = names.index("Émile")
        assert names[tied + 1] == "émile", (direction, names)


def test_numbers_sort_numerically(client, db, people, bo_api):
    ada, _ = people
    _, _, auth = bo_api
    project = make_project(db, ada, "Workshop")
    numbers = ["100", "9", "", "-5", "10", "2.5"]
    made = [make_task(db, ada, project, f"n {n or 'none'}") for n in numbers]
    with db.write() as conn:
        fld = fields.get(conn, fields.create(conn, name="Hours", type="number", created_by=ada.id))
        fields.add_column(conn, project, fld.id)
        for task, n in zip(made, numbers, strict=True):
            fields.set_value(conn, task, fld, n)
    asc = ["n -5", "n 2.5", "n 9", "n 10", "n 100", "n none"]
    assert listed(client, auth, project, f"field:{fld.id}") == asc
    assert listed(client, auth, project, f"field:{fld.id}:desc") == [*asc[-2::-1], "n none"]


def test_single_select_sorts_in_option_order(client, db, people, bo_api):
    """By the option's place in the field's order, not its label or id; moving an option
    re-sorts, and an archived option keeps its place."""
    ada, _ = people
    _, _, auth = bo_api
    project = make_project(db, ada, "Workshop")
    done, review, _, draft = (
        make_task(db, ada, project, t) for t in ("done", "review", "empty", "draft")
    )
    with db.write() as conn:
        fid = fields.create(conn, name="Stage", type="single_select", created_by=ada.id)
        fields.add_column(conn, project, fid)
        fld = fields.get(conn, fid)
        opts = {x: fields.add_option(conn, fid, x, "mint") for x in ("Review", "Draft", "Done")}
        for task, label in ((done, "Done"), (review, "Review"), (draft, "Draft")):
            fields.set_value(conn, task, fld, str(opts[label]))
    sort = f"field:{fid}"
    assert listed(client, auth, project) == ["done", "review", "empty", "draft"]
    assert listed(client, auth, project, sort) == ["review", "draft", "done", "empty"]
    assert listed(client, auth, project, f"{sort}:desc") == ["done", "draft", "review", "empty"]
    with db.write() as conn:
        fields.move_option(conn, opts["Done"], -1)
    assert listed(client, auth, project, sort) == ["review", "done", "draft", "empty"]
    with db.write() as conn:
        fields.archive_option(conn, opts["Review"])
    assert listed(client, auth, project, sort) == ["review", "done", "draft", "empty"]


def test_multi_select_sorts_by_its_earliest_option_then_the_next(client, db, people, bo_api):
    """{A} < {A, B} < {A, C} < {B}, by the options' order; none last."""
    ada, _ = people
    _, _, auth = bo_api
    project = make_project(db, ada, "Workshop")
    held = {"B": "B", "AC": "A,C", "none": "", "A": "A", "AB": "A,B"}  # in manual order
    made = {name: make_task(db, ada, project, name) for name in held}
    with db.write() as conn:
        fid = fields.create(conn, name="Tags", type="multi_select", created_by=ada.id)
        fields.add_column(conn, project, fid)
        fld = fields.get(conn, fid)
        opts = {x: str(fields.add_option(conn, fid, x, "mint")) for x in "ABC"}
        for name, letters in held.items():
            ids = ",".join(opts[x] for x in letters.split(",") if x)
            fields.set_value(conn, made[name], fld, ids)
    sort = f"field:{fid}"
    assert listed(client, auth, project, sort) == ["A", "AB", "AC", "B", "none"]
    assert listed(client, auth, project, f"{sort}:desc") == ["B", "AC", "AB", "A", "none"]


def test_ties_keep_the_manual_order_both_ways(client, db, people, bo_api):
    """Equal values keep the dragged order, ascending and descending, on tasks whose manual
    order is neither their id order nor their creation order (nor either reversed). One task
    with a smaller value, dragged last, shows the sort ran."""
    ada, bo = people
    _, _, auth = bo_api
    project = make_project(db, ada, "Workshop")
    t1, t2, t3, t4, low = (make_task(db, ada, project, t) for t in ("t1", "t2", "t3", "t4", "low"))
    for i, task in enumerate((t3, t1, t4, t2, low)):
        stamp(db, task, created_at=f"2026-01-0{i + 1}T12:00:00Z")
    with db.write() as conn:
        crew = teams.create(conn, name="Stage crew", colour="mint")
        for task in (t1, t2, t3, t4):
            tasks.update(
                conn, task, {"due_date": "2026-03-01", "assignee_id": bo.id, "team_id": crew}
            )
        first = teams.create(conn, name="Front of house", colour="mint")
        tasks.update(conn, low, {"due_date": "2026-02-01", "assignee_id": ada.id, "team_id": first})
    drag(db, project, [t4, t2, t1, t3, low])
    tied = ["t4", "t2", "t1", "t3"]
    for key in ("due", "assignee", "team"):
        assert listed(client, auth, project, f"{key}:asc") == ["low", *tied], key
        assert listed(client, auth, project, f"{key}:desc") == [*tied, "low"], key


def milestones(db, people) -> tuple[int, dict[str, int]]:
    """Ada's project: tasks t1, t2 and milestones m1, m2 tie on every key (one due date, Bo,
    one team, one number); `low` sorts before them on each; milestone `m none` and task `e`
    have no value. Dragged so a milestone sits first and mid-run: m1, t1, m2, t2, low, m none,
    e. Answers (project, the ids by title, with "number" the number field's id)."""
    ada, bo = people
    project = make_project(db, ada, "Opening night")
    titles = ("m1", "t1", "m2", "t2", "low", "m none", "e")
    made = {title: make_task(db, ada, project, title) for title in titles}
    with db.write() as conn:
        crew = teams.create(conn, name="Stage crew", colour="mint")
        first = teams.create(conn, name="Front of house", colour="mint")
        number = fields.create(conn, name="Cost", type="number", created_by=ada.id)
        fields.add_column(conn, project, number)
        fld = fields.get(conn, number)
        for title in ("m1", "t1", "m2", "t2"):
            tasks.update(
                conn,
                made[title],
                {"due_date": "2026-03-01", "assignee_id": bo.id, "team_id": crew},
            )
            fields.set_value(conn, made[title], fld, "5")
        tasks.update(
            conn, made["low"], {"due_date": "2026-02-01", "assignee_id": ada.id, "team_id": first}
        )
        fields.set_value(conn, made["low"], fld, "1")
        for title in ("m1", "m2", "m none"):
            tasks.update(conn, made[title], {"milestone": True})
    drag(db, project, [made[t] for t in titles])
    return project, {**made, "number": number}


def test_a_milestone_ends_the_rows_it_ties_with(client, db, people, bo_api):
    """On every key, a milestone that ties with tasks comes after them ascending and before
    them descending; milestones among themselves, and tasks, keep the manual order; rows with
    no value, a milestone among them, follow in manual order both ways."""
    _, _, auth = bo_api
    project, made = milestones(db, people)
    for key in ("due", "assignee", "team", f"field:{made['number']}"):
        assert listed(client, auth, project, f"{key}:asc") == [
            "low",
            "t1",
            "t2",
            "m1",
            "m2",
            "m none",
            "e",
        ], key
        assert listed(client, auth, project, f"{key}:desc") == [
            "m1",
            "m2",
            "t1",
            "t2",
            "low",
            "m none",
            "e",
        ], key


def test_a_milestone_ends_its_ties_in_each_lane(client, db, people, bo_api):
    """Grouped, each lane puts its milestone at the end of its ties, read in the sort's
    direction, as the flat list does."""
    _, _, auth = bo_api
    project, _ = milestones(db, people)
    params = {"group": "assignee"}
    got = client.get(URL.format(project), params={**params, "sort": "due"}, headers=auth)
    assert [t["title"] for t in got.json()] == ["low", "t1", "t2", "m1", "m2", "m none", "e"]
    got = client.get(URL.format(project), params={**params, "sort": "due:desc"}, headers=auth)
    assert [t["title"] for t in got.json()] == ["low", "m1", "m2", "t1", "t2", "m none", "e"]


def test_sections_keep_their_order_and_their_tasks(client, db, people, bo_api):
    """Under a sort, the tasks in no section come first, then each section in its own order,
    each sorted within itself; no task leaves its section."""
    ada, _ = people
    _, _, auth = bo_api
    project = make_project(db, ada, "Workshop")
    with db.write() as conn:
        later = sections.create(conn, project, "Later")
        first = sections.create(conn, project, "First")
        sections.move(conn, first, above=None, below=later)
    dues = {
        "loose 1": (None, "2026-03-01"),
        "loose 2": (None, "2026-03-05"),
        "later 1": (later, "2026-03-09"),
        "later 2": (later, None),
        "later 3": (later, "2026-03-02"),
        "first 1": (first, "2026-03-03"),
        "first 2": (first, "2026-03-08"),
    }
    for title, (section, day) in dues.items():
        task = make_task(db, ada, project, title, section)
        with db.write() as conn:
            tasks.update(conn, task, {"due_date": day})
    assert listed(client, auth, project, "due:desc") == [
        "loose 2",
        "loose 1",
        "first 2",
        "first 1",
        "later 1",
        "later 3",
        "later 2",
    ]
    assert listed(client, auth, project, "due:asc") == [
        "loose 1",
        "loose 2",
        "first 1",
        "first 2",
        "later 3",
        "later 1",
        "later 2",
    ]


def test_no_sort_and_manual_give_the_dragged_order(client, ranked):
    """A pin: with no sort stored and none asked, and with `manual`, the list is dragged order."""
    project, auth, _ = ranked
    dragged = ["Charlie", "Echo", "Alpha", "delta", "bravo"]
    assert listed(client, auth, project, completed=True) == dragged
    assert listed(client, auth, project, "manual", completed=True) == dragged


# The caller's view, and what a request may ask -----------------------------------------------


def test_the_api_and_the_mcp_sort_alike(client, browser, ranked):
    project, auth, field_sorts = ranked
    bo = session_for(client, browser, "bo")
    for sort in ("due:desc", "title", field_sorts[0], f"{field_sorts[-1]}:desc", "manual"):
        api = listed(client, auth, project, sort, completed=True)
        mcp = bo.call("list_tasks", project_id=project, include_completed=True, sort=sort)
        assert [t["title"] for t in mcp] == api, sort
    assert [t["title"] for t in bo.call("list_tasks", project_id=project, sort="due")] == [
        "Echo",
        "delta",
    ]


def test_no_sort_answers_in_the_callers_own_view(client, db, browser, people, ranked):
    """Without a sort: the caller's own sort, else the project's default, else manual. Another
    person's own sort never drives it; a caller's own `manual` beats a sorted default."""
    from cairn.db import views

    _, bo = people
    project, auth, _ = ranked
    cy = users.by_login(db.read, "cy").id
    mcp = session_for(client, browser, "bo")

    def seen() -> list[str]:
        api = listed(client, auth, project, completed=True)
        tools = mcp.call("list_tasks", project_id=project, include_completed=True)
        assert [t["title"] for t in tools] == api
        return api

    dragged = ["Charlie", "Echo", "Alpha", "delta", "bravo"]
    assert seen() == dragged
    with db.write() as conn:
        views.set_own(conn, project, cy, "sort", "title:asc")
    assert seen() == dragged
    with db.write() as conn:
        views.set_default(conn, project, "sort", "due:desc", "manual")
    assert seen() == ["Charlie", "bravo", "Alpha", "Echo", "delta"]
    with db.write() as conn:
        views.set_own(conn, project, bo.id, "sort", "title:desc")
    assert seen() == ["Echo", "delta", "Charlie", "bravo", "Alpha"]
    with db.write() as conn:
        views.set_own(conn, project, bo.id, "sort", "manual")
    assert seen() == dragged
    with db.write() as conn:
        views.reset(conn, project, bo.id)
    assert seen() == ["Charlie", "bravo", "Alpha", "Echo", "delta"]
    assert listed(client, auth, project, "manual", completed=True) == dragged
    with db.write() as conn:
        assert views.set_default(conn, project, "sort", "manual", "manual") == "due:desc"
        assert views.default(conn, project, "sort") is None  # manual is no row
    assert seen() == dragged


def test_a_given_sort_is_never_stored(client, db, settings, people, ranked):
    """A sort in the request orders that answer only: nothing is written, and the next call
    without one answers in the stored view."""
    from cairn.db import views

    _, bo = people
    project, auth, _ = ranked
    with db.write() as conn:
        views.set_own(conn, project, bo.id, "sort", "title:desc")
    watcher = sqlite3.connect(settings.database)
    try:
        before = watcher.execute("PRAGMA data_version").fetchone()[0]
        assert listed(client, auth, project, "due", completed=True)[0] == "Alpha"
        assert watcher.execute("PRAGMA data_version").fetchone()[0] == before
    finally:
        watcher.close()
    assert listed(client, auth, project, completed=True)[0] == "Echo"
    assert views.effective(db.read, project, bo.id).values == {"sort": "title:desc"}


@pytest.fixture
def elsewhere(db, people, ranked):
    """Fields that aren't this project's columns: another public project's, a private
    project's, an archived one that was a column here, and an id never used."""
    ada, _ = people
    project, _, _ = ranked
    other = make_project(db, ada, "Elsewhere", "public")
    private = make_project(db, ada, "Chairs only", "private")
    with db.write() as conn:
        made = {}
        for name, home in (("other", other), ("private", private), ("archived", project)):
            made[name] = fields.create(conn, name=name, type="text", created_by=ada.id)
            fields.add_column(conn, home, made[name])
        conn.execute(
            "UPDATE field SET archived_at = '2026-01-01T00:00:00Z' WHERE id = ?",
            (made["archived"],),
        )
        made["missing"] = made["archived"] + 1000
    return made


BAD = ["bogus", "due:sideways", "manual:desc", "manual:asc", "", "Due", "due:", "field:x"]


def test_a_sort_that_isnt_one_of_the_lists_reads_the_same(client, browser, ranked, elsewhere):
    """An unknown key, or a field that isn't one of this project's columns, is a 400 whose
    sentence echoes the sort as sent and says nothing else, on the API and the MCP alike."""
    project, auth, _ = ranked
    mcp = session_for(client, browser, "bo")
    fields_ = [f"field:{fid}" for fid in elsewhere.values()]
    for sort in (*BAD, *fields_, *(f"{f}:desc" for f in fields_)):
        said = refused(client, auth, project, sort)
        assert said == f"sort: \"{sort}\" isn't one of this list's sorts."
        assert mcp.refusal("list_tasks", project_id=project, sort=sort) == said
    # A private project's real field and an id never used differ only in the id echoed.
    private = refused(client, auth, project, f"field:{elsewhere['private']}")
    missing = refused(client, auth, project, f"field:{elsewhere['missing']}")
    assert private.replace(str(elsewhere["private"]), "N") == missing.replace(
        str(elsewhere["missing"]), "N"
    )


def test_a_stale_stored_sort_falls_through(client, db, people, ranked):
    """A stored sort on a field that is no longer a column is skipped, never an error: a
    person's own falls through to the project's default, a stale default to the manual order.
    The row stays, so showing the column again brings the sort back."""
    from cairn.db import views

    _, bo = people
    project, auth, field_sorts = ranked
    text = int(field_sorts[0].split(":")[1])  # the text field
    number = int(field_sorts[1].split(":")[1])
    with db.write() as conn:
        views.set_default(conn, project, "sort", f"field:{number}:desc", "manual")
        views.set_own(conn, project, bo.id, "sort", f"field:{text}:asc")
    assert listed(client, auth, project, completed=True)[:3] == ["Alpha", "bravo", "Charlie"]
    with db.write() as conn:
        fields.remove_column(conn, project, text)
    by_default = listed(client, auth, project, completed=True)
    assert by_default == ["Charlie", "bravo", "Alpha", "Echo", "delta"]
    with db.write() as conn:
        conn.execute(
            "UPDATE field SET archived_at = '2026-01-01T00:00:00Z' WHERE id = ?", (number,)
        )
    assert listed(client, auth, project, completed=True) == [
        "Charlie",
        "Echo",
        "Alpha",
        "delta",
        "bravo",
    ]
    with db.write() as conn:
        conn.execute("UPDATE field SET archived_at = NULL WHERE id = ?", (number,))
        fields.add_column(conn, project, text)
    assert views.effective(db.read, project, bo.id).values == {"sort": f"field:{text}:asc"}
    assert listed(client, auth, project, completed=True)[:3] == ["Alpha", "bravo", "Charlie"]


def test_a_sort_on_a_project_you_cant_see_is_not_found(client, browser, db, people, bo_api):
    """Good or bad, a sort on a project the caller can't see is a 404, as for one that doesn't
    exist; the same requests on a project they can see answer."""
    ada, _ = people
    _, _, auth = bo_api
    hidden = make_project(db, ada, "Chairs only", "private")
    shown = make_project(db, ada, "Workshop", "public")
    mcp = session_for(client, browser, "bo")
    for sort in ("due", "due:desc", "bogus", "manual"):
        for project, status in ((hidden, 404), (shown, 200 if sort != "bogus" else 400)):
            answer = client.get(URL.format(project), params={"sort": sort}, headers=auth)
            assert answer.status_code == status, (sort, project, answer.text)
        assert mcp.refusal("list_tasks", project_id=hidden, sort=sort) == "not found"
    assert client.get(URL.format(99999), params={"sort": "due"}, headers=auth).status_code == 404


# The upgrade ---------------------------------------------------------------------------------


def _store() -> migrate.Migration:
    found = [m for m in migrate.available() if m.name.endswith("_view_settings.sql")]
    assert len(found) == 1, [m.name for m in migrate.available()]
    return found[0]


def _page_order(browser: Browser, project: int) -> list[int]:
    page = browser.get(f"/p/{project}")
    assert page.status_code == 200, page.text
    return [
        int(i) for i in re.findall(r'class="task-row[^"]*"[^>]*data-task-id="(\d+)"', page.text)
    ]


def test_the_upgrade_changes_no_projects_order(tmp_path: Path, monkeypatch):
    """A database from before the store, holding real rows, migrates with the store's migration
    alone and a backup first; no stored row changes, the new tables are empty, and every list
    (page and API, its owner and someone else) shows the order it showed before, which is not
    its due order. A project made after the upgrade shows its manual order too."""
    store = _store()
    every = migrate.available()
    below = [m for m in every if m.version < store.version]
    up_to_store = [m for m in migrate.available() if m.version <= store.version]
    settings = make_settings(tmp_path / "data")
    with Database(settings.database) as database:
        monkeypatch.setattr(migrate, "available", lambda: below)
        migrate.migrate(database, settings.backups)
        monkeypatch.setattr(migrate, "available", lambda: up_to_store)  # this upgrade, no later
        with database.write() as conn:
            ada = person(conn, "ada", "Ada Example")
            person(conn, "bo", "Bo Example")
            conn.execute("UPDATE user SET password_hash = ?", (passwords.hash_password(PASSWORD),))
            pid = [
                projects.create(conn, name=name, owner_id=ada, visibility="public")
                for name in ("Conference", "Plain")
            ]
            later = sections.create(conn, pid[0], "Later")
            first = sections.create(conn, pid[0], "First")
            sections.move(conn, first, above=None, below=later)
            made = {}
            for title, project, section, due in (
                ("loose soon", pid[0], None, "2026-03-01"),
                ("loose late", pid[0], None, "2026-03-09"),
                ("loose mid", pid[0], None, "2026-03-05"),
                ("first late", pid[0], first, "2026-03-08"),
                ("first soon", pid[0], first, "2026-03-02"),
                ("done", pid[0], first, "2026-03-01"),
                ("later", pid[0], later, "2026-03-05"),
                ("binned", pid[0], None, "2026-03-01"),
                ("plain late", pid[1], None, "2026-03-07"),
                ("plain soon", pid[1], None, "2026-03-03"),
            ):
                made[title] = tasks.create(
                    conn, title=title, created_by=ada, project_id=project, section_id=section
                )
                tasks.update(conn, made[title], {"due_date": due})
            tasks.create(conn, title="a subtask", created_by=ada, parent_id=made["first soon"])
            tasks.add_home(conn, made["first late"], pid[1], None)
            tasks.set_done(conn, made["done"], True)
            tasks.trash(conn, made["binned"])
            loose = {"project_id": pid[0], "section_id": None}
            tasks.move(conn, made["loose late"], **loose, below=made["loose soon"])
            plain = {"project_id": pid[1], "section_id": None}
            tasks.move(
                conn,
                made["first late"],
                **plain,
                above=made["plain late"],
                below=made["plain soon"],
            )

        homes = "SELECT * FROM task_home ORDER BY task_id, project_id"
        before_homes = [tuple(r) for r in database.read.execute(homes)]
        before_rows = {p: _rows(database.read, p) for p in pid}
        order = {p: _by_section(database.read, p) for p in pid}
        # The manual order, which neither due order gives.
        assert order[pid[0]] == [
            made[t]
            for t in ("loose late", "loose soon", "loose mid", "first late", "first soon", "later")
        ]
        assert order[pid[1]] == [made[t] for t in ("plain late", "first late", "plain soon")]

        applied = migrate.migrate(database, settings.backups)
        assert [m.name for m in applied] == [store.name]
        assert list(settings.backups.glob(f"*-pre-v{store.version}.db"))
        assert [tuple(r) for r in database.read.execute(homes)] == before_homes
        assert {p: _rows(database.read, p) for p in pid} == before_rows
        for table in ("view_default", "view_personal"):
            assert database.read.execute(f"SELECT count(*) FROM {table}").fetchone()[0] == 0

    from cairn.web import create_app

    # Served as a release serves it: whatever came after the store migrates as it starts.
    monkeypatch.setattr(migrate, "available", lambda: every)
    with TestClient(app=create_app(settings), base_url="http://127.0.0.1:8000") as client:
        with client.app.state.db.write() as conn:
            pid.append(projects.create(conn, name="New", owner_id=ada, visibility="public"))
            older = tasks.create(conn, title="older", created_by=ada, project_id=pid[2])
            newer = tasks.create(conn, title="newer", created_by=ada, project_id=pid[2])
            tasks.move(conn, newer, project_id=pid[2], section_id=None, below=older)
        order[pid[2]] = [newer, older]
        browser = Browser(client)
        for username in ("ada", "bo"):
            sign_in(browser, username)
            key = mint(browser)
            for p in pid:
                assert _page_order(browser, p) == order[p], (username, p)
            client.cookies.clear()
            auth = bearer(client, *key)
            for p in pid:
                answer = client.get(URL.format(p), headers=auth)
                assert [t["id"] for t in answer.json()] == order[p], (username, p)


# The list query's rows and order, read with `t.*`: the upgrade's reads run on a schema from
# before the store, which lacks the columns later migrations add to `task` and the list reads.
_LISTED = """
SELECT t.*, h.section_id, h.position
  FROM task_home h JOIN task t ON t.id = h.task_id
 WHERE h.project_id = :project AND t.parent_id IS NULL AND t.deleted_at IS NULL
   AND (:completed OR t.completed_at IS NULL)
 ORDER BY h.section_id, h.position
"""


def _listed(conn, project: int, *, completed: bool = False) -> list[sqlite3.Row]:
    return conn.execute(_LISTED, {"project": project, "completed": int(completed)}).fetchall()


def _rows(conn, project: int) -> list[tuple]:
    return [tuple(r) for r in _listed(conn, project, completed=True)]


def _by_section(conn, project: int) -> list[int]:
    """A project's open top-level tasks as its list draws them: no section first, then each
    section in its order, each in the order of the list query."""
    rank = {s["id"]: i for i, s in enumerate(sections.of_project(conn, project), 1)}
    rows = sorted(_listed(conn, project), key=lambda r: rank.get(r["section_id"], 0))
    return [r["id"] for r in rows]
