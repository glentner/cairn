"""Smoke step 14: sorting a project's list, in a real headless browser, at desktop and phone
widths.

    uv run python -m tests.browser.sorting                 # the step; prints each check
    uv run python -m tests.browser.sorting --shots DIR     # and the PR's screenshots into DIR

It seeds a fresh data directory like step 10 (`step10.seed`: Ada, an admin who owns the Spring
Workshop, and Bo, who only sees it; the workshop's Program reads, dragged, call, keynote,
schedule, and by due date call, schedule, keynote), adds a project with a long name and two
fields with names as long as a field's name can be, a number (its name drawn at the end of its
column) right after the due date and a text (drawn at the start), serves Cairn on 127.0.0.1
(port 8794 unless --port), and drives Chromium at 1440 by 960 and at 375 by 812 with touch.
Grips are counted in the DOM, not by sight: they are transparent until hovered.

Sorted, Ada's rows keep their grips: a drag within the Program posts nothing and changes
nothing, a drag to the bottom of the Venue moves the row there and draws it in its sorted place,
and on a phone a finger drags it back the same way (step 25's touches).

On the long-named project it also checks, for Ada (an editor) and Bo (who only sees it), that
every column name takes a real click at its centre and posts its own sort at 1440 and 800 px
with a mouse, and at 1024 px with touch a tap there opens its own column's menu, posting
nothing, whose "Sort ascending" posts its sort; that each name stays inside its column; and that
every ↑ and ↓ in the sort menu is inside the open menu and is what a tap at its centre reaches,
at 1440, 393 and 375 px. A third project's fields have names of one to four letters, of both
alignments, the last a person: there the same head checks run with touch at 1440, 1024 and 800
px, and a number's name sits at its column's end. A value picker opened from the last column, by
the window's right edge (that person, and a fourth project's select), keeps its own width and
its 8 px from the edge, and stays put as the page scrolls, at 1440 and 1024 px.

With --shots it photographs the sectioned workshop sorted by due date at both widths, light
and dark (`sort-desk-light`, `sort-desk-dark`, `sort-phone-light`, `sort-phone-dark`).

The pieces (`seed`, `sorting`) are importable, for the full smoke to run as its step 14.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import tempfile
from functools import partial
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import parse_qs

from playwright.sync_api import Browser, BrowserContext, Page, Request, expect, sync_playwright

from cairn.db import Database, fields, projects, sections, tasks, users
from tests.browser import engine, step10
from tests.browser.waits import settle, still

PORT = 8794
DESK = {"width": 1440, "height": 960}
PHONE = {"width": 375, "height": 812}

CALL, KEYNOTE, SCHEDULE = (
    "Draft the call for papers",
    "Invite the keynote speaker",
    "Build the session schedule",
)
PROGRAM_MANUAL = [CALL, KEYNOTE, SCHEDULE]
PROGRAM_DUE = [CALL, SCHEDULE, KEYNOTE]
PROGRAM_DUE_DESC = [SCHEDULE, CALL, KEYNOTE]
PROGRAM_TITLE = [SCHEDULE, CALL, KEYNOTE]  # Build, Draft, Invite
COFFEE = "Order coffee and pastries"
HALL = "Book the lecture hall"

LONG_PROJECT = "The Northern Regional Workshop on Collaborative Methods for Field Research"
LONG_FIELD = "Estimated travel budget for each invited speaker, in dollars"  # a number
LONG_TEXT = "Notes from the venue coordinator on access, parking and food"
# Widths that draw the list's head: with a mouse, and a tablet's touch.
WIDE = ((1440, False), (800, False), (1024, True))
PHONES = ({"width": 393, "height": 852}, PHONE)
SIZES = "1440, 1024, 800, 393 and 375"
LONG_MANUAL = ["Charter the coaches", "Reserve the guest rooms", "Print the field guides"]
LONG_DUE = ["Print the field guides", "Charter the coaches", "Reserve the guest rooms"]
LONG_DUE_DESC = LONG_DUE[::-1]
# Names of one to four letters, of both alignments: a number's name is drawn at its column's
# end, every other at its start. The last column is a person, whose picker opens by the window's
# right edge and lists someone with a long name.
SHORT_PROJECT = "Coach hire"
SHORT_FIELDS = (
    ("number", "I"),
    ("text", "Id"),
    ("number", "No."),
    ("single_select", "Tags"),
    ("person", "By"),
)
LONG_PERSON = "Cyprian Maximilian Wolfgang-Montgomery Example"
# A select as a project's only column, so its last. Its choices are short, so its column is
# narrow and its picker (wider than any short choice) has less room than it needs by the edge.
EDGE_PROJECT = "Venue contract"
EDGE_FIELD = "Kind"
EDGE_CHOICES = ("A", "Signed")


def seed(data: Path) -> SimpleNamespace:
    """Step 10's people and projects, and Ada's long-named project: one section whose manual,
    due-date and budget orders all differ, and two fields with the longest names a field takes,
    a number right after the due date, then a text. Then a project whose fields have the
    shortest names, the last a person; one whose only field is a narrow select; and
    someone with a long name, for the person's picker."""
    assert len(LONG_FIELD) == len(LONG_TEXT) == fields.NAME_MAX
    assert all(1 <= len(name) <= 4 for _, name in SHORT_FIELDS)
    world = step10.seed(data)
    with Database(data / "cairn.db") as db, db.write() as conn:
        far = projects.create(
            conn, name=LONG_PROJECT, owner_id=world.ada, visibility="public", colour="sky"
        )
        logistics = sections.create(conn, far, "Logistics")
        budget = fields.create(
            conn, name=LONG_FIELD, type="number", created_by=world.ada, settings={"unit": "$"}
        )
        fields.add_column(conn, far, budget)
        notes = fields.create(conn, name=LONG_TEXT, type="text", created_by=world.ada)
        fields.add_column(conn, far, notes)
        dues = ("2026-12-09", "2026-12-15", "2026-12-02")
        money = ("400", "2600", "1800")
        for title, due, amount in zip(LONG_MANUAL, dues, money, strict=True):
            made = tasks.create(
                conn, title=title, created_by=world.ada, project_id=far, section_id=logistics
            )
            tasks.update(conn, made, {"due_date": due})
            fields.set_value(conn, made, fields.get(conn, budget), amount)
        users.create(
            conn,
            username="cyprian",
            display_name=LONG_PERSON,
            email="cyprian@example.org",
            password_hash="not a password",
        )
        short = projects.create(
            conn, name=SHORT_PROJECT, owner_id=world.ada, visibility="public", colour="mint"
        )
        for kind, name in SHORT_FIELDS:
            fields.add_column(
                conn, short, fields.create(conn, name=name, type=kind, created_by=world.ada)
            )
        for title in ("Book the coaches", "Confirm the drivers"):
            tasks.create(conn, title=title, created_by=world.ada, project_id=short)
        edge = projects.create(
            conn, name=EDGE_PROJECT, owner_id=world.ada, visibility="public", colour="lilac"
        )
        kind = fields.create(conn, name=EDGE_FIELD, type="single_select", created_by=world.ada)
        for label in EDGE_CHOICES:
            fields.add_option(conn, kind, label, "sky")
        fields.add_column(conn, edge, kind)
        tasks.create(conn, title="Sign the venue contract", created_by=world.ada, project_id=edge)
    world.far = far
    world.short = short
    world.edge = edge
    return world


# Helpers ---------------------------------------------------------------------------------


# The titles of the rows in a section named so (an editor's input, a viewer's heading), or in
# the whole list when no name is given.
_TITLES = """(name) => {
  const text = (e) => (e.value ?? e.textContent).trim();
  const named = (s) => {
    const n = s.querySelector('.section__name, .section__title');
    return n && text(n) === name;
  };
  const scope = name === null ? document : [...document.querySelectorAll('.section')].find(named);
  return scope ? [...scope.querySelectorAll('.task-row .task-row__title')].map(text) : null;
}"""


def titles(page: Page, section: str | None = None) -> list[str]:
    """The list's rows by title, top to bottom: all of them, or one section's."""
    return page.evaluate(_TITLES, section)


def control(page: Page):
    return page.locator(".view__header .view-sort")


def choose(page: Page, item: str, tap: bool = False, look=None) -> None:
    """Open the sort control and pick one of its items by its words (from the manual order, a
    key's direction button, as "Due date, descending"); `look` sees the open menu first."""
    opener = control(page)
    opener.tap() if tap else opener.click()
    menu = page.locator(".pop:popover-open")
    expect(menu).to_have_count(1)
    if look is not None:
        look(menu)
    button = menu.get_by_role("button", name=item, exact=True)
    with page.expect_response(lambda r: "/view" in r.url and r.request.method == "POST") as got:
        button.tap() if tap else button.click()
    assert got.value.ok, got.value.status
    settle(page)


def grips(page: Page) -> int:
    return page.locator(".task-row__grip").count()


def no_sortable_rows(page: Page) -> bool:
    return page.evaluate("[...document.querySelectorAll('.rows')].every((el) => !Sortable.get(el))")


def rows_keep_no_order(page: Page) -> bool:
    """Every list of rows has a Sortable that takes a row from another and doesn't reorder."""
    return page.evaluate(
        "[...document.querySelectorAll('.rows')]"
        ".every((el) => Sortable.get(el)?.option('sort') === false)"
    )


def arrows(page: Page) -> list[tuple[str, str]]:
    """The head's sorted columns: (name, arrow)."""
    return page.locator(".list__sort.is-sorted").evaluate_all(
        "els => els.map((e) => [e.textContent.replace(/[↑↓]/g, '').trim(),"
        " e.querySelector('.list__arrow')?.textContent ?? ''])"
    )


def desk(browser: Browser, base: str, viewport=DESK, **options) -> BrowserContext:
    return browser.new_context(base_url=base, viewport=viewport, **options)


def phone(browser: Browser, base: str, viewport=PHONE, **options) -> BrowserContext:
    return browser.new_context(
        base_url=base,
        viewport=viewport,
        device_scale_factor=2,
        is_mobile=True,
        has_touch=True,
        user_agent=step10.IPHONE,
        **options,
    )


def shoot(page: Page, shots: Path | None, name: str) -> None:
    if shots is not None:
        page.wait_for_timeout(300)
        page.screenshot(path=str(shots / f"{name}.png"))


# Long names ------------------------------------------------------------------------------

# Each column of the list's head: its grid track (from the head's resolved columns, in
# viewport px), the tracks beside it, and the boxes of the buttons drawn in it; and every point
# of the head's row, a pixel apart at five heights, that a tap or a click on would reach a
# button of another column than the one whose track holds it (a touch ring included); and
# whether each field column's name is cut short. Only what is drawn counts: by touch a name
# opens its menu and the sort button and the chevron are not drawn; with a mouse, the reverse.
_HEAD = """() => {
  const drawn = (e) => e.getClientRects().length > 0;
  const head = document.querySelector('.list__head');
  const style = getComputedStyle(head);
  const gap = parseFloat(style.columnGap);
  const row = head.getBoundingClientRect();
  let x = row.left + head.clientLeft + parseFloat(style.paddingLeft);
  // Line names (`[task-end]`) aren't tracks.
  const widths = style.gridTemplateColumns.split(' ').filter((w) => !w.startsWith('['));
  const tracks = widths.map((width) => {
    const track = [x, x + parseFloat(width)];
    x = track[1] + gap;
    return track;
  });
  // A cell drawn as nothing (the chevrons' column, in a list with no subtasks) holds no track,
  // and nor does the task column's resize handle, placed on its edge.
  // The task column's cells sit in its wrapper, a subgrid on the head's own tracks.
  const items = [...head.children]
    .flatMap((el) => (el.classList.contains('list__task') ? [...el.children] : [el]))
    .filter((el) => getComputedStyle(el).display !== 'none' && !el.matches('.list__handle'));
  if (items.length !== tracks.length) return {tracks: tracks.length, items: items.length};
  const stolen = [];
  for (const dy of [-16, -8, 0, 8, 16]) {
    const y = row.top + row.height / 2 + dy;
    tracks.forEach(([from, to], i) => {
      for (let px = Math.ceil(from); px < to; px++) {
        if (px < 0 || px >= innerWidth) continue;
        const hit = document.elementFromPoint(px, y)?.closest('button');
        const owner = hit ? items.findIndex((item) => item.contains(hit)) : -1;
        if (owner !== -1 && owner !== i) stolen.push(`${hit.getAttribute('aria-label')} at ${px}`);
      }
    });
  }
  const columns = items.map((item, i) => ({
    track: tracks[i],
    before: i > 0 ? tracks[i - 1][1] : -Infinity,
    after: i + 1 < tracks.length ? tracks[i + 1][0] : Infinity,
    buttons: [...item.querySelectorAll(':scope > button')].filter(drawn).map((b) => {
      const r = b.getBoundingClientRect();
      return {name: b.getAttribute('aria-label'), left: r.left, right: r.right};
    }),
  })).filter((column) => column.buttons.length);
  const cut = [...head.querySelectorAll(':scope > .list__col[class*="list__col--"]')].map((c) => {
    const text = [...c.querySelectorAll(':scope > button')].find(drawn).firstElementChild;
    return text.scrollWidth > text.clientWidth;
  });
  return {columns, stolen, cut};
}"""


# The kinds of button the head draws (by its first class).
_DRAWN_IN_HEAD = """() => [...document.querySelectorAll('.list__head button')]
  .filter((e) => e.getClientRects().length).map((e) => e.classList[0])"""


def heads_take_their_own_clicks(page: Page, fields_shown: int, touch: bool = False) -> int:
    """A real click at the centre of each column name posts that column's sort, whatever is
    drawn beside it. With touch, a tap there opens that column's menu and posts nothing, and its
    "Sort ascending" posts the column's sort. Answers how many were pressed."""
    heads = page.locator(".list__head .list__sort")
    count = heads.count()
    assert count == 3 + fields_shown, count  # the three built-in columns and the fields
    drawn = set(page.evaluate(_DRAWN_IN_HEAD))
    not_drawn = {"list__sort", "list__col-btn"} if touch else {"list__name"}
    assert not drawn & not_drawn, f"drawn {'by touch' if touch else 'with a mouse'}: {drawn}"
    posted: list[str] = []
    listener = partial(gather_sorts, posted)
    page.on("request", listener)
    wrong = []
    for i in range(count):
        head = heads.nth(i)
        meant, name = json.loads(head.get_attribute("hx-vals"))["sort"], head_name(head)
        pressed = head.locator("xpath=..").locator(":scope > .list__name") if touch else head
        pressed.scroll_into_view_if_needed()
        box = pressed.bounding_box()
        x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
        if touch:
            page.touchscreen.tap(x, y)
            menu = page.locator(".pop:popover-open")
            expect(menu).to_have_count(1)
            settle(page)
            opened = menu.get_attribute("id")
            if opened != pressed.get_attribute("popovertarget") or posted:
                wrong.append(f"{name}: a tap at its centre opened {opened}, posted {posted}")
            meant = meant.rsplit(":", 1)[0] + ":asc"
            item = menu.locator(".picker__item", has_text="Sort ascending")
            with page.expect_request(lambda r: r.url.endswith("/view") and r.method == "POST"):
                item.tap()
        else:
            with page.expect_request(lambda r: r.url.endswith("/view") and r.method == "POST"):
                page.mouse.click(x, y)
        settle(page)
        if posted != [meant]:
            wrong.append(f"{name}: a {'tap' if touch else 'click'} at its centre posted {posted}")
        posted.clear()
    page.remove_listener("request", listener)
    assert not wrong, wrong
    return count


def gather_sorts(sorts: list[str], request: Request) -> None:
    """A request listener's body: the sort each POST to a view route sends."""
    if request.method == "POST" and request.url.endswith("/view"):
        sorts.append(parse_qs(request.post_data or "").get("sort", [""])[0])


def head_name(head) -> str:
    return (head.get_attribute("aria-label") or "").removeprefix("Sort by ").split(",")[0]


def heads_stay_in_their_columns(page: Page, long: bool = True) -> None:
    """No button in the head reaches into another column's track, and no point of a column's
    track reaches another column's button: a long name ends in an ellipsis inside its own, and
    a short one is drawn whole. A number's name sits at its column's end. Measured with the
    list scrolled back to its left edge: scrolled sideways, the task column is pinned over the
    others on purpose."""
    page.evaluate(
        "() => new Promise((done) => { document.querySelector('.view').scrollLeft = 0;"
        " requestAnimationFrame(() => requestAnimationFrame(done)); })"
    )
    head = page.evaluate(_HEAD)
    assert head.get("columns"), head
    columns = head["columns"]
    out = [
        f"{b['name']}: {b['left']:.0f}-{b['right']:.0f} px, its column "
        f"{c['track'][0]:.0f}-{c['track'][1]:.0f} px"
        for c in columns
        for b in c["buttons"]
        if b["left"] < c["before"] - 0.5 or b["right"] > c["after"] + 0.5
    ]
    if head["stolen"]:
        out.append(f"{len(head['stolen'])} points of other columns: {head['stolen'][:4]}")
    assert not out, out
    cut = head["cut"]
    if long:
        assert len(cut) == 2 and all(cut), f"a long column name isn't cut short: {cut}"
    else:
        assert len(cut) == len(SHORT_FIELDS) and not any(cut), f"a short name is cut: {cut}"
    numbers_end_at_their_column_end(page)


# Each number column of the head: where its name (and its arrow) ends inside its sort button,
# and where the last button drawn in the column ends, against the end of its grid track.
_NUMBERS = """() => {
  const head = document.querySelector('.list__head');
  const style = getComputedStyle(head);
  const gap = parseFloat(style.columnGap);
  let x = head.getBoundingClientRect().left + head.clientLeft + parseFloat(style.paddingLeft);
  const widths = style.gridTemplateColumns.split(' ').filter((w) => !w.startsWith('['));
  const ends = widths.map((width) => {
    x += parseFloat(width) + gap;
    return x - gap;
  });
  // As in the head probe: a cell drawn as nothing holds no track, the task column's cells count.
  return [...head.children]
    .flatMap((el) => (el.classList.contains('list__task') ? [...el.children] : [el]))
    .filter((el) => getComputedStyle(el).display !== 'none' && !el.matches('.list__handle'))
    .map((item, i) => [item, ends[i]])
    .filter(([item]) => item.classList.contains('list__col--number'))
    .map(([item, end]) => {
      const buttons = [...item.querySelectorAll(':scope > button')]
        .filter((e) => e.getClientRects().length);
      const sort = buttons[0];
      const s = getComputedStyle(sort);
      const box = sort.getBoundingClientRect();
      const inner = box.right - parseFloat(s.paddingRight) - parseFloat(s.borderRightWidth);
      const drawn = Math.max(...[...sort.children].map((c) => c.getBoundingClientRect().right));
      const last = buttons[buttons.length - 1].getBoundingClientRect();
      return {name: sort.getAttribute('aria-label'), slack: inner - drawn, short: end - last.right};
    });
}"""


def numbers_end_at_their_column_end(page: Page) -> None:
    """A number column's name is drawn at its column's end, over its values, with a mouse or
    with touch: it ends where its button's content ends, and the column's last button drawn (with
    a mouse, the chevron for an editor, else the sort button; by touch, the name) ends at its
    track's end; with touch, where the handle's 18 px zone at that end begins (cairn.css)."""
    numbers = page.evaluate(_NUMBERS)
    assert numbers, "no number column in the head"
    reach = 18 if page.evaluate("matchMedia('(pointer: coarse)').matches") else 0
    off = [
        f"{n['name']}: {n['slack']:.1f} px short of its button's end, its column "
        f"{n['short']:.1f} px short of the track's end"
        for n in numbers
        if n["slack"] > 1 or abs(n["short"] - reach) > 1
    ]
    assert not off, off


# Every ↑ and ↓ of the sort menu, measured inside the open menu's visible box, and what a tap at
# its centre reaches. `scrollTop` is set by the caller; nothing here scrolls.
_DIRECTIONS = """(menu) => {
  const box = menu.getBoundingClientRect();
  const top = box.top + menu.clientTop, left = box.left + menu.clientLeft;
  const inner = {left, top, right: left + menu.clientWidth, bottom: top + menu.clientHeight};
  return [...menu.querySelectorAll('.picker__row')].map((row) => {
    const r = row.getBoundingClientRect();
    const label = row.querySelector('.picker__label');
    return {
      name: label.textContent.trim(),
      cut: label.scrollWidth > label.clientWidth,
      shown: r.top >= inner.top - 0.5 && r.bottom <= inner.bottom + 0.5,
      below: r.bottom - inner.bottom,
      buttons: [...row.querySelectorAll('.picker__dir')].map((d) => {
        const b = d.getBoundingClientRect();
        const hit = document.elementFromPoint(b.left + b.width / 2, b.top + b.height / 2);
        return {
          name: d.getAttribute('aria-label'),
          inside: b.left >= inner.left - 0.5 && b.right <= inner.right + 0.5
            && b.right <= innerWidth && b.left >= 0,
          hit: hit === d,
        };
      }),
    };
  });
}"""


def chooser_buttons_in_the_menu(menu) -> int:
    """Every key's ↑ and ↓ in the open sort menu lies inside the menu's visible box and is what
    a tap at its centre reaches, with a long name cut short instead. The menu is read as it
    opens, with no scrolling; a row below its fold is then brought up by scrolling the menu
    down, never sideways. Answers how many buttons were reached."""
    still(menu.page)
    sideways = menu.evaluate("(m) => m.scrollWidth - m.clientWidth")
    rows = menu.evaluate(_DIRECTIONS)
    assert len(rows) == 7 + 2, [r["name"] for r in rows]  # the built-in sorts and two fields
    seen = {r["name"]: r for r in rows if r["shown"]}
    assert seen, "no row shows as the menu opens"
    for name in [r["name"] for r in rows if r["name"] not in seen]:
        below = next(r for r in menu.evaluate(_DIRECTIONS) if r["name"] == name)["below"]
        menu.evaluate(f"(m) => {{ m.scrollTop += {below + 1}; }}")
        seen[name] = next(r for r in menu.evaluate(_DIRECTIONS) if r["name"] == name)
        assert seen[name]["shown"], seen[name]
    assert menu.evaluate("(m) => m.scrollLeft") == 0
    bad = [
        f"{b['name']}: {'inside' if b['inside'] else 'outside the menu'}, "
        f"{'reached' if b['hit'] else 'not reached'} at its centre"
        for r in seen.values()
        for b in r["buttons"]
        if not (b["inside"] and b["hit"])
    ]
    bad += [f"{n!r} isn't cut short" for n in (LONG_FIELD, LONG_TEXT) if not seen[n]["cut"]]
    if sideways > 0:
        bad.append(f"the menu scrolls {sideways} px sideways")
    assert not bad, bad
    menu.evaluate("(m) => { m.scrollTop = 0; }")
    return sum(len(r["buttons"]) for r in seen.values())


# An open menu's box, how far it is from the window's right edge, and how far it scrolls
# sideways; and how wide the same menu is with the whole window to its right, its own width.
_PLACED = """(menu) => {
  const r = menu.getBoundingClientRect();
  return {left: r.left, top: r.top, width: r.width, height: r.height,
          gap: innerWidth - r.right, sideways: menu.scrollWidth - menu.clientWidth};
}"""
_OWN_WIDTH = """(menu) => {
  const copy = menu.cloneNode(true);
  copy.removeAttribute('popover');
  copy.removeAttribute('id');
  copy.style.cssText = 'left: 0; top: 0; visibility: hidden; animation: none';
  document.body.append(copy);
  const width = copy.getBoundingClientRect().width;
  copy.remove();
  return width;
}"""


def picker_keeps_its_place(page: Page, opener) -> SimpleNamespace:
    """A value's picker opened by the window's right edge is as wide as its choices make it (up
    to the menu's cap), keeps 8 px from the edge, doesn't scroll sideways, and is where it was
    after every scroll of the page: placing it again changes nothing."""
    opener.click()
    menu = page.locator(".pop:popover-open")
    expect(menu.locator(".picker__item").first).to_be_visible()
    settle(page)
    still(menu.page)
    at = opener.bounding_box()
    window = page.evaluate("innerWidth")
    placed = menu.evaluate(_PLACED)
    own = menu.evaluate(_OWN_WIDTH)
    assert at["x"] + own > window - 8, "the picker opens with room to spare: nothing is tested"
    left = max(8, min(at["x"], window - own - 8))
    bad = []
    if abs(placed["width"] - own) > 0.5:
        bad.append(f"{placed['width']:.0f} px wide, its own width {own:.0f} px")
    if abs(placed["left"] - left) > 0.5 or placed["gap"] < 7.5:
        bad.append(f"at {placed['left']:.0f} px, {placed['gap']:.0f} px from the window's edge")
    if placed["sideways"] > 0:
        bad.append(f"it scrolls {placed['sideways']} px sideways")
    for scroll in range(1, 4):
        page.evaluate(
            "() => new Promise((done) => { document.dispatchEvent(new Event('scroll'));"
            " requestAnimationFrame(() => requestAnimationFrame(done)); })"
        )
        now = menu.evaluate(_PLACED)
        if now != placed:
            bad.append(
                f"scroll {scroll} moved it to {now['left']:.0f} px, {now['width']:.0f} px wide"
            )
    assert not bad, bad
    page.keyboard.press("Escape")
    expect(menu).to_have_count(0)
    return SimpleNamespace(width=placed["width"], gap=placed["gap"])


def short_names(browser, base, world, who: str, session, ok, errors: list) -> None:
    """The short-named project's head, with touch at every width that draws it: each name
    takes its own tap and stays in its column, whole, a number's at its column's end. For an
    editor, the value pickers of the last column, by the window's right edge."""
    for width in (1440, 1024, 800):
        size = {"width": width, "height": 900}
        context = desk(browser, base, viewport=size, has_touch=True, storage_state=session)
        page = context.new_page()
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(f"/p/{world.short}")
        settle(page)
        heads_stay_in_their_columns(page, long=False)
        tapped = heads_take_their_own_clicks(page, len(SHORT_FIELDS), touch=True)
        heads_stay_in_their_columns(page, long=False)  # now with an arrow on the last
        choose(page, "Clear sort", tap=True)
        ok(
            f"short-heads-{who}-{width}-touch",
            f"{tapped} short column names each open their own menu by a tap, inside their columns",
        )
        context.close()
    if who != "ada":
        return
    pickers = (
        ("person", world.short, SHORT_FIELDS[-1][1]),
        ("select", world.edge, EDGE_FIELD),
    )
    for width in (1440, 1024):
        size = {"width": width, "height": 900}
        context = desk(browser, base, viewport=size, storage_state=session)
        page = context.new_page()
        page.on("pageerror", lambda error: errors.append(str(error)))
        for kind, project, name in pickers:
            page.goto(f"/p/{project}")
            settle(page)
            opener = page.locator(f'.fval__pick[aria-label^="{name}: "]').first
            kept = picker_keeps_its_place(page, opener)
            ok(
                f"edge-picker-{kind}-{width}",
                f"{kept.width:.0f} px wide, {kept.gap:.0f} px from the edge, still after 3 scrolls",
            )
        context.close()


def long_names(browser: Browser, base: str, world: SimpleNamespace, ok, errors: list) -> None:
    """The long-named project's head and sort menu, for Ada and for Bo, at every width, then
    the short-named project's. Each signs in once (sign-in is rate limited) and every later
    context reuses that session."""
    for who in ("ada", "bo"):
        signed_in = desk(browser, base)
        step10.sign_in(signed_in.new_page(), who)
        session = signed_in.storage_state()
        signed_in.close()
        for width, touch in WIDE:
            size = {"width": width, "height": 900}
            context = desk(browser, base, viewport=size, has_touch=touch, storage_state=session)
            page = context.new_page()
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.goto(f"/p/{world.far}")
            settle(page)
            heads_stay_in_their_columns(page)
            clicked = heads_take_their_own_clicks(page, 2, touch)
            heads_stay_in_their_columns(page)  # now with an arrow on the last
            choose(page, "Clear sort")
            ok(
                f"long-heads-{who}-{width}{'-touch' if touch else ''}",
                f"{clicked} column names each take their own {'tap' if touch else 'click'},"
                f" inside their columns",
            )
            context.close()
        for size in ({"width": 1440, "height": 900}, *PHONES):
            small = size["width"] < 720
            context = (phone if small else desk)(
                browser, base, viewport=size, storage_state=session
            )
            page = context.new_page()
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.goto(f"/p/{world.far}")
            settle(page)
            opener = control(page)
            opener.tap() if small else opener.click()
            menu = page.locator(".pop:popover-open")
            expect(menu).to_have_count(1)
            reached = chooser_buttons_in_the_menu(menu)
            ok(
                f"long-menu-{who}-{size['width']}",
                f"all {reached} arrows inside the sort menu, each reached at its centre",
            )
            context.close()
        short_names(browser, base, world, who, session, ok, errors)


# Step 14 ---------------------------------------------------------------------------------


def sorting(browser: Browser, base: str, world: SimpleNamespace, shots: Path | None = None):
    """Each check prints as it passes; any failure raises."""

    def ok(name: str, what: str) -> None:
        print(f"  ok  {name}: {what}")

    workshop = f"/p/{world.workshop}"
    errors: list[str] = []

    # Desktop, as Ada, an editor; Bo, who only sees the project, beside her.
    ada = desk(browser, base).new_page()
    ada.on("pageerror", lambda error: errors.append(str(error)))
    step10.sign_in(ada, "ada")
    ada.goto(workshop)
    settle(ada)
    before = titles(ada)
    rows = len(before)
    assert titles(ada, "Program") == PROGRAM_MANUAL, titles(ada, "Program")
    expect(control(ada)).to_contain_text("Manual order")
    assert grips(ada) == rows and not no_sortable_rows(ada), "the manual list doesn't drag"

    choose(ada, "Due date, ascending")
    assert titles(ada, "Program") == PROGRAM_DUE, titles(ada, "Program")
    assert arrows(ada) == [["Due date", "↑"]], arrows(ada)
    expect(control(ada)).to_contain_text("Due date")
    ada.reload()
    settle(ada)
    assert titles(ada, "Program") == PROGRAM_DUE, "a reload lost the sort"
    ok(
        "sort-by-due-via-control",
        "the control sorts by due date, arrow on Due date, kept on reload",
    )

    with ada.expect_response(lambda r: r.url.endswith("/view")):
        ada.locator(".list__sort", has_text="Due date").click()
    settle(ada)
    assert titles(ada, "Program") == PROGRAM_DUE_DESC, titles(ada, "Program")
    assert arrows(ada) == [["Due date", "↓"]], arrows(ada)
    ok("header-click-reverses", "a click on Due date reverses it")

    # The drags come from the steps that own them, which import this module.
    from tests.browser.grouping import drag
    from tests.browser.touch import finger, path

    assert grips(ada) == rows, f"{grips(ada)} of {rows} task grips while sorted"
    assert rows_keep_no_order(ada), "a sorted list's rows reorder"
    assert ada.locator(".section__grip").count() == 2, "section grips gone"
    assert ada.locator("[data-sortable-sections]").count() == 1
    assert not drag(ada, CALL, step10.task_row(ada, KEYNOTE), "bottom"), "a drag within posted"
    assert titles(ada, "Program") == PROGRAM_DUE_DESC, titles(ada, "Program")
    ok("no-reorder-while-sorted", "every row has its grip; a drag within a section posts nothing")

    venue = step10.task_row(ada, COFFEE)
    assert drag(ada, SCHEDULE, venue, "bottom"), "a drag to the Venue posted none"
    assert titles(ada, "Venue") == [SCHEDULE, HALL, COFFEE], titles(ada, "Venue")
    assert titles(ada, "Program") == [CALL, KEYNOTE], titles(ada, "Program")
    ok("drag-to-another-section", "dropped last in the Venue, drawn first there, by due date ↓")

    hand = step10.phone(browser, base).new_page()
    hand.on("pageerror", lambda error: errors.append(str(error)))
    step10.sign_in(hand, "ada")
    hand.goto(workshop)
    settle(hand)
    moves: list[str] = []
    hand.on("request", lambda r: r.url.endswith("/move") and moves.append(r.url))
    row = step10.task_row(hand, SCHEDULE)
    row.scroll_into_view_if_needed()
    box = row.locator(".task-row__grip").bounding_box()
    grip = (box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    under = step10.task_row(hand, KEYNOTE).bounding_box()
    made = finger(hand, path(grip, (grip[0], under["y"] + under["height"] * 0.75)))
    hand.wait_for_timeout(800)
    settle(hand)
    assert len(moves) == 1, f"{made}: {moves}"
    assert titles(hand, "Program") == PROGRAM_DUE_DESC, f"{made}: {titles(hand, 'Program')}"
    assert titles(hand, "Venue") == [HALL, COFFEE], f"{made}: {titles(hand, 'Venue')}"
    hand.context.close()
    ada.reload()
    settle(ada)
    ok("touch-drag-to-another-section", f"back to Program, drawn first there ({made})")

    coffee = step10.task_row(ada, COFFEE)
    with ada.expect_response(lambda r: r.url.endswith("/complete")):
        coffee.locator("button.tick").click()
    settle(ada)
    expect(step10.task_row(ada, COFFEE)).to_have_count(0)  # "Show completed" is off: it leaves
    assert grips(ada) == len(titles(ada)), "the redrawn list came back without its grips"
    assert rows_keep_no_order(ada), "the redrawn list reorders"
    ada.goto(f"{workshop}?completed=1")
    settle(ada)
    with ada.expect_response(lambda r: r.url.endswith("/complete")):
        step10.task_row(ada, COFFEE).locator("button.tick").click()
    settle(ada)
    expect(step10.task_row(ada, COFFEE)).not_to_have_class(re.compile(r"\bis-done\b"))
    assert grips(ada) == len(titles(ada)), "a reopened row came back without its grip"
    assert rows_keep_no_order(ada), "the reopened list reorders"
    expect(ada.locator("#pane .detail")).to_have_count(0)
    ada.goto(workshop)
    settle(ada)
    ok("redrawn-sorted-lists", "keep their grips and their no-reorder drag")

    stage = ada.locator(".list__col-btn").first
    target = stage.get_attribute("popovertarget")
    stage.click()
    assert ada.evaluate(f"document.getElementById('{target}').matches(':popover-open')")
    expect(ada.locator(f"#{target} .picker__item", has_text="Move right")).to_be_visible()
    ada.keyboard.press("Escape")
    expect(ada.locator(".pop:popover-open")).to_have_count(0)
    with ada.expect_response(lambda r: r.url.endswith("/view")):
        ada.locator(".list__sort", has_text="Stage").click()
    settle(ada)
    assert arrows(ada) == [["Stage", "↑"]], arrows(ada)
    ok("column-menu-still-opens", "a field's chevron opens its menu; a click on its name sorts")

    bo = desk(browser, base).new_page()
    bo.on("pageerror", lambda error: errors.append(str(error)))
    step10.sign_in(bo, "bo")
    bo.goto(workshop)
    settle(bo)
    assert titles(bo) == before, "Bo's list moved with Ada's sort"
    expect(control(bo)).to_contain_text("Manual order")
    expect(bo.locator(".view__header .project__readonly")).to_be_visible()
    assert bo.locator("text=Make this the project's view").count() == 0
    ok("per-person", "Bo's list is still the manual order, and he can't make the project's view")

    choose(ada, "Clear sort")
    assert titles(ada) == before, titles(ada)
    assert grips(ada) == rows and not no_sortable_rows(ada), "grips not back"
    expect(control(ada)).to_contain_text("Manual order")
    ok("clear-to-manual", "the order from before the sort, grips back")

    choose(ada, "Due date, ascending")
    choose(ada, "Make this the project's view")
    expect(ada.locator(".pop .picker__item", has_text="Reset to the project")).to_have_count(0)
    bo.reload()
    settle(bo)
    assert titles(bo, "Program") == PROGRAM_DUE, titles(bo, "Program")
    expect(control(bo)).to_contain_text("Due date")
    ok("make-default", "Ada makes due date the project's view; Bo sees it")

    choose(bo, "Task name")
    assert titles(bo, "Program") == PROGRAM_TITLE, titles(bo, "Program")
    choose(bo, "Reset to the project's view")
    assert titles(bo, "Program") == PROGRAM_DUE, titles(bo, "Program")
    expect(bo.locator(".pop .picker__item", has_text="Reset to the project")).to_have_count(0)
    ok("reset", "Bo's own sort, then back to the project's view")

    if shots is not None:
        for scheme in ("light", "dark"):
            fresh = desk(browser, base, color_scheme=scheme).new_page()
            step10.sign_in(fresh, "ada")
            fresh.goto(workshop)
            settle(fresh)
            shoot(fresh, shots, f"sort-desk-{scheme}")
            fresh.context.close()
    ada.context.close()
    bo.context.close()

    # The long-named project's head and sort menu, at desktop and phone widths.
    long_names(browser, base, world, ok, errors)

    # A phone, with touch, as Ada on the long-named project.
    page = phone(browser, base).new_page()
    page.on("pageerror", lambda error: errors.append(str(error)))
    step10.sign_in(page, "ada")
    page.goto(f"/p/{world.far}")
    settle(page)
    expect(page.locator(".list__head")).to_be_hidden()
    assert titles(page) == LONG_MANUAL, titles(page)
    box = control(page).bounding_box()
    assert box and box["width"] >= 44 and box["height"] >= 44, box
    step10.no_sideways(page, "the long project, manual")

    def thumb_sized(menu) -> None:
        # Measured once the menu has finished opening: it grows in from 98 %.
        still(menu.page)
        sizes = menu.locator(".picker__dir").evaluate_all(
            "els => els.map((e) => [e.getBoundingClientRect().width,"
            " e.getBoundingClientRect().height])"
        )
        assert len(sizes) == 2 * 9, sizes  # seven built-in sorts and the two long fields
        assert all(w >= 44 and h >= 44 for w, h in sizes), sizes

    choose(page, "Due date, descending", tap=True, look=thumb_sized)
    assert titles(page) == LONG_DUE_DESC, titles(page)
    expect(control(page)).to_contain_text("Due date")
    expect(control(page).locator(".view-sort__arrow")).to_have_text("↓")
    ok("phone-descending-from-manual", "one tap on a 44 px ↓ sorts by due date, descending")

    choose(page, "Due date", tap=True)
    assert titles(page) == LONG_DUE, titles(page)
    assert grips(page) == len(LONG_DUE) and rows_keep_no_order(page), "a sorted phone list"
    choose(page, LONG_FIELD, tap=True)
    assert titles(page) == [
        "Charter the coaches",
        "Print the field guides",
        "Reserve the guest rooms",
    ]
    box = control(page).bounding_box()
    assert box["width"] >= 44 and box["height"] >= 44, box
    step10.no_sideways(page, "the long project, sorted by its long field")
    ok("phone-control", "a 44 px control; due date and a long field sort; nothing scrolls sideways")

    choose(page, "Clear sort", tap=True)
    assert titles(page) == LONG_MANUAL, titles(page)
    assert grips(page) == len(LONG_MANUAL), "grips not back on the phone"
    step10.no_sideways(page, "the long project, cleared")
    ok("phone-clear-to-manual", "the manual order again, grips back")

    if shots is not None:
        for scheme in ("light", "dark"):
            fresh = phone(browser, base, color_scheme=scheme).new_page()
            step10.sign_in(fresh, "ada")
            fresh.goto(workshop)
            settle(fresh)
            shoot(fresh, shots, f"sort-phone-{scheme}")
            fresh.context.close()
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
    with tempfile.TemporaryDirectory(prefix="cairn-sorting-") as scratch:
        data = Path(scratch) / "data"
        world = seed(data)
        with step10.serve(data, args.port) as base, sync_playwright() as playwright:
            browser = engine.launch(playwright, args.headed)
            step10.watch(browser)
            try:
                print(f"step 14 at {SIZES} px against {base}")
                sorting(browser, base, world, args.shots)
            finally:
                browser.close()
    if logged := step10.taken():
        print(f"step 14 FAILED: the console logged {logged}")
        return 1
    print("step 14 passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
