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

import re
from collections.abc import Mapping
from itertools import product
from pathlib import Path
from types import SimpleNamespace

import pytest

import cairn.web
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


# A kind's settings, for the kinds that take any.
SETTINGS = {"number": {"precision": 1}}


@pytest.fixture
def reach(db, people, world):
    """Out of Bo's reach and Ada's (an admin): a field of every kind the library has
    (`fields.TYPES`), each shown only by Cy's private Diary, and Spare (a select) and Note
    (text), which Cy made and no project shows. Each select among them has an option in use
    and an archived one. Bo's Tent is a select Bo made that only Diary shows, so it stays in
    Bo's library though he sees no project showing it."""
    _ada, bo, cy, _di = people
    diary = make_project(db, cy, "Diary", visibility="private")
    with db.write() as conn:
        shown = {}
        for kind, label in fields.TYPES.items():
            made = fields.create(
                conn,
                name=f"Diary {label.lower()}",
                type=kind,
                created_by=cy.id,
                settings=SETTINGS.get(kind),
            )
            fields.add_column(conn, diary, made)
            shown[kind] = made
        spare = fields.create(conn, name="Spare", type="single_select", created_by=cy.id)
        note = fields.create(conn, name="Note", type="text", created_by=cy.id)
        options = []
        for select in [*(shown[kind] for kind in fields.SELECTS), spare]:
            options.append(fields.add_option(conn, select, "Rain", "sky"))
            options.append(fields.add_option(conn, select, "Sun", "butter"))
            fields.archive_option(conn, options[-1])
        tent = fields.create(conn, name="Tent", type="single_select", created_by=bo.id)
        pole = fields.add_option(conn, tent, "Pole", "slate")
        fields.add_option(conn, tent, "Peg", "rose")
        fields.add_column(conn, diary, tent)
        out = [*shown.values(), spare, note]
        kinds = {fields.get(conn, field).type for field in out}
        assert kinds == set(fields.TYPES), (
            f"no field out of reach of kind {set(fields.TYPES) - kinds}"
        )
        archived = [fields.option(conn, option)["archived_at"] is not None for option in options]
        assert any(archived) and not all(archived)
    weather = shown["single_select"]
    return SimpleNamespace(
        diary=diary,
        weather=weather,
        rain=fields.options(db.read, weather)[0]["id"],
        tent=tent,
        pole=pole,
        # Outside Bo's and Ada's library: a field of every kind, and the selects' options, in
        # use and archived.
        fields=out,
        options=options,
    )


def out_of_reach(reach, path: str) -> list[int]:
    """The ids outside the library a path takes: fields under `/f/`, options under `/o/`."""
    return reach.fields if path.startswith("/f/") else reach.options


def answer(
    browser,
    method: str,
    url: str,
    form: dict,
    htmx: bool | Mapping[str, str],
    accept: str | None = None,
    query: dict | None = None,
) -> tuple:
    """What a request is answered with, as a person (or a probe) sees it, by any method: its
    status, body and every header, each one compared (the test client adds no `Date`, so
    nothing differs between two answers unless the app made it differ).

    `htmx` is True for `HX-Request` alone, or the htmx headers to send. A GET carries the form
    as its query string; any other method sends it as the body, and `query`, when given, as
    its query string. `accept`, when given, is sent as the `Accept` header."""
    headers = dict(HTMX if htmx is True else htmx or {})
    if accept is not None:
        headers["accept"] = accept
    if method == "GET":
        response = browser.get(url, params=form, headers=headers)
    else:
        headers["x-csrftoken"] = browser.csrf()
        response = browser.client.request(method, url, data=form, params=query, headers=headers)
    told = sorted(response.headers.multi_items())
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


# Every route the app registers under /f/ and /o/ ------------------------------------------

# The routes this walk must reach, so it can't pass by finding none.
KNOWN = {
    ("GET", "/f/{field_id:int}/edit"),
    ("POST", "/f/{field_id:int}"),
    ("POST", "/f/{field_id:int}/options"),
    ("POST", "/o/{option_id:int}"),
    ("POST", "/o/{option_id:int}/archive"),
    ("POST", "/o/{option_id:int}/move"),
}


WEB = Path(cairn.web.__file__).parent

# The keys `cairn.js` posts when a row or a section is dropped in a new place (its `dropped`
# calls): written out, since they're built in script, not named in a template.
DRAG_KEYS = {"project", "section", "above", "below"}


def _form_keys() -> set[str]:
    """The keys the templates name: each `input`, `select`, `textarea` and `button` `name`,
    and each key written literally in a single-quoted `hx-vals`. The CSRF token is left out: the
    walk sends it as a header."""
    keys = set()
    for page in WEB.glob("templates/**/*.html"):
        text = page.read_text()
        keys.update(re.findall(r"<(?:input|select|textarea|button)\b[^>]*?\bname=\"(\w+)\"", text))
        for vals in re.findall(r"hx-vals='([^']*)'", text):
            keys.update(re.findall(r'"(\w+)"\s*:', vals))
    return keys - {"_csrf_token"}


def _query_keys() -> set[str]:
    """The query-string keys written into a link: each `?key=` or `&key=` in the templates,
    `cairn.js` and the route modules."""
    keys = set()
    for source in [*WEB.glob("templates/**/*.html"), WEB / "static/js/cairn.js"]:
        keys.update(re.findall(r"[?&](\w+)=", source.read_text()))
    for source in WEB.glob("routes/*.py"):
        keys.update(re.findall(r"[?&](\w+)=", source.read_text()))
    return keys


# The keys the walk sends: the field dialog's with values that would change something, and
# the templates' form keys, the drag keys and the query-string keys above, each as "1". A GET
# gets them as its query string, `p` (the list the dialog was opened from) among them; any
# other method gets them as its body and again as its query string.
DIALOG_FORM = {
    "name": "Peek",
    "label": "Peek",
    "colour": "coral",
    "precision": "1",
    "unit": "h",
    "to": "down",
    "restore": "1",
    "p": "1",
}
EVERY_FORM = {
    **dict.fromkeys(_form_keys() | DRAG_KEYS | _query_keys(), "1"),
    **DIALOG_FORM,
}
# The ways the walk asks: with every key above and with none, and accepting whatever comes, a
# page, or JSON (the test client's default `*/*`, `text/html`, `application/json`). No request
# goes without an `Accept` header.
FORMS = {"every key": EVERY_FORM, "no keys": {}}
ACCEPTS = (None, "text/html", "application/json")


def htmx_ways(page: str) -> dict[str, Mapping[str, str]]:
    """The htmx headers the walk sends, each way: none (a direct load); `HX-Request` and
    `HX-Current-URL` (`page`), as htmx sends them on every request; and those with
    `HX-History-Restore-Request`, as htmx sends them to restore a page from history."""
    htmx = {**HTMX, "hx-current-url": page}
    return {
        "direct": {},
        "htmx": htmx,
        "history restore": {**htmx, "hx-history-restore-request": "true"},
    }


# The parameters a library handler may take, each one the walk fills: a handler that takes any
# other (a JSON body, a header or query parameter of its own) fails until the walk learns to
# send it.
#
# What the walk doesn't try:
# - a key that no template names, `cairn.js` doesn't post (other than the drag keys) and no
#   link writes into a query string;
# - some of the keys without the rest, or a key with a value other than the one above;
# - a body that isn't a form (JSON, a file upload);
# - htmx's other headers (`HX-Target`, `HX-Trigger`, `HX-Trigger-Name`, `HX-Prompt`,
#   `HX-Boosted`), and any request header other than htmx's three above and `Accept` that a
#   handler reads for itself through `request`;
# - an `HX-Current-URL` other than the one page each person sees, or cookies other than the
#   session's.
FILLED = {"request", "db", "scope", "field_id", "option_id", "data", "p", "mine"}


def library_routes(app) -> list[tuple[str, str, set[str]]]:
    """Every (method, path, the handler's parameters) the app answers under `/f/` and `/o/`.
    A route that isn't plain HTTP (ASGI, a websocket) can't be walked, so it fails here."""
    found = []
    for route in app.routes:
        if not route.path.startswith(("/f/", "/o/")):
            continue
        handlers = getattr(route, "route_handlers", None)
        assert handlers is not None, f"{route.path}: the walk can't reach a {type(route).__name__}"
        for handler in handlers:
            taken = set(handler.parsed_fn_signature.parameters)
            for method in sorted(handler.http_methods):
                found.append((method, route.path, taken))
    return found


@pytest.mark.parametrize("who", ["bo", "ada"])
def test_every_library_route_answers_a_field_out_of_reach_as_missing(
    client, db, world, reach, browser, who, subtests
):
    """Walk every route the app registers under `/f/` and `/o/`, so one added later that
    answers a field outside the person's library differently from a missing one, or changes
    it, fails here.

    The walk asks each route every way in `FORMS`, `ACCEPTS` and `htmx_ways`, and fills the
    handler parameters in `FILLED`; a route that takes anything else fails until the walk
    learns to send it. The comment on `FILLED` lists what it doesn't try. Each way, a missing
    id must reach the handler and be answered 404 (Litestar's own OPTIONS aside), and a field
    in the library must not be, so a request the walk shapes wrong can't pass as "alike"."""
    sign_in(browser, who)
    walked = library_routes(client.app)
    reachable = {"field_id": world.stage, "option_id": world.draft}
    ways = htmx_ways(f"http://127.0.0.1:8000/p/{world.conference}")
    for method, path, taken in walked:
        params = re.findall(r"\{(\w+):\w+\}", path)
        probed = "field_id" if path.startswith("/f/") else "option_id"
        assert params and params[0] == probed, f"{path}: the walk fills only {probed} first"
        assert params == [probed], f"{path}: give this walk a value for {params[1:]}"
        assert taken <= FILLED, f"{method} {path}: give this walk a value for {taken - FILLED}"
        for (keys, form), accept, (way, htmx) in product(FORMS.items(), ACCEPTS, ways.items()):
            asked = (form, htmx, accept, form or None)
            missing = answer(browser, method, _fill(path, MISSING), *asked)
            if method != "OPTIONS":
                assert missing[0] == 404, f"{method} {path}: the walk's request {missing}"
            for ident in out_of_reach(reach, path):
                url = _fill(path, ident)
                with subtests.test(who=who, url=url, keys=keys, accept=accept, way=way):
                    before = changes(db)
                    assert answer(browser, method, url, *asked) == missing
                    assert changes(db) == before
            if method != "OPTIONS":
                url = _fill(path, reachable[probed])
                reached = answer(browser, method, url, *asked)
                assert reached[0] != 404, f"{method} {url}: a field in reach answered 404"
    assert {(m, p) for m, p, _ in walked} >= KNOWN


def _fill(path: str, ident: int) -> str:
    return re.sub(r"\{\w+:\w+\}", str(ident), path)
