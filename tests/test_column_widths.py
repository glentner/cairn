"""Column widths in a project's list: each person's own, kept on the server; the project's
default, which its editors make; each column falling back on its own (the person's, the
project's, its starting width); and the list drawing them, in one read of the view store.

Ada owns the Fair and is an admin; Bo edits it by name; Cy and Di only see it. Di's Retreat is
private. The Fair's columns are Notes (text, 152 px to start) and Cost (number, 92 px).
"""

# The made-up people of tests/test_editing.py are its fixtures, used here by name.
# ruff: noqa: F811

from __future__ import annotations

import json
import re
from types import SimpleNamespace

import pytest

from cairn.db import fields, views
from tests.test_editing import db, people  # noqa: F401
from tests.test_projects import HTMX, make_editor, make_project, make_task, on_list, sign_in
from tests.test_row_rights import statements


@pytest.fixture
def fair(db, people):
    ada, bo, _cy, di = people
    project = make_project(db, ada, "Fair")
    make_editor(db, project, bo)
    with db.write() as conn:
        notes = fields.create(conn, name="Notes", type="text", created_by=ada.id)
        cost = fields.create(conn, name="Cost", type="number", created_by=ada.id)
        fields.add_column(conn, project, notes)
        fields.add_column(conn, project, cost)
    task = make_task(db, ada, project, "Book the hall")
    make_task(db, ada, project, "Find chairs")
    retreat = make_project(db, di, "Retreat", visibility="private")
    return SimpleNamespace(project=project, notes=notes, cost=cost, task=task, retreat=retreat)


def post(browser, project: int, route: str, body: dict | None = None):
    """Post to a view route from the list, as its controls do."""
    return browser.post(
        f"/p/{project}/view{route}", body or {}, htmx=True, headers=on_list(f"/p/{project}")
    )


def set_width(browser, project: int, column: str, width: str) -> str:
    answer = post(browser, project, "/width", {"column": column, "width": width})
    assert answer.status_code == 200, answer.text
    return answer.text


def drawn(html: str) -> dict[str, str]:
    """The width variables on the list's `style`, by name, as drawn."""
    style = re.search(r'<div class="list"[^>]*style="([^"]*)"', html)
    assert style, "the list draws no style"
    return dict(re.findall(r"--w-([a-z0-9-]+): ([0-9]+)px", style[1]))


def listing(browser, project: int) -> str:
    answer = browser.get(f"/p/{project}", headers=HTMX)
    assert answer.status_code == 200, answer.text
    return answer.text


def stored(db, table: str, project: int) -> list[tuple]:
    return [
        (r["user_id"] if table == "view_personal" else None, json.loads(r["value"]))
        for r in db.read.execute(
            f"SELECT * FROM {table} WHERE project_id = ? AND key = 'widths'"
            + (" ORDER BY user_id" if table == "view_personal" else ""),
            (project,),
        )
    ]


def logged(db, project: int, field: str = "widths") -> list[tuple]:
    return [
        (r["actor_id"], json.loads(r["before"]), json.loads(r["after"]))
        for r in db.read.execute(
            "SELECT * FROM activity WHERE target_kind = 'project' AND target_id = ?"
            " AND field = ? ORDER BY id",
            (project, field),
        )
    ]


def activity_rows(db) -> int:
    return db.read.execute("SELECT count(*) FROM activity").fetchone()[0]


# A person's own widths ----------------------------------------------------------------------


def test_a_width_is_kept_for_its_person_alone_and_writes_no_activity(db, people, fair, browser):
    """Cy, who only sees the Fair, sets the task column and Notes: her list draws them, on a
    load as in the answer; a later width keeps the earlier; Di's list is unchanged; no activity
    row is written."""
    _, _, cy, _ = people
    sign_in(browser, "di")
    di_before = drawn(listing(browser, fair.project))
    assert di_before == {f"field-{fair.notes}": "152", f"field-{fair.cost}": "92"}
    rows = activity_rows(db)
    sign_in(browser, "cy")
    page = set_width(browser, fair.project, "title", "400")
    assert drawn(page)["title"] == "400"
    set_width(browser, fair.project, f"field:{fair.notes}", "300")
    mine = drawn(listing(browser, fair.project))
    assert mine["title"] == "400" and mine[f"field-{fair.notes}"] == "300"
    assert mine[f"field-{fair.cost}"] == "92" and "assignee" not in mine and "due" not in mine
    assert stored(db, "view_personal", fair.project) == [
        (cy.id, {"title": 400, f"field:{fair.notes}": 300})
    ]
    assert activity_rows(db) == rows
    sign_in(browser, "di")
    assert drawn(listing(browser, fair.project)) == di_before


@pytest.mark.parametrize(
    ("column", "width", "kept"),
    [
        ("title", "100", 288),
        ("title", "5000", 1200),
        ("assignee", "10", 80),
        ("due", "999", 480),
        ("field", "79", 80),
        ("field", "481", 480),
        ("field", "200", 200),
    ],
)
def test_a_width_is_clamped_to_its_columns_bounds(db, people, fair, browser, column, width, kept):
    sign_in(browser, "cy")
    key = f"field:{fair.cost}" if column == "field" else column
    set_width(browser, fair.project, key, width)
    assert stored(db, "view_personal", fair.project)[0][1] == {key: kept}
    assert drawn(listing(browser, fair.project))[key.replace(":", "-")] == str(kept)


@pytest.mark.parametrize(
    ("body", "said"),
    [
        ({"column": "team", "width": "200"}, "column: \"team\" isn't one of this list's columns."),
        ({"column": "field:999", "width": "200"}, 'column: "field:999" isn\'t'),
        ({"width": "200"}, 'column: "" isn\'t'),
        ({"column": "title", "width": "wide"}, 'width: "wide" isn\'t a width in px.'),
        ({"column": "title", "width": "-5"}, 'width: "-5" isn\'t'),
        ({"column": "title", "width": "2.5"}, 'width: "2.5" isn\'t'),
        ({"column": "title", "width": "٣٠٠"}, "isn't a width in px"),
        ({"column": "title"}, 'width: "" isn\'t'),
    ],
)
def test_a_width_that_isnt_one_is_refused(db, people, fair, browser, body, said):
    sign_in(browser, "cy")
    before = list(db.read.iterdump())
    answer = post(browser, fair.project, "/width", body)
    assert answer.status_code == 400 and said in answer.text, answer.text
    assert list(db.read.iterdump()) == before


def test_a_width_on_a_project_you_cant_see_is_not_found(db, people, fair, browser):
    sign_in(browser, "bo")
    before = list(db.read.iterdump())
    for body in ({"column": "title", "width": "300"}, {"column": "bogus", "width": "x"}):
        answer = post(browser, fair.retreat, "/width", body)
        assert answer.status_code == 404, answer.text
    assert list(db.read.iterdump()) == before


# Falling back, column by column -------------------------------------------------------------


def test_each_column_falls_back_own_then_the_projects_then_its_start(db, people, fair, browser):
    """With a project default for the task column and Notes, Cy's own Notes wins over it; an
    empty width puts Notes back to the project's, and Cost (with no default) to its starting
    width, and leaves her other columns alone."""
    with db.write() as conn:
        views.set_default(
            conn, fair.project, "widths", {"title": 500, f"field:{fair.notes}": 250}, {}
        )
    sign_in(browser, "cy")
    set_width(browser, fair.project, f"field:{fair.notes}", "320")
    set_width(browser, fair.project, f"field:{fair.cost}", "140")
    set_width(browser, fair.project, "due", "130")
    got = drawn(listing(browser, fair.project))
    assert got["title"] == "500" and got[f"field-{fair.notes}"] == "320"
    assert got[f"field-{fair.cost}"] == "140" and got["due"] == "130"
    got = drawn(set_width(browser, fair.project, f"field:{fair.notes}", ""))
    assert got[f"field-{fair.notes}"] == "250"  # the project's
    assert got[f"field-{fair.cost}"] == "140" and got["due"] == "130"  # untouched
    got = drawn(set_width(browser, fair.project, f"field:{fair.cost}", ""))
    assert got[f"field-{fair.cost}"] == "92"  # its starting width: no default for it
    got = drawn(set_width(browser, fair.project, "due", ""))
    assert "due" not in got  # the stylesheet's own
    assert stored(db, "view_personal", fair.project) == []  # an empty map is no row


def test_the_person_wins_over_the_project_for_a_key_both_hold(db, people, fair):
    _, _, cy, _ = people
    with db.write() as conn:
        views.set_default(conn, fair.project, "sort", "due:asc", "manual")
        views.set_own(conn, fair.project, cy.id, "sort", "title:desc")
        views.set_default(conn, fair.project, "widths", {"title": 500}, {})
        views.set_own(conn, fair.project, cy.id, "widths", {"title": 300})
    view = views.effective(db.read, fair.project, cy.id)
    assert view.values == {"sort": "title:desc", "widths": {"title": 300}}
    assert view.defaults == {"sort": "due:asc", "widths": {"title": 500}}
    assert view.own == frozenset({"sort", "widths"})


def test_a_stored_width_the_list_cant_use_is_ignored(db, people, fair, browser):
    """Junk in either map (not a number, a fraction, a boolean, a column that isn't one, a
    map that isn't one) is skipped when drawn, never an error; out-of-bounds numbers are
    clamped."""
    _, _, cy, _ = people
    with db.write() as conn:
        views.set_default(conn, fair.project, "widths", ["title", 400], {})
        views.set_own(
            conn,
            fair.project,
            cy.id,
            "widths",
            {
                "title": "wide",
                "assignee": 2.5,
                "due": True,
                "team": 200,
                "field:999": 200,
                f"field:{fair.notes}": 9000,
            },
        )
    sign_in(browser, "cy")
    got = drawn(listing(browser, fair.project))
    assert got == {f"field-{fair.notes}": "480", f"field-{fair.cost}": "92"}


# Resetting, and the project's default --------------------------------------------------------


def test_reset_drops_your_widths_and_keeps_your_folds(db, people, fair, browser):
    """The control offers the reset once Cy has a width and none before; the reset drops her
    widths with her sort and keeps her open rows."""
    _, _, cy, _ = people
    reset = f'hx-post="/p/{fair.project}/view/reset"'
    sign_in(browser, "cy")
    assert reset not in listing(browser, fair.project)
    with db.write() as conn:
        views.set_own(conn, fair.project, cy.id, views.EXPANDED, [fair.task])
    page = set_width(browser, fair.project, "title", "400")
    assert reset in page
    answer = post(browser, fair.project, "/reset")
    assert answer.status_code == 200 and reset not in answer.text
    assert "title" not in drawn(answer.text)
    assert views.effective(db.read, fair.project, cy.id).values == {"expanded": [fair.task]}


def test_an_editor_makes_their_widths_the_projects(db, people, fair, browser):
    """Bo's widths, his own over the project's, become the project's: Cy (with none of her
    own) sees them, Di keeps her own; one activity row; Bo's own go."""
    _, bo, _, di = people
    with db.write() as conn:
        views.set_default(conn, fair.project, "widths", {"due": 150, "title": 500}, {})
    sign_in(browser, "di")
    set_width(browser, fair.project, "title", "333")
    sign_in(browser, "bo")
    set_width(browser, fair.project, "title", "420")
    page = set_width(browser, fair.project, f"field:{fair.cost}", "120")
    assert "Make this the project&#39;s view" in page or "Make this the project's view" in page
    answer = post(browser, fair.project, "/default", {"sort": "manual", "group": "none"})
    assert answer.status_code == 200, answer.text
    made = {"due": 150, "title": 420, f"field:{fair.cost}": 120}
    assert stored(db, "view_default", fair.project) == [(None, made)]
    assert logged(db, fair.project) == [(bo.id, {"due": 150, "title": 500}, made)]
    assert stored(db, "view_personal", fair.project) == [(di.id, {"title": 333})]
    assert f'hx-post="/p/{fair.project}/view/reset"' not in answer.text  # Bo follows it
    sign_in(browser, "cy")
    got = drawn(listing(browser, fair.project))
    assert got["title"] == "420" and got["due"] == "150" and got[f"field-{fair.cost}"] == "120"
    sign_in(browser, "di")
    assert drawn(listing(browser, fair.project))["title"] == "333"
    sign_in(browser, "bo")  # again, with nothing changed: no second row
    post(browser, fair.project, "/default", {"sort": "manual", "group": "none"})
    assert len(logged(db, fair.project)) == 1


def test_only_an_editor_makes_the_projects_widths(db, people, fair, browser):
    sign_in(browser, "cy")
    page = set_width(browser, fair.project, "title", "400")
    assert "/view/default" not in page
    before = list(db.read.iterdump())
    answer = post(browser, fair.project, "/default", {"sort": "manual", "group": "none"})
    assert answer.status_code == 403, answer.text
    assert answer.text == "Only this project's editors can change its default view."
    assert list(db.read.iterdump()) == before


# A width belongs to its column ---------------------------------------------------------------


def test_moving_a_column_keeps_its_width(db, people, fair, browser):
    sign_in(browser, "bo")
    set_width(browser, fair.project, f"field:{fair.notes}", "260")
    answer = browser.post(
        f"/p/{fair.project}/fields/{fair.notes}/move",
        {"to": "right"},
        htmx=True,
        headers=on_list(f"/p/{fair.project}"),
    )
    assert answer.status_code == 200, answer.text
    assert drawn(answer.text)[f"field-{fair.notes}"] == "260"
    assert f"--field-cols: var(--w-field-{fair.cost}) var(--w-field-{fair.notes});" in answer.text


def test_removing_a_column_drops_its_width_everywhere(db, people, fair, browser):
    """Removing Notes strips it from Cy's map (her others kept), from Di's (her row goes) and
    from the project's default, with an activity row for the default's; added again, Notes
    starts at its starting width."""
    _, bo, cy, di = people
    notes, cost = f"field:{fair.notes}", f"field:{fair.cost}"
    with db.write() as conn:
        views.set_default(conn, fair.project, "widths", {notes: 300, "title": 400}, {})
        views.set_own(conn, fair.project, cy.id, "widths", {notes: 200, cost: 150})
        views.set_own(conn, fair.project, di.id, "widths", {notes: 250})
    sign_in(browser, "bo")
    answer = browser.post(
        f"/p/{fair.project}/fields/{fair.notes}/remove",
        htmx=True,
        headers=on_list(f"/p/{fair.project}"),
    )
    assert answer.status_code == 200, answer.text
    assert stored(db, "view_default", fair.project) == [(None, {"title": 400})]
    assert stored(db, "view_personal", fair.project) == [(cy.id, {cost: 150})]
    assert logged(db, fair.project) == [(bo.id, {notes: 300, "title": 400}, {"title": 400})]
    with db.write() as conn:
        fields.add_column(conn, fair.project, fair.notes)
    sign_in(browser, "di")
    assert drawn(listing(browser, fair.project))[f"field-{fair.notes}"] == "152"


def test_removing_a_column_the_default_never_held_writes_no_widths_row(db, people, fair, browser):
    sign_in(browser, "bo")
    browser.post(
        f"/p/{fair.project}/fields/{fair.cost}/remove",
        htmx=True,
        headers=on_list(f"/p/{fair.project}"),
    )
    assert logged(db, fair.project) == []
    assert len(logged(db, fair.project, "column")) == 1


# Drawing -------------------------------------------------------------------------------------


def test_the_list_draws_each_width_as_a_variable_in_the_columns_order(db, people, fair, browser):
    """Every set width is a variable on the list, the task column's, Assignee's and Due date's
    only when set; the field tracks and the list's floor are composed from them."""
    sign_in(browser, "cy")
    set_width(browser, fair.project, "assignee", "200")
    page = set_width(browser, fair.project, "title", "350")
    n, c = fair.notes, fair.cost
    assert (
        f'style="--w-title: 350px; --w-assignee: 200px; --w-field-{n}: 152px; '
        f"--w-field-{c}: 92px; --field-cols: var(--w-field-{n}) var(--w-field-{c}); "
        f'--fields-w: calc(var(--w-field-{n}) + var(--w-field-{c}) + 16px)"'
    ) in page


def test_a_list_with_no_widths_and_no_columns_draws_no_style(db, people, browser):
    ada = people[0]
    bare = make_project(db, ada, "Bare")
    sign_in(browser, "ada")
    assert re.search(r'<div class="list"[^>]*>', listing(browser, bare))[0].find("style=") == -1


def test_the_task_column_has_bounds_of_its_own():
    from cairn.db import widths

    assert widths.bounds("title") == (288, 1200)
    for key in ("assignee", "due", "field:3"):
        assert widths.bounds(key) == (80, 480)


# The store is read once ----------------------------------------------------------------------


def test_a_list_reads_the_view_store_once(db, people, fair, browser, monkeypatch):
    """A list's draw and a tick's redraw each run one statement on the view store, with an own
    width, a default width and an own sort on a field no longer a column (which falls back to
    the project's sort) all present."""
    _, bo, _, _ = people
    with db.write() as conn:
        views.set_default(conn, fair.project, "widths", {"title": 500}, {})
        views.set_default(conn, fair.project, "sort", "title:asc", "manual")
        views.set_own(conn, fair.project, bo.id, "widths", {"due": 140})
        views.set_own(conn, fair.project, bo.id, "sort", f"field:{fair.notes}:asc")
        fields.remove_column(conn, fair.project, fair.notes)
    sign_in(browser, "bo")
    url = f"/p/{fair.project}"
    listing(browser, fair.project)  # once unmeasured: every reader opened

    def store_reads(seen) -> list[str]:
        return [s.sql for s in seen if "view_personal" in s.sql or "view_default" in s.sql]

    with statements(db, monkeypatch) as seen:
        page = listing(browser, fair.project)
    assert len(store_reads(seen)) == 1, store_reads(seen)
    got = drawn(page)
    assert got["title"] == "500" and got["due"] == "140"
    assert 'view-sort__label">Task name</span>' in page  # the project's sort, read in the one
    with statements(db, monkeypatch) as seen:
        answer = browser.post(
            f"/t/{fair.task}/complete", {"done": "1"}, htmx=True, headers={"cairn-list": url}
        )
    assert answer.status_code == 200, answer.text
    assert len(store_reads(seen)) == 1, store_reads(seen)
    assert drawn(answer.text)["title"] == "500"


def test_every_named_column_has_a_handle_for_every_viewer(db, people, fair, browser):
    """The task column, Due date, Assignee and each field, not the "+": a separator named by
    its column, reachable by keyboard, with its bounds; for an editor and a viewer alike."""
    for who in ("bo", "cy"):
        sign_in(browser, who)
        page = listing(browser, fair.project)
        found = re.findall(
            r'<span class="list__handle" role="separator" aria-orientation="vertical"'
            r' tabindex="0" aria-label="Resize the ([^"]+) column"\s+aria-valuemin="(\d+)"'
            r' aria-valuemax="(\d+)" data-col="([^"]+)" data-var="([^"]+)">',
            page,
        )
        n, c = fair.notes, fair.cost
        assert found == [
            ("Task name", "288", "1200", "title", "--w-title"),
            ("Due date", "80", "480", "due", "--w-due"),
            ("Assignee", "80", "480", "assignee", "--w-assignee"),
            ("Notes", "80", "480", f"field:{n}", f"--w-field-{n}"),
            ("Cost", "80", "480", f"field:{c}", f"--w-field-{c}"),
        ], (who, found)
