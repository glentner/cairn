"""Smoke step 15: a list grouped into lanes inside its sections, in a real headless browser, at
desktop and phone widths.

    uv run python -m tests.browser.grouping                 # the step; prints each check
    uv run python -m tests.browser.grouping --shots DIR     # and the PR's screenshots into DIR

It seeds a fresh data directory like step 10 (`step10.seed`: Ada, an admin, and Bo, who only
sees Ada's projects), adds a Field Day project to work in (Active and Planned, an empty
Someday, a Workstream single select with Program, Venue and Outreach, and long-named values
for the phone) and an Autumn Symposium shaped like the approved lane design, serves Cairn on
127.0.0.1 (port 8795 unless --port), and drives Chromium at 1440 by 960 and at 375 by 812
with touch. Folds are read from the HTML the server sent, so they are the server's, not the
script's. Drags are real pointer drags on a row's grip; a refused one is one that posts no
move.

With --shots it photographs the symposium, grouped by Workstream, sorted by due date, one lane
folded, at both widths, light and dark (`group-desk-light`, `group-desk-dark`,
`group-phone-light`, `group-phone-dark`), to set beside the design.

The pieces (`seed`, `grouping`) are importable, for the full smoke to run as its step 15.
"""

from __future__ import annotations

import argparse
import re
import sys
import tempfile
from collections.abc import Callable
from pathlib import Path
from types import SimpleNamespace

from playwright.sync_api import Browser, Page, expect, sync_playwright

from cairn.db import Database, fields, projects, sections, tasks, teams, users, views
from tests.browser import engine, step10
from tests.browser.sorting import desk, phone
from tests.browser.waits import answered, settle, until

PORT = 8795
DESK = {"width": 1440, "height": 960}
PHONE = {"width": 375, "height": 812}

WORKSTREAMS = (("Program", "sky"), ("Venue", "mint"), ("Outreach", "peach"))
LONG_OPTION = "Outreach to regional universities and the city library"
LONG_TEAM = "Volunteers for accessibility, signage and wayfinding"
LONG_PERSON = "Maximiliana Bartholomew-Featherstonehaugh"

# Field Day: each task's (section, workstream). Program runs in both sections; Planned has no
# Outreach lane.
FIELD_DAY = {
    "Write the program": ("Active", "Program"),
    "Walk the venue": ("Active", "Venue"),
    "Book the speakers": ("Active", "Program"),
    "Mail the flyers": ("Active", "Outreach"),
    "Sketch the badges": ("Active", None),
    "Plan the panel": ("Planned", "Program"),
    "Order the chairs": ("Planned", "Venue"),
}

# The Autumn Symposium, as the approved design draws it: (section, workstream, title,
# assignee, due, stage).
PEOPLE = {
    "mara": "Mara Ito",
    "tomas": "Tomas Reyes",
    "kofi": "Kofi Mensah",
    "wren": "Wren Patel",
}
STAGES = (("Draft", "slate"), ("In review", "butter"), ("Ready", "mint"))
SYMPOSIUM = (
    ("Active", "Program", "Confirm the keynote speaker", "mara", "2026-11-28", "In review"),
    ("Active", "Program", "Draft the session schedule", "tomas", "2026-12-03", "Draft"),
    ("Active", "Program", "Collect slides from presenters", "mara", "2026-12-09", "Draft"),
    ("Active", "Venue", "Sign the room contract", "kofi", "2026-12-02", "Ready"),
    ("Active", "Venue", "Order the name badges", "wren", "2026-12-05", "Draft"),
    ("Active", "Outreach", "Send the save-the-date", "wren", "2026-12-04", "Ready"),
    ("Active", "Outreach", "Post the call for posters", "tomas", "2026-12-08", "Draft"),
    ("Active", None, "Book the photographer", "kofi", "2026-12-12", "Draft"),
    ("Planned", "Program", "Plan the closing panel", "mara", "2027-01-14", "Draft"),
    ("Planned", "Venue", "Arrange the coffee breaks", "kofi", "2027-01-20", "Draft"),
    ("Planned", "Venue", "Check the room's accessibility", "wren", None, "Draft"),
)


def seed(data: Path) -> SimpleNamespace:
    """Step 10's people, Field Day to work in, and the symposium for the screenshots, which
    Ada sees grouped by Workstream, sorted by due date, with Active's Outreach lane folded."""
    world = step10.seed(data)
    with Database(data / "cairn.db") as db, db.write() as conn:
        ada = world.ada

        def person(username: str, name: str) -> int:
            return users.create(
                conn,
                username=username,
                display_name=name,
                email=f"{username}@example.org",
                password_hash="x",
            )

        who = {key: person(key, name) for key, name in PEOPLE.items()}
        who["long"] = person("maxi", LONG_PERSON)
        long_team = teams.create(conn, name=LONG_TEAM, colour="teal")

        def project(name: str, colour: str) -> tuple[int, dict, int, dict]:
            made = projects.create(
                conn, name=name, owner_id=ada, visibility="public", colour=colour
            )
            parts = {n: sections.create(conn, made, n) for n in ("Active", "Planned")}
            stream = fields.create(conn, name="Workstream", type="single_select", created_by=ada)
            fields.add_column(conn, made, stream)
            options = {label: fields.add_option(conn, stream, label, c) for label, c in WORKSTREAMS}
            return made, parts, stream, options

        day, day_parts, day_stream, day_options = project("Field Day", "mint")
        day_parts["Someday"] = sections.create(conn, day, "Someday")
        long_option = fields.add_option(conn, day_stream, LONG_OPTION, "lilac")
        stream_f = fields.get(conn, day_stream)
        made = {}
        for title, (part, stream) in FIELD_DAY.items():
            made[title] = tasks.create(
                conn, title=title, created_by=ada, project_id=day, section_id=day_parts[part]
            )
            if stream:
                fields.set_value(conn, made[title], stream_f, str(day_options[stream]))
        tasks.update(conn, made["Walk the venue"], {"assignee_id": ada})
        tasks.update(conn, made["Order the chairs"], {"assignee_id": world.bo})
        far = tasks.create(
            conn,
            title="Map the step-free routes",
            created_by=ada,
            project_id=day,
            section_id=day_parts["Planned"],
        )
        fields.set_value(conn, far, stream_f, str(long_option))
        tasks.update(conn, far, {"team_id": long_team, "assignee_id": who["long"]})

        sym, sym_parts, sym_stream, sym_options = project("Autumn Symposium", "peach")
        stage = fields.create(conn, name="Stage", type="single_select", created_by=ada)
        fields.add_column(conn, sym, stage)
        stages = {label: fields.add_option(conn, stage, label, c) for label, c in STAGES}
        sym_f, stage_f = fields.get(conn, sym_stream), fields.get(conn, stage)
        for part, stream, title, assignee, due, step in SYMPOSIUM:
            task = tasks.create(
                conn, title=title, created_by=ada, project_id=sym, section_id=sym_parts[part]
            )
            tasks.update(conn, task, {"assignee_id": who[assignee], "due_date": due})
            if stream:
                fields.set_value(conn, task, sym_f, str(sym_options[stream]))
            fields.set_value(conn, task, stage_f, str(stages[step]))
        views.set_own(conn, sym, ada, "group", f"field:{sym_stream}")
        views.set_own(conn, sym, ada, "sort", "due:asc")
        views.set_own(
            conn,
            sym,
            ada,
            views.GROUP_FOLDS,
            [f"{sym_parts['Active']}/field:{sym_stream}/{sym_options['Outreach']}"],
        )
    world.day, world.day_parts, world.day_stream = day, day_parts, day_stream
    world.day_options, world.long_option, world.long_team = day_options, long_option, long_team
    world.long_person = who["long"]
    world.sym = sym
    return world


# Helpers ---------------------------------------------------------------------------------

# Every lane the page draws, in order: its section's name, value, count, rows and state.
_LANES = """() => [...document.querySelectorAll('#view .section')].flatMap((s) => {
  const n = s.querySelector('.section__name, .section__title');
  const section = n ? (n.value ?? n.textContent).trim() : null;
  return [...s.querySelectorAll('.lane')].map((l) => ({
    section,
    value: l.querySelector('.lane__value').innerText.replace(/\\s+/g, ' ').trim(),
    count: Number(l.querySelector('.lane__count').textContent),
    rows: [...l.querySelectorAll('.task-row .task-row__title')]
      .map((e) => (e.value ?? e.textContent).trim()),
    lane: l.querySelector('.rows').dataset.lane,
    folded: l.classList.contains('is-folded'),
    hidden: l.hidden,
  }));
})"""


def lanes(page: Page) -> list[dict]:
    return page.evaluate(_LANES)


def lane_rows(page: Page, section: str, value: str) -> list[str]:
    found = [ln["rows"] for ln in lanes(page) if ln["section"] == section and ln["value"] == value]
    assert len(found) == 1, (section, value, lanes(page))
    return found[0]


def lane(page: Page, section_id: int, token: str):
    """One lane, by its section and its `data-lane`."""
    return page.locator(
        f'#section-{section_id} .lane:has(> .lane__body > .rows[data-lane="{token}"])'
    )


def group_by(page: Page, name: str, tap: bool = False) -> None:
    """Pick a grouping in the view control's Group by block."""
    opener = page.locator(".view__header .view-sort")
    opener.tap() if tap else opener.click()
    block = page.locator('.pop:popover-open [aria-label="Group by"]')
    expect(block).to_have_count(1)
    button = block.get_by_role("button", name=name, exact=True)
    with page.expect_response(
        lambda r: r.url.endswith("/view") and r.request.method == "POST"
    ) as got:
        button.tap() if tap else button.click()
    assert got.value.ok, got.value.status
    settle(page)


def folding(page: Page, toggle, tap: bool = False) -> None:
    """Tap or click a fold toggle, and wait for the server to keep it."""
    with page.expect_response(lambda r: r.url.endswith("/view/fold")) as got:
        toggle.tap() if tap else toggle.click()
    assert got.value.status == 204, got.value.status


def served_folds(page: Page, url: str) -> tuple[set[str], set[str]]:
    """Load a page, and read the folds from the HTML the server sent: the folded sections by
    id, and the folded lanes by section id and `data-lane`."""
    answer = page.goto(url)
    html = answer.text()
    settle(page)
    folded_sections = set(
        re.findall(r'<section class="section is-folded" id="section-(\d+)"', html)
    )
    folded_lanes = set()
    for sid, chunk in re.findall(r'id="section-(\d+)"(.*?)</section>', html, flags=re.S):
        for block in re.split(r'(?=<div class="lane[ "])', chunk)[1:]:
            if block.startswith('<div class="lane is-folded"'):
                folded_lanes.add(f"{sid}/{re.search(r'data-lane="([^"]+)"', block)[1]}")
    return folded_sections, folded_lanes


def drag(page: Page, title: str, target, edge: str = "top") -> bool:
    """Drag a row by its grip onto the top or bottom edge of another element, with real pointer
    moves; whether the drop posted a move."""
    moves: list[str] = []

    def watch(request) -> None:
        if re.search(r"/t/\d+/move$", request.url):
            moves.append(request.url)

    page.on("request", watch)
    row = step10.task_row(page, title)
    # The row near the top of the screen, so the drop below it is on the screen too.
    row.evaluate("(el) => scrollTo(0, el.getBoundingClientRect().top + scrollY - 120)")
    row.hover()
    grip = row.locator(".task-row__grip").bounding_box()
    box = target.bounding_box()
    x, y = grip["x"] + grip["width"] / 2, grip["y"] + grip["height"] / 2
    to_x = box["x"] + box["width"] / 2
    to_y = box["y"] + (6 if edge == "top" else box["height"] - 6)
    assert 0 <= to_y <= page.viewport_size["height"], f"{title}: the drop is off the screen"
    page.mouse.move(x, y)
    page.mouse.down()
    for step in range(1, 13):
        page.mouse.move(x + (to_x - x) * step / 12, y + (to_y - y) * step / 12)
        page.wait_for_timeout(25)
    page.mouse.up()
    page.wait_for_timeout(400)
    settle(page)
    page.remove_listener("request", watch)
    return bool(moves)


def hold(page: Page, grip, points: list[tuple[float, float]], read: Callable[[], object]) -> list:
    """Lift an item by `grip` and hold it at each of `points` in turn for a second, then let it
    go at the last; `read()` once at the end of each hold. While held, the pointer moves a pixel
    to and fro, as a hand does: a drag's autoscroll runs on pointer events, and a still pointer
    sends none."""
    grip.scroll_into_view_if_needed()
    box = grip.bounding_box()
    x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
    page.mouse.move(x, y)
    with answered(page, "a press and pull on a grip"):
        page.mouse.down()
        for step in range(1, 4):
            page.mouse.move(x + step * 4, y)
            page.wait_for_timeout(25)
        until(page, lambda: page.evaluate("!!Sortable.dragged"), bool, "the drag started")
    readings = []
    for to_x, to_y in points:
        for step in range(1, 13):
            page.mouse.move(x + (to_x - x) * step / 12, y + (to_y - y) * step / 12)
            page.wait_for_timeout(30)
        for step in range(20):
            page.mouse.move(to_x + step % 2, to_y)
            page.wait_for_timeout(50)
        readings.append(read())
        x, y = to_x, to_y
    page.mouse.up()
    page.wait_for_timeout(400)
    settle(page)
    return readings


def line_of(page: Page, lane_locator, name: str) -> dict:
    """At phone width: a lane's toggle height, whether its value, name and count share one line,
    whether the name is cut short, for the lane naming `name`."""
    return lane_locator.evaluate(
        """(l) => {
          const box = (e) => e.getBoundingClientRect();
          const toggle = l.querySelector('.lane__toggle');
          const value = l.querySelector('.lane__value .pill, .lane__value .avatar');
          const name = l.querySelector('.lane__value .pill, .lane__value .person-chip__name');
          const count = l.querySelector('.lane__count');
          const [v, n, c] = [box(value), box(name), box(count)];
          const top = Math.max(v.top, n.top, c.top);
          const bottom = Math.min(v.bottom, n.bottom, c.bottom);
          return {height: box(toggle).height, oneLine: top < bottom,
                  cut: name.scrollWidth > name.clientWidth, text: name.textContent.trim()};
        }"""
    )


_STEPS = """() => [...document.querySelectorAll('.section[data-section-id] .lane')]
  .filter((l) => l.offsetParent !== null)
  .map((l) => {
    const chevron = l.querySelector('.lane__chev').getBoundingClientRect().left;
    const head = l.closest('.section').querySelector('.section__toggle svg');
    return Math.round(chevron - head.getBoundingClientRect().left);
  })"""


def lane_steps(page: Page) -> set[int]:
    """How far in from its section's chevron each shown lane's chevron sits, in whole px."""
    found = page.evaluate(_STEPS)
    assert found, "no lane is shown in a section"
    return set(found)


# Step 15 ---------------------------------------------------------------------------------


def grouping(browser: Browser, base: str, world: SimpleNamespace, shots: Path | None = None):
    """Each check prints as it passes; any failure raises."""

    def ok(name: str, what: str) -> None:
        print(f"  ok  {name}: {what}")

    day = f"/p/{world.day}"
    active, planned, someday = (world.day_parts[n] for n in ("Active", "Planned", "Someday"))
    key = f"field:{world.day_stream}"
    token = {name: f"{key}:{option}" for name, option in world.day_options.items()}
    errors: list[str] = []

    ada = desk(browser, base).new_page()
    ada.on("pageerror", lambda error: errors.append(str(error)))
    step10.sign_in(ada, "ada")
    ada.goto(day)
    settle(ada)
    assert ada.locator(".lane").count() == 0
    group_by(ada, "Workstream")
    expect(ada.locator(".view__header .view-sort")).to_have_text(
        re.compile(r"Manual order\s*· Grouped by Workstream")
    )
    ok("group-by-select", "the control's Group by block groups by Workstream and names it")

    drawn = lanes(ada)
    by_section = {}
    for each in drawn:
        by_section.setdefault(each["section"], []).append((each["value"], each["rows"]))
        assert each["count"] == len(each["rows"]) > 0, each
    assert by_section["Active"] == [
        ("Program", ["Write the program", "Book the speakers"]),
        ("Venue", ["Walk the venue"]),
        ("Outreach", ["Mail the flyers"]),
        ("No value", ["Sketch the badges"]),
    ], by_section["Active"]
    assert [v for v, _ in by_section["Planned"]] == ["Program", "Venue", LONG_OPTION]
    later = ada.locator(f"#section-{someday}")
    assert later.locator(".lane").count() == 0 and later.locator("form.add-task").count() == 1
    ok("lanes-and-counts", "lanes in option order, No value last, counts right, Someday bare")

    folding(ada, lane(ada, active, token["Program"]).locator(".lane__toggle"))
    folding(ada, ada.locator(f"#section-{planned} .section__toggle"))
    expect(lane(ada, active, token["Program"])).to_have_class(re.compile(r"\bis-folded\b"))
    expect(lane(ada, active, token["Program"]).locator(".lane__count")).to_be_visible()
    expect(lane(ada, active, token["Program"]).locator(".lane__count")).to_have_text("2")
    expect(lane(ada, planned, token["Program"])).not_to_have_class(re.compile(r"\bis-folded\b"))
    ok("fold-lane-section", "a lane folds (its count still shows) and a section folds")

    sections_folded, lanes_folded = served_folds(ada, day)
    assert sections_folded == {str(planned)}, sections_folded
    assert lanes_folded == {f"{active}/{token['Program']}"}, lanes_folded
    ok("reload-keeps-folds", "a reload draws both folded, in the HTML the server sent")

    toggle = lane(ada, active, token["Venue"]).locator(".lane__toggle")
    with ada.expect_response(lambda r: r.url.endswith("/view/fold")):
        toggle.click()
        group_by(ada, "Assignee")
    assert ada.locator(f'.rows[data-lane^="{key}"]').count() == 0
    ada.reload()
    settle(ada)
    group_by(ada, "Workstream")
    expect(lane(ada, active, token["Venue"])).to_have_class(re.compile(r"\bis-folded\b"))
    folding(ada, lane(ada, active, token["Venue"]).locator(".lane__toggle"))
    ok("fold-then-regroup", "a fold made just before regrouping is kept")

    elsewhere = desk(browser, base).new_page()
    step10.sign_in(elsewhere, "ada")
    sections_folded, lanes_folded = served_folds(elsewhere, day)
    assert sections_folded == {str(planned)} and lanes_folded == {f"{active}/{token['Program']}"}
    elsewhere.context.close()
    ok("same-person-elsewhere", "another browser signed in as Ada draws the same folds")

    bo = desk(browser, base).new_page()
    bo.on("pageerror", lambda error: errors.append(str(error)))
    step10.sign_in(bo, "bo")
    bo.goto(day)
    settle(bo)
    group_by(bo, "Workstream")
    assert served_folds(bo, day) == (set(), set())
    ok("others-unchanged", "Bo's list, grouped the same way, has nothing folded")

    stale = desk(browser, base)
    # Every page this browser loads finds the old key, as one that folded Active before would.
    stale.add_init_script(
        f"try {{ localStorage.setItem('cairn:folded', JSON.stringify(['{active}'])); }} catch {{}}"
    )
    old = stale.new_page()
    step10.sign_in(old, "ada")
    old.goto(day)
    settle(old)
    expect(old.locator(f"#section-{active}")).not_to_have_class(re.compile(r"\bis-folded\b"))
    assert old.evaluate("localStorage.getItem('cairn:folded')") is None
    stale.close()
    ok("stale-local-folds", "a browser's old folds are not carried over, and are cleared")

    venue = lane(ada, active, token["Venue"])
    add = venue.locator("form.add-task input[name=title]")
    add.fill("Measure the stage")
    with ada.expect_response(lambda r: r.url.endswith(f"/p/{world.day}/tasks")) as got:
        add.press("Enter")
    assert got.value.ok
    settle(ada)
    assert lane_rows(ada, "Active", "Venue") == ["Walk the venue", "Measure the stage"]
    expect(venue.locator(".lane__count")).to_have_text("2")
    cell = step10.task_row(ada, "Measure the stage").locator(".fval--single_select")
    expect(cell).to_contain_text("Venue")
    ada.reload()
    settle(ada)
    assert lane_rows(ada, "Active", "Venue") == ["Walk the venue", "Measure the stage"]
    ok("add-in-lane", "a task added in the Venue lane lands there with Workstream Venue")

    # Planned and Active's Program lane are folded already; fold the rest away.
    expect(lane(ada, active, token["Program"])).to_have_class(re.compile(r"\bis-folded\b"))
    for box in (
        ada.locator(f"#section-{active} .section__toggle"),
        ada.locator(f"#section-{someday} .section__toggle"),
    ):
        folding(ada, box)
    assert ada.evaluate(
        "[...document.querySelectorAll('#view .add-task:not([data-add-subtask]) input')]"
        ".every((e) => !e.getClientRects().length)"
    ), "an add row still shows"
    ada.evaluate("document.querySelector('[data-quick-add]').click()")
    expect(lane(ada, active, token["Program"])).not_to_have_class(re.compile(r"\bis-folded\b"))
    expect(
        lane(ada, active, token["Program"]).locator("form.add-task input[name=title]")
    ).to_be_focused()
    ada.wait_for_timeout(300)
    settle(ada)
    sections_folded, lanes_folded = served_folds(ada, day)
    assert sections_folded == {str(planned), str(someday)}, sections_folded
    assert lanes_folded == set(), lanes_folded
    for box in (
        ada.locator(f"#section-{planned} .section__toggle"),
        ada.locator(f"#section-{someday} .section__toggle"),
    ):
        folding(ada, box)
    ok("quick-add-opens-lane", "quick-add opens a folded lane and its section, and keeps them open")

    program = lane(ada, active, token["Program"])
    assert drag(ada, "Book the speakers", step10.task_row(ada, "Write the program"), "top")
    assert lane_rows(ada, "Active", "Program") == ["Book the speakers", "Write the program"]
    ada.reload()
    settle(ada)
    assert lane_rows(ada, "Active", "Program") == ["Book the speakers", "Write the program"]
    expect(program.locator(".lane__count")).to_have_text("2")
    ok("drag-in-lane", "a row dragged within its lane keeps its place after a reload")

    # Each row dragged is its lane's last, and each path crosses only lanes of other values
    # on its way down to the drop, so nothing on the way can take it.
    refusals = (
        ("Write the program", step10.task_row(ada, "Walk the venue")),  # another value, here
        ("Measure the stage", step10.task_row(ada, "Plan the panel")),  # another value, there
        ("Mail the flyers", step10.task_row(ada, "Plan the panel")),  # no Outreach in Planned
    )
    for title, target in refusals:
        before = lanes(ada)
        assert not drag(ada, title, target, "top"), f"{title} moved"
        assert lanes(ada) == before, f"{title} left its lane"
    ok(
        "refused-drops",
        "onto another value's lane, here or there, or a section without its lane: no move",
    )

    names = ada.evaluate(
        """() => [...document.querySelectorAll('.rows[data-sortable-tasks]')].map((el) => {
          const g = Sortable.get(el).option('group');
          const from = (name) => ({options: {group: {name}}});
          const me = Sortable.get(el);
          return {lane: el.dataset.lane || null, any: el.hasAttribute('data-lane-any'),
                  section: JSON.parse(el.dataset.dropValues).section, empty: !el.children.length,
                  name: g.name, takesOther: g.checkPut(me, from('tasks:other:1'), null, null),
                  takesOwn: g.checkPut(me, from(g.name), null, null)};
        })"""
    )
    by_name: dict[str, set] = {}
    for each in names:
        if each["any"]:
            assert each["takesOther"] and each["lane"] is None, each
            continue
        assert each["name"] == f"tasks:{each['lane']}", each
        assert each["takesOwn"] and not each["takesOther"], each
        by_name.setdefault(each["name"], set()).add(each["lane"])
    assert all(len(lanes_) == 1 for lanes_ in by_name.values()), by_name
    # The lane-less lists: Someday, and the tasks in no section (there are none here).
    anys = sorted(each["section"] for each in names if each["any"])
    assert anys == sorted(["", str(someday)]), names
    assert all(each["empty"] for each in names if each["any"]), names
    assert len(names) - len(anys) == len(lanes(ada)), "a lane without a Sortable"
    ok(
        "group-names",
        "each lane's Sortable group is its value's; only an empty section takes any row",
    )

    assert drag(ada, "Write the program", step10.task_row(ada, "Plan the panel"), "top")
    ada.reload()
    settle(ada)
    assert lane_rows(ada, "Planned", "Program") == ["Write the program", "Plan the panel"]
    assert lane_rows(ada, "Active", "Program") == ["Book the speakers"]
    ok("drag-across-sections", "a row dragged to Program in Planned moves there, still Program")

    view_only = bo
    view_only.goto(day)
    settle(view_only)
    assert lanes(view_only), "Bo sees no lanes"
    assert view_only.locator("form.add-task").count() == 0
    assert view_only.locator(".task-row__grip").count() == 0
    assert view_only.locator("[data-sortable-tasks]").count() == 0
    folding(view_only, lane(view_only, active, token["Venue"]).locator(".lane__toggle"))
    assert served_folds(view_only, day)[1] == {f"{active}/{token['Venue']}"}
    ok("view-only", "Bo sees lanes and counts and folds them, with no add row and no grip")

    # Ada's section headers carry a grip before the chevron and Bo's don't; on both lists a
    # lane's chevron sits the same one step inside its section's.
    ada.goto(day)
    settle(ada)
    desk_step = lane_steps(view_only)
    assert len(desk_step) == 1 and min(desk_step) > 0, desk_step
    assert lane_steps(ada) == desk_step, (lane_steps(ada), desk_step)
    view_only.context.close()

    ada.context.close()

    # A phone, with touch, as Ada: an option's, a team's and a person's long-named lane.
    page = phone(browser, base).new_page()
    page.on("pageerror", lambda error: errors.append(str(error)))
    step10.sign_in(page, "ada")
    page.goto(day)
    settle(page)
    checks = (
        ("Workstream", f"{key}:{world.long_option}", LONG_OPTION),
        ("Owning team", f"team:{world.long_team}", LONG_TEAM),
        ("Assignee", f"assignee:{world.long_person}", LONG_PERSON),
    )
    for grouping_name, lane_token, name in checks:
        group_by(page, grouping_name, tap=True)
        found = line_of(page, lane(page, planned, lane_token), name)
        assert found["text"] == name, found
        assert found["height"] >= 44, (grouping_name, found)
        assert found["oneLine"] and found["cut"], (grouping_name, found)
        step10.no_sideways(page, f"Field Day grouped by {grouping_name}")
    ok(
        "phone-lanes",
        "44 px lane toggles, one line, long names cut short, nothing scrolls sideways",
    )

    reader = phone(browser, base).new_page()
    reader.on("pageerror", lambda error: errors.append(str(error)))
    step10.sign_in(reader, "bo")
    reader.goto(day)
    settle(reader)
    phone_step = lane_steps(reader)
    assert len(phone_step) == 1 and min(phone_step) > 0, phone_step
    assert lane_steps(page) == phone_step, (lane_steps(page), phone_step)
    reader.context.close()
    page.context.close()
    ok(
        "lane-inset",
        f"a lane's chevron sits {min(desk_step)} px inside its section's on the desktop and "
        f"{min(phone_step)} px on the phone, for an editor and a reader alike",
    )

    if shots is not None:
        for scheme in ("light", "dark"):
            for width, make in (("desk", desk), ("phone", phone)):
                fresh = make(browser, base, color_scheme=scheme).new_page()
                step10.sign_in(fresh, "ada")
                fresh.goto(f"/p/{world.sym}")
                settle(fresh)
                assert fresh.locator(".lane.is-folded").count() == 1
                # The phone's whole page, so its shot reaches the folded lane and Planned.
                fresh.wait_for_timeout(300)
                fresh.screenshot(
                    path=str(shots / f"group-{width}-{scheme}.png"), full_page=width == "phone"
                )
                fresh.context.close()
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
    with tempfile.TemporaryDirectory(prefix="cairn-grouping-") as scratch:
        data = Path(scratch) / "data"
        world = seed(data)
        with step10.serve(data, args.port) as base, sync_playwright() as playwright:
            browser = engine.launch(playwright, args.headed)
            step10.watch(browser)
            try:
                print(f"step 15 at {DESK['width']} and {PHONE['width']} px against {base}")
                grouping(browser, base, world, args.shots)
            finally:
                browser.close()
    if logged := step10.taken():
        print(f"step 15 FAILED: the console logged {logged}")
        return 1
    print("step 15 passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
