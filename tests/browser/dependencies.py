"""Smoke step 20: what a task waits on, in a real headless browser, at desktop and phone widths.

    uv run python -m tests.browser.dependencies                 # the step; prints each check
    uv run python -m tests.browser.dependencies --shots DIR     # and the PR's screenshots

It seeds a fresh data directory like step 10 (`step10.seed`: Ada, an admin, and Bo, who can
see Ada's projects and change nothing in them), adds a Winter School to work in (the lecturers
wait on the rooms; the welcome letters wait on the lecturers; a long-titled task waits on the
rooms too), serves Cairn on 127.0.0.1 (port 8800 unless --port), and drives Chromium at 1440
by 960 and at 375 by 812 with touch. Each check says what held before it, then its verdict.

With --shots it photographs the lecturers' pane (both lists) and the school's list with its
marked rows, light and dark, on the desk and on a phone (`dependencies-pane-desk-light`, …,
`dependencies-list-phone-dark`: eight files).

The pieces (`seed`, `dependencies`) are importable, for the full smoke to run as its step 20.
"""

from __future__ import annotations

import argparse
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

from playwright.sync_api import Browser, BrowserContext, Page, expect, sync_playwright

from cairn.db import Database, projects, tasks
from cairn.db import dependencies as waits
from cairn.db.activity import Actor
from tests.browser import engine, step10
from tests.browser.sorting import phone
from tests.browser.waits import sent, settle

PORT = 8800
DESK = {"width": 1440, "height": 960}

LECTURERS = "Confirm the lecturers"
ROOMS = "Book the seminar rooms"
TIMETABLE = "Print the timetable"
LETTERS = "Send the welcome letters"
GRANTS = "Arrange the travel grants for the visiting students and their own supervisors"
BADGES = "Order the name badges"
TITLES = (LECTURERS, ROOMS, TIMETABLE, LETTERS, GRANTS, BADGES)
# Who waits on whom, as seeded: (the waiting task, its blocker).
SEEDED = ((LECTURERS, ROOMS), (LETTERS, LECTURERS), (GRANTS, ROOMS))


def seed(data: Path) -> SimpleNamespace:
    """Step 10's people and the Winter School, its tasks waiting as `SEEDED` says."""
    world = step10.seed(data)
    with Database(data / "cairn.db") as db, db.write() as conn:
        school = projects.create(
            conn, name="Winter School", owner_id=world.ada, visibility="public", colour="sky"
        )
        made = {
            title: tasks.create(conn, title=title, created_by=world.ada, project_id=school)
            for title in TITLES
        }
        for waiting, blocker in SEEDED:
            waits.add(conn, Actor(world.ada), made[waiting], made[blocker])
    world.school, world.made = school, made
    return world


# Helpers ---------------------------------------------------------------------------------


def ok(name: str, what: str) -> None:
    print(f"  ok  {name}: {what}")


def given(name: str, what: str) -> None:
    print(f"  ..  {name}: {what}")


def desk(browser: Browser, base: str, **options) -> BrowserContext:
    return browser.new_context(base_url=base, viewport=DESK, **options)


class School:
    """One person's page on the Winter School, at one width."""

    def __init__(self, page: Page, world: SimpleNamespace) -> None:
        self.page, self.world = page, world

    def list(self) -> None:
        self.page.goto(f"/p/{self.world.school}")
        settle(self.page)

    def pane(self, title: str) -> None:
        """A task's own address: its pane, beside its project's list."""
        self.page.goto(f"/t/{self.world.made[title]}")
        settle(self.page)
        expect(self.detail()).to_be_visible()

    def detail(self):
        return self.page.locator("#pane .detail")

    def row(self, title: str):
        return self.page.locator(f"#task-{self.world.made[title]}")

    def mark(self, title: str) -> str | None:
        mark = self.row(title).locator(".task-row__blocked")
        return mark.get_attribute("aria-label") if mark.count() else None

    def entries(self, which: str, title: str) -> list[str]:
        """The titles in a pane's "Blocked by" or "Blocking" list."""
        found = self.page.locator(f"#{which}-{self.world.made[title]} .subtask__title")
        return [text.strip() for text in found.all_inner_texts()]

    def tap(self, locator) -> None:
        if self.phone:
            locator.tap()
        else:
            locator.click()

    @property
    def phone(self) -> bool:
        return self.page.viewport_size["width"] < 720

    def add(self, title: str, typed: str) -> None:
        """Type the start of a title in the pane's add control, and pick the task it finds."""
        field = self.page.locator("#pane .dep-add input")
        with self.page.expect_response(sent("GET", r"/t/\d+/blockers/choices")):
            field.fill(typed)
        choice = self.page.locator("#pane .dep-add__choices .picker__item", has_text=title)
        expect(choice).to_have_count(1)
        with self.page.expect_response(lambda r: r.request.method == "POST") as answer:
            self.tap(choice)
        assert answer.value.ok, answer.value.status
        settle(self.page)

    def remove(self, waiting: str, blocker: str) -> None:
        listed = self.page.locator(f"#blocked-by-{self.world.made[waiting]}")
        button = listed.get_by_role("button", name=f"No longer waits on {blocker}")
        with self.page.expect_response(lambda r: r.request.method == "POST") as answer:
            self.tap(button)
        assert answer.value.ok, answer.value.status
        settle(self.page)

    def completed(self, title: str) -> bool:
        return self.row(title).locator(".tick").first.get_attribute("aria-checked") == "true"


def ring(page: Page, locator, where: str) -> None:
    """A small glyph's touch target: the points 21 px from its centre still find it."""
    # Centred, so each probe 21 px away lies inside the viewport, not past its edge.
    locator.evaluate("(el) => el.scrollIntoView({block: 'center', inline: 'center'})")
    box = locator.bounding_box()
    middle = (box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    missed = locator.evaluate(
        """(el, [x, y]) => [[-21, 0], [21, 0], [0, -21], [0, 21]].flatMap(([dx, dy]) => {
             const hit = document.elementFromPoint(x + dx, y + dy);
             if (el.contains(hit)) return [];
             const name = hit ? hit.tagName.toLowerCase() + (hit.className ? '.' +
               String(hit.className).trim().split(/\\s+/).join('.') : '') : 'nothing';
             return [`(${dx}, ${dy}) on ${name}`];
           })""",
        list(middle),
    )
    assert not missed, (
        f"{where}: a point 21 px from its centre misses it: {'; '.join(missed)}; its box {box}"
    )


def same_height(school: School, marked: str, plain: str, where: str) -> None:
    tall = school.row(marked).bounding_box()["height"]
    short = school.row(plain).bounding_box()["height"]
    assert tall == short, f"{where}: a marked row is {tall}px tall, an unmarked one {short}px"


def shoot(page: Page, shots: Path | None, name: str, full: bool = False) -> None:
    if shots is not None:
        page.wait_for_timeout(300)
        page.screenshot(path=str(shots / f"{name}.png"), full_page=full)


# Step 20 ---------------------------------------------------------------------------------


def dependencies(browser: Browser, base: str, world: SimpleNamespace, shots: Path | None = None):
    """Each check prints as it passes; any failure raises."""
    errors: list[str] = []

    def watched(page: Page) -> Page:
        page.on("pageerror", lambda error: errors.append(str(error)))
        return page

    one, two = "Blocked by 1 open task", "Blocked by 2 open tasks"

    # On the desk: Ada adds a blocker by its title and takes it off again.
    ada = School(watched(desk(browser, base).new_page()), world)
    step10.sign_in(ada.page, "ada")
    ada.pane(LECTURERS)
    given("desk-add", f"the lecturers wait on {ada.entries('blocked-by', LECTURERS)}")
    assert ada.entries("blocked-by", LECTURERS) == [ROOMS]
    assert ada.entries("blocking", LECTURERS) == [LETTERS]
    assert ada.mark(LECTURERS) == one
    ada.add(TIMETABLE, "print the ti")
    assert ada.entries("blocked-by", LECTURERS) == [ROOMS, TIMETABLE]
    assert ada.mark(LECTURERS) == two, ada.mark(LECTURERS)
    assert ada.page.locator("#pane .dep-add input").input_value() == ""
    expect(ada.page.locator("#pane .dep-add__choices .picker__item")).to_have_count(0)
    ok("desk-add", "a picked title adds it, the field empties, and the row's mark counts two")

    given("desk-remove", f"the lecturers wait on {ada.entries('blocked-by', LECTURERS)}")
    ada.remove(LECTURERS, TIMETABLE)
    assert ada.entries("blocked-by", LECTURERS) == [ROOMS]
    assert ada.mark(LECTURERS) == one, ada.mark(LECTURERS)
    ok("desk-remove", "its remove button takes it off, and the mark counts one again")

    given("desk-cycle", f"the letters wait on the lecturers ({ada.entries('blocking', LECTURERS)})")
    toast = ada.page.locator("#toast")
    with step10.expect_refusal(400):
        field = ada.page.locator("#pane .dep-add input")
        with ada.page.expect_response(sent("GET", r"/t/\d+/blockers/choices")):
            field.fill("send the wel")
        choice = ada.page.locator("#pane .dep-add__choices .picker__item", has_text=LETTERS)
        with ada.page.expect_response(lambda r: r.request.method == "POST") as answer:
            choice.click()
        assert answer.value.status == 400, answer.value.status
        expect(toast).to_have_text(f"“{LETTERS}” already waits on “{LECTURERS}”.")
    settle(ada.page)
    assert ada.entries("blocked-by", LECTURERS) == [ROOMS]
    assert ada.page.locator("#pane .dep-add input").input_value() == "send the wel"
    ada.page.locator("#pane .dep-add input").fill("")
    ok("desk-cycle", "a loop is refused in the toast, naming who waits; the typing stays")

    ada.list()
    no_sideways = step10.no_sideways
    given("desk-mark", f"the grants row says {ada.mark(GRANTS)!r}, the badges' row nothing")
    assert ada.mark(GRANTS) == one and ada.mark(BADGES) is None
    same_height(ada, GRANTS, BADGES, "the desk")
    no_sideways(ada.page, "the school on the desk")
    ok("desk-mark", "a marked row is as tall as an unmarked one, and nothing scrolls sideways")

    # On a phone: the same, by touch, and the targets big enough for a thumb.
    small = School(watched(phone(browser, base).new_page()), world)
    step10.sign_in(small.page, "ada")
    small.pane(LECTURERS)
    remove = small.page.get_by_role("button", name=f"No longer waits on {ROOMS}")
    given("phone-targets", f"the rooms' remove button is {remove.bounding_box()['width']}px wide")
    ring(small.page, remove, "the remove button")
    field = small.page.locator("#pane .dep-add input")
    with small.page.expect_response(sent("GET", r"/t/\d+/blockers/choices")):
        field.fill("print")
    choice = small.page.locator("#pane .dep-add__choices .picker__item", has_text=TIMETABLE)
    height = choice.bounding_box()["height"]
    assert height >= 44, f"a choice is {height}px tall"
    assert field.bounding_box()["height"] >= 44, field.bounding_box()
    ok("phone-targets", f"the remove button's ring reaches 21 px out; a choice is {height:.0f}px")

    given("phone-add", f"the lecturers wait on {small.entries('blocked-by', LECTURERS)}")
    with small.page.expect_response(lambda r: r.request.method == "POST") as answer:
        choice.tap()
    assert answer.value.ok, answer.value.status
    settle(small.page)
    assert small.entries("blocked-by", LECTURERS) == [ROOMS, TIMETABLE]
    assert field.input_value() == ""
    small.remove(LECTURERS, TIMETABLE)
    assert small.entries("blocked-by", LECTURERS) == [ROOMS]
    no_sideways(small.page, "the lecturers' pane on a phone")
    ok("phone-add", "a tap on a choice adds it and a tap on its remove button takes it off")

    small.list()
    grants = small.row(GRANTS).locator(".task-row__title, .task-row__name").first
    given("phone-mark", f"the grants title is {grants.bounding_box()['width']:.0f}px wide")
    assert small.mark(GRANTS) == one
    mark = small.row(GRANTS).locator(".task-row__blocked").bounding_box()
    assert mark["x"] + mark["width"] <= 375, mark
    same_height(small, GRANTS, BADGES, "a phone")
    no_sideways(small.page, "the school on a phone")
    ok("phone-mark", "the long title's mark stays in the row, its height held, nothing sideways")

    # Bo sees the marks, and nothing he could change.
    for name, make in (("desk", desk), ("phone", phone)):
        bo = School(watched(make(browser, base).new_page()), world)
        step10.sign_in(bo.page, "bo")
        bo.list()
        given(f"{name}-view-only", f"Bo's grants row says {bo.mark(GRANTS)!r}")
        assert bo.mark(GRANTS) == one and bo.mark(LECTURERS) == one
        same_height(bo, GRANTS, BADGES, f"Bo's {name}")
        no_sideways(bo.page, f"Bo's {name}")
        bo.pane(LECTURERS)
        assert bo.entries("blocked-by", LECTURERS) == [ROOMS]
        for control in (".dep-add", ".dep__remove"):
            assert bo.page.locator(f"#pane {control}").count() == 0, control
        ok(f"{name}-view-only", "Bo sees the marks and both lists, and nothing to change")
        bo.page.context.close()

    if shots is not None:
        for scheme in ("light", "dark"):
            for width, make in (("desk", desk), ("phone", phone)):
                school = School(make(browser, base, color_scheme=scheme).new_page(), world)
                step10.sign_in(school.page, "ada")
                school.pane(LECTURERS)
                shoot(school.page, shots, f"dependencies-pane-{width}-{scheme}")
                school.list()
                shoot(school.page, shots, f"dependencies-list-{width}-{scheme}", width == "phone")
                school.page.context.close()
        ok("shots", f"eight in {shots}")

    # Ticking a blocked task asks first: Cancel and Escape leave it open, OK completes it.
    page, dialog = ada.page, ada.page.locator("#confirm")
    tick = ada.row(LECTURERS).locator(".tick").first
    asked = "1 open task still blocks this one. Complete it anyway?"
    given("confirm", f"the lecturers are open ({ada.completed(LECTURERS)=}) and wait on rooms")
    posts: list[str] = []
    page.on("request", lambda r: r.method == "POST" and posts.append(r.url))
    for leave in ("Cancel", "Escape"):
        tick.click()
        expect(dialog).to_be_visible()
        expect(dialog.locator("#confirm-question")).to_have_text(asked)
        expect(dialog.locator("[data-confirm-ok]")).to_have_text("Complete anyway")
        if leave == "Cancel":
            dialog.get_by_role("button", name="Cancel").click()
        else:
            page.keyboard.press("Escape")
        expect(dialog).to_be_hidden()
        settle(page)
        assert not posts and not ada.completed(LECTURERS), (leave, posts)
    tick.click()
    with page.expect_response(lambda r: r.request.method == "POST") as answer:
        dialog.get_by_role("button", name="Complete anyway").click()
    assert answer.value.ok, answer.value.status
    settle(page)
    assert ada.row(LECTURERS).count() == 0 or ada.completed(LECTURERS)
    ok("confirm", "the question names the count; Cancel and Escape send nothing; OK completes")

    ada.pane(LECTURERS)
    done = page.locator(f"#detail-done-{world.made[LECTURERS]}")
    given("reopen", f"the lecturers' pane button is pressed ({done.get_attribute('aria-pressed')})")
    assert done.get_attribute("aria-pressed") == "true"
    with page.expect_response(lambda r: r.request.method == "POST") as answer:
        done.click()
    assert answer.value.ok, answer.value.status
    settle(page)
    assert dialog.is_hidden()
    expect(page.locator(f"#detail-done-{world.made[LECTURERS]}")).to_have_attribute(
        "aria-pressed", "false"
    )
    ok("reopen", "reopening a blocked task asks nothing")

    ada.list()
    given("blocker-done", f"the grants row says {ada.mark(GRANTS)!r}; the rooms are open")
    with page.expect_response(lambda r: r.request.method == "POST") as answer:
        ada.row(ROOMS).locator(".tick").first.click()
    assert answer.value.ok, answer.value.status
    settle(page)
    assert ada.mark(GRANTS) is None and ada.mark(LECTURERS) is None, ada.mark(GRANTS)
    ok("blocker-done", "ticking the rooms takes the mark off both rows that waited on them")
    ada.page.context.close()
    small.page.context.close()
    assert not errors, errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--port", type=int, default=PORT)
    parser.add_argument("--shots", type=Path, default=None, help="save screenshots here")
    parser.add_argument("--headed", action="store_true", help="show the browser")
    args = parser.parse_args()
    if args.shots:
        args.shots.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="cairn-dependencies-") as scratch:
        data = Path(scratch) / "data"
        world = seed(data)
        with step10.serve(data, args.port) as base, sync_playwright() as playwright:
            browser = engine.launch(playwright, args.headed)
            step10.watch(browser)
            try:
                print(f"step 20 at {DESK['width']} and 375 px against {base}")
                dependencies(browser, base, world, args.shots)
            finally:
                browser.close()
    if logged := step10.taken():
        print(f"step 20 FAILED: the console logged {logged}")
        return 1
    print("step 20 passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
