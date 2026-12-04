"""Smoke step 24: a project's board, in a real headless browser, at desktop and phone widths.

    uv run python -m tests.browser.board                 # the step; prints each check
    uv run python -m tests.browser.board --shots DIR     # and the PR's screenshots into DIR

It seeds a fresh data directory like step 10 (`step10.seed`: Ada, an admin, and Bo, who only
sees Ada's projects), adds a Spring Fair to work in (five sections, one with a long name and
one empty; a Stage single select; cards with people, due dates and values; Bo its editor until
the step takes that away), serves Cairn on 127.0.0.1 (port 8804 unless --port), and drives
Chromium at 1440 by 960 and at 375 by 812 with touch. Each person signs in once (sign-in is
rate limited); later pages reuse the session. Drags are real pointer drags on a grip; a card
held at the board's side scrolls it sideways.

With --shots it photographs the board by Stage and by section at both widths, light and dark
(`board-stage-desk-light`, …, `board-sections-phone-dark`), for the PR.

The pieces (`seed`, `board`) are importable, for the full smoke to run as its step 24.
"""

from __future__ import annotations

import argparse
import re
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

from playwright.sync_api import Browser, BrowserContext, Page, expect, sync_playwright

from cairn.db import Database, fields, projects, sections, tasks, users
from tests.browser import engine, step10
from tests.browser.grouping import hold
from tests.browser.redraw import Held
from tests.browser.sorting import desk, phone
from tests.browser.waits import answered, sent, settle, still, until

PORT = 8804
DESK = {"width": 1440, "height": 960}
PHONE = {"width": 375, "height": 812}

LONG_SECTION = "Waiting on the city's permits and the insurance paperwork"
SECTIONS = ("To do", "Doing", LONG_SECTION, "Review", "Done")
STAGES = (("Idea", "slate"), ("Planned", "sky"), ("Booked", "mint"), ("Paid", "butter"))
PEOPLE = {"mara": "Mara Ito", "kofi": "Kofi Mensah"}
# Each card: (section, title, assignee, due, stage, budget).
FAIR = (
    ("To do", "Sketch the stall map", "mara", "2026-12-08", "Idea", None),
    ("To do", "Ask the bakery about a stall", None, None, "Idea", None),
    ("To do", "Print the posters for the library and the three schools", "kofi", None, None, 40),
    ("Doing", "Book the bouncy castle", "ada", "2026-12-05", "Planned", 300),
    ("Doing", "Find volunteers for the gate", "mara", "2026-12-10", None, None),
    (LONG_SECTION, "Street closure permit", "kofi", "2026-12-02", "Booked", 85),
    ("Review", "Check the raffle prizes", None, "2026-12-12", "Planned", None),
)


def seed(data: Path) -> SimpleNamespace:
    """Step 10's people, and Ada's Spring Fair, which Bo only sees."""
    world = step10.seed(data)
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
        fair = projects.create(
            conn, name="Spring Fair", owner_id=ada, visibility="public", colour="peach"
        )
        parts = {name: sections.create(conn, fair, name) for name in SECTIONS}
        stage = fields.create(conn, name="Stage", type="single_select", created_by=ada)
        options = {label: fields.add_option(conn, stage, label, c) for label, c in STAGES}
        budget = fields.create(
            conn, name="Budget", type="number", created_by=ada, settings={"unit": "$"}
        )
        fields.add_column(conn, fair, stage)
        fields.add_column(conn, fair, budget)
        projects.add_editor(conn, fair, added_by=ada, user_id=world.bo)
        stage_f, budget_f = fields.get(conn, stage), fields.get(conn, budget)
        made = {}
        for part, title, person, due, option, money in FAIR:
            made[title] = tasks.create(
                conn, title=title, created_by=ada, project_id=fair, section_id=parts[part]
            )
            tasks.update(
                conn, made[title], {"assignee_id": who[person] if person else None, "due_date": due}
            )
            if option:
                fields.set_value(conn, made[title], stage_f, str(options[option]))
            if money:
                fields.set_value(conn, made[title], budget_f, str(money))
    world.data, world.fair, world.parts, world.made = data, fair, parts, made
    world.stage, world.options = stage, options
    return world


# Helpers ---------------------------------------------------------------------------------


def columns(page: Page) -> list[dict]:
    """The board's columns as drawn: each name, count and card titles, in order."""
    return page.evaluate(
        """() => [...document.querySelectorAll('#board .board__col')].map((col) => ({
          id: col.id,
          name: col.querySelector('.board__name, .lane__value').textContent.trim(),
          count: Number(col.querySelector('.board__count').textContent),
          cards: [...col.querySelectorAll('.task-card__title')]
            .map((t) => t.textContent.trim()),
        }))"""
    )


def card(page: Page, title: str):
    return page.locator(f'.task-card:has(.task-card__title:text-is("{title}"))')


def show_as(page: Page, name: str, tap: bool = False) -> None:
    """Pick List or Board with the header's switch, and wait for the server to keep it."""
    button = page.locator(".layout-switch button", has_text=name)
    with page.expect_response(
        lambda r: r.url.endswith("/view") and r.request.method == "POST"
    ) as got:
        button.tap() if tap else button.click()
    assert got.value.ok, got.value.status
    settle(page)
    expect(button).to_have_attribute("aria-pressed", "true")


def columns_by(page: Page, name: str, tap: bool = False) -> None:
    """Pick what the board's columns are by, in the view control's Columns block."""
    opener = page.locator(".view__header .view-sort")
    opener.tap() if tap else opener.click()
    block = page.locator('.pop:popover-open [aria-label="Columns"]')
    expect(block).to_have_count(1)
    button = block.get_by_role("button", name=name, exact=True)
    with page.expect_response(
        lambda r: r.url.endswith("/view") and r.request.method == "POST"
    ) as got:
        button.tap() if tap else button.click()
    assert got.value.ok, got.value.status
    settle(page)


def shoot(browser: Browser, base: str, state: dict, errors: list, fair: str, shots: Path, name):
    """The board as the person's view draws it, at both widths, light and dark."""
    for scheme in ("light", "dark"):
        for width, make in (("desk", desk), ("phone", phone)):
            shot = fresh(make, browser, base, state, errors, color_scheme=scheme)
            shot.goto(fair)
            settle(shot)
            shot.wait_for_timeout(300)
            shot.screenshot(path=str(shots / f"{name}-{width}-{scheme}.png"))
            shot.context.close()


def opened(page: Page, action) -> str:
    """Do `action`, which opens a task; the title the pane (or the sheet) then shows."""
    with answered(page, "the act that opens a task"), page.expect_response(sent("GET", r"/t/\d+")):
        action()
    settle(page)
    expect(page.locator("#pane .detail")).to_be_visible()
    still(page)
    title = page.locator("#pane .detail__title").first
    return (
        title.input_value() if title.evaluate("e => e.matches('textarea')") else title.inner_text()
    )


def editing(world: SimpleNamespace, bo: bool) -> None:
    """Make Bo the Spring Fair's editor, or take that away, on the server, as a page he has
    open stays as it was drawn."""
    with Database(world.data / "cairn.db") as db, db.write() as conn:
        if bo:
            projects.add_editor(conn, world.fair, added_by=world.ada, user_id=world.bo)
        else:
            conn.execute(
                "DELETE FROM project_editor WHERE project_id = ? AND user_id = ?",
                (world.fair, world.bo),
            )


def into(page: Page, selector: str) -> tuple[float, float]:
    """A point just above the bottom of a list: a drop there lands last in it."""
    box = page.locator(selector).bounding_box()
    return box["x"] + box["width"] / 2, box["y"] + box["height"] - 8


def drag(page: Page, grip, to: tuple[float, float], midway=None) -> None:
    """Drag by `grip` to the point `to` with real pointer moves; `midway()` runs once the drag
    has started, with the item lifted."""
    grip.scroll_into_view_if_needed()
    box = grip.bounding_box()
    x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
    page.mouse.move(x, y)
    with answered(page, "a press and pull on a grip"):
        page.mouse.down()
        for n in range(1, 4):
            page.mouse.move(x + n * 4, y + n * 2)
            page.wait_for_timeout(25)
        until(page, lambda: page.evaluate("!!Sortable.dragged"), bool, "the drag started")
    if midway:
        midway()
    for n in range(1, 13):
        page.mouse.move(x + (to[0] - x) * n / 12, y + (to[1] - y) * n / 12)
        page.wait_for_timeout(30)
    page.wait_for_timeout(250)  # the lists' animation settles where the item is let go
    page.mouse.move(to[0], to[1] + 1)
    page.mouse.up()


def moves(page: Page) -> list[str]:
    """The move posts the page sends from now on, as a list that fills as they go."""
    sent: list[str] = []

    def heard(request) -> None:
        if request.method == "POST" and re.search(r"/t/\d+/move$", request.url):
            sent.append(request.url)

    page.on("request", heard)
    return sent


def order(page: Page, selector: str) -> list[list[str]]:
    """Each matching list's task ids, in order."""
    return page.locator(selector).evaluate_all(
        "els => els.map((el) => [...el.children].map((c) => c.dataset.taskId).filter(Boolean))"
    )


def at_top(page: Page, selector: str) -> tuple[float, float]:
    """A point on the upper quarter of a list's first card: a drop there would land first."""
    box = page.locator(f"{selector} > .task-card").first.bounding_box()
    return box["x"] + box["width"] / 2, box["y"] + box["height"] * 0.25


def view_post(page: Page, values: dict) -> None:
    """Change the person's own view from the page, as the view menu's buttons post it: the
    page is redrawn in place, not loaded."""
    with page.expect_response(lambda r: r.url.endswith("/view") and r.request.method == "POST"):
        page.evaluate(
            "(values) => htmx.ajax('POST', location.pathname.replace(/\\/t\\/\\d+$/, '')"
            " + '/view', {target: '#view', swap: 'innerHTML', values,"
            " source: document.querySelector('.view-sort')})",
            values,
        )
    settle(page)


def done(world: SimpleNamespace, title: str, value: bool) -> None:
    """Complete a task, or open it again, on the server."""
    with Database(world.data / "cairn.db") as db, db.write() as conn:
        tasks.set_done(conn, world.made[title], value)


def held_then_refused(page: Page, world, tick, grip, to, gone, lists: str) -> None:
    """A tick's answer held mid-drag, and the drop then refused: Bo's editing right goes while
    the card or row is in the air. The page ends as a reload draws it: the held redraw lands
    (the ticked task leaves), and the dragged one is back where it was."""
    held = Held(page, re.compile(r"/t/\d+/complete$"))
    tick.click()
    held.wait()

    def mid_drag() -> None:
        with page.expect_response(lambda r: r.url.endswith("/complete")):
            held.release()
        page.wait_for_timeout(200)
        editing(world, bo=False)

    with step10.expect_refusal(403):
        with page.expect_response(lambda r: r.url.endswith("/move")) as got:
            drag(page, grip, to, mid_drag)
        page.wait_for_timeout(500)
    assert got.value.status == 403, got.value.status
    settle(page)
    shown = order(page, lists)
    reload = page.context.new_page()
    reload.goto(page.url)
    settle(reload)
    assert gone().count() == 0, "the redraw held through the refused drop never landed"
    assert shown == order(reload, lists), "the page isn't what a reload draws"
    reload.close()


def heights(page: Page, selector: str) -> list[float]:
    return page.locator(selector).evaluate_all(
        "els => els.filter((e) => e.offsetParent !== null)"
        ".map((e) => e.getBoundingClientRect().height)"
    )


def session(browser: Browser, base: str, who: str) -> dict:
    signed_in = desk(browser, base)
    step10.sign_in(signed_in.new_page(), who)
    state = signed_in.storage_state()
    signed_in.close()
    return state


def fresh(make, browser: Browser, base: str, state: dict, errors: list, **options) -> Page:
    context: BrowserContext = make(browser, base, storage_state=state, **options)
    page = context.new_page()
    page.on("pageerror", lambda error: errors.append(str(error)))
    return page


# Step 24 ---------------------------------------------------------------------------------


def board(browser: Browser, base: str, world: SimpleNamespace, shots: Path | None = None):
    """Each check prints as it passes; any failure raises."""

    def ok(name: str, what: str) -> None:
        print(f"  ok  {name}: {what}")

    fair = f"/p/{world.fair}"
    errors: list[str] = []
    login = fresh(desk, browser, base, None, errors)
    login.goto("/login")
    panel = login.locator("form.card").evaluate(
        "(f) => { const s = getComputedStyle(f); return [s.cursor, s.borderTopWidth]; }"
    )
    assert panel == ["auto", "0px"], f"the sign-in panel took a card's style: {panel}"
    login.context.close()
    ada_state, bo_state = session(browser, base, "ada"), session(browser, base, "bo")
    by_section = {name: [t for p, t, *_ in FAIR if p == name] for name in SECTIONS}

    ada = fresh(desk, browser, base, ada_state, errors)
    ada.goto(fair)
    settle(ada)
    expect(ada.locator(".list")).to_have_count(1)
    expect(ada.locator(".layout-switch button", has_text="List")).to_have_attribute(
        "aria-pressed", "true"
    )
    show_as(ada, "Board")
    drawn = columns(ada)
    assert [c["name"] for c in drawn] == list(SECTIONS), drawn
    assert [c["cards"] for c in drawn] == [by_section[n] for n in SECTIONS], drawn
    assert all(c["count"] == len(c["cards"]) for c in drawn), drawn
    expect(ada.locator(".list")).to_have_count(0)
    expect(ada.locator(".view-sort__group")).to_contain_text("Columns: Sections")
    ada.reload()
    settle(ada)
    assert columns(ada) == drawn, "a reload lost the board"
    ok("switch-to-board", "the switch draws a column per section, kept on reload")

    first = FAIR[0][1]
    shown = opened(ada, lambda: card(ada, first).locator(".task-card__marks").click())
    assert shown == first, shown
    expect(card(ada, first)).to_have_class(re.compile(r"\bis-open\b"))
    other = FAIR[3][1]
    link = card(ada, other).locator(".task-card__title")
    link.focus()
    assert opened(ada, lambda: ada.keyboard.press("Enter")) == other
    ok("open-a-card", "a click on a card, and Enter on its title, open the pane")

    scroller = ada.locator("#board")
    wide = scroller.evaluate("(b) => b.scrollWidth - b.clientWidth")
    assert wide > 100, f"the board doesn't scroll sideways ({wide} px): nothing is tested"
    scroller.evaluate("(b) => { b.scrollLeft = 120; }")
    step10.no_sideways(ada, "the board at 1440")
    tick = card(ada, FAIR[5][1]).locator("button.tick")
    # Where the board stood as the tick's own request was sent (a click scrolls its target into
    # view first); another request going out first doesn't count.
    scroller.evaluate(
        "(b) => document.addEventListener('htmx:beforeRequest', (e) => {"
        " const sent = e.detail.requestConfig;"
        " if (window.sentAt === undefined && sent.verb === 'post'"
        " && sent.path.endsWith('/complete')) window.sentAt = b.scrollLeft; })"
    )
    with ada.expect_response(lambda r: r.url.endswith("/complete")):
        tick.click()
    settle(ada)
    expect(card(ada, FAIR[5][1])).to_have_count(0)  # "Show completed" is off: it leaves
    at, now = scroller.evaluate("(b) => [window.sentAt, b.scrollLeft]")
    assert at > 0, "the board wasn't scrolled sideways: nothing is tested"
    assert now == at, f"the redraw moved the board from {at} px to {now} px"
    expect(ada.locator("#pane .detail")).to_be_visible()
    ada.goto(f"{fair}?completed=1")
    settle(ada)
    with ada.expect_response(lambda r: r.url.endswith("/complete")):
        card(ada, FAIR[5][1]).locator("button.tick").click()
    settle(ada)
    expect(card(ada, FAIR[5][1])).not_to_have_class(re.compile(r"\bis-done\b"))
    ada.goto(fair)
    settle(ada)
    ok("tick-redraws", "a tick redraws the board in place, its sideways scroll and pane kept")

    doing = f"#board-s-{world.parts['Doing']}-cards"
    sent = moves(ada)
    moved = FAIR[0][1]
    with ada.expect_response(lambda r: r.url.endswith("/move")) as got:
        drag(ada, card(ada, moved).locator(".task-card__grip"), into(ada, doing))
    assert got.value.status == 200, got.value.status
    settle(ada)
    shown = columns(ada)
    assert moved in shown[1]["cards"] and moved not in shown[0]["cards"], shown
    assert sorted(shown[1]["cards"]) == sorted([*by_section["Doing"], moved]), shown
    assert len(sent) == 1, sent
    ada.reload()
    settle(ada)
    assert columns(ada) == shown, "a reload drew the board otherwise"
    ok("drag-to-column", "a card dragged by its grip into the next column posts one move, as shown")

    ticked, carried = FAIR[1][1], FAIR[2][1]
    held = Held(ada, re.compile(r"/t/\d+/complete$"))
    card(ada, ticked).locator("button.tick").click()
    held.wait()

    def mid_drag() -> None:
        with ada.expect_response(lambda r: r.url.endswith("/complete")):
            held.release()
        ada.wait_for_timeout(200)
        assert card(ada, ticked).count() == 1, "the redraw landed mid-drag"

    with ada.expect_response(lambda r: r.url.endswith("/move")) as got:
        drag(ada, card(ada, carried).locator(".task-card__grip"), into(ada, doing), mid_drag)
    assert got.value.ok, got.value.status
    settle(ada)
    expect(card(ada, ticked)).to_have_count(0)
    shown = columns(ada)
    assert carried in shown[1]["cards"] and len(shown[1]["cards"]) == 4, shown
    ada.reload()
    settle(ada)
    assert columns(ada) == shown, "a reload drew the board otherwise"
    ada.goto(f"{fair}?completed=1")
    settle(ada)
    with ada.expect_response(lambda r: r.url.endswith("/complete")):
        card(ada, ticked).locator("button.tick").click()
    ada.goto(fair)
    settle(ada)
    ok("drag-held-redraw", "a redraw answered mid-drag waits; the drop's own answer lands")

    doing_cards = f"#board-s-{world.parts['Doing']}-cards"
    view_post(ada, {"sort": "title:asc"})  # redrawn in place: each column's Sortable made again
    before = columns(ada)
    within = before[1]["cards"]
    assert len(within) > 1 and within == sorted(within, key=str.casefold), within
    sent = moves(ada)
    drag(ada, card(ada, within[-1]).locator(".task-card__grip"), at_top(ada, doing_cards))
    ada.wait_for_timeout(600)
    settle(ada)
    assert not sent, f"a drag within a sorted column posted {sent}"
    assert columns(ada) == before, "a sorted column took a new order"
    view_post(ada, {"sort": "manual"})
    ok("sorted-column", "after a sort change, a drag within a sorted column moves nothing")

    bo = fresh(desk, browser, base, bo_state, errors)
    bo.goto(fair)
    settle(bo)
    expect(bo.locator(".list")).to_have_count(1)  # Ada's choice is hers
    show_as(bo, "Board")
    assert bo.locator("#board .task-card__grip").count() == len(FAIR), "an editor has no grips"
    editing(world, bo=False)
    before = order(bo, "#board .board__cards")
    taken = columns(bo)[0]["cards"][0]
    with step10.expect_refusal(403):
        with bo.expect_response(lambda r: r.url.endswith("/move")) as got:
            drag(bo, card(bo, taken).locator(".task-card__grip"), into(bo, doing))
        bo.wait_for_timeout(400)  # the console's lines for the refusal arrive in here
    assert got.value.status == 403, got.value.status
    assert order(bo, "#board .board__cards") == before, "the refused card stayed where it fell"
    editing(world, bo=True)
    bo.reload()
    settle(bo)
    ticked = FAIR[6][1]
    held_then_refused(
        bo,
        world,
        card(bo, ticked).locator("button.tick"),
        card(bo, taken).locator(".task-card__grip"),
        into(bo, doing),
        lambda: card(bo, ticked),
        "#board .board__cards",
    )
    done(world, ticked, False)
    editing(world, bo=True)
    show_as(bo, "List")
    rows = "#sections .rows"
    first_row = bo.locator(f"{rows} .task-row").first
    expect(first_row.locator(".task-row__grip")).to_have_count(1)
    editing(world, bo=False)
    before = order(bo, rows)
    with step10.expect_refusal(403):
        with bo.expect_response(lambda r: r.url.endswith("/move")) as got:
            first_row.hover()
            to = into(bo, f"#rows-{world.parts['Doing']}")
            drag(bo, first_row.locator(".task-row__grip"), to)
        bo.wait_for_timeout(400)
    assert got.value.status == 403, got.value.status
    assert order(bo, rows) == before, "the refused row stayed where it fell"
    editing(world, bo=True)
    bo.reload()
    settle(bo)
    first_row = bo.locator(f"{rows} .task-row").first
    first_row.hover()
    held_then_refused(
        bo,
        world,
        step10.task_row(bo, ticked).locator("button.tick"),
        first_row.locator(".task-row__grip"),
        into(bo, f"#rows-{world.parts['Doing']}"),
        lambda: step10.task_row(bo, ticked),
        rows,
    )
    done(world, ticked, False)
    ok(
        "refused-drop",
        "a drop the server refuses puts the card, or the row, back where it was, and a redraw"
        " held through it lands: the page is what a reload draws",
    )

    show_as(bo, "Board")
    cards = bo.locator("#board .task-card").count()
    assert cards == len(FAIR), cards
    assert bo.locator("#board button.tick").count() == 0
    assert bo.locator("#board .tick--still").count() == cards
    assert bo.locator("#board input, #board .grip, #board [data-sortable-tasks]").count() == 0
    opened(bo, lambda: card(bo, first).locator(".task-card__marks").click())
    expect(bo.locator("#pane .detail [name=title]")).to_have_count(0)
    ok("view-only", "Bo picks Board too; no tick, grip or input, and a read-only pane")
    bo.context.close()

    show_as(ada, "List")
    expect(ada.locator("#board")).to_have_count(0)
    expect(ada.locator(".list")).to_have_count(1)
    ada.reload()
    settle(ada)
    expect(ada.locator(".list")).to_have_count(1)
    ok("back-to-list", "the switch draws the list again, kept on reload")

    show_as(ada, "Board")
    columns_by(ada, "Stage")
    drawn = columns(ada)
    assert [c["name"] for c in drawn] == [*(n for n, _ in STAGES), "No value"], drawn
    paid = f"#board-field-{world.stage}-{world.options['Paid']}"
    assert columns(ada)[3]["cards"] == [], "Paid holds a card: nothing is tested"
    sent: list[str] = []
    ada.on(
        "request",
        lambda r: (
            sent.append(r.url)
            if r.method == "POST" and re.search(r"/t/\d+/fields/\d+$", r.url)
            else None
        ),
    )
    staged = FAIR[0][1]
    with ada.expect_response(lambda r: re.search(r"/t/\d+/fields/\d+$", r.url)) as got:
        drag(ada, card(ada, staged).locator(".task-card__grip"), into(ada, f"{paid}-cards"))
    assert got.value.status == 200, got.value.status
    settle(ada)
    assert len(sent) == 1, sent
    assert columns(ada)[3]["cards"] == [staged], columns(ada)
    ada.reload()
    settle(ada)
    assert columns(ada)[3]["cards"] == [staged], "a reload put the card back"
    opened(ada, lambda: card(ada, staged).locator(".task-card__marks").click())
    expect(ada.locator("#pane")).to_contain_text("Paid")
    ok("drag-to-value", "a card dragged into the empty Paid column posts its value once, kept")

    with Database(world.data / "cairn.db") as db, db.write() as conn:
        fields.archive_option(conn, world.options["Idea"])
    ada.goto(fair)
    settle(ada)
    idea = f"#board-field-{world.stage}-{world.options['Idea']}-cards"
    assert ada.locator(idea).get_attribute("data-drop-path") is None
    assert columns(ada)[0]["cards"], "Idea holds no card: its column isn't drawn"
    before = order(ada, "#board .board__cards")
    sent.clear()
    planned = columns(ada)[1]["cards"][0]
    drag(ada, card(ada, planned).locator(".task-card__grip"), into(ada, idea))
    ada.wait_for_timeout(600)
    settle(ada)
    assert not sent, f"a drop on an archived option's column posted {sent}"
    assert order(ada, "#board .board__cards") == before, "an archived option's column took a card"
    with Database(world.data / "cairn.db") as db, db.write() as conn:
        conn.execute(
            "UPDATE field_option SET archived_at = NULL WHERE id = ?", (world.options["Idea"],)
        )
    ada.goto(fair)
    settle(ada)
    ok("archived-column", "an archived option's column takes no card and posts nothing")

    # A card held near the board's right edge scrolls it that way, and lifted again and held
    # near its left edge, back: a board's drag scrolls it sideways (a list's doesn't). Two lifts,
    # not one: in WebKit, SortableJS's autoscroll often doesn't turn round within one drag. The
    # first drop puts the card in the column at the right edge; the second puts it back.
    scroller = ada.locator("#board")
    wide = scroller.evaluate("(b) => b.scrollWidth - b.clientWidth")
    assert wide > 100, f"the board doesn't scroll sideways ({wide} px): nothing is tested"
    scroller.evaluate("(b) => { b.scrollLeft = 0; }")
    before = {c["name"]: sorted(c["cards"]) for c in columns(ada)}
    title = columns(ada)[0]["cards"][0]
    card(ada, title).hover()
    edge = scroller.bounding_box()
    y = card(ada, title).bounding_box()["y"] + 12

    def read():
        return scroller.evaluate("(b) => b.scrollLeft")

    grip = card(ada, title).locator(".task-card__grip")
    [right] = hold(ada, grip, [(edge["x"] + edge["width"] - 10, y)], read)
    there = read()
    [left] = hold(ada, grip, [(edge["x"] + 10, y)], read)
    assert right > 100 and there > 100 and left < there - 100, (wide, right, there, left)
    after = {c["name"]: sorted(c["cards"]) for c in columns(ada)}
    assert after == before, f"the card didn't come back to its column: {after}"
    ok("drag-sideways", f"a card held at the board's right edge scrolled it {right} px, then back")

    if shots is not None:
        ada.goto(fair)
        shoot(browser, base, ada_state, errors, fair, shots, "board-stage")
    columns_by(ada, "Assignee")
    assert len(columns(ada)) == 4, columns(ada)  # Ada, Kofi, Mara, and no one
    expect(ada.locator("#board .task-card__grip")).to_have_count(0)
    expect(ada.locator("#board [data-drop-path]")).to_have_count(0)
    columns_by(ada, "Sections")
    ok("by-assignee", "by assignee the board only shows: no grip, no drop")
    ada.context.close()

    page = fresh(phone, browser, base, ada_state, errors)
    page.goto(fair)
    settle(page)
    show_as(page, "Board", tap=True)
    step10.no_sideways(page, "the board at 375")
    switch = heights(page, ".layout-switch button")
    heads = heights(page, "#board .board__head")
    cards = heights(page, "#board .task-card[hx-get]")
    assert len(switch) == 2 and min(switch) >= 44, switch
    assert len(heads) == len(SECTIONS) and min(heads) >= 44, heads
    assert len(cards) == len(FAIR) and min(cards) >= 44, cards
    snap = page.locator("#board").evaluate("(b) => getComputedStyle(b).scrollSnapType")
    assert snap.startswith("x mandatory"), snap
    col = page.locator("#board .board__col").first.bounding_box()
    assert PHONE["width"] - 100 < col["width"] < PHONE["width"] - 20, col
    grips = page.locator("#board .task-card__grip")
    assert grips.count() == len(FAIR), "Ada's cards drew no grips: nothing is tested"
    assert not any(grips.nth(i).is_visible() for i in range(grips.count())), "a grip at 375"
    shown = opened(page, lambda: card(page, first).locator(".task-card__marks").tap())
    assert shown == first, shown
    ok(
        "phone",
        "nothing scrolls sideways but the board, which snaps to a column; the switch, "
        "the headers and the cards 44 px or more, no grip; a tap opens the sheet",
    )
    page.context.close()

    if shots is not None:
        shoot(browser, base, ada_state, errors, fair, shots, "board-sections")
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
    with tempfile.TemporaryDirectory(prefix="cairn-board-") as scratch:
        data = Path(scratch) / "data"
        world = seed(data)
        with step10.serve(data, args.port) as base, sync_playwright() as playwright:
            browser = engine.launch(playwright, args.headed)
            step10.watch(browser)
            try:
                print(f"step 24 at {DESK['width']} and {PHONE['width']} px against {base}")
                with engine.no_workers():
                    board(browser, base, world, args.shots)
            finally:
                browser.close()
    if logged := step10.taken():
        print(f"step 24 FAILED: the console logged {logged}")
        return 1
    print("step 24 passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
