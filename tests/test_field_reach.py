"""A field a person can't reach answers exactly as a field that doesn't exist.

The shared field library is reached by id through the field's dialog (`/f/…`) and its options
(`/o/…`). A field is in a person's library when they made it or a project they can see shows
it (`fields.usable`); any other field answers as missing, with the same status and body, and
changes nothing, for everyone, admins included (AGENTS.md § Invariants § 1). For a field in
the library the editing rule answers as it always has: the dialog or the save for someone who
may change the field, and the rule's sentence (403) for someone who may not.
"""

# The made-up people and world of tests/test_editing.py are its fixtures, used here by name.
# ruff: noqa: F811

from __future__ import annotations

from types import SimpleNamespace

import pytest

from cairn.db import fields
from tests.test_editing import db, people, snapshot, world  # noqa: F401
from tests.test_projects import HTMX, make_editor, make_project, sign_in

MISSING = 999_999

# The library routes, each with something it would change were it allowed: (method, path,
# form). `{field}` and `{option}` are filled with the ids under test.
FIELD_ROUTES = [
    ("GET", "/f/{field}/edit", {}),
    ("POST", "/f/{field}", {"name": "Peek"}),
    ("POST", "/f/{field}/options", {"label": "Peek"}),
]
OPTION_ROUTES = [
    ("POST", "/o/{option}", {"label": "Peek", "colour": "coral"}),
    ("POST", "/o/{option}/archive", {}),
    ("POST", "/o/{option}/archive", {"restore": "1"}),
    ("POST", "/o/{option}/move", {"to": "down"}),
]
LIBRARY_ROUTES = FIELD_ROUTES + OPTION_ROUTES

FIELD_RULE = "Only the editors of a project showing this field can change it."
OPTIONS_RULE = "Only the editors of a project showing this field can change its options."


@pytest.fixture
def reach(db, people, world):
    """Out of Bo's reach and Ada's (an admin), a field of each kind with its own branches:
    Weather (a select) and Depth (a number) shown only by Cy's private Diary; Spare (a select)
    and Note (text), which Cy made and no project shows. Bo's Tent is a select Bo made that
    only Diary shows, so it stays in Bo's library though he sees no project showing it."""
    _ada, bo, cy, _di = people
    diary = make_project(db, cy, "Diary", visibility="private")
    with db.write() as conn:
        weather = fields.create(conn, name="Weather", type="single_select", created_by=cy.id)
        rain = fields.add_option(conn, weather, "Rain", "sky")
        fields.add_option(conn, weather, "Sun", "butter")
        fields.add_column(conn, diary, weather)
        spare = fields.create(conn, name="Spare", type="single_select", created_by=cy.id)
        spare_one = fields.add_option(conn, spare, "One", "mint")
        fields.add_option(conn, spare, "Two", "sand")
        depth = fields.create(
            conn, name="Depth", type="number", created_by=cy.id, settings={"precision": 1}
        )
        fields.add_column(conn, diary, depth)
        note = fields.create(conn, name="Note", type="text", created_by=cy.id)
        tent = fields.create(conn, name="Tent", type="single_select", created_by=bo.id)
        pole = fields.add_option(conn, tent, "Pole", "slate")
        fields.add_option(conn, tent, "Peg", "rose")
        fields.add_column(conn, diary, tent)
    return SimpleNamespace(
        diary=diary,
        weather=weather,
        rain=rain,
        spare=spare,
        spare_one=spare_one,
        tent=tent,
        pole=pole,
        # Outside Bo's and Ada's library: fields of every kind, and options of the selects.
        fields=[weather, spare, depth, note],
        options=[rain, spare_one],
    )


def out_of_reach(reach, path: str) -> list[int]:
    """The ids outside the library a path takes: fields under `/f/`, options under `/o/`."""
    return reach.fields if path.startswith("/f/") else reach.options


# Headers a prober could read an answer by, besides its status, type and body.
TELLING = ("location", "allow", "set-cookie", "content-type")


def answer(browser, method: str, url: str, form: dict, htmx: bool) -> tuple:
    """What a request is answered with, as a person (or a probe) sees it, by any method: its
    status, body and every header that could tell two answers apart (htmx's `hx-*` ones and
    `TELLING`). A GET carries the form as its query string."""
    headers = dict(HTMX) if htmx else {}
    if method == "GET":
        response = browser.get(url, params=form, headers=headers)
    else:
        headers["x-csrftoken"] = browser.csrf()
        response = browser.client.request(method, url, data=form, headers=headers)
    told = sorted(
        (name, value)
        for name, value in response.headers.multi_items()
        if name.startswith("hx-") or name in TELLING
    )
    return response.status_code, response.text, told


def changes(db) -> tuple:
    """The whole database and its change counter, to show a request changed nothing."""
    return snapshot(db), db.read.execute("PRAGMA data_version").fetchone()[0]


def url_for(path: str, ident: int) -> str:
    return path.format(field=ident, option=ident)


# A field outside the library answers as a missing one ---------------------------------------


@pytest.mark.parametrize("who", ["bo", "ada"])
def test_a_field_out_of_reach_answers_as_a_missing_one(db, world, reach, browser, who, subtests):
    """Bo, who sees Conference, and Ada, an admin: each library route, on a direct load and
    through htmx, answers a field (or option) outside their library as it answers an id that
    doesn't exist."""
    sign_in(browser, who)
    for method, path, form in LIBRARY_ROUTES:
        for htmx in (True, False):
            missing = answer(browser, method, url_for(path, MISSING), form, htmx)
            assert missing[0] == 404
            for ident in out_of_reach(reach, path):
                url = url_for(path, ident)
                with subtests.test(who=who, url=url, form=form, htmx=htmx):
                    assert answer(browser, method, url, form, htmx) == missing


@pytest.mark.parametrize("who", ["bo", "ada"])
def test_a_field_out_of_reach_is_left_as_it_was(db, world, reach, browser, who, subtests):
    """A change sent to a field (or option) outside the person's library changes nothing: not
    the field, not its options, not the library's history."""
    sign_in(browser, who)
    for method, path, form in LIBRARY_ROUTES:
        for htmx in (True, False):
            for ident in out_of_reach(reach, path):
                url = url_for(path, ident)
                with subtests.test(who=who, url=url, form=form, htmx=htmx):
                    before = changes(db)
                    logged = db.read.execute("SELECT count(*) FROM field_activity").fetchone()
                    answer(browser, method, url, form, htmx)
                    assert changes(db) == before
                    after = db.read.execute("SELECT count(*) FROM field_activity").fetchone()
                    assert tuple(after) == tuple(logged)


# A field in the library answers as it always has ------------------------------------------


def _rule_for(path: str) -> str:
    return FIELD_RULE if path in ("/f/{field}/edit", "/f/{field}") else OPTIONS_RULE


def test_a_field_in_reach_answers_as_before(db, people, world, reach, browser, subtests):
    """Someone who may change a field gets its dialog or the save; someone who reaches it but
    may not gets the rule's sentence. Bo reaches Tent because he made it, though only Diary,
    which he can't see, shows it; Cy may change Tent from her Diary."""
    _ada, bo, _cy, _di = people
    w = world
    may_change = [
        ("ada", w.stage, w.draft),  # an admin, on her own project's field
        ("cy", reach.weather, reach.rain),  # Diary's owner
        ("cy", reach.tent, reach.pole),
    ]
    may_not = [
        ("bo", w.stage, w.draft),  # sees Conference, edits no project showing Stage
        ("bo", reach.tent, reach.pole),  # made Tent, sees no project showing it
    ]
    for who, field, option in may_change + may_not:
        sign_in(browser, who)
        for method, path, form in LIBRARY_ROUTES:
            url = url_for(path, field if path.startswith("/f/") else option)
            with subtests.test(who=who, url=url, form=form):
                status, body, _headers = answer(browser, method, url, form, htmx=True)
                if (who, field, option) in may_change:
                    assert status in (200, 204), body
                else:
                    assert (status, body) == (403, _rule_for(path))
    # Bo edits a project showing Stage: now it's his to change.
    make_editor(db, w.conference, bo)
    sign_in(browser, "bo")
    assert answer(browser, "POST", f"/f/{w.stage}", {"name": "Phase"}, True)[0] == 204
