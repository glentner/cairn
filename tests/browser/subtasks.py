"""Smoke step 16: subtasks opened in a project's list, in a real headless browser, at desktop
and phone widths.

    uv run python -m tests.browser.subtasks                 # the step; prints each check
    uv run python -m tests.browser.subtasks --shots DIR     # and the PR's screenshots into DIR

It seeds a fresh data directory like step 10 (`step10.seed`: Ada, an admin, and Bo, who can
see Ada's projects and change nothing in them), adds a Summer Fair to work in (Booths and
Stage, a Notes text column and a Status single select; a parent with three subtasks and a
sub-subtask, a six-level chain, plain rows) and a Harvest Festival for the screenshots
(sectioned, grouped by Status, sorted by due date in Ada's view, with one task open), serves
Cairn on 127.0.0.1 (port 8796 unless --port), and drives Chromium at 1280 by 900 and at 375
by 812 with touch. Every row opened here is opened by its chevron, and what the server kept
is read back by loading the page again.

With --shots it photographs the festival at both widths, light and dark
(`subtasks-desk-light`, `subtasks-desk-dark`, `subtasks-phone-light`, `subtasks-phone-dark`),
and Bo's view-only phone (`subtasks-phone-viewonly-light`).

The pieces (`seed`, `subtasks`) are importable, for the full smoke to run as its step 16.
"""

from __future__ import annotations

import argparse
import itertools
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

from playwright.sync_api import Browser, Page, expect, sync_playwright

from cairn.db import Database, fields, projects, sections, tasks, views
from tests.browser import engine, step10
from tests.browser.sorting import phone
from tests.browser.waits import sent, settle

PORT = 8796
DESK = {"width": 1280, "height": 900}
PHONE = {"width": 375, "height": 812}

PARENT = "Set up the booths"
KIDS = ("Rent the tables", "Hang the banners", "Find volunteers")
GRANDKID = "Buy the rope"
CHAIN = ("Plan the parade", "Choose the route", "Close the streets", "Hire the marshals")
CHAIN += ("Brief the marshals", "Print the vests", "Count the vests")
PLAIN = ("Print the map", "Order the ice")

# The festival, for the screenshots: (section, status, title, due, subtasks).
HARVEST = (
    ("Market", "Booked", "Book the farm stalls", "2026-09-04", ("Call the growers",)),
    ("Market", "Booked", "Rent the market tents", "2026-09-02", ()),
    (
        "Market",
        "Planning",
        "Lay out the market",
        "2026-09-08",
        ("Measure the square", "Mark the stall spots", "Plan the power lines"),
    ),
    ("Market", "Planning", "Find a cider press", None, ()),
    ("Music", "Booked", "Book the fiddle band", "2026-09-10", ("Send the contract",)),
    ("Music", "Planning", "Build the hay-bale stage", "2026-09-12", ()),
)


def seed(data: Path) -> SimpleNamespace:
    """Step 10's people, the Summer Fair to work in, and the Harvest Festival for the
    screenshots, grouped by Status and sorted by due date in Ada's view, one task open."""
    world = step10.seed(data)
    with Database(data / "cairn.db") as db, db.write() as conn:
        ada = world.ada

        def task(title: str, project: int, section: int | None) -> int:
            return tasks.create(
                conn, title=title, created_by=ada, project_id=project, section_id=section
            )

        def sub(title: str, parent: int) -> int:
            return tasks.create(conn, title=title, created_by=ada, parent_id=parent)

        fair = projects.create(
            conn, name="Summer Fair", owner_id=ada, visibility="public", colour="sky"
        )
        booths, stage = sections.create(conn, fair, "Booths"), sections.create(conn, fair, "Stage")
        notes = fields.create(conn, name="Notes", type="text", created_by=ada)
        status = fields.create(conn, name="Status", type="single_select", created_by=ada)
        planning = fields.add_option(conn, status, "Planning", "sky")
        booked = fields.add_option(conn, status, "Booked", "mint")
        fields.add_column(conn, fair, notes)
        fields.add_column(conn, fair, status)
        made = {PARENT: task(PARENT, fair, booths)}
        for title in KIDS:
            made[title] = sub(title, made[PARENT])
        tasks.update(conn, made[KIDS[0]], {"assignee_id": ada, "due_date": "2026-07-03"})
        made[GRANDKID] = sub(GRANDKID, made[KIDS[1]])
        status_f = fields.get(conn, status)
        fields.set_value(conn, made[KIDS[0]], status_f, str(booked))
        for title in PLAIN:
            made[title] = task(title, fair, booths)
        made[CHAIN[0]] = task(CHAIN[0], fair, stage)
        for above, title in itertools.pairwise(CHAIN):
            made[title] = sub(title, made[above])

        festival = projects.create(
            conn, name="Harvest Festival", owner_id=ada, visibility="public", colour="butter"
        )
        festival_parts = {n: sections.create(conn, festival, n) for n in ("Market", "Music")}
        fields.add_column(conn, festival, status)
        opened = []
        for part, state, title, due, kids in HARVEST:
            made[title] = task(title, festival, festival_parts[part])
            tasks.update(conn, made[title], {"due_date": due, "assignee_id": ada})
            state_id = planning if state == "Planning" else booked
            fields.set_value(conn, made[title], status_f, str(state_id))
            for kid in kids:
                made[kid] = sub(kid, made[title])
                fields.set_value(conn, made[kid], status_f, str(planning))
            if title == "Lay out the market":
                opened.append(made[title])
                tasks.set_done(conn, made[kids[0]], True)
        views.set_own(conn, festival, ada, "group", f"field:{status}")
        views.set_own(conn, festival, ada, "sort", "due:asc")
        views.set_own(conn, festival, ada, views.EXPANDED, opened)
    world.fair, world.festival, world.notes, world.made = fair, festival, notes, made
    world.booths = booths
    return world


# Helpers ---------------------------------------------------------------------------------


def desk(browser: Browser, base: str, **options):
    return browser.new_context(base_url=base, viewport=DESK, **options)


def row_of(page: Page, task_id: int):
    return page.locator(f"#task-{task_id}")


def chevron(page: Page, task_id: int):
    return page.locator(f"#chev-{task_id}")


def toggle(page: Page, task_id: int, tap: bool = False) -> None:
    """Open or close a task by its chevron, and wait for its branch to come back."""
    keys = not tap and engine.webkit()
    if keys:
        # Safari doesn't focus a button it clicks, as Chromium does (its mousedown even takes
        # the focus away), and the checks after a click are that the redraw keeps the focus
        # where a click puts it: so the chevron is focused and pressed, as a keyboard opens it.
        engine.instead("chevron focus", "focused and pressed: Safari doesn't focus a click")
    with page.expect_response(sent("POST", rf"/p/\d+/view/expanded/{task_id}")) as got:
        if tap:
            chevron(page, task_id).tap()
        elif keys:
            chevron(page, task_id).focus()
            chevron(page, task_id).press("Enter")
        else:
            chevron(page, task_id).click()
    assert got.value.ok, got.value.status
    settle(page)


# What a chevron's swap did to the page: the view transitions it started, and on each frame for
# 600 ms its branch's height and whether its row was less than opaque.
SWAPPED = """(id) => {
  const seen = (window.cairnSwapped = {started: window.cairnStill.started, faded: 0, heights: []});
  const until = performance.now() + 600;
  const sample = () => {
    const branch = document.getElementById("branch-" + id);
    if (branch) {
      seen.heights.push(Math.round(branch.getBoundingClientRect().height));
      const row = document.getElementById("task-" + id);
      for (let e = row; e && e !== document.body; e = e.parentElement) {
        if (+getComputedStyle(e).opacity < 0.99) { seen.faded += 1; break; }
      }
    }
    if (performance.now() < until) requestAnimationFrame(sample);
  };
  requestAnimationFrame(sample);
}"""


def drawer(page: Page, task_id: int) -> tuple[int, int, list[int]]:
    """Open or close a task by its chevron; the view transitions that started, the frames its
    row was faded on, and the heights between its first and last that its branch showed."""
    page.evaluate(SWAPPED, task_id)
    toggle(page, task_id)
    page.wait_for_timeout(650)
    seen = page.evaluate("window.cairnSwapped")
    started = page.evaluate("window.cairnStill.started") - seen["started"]
    heights = seen["heights"]
    between = [
        h for h in heights if min(heights[0], heights[-1]) < h < max(heights[0], heights[-1])
    ]
    return started, seen["faded"], between


def kids(page: Page, task_id: int) -> list[int]:
    """The rows directly under an open task, in order."""
    return page.eval_on_selector_all(
        f"#kids-{task_id} > .task-branch > .task-row", "els => els.map((e) => +e.dataset.taskId)"
    )


def tick_left(page: Page, task_id: int) -> float:
    return row_of(page, task_id).locator(".tick").bounding_box()["x"]


def count_of(page: Page, task_id: int) -> str:
    return row_of(page, task_id).locator(".task-row__subs").inner_text().strip()


def no_sideways(page: Page, where: str) -> None:
    wide, view = page.evaluate("[document.documentElement.scrollWidth, innerWidth]")
    assert wide <= view, f"{where}: the page is {wide}px wide in a {view}px viewport"


def shoot(page: Page, shots: Path | None, name: str, full: bool = False) -> None:
    if shots is not None:
        page.wait_for_timeout(300)
        page.screenshot(path=str(shots / f"{name}.png"), full_page=full)


# Step 16 ---------------------------------------------------------------------------------


def subtasks(browser: Browser, base: str, world: SimpleNamespace, shots: Path | None = None):
    """Each check prints as it passes; any failure raises."""

    def ok(name: str, what: str) -> None:
        print(f"  ok  {name}: {what}")

    m = world.made
    fair = f"/p/{world.fair}"
    parent, chain = m[PARENT], [m[t] for t in CHAIN]
    errors: list[str] = []

    ada = desk(browser, base).new_page()
    ada.on("pageerror", lambda error: errors.append(str(error)))
    step10.sign_in(ada, "ada")
    ada.goto(fair)
    settle(ada)

    # Checkboxes line up, with and without a chevron, and on a row just added.
    add = ada.locator(f"#section-{world.booths} .section__body > .add-task input[name=title]")
    add.fill("Rope off the lawn")
    with ada.expect_response(lambda r: r.url.endswith(f"/p/{world.fair}/tasks")):
        add.press("Enter")
    settle(ada)
    fresh = ada.locator(".task-row").filter(
        has=ada.locator('input.task-row__title[value="Rope off the lawn"]')
    )
    lefts = {tick_left(ada, t) for t in (parent, m[PLAIN[0]], m[PLAIN[1]], chain[0])}
    lefts.add(fresh.locator(".tick").bounding_box()["x"])
    assert len(lefts) == 1, lefts
    assert (
        chevron(ada, parent).is_visible()
        and not row_of(ada, m[PLAIN[0]]).locator(".task-row__chev").count()
    )
    ok("checkboxes-line-up", f"every top-level row's checkbox at x={lefts.pop():.0f}")

    # Opening a row draws its subtasks as full rows beneath it.
    assert chevron(ada, parent).get_attribute("aria-expanded") == "false"
    toggle(ada, parent)
    expect(chevron(ada, parent)).to_have_attribute("aria-expanded", "true")
    assert kids(ada, parent) == [m[t] for t in KIDS], kids(ada, parent)
    for kid in KIDS:
        assert row_of(ada, m[kid]).locator(".fcell").count() == 2, kid
    expect(chevron(ada, parent)).to_be_focused()
    ok("expand", f"{len(KIDS)} subtask rows with both field cells, focus kept on the chevron")

    # A branch opens and closes in place like a drawer: no view transition, no fade on its row
    # (sent again as it was), and its height passes through the frames between; with reduced
    # motion it shows the end at once.
    for act in ("closing", "opening"):
        started, faded, between = drawer(ada, parent)
        assert (started, faded) == (0, 0), (act, started, faded)
        assert between, (act, "no frame between", between)
    ada.emulate_media(reduced_motion="reduce")
    for act in ("closing", "opening"):
        started, faded, between = drawer(ada, parent)
        assert (started, faded, between) == (0, 0, []), (act, "reduced", started, faded, between)
    ada.emulate_media(reduced_motion="no-preference")
    expect(chevron(ada, parent)).to_have_attribute("aria-expanded", "true")
    ok("drawer", "a branch opens and closes by its height, with no transition or fade")

    toggle(ada, m[KIDS[1]])
    assert kids(ada, m[KIDS[1]]) == [m[GRANDKID]]
    nested = ada.locator(f"#kids-{parent} #kids-{m[KIDS[1]]} #task-{m[GRANDKID]}")
    expect(nested).to_have_count(1)
    ok("expand-nested", "a sub-subtask opens inside its parent, inside its own")

    # j and k walk the rows as drawn, subtasks under their parents.
    ada.locator(".view__header h1").click()
    shown = ada.eval_on_selector_all(
        "#view .task-row", "els => els.filter((e) => e.offsetParent).map((e) => e.id)"
    )
    walked = []
    for _ in shown:
        ada.keyboard.press("j")
        walked.append(ada.eval_on_selector("#view .task-row.is-selected", "e => e.id"))
    assert walked == shown, (walked, shown)
    ada.keyboard.press("k")
    assert ada.eval_on_selector("#view .task-row.is-selected", "e => e.id") == shown[-2]
    ok("jk-walks-drawn-order", f"j walks all {len(shown)} drawn rows in order, k steps back")
    ada.goto(fair)  # a fresh page: no row selected, so Enter in a field opens nothing
    settle(ada)

    # Editing in place: a subtask's title, and its text cell.
    title = row_of(ada, m[KIDS[2]]).locator("input.task-row__title")
    title.fill("Find ten volunteers")
    with ada.expect_response(lambda r: r.url.endswith(f"/t/{m[KIDS[2]]}")):
        title.press("Enter")
    cell = ada.locator(f"#fv-row-{m[KIDS[2]]}-{world.notes} input.fval__input")
    cell.fill("Ask the scouts")
    with ada.expect_response(sent("POST", f"/t/{m[KIDS[2]]}/fields/{world.notes}")):
        cell.press("Enter")
    settle(ada)
    ada.goto(fair)  # the list itself: a title edit pushes its task's URL, as on any row
    settle(ada)
    expect(row_of(ada, m[KIDS[2]]).locator("input.task-row__title")).to_have_value(
        "Find ten volunteers"
    )
    expect(ada.locator(f"#fv-row-{m[KIDS[2]]}-{world.notes} input.fval__input")).to_have_value(
        "Ask the scouts"
    )
    ok("edit-in-place", "a subtask's title by Enter and its text cell, kept on reload")

    # Ticking a subtask moves its parent's count, with no reload; with "Show completed" off,
    # the ticked subtask leaves.
    before = count_of(ada, parent)
    ada.evaluate("window.__same = true")
    with ada.expect_response(lambda r: r.url.endswith(f"/t/{m[KIDS[0]]}/complete")):
        row_of(ada, m[KIDS[0]]).locator("button.tick").click()
    settle(ada)
    expect(row_of(ada, parent).locator(".task-row__subs")).to_have_text("1/3")
    assert before == "0/3" and ada.evaluate("window.__same"), before
    assert m[KIDS[0]] not in kids(ada, parent), kids(ada, parent)
    ok("count-moves", f"the parent's count went {before} to 1/3 with no reload; the row left")

    # Adding from the open row, and the section's own add row still adds a top-level task.
    sub_add = ada.locator(f"#branch-{parent} > .task-kids > [data-add-subtask] input")
    sub_add.fill("Paint the signs")
    with ada.expect_response(lambda r: r.url.endswith(f"/t/{parent}/subtasks")):
        sub_add.press("Enter")
    settle(ada)
    assert len(kids(ada, parent)) == 3 and count_of(ada, parent) == "1/4"
    expect(sub_add).to_have_value("")
    add.fill("Sweep the stage")
    with ada.expect_response(lambda r: r.url.endswith(f"/p/{world.fair}/tasks")):
        add.press("Enter")
    settle(ada)
    top = ada.locator(f"#rows-{world.booths} > .task-branch > .task-row").filter(
        has=ada.locator('input[value="Sweep the stage"]')
    )
    expect(top).to_have_count(1)
    assert len(kids(ada, parent)) == 3
    ok("add-subtask", "a fourth subtask from the open row; the section's row adds a task")

    # What is open is kept on the server, for this person.
    ada.goto(fair)  # the list itself: a title edit pushes its task's URL, as on any row
    settle(ada)
    # The ticked subtask is hidden now, as "Show completed" is off.
    still = kids(ada, parent)
    assert len(still) == 3 and m[KIDS[0]] not in still, still
    assert kids(ada, m[KIDS[1]]) == [m[GRANDKID]]
    other = desk(browser, base).new_page()
    step10.sign_in(other, "ada")
    other.goto(fair)
    settle(other)
    assert kids(other, parent) == still, kids(other, parent)
    other.context.close()
    ok("kept-on-reload", "the same rows open after a reload and in a second browser")

    # The chain: indent grows a step a level to the cap, then holds.
    for task_id in chain[:-1]:
        toggle(ada, task_id)
    lefts = [tick_left(ada, t) for t in chain]
    steps = [round(b - a) for a, b in itertools.pairwise(lefts)]
    assert steps[:4] == [steps[0]] * 4 and steps[0] > 0 and steps[4:] == [0, 0], steps
    ok("indent-caps", f"indent steps {steps}: {steps[0]} px a level to level 4, then held")
    no_sideways(ada, "the deepest level open")
    ok("no-sideways", "nothing scrolls sideways with the deepest level open")

    # View-only: rows start closed, the chevron works, nothing in the rows can be changed.
    bo = desk(browser, base).new_page()
    bo.on("pageerror", lambda error: errors.append(str(error)))
    step10.sign_in(bo, "bo")
    bo.goto(fair)
    settle(bo)
    assert bo.locator(".task-kids").count() == 0
    toggle(bo, parent)
    inside = bo.locator(".task-kids")
    for control in ("input.task-row__title", "button.tick", ".grip", "[data-add-subtask]"):
        assert inside.locator(control).count() == 0, control
    assert inside.locator(".tick--still").count() >= 1
    assert inside.locator(".task-row__title--text").count() >= 1
    assert kids(bo, parent) == still
    bo.context.close()
    ok("view-only", "Bo opens a row; its subtasks are plain, with no control in them")

    # In a grouped list, an expand and a tick keep every lane's count, and every lane shown.
    festival = f"/p/{world.festival}"
    ada.goto(festival)
    settle(ada)
    lanes = """() => [...document.querySelectorAll('#view .lane')]
      .map((l) => [l.querySelector('.lane__count').textContent, l.hidden])"""
    before = ada.evaluate(lanes)
    toggle(ada, m["Book the farm stalls"])
    with ada.expect_response(lambda r: r.url.endswith(f"/t/{m['Call the growers']}/complete")):
        row_of(ada, m["Call the growers"]).locator("button.tick").click()
    settle(ada)
    after = ada.evaluate(lanes)
    assert before == after and not any(hidden for _, hidden in after), (before, after)
    toggle(ada, m["Book the farm stalls"])
    ok("lanes-kept", f"{len(after)} lanes keep their counts and stay shown")
    ada.context.close()

    # The phone, with touch.
    small = phone(browser, base).new_page()
    small.on("pageerror", lambda error: errors.append(str(error)))
    step10.sign_in(small, "ada")
    small.goto(fair)
    settle(small)
    box = chevron(small, parent).bounding_box()
    assert box is not None, "the chevron isn't laid out at phone width"
    x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
    for dx, dy in ((-21, 0), (21, 0), (0, -21), (0, 21)):
        hit = small.evaluate(
            "([x, y]) => !!document.elementFromPoint(x, y)?.closest('.task-row__chev')",
            [x + dx, y + dy],
        )
        assert hit, (dx, dy)
    ok("phone-chevron", "the chevron answers 21 px each way from its centre")
    lefts = {tick_left(small, t) for t in (parent, m[PLAIN[0]], chain[0])}
    assert len(lefts) == 1, lefts
    ok("phone-checkboxes-line-up", f"every top-level checkbox at x={lefts.pop():.0f}")
    lefts = [tick_left(small, t) for t in chain[:5]]
    phone_steps = [round(b - a) for a, b in itertools.pairwise(lefts)]
    assert phone_steps[:2] == [phone_steps[0]] * 2 and phone_steps[2:] == [0, 0], phone_steps
    assert 0 < phone_steps[0] < steps[0], (phone_steps, steps)
    ok("phone-indent", f"steps {phone_steps}: {phone_steps[0]} px to level 2, then held")
    small.locator(f"#task-{chain[-1]}").scroll_into_view_if_needed()
    no_sideways(small, "the deepest level open, on a phone")
    ok("phone-no-sideways", "nothing scrolls sideways at 375 px with the deepest level open")
    toggle(small, parent, tap=True)
    expect(small.locator(f"#kids-{parent}")).to_have_count(0)
    toggle(small, parent, tap=True)
    assert kids(small, parent) == still
    ok("phone-expand", "a tap closes the row and a tap opens it again")
    small.context.close()

    reader = phone(browser, base).new_page()
    reader.on("pageerror", lambda error: errors.append(str(error)))
    step10.sign_in(reader, "bo")
    reader.goto(fair)
    settle(reader)
    assert kids(reader, parent) == still  # open since his desktop opened it
    toggle(reader, parent, tap=True)
    expect(reader.locator(f"#kids-{parent}")).to_have_count(0)
    toggle(reader, parent, tap=True)
    inside = reader.locator(".task-kids")
    for control in ("input.task-row__title", "button.tick", ".grip", "[data-add-subtask]"):
        assert inside.locator(control).count() == 0, control
    assert inside.locator(".tick--still").count() >= 1
    no_sideways(reader, "Bo's phone")
    shoot(reader, shots, "subtasks-phone-viewonly-light", full=True)
    reader.context.close()
    ok(
        "phone-view-only",
        "Bo's row is open as he left it; taps close and open it; nothing to change",
    )

    if shots is not None:
        for scheme in ("light", "dark"):
            for width, make in (("desk", desk), ("phone", phone)):
                page = make(browser, base, color_scheme=scheme).new_page()
                step10.sign_in(page, "ada")
                page.goto(festival)
                settle(page)
                assert page.locator(".task-kids").count() == 1
                shoot(page, shots, f"subtasks-{width}-{scheme}", full=width == "phone")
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
    with tempfile.TemporaryDirectory(prefix="cairn-subtasks-") as scratch:
        data = Path(scratch) / "data"
        world = seed(data)
        with step10.serve(data, args.port) as base, sync_playwright() as playwright:
            browser = engine.launch(playwright, args.headed)
            step10.watch(browser)
            try:
                print(f"step 16 at {DESK['width']} and {PHONE['width']} px against {base}")
                subtasks(browser, base, world, args.shots)
            finally:
                browser.close()
    if logged := step10.taken():
        print(f"step 16 FAILED: the console logged {logged}")
        return 1
    print("step 16 passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
