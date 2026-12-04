"""Smoke step 19: a change answers with the page, morphed in, in a real headless browser, at
1440 and 375 px.

    uv run python -m tests.browser.redraw                 # the step; prints each check

It seeds a fresh data directory like step 10 (`step10.seed`), adds a Book Fair to work in (two
sections, forty stalls, ten text columns, a Tags multi select, a parent with subtasks, a
completed task of Ada's with her open subtask, a task of hers with someone else's subtask, a
trashed parent over a trashed subtask, and one task with long notes) and a Poetry Night sorted
by title in Ada's view, serves Cairn on 127.0.0.1 (port 8799 unless --port), and drives
Chromium as Ada.

Every change sets a sentinel on `#view` first and finds it after, so an answer swapped in
whole instead of morphed fails; each is then compared with a reload of the URL the step went
to (rows, their order, ticks, counts and chevrons). It walks the five cases whose answers once
went to rows the page didn't draw, then, at each width, what a person is in the middle of:
focus, typed text and caret across a held answer; scroll down and sideways; the pane and its
scroll; an unsent notes draft; a drag with an answer landing mid-drag (by the grip, at both
widths); a pane title saved by opening another row while the write is slow; a sidebar move
while a write is slow; a title saved with Enter under a sort; the address bar after a tick and
a rename. On the desk, too: a tick while a pane opens or closes, a tick answered after another
pane opened, a pane opened while an upload is held (changes wait for it, reads don't), and a
typed link, a closed History and an open column menu's place across a redraw. At both widths, in
a Picnic of its own: a typed "Blocked by" search keeps its choices through a redraw (asked again,
never blank), the newest ask shows when the redraw's is answered last (typed over or cleared),
its failure leaves what shows, a pick's redraw settles with the search empty and nothing
asked, and a cleared search shows none; on the desk, an
open multi select's picker stays open through its choice's redraw, and the add-field dialog
stays open, its typing kept, across a redraw it doesn't answer, and closes on its own field
added. The focus and sort checks run again without `Element.prototype.moveBefore` (the browsers
that lack it). It prints how long the merge takes at the largest list.

The pieces (`seed`, `redraw`) are importable, for the full smoke to run as its step 19.
"""

from __future__ import annotations

import argparse
import re
import sys
import tempfile
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace

from playwright.sync_api import Browser, Page, Request, Route, expect, sync_playwright

from cairn.db import Database, fields, projects, sections, tasks, views
from tests.browser import engine, step10, waits
from tests.browser.sorting import desk, phone
from tests.browser.waits import holding, settle, still

PORT = 8799
DESK = {"width": 1440, "height": 900}
PHONE = {"width": 375, "height": 812}

STALLS = [f"Stall {n:02d}" for n in range(1, 41)]
COLUMNS = [f"Column {c}" for c in "ABCDEFGHIJ"]
TALKS, SPEAKER, PROGRAMMES, CHAIRS = (
    "Plan the talks",
    "Book a speaker",
    "Print programmes",
    "Set up chairs",
)
INVITES, GUESTS = "Send the invites", "Check the guest list"
PRINTER, QUOTES = "Hire a printer", "Ask for quotes"
HALL, SWEEP = "Clear the hall", "Sweep the floor"
LONG = "Write the welcome"
POEMS = ("Bake bread", "Choose poems", "Dim the lights", "Find a host", "Hang lanterns")
PICNIC = ("Pack the basket", "Pack the rug", "Pick a park", "Pick up ice", "Plan games")


def seed(data: Path) -> SimpleNamespace:
    """Step 10's people, the Book Fair to work in, and Poetry Night, sorted by title."""
    world = step10.seed(data)
    with Database(data / "cairn.db") as db, db.write() as conn:
        ada = world.ada

        def task(title: str, project: int, section: int | None = None, **changes) -> int:
            made = tasks.create(
                conn, title=title, created_by=ada, project_id=project, section_id=section
            )
            if changes:
                tasks.update(conn, made, changes)
            return made

        def sub(title: str, parent: int, **changes) -> int:
            made = tasks.create(conn, title=title, created_by=ada, parent_id=parent)
            if changes:
                tasks.update(conn, made, changes)
            return made

        fair = projects.create(
            conn, name="Book Fair", owner_id=ada, visibility="public", colour="sky"
        )
        stalls, talks = sections.create(conn, fair, "Stalls"), sections.create(conn, fair, "Talks")
        made: dict[str, int] = {}
        columns = []
        for name in COLUMNS:
            column = fields.create(conn, name=name, type="text", created_by=ada)
            fields.add_column(conn, fair, column)
            columns.append(fields.get(conn, column))
        tags = fields.create(conn, name="Tags", type="multi_select", created_by=ada)
        for label, colour in (("Loud", "rose"), ("Quiet", "sky")):
            fields.add_option(conn, tags, label, colour)
        fields.add_column(conn, fair, tags)
        for title in STALLS:
            made[title] = task(title, fair, stalls)
            fields.set_value(conn, made[title], columns[0], f"A long value for {title}")
        made[TALKS] = task(TALKS, fair, talks)
        made[SPEAKER] = sub(SPEAKER, made[TALKS])
        made[PROGRAMMES] = sub(PROGRAMMES, made[TALKS])
        tasks.set_done(conn, made[PROGRAMMES], True)
        made[CHAIRS] = sub(CHAIRS, made[TALKS])
        made[INVITES] = task(INVITES, fair, talks, assignee_id=ada)
        made[GUESTS] = sub(GUESTS, made[INVITES], assignee_id=ada)
        tasks.set_done(conn, made[INVITES], True)
        made[PRINTER] = task(PRINTER, fair, talks, assignee_id=ada)
        made[QUOTES] = sub(QUOTES, made[PRINTER])
        made[HALL] = task(HALL, fair, talks)
        made[SWEEP] = sub(SWEEP, made[HALL])
        tasks.trash(conn, made[SWEEP])
        tasks.trash(conn, made[HALL])
        notes = "\n\n".join(
            f"Paragraph {n} of the welcome, long enough to wrap." for n in range(40)
        )
        made[LONG] = task(LONG, fair, talks, notes=notes)

        night = projects.create(
            conn, name="Poetry Night", owner_id=ada, visibility="public", colour="lilac"
        )
        for title in POEMS:
            made[title] = task(title, night)
        views.set_own(conn, night, ada, "sort", "title:asc")

        picnic = projects.create(
            conn, name="Picnic", owner_id=ada, visibility="public", colour="sand"
        )
        for title in PICNIC:
            made[title] = task(title, picnic)
        gear = fields.create(conn, name="Gear", type="multi_select", created_by=ada)
        for label, colour in (("Rug", "sand"), ("Ice", "sky")):
            fields.add_option(conn, gear, label, colour)
        fields.add_column(conn, picnic, gear)
    world.fair, world.night, world.made, world.notes_field = fair, night, made, columns[0].id
    world.picnic, world.gear = picnic, gear
    return world


# What the page shows ----------------------------------------------------------------------

# Each row on the page: its id, whether it is ticked, its subtask count, its chevron's state
# and its title as drawn (a field's typed, unsent words aren't the page's).
ROWS = """() => [...document.querySelectorAll('#view .task-row')].map((r) => [
  r.id,
  r.classList.contains('is-done'),
  r.querySelector('.task-row__subs')?.textContent.trim() ?? '',
  r.querySelector('.task-row__chev')?.getAttribute('aria-expanded') ?? '',
  (((t) => t?.defaultValue ?? t?.textContent ?? '')(r.querySelector('.task-row__title'))).trim(),
])"""


def rows(page: Page) -> list:
    return page.evaluate(ROWS)


class Held:
    """Answers to requests a test matches, held back until it releases them."""

    def __init__(self, page: Page, pattern: re.Pattern[str], method: str = "POST") -> None:
        self.page, self.pattern, self.method = page, pattern, method
        self.routes: list[Route] = []
        self.holding = True
        page.route(pattern, self.hold)

    def hold(self, route: Route) -> None:
        if self.holding and route.request.method == self.method:
            self.routes.append(route)
            holding(self.page, 1)
        else:
            route.continue_()

    def wait(self, count: int = 1) -> None:
        for _ in range(100):
            if len(self.routes) >= count:
                return
            self.page.wait_for_timeout(20)
        raise AssertionError(f"no request held for {self.pattern.pattern}")

    def release(self) -> None:
        self.holding = False
        holding(self.page, -len(self.routes))
        while self.routes:
            self.routes.pop(0).continue_()
        self.page.unroute(self.pattern, self.hold)


class Step:
    """Ada's page at one width, and a second page in her context for the reloads."""

    def __init__(self, page: Page, world: SimpleNamespace) -> None:
        self.page, self.world = page, world
        self.reload = page.context.new_page()

    def go(self, url: str) -> None:
        self.url = url
        self.page.goto(url)
        settle(self.page)

    def mark(self) -> None:
        self.page.evaluate("document.getElementById('view').cairnSentinel = 'kept'")

    def held_up(self, where: str) -> None:
        """The view was morphed, not replaced, and its rows are a reload's of the URL the step
        went to (a pane opened since is the pane's URL, which a list redraw doesn't follow)."""
        settle(self.page)
        kept = self.page.evaluate("document.getElementById('view')?.cairnSentinel")
        assert kept == "kept", f"{where}: #view was replaced, not morphed"
        self.reload.goto(self.url)
        settle(self.reload)
        here, there = rows(self.page), rows(self.reload)
        if here != there:
            gone = [r for r in there if r not in here]
            extra = [r for r in here if r not in there]
            raise AssertionError(f"{where}: not a reload's: missing {gone}, extra {extra}")

    def change(self, where: str, act: Callable[[], None]) -> None:
        """One change: the sentinel set, the action, its answer, the page held to a reload."""
        self.mark()
        with self.page.expect_response(lambda r: r.request.method == "POST") as answer:
            act()
        assert answer.value.ok, f"{where}: {answer.value.status}"
        self.held_up(where)

    def row(self, title: str):
        return self.page.locator(f"#task-{self.world.made[title]}")

    def tick(self, title: str) -> None:
        self.row(title).locator(".tick").first.click()

    @property
    def phone(self) -> bool:
        return self.page.viewport_size["width"] < 720

    def open(self, title: str) -> None:
        """A task's pane, from its row: its Details link on the desk, a tap on a phone."""
        task = self.world.made[title]
        with self.page.expect_response(waits.sent("GET", f"/t/{task}")):
            if self.phone:
                self.row(title).locator(".task-row__name").tap()
            else:
                self.row(title).locator(".task-row__open").click()
        settle(self.page)

    def line(self, title: str):
        return self.page.locator(f"#subtask-{self.world.made[title]}")


def ok(name: str, what: str) -> None:
    print(f"  ok  {name}: {what}")


# Step 19 ----------------------------------------------------------------------------------


def redraw(browser: Browser, base: str, world: SimpleNamespace) -> None:
    """Each check prints as it passes; any failure raises."""
    held_route_works(browser, base, world)
    problems(browser, base, world)
    for name, make, viewport, stalls in (
        ("desk", desk, DESK, STALLS[:20]),
        ("phone", phone, PHONE, STALLS[20:]),
    ):
        context = make(browser, base, viewport=viewport)
        page = context.new_page()
        step10.sign_in(page, "ada")
        preserved(Step(page, world), name, stalls)
        sorted_focus(Step(page, world), name, POEMS[0] if name == "desk" else POEMS[1])
        held_search(Step(page, world), name)
        if name == "desk":
            picker_kept(Step(page, world))
            dialog_kept(Step(page, world))
        context.close()
    context = desk(browser, base, viewport=DESK)
    context.add_init_script("delete Element.prototype.moveBefore")
    page = context.new_page()
    step10.sign_in(page, "ada")
    assert page.evaluate("!('moveBefore' in Element.prototype)")
    step = Step(page, world)
    step.go(f"/p/{world.fair}")
    focus_across(step, "no-move-before", STALLS[18], STALLS[19])
    sorted_focus(Step(page, world), "no-move-before", POEMS[2])
    context.close()
    merge_time(browser, base, world)


def held_route_works(browser: Browser, base: str, world: SimpleNamespace) -> None:
    """A request held by a route answers only once released, from sync Playwright."""
    context = desk(browser, base, viewport=DESK)
    page = context.new_page()
    step10.sign_in(page, "ada")
    step = Step(page, world)
    step.go(f"/p/{world.night}")
    held = Held(page, re.compile(r"/t/\d+/complete$"))
    step.mark()
    step.row(POEMS[4]).locator(".tick").click()
    held.wait()
    page.wait_for_timeout(300)
    assert step.row(POEMS[4]).count() == 1, "the tick landed while its answer was held"
    with page.expect_response(lambda r: r.url.endswith("/complete")):
        held.release()
    step.held_up("held route")
    assert step.row(POEMS[4]).count() == 0
    context.close()
    ok("held-route", "a held tick lands only when released, and the row then leaves")


def problems(browser: Browser, base: str, world: SimpleNamespace) -> None:
    """The five cases whose answers once went to rows the page didn't draw."""
    m = world.made
    context = desk(browser, base, viewport=DESK)
    page = context.new_page()
    step10.sign_in(page, "ada")
    step = Step(page, world)

    step.go("/")
    expect(step.row(GUESTS)).to_have_count(1)
    expect(step.row(INVITES)).to_have_count(0)
    step.change("problem 1", lambda: step.tick(GUESTS))
    ok("problem-1", "My Tasks: Ada's subtask of her hidden, completed task ticks cleanly")

    step.go(f"/p/{world.fair}")
    step.open(TALKS)
    expect(step.line(PROGRAMMES)).to_have_class(re.compile("is-done"))
    step.change("problem 2", lambda: step.line(PROGRAMMES).locator(".tick").click())
    ok("problem-2", "a hidden completed subtask's line unticks in its parent's pane")

    step.go("/")
    step.open(PRINTER)
    with page.expect_response(waits.sent("GET", f"/t/{m[QUOTES]}")):
        step.line(QUOTES).locator(".subtask__title").click()
    settle(page)
    title = page.locator(f"#detail-title-{m[QUOTES]}")
    step.change("problem 3", lambda: (title.fill("Ask three printers"), title.press("Tab")))
    ok("problem-3", "from My Tasks, the pane of a task that isn't Ada's renames cleanly")

    step.go(f"/t/{m[SWEEP]}")
    restore = page.locator("#pane").get_by_role("button", name="Restore")
    step.change("problem 4: restore", lambda: restore.click())
    title = page.locator(f"#detail-title-{m[SWEEP]}")
    step.change("problem 4: rename", lambda: (title.fill("Sweep the stage"), title.press("Tab")))
    ok("problem-4", "a subtask restored under its trashed parent, then renamed")

    step.go(f"/p/{world.fair}")
    step.open(TALKS)
    with page.expect_response(waits.sent("GET", f"/t/{m[SPEAKER]}")):
        step.line(SPEAKER).locator(".subtask__title").click()
    settle(page)
    cell = page.locator(f"#fv-pane-{m[SPEAKER]}-{world.notes_field} input")
    step.change("problem 5", lambda: (cell.fill("Room 4"), cell.press("Tab")))
    ok("problem-5", "a column's value set in a subtask's pane, its parent's row closed")
    context.close()


def focus_across(step: Step, name: str, ticked: str, typed: str) -> None:
    """A tick's answer held while Ada types in a title: her focus, words and caret survive the
    merge; then Enter saves the rename, and the address bar stays where it was. On the desk,
    one row ticked and another's title typed in; on a phone, where a row's title opens the
    sheet, a subtask line ticked in the sheet and the sheet's title typed in."""
    page, stays = step.page, step.url
    if step.phone:
        step.open(ticked)
        stays = f"/t/{step.world.made[ticked]}"
        tick = step.line(typed).locator(".tick")
        title = page.locator(f"#detail-title-{step.world.made[ticked]}")
        typed = ticked
    else:
        tick = step.row(ticked).locator(".tick").first
        title = step.row(typed).locator("input.task-row__title")
    held = Held(page, re.compile(r"/t/\d+/complete$"))
    step.mark()
    tick.click()
    held.wait()
    title.click()
    title.evaluate("(el) => el.setSelectionRange(el.value.length, el.value.length)")
    page.keyboard.type(" now")
    title.evaluate("(el) => el.setSelectionRange(3, 3)")
    before = title.evaluate("(el) => [el === document.activeElement, el.value, el.selectionStart]")
    print(f"      {name}: focused={before[0]} value={before[1]!r} caret={before[2]}")
    assert before == [True, f"{typed} now", 3], before
    with page.expect_response(lambda r: r.url.endswith("/complete")):
        held.release()
    step.held_up(f"{name}: focus across a tick")
    after = title.evaluate("(el) => [el === document.activeElement, el.value, el.selectionStart]")
    assert after == before, f"{name}: {before} became {after}"
    ok(f"{name}-focus", "focus, typed text and caret kept across a held tick")
    step.change(f"{name}: rename", lambda: title.press("Enter"))
    assert page.url.endswith(stays), f"{name}: the address bar moved to {page.url}"
    ok(f"{name}-address", f"a tick and a rename leave the address bar on {stays}")


def preserved(step: Step, name: str, stalls: list[str]) -> None:
    """What a person is in the middle of, across a change, at one width."""
    world, page = step.world, step.page
    step.go(f"/p/{world.fair}")
    if step.phone:
        focus_across(step, name, TALKS, CHAIRS)
    else:
        focus_across(step, name, stalls[0], stalls[1])

    # Scroll down and sideways, then tick a row near the bottom of the screen.
    step.go(f"/p/{world.fair}")
    where = page.evaluate(
        """() => { const v = document.getElementById('view'), s = document.scrollingElement;
        const box = v.scrollHeight > v.clientHeight ? v : s;
        box.scrollTop = box.scrollHeight - box.clientHeight - 240;
        v.scrollLeft = 160; return [box === v ? 'view' : 'page', box.scrollTop, v.scrollLeft]; }"""
    )
    print(f"      {name}: scrolled the {where[0]} to top {where[1]}, sideways {where[2]}")
    assert where[1] > 0, f"{name}: nothing to scroll"
    near = page.evaluate(
        """() => { const rows = [...document.querySelectorAll('#view .rows > .task-branch')];
        const seen = rows.filter((r) => { const b = r.getBoundingClientRect();
          return b.top > 0 && b.bottom < innerHeight - 40; });
        return seen.at(-2).dataset.taskId; }"""
    )
    step.change(f"{name}: scrolled tick", lambda: page.locator(f"#task-{near} .tick").click())
    again = page.evaluate(
        """(where) => { const v = document.getElementById('view');
        const box = where === 'view' ? v : document.scrollingElement;
        return [box.scrollTop, v.scrollLeft]; }""",
        where[0],
    )
    assert abs(again[0] - where[1]) <= 2 and again[1] == where[2], (where, again)
    ok(f"{name}-scroll", f"scroll {where[1:]} kept across a tick near the bottom")

    # The pane, scrolled, across a change; then an unsent notes draft across another.
    page.evaluate("document.getElementById('view').scrollTo(0, 0)")
    step.open(LONG)
    pane = page.locator("#pane")
    top = pane.evaluate("(el) => { el.scrollTop = 300; return el.scrollTop; }")
    print(f"      {name}: the pane scrolled to {top}")
    assert top > 0, f"{name}: the pane doesn't scroll"
    tick = stall_tick(step, name, stalls[2])
    step.change(f"{name}: tick beside the pane", tick)
    assert pane.evaluate("(el) => el.scrollTop") == top, f"{name}: the pane's scroll moved"
    expect(page.locator(f"#pane .detail[data-task-id='{world.made[LONG]}']")).to_be_visible()
    ok(f"{name}-pane", f"the pane and its scroll ({top}) kept across a list tick")

    notes = page.locator(f"#notes-{world.made[LONG]}")
    with page.expect_response(waits.sent("GET", f"/t/{world.made[LONG]}/notes")):
        notes.click()
    settle(page)
    draft = page.locator(f"#notes-{world.made[LONG]} textarea")
    draft.fill("An unsent draft")
    print(f"      {name}: the notes editor holds {draft.input_value()!r}, unsent")
    step.change(f"{name}: tick beside a draft", stall_tick(step, name, stalls[3]))
    assert draft.input_value() == "An unsent draft", f"{name}: the draft was lost"
    page.locator(f"#notes-{world.made[LONG]}").get_by_role("button", name="Cancel").click()
    settle(page)
    ok(f"{name}-draft", "an unsent notes draft kept across a list tick")

    # The race: a pane title saved by opening another task while its write is slow (a row
    # beside the pane on the desk; on a phone, where the pane covers the list, a subtask line).
    step.go(f"/p/{world.fair}")
    one, other = (stalls[4], stalls[5]) if name == "desk" else (TALKS, CHAIRS)
    step.open(one)
    first, second = world.made[one], world.made[other]
    held = Held(page, re.compile(rf"/t/{first}$"))
    title = page.locator(f"#detail-title-{first}")
    title.fill(f"{one} renamed")
    opener = (
        step.row(other).locator(".task-row__open")
        if name == "desk"
        else (step.line(other).locator(".subtask__title"))
    )
    step.mark()
    with page.expect_response(lambda r: re.search(rf"/t/{second}(\?|$)", r.url)):
        opener.click()
        held.wait()
        held.release()
    step.held_up(f"{name}: the race")
    expect(page.locator(f"#pane .detail[data-task-id='{second}']")).to_be_visible()
    assert tasks_title(step, first) == f"{one} renamed"
    ok(f"{name}-race", "a pane title saved by opening another task lands; the new pane stays")

    # A move in the sidebar while a write is slow: its late answer doesn't land.
    step.go(f"/p/{world.fair}")
    held = Held(page, re.compile(r"/t/\d+/complete$"))
    step.tick(stalls[6])
    held.wait()
    nav = page.locator(f"#nav-project-{world.workshop}")
    if not nav.is_visible():
        page.locator("[data-open-drawer]").click()
    with page.expect_response(lambda r: r.url.endswith(f"/p/{world.workshop}")):
        nav.click()
    settle(page)
    step.url = f"/p/{world.workshop}"
    step.mark()
    held.release()
    page.wait_for_timeout(300)
    settle(page)
    step.held_up(f"{name}: a late answer")
    listed = page.locator("#view [data-list-url]").get_attribute("data-list-url")
    assert listed == f"/p/{world.workshop}", f"{name}: the late answer drew {listed}"
    ok(f"{name}-late", "a tick's late answer after a sidebar move is dropped")

    if name == "desk":
        drags(step, stalls)
        regions(step, stalls)
        held_state(step, stalls)
    else:
        phone_drag(step, stalls)


def stall_tick(step: Step, name: str, stall: str) -> Callable[[], None]:
    """A list change beside the open pane: a row's tick on the desk; on a phone, where the pane
    covers the list, the pane's own Done (which redraws the list behind it), pressed where it
    is, scrolled out of sight, so the click itself doesn't scroll the pane."""
    if name != "phone":
        return lambda: step.tick(stall)
    return lambda: step.page.locator("#pane .done-btn").evaluate("(el) => el.click()")


def tasks_title(step: Step, task: int) -> str:
    step.reload.goto(f"/t/{task}")
    return step.reload.locator(f"#detail-title-{task}").input_value()


def drags(step: Step, stalls: list[str]) -> None:
    """A redraw landing mid-drag waits for the drop: dropped elsewhere (the move's own answer
    is newer) and dropped back in place (the held redraw lands)."""
    page = step.page
    step.go(f"/p/{step.world.fair}")
    for where, back in (("elsewhere", False), ("in place", True)):
        ticked = step.world.made[stalls[7 if back else 8]]
        moves: list[str] = []

        def heard(request: Request, moves: list[str] = moves) -> None:
            if request.url.endswith("/move"):
                moves.append(request.url)

        page.on("request", heard)
        held = Held(page, re.compile(r"/t/\d+/complete$"))
        step.tick(stalls[7 if back else 8])
        held.wait()
        step.mark()
        row = step.row(stalls[10])
        row.hover()
        grip = row.locator(".task-row__grip").bounding_box()
        x, y = grip["x"] + grip["width"] / 2, grip["y"] + grip["height"] / 2
        page.mouse.move(x, y)
        page.mouse.down()
        reach = 6 if back else 60  # in place: the row lifts but never passes a neighbour
        for n in range(1, 6):
            page.mouse.move(x, y + n * reach / 5)
            page.wait_for_timeout(25)
        dragging = page.evaluate("!!Sortable.dragged")
        print(f"      desk: Sortable.dragged set: {dragging}")
        assert dragging, "the drag didn't start"
        with page.expect_response(lambda r: r.url.endswith("/complete")):
            held.release()
        page.wait_for_timeout(200)
        drawn = page.locator(f"#task-{ticked}").get_attribute("class") or ""
        assert "is-done" not in drawn.split(), f"desk: the redraw landed mid-drag ({where})"
        to = (x, y) if back else (x, y + 160)
        for n in range(1, 8):
            page.mouse.move(x + (to[0] - x) * n / 7, y + reach + (to[1] - y - reach) * n / 7)
            page.wait_for_timeout(40)
        page.wait_for_timeout(400)  # the rows' animation settles where the row is let go
        page.mouse.move(to[0], to[1] + 1)
        page.wait_for_timeout(100)
        page.mouse.up()
        page.wait_for_timeout(300)
        page.remove_listener("request", heard)
        assert bool(moves) != back, f"desk: dropped {where}, moves sent: {moves}"
        step.held_up(f"desk: drag dropped {where}")
        ok(
            f"desk-drag-{where.replace(' ', '-')}",
            "a redraw held through the drag; order is a reload's",
        )


def phone_drag(step: Step, stalls: list[str]) -> None:
    """At 375 px a row drags by its grip too: a redraw answered mid-drag waits for the drop."""
    page = step.page
    step.go(f"/p/{step.world.fair}")
    ticked = step.world.made[stalls[16]]
    grip = step.row(stalls[15]).locator(".task-row__grip")
    grip.scroll_into_view_if_needed()
    assert grip.is_visible(), "phone: no grip to drag by"
    held = Held(page, re.compile(r"/t/\d+/complete$"))
    step.row(stalls[16]).locator(".tick").tap()
    held.wait()
    step.mark()
    box = grip.bounding_box()
    x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
    page.mouse.move(x, y)
    page.mouse.down()
    for n in range(1, 6):
        page.mouse.move(x, y + n * 1.2)
        page.wait_for_timeout(30)
    dragging = page.evaluate("!!Sortable.dragged")
    print(f"      phone: Sortable.dragged set: {dragging}")
    assert dragging, "phone: the drag didn't start"
    with page.expect_response(lambda r: r.url.endswith("/complete")):
        held.release()
    page.wait_for_timeout(250)
    assert page.locator(f"#task-{ticked}").count() == 1, "phone: the redraw landed mid-drag"
    page.mouse.move(x, y + 1)
    page.mouse.up()
    page.wait_for_timeout(500)
    step.held_up("phone: drag dropped in place")
    assert page.locator(f"#task-{ticked}").count() == 0, "phone: the held redraw never landed"
    ok("phone-drag", "a redraw held through a drag by the grip lands at the drop")


def regions(step: Step, stalls: list[str]) -> None:
    """A change and a read under way together: each region shows what was asked of it last.
    The reviewer's case first (a tick while a pane is opening or closing), then a tick's late
    answer after another pane opened (it redraws the list, and leaves the pane alone), a held
    upload, which reads don't wait for and changes do, and two reads, of which the later wins."""
    page, world, made = step.page, step.world, step.world.made
    fair = f"/p/{world.fair}"

    def shown() -> str | None:
        detail = page.locator("#pane .detail")
        return detail.get_attribute("data-task-id") if detail.count() else None

    def opens(stall: str) -> None:
        """A pane opened while a change is held (`step.open` settles, which waits for it)."""
        with page.expect_response(waits.sent("GET", f"/t/{made[stall]}")):
            step.row(stall).locator(".task-row__open").click()
        expect(page.locator(f"#pane .detail[data-task-id='{made[stall]}']")).to_be_visible()

    def tick_beside(read: Held, stall: str, where: str) -> None:
        read.wait()
        with page.expect_response(lambda r: r.url.endswith("/complete")):
            step.tick(stall)
        with page.expect_response(lambda r: r.request.method == "GET"):
            read.release()
        settle(page)
        assert step.row(stall).count() == 0, f"{where}: the tick wasn't drawn"

    step.go(fair)
    opened = made[stalls[11]]
    reading = Held(page, re.compile(rf"/t/{opened}(\?.*)?$"), method="GET")
    step.row(stalls[11]).locator(".task-row__open").click()
    tick_beside(reading, stalls[12], "pane opening")
    assert shown() == str(opened) and page.url.endswith(f"/t/{opened}"), (shown(), page.url)
    ok("desk-opening", "a tick sent while a pane opens: that pane, and the row ticked")

    reading = Held(page, re.compile(rf"{fair}(\?.*)?$"), method="GET")
    page.locator("#pane .detail__close").click()
    tick_beside(reading, stalls[13], "pane closing")
    assert shown() is None and page.url.endswith(fair), (shown(), page.url)
    step.mark()
    step.held_up("pane closing")
    ok("desk-closing", "a tick sent while the pane closes: no pane, and the row ticked")

    writing = Held(page, re.compile(r"/t/\d+/complete$"))
    step.tick(stalls[14])
    writing.wait()
    opens(stalls[15])
    with page.expect_response(lambda r: r.url.endswith("/complete")):
        writing.release()
    step.held_up("a late answer beside another pane")
    assert shown() == str(made[stalls[15]]), f"the late answer drew the pane {shown()}"
    ok("desk-late-pane", "a tick answered after another pane opened: list redrawn, pane kept")

    step.open(LONG)
    uploading = Held(page, re.compile(rf"/t/{made[LONG]}/attachments$"))
    page.set_input_files(
        "#pane .att-upload__input",
        files=[{"name": "plan.txt", "mimeType": "text/plain", "buffer": b"stalls\n" * 300}],
    )
    uploading.wait()
    ticks: list[str] = []

    def heard(request: Request) -> None:
        if request.url.endswith("/complete"):
            ticks.append(request.url)

    page.on("request", heard)
    step.tick(stalls[16])
    opens(stalls[17])
    page.wait_for_timeout(300)
    assert not ticks, "a change didn't wait for the upload"
    with page.expect_response(lambda r: r.url.endswith("/complete")):
        uploading.release()
    page.remove_listener("request", heard)
    step.held_up("after the upload")
    assert shown() == str(made[stalls[17]]), f"the upload's answer drew the pane {shown()}"
    ok("desk-upload", "with an upload under way a pane opens at once; a tick waits its turn")

    # Two reads: the later one shows, and the earlier never lands over it, with or without a
    # tick under way across both (its answer redraws the list and leaves the pane alone).
    def latest(earlier: str, later: str, ticked: str | None, where: str) -> None:
        first, second = made[earlier], made[later]
        writing = Held(page, re.compile(r"/t/\d+/complete$")) if ticked else None
        if writing:
            step.tick(ticked)
            writing.wait()
        reading = Held(page, re.compile(rf"/t/{first}(\?.*)?$"), method="GET")
        step.row(earlier).locator(".task-row__open").click()
        reading.wait()
        opens(later)
        reading.release()
        if writing:
            with page.expect_response(lambda r: r.url.endswith("/complete")):
                writing.release()
        page.wait_for_timeout(300)
        settle(page)
        assert shown() == str(second) and page.url.endswith(f"/t/{second}"), (
            f"{where}: asked for {second} last, shows {shown()} at {page.url}"
        )
        if ticked:
            assert step.row(ticked).count() == 0, f"{where}: the tick wasn't drawn"
        step.held_up(where)

    latest(stalls[15], LONG, None, "two reads")
    ok("desk-latest", "a pane asked for, then another: the later shows, and the URL names it")
    latest(stalls[17], stalls[15], stalls[9], "two reads beside a tick")
    ok("desk-latest-tick", "the same with a tick under way: list redrawn, the later pane kept")


def held_state(step: Step, stalls: list[str]) -> None:
    """What the person holds and hasn't sent survives a redraw: a link's URL typed in the
    pane (its section left open), the pane's History closed, and an open column menu where it
    was placed."""
    page, made = step.page, step.world.made
    step.go(f"/p/{step.world.fair}")
    step.open(LONG)
    link = page.locator("#pane details.att-link")
    link.locator("summary").click()
    url = link.locator("input[name=url]")
    url.fill("https://example.org/plan")
    history = page.locator(f"#history-{made[LONG]}")
    history.locator("summary").click()
    assert not history.evaluate("d => d.open")
    held = Held(page, re.compile(r"/t/\d+/complete$"))
    step.mark()
    step.tick(STALLS[37])  # the desk's own stalls are spoken for; this one no check ticks
    held.wait()
    button = page.locator(".list__col-btn").nth(1)
    button.click()
    menu = page.locator(f"#{button.get_attribute('popovertarget')}")
    page.wait_for_function(f"document.getElementById({menu.get_attribute('id')!r}).style.left")
    before = menu.evaluate("m => [m.matches(':popover-open'), m.style.left, m.style.top]")
    print(f"      desk: the column menu [open, left, top] {before}")
    menu.evaluate(  # every place the menu is given from here on, as it is given
        """m => { window.cairnPlaces = [];
          new MutationObserver(() => cairnPlaces.push([m.style.left, m.style.top]))
            .observe(m, { attributes: true, attributeFilter: ["style"] }); }"""
    )
    with page.expect_response(lambda r: r.url.endswith("/complete")):
        held.release()
    page.wait_for_timeout(300)
    places = page.evaluate("cairnPlaces")
    lost = [
        *(["the menu's place", places] if any(not left for left, _ in places) else []),
        *(["the link's URL"] if url.input_value() != "https://example.org/plan" else []),
        *(["the link's open form"] if not link.evaluate("d => d.open") else []),
        *(["History closed"] if history.evaluate("d => d.open") else []),
    ]
    assert not lost, f"desk: the redraw undid {lost}"
    step.held_up("held state")
    ok("desk-held", "a typed link and its open form, History closed, a menu's place: all kept")


# What the page's "Blocked by" search sent and settled: each ask (its xhr, marked once htmx
# has handled its answer or its abort) and each redraw settled.
ASKS = """() => { window.cairnAsks = []; window.cairnSettled = 0;
  document.addEventListener('htmx:beforeRequest', (e) => {
    const path = e.detail.requestConfig?.path ?? '';
    if (path.includes('/blockers/choices')) cairnAsks.push(e.detail.xhr);
  });
  document.addEventListener('htmx:afterRequest', (e) => { e.detail.xhr.cairnDone = true; });
  document.addEventListener('htmx:afterSettle', (e) => {
    if (['main', 'view', 'pane'].includes(e.target.id)) cairnSettled += 1;
  }); }"""


@contextmanager
def replaced() -> Iterator[None]:
    """Around an ask that `hx-sync` replaces: htmx logs the older one's abort as an error."""
    named = re.compile(r"^htmx:(sendAbort|afterRequest)\b")
    step10.REFUSALS.append(named)
    try:
        yield
    finally:
        step10.REFUSALS.remove(named)


def held_search(step: Step, name: str) -> None:
    """The pane's "Blocked by" search, typed into, across a redraw (the pane's own Done, pressed
    where it is): the text and its choices stay, asked for again and never blank meanwhile. The
    redraw's ask is the field's own, so a newer one, typed or cleared, wins over it even when it
    is answered last, and one that fails on the network leaves what shows (htmx's own failure,
    nothing uncaught). A pick, whose answer is itself a redraw, leaves the field empty with no
    choices once that redraw settles, and asks for nothing; a search typed and cleared again
    shows none after a redraw."""
    page, made = step.page, step.world.made
    task = made[PICNIC[0] if name == "desk" else PICNIC[1]]
    step.go(f"/t/{task}")
    page.evaluate(ASKS)
    field = page.locator("#pane .dep-add input")
    box = page.locator("#pane .dep-add__choices")
    choices = box.locator(".picker__item")
    labels = box.locator(".picker__label")
    asked = waits.sent("GET", f"/t/{task}/blockers/choices")
    done = lambda r: r.url.endswith(f"/t/{task}/complete")  # noqa: E731
    heard: list[str] = []
    page.on("request", lambda r: asked(r) and heard.append(r.url))

    def press_done(where: str) -> None:
        """The pane's Done and its answer, a redraw."""
        step.mark()
        heard.clear()
        with page.expect_response(done) as answer:
            page.locator("#pane .done-btn").evaluate("(el) => el.click()")
        assert answer.value.ok, f"{name}: {where}: {answer.value.status}"

    def morphed(where: str) -> None:
        kept = page.evaluate("document.getElementById('view').cairnSentinel")
        assert kept == "kept", f"{name}: {where}: #view was replaced, not morphed"

    def redrawn(where: str) -> None:
        """The pane's Done, its answer morphed in, and everything it set off settled."""
        press_done(where)
        still(page)
        morphed(where)

    def finds(text: str) -> list[str]:
        """The choices the search finds for `text`, asked of the server on the second page."""
        step.reload.goto(f"/t/{task}/blockers/choices?q={text}")
        return step.reload.locator(".picker__label").all_inner_texts()

    def race(then: str, where: str) -> None:
        """Done's redraw asks again for what the field holds; with that ask held, the person
        types `then`, and the newer ask is answered before the older."""
        held = Held(page, re.compile(r"/blockers/choices"), method="GET")
        with replaced():
            press_done(where)
            held.wait()
            field.fill(then)
            held.wait(2)
            held.holding = False
            older, newer = held.routes[:2]
            newer.continue_()
            page.wait_for_function("cairnAsks.at(-1).cairnDone")
            older.continue_()
            page.wait_for_function("cairnAsks.every((xhr) => xhr.cairnDone)")
            page.unroute(held.pattern, held.hold)
            still(page)
        morphed(where)

    with page.expect_response(asked):
        field.fill("pick")
    still(page)
    before = choices.all_inner_texts()
    print(f"      {name}: 'pick' offers {before}")
    assert before, f"{name}: the search offered nothing"
    box.evaluate(
        """(el) => { window.cairnBlank = false;
          new MutationObserver(() => { if (!el.querySelector('.picker__item')) cairnBlank = true; })
            .observe(el, { childList: true, subtree: true }); }"""
    )
    redrawn("a redraw while typed")
    after, blank = choices.all_inner_texts(), page.evaluate("cairnBlank")
    lost = [
        *(["the typed text"] if field.input_value() != "pick" else []),
        *([f"the choices ({before} then {after})"] if after != before else []),
        *(["the choices, blank for a moment"] if blank else []),
        *(["the choices, not asked for again"] if not heard else []),
    ]
    assert not lost, f"{name}: the redraw lost {lost}"
    ok(f"{name}-search", "a typed search keeps its choices across a redraw, asked again")

    packs = finds("pack")
    assert packs and packs != before, f"{name}: 'pack' finds {packs}, 'pick' {before}"
    race("pack", "typed while the redraw's ask is out")
    shown = labels.all_inner_texts()
    assert (field.input_value(), shown) == ("pack", packs), f"{name}: 'pack' shows {shown}"
    ok(f"{name}-search-race", "typed while the redraw's ask is out: the newer ask's choices show")

    held = Held(page, re.compile(r"/blockers/choices"), method="GET")
    with step10.expect_refusal(offline=True):
        press_done("the redraw's ask failed")
        held.wait()
        held.holding = False
        held.routes.pop(0).abort()
        page.wait_for_function("cairnAsks.every((xhr) => xhr.cairnDone)")
        page.unroute(held.pattern, held.hold)
        still(page)
    morphed("the redraw's ask failed")
    shown = labels.all_inner_texts()
    assert (field.input_value(), shown) == ("pack", packs), f"{name}: failed, shows {shown}"
    ok(f"{name}-search-failed", "the redraw's ask failed on the network: text and choices stay")

    race("", "cleared while the redraw's ask is out")
    shown = box.inner_text().strip()
    assert field.input_value() == "" and not shown, f"{name}: cleared, shows {shown!r}"
    ok(f"{name}-search-race-cleared", "cleared while the redraw's ask is out: no choices show")

    with page.expect_response(asked):
        field.fill("pa")
    still(page)
    assert choices.count(), f"{name}: 'pa' offered nothing"
    with page.expect_response(asked):
        field.fill("")
    still(page)
    redrawn("a redraw after clearing")
    shown = box.inner_text().strip()
    assert field.input_value() == "" and not shown, f"{name}: after clearing {shown!r}"
    ok(f"{name}-search-cleared", "a cleared search shows no choices after a redraw")

    # The pick comes last: once the task waits on what was picked, its Done asks first.
    with page.expect_response(asked):
        field.fill("pick")
    still(page)
    picked = choices.first.locator(".picker__label").inner_text()
    held = Held(page, re.compile(r"/blockers/choices"), method="GET")
    settled, sent = page.evaluate("[cairnSettled, cairnAsks.length]")
    with page.expect_response(lambda r: r.url.endswith(f"/t/{task}/blockers")):
        if step.phone:
            choices.first.tap()
        else:
            choices.first.click()
    page.wait_for_function(f"cairnSettled > {settled}")  # the pick's redraw has settled
    value, shown, asks = page.evaluate(
        """() => [document.querySelector('#pane .dep-add input').value,
          document.querySelector('#pane .dep-add__choices').textContent.trim(),
          cairnAsks.length]"""
    )
    held.release()
    expect(page.locator(f"#blocked-by-{task}")).to_contain_text(picked)
    still(page)
    lost = [
        *([f"the text {value!r}"] if value else []),
        *([f"choices ({shown!r})"] if shown else []),
        *([f"{asks - sent} ask(s) for the cleared search"] if asks != sent else []),
    ]
    assert not lost, f"{name}: as a pick's redraw settles, {lost}"
    ok(f"{name}-search-pick", f"a pick ({picked}) clears the search and its choices, asks nothing")


def picker_kept(step: Step) -> None:
    """A multi select's picker, open, across its own choice's redraw: still open, its choices
    there throughout, and the choice taken shown as taken."""
    page, world = step.page, step.world
    step.go(f"/p/{world.picnic}")
    pop = page.locator(f"#pop-row-{world.made[PICNIC[2]]}-{world.gear}")
    picker = f"/t/{world.made[PICNIC[2]]}/fields/{world.gear}/pick"
    with page.expect_response(waits.sent("GET", picker)):
        page.locator(f"[popovertarget='{pop.get_attribute('id')}']").click()
    still(page)
    items = pop.locator(".picker__item")
    before = items.count()
    assert before, "desk: the picker offered nothing"
    pop.evaluate(
        """(el) => { window.cairnBlank = false;
          new MutationObserver(() => { if (!el.querySelector('.picker__item')) cairnBlank = true; })
            .observe(el, { childList: true, subtree: true }); }"""
    )
    step.mark()
    with page.expect_response(lambda r: r.url.endswith("/toggle")):
        items.first.click()
    still(page)
    shut, blank = not pop.evaluate("(p) => p.matches(':popover-open')"), page.evaluate("cairnBlank")
    taken = pop.evaluate("(p) => p.querySelector('.picker__item')?.getAttribute('aria-checked')")
    lost = [
        *(["its being open"] if shut else []),
        *(["its choices, blank for a moment"] if blank else []),
        *([f"its choices ({before} then {items.count()})"] if items.count() != before else []),
        *(["the choice taken"] if taken != "true" else []),
    ]
    assert not lost, f"desk: the picker's redraw lost {lost}"
    pop.evaluate("(p) => p.hidePopover()")
    ok("desk-picker", "an open multi select's picker stays open through its choice's redraw")


def dialog_kept(step: Step) -> None:
    """The add-field dialog, opened while a tick is on its way: the tick's answer redraws the
    list behind it and leaves it open with what was typed; the field added from it closes it."""
    page, world = step.page, step.world
    step.go(f"/p/{world.picnic}")
    held = Held(page, re.compile(r"/t/\d+/complete$"))
    step.tick(PICNIC[4])
    held.wait()
    with page.expect_response(waits.sent("GET", f"/p/{world.picnic}/fields/new")):
        page.locator(".list__add-field").click()
    dialog, name = page.locator("#dialog"), page.locator("#field-name")
    expect(name).to_be_visible()
    name.fill("Weather")
    with page.expect_response(lambda r: r.url.endswith("/complete")):
        held.release()
    expect(step.row(PICNIC[4])).to_have_count(0)  # the tick's redraw landed: its row left
    still(page)
    kept = dialog.evaluate("(d) => d.open")
    assert kept and name.input_value() == "Weather", f"desk: the dialog open {kept}"
    ok("desk-dialog", "the add-field dialog and its typing kept across a redraw it doesn't answer")

    with page.expect_response(lambda r: re.search(rf"/p/{world.picnic}/fields(\?|$)", r.url)):
        dialog.get_by_role("button", name="Add field").click()
    expect(page.locator("#dialog[open]")).to_have_count(0)
    expect(page.locator("#view .list__head")).to_contain_text("Weather")
    still(page)
    ok("desk-dialog-added", "the field added from the dialog closes it")


def sorted_focus(step: Step, name: str, poem: str) -> None:
    """Under a sort, a title saved with Enter moves its row to its sorted place, and on the
    desk its focus goes with it. On a phone the title is the sheet's, which Enter leaves."""
    page = step.page
    step.go(f"/p/{step.world.night}")
    task = step.world.made[poem]
    before = [r[0] for r in rows(page)].index(f"task-{task}")
    if step.phone:
        step.open(poem)
        title = page.locator(f"#detail-title-{task}")
    else:
        title = step.row(poem).locator("input.task-row__title")
    title.fill(f"Zz {poem}")
    print(f"      {name}: {poem!r} is row {before + 1}, renamed to sort last")
    step.change(f"{name}: sorted rename", lambda: title.press("Enter"))
    after = [r[0] for r in rows(page)].index(f"task-{task}")
    assert after == len(rows(page)) - 1 and after != before, (before, after)
    if step.phone:
        ok(f"{name}-sorted", f"the row renamed in the sheet moved from {before + 1} to last")
        return
    expect(
        page.locator(f".task-row#task-{task}:focus-within"),
        f"{name}: focus didn't follow the renamed row",
    ).to_have_count(1)
    ok(f"{name}-sorted-focus", f"the renamed row moved from {before + 1} to last, focus with it")


def merge_time(browser: Browser, base: str, world: SimpleNamespace) -> None:
    """How long a tick's answer takes from arriving to settled, at the largest list."""
    context = desk(browser, base, viewport=DESK)
    page = context.new_page()
    step10.sign_in(page, "ada")
    step = Step(page, world)
    step.go(f"/p/{world.fair}")
    page.evaluate(
        """() => {
          const now = () => performance.now();
          document.addEventListener('htmx:beforeOnLoad', () => { window.cairnSwap = now(); });
          document.addEventListener('htmx:afterSettle', () => {
            window.cairnMerge = performance.now() - window.cairnSwap;
          });
        }"""
    )
    took = []
    for stall in STALLS[30:35]:
        step.change("merge time", lambda stall=stall: step.tick(stall))
        took.append(page.evaluate("window.cairnMerge"))
    count = len(rows(page))
    print(f"      merge: {', '.join(f'{t:.0f}' for t in took)} ms at {count} rows")
    context.close()
    ok("merge-time", f"median {sorted(took)[len(took) // 2]:.0f} ms at {count} rows")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--port", type=int, default=PORT)
    parser.add_argument("--headed", action="store_true", help="show the browser")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="cairn-redraw-") as scratch:
        data = Path(scratch) / "data"
        world = seed(data)
        with step10.serve(data, args.port) as base, sync_playwright() as playwright:
            browser = engine.launch(playwright, args.headed)
            step10.watch(browser)
            try:
                print(f"step 19 at {DESK['width']} and {PHONE['width']} px against {base}")
                with engine.no_workers():
                    redraw(browser, base, world)
            finally:
                browser.close()
    if logged := step10.taken():
        print(f"step 19 FAILED: the console logged {logged}")
        return 1
    print("step 19 passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
