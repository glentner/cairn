"""Smoke step 26: a project's graph, in a real headless browser, at desktop and phone widths.

    uv run python -m tests.browser.graph                 # the step; prints each check
    uv run python -m tests.browser.graph --shots DIR     # and the PR's screenshots into DIR

It seeds a fresh data directory like step 10 (`step10.seed`: Ada, an admin, and Bo, who only
sees Ada's projects), adds an Autumn Concert to plan (three sections; tasks due around today,
some undated, one overdue; a milestone waiting on three tasks; a dependency running backwards
in time) and a Long Haul drawn at the narrowest day, serves Cairn on 127.0.0.1 (port 8805
unless --port), and drives the engine's browser at 1440 by 960 and at 375 by 812 with touch.
Each person signs in once (sign-in is rate limited); later pages reuse the session.

With --shots it photographs the graph at 1440 and 1024, light and dark (`graph-1440-light`,
…), and the phone's note at 375 (`graph-phone-light`, `graph-phone-dark`), for the PR.

The pieces (`seed`, `graph`) are importable, for the full smoke to run as its step 26.
"""

from __future__ import annotations

import argparse
import re
import sys
import tempfile
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

from playwright.sync_api import Browser, Page, expect, sync_playwright

from cairn.db import Database, dependencies, fields, projects, sections, tasks, users
from cairn.db.activity import Actor
from tests.browser import engine, step10
from tests.browser.board import fresh, opened, session, show_as
from tests.browser.redraw import Held
from tests.browser.sorting import desk, phone
from tests.browser.waits import answered, sent, settle, still

PORT = 8805
DESK = {"width": 1440, "height": 960}
SECTIONS = ("Planning", "Venue", "Program")
PEOPLE = {"mara": "Mara Ito", "kofi": "Kofi Mensah"}
# Each task: (section, title, assignee, days from today or None, milestone).
CONCERT = (
    ("Planning", "Pick the date", "mara", -3, False),
    ("Planning", "Draft the budget", "kofi", 2, False),
    ("Planning", "Ask for sponsors", None, None, False),
    ("Venue", "Visit the hall", "mara", 1, False),
    ("Venue", "Sign the hall contract", "ada", 6, False),
    ("Venue", "Book the piano tuner", "kofi", 12, False),
    ("Venue", "Order chairs", None, None, False),
    ("Program", "Choose the pieces", "mara", 4, False),
    ("Program", "Rehearse with the choir", "kofi", 10, False),
    ("Program", "Print the programmes", None, 15, False),
    ("Program", "Concert night", "ada", 20, True),
)
# Each dependency: (waits, on).
WAITS = (
    ("Sign the hall contract", "Visit the hall"),
    ("Print the programmes", "Choose the pieces"),
    ("Concert night", "Print the programmes"),
    ("Concert night", "Sign the hall contract"),
    ("Concert night", "Rehearse with the choir"),
    ("Rehearse with the choir", "Book the piano tuner"),  # late: the tuner is booked after
    ("Order chairs", "Sign the hall contract"),  # into the tray
)
# A Stage single select on the concert, and the tasks that hold an option.
STAGES = (("Idea", "sky"), ("Booked", "mint"))
STAGED = {"Visit the hall": "Booked", "Draft the budget": "Idea", "Choose the pieces": "Idea"}
FORWARD = "Visit the hall blocks Sign the hall contract"
# Whether today's line is inside the graph's box, as shown.
TODAY_SHOWN = """(b) => {
  const today = b.querySelector('#graph-today').getBoundingClientRect();
  const frame = b.getBoundingClientRect();
  return today.left >= frame.left && today.right <= frame.right;
}"""
# Whether today's line is left of the pane, which lies over the graph's box while open.
LEFT_OF_PANE = """(b) => {
  const today = b.querySelector('#graph-today').getBoundingClientRect();
  const frame = b.getBoundingClientRect();
  const pane = document.getElementById('pane').getBoundingClientRect();
  return today.left >= frame.left && today.right <= Math.min(frame.right, pane.left);
}"""
# The width of the graph's box a reader sees, the pane closed: less its scrollbar and padding.
SEEN = """(b) => {
  const style = getComputedStyle(b);
  return b.clientWidth - parseFloat(style.paddingLeft) - parseFloat(style.paddingRight);
}"""
# Opens the graph again as if today were at `x`, and answers where it scrolled.
OPENED_AT = """(b, x) => {
  b.scrollLeft = 0;
  b.dataset.todayX = String(x);
  delete b.shownToday;
  graphs(b);
  return b.scrollLeft;
}"""
# The canvas's first day, and the day at the left edge of its box (in days from the epoch),
# which a redraw that moves the first day must keep.
LEFT_DAY = """(b) => {
  const svg = b.querySelector('svg'), d = svg.dataset;
  const left = b.getBoundingClientRect().left - svg.getBoundingClientRect().left;
  return [d.day0, Date.parse(d.day0) / 86400000 + (left - Number(d.x0)) / Number(d.ppd)];
}"""
# Whether every lane's name is wholly inside the graph's box, at its left edge, as shown.
NAMES_SHOWN = """(b) => {
  const frame = b.getBoundingClientRect();
  return [...b.querySelectorAll('.graph__lane-name')].every((t) => {
    const r = t.getBoundingClientRect();
    return r.left >= frame.left && r.left <= frame.left + 80 && r.right <= frame.right;
  });
}"""
LATE = "Book the piano tuner is due after Rehearse with the choir, which waits on it"


def seed(data: Path) -> SimpleNamespace:
    """Step 10's people, and Ada's Autumn Concert, which Bo only sees."""
    world = step10.seed(data)
    today = datetime.now(UTC).date()
    with Database(data / "cairn.db") as db, db.write() as conn:
        ada = world.ada
        who = {"ada": ada}
        for username, name in PEOPLE.items():
            who[username] = users.create(
                conn,
                username=username,
                display_name=name,
                email=f"{username}@example.org",
                password_hash="x",
            )
        concert = projects.create(
            conn, name="Autumn Concert", owner_id=ada, visibility="public", colour="lilac"
        )
        parts = {name: sections.create(conn, concert, name) for name in SECTIONS}
        made = {}
        for part, title, person, days, milestone in CONCERT:
            made[title] = tasks.create(
                conn, title=title, created_by=ada, project_id=concert, section_id=parts[part]
            )
            due = (today + timedelta(days=days)).isoformat() if days is not None else None
            tasks.update(
                conn,
                made[title],
                {
                    "assignee_id": who[person] if person else None,
                    "due_date": due,
                    "milestone": milestone,
                },
            )
        for waits, on in WAITS:
            dependencies.add(conn, Actor(ada), made[waits], made[on])
        stage = fields.create(conn, name="Stage", type="single_select", created_by=ada)
        options = {label: fields.add_option(conn, stage, label, c) for label, c in STAGES}
        fields.add_column(conn, concert, stage)
        stage_f = fields.get(conn, stage)
        for title, option in STAGED.items():
            fields.set_value(conn, made[title], stage_f, str(options[option]))
        # A long plan, its first task far before today, so today is far from its left edge.
        long = projects.create(conn, name="Long Haul", owner_id=ada, visibility="public")
        for title, days in (("Start the survey", -200), ("Report back", 5)):
            made[title] = tasks.create(conn, title=title, created_by=ada, project_id=long)
            tasks.update(
                conn, made[title], {"due_date": (today + timedelta(days=days)).isoformat()}
            )
        # A plan whose today, at 1440, sits by the right edge of the canvas's visible width.
        edge = projects.create(conn, name="Near the Edge", owner_id=ada, visibility="public")
        for title, days in (("Began long ago", -60), ("Due soon", 5)):
            made[title] = tasks.create(conn, title=title, created_by=ada, project_id=edge)
            tasks.update(
                conn, made[title], {"due_date": (today + timedelta(days=days)).isoformat()}
            )
        # And one whose today, at 1440, is in view with the pane closed but under it open.
        near = projects.create(conn, name="Near the Pane", owner_id=ada, visibility="public")
        for title, days in (("Began a while ago", -24), ("Due shortly", 5)):
            made[title] = tasks.create(conn, title=title, created_by=ada, project_id=near)
            tasks.update(
                conn, made[title], {"due_date": (today + timedelta(days=days)).isoformat()}
            )
    world.data, world.concert, world.parts, world.made = data, concert, parts, made
    world.long, world.edge, world.near = long, edge, near
    return world


# Helpers ---------------------------------------------------------------------------------


def editing(world: SimpleNamespace, bo: bool) -> None:
    """Make Bo the concert's editor, or take that away, on the server, as a page he has open
    stays as it was drawn."""
    with Database(world.data / "cairn.db") as db, db.write() as conn:
        if bo:
            projects.add_editor(conn, world.concert, added_by=world.ada, user_id=world.bo)
        else:
            conn.execute(
                "DELETE FROM project_editor WHERE project_id = ? AND user_id = ?",
                (world.concert, world.bo),
            )


def node(page: Page, title: str):
    """A task's node, by the start of its name (its title may be cut where it's drawn)."""
    named = f'a[aria-label^="{title}, "], a[aria-label^="Milestone: {title}, "]'
    return page.locator(f"#graph .graph__node:has({named})")


def lanes_by(page: Page, name: str) -> None:
    """Pick what the graph's lanes are by, in the view control's Group by block."""
    page.locator(".view__header .view-sort").click()
    block = page.locator('.pop:popover-open [aria-label="Group by"]')
    expect(block).to_have_count(1)
    with page.expect_response(
        lambda r: r.url.endswith("/view") and r.request.method == "POST"
    ) as got:
        block.get_by_role("button", name=name, exact=True).click()
    assert got.value.ok, got.value.status
    settle(page)


def due(page: Page, title: str) -> date:
    return date.fromisoformat(node(page, title).get_attribute("data-due"))


def press(page: Page, title: str, at: str = "glyph") -> tuple[float, float]:
    """Press the mouse on a node, at its glyph or at the far end of its title, once what the
    page animates (a pane opening, its view transition) is still: hit testing skips it."""
    still(page)
    box = node(page, title).locator(".graph__glyph" if at == "glyph" else ".graph__hit")
    b = box.bounding_box()
    x = b["x"] + b["width"] / 2 if at == "glyph" else b["x"] + b["width"] - 6
    y = b["y"] + b["height"] / 2
    page.mouse.move(x, y)
    page.mouse.down()
    return x, y


def slide(page: Page, start: tuple[float, float], dx: float, steps: int = 6) -> None:
    for k in range(1, steps + 1):
        page.mouse.move(start[0] + dx * k / steps, start[1])
        page.wait_for_timeout(15)


def drag_by(page: Page, title: str, dx: float) -> None:
    """Drag a node by its glyph `dx` pixels sideways with the mouse, and let go."""
    slide(page, press(page, title), dx)
    page.mouse.up()


def drag_days(page: Page, title: str, days: int) -> None:
    """Drag a node by its glyph `days` columns sideways with the mouse, and let go."""
    drag_by(page, title, days * float(page.locator("#graph svg").get_attribute("data-ppd")))


class Posts:
    """What a page asks of a task as it sends it: a change posted (`POST /t/{id}`) or, with
    `opens`, its pane too (`GET /t/{id}`)."""

    def __init__(self, page: Page, opens: bool = False) -> None:
        self.page, self.sent, self.opens = page, [], opens
        page.on("request", self.heard)

    def heard(self, request) -> None:
        asked = request.method == "POST" or (self.opens and request.method == "GET")
        if asked and re.search(r"/t/\d+(\?|$)", request.url):
            self.sent.append(f"{request.method} {request.url}")

    def stop(self) -> list[str]:
        self.page.remove_listener("request", self.heard)
        return self.sent


def shoot(browser: Browser, base: str, state: dict, errors: list, url: str, shots: Path):
    """The graph at 1440 and 1024, and the phone's note, light and dark."""
    for scheme in ("light", "dark"):
        for name, make, size in (
            ("1440", desk, DESK),
            ("1024", desk, {"width": 1024, "height": 768}),
            ("phone", phone, None),
        ):
            options = {"viewport": size} if size else {}
            shot = fresh(make, browser, base, state, errors, color_scheme=scheme, **options)
            shot.goto(url)
            settle(shot)
            shot.wait_for_timeout(300)
            shot.screenshot(path=str(shots / f"graph-{name}-{scheme}.png"))
            shot.context.close()


# Step 26 ---------------------------------------------------------------------------------


def graph(browser: Browser, base: str, world: SimpleNamespace, shots: Path | None = None):
    """Each check prints as it passes; any failure raises."""

    def ok(name: str, what: str) -> None:
        print(f"  ok  {name}: {what}")

    url = f"/p/{world.concert}"
    errors: list[str] = []
    ada_state, bo_state = session(browser, base, "ada"), session(browser, base, "bo")

    ada = fresh(desk, browser, base, ada_state, errors)
    ada.goto(url)
    settle(ada)
    expect(ada.locator(".list")).to_have_count(1)
    show_as(ada, "Graph")
    expect(ada.locator("#graph svg")).to_have_count(1)
    expect(ada.locator(".list")).to_have_count(0)
    expect(ada.locator("#graph .graph__node")).to_have_count(len(CONCERT))
    ada.reload()
    settle(ada)
    expect(ada.locator(".layout-switch button", has_text="Graph")).to_have_attribute(
        "aria-pressed", "true"
    )
    expect(ada.locator("#graph .graph__node")).to_have_count(len(CONCERT))
    ok("switch-to-graph", "the switch draws the graph, every task a node, kept on reload")

    ada.goto(f"/p/{world.long}")
    settle(ada)
    show_as(ada, "Graph")
    ada.reload()
    settle(ada)
    far = ada.locator("#graph").evaluate(
        "(b) => b.querySelector('#graph-today').getBBox().x - b.clientWidth"
    )
    assert far > 0, "today is in view at the canvas's start: nothing is tested"
    assert ada.locator("#graph").evaluate(TODAY_SHOWN), "a long plan didn't open on today"
    names = ada.locator("#graph").element_handle()
    ada.wait_for_function(NAMES_SHOWN, arg=names, timeout=3000)
    ada.locator("#graph").evaluate("(b) => { b.scrollLeft = 0; }")
    ada.wait_for_function(NAMES_SHOWN, arg=names, timeout=3000)
    moved = ada.locator("#graph").evaluate("(b) => { b.scrollLeft += 400; return b.scrollLeft; }")
    assert moved >= 400, f"scrolled from its left edge, the graph moved only {moved} px"
    ada.wait_for_function(NAMES_SHOWN, arg=names, timeout=3000)
    ada.goto(f"/p/{world.edge}")
    settle(ada)
    show_as(ada, "Graph")
    ada.goto(f"/p/{world.edge}")
    settle(ada)
    today, wide = ada.locator("#graph").evaluate("(b) => [Number(b.dataset.todayX), b.clientWidth]")
    assert today < wide, f"today at {today} of {wide}: the edge isn't tested"
    assert ada.locator("#graph").evaluate(TODAY_SHOWN), "today opened past the right edge"
    ada.goto(f"/t/{world.made['Due soon']}")
    settle(ada)
    expect(ada.locator("#pane .detail")).to_be_visible()
    assert ada.locator("#graph").evaluate(LEFT_OF_PANE), "today opened under the pane"
    ada.goto(f"/p/{world.near}")
    settle(ada)
    show_as(ada, "Graph")
    ada.goto(f"/p/{world.near}")
    settle(ada)
    box = ada.locator("#graph")
    today, seen = box.evaluate(f"(b) => [Number(b.dataset.todayX), ({SEEN})(b)]")
    assert today > 800 and today + 8 <= seen, f"today at {today} of {seen}: the pane isn't tested"
    assert box.evaluate("(b) => b.scrollLeft") == 0, f"today at {today} of {seen} opened scrolled"
    assert box.evaluate(TODAY_SHOWN), "today in view opened out of view"
    # Today counts as in view only with 8 px to spare.
    assert box.evaluate(OPENED_AT, seen - 8) == 0, "8 px short scrolled"
    assert box.evaluate(OPENED_AT, seen - 7) > 0, "7 px short didn't scroll"
    ada.goto(f"/t/{world.made['Due shortly']}")
    settle(ada)
    expect(ada.locator("#pane .detail")).to_be_visible()
    assert box.evaluate(LEFT_OF_PANE), "today in view with the pane closed opened under it"
    ada.goto(f"/p/{world.long}")
    settle(ada)
    ok(
        "opens-on-today",
        "a plan that starts long ago opens scrolled to today, its lane names in view as it"
        " scrolls; today by the right edge opens in view, and left of the pane when it's open,"
        " even when in view with it closed; today counts as in view with 8 px to spare",
    )

    report = "Report back"
    floor = float(ada.locator("#graph svg").get_attribute("data-ppd"))
    assert floor == 8, f"the long plan isn't at the narrowest day: {floor} px"
    was = due(ada, report)
    posts = Posts(ada)
    assert opened(ada, lambda: (slide(ada, press(ada, report), 5, steps=2), ada.mouse.up())) == (
        report
    )
    assert posts.stop() == [], f"a 5 px wiggle at 8 px a day sent {posts.sent}"
    assert due(ada, report) == was
    ada.keyboard.press("Escape")
    settle(ada)
    with (
        answered(ada, "a drag three days on"),
        ada.expect_request(sent("POST", r"/t/\d+")) as posted,
    ):
        drag_days(ada, report, 3)
    settle(ada)
    assert f"due_date={was + timedelta(days=3)}" in (posted.value.post_data or ""), posted.value
    assert due(ada, report) == was + timedelta(days=3), "three days at 8 px didn't land three on"
    glyph = float(node(ada, report).get_attribute("data-cx"))
    with answered(ada, "a drag by the title's far end"):
        start = press(ada, report, at="title")
        glyph_x = node(ada, report).locator(".graph__glyph").bounding_box()["x"]
        assert start[0] - glyph_x > 10 * floor
        slide(ada, start, 3 * floor)
        with ada.expect_request(sent("POST", r"/t/\d+")) as posted:
            ada.mouse.up()
    settle(ada)
    landed = was + timedelta(days=6)
    assert f"due_date={landed}" in (posted.value.post_data or ""), (posted.value.post_data, landed)
    assert float(node(ada, report).get_attribute("data-cx")) == glyph + 3 * floor
    ada.wait_for_function(NAMES_SHOWN, arg=ada.locator("#graph").element_handle(), timeout=3000)
    ada.goto(url)
    settle(ada)
    ok(
        "floor-scale",
        "at 8 px a day a 5 px wiggle opens and sends nothing; three days by the glyph or by"
        " the title's end send the glyph's day plus three; the redraw keeps lane names in view",
    )

    box = ada.locator("#graph")
    assert box.evaluate(TODAY_SHOWN), "the graph didn't open with today in view"
    assert box.evaluate("(b) => b.scrollLeft") == 0, "today is in view at the left, yet it scrolled"
    ada.set_viewport_size({"width": 1024, "height": 960})
    ada.goto(url)
    settle(ada)
    expect(ada.locator("#pane .detail")).to_have_count(0)  # below 1100 the pane is a sheet
    today, wide = box.evaluate("(b) => [Number(b.dataset.todayX), b.clientWidth]")
    assert wide / 3 < today < wide, f"today at {today} of {wide}: nothing is tested at 1024"
    assert box.evaluate("(b) => b.scrollLeft") == 0, "at 1024 the graph opened scrolled"
    assert box.evaluate(NAMES_SHOWN), "at 1024 a lane's name is cut"
    ada.set_viewport_size(DESK)
    ada.goto(url)
    settle(ada)
    expect(ada.get_by_role("img", name=FORWARD)).to_have_count(1)
    late = ada.get_by_role("img", name=LATE)
    expect(late).to_have_count(1)
    expect(late).to_have_class("graph__arrow is-late")
    dash = late.evaluate("(p) => getComputedStyle(p).strokeDasharray")
    assert dash not in ("", "none"), f"the late arrow isn't dashed: {dash!r}"
    milestone = node(ada, "Concert night").locator("a")
    assert milestone.get_attribute("aria-label").endswith("0 of 3 done")
    tray = node(ada, "Order chairs").get_attribute("data-cx")
    assert float(tray) < float(ada.locator("#graph svg").get_attribute("data-x0"))
    ok(
        "arrows",
        "opens at its left edge with today in view there, at 1440 and 1024; an arrow found by"
        " its name, the late one dashed; the milestone's count; the tray",
    )

    step10.no_sideways(ada, "the graph at 1440")
    link = node(ada, "Draft the budget").locator("a")
    link.focus()
    assert opened(ada, lambda: ada.keyboard.press("Enter")) == "Draft the budget"
    expect(node(ada, "Draft the budget")).to_have_class("graph__node is-open")
    assert opened(ada, lambda: node(ada, "Visit the hall").locator(".graph__title").click()) == (
        "Visit the hall"
    )
    ok("open-a-node", "Enter on a node, and a click, open its task in the pane")

    earliest = "Pick the date"
    assert opened(ada, lambda: node(ada, earliest).locator(".graph__title").click()) == earliest
    # Today a little past the left edge: a day the redraw still draws.
    box.evaluate(
        "(b) => { b.scrollLeft += b.querySelector('#graph-today').getBoundingClientRect().left"
        " - b.getBoundingClientRect().left + 30; }"
    )
    day0, at = box.evaluate(LEFT_DAY)
    with ada.expect_response(lambda r: r.url.endswith("/complete")):
        ada.locator(f"#detail-done-{world.made[earliest]}").click()
    settle(ada)
    expect(node(ada, earliest)).to_have_count(0)  # "Show completed" is off: it leaves
    moved, now = box.evaluate(LEFT_DAY)
    assert moved != day0, "the first day didn't move: nothing is tested"
    assert abs(now - at) < 0.05, f"the redraw slid the graph from day {at} to day {now}"
    expect(ada.locator("#pane .detail")).to_be_visible()
    with ada.expect_response(lambda r: r.url.endswith("/complete")):
        ada.locator(f"#detail-done-{world.made[earliest]}").click()
    settle(ada)
    expect(node(ada, earliest)).to_have_count(1)
    ok("pane-redraw", "a tick in the pane redraws the graph, the day at its left edge kept")

    moving = "Choose the pieces"
    was = due(ada, moving)
    posts = Posts(ada)
    with ada.expect_response(lambda r: re.search(r"/t/\d+$", r.url) is not None) as got:
        drag_days(ada, moving, 3)
    settle(ada)
    assert got.value.status == 200 and posts.stop() == [f"POST {got.value.url}"], posts.sent
    assert due(ada, moving) == was + timedelta(days=3), "the node didn't land three days on"
    ada.reload()
    settle(ada)
    assert due(ada, moving) == was + timedelta(days=3), "a reload drew another day"
    assert opened(ada, lambda: node(ada, moving).locator(".graph__title").click()) == moving
    expect(ada.locator("#pane .history__line", has_text="the due date").first).to_be_visible()
    ok("drag", "a node dragged three days posts once; the day holds on reload and in its history")

    posts = Posts(ada)
    wiggle = 2 - float(ada.locator("#graph svg").get_attribute("data-ppd"))  # back over the node
    assert opened(
        ada, lambda: (slide(ada, press(ada, "Visit the hall", at="title"), wiggle), ada.mouse.up())
    ) == ("Visit the hall")
    assert posts.stop() == [], f"a wiggle short of a day sent {posts.sent}"
    start = press(ada, "Draft the budget")
    slide(ada, start, 3 * float(ada.locator("#graph svg").get_attribute("data-ppd")))
    expect(node(ada, "Draft the budget").locator(".graph__when")).not_to_have_text("")
    ada.keyboard.press("Escape")
    ada.mouse.up()
    ada.wait_for_timeout(300)
    expect(ada.locator("#pane .detail")).to_be_visible()
    assert node(ada, "Draft the budget").locator(".graph__when").count() == 0
    ok(
        "still",
        "a wiggle short of a day by the title's end opens and sends nothing; Esc puts back",
    )

    for where, days in (("in place", 0), ("elsewhere", 2)):
        ticked = "Draft the budget"  # waits on nothing: its tick asks no confirmation
        assert opened(ada, lambda t=ticked: node(ada, t).locator(".graph__title").click()) == ticked
        held = Held(ada, re.compile(r"/t/\d+/complete$"))
        ada.locator(f"#detail-done-{world.made[ticked]}").click()
        held.wait()
        start = press(ada, "Visit the hall")  # by today: in view beside the pane
        ppd = float(ada.locator("#graph svg").get_attribute("data-ppd"))
        slide(ada, start, ppd + 6)  # past a day's width: a drag
        expect(node(ada, "Visit the hall")).to_have_class(re.compile(r"is-dragging"))
        with ada.expect_response(lambda r: r.url.endswith("/complete")):
            held.release()
        ada.wait_for_timeout(200)
        assert node(ada, ticked).count() == 1, f"the redraw landed mid-drag ({where})"
        posts = Posts(ada)
        slide(ada, (start[0] + ppd + 6, start[1]), days * ppd - ppd - 6)
        ada.mouse.up()
        ada.wait_for_timeout(500)
        settle(ada)
        assert bool(posts.stop()) == bool(days), f"dropped {where}: {posts.sent}"
        expect(node(ada, ticked)).to_have_count(0)
        ada.goto(f"{url}?completed=1")
        settle(ada)
        assert opened(ada, lambda t=ticked: node(ada, t).locator(".graph__title").click()) == ticked
        with ada.expect_response(lambda r: r.url.endswith("/complete")):
            ada.locator(f"#detail-done-{world.made[ticked]}").click()
        ada.goto(url)
        settle(ada)
    ok("drag-held-redraw", "a redraw answered mid-drag waits for the drop, in place or not")

    lanes_by(ada, "Stage")
    names = ada.locator("#graph .graph__lane-name").evaluate_all(
        "(ts) => ts.map((t) => t.querySelector('title').textContent)"
    )
    assert names == [*(label for label, _ in STAGES), "No value"], names
    expect(ada.locator("#graph .graph__swatch")).to_have_count(len(STAGES) + 1)
    lane = node(ada, "Visit the hall").locator("xpath=..").get_attribute("data-lane")
    was = due(ada, "Visit the hall")
    if shots is not None:
        ada.screenshot(path=str(shots / "graph-stage-1440-light.png"))
    with ada.expect_response(lambda r: re.search(r"/t/\d+$", r.url) is not None) as got:
        drag_days(ada, "Visit the hall", 2)
    settle(ada)
    assert got.value.status == 200, got.value.status
    ada.reload()
    settle(ada)
    assert due(ada, "Visit the hall") == was + timedelta(days=2), "the day didn't hold"
    assert node(ada, "Visit the hall").locator("xpath=..").get_attribute("data-lane") == lane
    lanes_by(ada, "None")
    ok("value-lanes", "by Stage a lane per option and No value, swatched; a drag there holds")

    trayed = "Choose the pieces"
    svg = ada.locator("#graph svg")
    x0, ppd = float(svg.get_attribute("data-x0")), float(svg.get_attribute("data-ppd"))
    cx = float(node(ada, trayed).get_attribute("data-cx"))
    with (
        answered(ada, "a drag into the tray"),
        ada.expect_response(sent("POST", r"/t/\d+")) as got,
    ):
        slide(ada, press(ada, trayed), x0 - cx - 24)
        expect(node(ada, trayed).locator(".graph__when")).to_have_text("No due date")
        ada.mouse.up()
    settle(ada)
    assert got.value.status == 200, got.value.status
    ada.reload()
    settle(ada)
    assert node(ada, trayed).get_attribute("data-due") == "", "the date stayed"
    assert float(node(ada, trayed).get_attribute("data-cx")) < x0, "not drawn in the tray"
    cx = float(node(ada, trayed).get_attribute("data-cx"))
    posts = Posts(ada)
    drag_by(ada, trayed, min(24, x0 - cx - 4))  # moved, but still in the tray
    ada.wait_for_timeout(300)
    assert posts.stop() == [], f"a node let go in its tray sent {posts.sent}"
    to = float(ada.locator("#graph").get_attribute("data-today-x"))
    day0 = date.fromisoformat(svg.get_attribute("data-day0"))
    landed = day0 + timedelta(days=int((to - x0) // ppd))
    with ada.expect_response(lambda r: re.search(r"/t/\d+$", r.url) is not None) as got:
        drag_by(ada, trayed, to - cx)
    settle(ada)
    assert got.value.status == 200, got.value.status
    ada.reload()
    settle(ada)
    assert due(ada, trayed) == landed, (due(ada, trayed), landed)
    ok("tray", "into the tray a node loses its date, within it sends nothing, out of it dates")

    editing(world, bo=True)
    bo = fresh(desk, browser, base, bo_state, errors)
    bo.goto(url)
    settle(bo)
    expect(bo.locator(".list")).to_have_count(1)  # Ada's choice is hers
    show_as(bo, "Graph")
    expect(bo.locator("#graph .graph__node")).to_have_count(len(CONCERT))
    expect(bo.locator("#graph [data-drag]")).to_have_count(len(CONCERT))  # the tray's too
    editing(world, bo=False)
    taken = "Sign the hall contract"
    was, drawn = due(bo, taken), node(bo, taken).get_attribute("transform")
    with step10.expect_refusal(403):
        with bo.expect_response(lambda r: re.search(r"/t/\d+$", r.url) is not None) as got:
            drag_days(bo, taken, 2)
        bo.wait_for_timeout(400)  # the console's lines for the refusal arrive in here
    assert got.value.status == 403, got.value.status
    assert node(bo, taken).get_attribute("transform") == drawn, "the refused node stayed"
    assert due(bo, taken) == was
    ok("refused-drag", "a stale page's drag the server refuses puts the node back")
    bo.reload()
    settle(bo)
    expect(bo.locator("#graph .graph__node")).to_have_count(len(CONCERT))
    expect(bo.locator("#graph [data-drag]")).to_have_count(0)
    show_as(bo, "List")
    bo.context.close()
    ok("view-only", "Bo, only seeing, picks Graph too, with nothing to drag, and back")

    if shots is not None:
        shoot(browser, base, ada_state, errors, url, shots)

    page = fresh(phone, browser, base, ada_state, errors)
    page.goto(url)
    settle(page)
    expect(page.locator(".graph-note")).to_be_visible()
    expect(page.locator("#graph")).to_be_hidden()
    expect(page.locator(".layout-switch__graph")).to_be_hidden()
    step10.no_sideways(page, "the graph's note at 375")
    switch = page.locator(".layout-switch button:visible")
    assert (
        switch.count() == 2
        and min(b["height"] for b in map(lambda i: switch.nth(i).bounding_box(), range(2))) >= 44
    )
    with page.expect_response(lambda r: r.url.endswith("/view")):
        page.locator(".graph-note button").tap()
    settle(page)
    expect(page.locator(".list")).to_have_count(1)
    page.context.close()
    ok("phone", "at 375 the note shows, Graph isn't offered, nothing scrolls; its button lists")

    show_as(ada, "Graph")
    show_as(ada, "List")
    ada.reload()
    settle(ada)
    expect(ada.locator(".list")).to_have_count(1)
    ada.context.close()
    ok("back-to-list", "the switch draws the list again, kept on reload")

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
    with tempfile.TemporaryDirectory(prefix="cairn-graph-") as scratch:
        data = Path(scratch) / "data"
        world = seed(data)
        with step10.serve(data, args.port) as base, sync_playwright() as playwright:
            browser = engine.launch(playwright, args.headed)
            step10.watch(browser)
            try:
                print(f"step 26 at {DESK['width']} and 375 px against {base}")
                with engine.no_workers():
                    graph(browser, base, world, args.shots)
            finally:
                browser.close()
    if logged := step10.taken():
        print(f"step 26 FAILED: the console logged {logged}")
        return 1
    print("step 26 passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
