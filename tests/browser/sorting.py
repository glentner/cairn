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

On the long-named project it also checks, for Ada (an editor) and Bo (who only sees it), that
every column name takes a real click at its centre and posts its own sort, and stays inside
its column, at 1440 and 800 px with a mouse and at 1024 px with touch; and that every ↑ and ↓
in the sort menu is inside the open menu and is what a tap at its centre reaches, at 1440, 393
and 375 px.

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
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import parse_qs

from playwright.sync_api import Browser, BrowserContext, Page, expect, sync_playwright

from cairn.db import Database, fields, projects, sections, tasks
from tests.browser import step10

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


def seed(data: Path) -> SimpleNamespace:
    """Step 10's people and projects, and Ada's long-named project: one section whose manual,
    due-date and budget orders all differ, and two fields with the longest names a field takes,
    a number right after the due date, then a text."""
    assert len(LONG_FIELD) == len(LONG_TEXT) == fields.NAME_MAX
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
    world.far = far
    return world


# Helpers ---------------------------------------------------------------------------------


def settle(page: Page) -> None:
    """Wait until htmx is done: nothing out, swapping or settling."""
    page.wait_for_load_state("networkidle")
    expect(page.locator(".htmx-request, .htmx-swapping, .htmx-settling")).to_have_count(0)
    page.wait_for_timeout(50)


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
# button of another column than the one whose track holds it (a touch ring included).
_HEAD = """() => {
  const head = document.querySelector('.list__head');
  const style = getComputedStyle(head);
  const gap = parseFloat(style.columnGap);
  const row = head.getBoundingClientRect();
  let x = row.left + head.clientLeft + parseFloat(style.paddingLeft);
  const tracks = style.gridTemplateColumns.split(' ').map((width) => {
    const track = [x, x + parseFloat(width)];
    x = track[1] + gap;
    return track;
  });
  const items = [...head.children];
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
    buttons: [...item.querySelectorAll(':scope > button')].map((b) => {
      const r = b.getBoundingClientRect();
      return {name: b.getAttribute('aria-label'), left: r.left, right: r.right};
    }),
  })).filter((column) => column.buttons.length);
  return {columns, stolen};
}"""


def heads_take_their_own_clicks(page: Page) -> int:
    """A real click at the centre of each column name posts that column's sort, whatever is
    drawn beside it; answers how many were clicked."""
    heads = page.locator(".list__head .list__sort")
    count = heads.count()
    assert count == 3 + 2, count  # the three built-in columns and the long project's fields
    wrong = []
    for i in range(count):
        head = heads.nth(i)
        head.scroll_into_view_if_needed()
        meant, name = head.get_attribute("hx-vals"), head_name(head)
        box = head.bounding_box()
        with page.expect_request(lambda r: r.url.endswith("/view") and r.method == "POST") as sent:
            page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
        settle(page)
        posted = parse_qs(sent.value.post_data or "").get("sort", [""])[0]
        if posted != json.loads(meant)["sort"]:
            wrong.append(f"{name}: a click at its centre posted {posted!r}")
    assert not wrong, wrong
    return count


def head_name(head) -> str:
    return (head.get_attribute("aria-label") or "").removeprefix("Sort by ").split(",")[0]


def heads_stay_in_their_columns(page: Page) -> None:
    """No button in the head reaches into another column's track, and no point of a column's
    track reaches another column's button: a long name ends in an ellipsis inside its own."""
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
    names = page.locator(".list__head .list__col-name")
    assert names.count() == 2, names.count()
    assert all(names.evaluate_all("els => els.map((e) => e.scrollWidth > e.clientWidth)")), (
        "a long column name isn't cut short"
    )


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
    menu.evaluate("(e) => Promise.all(e.getAnimations().map((a) => a.finished))")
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


def long_names(browser: Browser, base: str, world: SimpleNamespace, ok, errors: list) -> None:
    """The long-named project's head and sort menu, for Ada and for Bo, at every width. Each
    signs in once (sign-in is rate limited) and every later context reuses that session."""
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
            clicked = heads_take_their_own_clicks(page)
            heads_stay_in_their_columns(page)  # now with an arrow on the last
            choose(page, "Clear sort")
            ok(
                f"long-heads-{who}-{width}{'-touch' if touch else ''}",
                f"{clicked} column names each take their own click, inside their columns",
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

    assert grips(ada) == 0, f"{grips(ada)} task grips while sorted"
    assert ada.locator("[data-sortable-tasks]").count() == 0
    assert no_sortable_rows(ada), "a Sortable on rows while sorted"
    assert ada.locator(".section__grip").count() == 2, "section grips gone"
    assert ada.locator("[data-sortable-sections]").count() == 1
    coffee = step10.task_row(ada, COFFEE)
    with ada.expect_response(lambda r: r.url.endswith("/complete")):
        coffee.locator("button.tick").click()
    settle(ada)
    expect(step10.task_row(ada, COFFEE)).to_have_class(re.compile(r"\bis-done\b"))
    assert grips(ada) == 0, "a completed row came back with a grip"
    with ada.expect_response(lambda r: r.url.endswith("/complete")):
        step10.task_row(ada, COFFEE).locator("button.tick").click()
    settle(ada)
    assert grips(ada) == 0, "a reopened row came back with a grip"
    expect(ada.locator("#pane .detail")).to_have_count(0)
    ok("drag-off-while-sorted", "no task grip or Sortable, sections still drag, redrawn rows too")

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
        menu.evaluate("(e) => Promise.all(e.getAnimations().map((a) => a.finished))")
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
    assert grips(page) == 0 and no_sortable_rows(page), "grips on a sorted phone list"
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
            browser = playwright.chromium.launch(headless=not args.headed)
            try:
                print(f"step 14 at {SIZES} px against {base}")
                sorting(browser, base, world, args.shots)
            finally:
                browser.close()
    print("step 14 passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
