"""A project's board: the List / Board switch kept per person and as the project's default,
the columns, and the cards, which are the list's tasks drawn a second way.

The cards are held to an oracle computed from the database alone (each task's home section,
the sections' and tasks' positions, the sort's key), never to `list_context`, which draws both
the list and the board, so a mistake it makes in both can't pass. Bo edits the Board project
by name; Cy and Di only see it; Ada owns it.
"""

# The made-up people of tests/test_editing.py and the Board project of
# tests/test_group_view.py are fixtures, used here by name.
# ruff: noqa: F811

from __future__ import annotations

import html as markup
import json
import re
from dataclasses import dataclass

import pytest

from cairn.db import activity, dependencies, fields, sections, tasks, views
from tests.test_editing import db, edit_controls, main_part, people  # noqa: F401
from tests.test_group_view import board  # noqa: F401
from tests.test_projects import HTMX, make_project, make_task, on_list, sign_in
from tests.test_row_rights import statements, unsettled_asks


def page_of(browser, project: int, query: str = "") -> str:
    got = browser.get(f"/p/{project}{query}", headers=HTMX)
    assert got.status_code == 200, got.text
    return main_part(got.text)


def post_view(browser, project: int, route: str = "", **data: str):
    return browser.post(
        f"/p/{project}/view{route}", data, htmx=True, headers=on_list(f"/p/{project}")
    )


def pick(browser, project: int, **data: str) -> str:
    """Post to your own view as the switch and the menu do; the page redrawn."""
    got = post_view(browser, project, **data)
    assert got.status_code == 200, got.text
    return main_part(got.text)


def is_board(page: str) -> bool:
    return '<div class="board" id="board"' in page and '<div class="list"' not in page


def switch(page: str) -> dict[str, str]:
    """The switch's buttons: each name and whether it's pressed."""
    found = re.search(r'<div class="layout-switch"[^>]*>(.*?)</div>', page, flags=re.S)
    assert found, "no List / Board switch"
    return {
        name: pressed
        for pressed, name in re.findall(
            r'aria-pressed="(true|false)"[^>]*hx-vals=\'\{"layout": "\w+"\}\'[^>]*>(\w+)</button>',
            found[1],
            flags=re.S,
        )
    }


CARD = r'<div class="task-card[ "]'


@dataclass
class Column:
    id: str
    name: str
    count: int
    cards: list[int]


def columns_of(page: str) -> list[Column]:
    """The board's columns as drawn, in order."""
    out = []
    for chunk in re.split(r'(?=<section class="board__col")', page)[1:]:
        head = re.search(r'<header class="board__head">(.*?)</header>', chunk, flags=re.S)[1]
        out.append(
            Column(
                id=re.search(r'id="(board-[^"]+)"', chunk)[1],
                name=" ".join(re.sub(r"<[^>]+>", " ", head).split()[:-1]),
                count=int(re.search(r'<span class="board__count">(\d+)</span>', head)[1]),
                cards=[int(t) for t in re.findall(CARD + r'[^>]*id="task-(\d+)"', chunk)],
            )
        )
    return out


def sort_key(sort: str):
    """The sort's key on a task row from the database, None for a task with no value."""
    key, _, _ = sort.partition(":")
    match key:
        case "title":
            return lambda r: r["title"].casefold()
        case "due":
            return lambda r: (
                (r["due_date"], r["due_time"] is None, r["due_time"] or "")
                if r["due_date"]
                else None
            )
    raise AssertionError(f"no oracle for {sort}")


def oracle(db, project: int, *, sort: str = "manual", completed: bool = False) -> list[tuple]:
    """Each column's id and its cards, from the database alone: the top-level live tasks homed
    in the project ("Show completed" deciding the completed ones), by home section, a "No
    section" column first while it holds a task or the project has no sections; within a
    column, under the manual order, the dragged position, and under a sort one stable sort
    across the project, from the manual order."""
    found = db.read.execute(
        "SELECT t.id, t.title, t.due_date, t.due_time, h.section_id, h.position,"
        "       s.position AS section_position"
        "  FROM task_home h JOIN task t ON t.id = h.task_id"
        "  LEFT JOIN section s ON s.id = h.section_id"
        " WHERE h.project_id = ? AND t.parent_id IS NULL AND t.deleted_at IS NULL"
        "   AND (? OR t.completed_at IS NULL)",
        (project, int(completed)),
    ).fetchall()
    found = sorted(
        found,
        key=lambda r: (r["section_id"] is not None, r["section_position"] or 0, r["position"]),
    )
    if sort != "manual":
        key, desc = sort_key(sort), sort.endswith(":desc")
        valued = sorted((r for r in found if key(r) is not None), key=key, reverse=desc)
        found = valued + [r for r in found if key(r) is None]
    homes = db.read.execute(
        "SELECT id FROM section WHERE project_id = ? ORDER BY position", (project,)
    ).fetchall()
    cols = [("board-s-none", None)] + [(f"board-s-{s['id']}", s["id"]) for s in homes]
    out = [(col, [r["id"] for r in found if r["section_id"] == sid]) for col, sid in cols]
    if out[0][1] or not homes:
        return out
    return out[1:]


def drawn(page: str) -> list[tuple]:
    return [(col.id, col.cards) for col in columns_of(page)]


# The setting --------------------------------------------------------------------------------


def test_every_project_shows_its_list_until_someone_picks_the_board(db, people, board, browser):
    """A project nobody has set draws the list, its switch naming List; for every viewer."""
    for who in ("ada", "bo", "cy"):
        sign_in(browser, who)
        page = page_of(browser, board.project)
        assert not is_board(page) and 'class="list"' in page, who
        assert switch(page) == {"List": "true", "Board": "false", "Graph": "false"}, who


def test_a_viewer_picks_the_board_for_themselves_alone(db, people, board, browser):
    """Cy, who only sees the project, picks Board with `layout` alone: her page is the board,
    on her next load and her next sign-in, Bo's and Di's stay the list, and nothing is
    written but her own view: no activity, no project default."""
    b = board
    _, _, cy, _ = people
    before = activity.of_project(db.read, b.project)
    sign_in(browser, "cy")
    page = pick(browser, b.project, layout="board")
    assert is_board(page)
    assert switch(page) == {"List": "false", "Board": "true", "Graph": "false"}
    assert views.effective(db.read, b.project, cy.id).values == {"layout": "board"}
    assert views.default(db.read, b.project, "layout") is None
    assert activity.of_project(db.read, b.project) == before
    for who, sees in (("di", False), ("bo", False), ("cy", True)):
        sign_in(browser, who)
        assert is_board(page_of(browser, b.project)) is sees, who
    page = pick(browser, b.project, layout="list")
    assert not is_board(page) and switch(page)["List"] == "true"


def test_a_layout_that_isnt_one_is_refused(db, people, board, browser):
    _, _, cy, _ = people
    sign_in(browser, "cy")
    for bogus in ("grid", "", "Board"):
        got = post_view(browser, board.project, layout=bogus)
        assert got.status_code == 400
        assert got.text == f"layout: \"{bogus}\" isn't one of this list's layouts."
    assert views.effective(db.read, board.project, cy.id).values == {}


def test_an_editor_makes_the_board_the_projects_view(db, people, board, browser):
    """ "Make this the project's view" sends the layout with the sort and the grouping; the
    layout's default writes one activity row; Cy, with no layout of her own, gets the board;
    Bo's own goes; Reset drops Cy's own layout with her sort and grouping."""
    b = board
    _, bo, cy, _ = people
    sign_in(browser, "bo")
    page = pick(browser, b.project, layout="board")
    made = re.search(
        r'hx-post="/p/\d+/view/default" hx-vals=\'([^\']+)\'[^>]*title="([^"]+)"', page
    )
    assert made, "no default button"
    assert markup.unescape(made[1]) == '{"sort": "manual", "group": "none", "layout": "board"}'
    assert "List, Board or Graph" in made[2]
    assert "Reset to the project" in page
    got = post_view(browser, b.project, "/default", sort="manual", group="none", layout="board")
    assert got.status_code == 200, got.text
    assert is_board(main_part(got.text)) and "Reset to the project" not in got.text
    assert views.effective(db.read, b.project, bo.id).own == frozenset()
    logged = [
        (r["field"], r["before"], r["after"])
        for r in activity.of_project(db.read, b.project)
        if r["field"] in ("sort", "group", "layout")
    ]
    assert logged == [("layout", '"list"', '"board"')]
    sign_in(browser, "cy")
    assert is_board(page_of(browser, b.project))
    page = pick(browser, b.project, layout="list", sort="title:asc", group="team")
    assert not is_board(page) and "Reset to the project" in page
    got = post_view(browser, b.project, "/reset")
    assert got.status_code == 200 and is_board(main_part(got.text))
    assert views.effective(db.read, b.project, cy.id).own == frozenset()


def test_only_an_editor_makes_the_board_the_projects_view(db, people, board, browser):
    sign_in(browser, "cy")
    before = list(db.read.iterdump())
    got = post_view(browser, board.project, "/default", layout="board")
    assert got.status_code == 403
    assert got.text == "Only this project's editors can change its default view."
    assert list(db.read.iterdump()) == before


def test_a_stored_layout_no_board_names_draws_the_list(db, people, board, browser):
    """A layout stored as something the page can't draw is ignored, never an error: Cy's own
    falls back to the project's, and a bad default to the list."""
    _, _, cy, _ = people
    with db.write() as conn:
        views.set_own(conn, board.project, cy.id, "layout", "grid")
        views.set_default(conn, board.project, "layout", "board", "list")
    sign_in(browser, "cy")
    assert is_board(page_of(browser, board.project))
    with db.write() as conn:
        views.set_default(conn, board.project, "layout", ["board"], "list")
    assert not is_board(page_of(browser, board.project))


# Columns and cards -------------------------------------------------------------------------


def on_board(db, browser, project: int, who: str) -> None:
    sign_in(browser, who)
    pick(browser, project, layout="board")


def test_a_sectioned_board_draws_a_column_per_section(db, people, board, browser):
    """The tasks in no section first, then Program, Venue and the empty Later, each named and
    counted; the control names the columns. Sections run in their order, not their ids'."""
    b = board
    with db.write() as conn:
        conn.execute(
            "UPDATE section SET position = -1 WHERE id = ?", (b.where["Later"],)
        )  # Later first now, though made last
    on_board(db, browser, b.project, "bo")
    page = page_of(browser, b.project)
    cols = columns_of(page)
    assert [c.id for c in cols] == [
        "board-s-none",
        f"board-s-{b.where['Later']}",
        f"board-s-{b.where['Program']}",
        f"board-s-{b.where['Venue']}",
    ]
    assert [c.name for c in cols] == ["No section", "Later", "Program", "Venue"]
    assert [c.count for c in cols] == [len(c.cards) for c in cols] == [1, 0, 4, 2]
    assert all(f'id="{c.id}-cards"' in page for c in cols)
    assert re.search(r'class="view-sort__group">\s*· Columns: Sections\s*<', page)
    assert drawn(page) == oracle(db, b.project)


def test_the_no_section_column_shows_while_it_holds_a_card(db, people, board, browser):
    """With every task in a section there's no "No section" column; a project with no sections
    has one, empty or not; an empty project says so, pointing to List."""
    b = board
    with db.write() as conn:
        tasks.move_to_end(
            conn, b.ids["Loose end"], project_id=b.project, section_id=b.where["Later"]
        )
    on_board(db, browser, b.project, "bo")
    assert [c.name for c in columns_of(page_of(browser, b.project))] == [
        "Program",
        "Venue",
        "Later",
    ]
    ada, *_ = people
    bare = make_project(db, ada, "Bare")
    on_board(db, browser, bare, "ada")
    page = page_of(browser, bare)
    assert columns_of(page) == [] and "Tasks added in List show here" in page
    make_task(db, ada, bare, "Only one")
    assert [(c.name, c.count) for c in columns_of(page_of(browser, bare))] == [("No section", 1)]


@pytest.mark.parametrize(
    "sort, completed",
    [("manual", False), ("title:asc", False), ("due:desc", True), ("manual", True)],
)
def test_the_cards_are_the_lists_tasks_in_its_order(db, people, board, browser, sort, completed):
    """Under each sort, with "Show completed" on and off, the board's columns and cards are
    the oracle's, and flattened they are the list's top-level rows on the same URL: each task
    once, no subtask (one is open in Bo's list), a completed one only while shown."""
    b = board
    _, bo, _, _ = people
    with db.write() as conn:
        tasks.set_done(conn, b.ids["Sign the lease"], True)
        sub = tasks.create(
            conn, title="A subtask", created_by=bo.id, parent_id=b.ids["Write the call"]
        )
        views.set_own(conn, b.project, bo.id, "expanded", [b.ids["Write the call"]])
        conn.execute("UPDATE section SET position = -1 WHERE id = ?", (b.where["Venue"],))
        views.set_own(conn, b.project, bo.id, "sort", sort)
    query = "?completed=1" if completed else ""
    sign_in(browser, "bo")
    listed = page_of(browser, b.project, query)
    assert f'id="task-{sub}"' in listed, "the list didn't open the subtask"
    pick(browser, b.project, layout="board")
    page = page_of(browser, b.project, query)
    want = oracle(db, b.project, sort=sort, completed=completed)
    assert drawn(page) == want
    cards = [card for _, cards in drawn(page) for card in cards]
    rows = [int(t) for t in re.findall(r'class="task-row[^"]*"\s+id="task-(\d+)"', listed)]
    assert cards == [r for r in rows if r != sub]
    assert len(set(cards)) == len(cards) and f'id="task-{sub}"' not in page
    assert (b.ids["Sign the lease"] in cards) is completed


def test_a_card_opens_its_task_and_shows_what_its_row_shows(db, people, board, browser):
    """Each card opens its task in the pane, by a click on it or by its title's link; carries
    its tick, its assignee's avatar and due date as the row draws them, and each field that
    holds a value, labelled and only shown, for an editor too."""
    b = board
    on_board(db, browser, b.project, "bo")
    page = page_of(browser, b.project)
    start = rf'<div class="task-card[^"]*"\s+id="task-{b.ids["Write the call"]}"'
    card = re.search(start + r'.*?(?=<div class="task-card[ "]|</section>)', page, flags=re.S)[0]
    url = f"/t/{b.ids['Write the call']}"
    assert f'hx-get="{url}" hx-target="#pane"' in card and f'hx-push-url="{url}"' in card
    assert f'<a class="task-card__title" href="{url}" hx-get="{url}">Write the call</a>' in card
    assert f'hx-post="{url}/complete"' in card and 'hx-target="closest .task-card"' in card
    assert 'class="avatar' in card and "task-row__due" in card
    labels = re.findall(r'<span class="task-card__label">([^<]+)</span>', card)
    assert labels == ["Stage", "Lead", "Squad"]  # Tags, Notes and When hold nothing
    assert "fval--still" in card and "<input" not in card and "popovertarget" not in card
    assert 'name="title"' not in page and "data-quick-add" not in page
    assert browser.get(url, headers=HTMX).status_code == 200


def piece(page: str, task: int) -> str:
    """One task's row or card, up to the next one's."""
    start = page.index(f'id="task-{task}"')
    after = re.search(r'id="task-\d+"', page[start + 1 :])
    return page[start : start + 1 + after.start()] if after else page[start:]


def test_a_completed_task_shows_no_hourglass(db, people, board, browser):
    """While an open task blocks it, a task's row and its card show the hourglass; once it is
    completed (shown with "Show completed"), neither does, though the blocker is still open."""
    b = board
    blocked, blocker = b.ids["Sign the lease"], b.ids["Find chairs"]
    with db.write() as conn:
        dependencies.add(conn, activity.Actor(b.who["bo"]), blocked, blocker)
    sign_in(browser, "bo")
    for done in (False, True):
        with db.write() as conn:
            tasks.set_done(conn, blocked, done)
        for layout in ("list", "board"):
            pick(browser, b.project, layout=layout)
            shown = piece(page_of(browser, b.project, "?completed=1"), blocked)
            assert ("task-row__blocked" in shown) is not done, (layout, done)
    assert tasks.get(db.read, blocker)["completed_at"] is None


def test_a_viewer_reads_the_board_with_nothing_to_change(db, people, board, browser):
    """Di, who only sees the project, gets every column, count and card the editor gets, with
    no control but the switch and her own view's menu: no tick to press, no input."""
    b = board
    on_board(db, browser, b.project, "bo")
    editor = drawn(page_of(browser, b.project))
    on_board(db, browser, b.project, "di")
    page = page_of(browser, b.project)
    assert drawn(page) == editor
    assert edit_controls(page) == []
    assert "tick--still" in page and 'role="checkbox"' not in page


def test_the_board_draws_from_the_same_rows_as_the_list(db, people, board, browser):
    """A project whose sections were reordered draws its list unchanged by the board's work:
    each section's rows in their dragged order, the loose tasks above."""
    b = board
    with db.write() as conn:
        conn.execute("UPDATE section SET position = -1 WHERE id = ?", (b.where["Venue"],))
    sign_in(browser, "bo")
    page = page_of(browser, b.project)
    rows = [int(t) for t in re.findall(r'class="task-row[^"]*"\s+id="task-(\d+)"', page)]
    assert rows == [card for _, cards in oracle(db, b.project) for card in cards]
    assert sections.of_project(db.read, b.project)[0]["id"] == b.where["Venue"]


# Dragging a card ---------------------------------------------------------------------------


@dataclass
class Drop:
    """A list's drop target as drawn: whether it drags, the path a drop posts to (after the
    task's own `/t/{id}`), what it sends, and whether a drop keeps where it was let go."""

    sortable: bool
    path: str | None
    values: dict[str, str] | None
    reorders: bool


def drops(page: str, kind: str = "board__cards") -> dict[str, Drop]:
    """Each drop list on the page by id: the board's columns, or the list's `rows`."""
    out = {}
    for tag in re.findall(rf'<div class="{kind}"[^>]*>', page):
        named = {
            m[1]: markup.unescape(m[2] or m[3] or "")
            for m in re.finditer(r'([\w-]+)(?:="([^"]*)"|=\'([^\']*)\')?', tag[4:])
        }
        out[named["id"]] = Drop(
            sortable="data-sortable-tasks" in named,
            path=named.get("data-drop-path"),
            values=json.loads(named.get("data-drop-values", "null")),
            reorders="data-no-reorder" not in named,
        )
    return out


def drop(browser, project: int, task: int, target: Drop, above: int | None, below: int | None):
    """What a drop sends, as cairn.js builds it from the list it lands in: the list's values,
    and the neighbours only where it keeps where the card was let go."""
    data = dict(target.values)
    if target.reorders:
        data |= {"above": str(above or ""), "below": str(below or "")}
    return browser.post(
        f"/t/{task}{target.path}", data, htmx=True, headers=on_list(f"/p/{project}")
    )


def test_an_editor_drags_a_card_within_and_across_columns(db, people, board, browser):
    """Under the manual order: a card dragged to the top of its column, then one into the
    middle of the next, lands where it was let go, on the board, after a reload, and in the
    list; each through the list's own move, each logged as a move."""
    b = board
    on_board(db, browser, b.project, "bo")
    page = page_of(browser, b.project)
    targets = drops(page)
    program, venue = (f"board-s-{b.where[n]}-cards" for n in ("Program", "Venue"))
    assert targets[program] == Drop(
        True, "/move", {"project": str(b.project), "section": str(b.where["Program"])}, True
    )
    assert targets["board-s-none-cards"].values["section"] == ""
    before = dict(drawn(page))
    *_, last = before[program.removesuffix("-cards")]
    first = before[program.removesuffix("-cards")][0]
    got = drop(browser, b.project, last, targets[program], None, first)
    assert got.status_code == 200, got.text
    after = dict(drawn(main_part(got.text)))
    assert after[program.removesuffix("-cards")][0] == last
    assert drawn(main_part(got.text)) == oracle(db, b.project)
    upper, lower = before[venue.removesuffix("-cards")]
    got = drop(browser, b.project, first, targets[venue], upper, lower)
    assert got.status_code == 200, got.text
    assert dict(drawn(main_part(got.text)))[venue.removesuffix("-cards")] == [upper, first, lower]
    assert drawn(page_of(browser, b.project)) == oracle(db, b.project)
    moves = [
        (r["target_id"], json.loads(r["after"])["section"])
        for r in activity.of_project(db.read, b.project)
        if r["field"] == "position"
    ]
    assert moves == [(first, b.where["Venue"]), (last, b.where["Program"])]
    listed = pick(browser, b.project, layout="list")
    rows = [int(t) for t in re.findall(r'class="task-row[^"]*"\s+id="task-(\d+)"', listed)]
    assert rows == [card for _, cards in oracle(db, b.project) for card in cards]


def test_a_sorted_board_drops_a_card_last_in_its_new_column(db, people, board, browser):
    """While sorted, a column keeps no order of its own: a drop sends no neighbours, and the
    card lands last in the column's dragged order, so the list's manual order has it last
    too; the board shows it where the sort puts it."""
    b = board
    sign_in(browser, "bo")
    pick(browser, b.project, layout="board", sort="title:asc")
    page = page_of(browser, b.project)
    targets = drops(page)
    venue = targets[f"board-s-{b.where['Venue']}-cards"]
    assert venue.sortable and not venue.reorders
    moved = b.ids["Book the keynote"]
    got = drop(browser, b.project, moved, venue, None, None)
    assert got.status_code == 200, got.text
    assert drawn(main_part(got.text)) == oracle(db, b.project, sort="title:asc")
    held = [
        r["task_id"]
        for r in db.read.execute(
            "SELECT task_id FROM task_home WHERE project_id = ? AND section_id = ?"
            " ORDER BY position",
            (b.project, b.where["Venue"]),
        )
    ]
    assert held[-1] == moved and len(held) == 3


def test_only_an_editor_drags_a_card(db, people, board, browser):
    """Bo's cards each carry a grip and every column drags; Di's carry none and no column
    drags, and a move she forces is refused, naming the rule, with nothing changed."""
    b = board
    on_board(db, browser, b.project, "bo")
    page = page_of(browser, b.project)
    cards = [card for _, cards in drawn(page) for card in cards]
    assert page.count('class="grip task-card__grip"') == len(cards)
    assert all(t.sortable for t in drops(page).values())
    on_board(db, browser, b.project, "di")
    page = page_of(browser, b.project)
    assert "task-card__grip" not in page
    targets = drops(page)
    assert not any(t.sortable for t in targets.values())
    before = list(db.read.iterdump())
    venue = targets[f"board-s-{b.where['Venue']}-cards"]
    got = drop(browser, b.project, b.ids["Book the keynote"], venue, None, None)
    assert got.status_code == 403
    assert got.text == "Only this project's editors can change the order of its tasks."
    assert list(db.read.iterdump()) == before


def test_the_list_draws_the_same_drop_targets(db, people, board, browser):
    """The list's rows post their drops the way the board's columns do: one path, the
    section in the values; sorted, they keep no order of their own, as a sorted board's
    columns."""
    b = board
    sign_in(browser, "bo")
    page = page_of(browser, b.project)
    targets = drops(page, "rows")
    assert targets["rows-loose"] == Drop(
        True, "/move", {"project": str(b.project), "section": ""}, True
    )
    assert targets[f"rows-{b.where['Venue']}"].values["section"] == str(b.where["Venue"])
    page = pick(browser, b.project, sort="title:asc")
    assert all(t.sortable and not t.reorders for t in drops(page, "rows").values())


# Columns by the view's grouping ------------------------------------------------------------


def held_by(db, task: int, field_id: int, kind: str) -> int | None:
    """The id of the value a task holds in a field (an option, a person, a team), or None."""
    value = fields.value(db.read, task, field_id)
    held = value and {"option": value.option, "person": value.person, "team": value.team}[kind]
    return held["id"] if held else None


def value_oracle(db, b, field_id: int, kind: str, sort: str = "manual") -> list[tuple]:
    """A board by a field's columns and cards from the database alone: the cards in the list's
    order (the sections' manual order, then one stable sort), by the value each holds; for a
    single select every live option in its order and an archived one only while held, else
    each value held, by name; "No value" last, always."""
    flat = [card for _, cards in oracle(db, b.project) for card in cards]
    if sort != "manual":  # one stable sort of the whole list, from the manual order
        marks = ",".join("?" * len(flat))
        found = db.read.execute(
            f"SELECT id, title, due_date, due_time FROM task WHERE id IN ({marks})", flat
        )
        row = {r["id"]: r for r in found}
        key, desc = sort_key(sort), sort.endswith(":desc")
        valued = sorted((c for c in flat if key(row[c]) is not None), key=lambda c: key(row[c]))
        flat = (valued[::-1] if desc else valued) + [c for c in flat if key(row[c]) is None]
    held = {card: held_by(db, card, field_id, kind) for card in flat}
    if kind == "option":
        known = [
            o["id"]
            for o in fields.options(db.read, field_id, archived=True)
            if not o["archived_at"] or o["id"] in held.values()
        ]
    else:
        table, name = ("user", "display_name") if kind == "person" else ("team", "name")
        named = {r["id"]: r[name] for r in db.read.execute(f"SELECT id, {name} FROM {table}")}
        known = sorted({v for v in held.values() if v}, key=lambda v: (named[v].casefold(), v))
    return [
        (f"board-field-{field_id}-{value or 'none'}", [c for c in flat if held[c] == value])
        for value in [*known, None]
    ]


@pytest.mark.parametrize("sort", ["manual", "title:asc"])
def test_a_board_by_a_select_has_a_column_per_option(db, people, board, browser, sort):
    """By Stage: Draft, Review, the archived Retired while a card holds it, the empty Done,
    then "No value", each counted, each card in the list's order; the cards leave Stage out.
    Retired goes once nothing holds it; Done stays, empty, and so does "No value". Venue is
    moved above Program, so the order within a column is the sections' order, not their
    ids'."""
    b = board
    with db.write() as conn:
        conn.execute("UPDATE section SET position = -1 WHERE id = ?", (b.where["Venue"],))
    sign_in(browser, "bo")
    page = pick(browser, b.project, layout="board", group=f"field:{b.stage}", sort=sort)
    o = b.options
    want = value_oracle(db, b, b.stage, "option", sort)
    assert [col for col, _ in want] == [
        f"board-field-{b.stage}-{o[n]}" for n in ("Draft", "Review", "Retired", "Done")
    ] + [f"board-field-{b.stage}-none"]
    assert drawn(page) == want
    cols = columns_of(page)
    assert [c.name for c in cols] == ["Draft", "Review", "Retired", "Done", "No value"]
    assert [c.count for c in cols] == [len(c.cards) for c in cols]
    labels = set(re.findall(r'<span class="task-card__label">([^<]+)</span>', page))
    assert "Stage" not in labels and "Lead" in labels
    with db.write() as conn:
        fields.set_value(conn, b.ids["Old idea"], fields.get(conn, b.stage), str(o["Draft"]))
    page = page_of(browser, b.project)
    assert [c.name for c in columns_of(page)] == ["Draft", "Review", "Done", "No value"]
    assert drawn(page) == value_oracle(db, b, b.stage, "option", sort)
    with db.write() as conn:
        for title in ("Print the schedule", "Find chairs"):
            fields.set_value(conn, b.ids[title], fields.get(conn, b.stage), str(o["Done"]))
    cols = columns_of(page_of(browser, b.project))
    assert [(c.name, c.count) for c in cols][-1] == ("No value", 0)


@pytest.mark.parametrize("field, kind, held", [("lead", "person", 3), ("squad", "team", 2)])
def test_a_board_by_a_person_or_team_field_shows_the_values_held(
    db, people, board, browser, field, kind, held
):
    """By a person or a team field the columns are the values cards hold, by name, then
    "No value": nobody and no team is a column for nothing; Eve, disabled, while she holds
    one."""
    b = board
    field_id = getattr(b, field)
    sign_in(browser, "bo")
    page = pick(browser, b.project, layout="board", group=f"field:{field_id}")
    assert drawn(page) == value_oracle(db, b, field_id, kind)
    assert len(columns_of(page)) == held + 1


DROPS = [
    ("stage", "option", "Done"),
    ("stage", "option", None),
    ("lead", "person", "cy"),
    ("lead", "person", None),
    ("squad", "team", "Crew"),
    ("squad", "team", None),
]


@pytest.mark.parametrize("field, kind, to", DROPS)
def test_a_drop_into_a_column_sets_its_value_as_the_pane_does(
    db, people, board, browser, field, kind, to
):
    """A card dropped into another value's column posts the column's value to the route the
    pane's edit posts to: the task holds it, the activity row is the one the pane's edit
    writes on a twin, and the card keeps its section and place."""
    b = board
    field_id = getattr(b, field)
    value = {"option": b.options, "person": b.who, "team": b.squads}[kind].get(to) if to else None
    card = b.ids["Book the keynote" if not to and field != "lead" else "Write the call"]
    with db.write() as conn:
        twin = tasks.create(conn, title="Twin", created_by=b.who["bo"], project_id=b.project)
        start = fields.value(conn, card, field_id)
        if start is not None:
            fld = fields.get(conn, field_id)
            fields.set_value(conn, twin, fld, str(held_by(db, card, field_id, kind)))
    home = dict(tasks.home(db.read, card, b.project))
    sign_in(browser, "bo")
    page = pick(browser, b.project, layout="board", group=f"field:{field_id}")
    target = f"board-field-{field_id}-{value or 'none'}-cards"
    if kind != "option" and target not in drops(page):
        target = None  # a value nobody holds has no column: the pane alone sets it
    if target:
        column = drops(page)[target]
        assert column == Drop(True, f"/fields/{field_id}", {"value": str(value or "")}, False)
        got = drop(browser, b.project, card, column, None, None)
    else:
        got = browser.post(
            f"/t/{card}/fields/{field_id}",
            {"value": str(value)},
            htmx=True,
            headers=on_list(f"/p/{b.project}"),
        )
    assert got.status_code == 200, got.text
    assert held_by(db, card, field_id, kind) == value
    assert dict(tasks.home(db.read, card, b.project)) == home
    assert drawn(main_part(got.text)) == value_oracle(db, b, field_id, kind)
    pane = browser.post(
        f"/t/{twin}/fields/{field_id}",
        {"value": str(value or "")},
        htmx=True,
        headers=on_list(f"/p/{b.project}"),
    )
    assert pane.status_code == 200, pane.text

    def logged(task: int) -> list[tuple]:
        return [
            (r["field"], r["before"], r["after"])
            for r in db.read.execute(
                "SELECT * FROM activity WHERE target_kind = 'task' AND target_id = ?"
                " AND field = ? ORDER BY id",
                (task, f"field:{field_id}"),
            )
        ]

    assert logged(card) == logged(twin) and len(logged(card)) == 1


def test_who_drags_on_a_board_by_a_field(db, people, board, browser):
    """By Stage, Bo (an editor) has a grip on every card; Cy, who holds only the call, on it
    alone, and every column takes her drop but the archived Retired; Di has none and nothing
    drags. A drop Di forces is refused, naming the rule, and changes nothing."""
    b = board
    on_board(db, browser, b.project, "bo")
    page = pick(browser, b.project, group=f"field:{b.stage}")
    cards = [card for _, cards in drawn(page) for card in cards]
    assert page.count('class="grip task-card__grip"') == len(cards)
    sign_in(browser, "cy")
    page = pick(browser, b.project, layout="board", group=f"field:{b.stage}")
    grips = re.findall(
        r'id="task-(\d+)"[^>]*>\s*<div class="task-card__head">\s*<span class="grip', page
    )
    assert [int(g) for g in grips] == [b.ids["Write the call"]]
    targets = drops(page)
    retired = f"board-field-{b.stage}-{b.options['Retired']}-cards"
    assert all(t.sortable for t in targets.values())
    assert targets[retired].path is None
    assert all(t.path == f"/fields/{b.stage}" for c, t in targets.items() if c != retired)
    sign_in(browser, "di")
    page = pick(browser, b.project, layout="board", group=f"field:{b.stage}")
    assert "task-card__grip" not in page and "data-sortable" not in page
    before = list(db.read.iterdump())
    got = browser.post(
        f"/t/{b.ids['Book the keynote']}/fields/{b.stage}",
        {"value": str(b.options["Done"])},
        htmx=True,
        headers=on_list(f"/p/{b.project}"),
    )
    assert got.status_code == 403
    assert got.text.startswith("Only the assignee, the owning team and the project's editors")
    assert list(db.read.iterdump()) == before


@pytest.mark.parametrize("by", ["assignee", "team"])
def test_a_board_by_assignee_or_team_only_shows(db, people, board, browser, by):
    """By assignee or owning team, even for an editor: the columns are the values held, then
    "No value", and no card drags or drops."""
    b = board
    sign_in(browser, "bo")
    page = pick(browser, b.project, layout="board", group=by)
    cols = columns_of(page)
    assert cols and cols[-1].name == "No value"
    assert [c.id for c in cols][-1] == f"board-{by}-none"
    assert "task-card__grip" not in page and "data-sortable" not in page
    assert "data-drop-path" not in page
    assert sum(c.count for c in cols) == len(oracle(db, b.project)[0][1]) + 6


def test_a_grouping_the_board_cant_use_falls_back_to_sections(db, people, board, browser):
    """A board by Stage, once Stage is no longer one of the project's columns, draws its
    sections again, as the list stops grouping."""
    b = board
    sign_in(browser, "bo")
    pick(browser, b.project, layout="board", group=f"field:{b.stage}")
    with db.write() as conn:
        fields.remove_column(conn, b.project, b.stage)
    assert drawn(page_of(browser, b.project)) == oracle(db, b.project)


# What it costs ------------------------------------------------------------------------------


@pytest.mark.parametrize("viewer", ["bo", "di"])
def test_the_board_asks_no_more_than_the_list(
    client, db, people, board, browser, monkeypatch, viewer
):
    """For one person and one view, the board's page asks the rule no more than the list's,
    and spends fewer statements while the list has a subtask open: the board opens none, so
    it walks none. Every answer it reads was settled before it rendered."""
    b = board
    sign_in(browser, viewer)
    with db.write() as conn:
        who = db.read.execute("SELECT id FROM user WHERE username = ?", (viewer,)).fetchone()[0]
        tasks.create(conn, title="A subtask", created_by=who, parent_id=b.ids["Write the call"])
        views.set_own(conn, b.project, who, "expanded", [b.ids["Write the call"]])

    def measure(layout: str) -> tuple[int, int]:
        pick(browser, b.project, layout=layout)
        page_of(browser, b.project)  # once unmeasured: every reader opened
        with unsettled_asks(client) as missed, statements(db, monkeypatch) as seen:
            got = browser.get(f"/p/{b.project}", headers=HTMX)
        assert got.status_code == 200 and not missed, missed
        return sum(s.rights for s in seen), len(seen)

    listed, boarded = measure("list"), measure("board")
    assert listed[0] >= 1, "the rule was never asked"
    assert boarded[0] <= listed[0] and boarded[1] < listed[1], (boarded, listed)
