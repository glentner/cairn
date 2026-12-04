"""Smoke step 18: a list wider than its view, in a real headless browser. It scrolls sideways
with its task column, its column names, its section and lane heads and its add rows in view,
the project's header, an archived project's notice and an empty project's message too, and
each field column starts as wide as what it holds. A row dragged while it is scrolled sideways,
or held at either side of the view, leaves the sideways scroll where it was, and a grip pressed
without a drag leaves the view as it was; held at the view's bottom or top, a row scrolls the
list down or up.

    uv run python -m tests.browser.columns                 # the step; prints each check
    uv run python -m tests.browser.columns --shots DIR     # and the PR's screenshots into DIR

It seeds a fresh data directory like step 10 (`step10.seed`), adds a County Fair with eight
field columns of every type (realistic labels, one status longer than a column holds), two
sections and a parent opened to show its subtasks in Ada's view, a grouped Harvest Fair with
the same columns, an archived Winter Fair with the same columns and no tasks, and a Bake Sale
with no fields; serves Cairn on 127.0.0.1 (port 8798 unless --port), and drives Chromium at
1280 by 900, at 1440 by 900 and by 960, at 1024 by 800 with a mouse and with touch, at 768 by
900 and at 375 by 812 with touch.

With --shots it photographs the County Fair scrolled to its right end, light and dark
(`columns-desk-light`, `columns-desk-dark`), at 1440 and at 1024 (`columns-header-1440`,
`columns-header-1024`), and on a phone (`columns-phone-light`).

The pieces (`seed`, `columns`) are importable, for the full smoke to run as its step 18.
"""

from __future__ import annotations

import argparse
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

from playwright.sync_api import Browser, Page, sync_playwright

from cairn.db import Database, fields, projects, sections, tasks, teams, users, views
from tests.browser import engine, step10
from tests.browser.grouping import drag, hold
from tests.browser.sorting import phone, settle
from tests.browser.subtasks import no_sideways, shoot

PORT = 8798
DESK = {"width": 1280, "height": 900}
MEDIUM = {"width": 768, "height": 900}
WIDE = {"width": 1440, "height": 900}
# Where the project's header and the lines around it are checked: (name, context options).
SHAPES = (
    ("1440", {"viewport": {"width": 1440, "height": 960}}),
    ("1024", {"viewport": {"width": 1024, "height": 800}}),
    ("1024 touch", {"viewport": {"width": 1024, "height": 800}, "has_touch": True}),
)

LONGEST_TAG = "Family friendly"
CREW = "Facilities and grounds"
TOO_LONG = "Waiting on the county to confirm the parade route"
SHOUTED = "IN PROGRESS"  # an import's all-capitals status
PARENT = "Lay out the grounds"
KIDS = ("Mark the tent spots", "Run the power lines")

# The fair's columns: (name, type, labels).
COLUMNS = (
    ("Notes", "text", ()),
    ("Budget", "number", ()),
    ("Opens", "date", ()),
    ("Load-in", "datetime", ()),
    ("Status", "single_select", ("Planning", "Booked", SHOUTED, TOO_LONG)),
    ("Tags", "multi_select", ("Food", "Music", "Crafts", LONGEST_TAG)),
    ("Lead", "person", ()),
    ("Crew", "team", ()),
)


def seed(data: Path) -> SimpleNamespace:
    """Step 10's people, a crew with a long name, a person with a long first name, the County
    Fair (two sections, eight columns, a parent open in Ada's view), the Harvest Fair grouped by
    Status in Ada's view, the archived Winter Fair (the same columns, no tasks, a long name),
    and the Bake Sale with no fields."""
    world = step10.seed(data)
    with Database(data / "cairn.db") as db, db.write() as conn:
        ada = world.ada
        crew = teams.create(conn, name=CREW, colour="sky")
        teams.create(conn, name="Ops", colour="mint")
        lead = users.create(
            conn,
            username="maxine",
            display_name="Maximiliana Example",
            email="maxine@example.org",
            password_hash="unused",
        )

        def project(name: str, colour: str) -> int:
            return projects.create(
                conn, name=name, owner_id=ada, visibility="public", colour=colour
            )

        def task(title: str, project_id: int, section: int | None = None) -> int:
            return tasks.create(
                conn, title=title, created_by=ada, project_id=project_id, section_id=section
            )

        fair, harvest, bake = project("County Fair", "sky"), project("Harvest Fair", "butter"), None
        winter = project("Winter Fair, the one that moved indoors for the snow", "mint")
        made: dict[str, int] = {}
        for name, kind, labels in COLUMNS:
            made[name] = fields.create(conn, name=name, type=kind, created_by=ada)
            for label in labels:
                made[label] = fields.add_option(conn, made[name], label, "sky")
            for each in (fair, harvest, winter):
                fields.add_column(conn, each, made[name])
        projects.archive(conn, winter)
        status, tags = fields.get(conn, made["Status"]), fields.get(conn, made["Tags"])
        grounds = sections.create(conn, fair, "Grounds")
        stage = sections.create(conn, fair, "Stage")
        made[PARENT] = task(PARENT, fair, grounds)
        for kid in KIDS:
            made[kid] = tasks.create(conn, title=kid, created_by=ada, parent_id=made[PARENT])
        for title in ("Rent the tents", "Hire the stage crew", "Book the fiddle band"):
            made[title] = task(title, fair, grounds if title == "Rent the tents" else stage)
        fields.set_value(conn, made[PARENT], status, str(made[TOO_LONG]))
        fields.toggle_option(conn, made[PARENT], tags, str(made[LONGEST_TAG]))
        fields.set_value(conn, made["Rent the tents"], status, str(made["Booked"]))
        fields.set_value(conn, made["Rent the tents"], fields.get(conn, made["Crew"]), str(crew))
        fields.set_value(conn, made["Rent the tents"], fields.get(conn, made["Lead"]), str(lead))
        fields.set_value(conn, made["Hire the stage crew"], fields.get(conn, made["Notes"]), "Two")
        fields.set_value(conn, made["Hire the stage crew"], status, str(made[SHOUTED]))
        views.set_own(conn, fair, ada, views.EXPANDED, [made[PARENT]])
        for title, state in (("Sort the pies", "Booked"), ("Judge the jams", "Planning")):
            made[title] = task(title, harvest)
            fields.set_value(conn, made[title], status, str(made[state]))
        views.set_own(conn, harvest, ada, "group", f"field:{status.id}")
        bake = project("Bake Sale", "peach")
        task("Bake the bread", bake)
    world.fair, world.harvest, world.bake, world.made = fair, harvest, bake, made
    world.winter = winter
    world.grounds = grounds
    return world


# Helpers ---------------------------------------------------------------------------------


def desk(browser: Browser, base: str, viewport=DESK, **options):
    return browser.new_context(base_url=base, viewport=viewport, **options)


def drag_edges(page: Page) -> list[int]:
    """A row held on its own line just inside the view's left edge, scrolled to its right end,
    then just inside its right edge, scrolled to its left end, doesn't scroll the list
    sideways: a list's drag scrolls it only up and down. Let go there, it stays where it was.
    Where the view stood, each time."""
    held = []
    for left in (None, 0):
        scroll_to(page, left)
        row = step10.task_row(page, "Book the fiddle band")
        row.hover()
        grip = row.locator(".task-row__grip")
        grip.scroll_into_view_if_needed()
        before = scrolled(page)
        view = page.locator(".view").bounding_box()
        x = view["x"] + 10 if left is None else view["x"] + view["width"] - 10
        y = grip.bounding_box()["y"] + 8
        [during] = hold(page, grip, [(x, y)], lambda: scrolled(page))
        assert during == before, f"held at the side, the list scrolled from {before} to {during}"
        held.append(before)
    return held


def press_holds(page: Page) -> str:
    """A grip pressed and held still, then let go, starts no drag: the view's `overflow-x` stays
    as it was throughout, so its sideways scrollbar is left alone. What it stayed."""
    scroll_to(page)
    row = step10.task_row(page, "Book the fiddle band")
    row.hover()
    grip = row.locator(".task-row__grip")
    grip.scroll_into_view_if_needed()
    overflow = "() => getComputedStyle(document.querySelector('.view')).overflowX"
    rest = page.evaluate(overflow)
    box = grip.bounding_box()
    page.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    page.mouse.down()
    seen = set()
    for _ in range(10):
        page.wait_for_timeout(50)
        seen.add(page.evaluate(overflow))
    page.mouse.up()
    page.wait_for_timeout(100)
    seen.add(page.evaluate(overflow))
    assert seen == {rest}, f"a press changed the view's overflow-x from {rest} to {seen}"
    return rest


def drag_down(page: Page) -> tuple[int, int, int]:
    """In a short window, a row held near the view's bottom edge scrolls a list longer than the
    view down, and lifted again and held near its top edge, back up. Two lifts, not one: in
    WebKit, SortableJS's autoscroll often doesn't turn round within one drag, on `main` as
    here. Where the view stood: before, then after each hold."""
    size = page.viewport_size
    page.set_viewport_size({"width": size["width"], "height": 400})
    page.evaluate("() => { document.querySelector('.view').scrollTop = 0; }")
    page.wait_for_timeout(100)
    room = page.evaluate(
        "() => { const v = document.querySelector('.view');"
        " return v.scrollHeight - v.clientHeight; }"
    )
    assert room > 100, f"the list fits its view ({room} px to scroll): nothing is tested"
    row = step10.task_row(page, PARENT)
    row.hover()
    grip = row.locator(".task-row__grip")
    grip.scroll_into_view_if_needed()
    top = page.evaluate("() => document.querySelector('.view').scrollTop")
    view = page.locator(".view").bounding_box()
    x = view["x"] + view["width"] / 2

    def read():
        return page.evaluate("() => document.querySelector('.view').scrollTop")

    [down] = hold(page, grip, [(x, view["y"] + view["height"] - 10)], read)
    [up] = hold(page, grip, [(x, view["y"] + 10)], read)
    assert down > top + 60 and up < down - 60, (room, top, down, up)
    page.set_viewport_size(size)
    page.reload()
    settle(page)
    return top, down, up


def lefts(page: Page) -> dict[str, float]:
    """Where things are, from the view's left edge: each row's checkbox and title, the head's
    "Task name", each section's name, each add row's input, and the first field cell."""
    return page.evaluate(
        """() => {
          const v = document.querySelector('.view').getBoundingClientRect().left;
          const at = (e) => e.getBoundingClientRect().left - v;
          const out = {};
          for (const row of document.querySelectorAll('.list .task-row')) {
            out['tick ' + row.dataset.taskId] = at(row.querySelector('.tick'));
            out['title ' + row.dataset.taskId] = at(row.querySelector('.task-row__title'));
            const grip = row.querySelector('.list__task > :first-child');
            out['grip ' + row.dataset.taskId] = at(grip);
          }
          const names = '.list__head .list__sort, .list__head .list__name';  // as drawn
          const name = [...document.querySelectorAll(names)].find((e) => e.getClientRects().length);
          out['head'] = at(name);
          out['cell'] = at(document.querySelector('.list .task-row .fcell'));
          return out;
        }"""
    )


def scroll_to(page: Page, left: int | None = None) -> int:
    """Scroll the view sideways to `left`, or to its right end; where it went."""
    went = page.evaluate(
        "(left) => { const v = document.querySelector('.view');"
        " v.scrollLeft = left ?? v.scrollWidth; return v.scrollLeft; }",
        left,
    )
    page.wait_for_timeout(100)
    return went


def scrolled(page: Page) -> int:
    return page.evaluate("() => document.querySelector('.view').scrollLeft")


# In the view: an element's box lies inside the view's box, left and right.
_IN_VIEW = """(e) => {
  const v = document.querySelector('.view').getBoundingClientRect(), r = e.getBoundingClientRect();
  return r.width > 0 && r.left >= v.left - 0.5 && r.right <= v.right + 0.5;
}"""

# Every view transition and the pane's own animations, finished: while a transition runs every
# point hit-tests to <html>.
_TRANSITIONS = (
    "() => Promise.all(document.getAnimations().filter((a) =>"
    " a.effect?.pseudoElement?.startsWith('::view-transition')"
    " || document.getElementById('pane')?.contains(a.effect?.target))"
    ".map((a) => a.finished.catch(() => null)))"
)

# What lies at an element's centre is the element, or inside it: nothing is drawn over it.
_ON_TOP = """(e) => {
  const r = e.getBoundingClientRect();
  const hit = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
  return e.contains(hit);
}"""

# At a row's middle, just inside the view's left edge and just inside the pinned column's right
# edge, what is hit is the pinned column, never a cell passing under it; and it is opaque.
_COVERS = """(row) => {
  const v = document.querySelector('.view').getBoundingClientRect();
  const pin = row.querySelector('.list__task'), r = pin.getBoundingClientRect();
  const y = r.top + r.height / 2, hits = [v.left + 2, r.right - 2].map(
    (x) => document.elementFromPoint(x, y));
  const colour = getComputedStyle(pin).backgroundColor;
  const opaque = colour.startsWith('rgb(') || colour.endsWith(', 1)');
  return {covered: hits.every((h) => h && pin.contains(h)), opaque};
}"""

# A pill or name: its full text, its tooltip, whether it is cut, and its column's width.
_LABEL = """(e) => ({
  text: e.textContent.trim(), title: e.title, cut: e.scrollWidth > e.clientWidth,
  column: e.closest('.fcell').getBoundingClientRect().width,
  ellipsis: getComputedStyle(e).textOverflow === 'ellipsis'
    && !getComputedStyle(e).display.includes('flex'),
  name: e.closest('.fval__pick')?.getAttribute('aria-label') ?? null,
})"""


def pinned(page: Page, m: dict[str, int]) -> int:
    """Scrolled to 150 px and then to the right end, every row's grip, checkbox and title and the
    head's "Task name" stay put and inside the view, a subtask keeps its indent, nothing covers
    a title, and the pinned column covers the cells passing under it. Where it went."""
    scroll_to(page, 150)
    early = lefts(page)
    went = scroll_to(page)
    late = lefts(page)
    assert went > 300, went
    assert round(early["cell"] - late["cell"]) == went - 150, (early["cell"], late["cell"])
    moved = {k: round(early[k] - late[k]) for k in early if k != "cell"}
    assert set(moved.values()) == {0}, moved
    assert all(late[k] >= 0 for k in late if k.startswith("grip")), late
    kid, parent = m[KIDS[0]], m[PARENT]
    assert late[f"tick {kid}"] - late[f"tick {parent}"] > 10, late
    titles = page.locator(".list .task-row .task-row__title")
    assert titles.count() >= 6
    for i in range(titles.count()):
        title = titles.nth(i)
        if title.evaluate("(e) => e.getBoundingClientRect().bottom < innerHeight"):
            assert title.evaluate(_ON_TOP), f"title {i} is covered"
    rows = page.locator(".list .task-row")
    for i in range(min(rows.count(), 4)):
        found = rows.nth(i).evaluate(_COVERS)
        assert found == {"covered": True, "opaque": True}, (i, found)
    head = page.locator(".list__head .list__sort:visible, .list__head .list__name:visible").first
    assert head.evaluate(_ON_TOP) and head.evaluate(_IN_VIEW)
    return went


# The view's content box, from the view's left and top edges: what its container units (`cqi`)
# measure, and where an unscrolled line starts.
_CONTENT = """() => { const v = document.querySelector('.view'), s = getComputedStyle(v);
  return {left: parseFloat(s.paddingLeft), right: v.clientWidth - parseFloat(s.paddingRight),
          top: parseFloat(s.paddingTop)}; }"""

# An element's box from the view's left and top edges.
_BOX = """(e) => { const v = document.querySelector('.view').getBoundingClientRect(),
  r = e.getBoundingClientRect();
  return {left: r.left - v.left, right: r.right - v.left, top: r.top - v.top, width: r.width}; }"""


def near(a: float, b: float) -> bool:
    return abs(a - b) <= 1


def header_in_view(page: Page) -> dict[str, float]:
    """The project's header lies inside the view and is no wider than its content; its name,
    where the header draws it, and each control it shows lie inside the view with nothing over
    them. Its box."""
    header = page.locator(".project__header")
    content, box = page.evaluate(_CONTENT), header.evaluate(_BOX)
    assert header.evaluate(_IN_VIEW), ("the header is out of view", box)
    assert box["width"] <= content["right"] - content["left"] + 0.5, (box, content)
    name = header.locator("h1")
    if name.evaluate("(e) => e.getBoundingClientRect().width > 1"):  # in the top bar below 1100
        assert name.evaluate(_IN_VIEW) and name.evaluate(_ON_TOP), name.evaluate(_BOX)
    controls = header.locator("button, a[href]")
    shown = [controls.nth(i) for i in range(controls.count()) if controls.nth(i).is_visible()]
    assert len(shown) >= 3, len(shown)
    for control in shown:
        assert control.evaluate(_IN_VIEW), ("a control is out of view", control.evaluate(_BOX))
        assert control.evaluate(_ON_TOP), ("a control is covered", control.evaluate(_BOX))
    return box


def menu_beside(page: Page) -> None:
    """The sort and group control, clicked, opens its menu just under it and lined up with it;
    Escape closes it."""
    control = page.locator(".project__header .view-sort")
    control.click()
    menu = page.locator(".pop:popover-open")
    assert menu.count() == 1, menu.count()
    page.wait_for_function("() => document.querySelector('.pop:popover-open').style.top")
    menu.evaluate("(m) => Promise.all(m.getAnimations().map((a) => a.finished))")
    at, opened = control.bounding_box(), menu.bounding_box()
    below = opened["y"] - (at["y"] + at["height"])
    assert 0 <= below <= 8 and near(opened["x"], at["x"]), (at, opened)
    page.keyboard.press("Escape")
    assert page.locator(".pop:popover-open").count() == 0


def lines_in_view(page: Page) -> int:
    """An archived project's notice and its Unarchive button, and an empty list's mark, title
    and hint, lie inside the view with nothing over them."""
    pieces = page.locator(
        ".project__archived, .project__archived button,"
        " .list .empty__mark, .list .empty__title, .list .empty > .muted"
    )
    assert pieces.count() == 5, pieces.count()
    for i in range(pieces.count()):
        piece = pieces.nth(i)
        assert piece.evaluate(_IN_VIEW), (f"piece {i} is out of view", piece.evaluate(_BOX))
        assert piece.evaluate(_ON_TOP), (f"piece {i} is covered", piece.evaluate(_BOX))
    return pieces.count()


def goes_up(page: Page, rest: dict[str, float]) -> int:
    """Scrolled down in a short window, the header goes up with the page and the column names
    stay at the top; then back. How far it went."""
    size = page.viewport_size
    page.set_viewport_size({"width": size["width"], "height": 400})
    down = page.evaluate(
        "() => { const v = document.querySelector('.view'); v.scrollTop = 120;"
        " return v.scrollTop; }"
    )
    page.wait_for_timeout(100)
    up = page.locator(".project__header").evaluate(_BOX)
    names = page.locator(".list__head").evaluate(_BOX)
    assert down >= 100 and near(up["top"], rest["top"] - down), (down, up, rest)
    assert near(names["top"], 0), names
    page.evaluate("() => { document.querySelector('.view').scrollTop = 0; }")
    page.set_viewport_size(size)
    page.wait_for_timeout(100)
    return down


def at_rest(page: Page) -> dict[str, float]:
    """Unscrolled, the header is where main draws it: its box the view's content box. Its box."""
    scroll_to(page, 0)
    content, rest = page.evaluate(_CONTENT), header_in_view(page)
    assert near(rest["left"], content["left"]) and near(rest["right"], content["right"]), rest
    assert near(rest["top"], content["top"]), (rest, content)
    return rest


def header_pins(page: Page) -> tuple[int, float]:
    """From the left end to the right end the header stays in view, having moved as far as a
    section's head did, a few pixels, before it pinned. How far the view scrolled, and how far
    the header moved."""
    head = page.locator(".section__head").first
    scroll_to(page, 0)
    rest, head_rest = header_in_view(page)["left"], head.evaluate(_BOX)["left"]
    went = scroll_to(page)
    assert went > 300, went
    travel = rest - header_in_view(page)["left"]
    head_travel = head_rest - head.evaluate(_BOX)["left"]
    assert near(travel, head_travel) and 0 < travel < 40, (travel, head_travel)
    return went, travel


def page_lines(
    browser: Browser,
    base: str,
    world: SimpleNamespace,
    options: dict,
    shots: Path | None,
    name: str,
) -> str:
    """At one width, on the fair: the header unscrolled where main draws it, going up with the
    page as the view scrolls down, and pinned in view at the right end, its menu opening by
    its control; then on the archived, empty Winter Fair, the notice and the message in view
    at both ends."""
    page = browser.new_context(base_url=base, **options).new_page()
    errors: list[str] = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    step10.sign_in(page, "ada")
    page.goto(f"/p/{world.fair}")
    settle(page)
    down = goes_up(page, at_rest(page))
    went, travel = header_pins(page)
    menu_beside(page)
    shoot(page, shots, f"columns-header-{name.split()[0]}")
    page.goto(f"/p/{world.winter}")
    settle(page)
    count = lines_in_view(page)
    assert scroll_to(page) > 300
    header_in_view(page)
    lines_in_view(page)
    page.context.close()
    assert not errors, errors
    return (
        f"at {name}: the header, and {count} pieces of the notice and the message, in view at both"
        f" ends, scrolled {went} px; it moved {travel:.0f} px, as a section's head did; it went"
        f" up {down} px with the page"
    )


def heads_in_view(page: Page) -> int:
    """Section names, the add rows and the add-section row lie inside the view."""
    lines = page.locator(
        ".section__name, .section__body > .add-task [name=title], .add-task--sub [name=title],"
        " .add-section input"
    )
    assert lines.count() >= 5, lines.count()
    for i in range(lines.count()):
        assert lines.nth(i).evaluate(_IN_VIEW), f"line {i} is out of view"
    return lines.count()


# Step 18 ---------------------------------------------------------------------------------


def columns(browser: Browser, base: str, world: SimpleNamespace, shots: Path | None = None):
    """Each check prints as it passes; any failure raises."""

    def ok(name: str, what: str) -> None:
        print(f"  ok  {name}: {what}")

    m = world.made
    errors: list[str] = []
    ada = desk(browser, base).new_page()
    ada.on("pageerror", lambda error: errors.append(str(error)))
    step10.sign_in(ada, "ada")
    ada.goto(f"/p/{world.fair}")
    settle(ada)

    wide, room = ada.evaluate(
        "() => { const v = document.querySelector('.view');"
        " return [v.scrollWidth, v.clientWidth]; }"
    )
    assert wide > room + 300, (wide, room)
    ok("overflows", f"the fair's columns need {wide} px in a {room} px view, so it scrolls")

    # Each label column starts as wide as its longest label; one longer than the cap is cut and
    # still reads in full on hover and in its button's name.
    row = ada.locator(f"#task-{m[PARENT]}")
    tag = row.locator(".fcell--multi_select .pill").first.evaluate(_LABEL)
    assert tag["text"] == LONGEST_TAG and not tag["cut"], tag
    assert tag["column"] < 240, tag  # sized to its labels, not the cap
    long = row.locator(".fcell--single_select .pill").first.evaluate(_LABEL)
    assert long["cut"] and long["ellipsis"] and long["title"] == TOO_LONG, long
    assert long["name"] == f"Status: {TOO_LONG}", long
    tents = ada.locator(f"#task-{m['Rent the tents']}")
    crew = tents.locator(".fcell--team .pill").first.evaluate(_LABEL)
    assert crew["text"] == CREW and not crew["cut"], crew
    person = tents.locator(".fcell--person .fval__name").first.evaluate(_LABEL)
    assert person["text"] == "Maximiliana" and not person["cut"], person
    shown = ada.locator(".list .task-row .fcell :is(.pill, .fval__name)")
    labels = [shown.nth(i).evaluate(_LABEL) for i in range(shown.count())]
    assert len(labels) >= 6, labels
    cut = [x["text"] for x in labels if x["cut"]]
    assert cut == [TOO_LONG], cut  # every other label whole, the all-capitals one too
    assert SHOUTED in [x["text"] for x in labels]
    ok(
        "labels-fit",
        f"{len(labels) - 1} labels whole ({LONGEST_TAG!r} in {tag['column']:.0f} px, {CREW!r},"
        f" {SHOUTED!r}, a long first name); the over-long status cut, in full on hover and in"
        " its name",
    )

    # Scrolled to the right end, the task column stays where it pinned: every row's checkbox
    # and title move by the same few pixels, a subtask stays indented, nothing covers a title.
    went = pinned(ada, m)
    ok(
        "pinned",
        f"at 150 px and at {went} px the task column and the head stood still, inside the view,"
        " a subtask still indented, over the cells passing under it",
    )

    count = heads_in_view(ada)
    shoot(ada, shots, "columns-desk-light")
    # With the pane open the view scrolls on past the list by the pane's width.
    ada.locator(f"#task-{m['Book the fiddle band']} .task-row__open").click()
    settle(ada)
    assert ada.locator("#pane .detail, #pane > *").count() >= 1
    scroll_to(ada)
    heads_in_view(ada)
    # The header stays in view too; its right-hand controls lie under the pane, as unscrolled.
    ada.evaluate(_TRANSITIONS)
    for part in (".project__header h1", ".project__header .view-sort"):
        assert ada.locator(part).evaluate(_IN_VIEW), part
        assert ada.locator(part).evaluate(_ON_TOP), part
    ok(
        "heads-in-view",
        f"{count} section names and add rows in view, scrolled and with the pane; the project's"
        " name and its sort control too",
    )
    ada.goto(f"/p/{world.fair}")
    settle(ada)
    scroll_to(ada)

    # A drag by the pinned grip, while scrolled, lands and is kept.
    target = ada.locator(f"#task-{m['Hire the stage crew']}")
    step10.task_row(ada, "Rent the tents").hover()  # as `drag` does; it scrolls the row in
    held = scrolled(ada)
    assert drag(ada, "Rent the tents", target, edge="bottom"), "the drop posted no move"
    after = scrolled(ada)
    assert after == held, f"the drag scrolled the view from {held} px to {after} px"
    ada.reload()
    settle(ada)
    order = ada.eval_on_selector_all(
        ".section .task-row", "els => els.map((e) => +e.dataset.taskId)"
    )
    assert order.index(m["Rent the tents"]) == order.index(m["Hire the stage crew"]) + 1, order
    ok("drag-scrolled", "a row dragged by its grip while scrolled moved, the view held still")
    edges = drag_edges(ada)
    ok("drag-edges", f"a row held at either side of the view didn't scroll it sideways: {edges}")
    kept = press_holds(ada)
    ok("press-holds", f"a grip pressed without a drag left the view's overflow-x {kept}")
    top, down, up = drag_down(ada)
    ok(
        "drag-down",
        f"a row held at the view's bottom, then its top, scrolled it {top}, {down}, {up}",
    )

    # Grouped: each lane's toggle stays in view.
    ada.goto(f"/p/{world.harvest}")
    settle(ada)
    scroll_to(ada)
    lanes = ada.locator(".lane__toggle .lane__value")
    assert lanes.count() >= 2, lanes.count()
    for i in range(lanes.count()):
        assert lanes.nth(i).evaluate(_IN_VIEW), f"lane {i} is out of view"
    ok("lanes-in-view", "a grouped list's lane names stay in view while scrolled")
    ada.context.close()

    # The project's header, an archived project's notice and an empty project's message stay in
    # view as the list scrolls sideways, at each width.
    for name, options in SHAPES:
        ok("page-lines", page_lines(browser, base, world, options, shots, name))

    # A medium width: the view's content is 704 px, narrower than at 1280, but wider than
    # the 640 px where a project's narrow grids start, so the wide grid scrolls here.
    page = desk(browser, base, viewport=MEDIUM).new_page()
    page.on("pageerror", lambda error: errors.append(str(error)))
    step10.sign_in(page, "ada")
    page.goto(f"/p/{world.fair}")
    settle(page)
    went = pinned(page, m)
    heads_in_view(page)
    page.goto("/")
    settle(page)
    assert page.locator(".list--mine .task-row").count() >= 1
    row = page.locator(".list--mine .task-row").first
    assert row.evaluate("(r) => r.getBoundingClientRect().height") < 60  # one line, as on main
    page.context.close()
    ok(
        "medium",
        f"at {MEDIUM['width']} px the fair pins as it scrolls {went} px; My Tasks lines up",
    )

    # A list with no fields fills a wide view.
    page = desk(browser, base, viewport=WIDE).new_page()
    page.on("pageerror", lambda error: errors.append(str(error)))
    step10.sign_in(page, "ada")
    page.goto(f"/p/{world.bake}")
    settle(page)
    width, inner = page.evaluate(
        "() => { const v = document.querySelector('.view'), s = getComputedStyle(v);"
        " return [document.querySelector('.list').getBoundingClientRect().width,"
        " v.clientWidth - parseFloat(s.paddingLeft) - parseFloat(s.paddingRight)]; }"
    )
    assert width > 1080 and abs(width - inner) < 1, (width, inner)
    ok("fills", f"a list without fields is {width:.0f} px, the whole view, at 1440")
    at_rest(page)  # its header where it is on main: the view's content box
    ok("header-rest", "a list that isn't wide has its header where it was, the view's width")
    page.context.close()

    # The phone: as on main. Nothing sideways, no column names, values under the title.
    small = phone(browser, base).new_page()
    small.on("pageerror", lambda error: errors.append(str(error)))
    step10.sign_in(small, "ada")
    small.goto(f"/p/{world.fair}")
    settle(small)
    no_sideways(small, "the fair on a phone")
    view, list_w = small.evaluate(
        "() => { const v = document.querySelector('.view');"
        " return [v.scrollWidth - v.clientWidth,"
        " document.querySelector('.list').getBoundingClientRect().width - v.clientWidth]; }"
    )
    assert view <= 0 and list_w <= 0, (view, list_w)
    assert not small.locator(".list__head").is_visible()
    tents = small.locator(f"#task-{m['Rent the tents']}")
    title, meta = tents.locator(".task-row__name"), tents.locator(".task-row__meta")
    assert meta.locator(".fcell--team").is_visible()
    assert meta.bounding_box()["y"] > title.bounding_box()["y"]
    content, header = small.evaluate(_CONTENT), small.locator(".project__header").evaluate(_BOX)
    assert near(header["left"], content["left"]) and near(header["right"], content["right"])
    shoot(small, shots, "columns-phone-light", full=True)
    small.context.close()
    ok("phone", "the view doesn't scroll sideways; no column names; a row's values under its title")

    if shots is not None:
        page = desk(browser, base, color_scheme="dark").new_page()
        step10.sign_in(page, "ada")
        page.goto(f"/p/{world.fair}")
        settle(page)
        scroll_to(page)
        shoot(page, shots, "columns-desk-dark")
        page.context.close()
    assert not errors, errors
    if shots is not None:
        ok("shots", f"in {shots}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--port", type=int, default=PORT)
    parser.add_argument("--shots", type=Path, default=None, help="save screenshots here")
    parser.add_argument("--headed", action="store_true", help="show the browser")
    args = parser.parse_args()
    if args.shots:
        args.shots.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="cairn-columns-") as scratch:
        data = Path(scratch) / "data"
        world = seed(data)
        with step10.serve(data, args.port) as base, sync_playwright() as playwright:
            browser = engine.launch(playwright, args.headed)
            step10.watch(browser)
            try:
                print(
                    f"step 18 at {DESK['width']}, {WIDE['width']}, 1024, {MEDIUM['width']} and"
                    " 375 px"
                    f" against {base}"
                )
                columns(browser, base, world, args.shots)
            finally:
                browser.close()
    if logged := step10.taken():
        print(f"step 18 FAILED: the console logged {logged}")
        return 1
    print("step 18 passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
