"""Sorting a project's list on its page: the header's control, the column names, no drag while
sorted, each person's own view kept on the server, and the project's default view.

The workshop's manual order (the order people dragged) differs from its order by due date both
ways, so a list that ignores the sort, or sorts the wrong way, fails. Bo edits the project by
name; Cy and Di only see it; Ada owns it and is an admin.
"""

# The made-up people of tests/test_editing.py are its fixtures, used here by name.
# ruff: noqa: F811

from __future__ import annotations

import re
from types import SimpleNamespace

import pytest

from cairn.db import fields, sections, tasks, views
from tests.test_editing import api_for, db, people  # noqa: F401
from tests.test_projects import HTMX, make_editor, make_project, make_task, on_list, sign_in

# The page's order of every task, by title, and the due dates that make each sort differ.
MANUAL = [
    "Loose end",
    "Write the call",
    "Book the keynote",
    "Print the schedule",
    "Sign the lease",
    "Find chairs",
]
DUE = {
    "Loose end": "2026-12-01",
    "Write the call": "2026-12-11",
    "Print the schedule": "2026-12-04",
    "Sign the lease": "2026-12-20",
    "Find chairs": "2026-12-02",
}
DUE_ASC = [
    "Loose end",
    "Print the schedule",
    "Write the call",
    "Book the keynote",
    "Find chairs",
    "Sign the lease",
]
DUE_DESC = [
    "Loose end",
    "Write the call",
    "Print the schedule",
    "Book the keynote",
    "Sign the lease",
    "Find chairs",
]
BUILT_IN = ["due", "title", "assignee", "team", "start", "created", "completed"]


@pytest.fixture
def shop(db, people):
    """Ada's public Workshop: a loose task, then Program and Venue, in the manual order MANUAL,
    with a text column Room; Bo is its editor by name. Also Di's private Retreat."""
    ada, bo, _cy, di = people
    workshop = make_project(db, ada, "Workshop")
    make_editor(db, workshop, bo)
    with db.write() as conn:
        program = sections.create(conn, workshop, "Program")
        venue = sections.create(conn, workshop, "Venue")
        room = fields.create(conn, name="Room", type="text", created_by=ada.id)
        fields.add_column(conn, workshop, room)
    where = {
        "Loose end": None,
        "Write the call": program,
        "Book the keynote": program,
        "Print the schedule": program,
        "Sign the lease": venue,
        "Find chairs": venue,
    }
    ids = {title: make_task(db, ada, workshop, title, where[title]) for title in MANUAL}
    with db.write() as conn:
        for title, due in DUE.items():
            tasks.update(conn, ids[title], {"due_date": due})
        child = tasks.create(
            conn, title="Ask the speakers", created_by=ada.id, parent_id=ids["Write the call"]
        )
    retreat = make_project(db, di, "Retreat", visibility="private")
    return SimpleNamespace(
        workshop=workshop,
        program=program,
        venue=venue,
        room=room,
        ids=ids,
        child=child,
        retreat=retreat,
    )


def listing(browser, project: int) -> str:
    """The list's page, as htmx asks for it, without a pane riding along."""
    answer = browser.get(f"/p/{project}", headers=HTMX)
    assert answer.status_code == 200, answer.text
    return answer.text.split('<aside class="pane" id="pane" aria-label="Task detail" hx-swap-oob')[
        0
    ]


def order(html: str, ids: dict[str, int]) -> list[str]:
    """The titles of the rows a page draws, top to bottom (by each row's id: a row's branch
    carries its task id too)."""
    names = {task: title for title, task in ids.items()}
    return [names[int(t)] for t in re.findall(r'id="task-(\d+)"', html) if int(t) in names]


def choose(browser, project: int, sort: str, route: str = "") -> str:
    """Post to one of the view routes from the list, as its buttons do; the redrawn list."""
    answer = browser.post(
        f"/p/{project}/view{route}", {"sort": sort}, htmx=True, headers=on_list(f"/p/{project}")
    )
    assert answer.status_code == 200, answer.text
    return answer.text


def header(html: str) -> str:
    return html.split('<header class="view__header')[1].split("</header>")[0]


def buttons(html: str) -> list[tuple[str, str | None, str]]:
    """Every button in a piece of page that posts: its URL, the sort it sends (None for one
    that sends none, such as a grouping), its words."""
    found = []
    for attrs, inner in re.findall(r"<button([^>]*)>(.*?)</button>", html, flags=re.S):
        url = re.search(r'hx-post="([^"]+)"', attrs)
        if url:
            sort = re.search(r"hx-vals='\{\"sort\": \"([^\"]+)\"", attrs)
            words = " ".join(re.sub(r"<[^>]+>", " ", inner).split())
            found.append((url[1], sort[1] if sort else None, words))
    return found


def head_buttons(html: str) -> list[tuple[str, str, bool, str]]:
    """The head's sort buttons: (the name, the sort it posts, whether it's sorted, its arrow)."""
    found = []
    for attrs, inner in re.findall(
        r'<button class="list__sort([^>]*)>(.*?)</button>', html, flags=re.S
    ):
        sort = re.search(r"hx-vals='\{\"sort\": \"([^\"]+)\"\}'", attrs)[1]
        arrow = re.search(r'class="list__arrow"[^>]*>([^<]+)<', inner)
        name = " ".join(re.sub(r'<span class="list__arrow".*?</span>|<[^>]+>', " ", inner).split())
        found.append((name, sort, attrs.startswith(" is-sorted"), arrow[1] if arrow else ""))
    return found


def grips(html: str) -> int:
    return html.count('class="grip task-row__grip"')


def homes(db) -> list[tuple]:
    return [
        tuple(r) for r in db.read.execute("SELECT * FROM task_home ORDER BY task_id, project_id")
    ]


def activity_rows(db) -> int:
    return db.read.execute("SELECT count(*) FROM activity").fetchone()[0]


# The manual order, as today ------------------------------------------------------------------


def test_the_manual_order_drags_as_today(db, people, shop, browser):
    """With no sort, an editor's list is the dragged order with grips and Sortables, and a drag
    still moves a task (a pin: this held before sorting existed)."""
    sign_in(browser, "bo")
    page = listing(browser, shop.workshop)
    assert order(page, shop.ids) == MANUAL
    assert grips(page) == len(MANUAL) and "data-sortable-tasks" in page
    assert "data-sorted" not in page
    call, keynote = shop.ids["Write the call"], shop.ids["Book the keynote"]
    moved = browser.post(
        f"/t/{shop.ids['Print the schedule']}/move",
        {
            "project": str(shop.workshop),
            "section": str(shop.program),
            "above": str(call),
            "below": str(keynote),
        },
    )
    assert moved.status_code == 204
    assert order(listing(browser, shop.workshop), shop.ids)[1:4] == [
        "Write the call",
        "Print the schedule",
        "Book the keynote",
    ]


# Dragging while sorted -----------------------------------------------------------------------


def rows_lists(html: str) -> list[str]:
    """The opening tag of each list of rows a page draws."""
    return re.findall(r'<div class="rows"[^>]*>', html)


def test_a_sorted_list_drags_rows_between_sections_but_not_within_one(db, people, shop, browser):
    """While sorted, an editor's rows have their grips and each list of rows a Sortable that
    keeps no order of its own, as a sorted board's column; section grips stay. A viewer gets
    neither. A drop that names only a section lands last in it, so clearing the sort shows the
    order from before with the moved task at the end of its new section."""
    sign_in(browser, "bo")
    stored = homes(db)
    page = choose(browser, shop.workshop, "due:asc")
    assert order(page, shop.ids) == DUE_ASC
    assert grips(page) == len(MANUAL) and "data-sorted" in page
    assert all(
        "data-sortable-tasks" in tag and "data-no-reorder" in tag for tag in rows_lists(page)
    )
    assert page.count('class="grip section__grip"') == 2 and "data-sortable-sections" in page
    assert homes(db) == stored
    moved = browser.post(
        f"/t/{shop.ids['Write the call']}/move",
        {"project": str(shop.workshop), "section": str(shop.venue)},
    )
    assert moved.status_code == 204
    page = listing(browser, shop.workshop)
    assert order(page, shop.ids) == [
        "Loose end",
        "Print the schedule",
        "Book the keynote",
        "Find chairs",
        "Write the call",
        "Sign the lease",
    ]
    page = choose(browser, shop.workshop, "manual")
    assert order(page, shop.ids) == [
        "Loose end",
        "Book the keynote",
        "Print the schedule",
        "Sign the lease",
        "Find chairs",
        "Write the call",
    ]
    assert grips(page) == len(MANUAL) and "data-no-reorder" not in page
    assert all("data-sortable-tasks" in tag for tag in rows_lists(page))
    with db.write() as conn:
        views.set_own(conn, shop.workshop, people[2].id, "sort", "due:asc")
    sign_in(browser, "cy")
    page = listing(browser, shop.workshop)
    assert "data-sorted" in page and grips(page) == 0
    assert "data-sortable-tasks" not in page and "data-no-reorder" not in page


def test_a_stale_sort_redraws_the_list_with_its_grips(db, people, shop, browser):
    """A stored sort on a column the project no longer shows is no sort: the list and its
    redraw after a tick agree, and both have grips."""
    _, bo, _, _ = people
    with db.write() as conn:
        views.set_own(conn, shop.workshop, bo.id, "sort", f"field:{shop.room}:asc")
        fields.remove_column(conn, shop.workshop, shop.room)
    sign_in(browser, "bo")
    page = listing(browser, shop.workshop)
    assert order(page, shop.ids) == MANUAL and grips(page) == len(MANUAL)
    answer = browser.post(
        f"/t/{shop.ids['Write the call']}/complete",
        {"done": "1"},
        htmx=True,
        headers=on_list(f"/p/{shop.workshop}"),
    )
    assert answer.headers["hx-retarget"] == "#main"
    assert grips(answer.text) == grips(listing(browser, shop.workshop)) == len(MANUAL) - 1


# Ties and empty values, on the page ----------------------------------------------------------


def test_the_page_keeps_ties_and_empty_values_in_the_manual_order(db, people, shop, browser):
    """Under a sort, the page draws tasks with equal values, and then those with no value, in
    their dragged order, both ways, in the loose block and in a section alike. The loose block
    is dragged in creation (id) order and the section against it, so ties broken by id, or by
    id reversed, fail one of the two; an early task dragged into the middle shows the sort ran."""
    ada = people[0]
    fair = make_project(db, ada, "Fair")
    with db.write() as conn:
        stalls = sections.create(conn, fair, "Stalls")
    ids: dict[str, int] = {}
    for block, section in (("loose", None), ("stall", stalls)):
        for name in ("early", "tie 1", "tie 2", "none 1", "none 2"):
            ids[f"{block} {name}"] = make_task(db, ada, fair, f"{block} {name}", section)
    with db.write() as conn:
        for title, task in ids.items():
            if "none" not in title:
                tasks.update(
                    conn, task, {"due_date": "2026-12-01" if "early" in title else "2026-12-10"}
                )
    loose = ["loose tie 1", "loose none 1", "loose early", "loose tie 2", "loose none 2"]
    stall = ["stall none 2", "stall tie 2", "stall early", "stall none 1", "stall tie 1"]
    with db.write() as conn:
        for titles, section in ((loose, None), (stall, stalls)):
            for title in titles:
                tasks.move_to_end(conn, ids[title], project_id=fair, section_id=section)
    sign_in(browser, "cy")
    assert order(listing(browser, fair), ids) == loose + stall
    assert order(choose(browser, fair, "due:asc"), ids) == [
        *("loose early", "loose tie 1", "loose tie 2", "loose none 1", "loose none 2"),
        *("stall early", "stall tie 2", "stall tie 1", "stall none 2", "stall none 1"),
    ]
    assert order(choose(browser, fair, "due:desc"), ids) == [
        *("loose tie 1", "loose tie 2", "loose early", "loose none 1", "loose none 2"),
        *("stall tie 2", "stall tie 1", "stall early", "stall none 2", "stall none 1"),
    ]
    assert order(choose(browser, fair, "manual"), ids) == loose + stall


# The column names ----------------------------------------------------------------------------


@pytest.mark.parametrize("viewer", ["bo", "cy"])
def test_each_column_name_sorts_by_its_column(db, people, shop, browser, viewer):
    """Every column's name is a sort button for an editor and for a view-only person; the
    sorted column alone has an arrow, and clicking it again reverses it."""
    sign_in(browser, viewer)
    page = listing(browser, shop.workshop)
    room = f"field:{shop.room}"
    assert head_buttons(page) == [
        ("Task name", "title:asc", False, ""),
        ("Due date", "due:asc", False, ""),
        ("Assignee", "assignee:asc", False, ""),
        ("Room", f"{room}:asc", False, ""),
    ]
    page = choose(browser, shop.workshop, "due:asc")
    assert head_buttons(page) == [
        ("Task name", "title:asc", False, ""),
        ("Due date", "due:desc", True, "↑"),
        ("Assignee", "assignee:asc", False, ""),
        ("Room", f"{room}:asc", False, ""),
    ]
    page = choose(browser, shop.workshop, "due:desc")
    assert order(page, shop.ids) == DUE_DESC
    assert [b[1:] for b in head_buttons(page)][1] == ("due:asc", True, "↓")
    page = choose(browser, shop.workshop, f"{room}:asc")
    assert [(b[0], b[3]) for b in head_buttons(page) if b[3]] == [("Room", "↑")]
    page = choose(browser, shop.workshop, "team:asc")  # sorted, by a key with no column
    assert [b for b in head_buttons(page) if b[2] or b[3]] == []
    assert "data-sorted" in page


def test_a_column_sorted_by_the_projects_view_reverses_too(db, people, shop, browser):
    with db.write() as conn:
        views.set_default(conn, shop.workshop, "sort", "due:asc", "manual")
    sign_in(browser, "cy")
    page = listing(browser, shop.workshop)
    assert order(page, shop.ids) == DUE_ASC
    assert [b for b in head_buttons(page) if b[2]] == [("Due date", "due:desc", True, "↑")]


def test_an_editor_still_opens_a_fields_column_menu(db, people, shop, browser):
    sign_in(browser, "bo")
    page = choose(browser, shop.workshop, f"field:{shop.room}:asc")
    assert f'popovertarget="col-{shop.room}"' in page and f'id="col-{shop.room}"' in page
    assert '<span class="list__col-name">Room</span>' in page
    assert 'class="list__col-btn"' in page
    sign_in(browser, "cy")
    page = listing(browser, shop.workshop)
    assert 'class="list__col-btn"' not in page
    assert '<span class="list__col-name">Room</span>' in page


def menus(html: str) -> dict[str, list[tuple[str, bool, str]]]:
    """Each column menu in the head, by its id: its items as (words, ticked, what it posts)."""
    found = {}
    for menu, inner in re.findall(
        r'<div class="pop pop--menu" popover id="(col-[^"]+)"[^>]*>(.*?)</div>\s*</div>',
        html,
        flags=re.S,
    ):
        items = []
        for ticked, attrs, words in re.findall(
            r'<button class="picker__item([^"]*)"([^>]*)>(.*?)</button>', inner, flags=re.S
        ):
            posts = re.search(r"hx-vals='\{\"sort\": \"([^\"]+)\"\}'", attrs)
            text = " ".join(re.sub(r"<[^>]+>", " ", words).split())
            items.append((text, "is-on" in ticked.split(), posts[1] if posts else ""))
        found[menu] = items
    return found


def openers(html: str) -> list[tuple[str, str]]:
    """The head's names drawn by touch: (what a screen reader hears, the menu it opens)."""
    return [
        (label, menu)
        for menu, label in re.findall(
            r'<button class="list__name[^"]*" type="button" popovertarget="([^"]+)"'
            r' aria-label="([^"]+)"',
            html,
        )
    ]


@pytest.mark.parametrize("viewer", ["bo", "cy"])
def test_each_column_name_opens_its_menu_by_touch(db, people, shop, browser, viewer):
    """Every column's name also opens the column's menu (by touch it is drawn in place of the
    sort button and an editor's chevron): its two sorts, the active one ticked, "Clear sort"
    while it is the sort, and below them an editor's field actions; a view-only person and
    the built-in columns get the sorts alone. With a mouse an editor's chevron opens the same
    menu."""
    sign_in(browser, viewer)
    room = f"field:{shop.room}"
    page = choose(browser, shop.workshop, "due:desc")
    assert openers(page) == [
        ("Task name column menu", "col-title"),
        ("Due date column menu", "col-due"),
        ("Assignee column menu", "col-assignee"),
        ("Room column menu", f"col-{shop.room}"),
    ]
    got = menus(page)
    assert list(got) == ["col-title", "col-due", "col-assignee", f"col-{shop.room}"]

    def sorts(key: str, on: str = "") -> list[tuple[str, bool, str]]:
        return [
            ("Sort ascending", on == "asc", f"{key}:asc"),
            ("Sort descending", on == "desc", f"{key}:desc"),
            *([("Clear sort", False, "manual")] if on else []),
        ]

    assert got["col-title"] == sorts("title")
    assert got["col-due"] == sorts("due", "desc")
    assert got["col-assignee"] == sorts("assignee")
    assert got[f"col-{shop.room}"][:2] == sorts(room)
    actions = [words for words, _, _ in got[f"col-{shop.room}"][2:]]
    if viewer == "bo":
        assert actions and actions[-1] == "Remove from project", actions
        assert f'id="col-{shop.room}" aria-label="Room column">' in page
    else:
        assert actions == []
    page = choose(browser, shop.workshop, f"{room}:asc")
    assert menus(page)[f"col-{shop.room}"][:3] == sorts(room, "asc")
    assert menus(page)["col-due"] == sorts("due")
    assert 'class="list__name is-sorted"' in page


# The control ---------------------------------------------------------------------------------


CHOICES = [
    "Due date",
    "Task name",
    "Assignee",
    "Owning team",
    "Start date",
    "Created",
    "Completed",
    "Room",
]


def key_rows(html: str) -> list[tuple[str, list[tuple[str, str | None, str]], list[str]]]:
    """The chooser's sorts as the manual order offers them: each row's name, its buttons that
    post, and their accessible names."""
    return [
        (name, buttons(inner), re.findall(r'aria-label="([^"]+)"', inner))
        for name, inner in re.findall(
            r'<div class="picker__row" role="group" aria-label="([^"]+)">(.*?)</div>',
            html,
            flags=re.S,
        )
    ]


@pytest.mark.parametrize("viewer", ["bo", "cy"])
def test_the_control_names_the_order_and_offers_every_sort(db, people, shop, browser, viewer):
    """Every viewer sees the control beside the pills: "Manual order", or the sort and its
    direction. From the manual order its menu offers every key both ways, an ascending and a
    descending button on each key's row, so one pick sorts either way; while sorted it lists
    every key, posting it ascending, then the directions and "Clear sort"."""
    sign_in(browser, viewer)
    top = header(listing(browser, shop.workshop))
    assert "Manual order" in top and f'popovertarget="view-{shop.workshop}"' in top
    view = f"/p/{shop.workshop}/view"
    keys = [*BUILT_IN, f"field:{shop.room}"]
    rows = key_rows(top)
    assert [name for name, _, _ in rows] == CHOICES
    for (name, posts, labels), key in zip(rows, keys, strict=True):
        assert posts == [(view, f"{key}:asc", "↑"), (view, f"{key}:desc", "↓")], name
        assert labels == [f"{name}, ascending", f"{name}, descending"]
    picks = [(sort, words) for url, sort, words in buttons(top) if url == view and sort]
    assert picks == [(post[1], post[2]) for _, posts, _ in rows for post in posts]
    assert "Clear sort" not in top and "Ascending" not in top and "Descending" not in top
    page = choose(browser, shop.workshop, rows[0][1][1][1])  # due date, descending, from manual
    assert order(page, shop.ids) == DUE_DESC

    top = header(page)
    assert re.search(r'view-sort__label">Due date</span><span class="view-sort__arrow">↓', top)
    assert "descending" in top and key_rows(top) == []
    picks = [(sort, words) for url, sort, words in buttons(top) if url == view and sort]
    assert picks[: len(keys)] == [(f"{k}:asc", name) for k, name in zip(keys, CHOICES, strict=True)]
    extra = picks[len(keys) :]
    assert extra == [("due:asc", "Ascending"), ("due:desc", "Descending"), ("manual", "Clear sort")]
    top = header(choose(browser, shop.workshop, "title:asc"))
    assert re.search(r'view-sort__label">Task name</span><span class="view-sort__arrow">↑', top)


# Your own view, kept on the server -----------------------------------------------------------


def test_a_view_only_person_sorts_their_own_list(db, people, shop, browser):
    """Cy, who edits nothing, sorts; a new sign-in (another browser) still sees it; Bo's list is
    unchanged; no activity row is written, and nothing about the project changed."""
    rows = activity_rows(db)
    stored = homes(db)
    sign_in(browser, "cy")
    assert order(choose(browser, shop.workshop, "due:asc"), shop.ids) == DUE_ASC
    sign_in(browser, "cy")
    assert order(listing(browser, shop.workshop), shop.ids) == DUE_ASC
    sign_in(browser, "bo")
    assert order(listing(browser, shop.workshop), shop.ids) == MANUAL
    assert activity_rows(db) == rows and homes(db) == stored
    assert db.read.execute("SELECT count(*) FROM view_default").fetchone()[0] == 0


def test_a_sort_that_isnt_the_lists_is_refused(db, people, shop, browser):
    sign_in(browser, "cy")
    answer = browser.post(
        f"/p/{shop.workshop}/view",
        {"sort": "sideways"},
        htmx=True,
        headers=on_list(f"/p/{shop.workshop}"),
    )
    assert (
        answer.status_code == 400
        and answer.text == "sort: \"sideways\" isn't one of this list's sorts."
    )
    assert db.read.execute("SELECT count(*) FROM view_personal").fetchone()[0] == 0


# Back to the project's view ------------------------------------------------------------------


def test_reset_returns_to_the_projects_view_and_follows_it(db, people, shop, browser):
    sign_in(browser, "cy")
    reset = f"/p/{shop.workshop}/view/reset"
    assert reset not in header(listing(browser, shop.workshop))
    top = header(choose(browser, shop.workshop, "title:asc"))
    assert (reset, None, "Reset to the project's view") in buttons(top)
    page = browser.post(reset, htmx=True, headers=on_list(f"/p/{shop.workshop}")).text
    assert order(page, shop.ids) == MANUAL and reset not in header(page)
    with db.write() as conn:
        views.set_default(conn, shop.workshop, "sort", "due:desc", "manual")
    assert order(listing(browser, shop.workshop), shop.ids) == DUE_DESC


def test_reset_drops_only_your_own_sort_on_this_project(db, people, shop, browser):
    """Cy's reset on the workshop drops her sort there and nothing else: Di's sort on the
    workshop and Cy's sort on another project are kept, in the store and on their pages."""
    ada, _, cy, di = people
    garage = make_project(db, ada, "Garage")
    sign_in(browser, "di")
    choose(browser, shop.workshop, "title:desc")
    sign_in(browser, "cy")
    choose(browser, garage, "created:desc")
    choose(browser, shop.workshop, "due:asc")
    page = browser.post(
        f"/p/{shop.workshop}/view/reset", htmx=True, headers=on_list(f"/p/{shop.workshop}")
    ).text
    assert order(page, shop.ids) == MANUAL
    kept = db.read.execute(
        "SELECT project_id, user_id, key, value FROM view_personal ORDER BY project_id, user_id"
    ).fetchall()
    assert sorted(tuple(r) for r in kept) == sorted(
        [(shop.workshop, di.id, "sort", '"title:desc"'), (garage, cy.id, "sort", '"created:desc"')]
    )
    assert re.search(r'view-sort__label">Created</span>', header(listing(browser, garage)))
    sign_in(browser, "di")
    assert re.search(r'view-sort__label">Task name</span>', header(listing(browser, shop.workshop)))


def test_clearing_under_a_sorted_default_is_your_own(db, people, shop, browser):
    """Under a project view of due date, a person's "Clear sort" shows them the manual order
    and offers the reset; another person is still sorted; the reset brings due date back."""
    with db.write() as conn:
        views.set_default(conn, shop.workshop, "sort", "due:asc", "manual")
    sign_in(browser, "cy")
    page = listing(browser, shop.workshop)
    assert order(page, shop.ids) == DUE_ASC and "Reset to the project" not in page
    page = choose(browser, shop.workshop, "manual")
    assert order(page, shop.ids) == MANUAL and "Reset to the project's view" in header(page)
    assert "Manual order" in header(page)
    sign_in(browser, "di")
    assert order(listing(browser, shop.workshop), shop.ids) == DUE_ASC
    sign_in(browser, "cy")
    page = browser.post(
        f"/p/{shop.workshop}/view/reset", htmx=True, headers=on_list(f"/p/{shop.workshop}")
    ).text
    assert order(page, shop.ids) == DUE_ASC


# The project's default view ------------------------------------------------------------------


def test_an_editor_makes_the_projects_view(client, db, people, shop, browser):
    """Bo makes due date, then the manual order, the project's view: Cy, with no sort of her
    own, sees each; each writes one activity row on the project; Di's own sort survives both,
    on the page and through the API; Bo follows the project's view after."""
    _, bo, _, _ = people
    sign_in(browser, "di")
    choose(browser, shop.workshop, "title:desc")
    di_api = api_for(client, browser, "di")
    default = f"/p/{shop.workshop}/view/default"

    sign_in(browser, "bo")
    top = header(listing(browser, shop.workshop))
    assert (default, "manual", "Make this the project's view") in buttons(top)  # no own sort
    top = header(choose(browser, shop.workshop, "due:asc"))
    assert (default, "due:asc", "Make this the project's view") in buttons(top)  # an own sort
    page = choose(browser, shop.workshop, "due:asc", "/default")
    assert order(page, shop.ids) == DUE_ASC
    assert "Reset to the project" not in page  # Bo now follows the project's view
    assert views.effective(db.read, shop.workshop, bo.id).own == frozenset()

    def logged() -> list[tuple]:
        return [
            (r["actor_id"], r["field"], r["before"], r["after"])
            for r in db.read.execute(
                "SELECT * FROM activity WHERE target_kind = 'project' AND target_id = ?"
                " AND field = 'sort' ORDER BY id",
                (shop.workshop,),
            )
        ]

    assert logged() == [(bo.id, "sort", '"manual"', '"due:asc"')]
    sign_in(browser, "cy")
    assert order(listing(browser, shop.workshop), shop.ids) == DUE_ASC
    sign_in(browser, "di")
    di_order = order(listing(browser, shop.workshop), shop.ids)
    assert di_order[0] == "Loose end" and di_order[1:4] == [
        "Write the call",
        "Print the schedule",
        "Book the keynote",
    ]

    sign_in(browser, "bo")
    choose(browser, shop.workshop, "manual", "/default")
    assert logged() == [
        (bo.id, "sort", '"manual"', '"due:asc"'),
        (bo.id, "sort", '"due:asc"', '"manual"'),
    ]
    sign_in(browser, "cy")
    assert order(listing(browser, shop.workshop), shop.ids) == MANUAL
    sign_in(browser, "di")
    assert order(listing(browser, shop.workshop), shop.ids) == di_order
    answer = di_api("GET", f"/projects/{shop.workshop}/tasks")
    assert [t["title"] for t in answer.json() if t["title"] in shop.ids] == di_order
    assert db.read.execute("SELECT count(*) FROM view_default").fetchone()[0] == 0  # manual: no row


def test_only_an_editor_makes_the_projects_view(db, people, shop, browser):
    """Cy, with a sort of her own, has no such item and no route to it in her page; her POST is
    a 403 naming the rule, and nothing changes. The rule is asked before the sort is read, so
    a sort that isn't one, or none at all, gets that same 403, not a 400."""
    sign_in(browser, "cy")
    page = choose(browser, shop.workshop, "due:asc")
    assert "Make this the project" not in page and "/view/default" not in page
    before = list(db.read.iterdump())
    for body in ({"sort": "due:asc"}, {"sort": "bogus"}, {}):
        answer = browser.post(
            f"/p/{shop.workshop}/view/default",
            body,
            htmx=True,
            headers=on_list(f"/p/{shop.workshop}"),
        )
        assert answer.status_code == 403, (body, answer.status_code, answer.text)
        assert answer.text == "Only this project's editors can change its default view.", body
    assert list(db.read.iterdump()) == before


# A project you can't see ---------------------------------------------------------------------


@pytest.mark.parametrize("route", ["", "/reset", "/default"])
def test_the_view_routes_hide_a_project_you_cant_see(db, people, shop, browser, route):
    """Each view route answers 404 for Di's private project, whatever the body, and works on a
    project Bo can see (and edits, for the default)."""
    sign_in(browser, "bo")
    before = list(db.read.iterdump())
    for body in ({"sort": "due:asc"}, {"sort": "bogus"}, {"layout": "board"}):
        hidden = browser.post(f"/p/{shop.retreat}/view{route}", body, htmx=True)
        assert hidden.status_code == 404, hidden.text
    assert list(db.read.iterdump()) == before
    seen = browser.post(
        f"/p/{shop.workshop}/view{route}",
        {"sort": "due:asc"},
        htmx=True,
        headers=on_list(f"/p/{shop.workshop}"),
    )
    assert seen.status_code == 200, seen.text
