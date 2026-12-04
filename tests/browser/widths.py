"""Dragging a project list's columns to the widths you want, in a real headless browser.

    uv run python -m tests.browser.widths                 # the step; prints each check
    uv run python -m tests.browser.widths --shots DIR     # and the PR's screenshots into DIR

It seeds a fresh data directory like step 10 (`step10.seed`), adds Oz (who only sees) and a Long
Table with ten text columns and a number column, more than a 1280 px view holds, a parent opened
two levels deep in Ada's and Oz's views (the chevrons' column, a subtask of a subtask) and three
more tasks; Ada owns it. It serves Cairn on 127.0.0.1 (port 8802 unless --port) and drives
Chromium at 1280 by 900, at 1024 by 800 (with a mouse, then with touch), in a view capped at
680 px, and at 375 by 812 with touch.

Every width is read from the boxes the browser drew (a head cell's, a row cell's), never from
the list's `style`; each check prints its measurements.

With --shots it photographs the Long Table with Ada's widths, a handle's line showing, light
and dark at 1280 px.

The pieces (`seed`, `widths`) are importable, for the full smoke to run as a step of its own.
"""

from __future__ import annotations

import argparse
import re
import sys
import tempfile
from functools import partial
from pathlib import Path
from types import SimpleNamespace

from playwright.sync_api import (
    Browser,
    BrowserContext,
    Locator,
    Page,
    Request,
    expect,
    sync_playwright,
)

from cairn.auth import passwords
from cairn.db import Database, fields, projects, tasks, users, views
from tests.browser import engine, step10
from tests.browser.redraw import Held
from tests.browser.sorting import choose, gather_sorts, phone, settle
from tests.browser.subtasks import shoot

PORT = 8802
DESK = {"width": 1280, "height": 900}
NARROW = {"width": 1024, "height": 800}
COLUMNS = [f"Column {c}" for c in "ABCDEFGHIJ"]
NUMBER = "Count"  # a number column, its name drawn at its end
PARENT, CHILD, GRANDCHILD = "Set the table", "Fold the napkins", "Press the linen"
OTHERS = ("Light the candles", "Pour the water", "Seat the guests")
TASK_MIN, TASK_MAX, MIN, MAX = 288, 1200, 80, 480
STARTING = 152  # a text column's starting width (`fields.WIDTHS`)


def seed(data: Path) -> SimpleNamespace:
    """Step 10's people, Oz, and the Long Table: ten text columns, a parent with a subtask with
    a subtask, open in Ada's and Oz's views, and three more tasks."""
    world = step10.seed(data)
    with Database(data / "cairn.db") as db, db.write() as conn:
        ada = world.ada
        oz = users.create(
            conn,
            username="oz",
            display_name="Oz Example",
            email="oz@example.org",
            password_hash=passwords.hash_password(step10.PASSWORD),
        )
        table = projects.create(
            conn, name="Long Table", owner_id=ada, visibility="public", colour="sky"
        )
        made: dict[str, int] = {}
        for name, kind in [*((c, "text") for c in COLUMNS), (NUMBER, "number")]:
            made[name] = fields.create(conn, name=name, type=kind, created_by=ada)
            fields.add_column(conn, table, made[name])
        made[PARENT] = tasks.create(conn, title=PARENT, created_by=ada, project_id=table)
        made[CHILD] = tasks.create(conn, title=CHILD, created_by=ada, parent_id=made[PARENT])
        made[GRANDCHILD] = tasks.create(
            conn, title=GRANDCHILD, created_by=ada, parent_id=made[CHILD]
        )
        for title in OTHERS:
            made[title] = tasks.create(conn, title=title, created_by=ada, project_id=table)
        for person in (ada, oz):
            views.set_own(conn, table, person, views.EXPANDED, sorted([made[PARENT], made[CHILD]]))
    world.table, world.oz, world.made = table, oz, made
    return world


# Measuring ---------------------------------------------------------------------------------

# Each named column's width as drawn, by its identity: its head cell's box, less the left
# padding by which the task column's pinned cell reaches back over its line's own.
_DRAWN = """() => {
  const out = {};
  for (const h of document.querySelectorAll('.list__head .list__handle')) {
    const c = h.parentElement, b = c.getBoundingClientRect();
    out[h.dataset.col] = Math.round(b.width - parseFloat(getComputedStyle(c).paddingLeft));
  }
  return out;
}"""

# A line's cells, from the view's left edge: where its pinned task column ends, its Due date
# and Assignee cells' lefts (a head cell found by its handle's column), its first field cell's
# left and width, and the line's right edge.
_LINE = """(line) => {
  const v = document.querySelector('.view').getBoundingClientRect().left;
  const head = line.classList.contains('list__head');
  const box = (sel) => line.querySelector(sel).getBoundingClientRect();
  const named = (col) => `:scope > .list__col:has(> .list__handle[data-col="${col}"])`;
  const due = box(head ? named('due') : '.task-row__due');
  const assignee = box(head ? named('assignee') : '.task-row__assignee');
  const field = box(
    head ? ':scope > .list__col[class*="list__col--"]' : '.task-row__meta > .fcell');
  return {
    pin: Math.round(box('.list__task').right - v), due: Math.round(due.left - v),
    assignee: Math.round(assignee.left - v),
    field: Math.round(field.left - v), fieldW: Math.round(field.width),
    right: Math.round(line.getBoundingClientRect().right - v),
  };
}"""

# The view's content box: what the list's container units (`cqi`) measure.
_VIEW = """() => { const v = document.querySelector('.view'), s = getComputedStyle(v);
  return Math.round(v.clientWidth - parseFloat(s.paddingLeft) - parseFloat(s.paddingRight)); }"""

# Focus clear of the pin: a target's left, its line's pinned cell's right, and whether what lies
# at its centre is it.
_CLEAR = """(t) => {
  const pin = t.closest('.list__head, .task-row').querySelector(':scope > .list__task');
  const r = t.getBoundingClientRect();
  const hit = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
  return {left: Math.round(r.left), pin: Math.round(pin.getBoundingClientRect().right),
          on: t.contains(hit), focused: document.activeElement === t};
}"""

# The control after a target in its line's tab order, focused without scrolling.
_NEXT = """(t) => {
  const all = [...t.closest('.list__head, .task-row').querySelectorAll(
    'input, button, select, textarea, a[href], [tabindex="0"]')]
    .filter((e) => e.tabIndex >= 0 && e.getClientRects().length);
  const next = all[all.indexOf(t) + 1];
  next?.focus({preventScroll: true});
  return !!next;
}"""

# Scroll the list so a target ends just inside its line's pinned cell: under the pin, yet inside
# the view's scrollport, where the browser counts it as in view and doesn't scroll for it.
_UNDER = """(t) => {
  const v = document.querySelector('.view');
  const pin = t.closest('.list__head, .task-row').querySelector(':scope > .list__task');
  for (let i = 0; i < 3; i++) {  // the pin travels a little before it sticks
    v.scrollLeft += t.getBoundingClientRect().right - pin.getBoundingClientRect().right + 4;
  }
  return new Promise((done) => requestAnimationFrame(() => done()));
}"""

# Every view transition and the pane's own animations, finished: while a transition runs every
# point hit-tests to <html>.
_TRANSITIONS = (
    "() => Promise.all(document.getAnimations().filter((a) =>"
    " a.effect?.pseudoElement?.startsWith('::view-transition')"
    " || document.getElementById('pane')?.contains(a.effect?.target))"
    ".map((a) => a.finished.catch(() => null)))"
)

# A row's first field cell, an editor's input.
_CELL = ".task-row__meta > .fcell .fval__input"

# Installed once per page: at every swap, each named column's width as drawn, so a check reads
# what the list showed at the morph itself, before any later pointer move.
_AT_MORPH = (
    "() => { window.atMorph = []; document.addEventListener('htmx:afterSwap', () =>"
    f" window.atMorph.push(({_DRAWN})())); }}"
)


def drawn(page: Page) -> dict[str, int]:
    return page.evaluate(_DRAWN)


def line(page: Page, selector: str) -> dict[str, int]:
    return page.locator(selector).first.evaluate(_LINE)


def handle(page: Page, col: str):
    return page.locator(f'.list__head .list__handle[data-col="{col}"]')


# A head cell's three zones, with touch: what a tap reaches at each point across it, at five
# heights, the outer two 20 px off the centre line, inside the 44 px-tall rings. Each edge's
# 18 px must reach a handle and nothing else, and hold no button's box; the middle, the column's
# name (the button that opens its menu) and nothing else. The name is the only button drawn.
# The task column's name cell has no handle at its left edge, so its middle starts there.
_ZONES = """(cell) => {
  const b = cell.getBoundingClientRect(), edge = [], middle = [];
  const left = cell.closest('.list__task') ? 0 : 18;
  for (const dy of [-20, -6, 0, 6, 20]) {
    const y = b.top + b.height / 2 + dy;
    for (let x = Math.ceil(b.left) + 1; x < b.right - 1; x++) {
      const hit = document.elementFromPoint(x, y), at = x - b.left;
      const own = hit && cell.contains(hit) ? hit.closest('button') : null;
      const kind = hit?.closest('.list__handle') ? 'handle'
        : own ? (own.matches('.list__name') ? 'name' : own.className)
        : hit === cell ? 'between' : 'other ' + (hit?.className || hit?.tagName);
      const where = `${kind} at ${at | 0}, ${dy}`;
      if ((at < left || at > b.width - 18) && kind !== 'handle') edge.push(where);
      if (at > left + 1 && at < b.width - 19 && kind !== 'name') middle.push(where);
    }
  }
  const drawn = [...cell.querySelectorAll(':scope > button')]
    .filter((e) => e.getClientRects().length);
  for (const button of drawn) {  // and no box enters an edge
    const r = button.getBoundingClientRect();
    if ((left && r.left < b.left + 17.5) || r.right > b.right - 17.5)
      edge.push(`${button.className} box ${(r.left - b.left) | 0}-${(r.right - b.left) | 0}`);
  }
  const name = cell.querySelector(':scope > .list__name').getBoundingClientRect().width;
  return {edge, middle, width: Math.round(b.width), name: Math.round(name),
          drawn: drawn.map((e) => e.className)};
}"""

# An open menu's place against the name that opened it: under it (or above it, flipped), from
# its left edge (or kept inside the window).
_UNDER_NAME = """([menu, name]) => {
  const m = menu.getBoundingClientRect(), n = name.getBoundingClientRect();
  return {below: m.top >= n.bottom - 1 || m.bottom <= n.top + 1,
          left: Math.abs(m.left - n.left) <= 1 || m.right >= innerWidth - 9,
          menu: [m.left | 0, m.top | 0, m.right | 0], name: [n.left | 0, n.bottom | 0]};
}"""

# Scroll the view so a head cell shows whole, clear of the pinned task column.
_SHOW = """(cell) => {
  const v = document.querySelector('.view');
  v.scrollLeft = 0;
  const past = cell.getBoundingClientRect().right - v.getBoundingClientRect().right;
  v.scrollLeft = Math.max(0, past + 24);
}"""


def touch_drag(page: Page, at: tuple[float, float], dx: float) -> None:
    """A finger put down at `at`, moved `dx` px sideways in eight steps, and lifted."""
    cdp = page.context.new_cdp_session(page)
    x, y = at
    cdp.send("Input.dispatchTouchEvent", {"type": "touchStart", "touchPoints": [{"x": x, "y": y}]})
    for k in range(1, 9):
        point_ = {"x": x + dx * k / 8, "y": y}
        cdp.send("Input.dispatchTouchEvent", {"type": "touchMove", "touchPoints": [point_]})
    cdp.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})
    cdp.detach()


def point(locator) -> tuple[float, float]:
    box = locator.bounding_box()
    return box["x"] + box["width"] / 2, box["y"] + box["height"] / 2


def menu_of(page: Page, cell: Locator, sorts: list[str]) -> Locator:
    """With touch, tap a head cell's name, shown whole: its column's menu, open under it, having
    posted no sort (`sorts` gathers what the page posts)."""
    cell.evaluate(_SHOW)
    name = cell.locator(":scope > .list__name")
    n = len(sorts)
    page.touchscreen.tap(*point(name))
    menu = page.locator(f"#{name.get_attribute('popovertarget')}")
    menu.wait_for()
    assert menu.evaluate("(m) => m.matches(':popover-open')"), name.get_attribute("aria-label")
    menu.evaluate("(e) => Promise.all(e.getAnimations().map((a) => a.finished))")
    placed = page.evaluate(_UNDER_NAME, [menu.element_handle(), name.element_handle()])
    assert placed["below"] and placed["left"], placed
    settle(page)
    assert sorts[n:] == [], sorts[n:]
    return menu


def pick(page: Page, menu: Locator, words: str, sorts: list[str]) -> str:
    """Tap an open menu's item by its words: the one sort it posted, the menu closed."""
    n = len(sorts)
    with page.expect_request(lambda r: r.url.endswith("/view") and r.method == "POST"):
        menu.locator(".picker__item", has_text=words).tap()
    settle(page)
    page.evaluate(_TRANSITIONS)
    expect(page.locator(".pop:popover-open")).to_have_count(0)
    assert len(sorts) == n + 1, sorts[n:]
    return sorts[-1]


def press(page: Page, col: str, x: float = 0) -> tuple[float, float]:
    """Put the pointer down on a column's handle, scrolled just into the view at its right end
    if it is past it (never to the middle, under the pinned task column); where it is."""
    handle(page, col).evaluate(
        "(h) => { const v = document.querySelector('.view'); v.scrollLeft = 0;"
        " v.scrollLeft = Math.max(0, h.getBoundingClientRect().right"
        " - v.getBoundingClientRect().right + 24); }"
    )
    at = point(handle(page, col))
    page.mouse.move(*at)
    page.mouse.down()
    return at


def move(page: Page, at: tuple[float, float], dx: float, steps: int = 8) -> None:
    for step in range(1, steps + 1):
        page.mouse.move(at[0] + dx * step / steps, at[1])


def drag(page: Page, col: str, dx: float) -> None:
    """Drag a column's handle sideways by `dx` px with real pointer moves, and drop it."""
    at = press(page, col)
    move(page, at, dx)
    page.mouse.up()
    settle(page)


def set_to(page: Page, col: str, px: int) -> int:
    """Drag a column to `px` wide (within its bounds); what it measures."""
    drag(page, col, px - drawn(page)[col])
    return drawn(page)[col]


def clear_of_pin(page: Page, selector: str) -> int:
    """Focus the control after the target, scroll the list until the target lies under the
    pinned task column, and Shift+Tab back onto it: it lands wholly right of its line's
    pinned cell and takes a click at its centre. Answers how far under the pin it lay before
    (negative)."""
    target = page.locator(selector).first
    assert target.evaluate(_NEXT), selector
    target.evaluate(_UNDER)
    before = target.evaluate(_CLEAR)
    assert before["left"] < before["pin"], (selector, before)
    page.keyboard.press("Shift+Tab")
    after = target.evaluate(_CLEAR)
    assert after["focused"] and after["left"] >= after["pin"] and after["on"], (before, after)
    return before["left"] - before["pin"]


# Step 22 ---------------------------------------------------------------------------------

_WIDTH = re.compile(r"/p/\d+/view/width$")
_TICK = re.compile(r"/t/\d+/complete$")


def widths(browser: Browser, base: str, world: SimpleNamespace, shots: Path | None = None):
    """Each check prints as it passes; any failure raises."""

    def ok(name: str, what: str) -> None:
        print(f"  ok  {name}: {what}")

    m, url = world.made, f"/p/{world.table}"
    first, sixth = f"field:{m[COLUMNS[0]]}", f"field:{m[COLUMNS[5]]}"
    errors: list[str] = []
    posts: list[Request] = []

    def open_as(context: BrowserContext, who: str) -> Page:
        page = context.new_page()
        page.on("pageerror", lambda error: errors.append(str(error)))
        step10.sign_in(page, who)
        page.goto(url)
        settle(page)
        return page

    def sent(since: int) -> list[str]:
        settle(ada)
        return [r.post_data or "" for r in posts[since:]]

    oz = open_as(browser.new_context(base_url=base, viewport=DESK), "oz")
    oz_before = drawn(oz)
    ada = open_as(browser.new_context(base_url=base, viewport=DESK), "ada")
    ada.on("request", lambda r: posts.append(r) if _WIDTH.search(r.url) else None)
    start = drawn(ada)
    named = {"title", "assignee", "due", *(f"field:{m[c]}" for c in [*COLUMNS, NUMBER])}
    assert set(start) == named, start
    assert start == oz_before, (start, oz_before)
    wide, room = ada.evaluate(
        "() => { const v = document.querySelector('.view');"
        " return [v.scrollWidth, v.clientWidth]; }"
    )
    assert wide > room + 300, (wide, room)
    ok("handles", f"{len(start)} handles; {wide} px of columns in a {room} px view; {start}")

    # Focus clear of the pinned task column, at its default width (the chevrons' column showing):
    # Shift+Tab back onto a row's first field cell from under the pin lands right of it.
    under = clear_of_pin(ada, f"#task-{m[OTHERS[0]]} {_CELL}")
    ok("focus-default", f"a row's first field cell, {under} px under the pin, lands clear of it")
    ada.evaluate("() => { document.querySelector('.view').scrollLeft = 0; }")

    # A field's handle and the task column's: each column follows the pointer and keeps the
    # width where the drop is, in its head and its rows; one save a drag.
    n = len(posts)
    drag(ada, first, 60)
    got = drawn(ada)
    row = line(ada, f"#task-{m[OTHERS[0]]}")
    assert got[first] == start[first] + 60 == row["fieldW"], (start[first], got[first], row)
    drag(ada, "title", 120)
    got = drawn(ada)
    assert got["title"] == start["title"] + 120, (start["title"], got["title"])
    assert len(sent(n)) == 2, sent(n)
    ok(
        "drag",
        f"field {start[first]} → {got[first]} px (its row cell {row['fieldW']}), task column"
        f" {start['title']} → {got['title']} px; one save each",
    )

    # Past each bound, a drag stops there. The task column is drawn no wider than its view
    # less 80 px, so its handle stays on screen; what it saves is its bound.
    bounds, view = {}, ada.evaluate(_VIEW)
    for col, low, high in ((first, MIN, MAX), ("title", TASK_MIN, TASK_MAX)):
        drag(ada, col, -2000)
        bounds[(col, "low")] = drawn(ada)[col]
        n = len(posts)
        drag(ada, col, 2000)
        bounds[(col, "high")] = drawn(ada)[col]
        shown = min(high, view - 80) if col == "title" else high
        assert (bounds[(col, "low")], bounds[(col, "high")]) == (low, shown), (bounds, view)
        assert re.search(rf"(^|&)width={high}(&|$)", sent(n)[-1]), sent(n)
    ok("bounds", f"{bounds}, in a {view} px view; the highs saved as {MAX} and {TASK_MAX}")
    assert set_to(ada, first, STARTING) == STARTING

    # At a narrow desktop width, the task column Ada set to its bound keeps its handle in the
    # window.
    narrow = open_as(browser.new_context(base_url=base, viewport=NARROW), "ada")
    edge, inner = narrow.evaluate(
        "() => [document.querySelector('.list__handle[data-col=\"title\"]')"
        ".getBoundingClientRect().right, innerWidth]"
    )
    view = narrow.evaluate(_VIEW)
    title = drawn(narrow)["title"]
    assert edge <= inner and title == view - 80, (edge, inner, title, view)
    narrow.context.close()
    ok("capped", f"at {inner} px a stored {TASK_MAX} draws {title}; its handle ends at {edge:.0f}")

    # A click on a handle, without a move, saves nothing.
    n = len(posts)
    press(ada, first)
    ada.mouse.up()
    assert sent(n) == [], sent(n)
    ok("click", "a press and release on a handle sent nothing")

    # With a set task width, a subtask two levels down lines up with the head, and every line
    # still reaches the view's right edge.
    title = set_to(ada, "title", 400)
    ada.evaluate("() => { document.querySelector('.view').scrollLeft = 0; }")
    head = line(ada, ".list__head")
    deep = line(ada, f"#task-{m[GRANDCHILD]}")
    top = line(ada, f"#task-{m[PARENT]}")
    assert title == 400, title
    assert deep["pin"] == head["pin"] == top["pin"], (head, top, deep)
    for cell in ("due", "assignee", "field"):
        assert deep[cell] == head[cell], (cell, head, deep)
    ok(
        "subtasks",
        f"task column 400 px: pinned edge {head['pin']}, Due date {head['due']}, Assignee"
        f" {head['assignee']} and first field {head['field']} in the head and on the depth-2"
        " subtask alike",
    )

    # A list whose columns need less than the view, its task column at its narrowest: every
    # row still fills the view. A finger's width inside the view's right edge, each row takes
    # the pointer, its tint shows there, and its hairline runs to it.
    ada.goto(f"/p/{world.reading}")
    settle(ada)
    narrow = set_to(ada, "title", TASK_MIN)
    edge = ada.evaluate(
        "() => { const v = document.querySelector('.view'), s = getComputedStyle(v);"
        " return v.getBoundingClientRect().right - parseFloat(s.paddingRight); }"
    )
    rows = ada.locator(".list .task-row")
    tinted = []
    for i in range(rows.count()):
        row = rows.nth(i)
        box = row.bounding_box()
        ada.mouse.move(edge - 6, box["y"] + box["height"] / 2)
        ada.wait_for_function(
            "(r) => r.matches(':hover')"
            " && getComputedStyle(r).backgroundColor !== 'rgba(0, 0, 0, 0)'",
            arg=row.element_handle(),
        )
        tinted.append(
            row.evaluate(
                "(r) => { const s = getComputedStyle(r), b = r.getBoundingClientRect();"
                " return [b.right - parseFloat(s.paddingRight),"
                " s.backgroundImage.includes('gradient')]; }"
            )
        )
    assert narrow == TASK_MIN and len(tinted) >= 2, (narrow, tinted)
    assert all(abs(right - edge) < 1 and line for right, line in tinted), (edge, tinted)
    ok(
        "fills",
        f"a {narrow} px task column; {len(tinted)} rows tinted under the pointer 6 px inside the"
        f" view's edge ({edge:.0f}), their hairlines running to it",
    )
    ada.goto(url)
    settle(ada)

    # Oz's list, measured before Ada's first width and again now: the same.
    oz.reload()
    settle(oz)
    assert drawn(oz) == oz_before, (drawn(oz), oz_before)
    ok("others", f"Oz's columns unchanged: {oz_before['title']} px task column, the rest as drawn")

    # Kept on the server: after a reload, and in a second browser signed in afresh.
    mine = drawn(ada)
    ada.reload()
    settle(ada)
    assert drawn(ada) == mine, (drawn(ada), mine)
    again = open_as(browser.new_context(base_url=base, viewport=DESK), "ada")
    assert drawn(again) == mine, (drawn(again), mine)
    again.context.close()
    ok("kept", f"after a reload and in a second browser: {mine['title']} px task column")
    if shots is not None:
        ada.mouse.move(*point(handle(ada, first)))  # its line shows; nothing scrolls
        shoot(ada, shots, "widths-desk-light")

    # The same at a set width: a row's first field cell, a depth-2 subtask's, the Assignee
    # handle and the first field's in the head; then a row's again with the pane open.
    unders = []
    for name, selector in (
        ("row", f"#task-{m[OTHERS[0]]} {_CELL}"),
        ("subtask", f"#task-{m[GRANDCHILD]} {_CELL}"),
        ("Assignee handle", '.list__head .list__handle[data-col="assignee"]'),
        ("field handle", f'.list__head .list__handle[data-col="{first}"]'),
    ):
        unders.append(f"{name} {clear_of_pin(ada, selector)}")
    ada.locator(f"#task-{m[OTHERS[1]]} .task-row__open").click()
    ada.locator(f"#pane [data-task-id='{m[OTHERS[1]]}']").first.wait_for()
    settle(ada)
    ada.evaluate(_TRANSITIONS)  # the pane's way in, and the swap's
    unders.append(f"row, the pane open {clear_of_pin(ada, f'#task-{m[OTHERS[0]]} {_CELL}')}")
    ada.goto(url)
    settle(ada)
    ok(
        "focus",
        f"task column {mine['title']} px; each lands clear from under the pin: "
        + "; ".join(unders)
        + " px",
    )

    # The arrow keys, on a focused handle: 16 px a press, 64 with Shift, one save a press.
    n = len(posts)
    before = drawn(ada)[first]
    handle(ada, first).focus()
    for _ in range(3):
        ada.keyboard.press("ArrowRight")
    settle(ada)
    after_right = drawn(ada)[first]
    ada.keyboard.press("Shift+ArrowLeft")
    settle(ada)
    after_left = drawn(ada)[first]
    assert (after_right - before, after_left - after_right) == (48, -64), (
        before,
        after_right,
        after_left,
    )
    assert len(sent(n)) == 4, sent(n)
    assert handle(ada, first).get_attribute("aria-valuenow") == str(after_left)
    ok("keys", f"{before} → {after_right} → {after_left} px; four saves; aria-valuenow follows")

    # Held widths: a tick's answer held past a drag's start and released mid-drag, then one held
    # past the drop, then the width's own save held behind a later tick: what the list shows at
    # each morph is the width the page set, and each delayed answer landed.
    ada.evaluate(_AT_MORPH)

    def ticked(title: str) -> bool:
        return ada.locator(f"#task-{m[title]}:not(.is-done)").count() == 0

    held = Held(ada, _TICK)
    ada.locator(f"#task-{m[OTHERS[0]]} .tick").click()
    held.wait()
    at = press(ada, first)
    move(ada, at, 40)
    mid = drawn(ada)[first]
    held.release()
    ada.wait_for_function("() => window.atMorph.length >= 1")
    at_morph = ada.evaluate("() => window.atMorph[0]")[first]
    move(ada, (at[0] + 40, at[1]), 24)
    ada.mouse.up()
    settle(ada)
    mid_case = (mid, at_morph, drawn(ada)[first])
    assert at_morph == mid and mid_case[2] == mid + 24 and ticked(OTHERS[0]), mid_case

    morphs = ada.evaluate("() => window.atMorph.length")
    held = Held(ada, _TICK)
    ada.locator(f"#task-{m[OTHERS[1]]} .tick").click()
    held.wait()
    at = press(ada, first)
    move(ada, at, -32)
    ada.mouse.up()
    dropped = drawn(ada)[first]
    held.release()
    settle(ada)
    seen = ada.evaluate("(k) => window.atMorph.slice(k)", morphs)
    assert seen and all(s[first] == dropped for s in seen) and ticked(OTHERS[1]), (dropped, seen)
    assert drawn(ada)[first] == dropped

    morphs = ada.evaluate("() => window.atMorph.length")
    held = Held(ada, _WIDTH)
    at = press(ada, first)
    move(ada, at, 56)
    ada.mouse.up()
    held.wait()
    saved = drawn(ada)[first]
    ada.locator(f"#task-{m[OTHERS[2]]} .tick").click()
    held.release()
    settle(ada)
    seen_too = ada.evaluate("(k) => window.atMorph.slice(k)", morphs)
    assert len(seen_too) >= 2, seen_too
    assert all(s[first] == saved for s in seen_too) and ticked(OTHERS[2]), (saved, seen_too)
    ok(
        "held",
        f"mid-drag morph showed {at_morph} px (set {mid}); after the drop {len(seen)} morph(s)"
        f" showed {dropped}; behind a held save {len(seen_too)} morphs showed {saved}; every"
        " tick landed",
    )

    # A save that fails lets its width go: answered with a refusal, then lost on the way (the
    # network drops it). The column keeps the dragged width until the next redraw, which draws
    # the stored one: nothing stays held.
    failed = []
    for how, title in (("refused", GRANDCHILD), ("dropped", CHILD)):
        stored = drawn(ada)[first]

        def fail(route, how=how) -> None:
            if how == "refused":
                route.fulfill(status=400, body="width: refused on purpose.")
            else:
                route.abort()

        ada.route(_WIDTH, fail)
        with step10.expect_refusal(400, offline=True):
            drag(ada, first, 40)
            dragged = drawn(ada)[first]
            ada.unroute(_WIDTH, fail)
            ada.locator(f"#task-{m[title]} .tick").click()
            settle(ada)
        after = drawn(ada)[first]
        assert dragged == stored + 40 and after == stored and ticked(title), (
            how,
            stored,
            dragged,
            after,
        )
        failed.append(f"{how}: {stored} → {dragged} → {after}")
    ok("released", "a failed save, then the next redraw: " + "; ".join(failed) + " px")

    # The narrow view's rule yields to a set width: forced on (the view capped at 680 px), an
    # unset Due date measures 84 px, a set Assignee 200, and Due stays 84.
    cap = ada.add_style_tag(content=".view { max-width: 680px; }")
    ada.wait_for_function(
        "() => { const h = document.querySelector('.list__handle[data-col=\"due\"]').parentElement;"
        " return Math.round(h.getBoundingClientRect().width) === 84; }"
    )
    due = drawn(ada)["due"]
    assignee = set_to(ada, "assignee", 200)
    due_after = drawn(ada)["due"]
    assert (due, assignee, due_after) == (84, 200, 84), (due, assignee, due_after)
    cap.evaluate("(e) => e.remove()")
    settle(ada)
    ok(
        "narrow",
        f"in a 680 px view: Due {due} px unset, Assignee set to {assignee}, Due {due_after}",
    )

    # Ada makes her widths the project's; a double-click puts a column back to the project's
    # width, and one the project has none for to its starting width. One save each.
    choose(ada, "Make this the project's view")
    settle(ada)
    project = drawn(ada)
    oz.reload()
    settle(oz)
    assert drawn(oz) == project, (drawn(oz), project)
    resets = []
    for col, fallback in (("title", project["title"]), (sixth, STARTING)):
        assert col == "title" or project[col] == STARTING, project
        handle(ada, col).focus()
        ada.keyboard.press("Shift+ArrowRight")
        settle(ada)
        own = drawn(ada)[col]
        assert own not in (project[col], STARTING), (col, own)
        n = len(posts)
        handle(ada, col).dblclick()
        settle(ada)
        back = drawn(ada)[col]
        assert own != back == fallback, (col, own, back, fallback)
        bodies = sent(n)
        assert len(bodies) == 1 and re.search(r"(^|&)width=(&|$)", bodies[0]), bodies
        resets.append(f"{col} {own} → {back}")
    ok("reset-one", "; ".join(resets) + " (the project's, then the starting width)")

    # With touch, at 1024 px, every kind of column at its narrowest (Assignee, Due date, a text
    # field, a number field) and the task column as drawn, for an editor and for a viewer: each
    # edge's 18 px (the task column's right edge only) reaches the
    # column's handle and nothing else, and the middle is one target, the column's name. A tap
    # on it opens the column's menu under it and sorts nothing; the menu sorts either way and
    # clears the sort, ticks the sort it shows, and holds an editor's field actions in a field's
    # column, none for a viewer. A finger dragged from the handle's line widens the column and
    # opens no menu.
    kinds = {
        "Task name": "title",
        "Assignee": "assignee",
        "Due date": "due",
        "text": first,
        "number": f"field:{m[NUMBER]}",
    }
    for page in (ada, oz):
        for col in kinds.values():
            if col != "title":
                assert set_to(page, col, MIN) == MIN, (col, drawn(page)[col])
    zones, drags = [], []
    by_cdp = engine.only("chromium", "touch drag", "its touches are CDP's, which only Chromium has")
    for who, desk_page in (("ada", ada), ("oz", oz)):
        page = open_as(browser.new_context(base_url=base, viewport=NARROW, has_touch=True), who)
        assert page.evaluate("matchMedia('(pointer: coarse)').matches")
        sorts: list[str] = []
        page.on("request", partial(gather_sorts, sorts))
        for kind, col in kinds.items():
            cell = handle(page, col).locator("xpath=..")
            if col == "title":  # its handle is the pinned cell's; its name has a cell of its own
                cell = cell.locator(":scope > .list__col")
            cell.evaluate(_SHOW)
            got = cell.evaluate(_ZONES)
            assert not got["edge"] and not got["middle"], (who, kind, got)
            zone = got["width"] - (18 if col == "title" else 2 * 18)
            assert got["drawn"] == ["list__name"] and got["name"] >= zone - 1, (who, kind, got)
            assert col == "title" or got["width"] == MIN, (who, kind, got)
            zones.append(f"{who} {kind} {got['name']}")
            menu = menu_of(page, cell, sorts)
            items = [" ".join(t.split()) for t in menu.locator(".picker__item").all_inner_texts()]
            field = col.startswith("field:")
            assert items[:2] == ["Sort ascending", "Sort descending"], (who, kind, items)
            assert (who == "ada" and field) == ("Remove from project" in items), (who, kind, items)
            assert pick(page, menu, "Sort descending", sorts) == f"{col}:desc", (who, kind, sorts)
            name = cell.locator(":scope > .list__name")
            assert "↓" in name.inner_text(), (who, kind, name.inner_text())
            menu = menu_of(page, cell, sorts)
            ticked = menu.locator(".picker__item.is-on").all_inner_texts()
            assert [t.strip() for t in ticked] == ["Sort descending"], (who, kind, ticked)
            assert pick(page, menu, "Clear sort", sorts) == "manual", (who, kind, sorts)
            if not by_cdp:
                continue
            cell.evaluate(_SHOW)  # the redraws put the view back at its left end
            before = drawn(page)[col]
            touch_drag(page, point(handle(page, col)), 48)
            settle(page)
            widened = drawn(page)[col]
            assert widened == before + 48 and page.locator(".pop:popover-open").count() == 0, (
                who,
                kind,
                widened,
            )
            drags.append(f"{before} → {widened}")
        page.context.close()
        assert drawn(desk_page) != {}  # the desk page still draws its handles
    ok(
        "touch",
        f"at {MIN} px (the task column as drawn), each edge's 18 px a handle's alone and the"
        f" middle one name:"
        f" {', '.join(zones)} px, each opening its menu by a tap, sorting nothing until a pick"
        f" (descending, then clear); the field actions for the editor alone;"
        f" touch drags from the handle's line each widened by 48 px: {', '.join(drags)}",
    )

    # On a phone: no handles, and Ada's list, with widths of her own, draws Oz's boxes.
    handle(ada, first).focus()
    ada.keyboard.press("Shift+ArrowRight")
    settle(ada)
    boxes = (
        "() => [...document.querySelectorAll('.list .task-row')].map((r) => {"
        " const b = r.getBoundingClientRect(); return [r.id, b.x, b.width, b.height]; })"
    )
    small: dict[str, list] = {}
    for who in ("ada", "oz"):
        page = open_as(phone(browser, base), who)
        assert page.locator(".list__handle:visible").count() == 0
        small[who] = page.evaluate(boxes)
        page.context.close()
    assert small["ada"] and small["ada"] == small["oz"], small
    ok("phone", f"375 px: no handle; Ada's {len(small['ada'])} rows drawn as Oz's")

    if shots is not None:
        dark = open_as(
            browser.new_context(base_url=base, viewport=DESK, color_scheme="dark"), "ada"
        )
        dark.mouse.move(*point(handle(dark, "title")))  # its line shows; nothing scrolls
        shoot(dark, shots, "widths-desk-dark")
        dark.context.close()
        ok("shots", f"in {shots}")
    for page in (ada, oz):
        page.context.close()
    assert not errors, errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--port", type=int, default=PORT)
    parser.add_argument("--shots", type=Path, default=None, help="save screenshots here")
    parser.add_argument("--headed", action="store_true", help="show the browser")
    args = parser.parse_args()
    if args.shots:
        args.shots.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="cairn-widths-") as scratch:
        data = Path(scratch) / "data"
        world = seed(data)
        with step10.serve(data, args.port) as base, sync_playwright() as playwright:
            browser = engine.launch(playwright, args.headed)
            step10.watch(browser)
            try:
                print(f"column widths at {DESK['width']} and 375 px against {base}")
                with engine.no_workers():
                    widths(browser, base, world, args.shots)
            finally:
                browser.close()
    if logged := step10.taken():
        print(f"column widths FAILED: the console logged {logged}")
        return 1
    print("column widths passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
