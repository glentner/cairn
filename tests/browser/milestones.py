"""Smoke step 21: milestones, in a real headless browser, at desktop and phone widths.

    uv run python -m tests.browser.milestones                 # the step; prints each check
    uv run python -m tests.browser.milestones --shots DIR     # and the PR's screenshots

It seeds a fresh data directory like step 10 (`step10.seed`: Ada, an admin, and Bo, who can
see Ada's projects and change nothing in them), adds a Spring Conference to work in (a
finished stretch of groundwork ending in a completed milestone, a stretch of venue work ending
in an open one, the call for papers to make a milestone, and a long-titled milestone with
subtasks, one of them a milestone, beside an ordinary task), and two more of Ada's projects in
other colours, a milestone and a task in each on her own list; serves Cairn on 127.0.0.1 (port
8801 unless --port), and drives Chromium at 1440 by 960 and at 375 by 812 with touch. Each check
says what held before it, then its verdict.

With --shots it photographs the conference's list, completed tasks shown, and the open
milestone's pane, light and dark, on the desk and on a phone (`milestones-list-desk-light`, …,
`milestones-pane-phone-dark`: eight files), and Ada's own list mixing three projects' colours,
a board and a graph, light and dark (`milestones-mine-light`, `milestones-board-dark`, …: six
more).

The pieces (`seed`, `milestones`) are importable, for the full smoke to run as its step 21.
"""

from __future__ import annotations

import argparse
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

from playwright.sync_api import Browser, BrowserContext, Page, expect, sync_playwright

from cairn.db import Database, projects, sections, tasks, views
from cairn.db import dependencies as waits
from cairn.db.activity import Actor
from tests.browser import engine, step10
from tests.browser.dependencies import ring
from tests.browser.sorting import phone
from tests.browser.waits import sent, settle

PORT = 8801
DESK = {"width": 1440, "height": 960}

BUDGET = "Budget approved"
GROUNDWORK = ("Draft the budget", "Ask the board")
VENUE = "Venue selected"
VENUE_WORK = ("Visit three halls", "Compare the quotes", "Hold the date")
CALL = "Call for papers published"
WRITE, REVIEWERS = "Write the call", "Pick the reviewers"
LONG = "Keynote speakers confirmed, with travel booked and the abstracts in the programme"
STEPS = ("Invite the speakers", "Book their travel")
PLAIN = "Order the lanyards"
TRIP = ("Field Trip", "peach", "Collect the forms", "Bus booked")
NEWS = ("Newsletter", "lavender", "Write the lead story", "Issue sent")


def seed(data: Path) -> SimpleNamespace:
    """Step 10's people and the Spring Conference: groundwork done and its milestone completed
    (2/2), venue work part done and its milestone open (1/3), the call and its two tasks to
    come, and a long-titled milestone with subtasks waiting on the venue, beside a plain task."""
    world = step10.seed(data)
    with Database(data / "cairn.db") as db, db.write() as conn:
        ada, who = world.ada, Actor(world.ada)
        conference = projects.create(
            conn, name="Spring Conference", owner_id=ada, visibility="public", colour="sky"
        )
        parts = {name: sections.create(conn, conference, name) for name in ("Groundwork", "Venue")}

        def task(title: str, part: str | None = None) -> int:
            section = parts[part] if part else None
            return tasks.create(
                conn, title=title, created_by=ada, project_id=conference, section_id=section
            )

        made: dict[str, int] = {}
        for title in (*GROUNDWORK, BUDGET):
            made[title] = task(title, "Groundwork")
        for title in (*VENUE_WORK, VENUE):
            made[title] = task(title, "Venue")
        for title in (CALL, WRITE, REVIEWERS, LONG, PLAIN):
            made[title] = task(title)
        for title in STEPS:
            made[title] = tasks.create(conn, title=title, created_by=ada, parent_id=made[LONG])
        for milestone, work in ((BUDGET, GROUNDWORK), (VENUE, VENUE_WORK), (LONG, (VENUE,))):
            tasks.update(conn, made[milestone], {"milestone": True})
            for blocker in work:
                waits.add(conn, who, made[milestone], made[blocker])
        for title in (*GROUNDWORK, BUDGET, VENUE_WORK[0], STEPS[0]):
            tasks.set_done(conn, made[title], True)
        tasks.update(conn, made[STEPS[1]], {"milestone": True})
        for title in (BUDGET, VENUE_WORK[1]):
            tasks.update(conn, made[title], {"assignee_id": ada})
        world.others = {}
        for name, colour, work, milestone, layout in (*TRIP, "board"), (*NEWS, "graph"):
            other = projects.create(
                conn, name=name, owner_id=ada, visibility="public", colour=colour
            )
            for title in (work, milestone):
                made[title] = tasks.create(conn, title=title, created_by=ada, project_id=other)
                tasks.update(conn, made[title], {"assignee_id": ada})
            tasks.update(conn, made[milestone], {"milestone": True})
            waits.add(conn, who, made[milestone], made[work])
            views.set_own(conn, other, ada, "layout", layout)
            world.others[layout] = other
        tasks.set_done(conn, made[NEWS[3]], True)
    world.conference, world.made = conference, made
    return world


# Helpers ---------------------------------------------------------------------------------


def ok(name: str, what: str) -> None:
    print(f"  ok  {name}: {what}")


def given(name: str, what: str) -> None:
    print(f"  ..  {name}: {what}")


def desk(browser: Browser, base: str, **options) -> BrowserContext:
    return browser.new_context(base_url=base, viewport=DESK, **options)


class Conference:
    """One person's page on the Spring Conference, at one width."""

    def __init__(self, page: Page, world: SimpleNamespace) -> None:
        self.page, self.world = page, world

    @property
    def phone(self) -> bool:
        return self.page.viewport_size["width"] < 720

    def list(self, completed: bool = False) -> None:
        self.page.goto(f"/p/{self.world.conference}" + ("?completed=true" if completed else ""))
        settle(self.page)

    def pane(self, title: str) -> None:
        self.page.goto(f"/t/{self.world.made[title]}")
        settle(self.page)
        expect(self.page.locator("#pane .detail")).to_be_visible()

    def row(self, title: str):
        return self.page.locator(f"#task-{self.world.made[title]}")

    def tick(self, title: str):
        """The row's own tick, in its task column."""
        return self.row(title).locator(".list__task > .tick")

    def diamond(self, title: str) -> bool:
        return "tick--milestone" in (self.tick(title).get_attribute("class") or "")

    def pill_diamond(self, title: str) -> bool:
        pill = self.page.locator(f"#detail-done-{self.world.made[title]} .tick")
        return "tick--milestone" in (pill.get_attribute("class") or "")

    def progress(self, title: str) -> tuple[str, str] | None:
        found = self.row(title).locator(".task-row__progress")
        if not found.count():
            return None
        return found.inner_text().strip(), found.get_attribute("aria-label")

    def mark(self, title: str) -> str | None:
        found = self.row(title).locator(".task-row__blocked")
        return found.get_attribute("aria-label") if found.count() else None

    def heading(self) -> str:
        """The pane's "Blocked by" heading as written (its CSS sets it in capitals)."""
        found = self.page.locator("#pane h3", has_text="Blocked by")
        return " ".join(found.text_content().split())

    def radio(self, value: str):
        return self.page.locator(f'#pane input[name="milestone"][value="{value}"]')

    def checked(self) -> str | None:
        """Which of the pane's radios is checked: "No", "Yes", or None when it draws none."""
        if not self.radio("1").count():
            return None
        return (
            "Yes" if self.radio("1").is_checked() else "No" if self.radio("0").is_checked() else ""
        )

    def choose(self, label: str) -> None:
        """Pick "No" or "Yes" in the pane, and wait for the change's answer to land."""
        choice = self.page.locator("#pane .segmented label", has_text=label)
        with self.page.expect_response(lambda r: r.request.method == "POST") as answer:
            choice.tap() if self.phone else choice.click()
        assert answer.value.ok, answer.value.status
        settle(self.page)

    def add(self, title: str, typed: str) -> None:
        """Type the start of a title in the pane's add control, and pick the task it finds."""
        field = self.page.locator("#pane .dep-add input")
        with self.page.expect_response(sent("GET", r"/t/\d+/blockers/choices")):
            field.fill(typed)
        choice = self.page.locator("#pane .dep-add__choices .picker__item", has_text=title)
        expect(choice).to_have_count(1)
        with self.page.expect_response(lambda r: r.request.method == "POST") as answer:
            choice.click()
        assert answer.value.ok, answer.value.status
        settle(self.page)


def view_fits(page: Page, where: str) -> None:
    """Neither the page nor the list's view scrolls sideways."""
    step10.no_sideways(page, where)
    wide, shown = page.evaluate(
        "() => { const v = document.querySelector('.view');"
        " return [v.scrollWidth, v.clientWidth]; }"
    )
    assert wide <= shown, f"{where}: the view is {wide}px wide in {shown}px"


def token(page: Page, name: str) -> str:
    """A colour token as the page computes it, in the page's own scheme."""
    return page.evaluate(
        "name => { const s = document.createElement('span');"
        " s.style.color = `var(--${name})`; document.body.append(s);"
        " const c = getComputedStyle(s).color; s.remove(); return c; }",
        name,
    )


def painted(tick) -> tuple[str, str]:
    """A tick's outline and fill, as computed."""
    outline, fill = tick.evaluate(
        "t => { const s = getComputedStyle(t); return [s.borderTopColor, s.backgroundColor]; }"
    )
    return outline, fill


def in_colour(place: Conference, scheme: str) -> None:
    """Each milestone on Ada's own list (completed shown) is drawn in its project's token: the
    ink in light, the dot in dark; the done one filled with it."""
    shade = "ink" if scheme == "light" else "dot"
    place.page.goto("/?completed=1")
    settle(place.page)
    for title, colour, done in (
        (BUDGET, "sky", True),
        (TRIP[3], TRIP[1], False),
        (NEWS[3], NEWS[1], True),
    ):
        outline, fill = painted(place.tick(title))
        want = token(place.page, f"{colour}-{shade}")
        given("colour", f"{scheme}: {title!r} is {outline} / {fill}; {colour}-{shade} is {want}")
        assert outline == want, (title, outline, want)
        assert not done or fill == want, (title, fill, want)


def shoot(page: Page, shots: Path | None, name: str, full: bool = False) -> None:
    if shots is not None:
        page.wait_for_timeout(300)
        page.screenshot(path=str(shots / f"{name}.png"), full_page=full)


# Step 21 ---------------------------------------------------------------------------------


def milestones(browser: Browser, base: str, world: SimpleNamespace, shots: Path | None = None):
    """Each check prints as it passes; any failure raises."""
    errors: list[str] = []

    def watched(page: Page) -> Page:
        page.on("pageerror", lambda error: errors.append(str(error)))
        return page

    # On the desk: Ada marks the call a milestone from its pane.
    ada = Conference(watched(desk(browser, base).new_page()), world)
    step10.sign_in(ada.page, "ada")
    ada.list()
    ada.page.locator(f"#task-{world.made[CALL]} .task-row__open").click()
    settle(ada.page)
    given(
        "mark", f"the call's radios read {ada.checked()!r}; its tick a diamond: {ada.diamond(CALL)}"
    )
    assert ada.checked() == "No" and not ada.diamond(CALL) and not ada.pill_diamond(CALL)
    ada.choose("Yes")
    assert ada.checked() == "Yes", ada.checked()
    assert ada.diamond(CALL) and ada.pill_diamond(CALL)
    assert ada.tick(CALL).get_attribute("aria-label") == "Mark milestone complete"
    ada.page.reload()
    settle(ada.page)
    assert ada.checked() == "Yes" and ada.diamond(CALL), ada.checked()
    ok("mark", "Yes redraws the row's tick and the pill as diamonds, and holds after a reload")

    given("work", f"the call's row shows {ada.progress(CALL)!r}; its heading {ada.heading()!r}")
    assert ada.progress(CALL) is None
    ada.add(WRITE, "write the c")
    ada.add(REVIEWERS, "pick the rev")
    assert ada.progress(CALL) == ("0/2", "0 of 2 done"), ada.progress(CALL)
    assert ada.heading() == "Blocked by · 0/2", ada.heading()
    assert ada.mark(CALL) is None
    ok("work", 'two tasks it waits on: "0/2" on its row and in its heading, no hourglass')

    given("count", f"the call reads {ada.progress(CALL)!r}; the call writing is open")
    with ada.page.expect_response(lambda r: r.request.method == "POST") as answer:
        ada.tick(WRITE).click()
    assert answer.value.ok, answer.value.status
    settle(ada.page)
    assert ada.progress(CALL) == ("1/2", "1 of 2 done"), ada.progress(CALL)
    assert ada.heading() == "Blocked by · 1/2", ada.heading()
    ok("count", 'ticking one in the list redraws the count to "1/2", row and pane alike')

    dialog = ada.page.locator("#confirm")
    given("complete", f"the call is open; its diamond asks while {ada.progress(CALL)!r}")
    ada.tick(CALL).click()
    expect(dialog).to_be_visible()
    expect(dialog.locator("#confirm-question")).to_have_text(
        "1 open task still blocks this one. Complete it anyway?"
    )
    with ada.page.expect_response(lambda r: r.request.method == "POST") as answer:
        dialog.get_by_role("button", name="Complete anyway").click()
    assert answer.value.ok, answer.value.status
    settle(ada.page)
    done = ada.page.locator(f"#detail-done-{world.made[CALL]}")
    expect(done).to_have_attribute("aria-pressed", "true")
    with ada.page.expect_response(lambda r: r.request.method == "POST") as answer:
        done.click()
    assert answer.value.ok, answer.value.status
    settle(ada.page)
    expect(done).to_have_attribute("aria-pressed", "false")
    assert ada.diamond(CALL) and ada.progress(CALL) == ("1/2", "1 of 2 done")
    ok("complete", "the diamond asks first, completes on OK; the pill reopens it, count kept")

    given("unmark", f"the call's radios read {ada.checked()!r}")
    ada.choose("No")
    assert ada.checked() == "No", ada.checked()
    assert not ada.diamond(CALL) and not ada.pill_diamond(CALL)
    assert ada.progress(CALL) is None and ada.mark(CALL) == "Blocked by 1 open task"
    assert ada.heading() == "Blocked by", ada.heading()
    ada.page.reload()
    settle(ada.page)
    assert ada.checked() == "No" and not ada.diamond(CALL)
    ok("unmark", "No brings the circle and the hourglass back, and holds after a reload")

    # On a phone: the targets, the row's height, and nothing sideways.
    small = Conference(watched(phone(browser, base).new_page()), world)
    step10.sign_in(small.page, "ada")
    small.pane(VENUE)
    labels = small.page.locator("#pane .segmented label span")
    sizes = [labels.nth(i).bounding_box() for i in range(labels.count())]
    given("phone-control", f"the radios' labels are {[(b['width'], b['height']) for b in sizes]}")
    assert len(sizes) == 2 and all(b["height"] >= 44 for b in sizes), sizes
    small.choose("No")
    small.choose("Yes")
    assert small.checked() == "Yes"
    view_fits(small.page, "the venue's pane on a phone")
    ok("phone-control", "No and Yes are 44 px tall to a thumb, and a tap on each lands")

    small.list()
    given("phone-diamond", f"the venue's tick is {small.tick(VENUE).get_attribute('class')!r}")
    assert small.diamond(VENUE)
    ring(small.page, small.tick(VENUE), "the venue's diamond")
    ok("phone-diamond", "the diamond's ring answers 21 px from its centre")

    given("phone-row", f"the long milestone reads {small.progress(LONG)!r} beside its subtasks")
    assert small.progress(LONG) == ("0/1", "0 of 1 done")
    assert small.row(LONG).locator(".task-row__subs").inner_text().strip() == "1/2"
    tall = small.row(LONG).bounding_box()["height"]
    short = small.row(PLAIN).bounding_box()["height"]
    assert tall == short, f"the long milestone is {tall}px tall, a task {short}px"
    count = small.row(LONG).locator(".task-row__progress").bounding_box()
    assert count["x"] + count["width"] <= 375, count
    view_fits(small.page, "the conference on a phone")
    ok("phone-row", f"a milestone with a long title and two counts is {tall:.0f}px, as a task is")

    desk_view = Conference(ada.page, world)
    desk_view.list()
    view_fits(desk_view.page, "the conference on the desk")
    ok("desk-row", "the list doesn't scroll sideways on the desk either")

    # In line: a milestone's title starts where a task's does, in a row and a subtask line.
    def left(where) -> float:
        return where.bounding_box()["x"]

    def name(title: str):
        return desk_view.row(title).locator(".task-row__name")

    rows = [(left(name(a)), left(name(b))) for a, b in ((VENUE, VENUE_WORK[1]), (LONG, PLAIN))]
    desk_view.pane(LONG)
    lines = [
        left(desk_view.page.locator(f"#subtask-{world.made[title]} .subtask__title"))
        for title in STEPS
    ]
    desk_view.page.goto(f"/p/{world.others['board']}")
    settle(desk_view.page)
    cards = [
        left(desk_view.page.locator(f"#task-{world.made[title]} .task-card__title"))
        for title in TRIP[2:]
    ]
    given("line-up", f"rows' titles start at {rows}; subtask lines' at {lines}; cards' at {cards}")
    assert all(abs(a - b) < 0.5 for a, b in rows), rows
    assert abs(lines[0] - lines[1]) < 0.5, lines
    assert abs(cards[0] - cards[1]) < 0.5, cards
    ok("line-up", "a milestone's title starts where a task's does: row, subtask line, card")

    # In colour: its project's, in the project's list and on a list mixing three projects.
    desk_view.list(completed=True)
    want = token(desk_view.page, "sky-ink")
    looks = {title: painted(desk_view.tick(title)) for title in (VENUE, BUDGET)}
    given("colour", f"the venue and the budget are {looks}; sky-ink is {want}")
    assert looks[VENUE][0] == want and looks[BUDGET] == (want, want), looks
    in_colour(desk_view, "light")
    dark = Conference(watched(desk(browser, base, color_scheme="dark").new_page()), world)
    step10.sign_in(dark.page, "ada")
    in_colour(dark, "dark")
    dark.page.context.close()
    ok("colour", "each diamond takes its own project's ink in light and its dot in dark")

    # Bo reads it all, and changes none of it.
    bo = Conference(watched(phone(browser, base).new_page()), world)
    step10.sign_in(bo.page, "bo")
    bo.pane(VENUE)
    said = bo.page.locator(f"#milestone-{world.made[VENUE]}")
    given("view-only", f"Bo's pane reads {said.inner_text()!r}, radios: {bo.checked()!r}")
    assert said.inner_text().strip() == "Yes" and bo.checked() is None
    bo.list()
    assert "tick--still" in bo.tick(VENUE).get_attribute("class") and bo.diamond(VENUE)
    assert bo.progress(VENUE) == ("1/3", "1 of 3 done"), bo.progress(VENUE)
    ok("view-only", 'Bo reads "Yes", a still diamond and "1/3", with nothing to press')
    bo.page.context.close()

    if shots is not None:
        photograph(browser, base, world, shots)
        ok("shots", f"fourteen in {shots}")

    ada.page.context.close()
    small.page.context.close()
    assert not errors, errors


def photograph(browser: Browser, base: str, world: SimpleNamespace, shots: Path) -> None:
    """The PR's screenshots, light and dark: the conference's list and the venue's pane on the
    desk and a phone, and on the desk Ada's own list, the trip's board and the newsletter's
    graph."""
    for scheme in ("light", "dark"):
        for width, make in (("desk", desk), ("phone", phone)):
            place = Conference(make(browser, base, color_scheme=scheme).new_page(), world)
            step10.sign_in(place.page, "ada")
            place.list(completed=True)
            shoot(place.page, shots, f"milestones-list-{width}-{scheme}", width == "phone")
            place.pane(VENUE)
            shoot(place.page, shots, f"milestones-pane-{width}-{scheme}")
            if width == "desk":
                for where, url in (
                    ("mine", "/?completed=1"),
                    ("board", f"/p/{world.others['board']}"),
                    ("graph", f"/p/{world.others['graph']}?completed=true"),
                ):
                    place.page.goto(url)
                    settle(place.page)
                    shoot(place.page, shots, f"milestones-{where}-{scheme}")
            place.page.context.close()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--port", type=int, default=PORT)
    parser.add_argument("--shots", type=Path, default=None, help="save screenshots here")
    parser.add_argument("--headed", action="store_true", help="show the browser")
    args = parser.parse_args()
    if args.shots:
        args.shots.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="cairn-milestones-") as scratch:
        data = Path(scratch) / "data"
        world = seed(data)
        with step10.serve(data, args.port) as base, sync_playwright() as playwright:
            browser = engine.launch(playwright, args.headed)
            step10.watch(browser)
            try:
                print(f"step 21 at {DESK['width']} and 375 px against {base}")
                milestones(browser, base, world, args.shots)
            finally:
                browser.close()
    if logged := step10.taken():
        print(f"step 21 FAILED: the console logged {logged}")
        return 1
    print("step 21 passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
