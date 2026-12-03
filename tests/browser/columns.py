"""Smoke step 18: a list wider than its view, in a real headless browser. It scrolls sideways
with its task column, its column names, its section and lane heads and its add rows in view,
and each field column starts as wide as what it holds.

    uv run python -m tests.browser.columns                 # the step; prints each check
    uv run python -m tests.browser.columns --shots DIR     # and the PR's screenshots into DIR

It seeds a fresh data directory like step 10 (`step10.seed`), adds a County Fair with eight
field columns of every type (realistic labels, one status longer than a column holds), two
sections and a parent opened to show its subtasks in Ada's view, a grouped Harvest Fair with
the same columns, and a Bake Sale with no fields; serves Cairn on 127.0.0.1 (port 8798 unless
--port), and drives Chromium at 1280 by 900, at 1440 by 900, at 768 by 900 and at 375 by 812
with touch.

With --shots it photographs the County Fair scrolled to its right end, light and dark
(`columns-desk-light`, `columns-desk-dark`), and on a phone (`columns-phone-light`).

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
from tests.browser.grouping import drag
from tests.browser.sorting import phone, settle
from tests.browser.subtasks import no_sideways, shoot

PORT = 8798
DESK = {"width": 1280, "height": 900}
MEDIUM = {"width": 768, "height": 900}
WIDE = {"width": 1440, "height": 900}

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
    Status in Ada's view, and the Bake Sale with no fields."""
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
        made: dict[str, int] = {}
        for name, kind, labels in COLUMNS:
            made[name] = fields.create(conn, name=name, type=kind, created_by=ada)
            for label in labels:
                made[label] = fields.add_option(conn, made[name], label, "sky")
            fields.add_column(conn, fair, made[name])
            fields.add_column(conn, harvest, made[name])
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
    world.grounds = grounds
    return world


# Helpers ---------------------------------------------------------------------------------


def desk(browser: Browser, base: str, viewport=DESK, **options):
    return browser.new_context(base_url=base, viewport=viewport, **options)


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
          out['head'] = at(document.querySelector('.list__head .list__sort'));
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
    head = page.locator(".list__head .list__sort").first
    assert head.evaluate(_ON_TOP) and head.evaluate(_IN_VIEW)
    return went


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
    ok("heads-in-view", f"{count} section names and add rows in view, scrolled and with the pane")
    ada.goto(f"/p/{world.fair}")
    settle(ada)
    scroll_to(ada)

    # A drag by the pinned grip, while scrolled, lands and is kept.
    target = ada.locator(f"#task-{m['Hire the stage crew']}")
    held = scrolled(ada)
    assert drag(ada, "Rent the tents", target, edge="bottom"), "the drop posted no move"
    after = scrolled(ada)
    engine.known(  # the drag didn't scroll it back
        "drag-scrolled",
        "issues/safari-drag-scrolls-back.md",
        after == held,
        after < held,
        (held, after),
    )
    ada.reload()
    settle(ada)
    order = ada.eval_on_selector_all(
        ".section .task-row", "els => els.map((e) => +e.dataset.taskId)"
    )
    assert order.index(m["Rent the tents"]) == order.index(m["Hire the stage crew"]) + 1, order
    ok("drag-scrolled", "a row dragged by its grip while scrolled moved, the view held still")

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
                    f"step 18 at {DESK['width']}, {WIDE['width']}, {MEDIUM['width']} and 375 px"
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
