"""Smoke step: the search palette, in a real headless browser, at wide and phone widths.

    uv run python -m tests.browser.palette                 # the step; prints each check
    uv run python -m tests.browser.palette --shots DIR     # and screenshots into DIR

It seeds a fresh data directory like step 10 (`step10.seed`: Ada, an admin, and Bo, on the
Program committee, with Ada's two public projects), adds what the palette's checks need (a
private project of Ada's; a word in more tasks than a page holds, in enough projects that the
sidebar scrolls and in comments; a title holding markup; an unbroken title and email; a
completed task and an archived project; Cy and a disabled Zed), serves Cairn on 127.0.0.1 (port 8797
unless --port), and drives Chromium at 1280 by 800 ("wide") and at 393 by 852 with touch
("phone"). What the search answers is read in-process with `search_for`, on a read-only
connection to the step's database, for the same person and text.

The pieces (`seed`, `palette`) are importable, for the full smoke to run as one of its steps.
"""

from __future__ import annotations

import argparse
import re
import sqlite3
import sys
import tempfile
from contextlib import suppress
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import Browser, BrowserContext, Page, expect, sync_playwright

from cairn.db import Database, comments, connect, projects, tasks, users
from cairn.web.api.search import GROUPS, search_for
from cairn.web.routes.palette import HEADINGS, PAGE
from tests.browser import engine, step10
from tests.browser.sorting import desk, settle

PORT = 8797
WIDE = {"width": 1280, "height": 800}
HINT = "Search tasks, projects, people, teams and comments · "
LANTERNS = 24  # tasks sharing one word: more than a group shows (5) and than a page holds (20)
COMMITTEES = 30  # public projects, so the sidebar scrolls and a phone's results do
NOTES = 30  # comments on the call for papers: the one a result names is out of view
MARKUP = "<b>Bold</b> **gala** plans"
UNBROKEN = "Wayfinding" + "e" * 190  # 200 characters with nowhere to wrap
NOTHING, FAILED = "Nothing found.", "Search isn't available right now."


def seed(data: Path) -> SimpleNamespace:
    """Step 10's world, and what the palette's checks find in it."""
    world = step10.seed(data)
    world.data = data
    with Database(data / "cairn.db") as db, db.write() as conn:
        ada, workshop = world.ada, world.workshop

        def task(title: str, project: int) -> int:
            return tasks.create(conn, title=title, created_by=ada, project_id=project)

        world.ledger = projects.create(conn, name="Ada's ledger", owner_id=ada, colour="rose")
        world.secret = task("Lantern float budget", world.ledger)
        world.lanterns = [task(f"Lantern {n:02}", workshop) for n in range(1, LANTERNS + 1)]
        for n in range(1, COMMITTEES + 1):
            projects.create(
                conn, name=f"Lantern committee {n:02}", owner_id=ada, visibility="public"
            )
        world.markup = task(MARKUP, workshop)
        world.unbroken = task(UNBROKEN, world.reading)
        world.poster = task("Finished poster", workshop)
        tasks.set_done(conn, world.poster, True)
        world.almanac = projects.create(
            conn, name="Old almanac", owner_id=ada, visibility="public", colour="sand"
        )
        projects.archive(conn, world.almanac)
        world.cy = users.create(
            conn,
            username="cy",
            display_name="Cy Example",
            email="c" * 188 + "@example.org",  # 200 characters with nowhere to wrap
            password_hash="not a password",
        )
        zed = users.create(
            conn,
            username="zed",
            display_name="Zed Example",
            email="zed@example.org",
            password_hash="not a password",
        )
        users.set_disabled(conn, zed, True)
        for n in range(NOTES):
            if n == NOTES // 2:
                world.quokka = comments.add(
                    conn, world.call, world.bo, "Quokka catering decided here"
                )
            comments.add(conn, world.call, (ada, world.bo)[n % 2], f"Lantern note {n} on the call")
        world.walrus = comments.add(conn, world.call, ada, "Walrus remark")
        comments.delete(conn, world.walrus)
    return world


# Helpers -------------------------------------------------------------------------------------


def peek(world: SimpleNamespace, sql: str) -> int:
    with sqlite3.connect(f"file:{world.data / 'cairn.db'}?mode=ro", uri=True) as conn:
        return conn.execute(sql).fetchone()[0]


def counts(world: SimpleNamespace) -> tuple[int, ...]:
    """Tasks, completed tasks, comments and history lines: what a palette must never change."""
    return tuple(
        peek(world, f"SELECT count(*) FROM {what}")
        for what in ("task", "task WHERE completed_at IS NOT NULL", "comment", "activity")
    )


def chord(page: Page) -> None:
    page.keyboard.press("ControlOrMeta+k")


def is_open(page: Page) -> bool:
    return page.evaluate("document.getElementById('palette').open")


def opened(page: Page) -> None:
    """The palette is open and still, its box focused and empty."""
    page.wait_for_function("document.getElementById('palette').open")
    page.evaluate(
        "Promise.all(document.getElementById('palette').getAnimations().map((a) => a.finished))"
    )
    expect(page.locator("#palette-box"), "the box isn't focused").to_be_focused()
    assert page.input_value("#palette-box") == ""


def closed(page: Page) -> None:
    """Closed, and its close event handled (it fires a task after `open` turns false)."""
    page.wait_for_function("!document.getElementById('palette').open")
    page.evaluate("new Promise((done) => setTimeout(done))")


def hint(page: Page) -> str:
    """The hint as this page's platform words it (Playwright's ControlOrMeta follows it too)."""
    apple = page.evaluate("/Mac|iPhone|iPad|iPod/.test(navigator.platform)")
    return HINT + ("⌘K" if apple else "Ctrl+K")


def control(page: Page, within: str = "body"):
    """The one Search button showing."""
    shown = page.locator(within).get_by_role("button", name="Search", exact=True)
    shown = shown.filter(visible=True)
    expect(shown).to_have_count(1)
    return shown


def record_prevented(page: Page) -> None:
    """A bubbling listener on window that records whether the chord's keydown was prevented."""
    page.evaluate(
        "window.addEventListener('keydown', (e) => {"
        " if (e.key.toLowerCase() === 'k') window.prevented = e.defaultPrevented; })"
    )


def focused(page: Page, selector: str) -> bool:
    return page.evaluate("(s) => document.activeElement.matches(s)", selector)


def search(page: Page, text: str) -> None:
    """Put `text` in the box, and wait until the answer for it is shown (or refused)."""
    page.fill("#palette-box", text)
    page.wait_for_function("!document.getElementById('palette-results').hasAttribute('aria-busy')")


_GROUPS = """() => [...document.querySelectorAll('#palette-results [role=group]')].map((g) => [
  document.getElementById(g.getAttribute('aria-labelledby')).textContent.trim(),
  [...g.querySelectorAll('a[role=option]')].map((a) => a.getAttribute('href')),
])"""


def shown(page: Page) -> list[list]:
    """The palette's groups as shown: each heading, and its results' links in order."""
    return page.evaluate(_GROUPS)


def answer(world: SimpleNamespace, who: str, text: str, **more) -> object:
    """What the search answers this person for this text, read in this process."""
    conn = connect(world.data / "cairn.db", readonly=True)
    try:
        return search_for(conn, users.get(conn, getattr(world, who)), text, **more)
    finally:
        conn.close()


def expected(world: SimpleNamespace, who: str, text: str) -> list[list]:
    found = answer(world, who, text)
    return [
        [HEADINGS[kind], [hit.url for hit in got.results]]
        for kind, name in GROUPS.items()
        if (got := getattr(found, name)).results
    ]


def option_text(page: Page, id: str, part: str) -> str:
    return page.locator(f"#{id} .palette__{part}").inner_text().strip()


class Held:
    """Holds /palette's answers for the texts named, until released; logs every text asked."""

    def __init__(self, page: Page) -> None:
        self.page, self.texts, self.routes, self.asked = page, set(), [], []
        page.route("**/palette?*", self.handle)

    def handle(self, route) -> None:
        text = parse_qs(urlsplit(route.request.url).query).get("q", [""])[0]
        self.asked.append(text)
        if text in self.texts:
            self.routes.append(route)
        else:
            route.continue_()

    def release(self) -> None:
        self.texts.clear()
        for route in self.routes:
            with suppress(Exception):  # the page gave up on it (aborted): nothing to release
                route.continue_()
        self.routes.clear()

    def sent(self, text: str) -> None:
        """Wait until a request for `text` has gone out."""
        for _ in range(100):
            if text in self.asked:
                return
            self.page.wait_for_timeout(50)
        raise AssertionError(f"no request for {text!r}: {self.asked}")

    def done(self) -> None:
        self.release()
        self.page.unroute("**/palette?*", self.handle)


def session(browser: Browser, base: str, who: str) -> dict:
    """One sign-in per person (sign-in is rate limited), reused at every width."""
    context = desk(browser, base, viewport=WIDE)
    step10.sign_in(context.new_page(), who)
    state = context.storage_state()
    context.close()
    return state


# The step ------------------------------------------------------------------------------------


def palette(browser: Browser, base: str, world: SimpleNamespace, shots: Path | None = None):
    """Each check prints as it passes; any failure raises."""
    errors: list[str] = []

    def ok(name: str, what: str) -> None:
        print(f"  ok  {name}: {what}")

    def page_in(context: BrowserContext) -> Page:
        page = context.new_page()
        page.on("pageerror", lambda error: errors.append(str(error)))
        return page

    states = {who: session(browser, base, who) for who in ("ada", "bo")}
    wide = {who: desk(browser, base, viewport=WIDE, storage_state=states[who]) for who in states}
    phone = {who: step10.phone(browser, base, storage_state=states[who]) for who in states}

    opening_and_closing(page_in(wide["ada"]), world, ok, shots)
    opening_on_the_phone(page_in(phone["bo"]), world, ok, shots)
    results_at_wide(page_in(wide["ada"]), page_in(wide["bo"]), world, ok, shots)
    going_there_at_wide(page_in(wide["ada"]), world, ok)
    when_search_fails(page_in(wide["bo"]), states["bo"], world, ok)
    results_on_the_phone(page_in(phone["bo"]), page_in(phone["ada"]), world, ok, shots)
    comments_at_wide(page_in(wide["ada"]), world, ok, errors)
    comments_on_the_phone(page_in(phone["bo"]), world, ok, shots)
    one_kind_at_wide(page_in(wide["ada"]), world, ok, errors)
    one_kind_on_the_phone(page_in(phone["bo"]), world, ok, shots)

    for context in (*wide.values(), *phone.values()):
        context.close()
    assert not errors, errors


def opening_and_closing(page: Page, world: SimpleNamespace, ok, shots) -> None:
    """As Ada, who edits the workshop: its quick add, its rows and its sections' confirms."""
    ada = page
    workshop = f"/p/{world.workshop}"
    page.goto("/")
    settle(page)
    chord(page)
    opened(page)
    ok("chord opens @wide", "Cmd/Ctrl+K on My Tasks opens the palette, its box focused and empty")
    page.keyboard.press("Escape")
    closed(page)
    ok("esc closes @wide", "Esc from the box closes it")

    record_prevented(page)
    chord(page)
    opened(page)
    assert page.evaluate("window.prevented") is True
    ok("chord prevents default @wide", "the chord's keydown reaches the page prevented")
    chord(page)
    closed(page)
    ok("chord closes @wide", "the chord again closes it")

    page.goto(workshop)
    settle(page)
    field = ".add-task input[name=title]"
    page.locator(field).first.focus()
    chord(page)
    opened(page)
    ok("chord in a field @wide", "with focus in quick add, the chord opens it the same way")
    page.keyboard.press("Escape")
    closed(page)
    expect(
        page.locator(f"{field}:focus"), "focus didn't return to the quick-add field"
    ).to_have_count(1)
    tick = page.locator(".task-row button.tick").first
    tick.focus()
    chord(page)
    opened(page)
    chord(page)
    closed(page)
    expect(tick, "focus didn't return to the row's checkbox").to_be_focused()
    ok("focus returns @wide", "after Esc to the field, after the chord to a row's checkbox")

    fresh = page.context.new_page()
    fresh.goto(workshop)
    settle(fresh)
    where = fresh.evaluate("[location.href, history.length]")
    before = counts(world)
    for close in ("Escape", "chord", "button"):
        chord(fresh)
        opened(fresh)
        if close == "Escape":
            fresh.keyboard.press("Escape")
        elif close == "chord":
            chord(fresh)
        else:
            fresh.get_by_role("button", name="Close search").click()
        closed(fresh)
    assert fresh.evaluate("[location.href, history.length]") == where
    assert counts(world) == before
    fresh.close()
    ok("no data or url change @wide", "closing by Esc, chord and button: same URL, history, data")

    page.evaluate("document.activeElement.blur()")
    page.keyboard.press("j")
    row = page.locator("#view .task-row.is-selected")
    expect(row).to_have_count(1)
    picked, url, before = row.get_attribute("id"), page.url, counts(world)
    chord(page)
    opened(page)
    for key in ("j", "k", "x", "n", "Enter"):
        page.keyboard.press(key)
    page.keyboard.press("Escape")
    closed(page)
    expect(page.locator("#view .task-row.is-selected")).to_have_attribute("id", picked)
    assert page.url == url and counts(world) == before
    assert not page.evaluate("document.querySelector('#dialog[open]')")
    assert not focused(page, field)
    ok("list keys stand down @wide", "j k x n Enter typed in the palette left the list alone")

    control(page).click()
    opened(page)
    page.keyboard.press("Escape")
    closed(page)
    ok("control @wide", "a visible Search button in the sidebar opens it by click")
    sidebar = page.locator("#sidebar")
    sidebar.evaluate("(s) => { s.scrollTop = s.scrollHeight; }")
    assert sidebar.evaluate("(s) => s.scrollTop") > 0, "the sidebar didn't scroll"
    box = control(page).bounding_box()
    assert box["y"] >= 0 and box["y"] + box["height"] <= WIDE["height"], box
    control(page).click()
    opened(page)
    page.keyboard.press("Escape")
    closed(page)
    ok("control after sidebar scroll @wide", "scrolled to its end, the sidebar's Search stays")

    chord(page)
    opened(page)
    status = page.locator("#palette-status")
    expect(status).to_have_text(hint(page))
    assert status.get_attribute("role") == "status"
    page.keyboard.type("   ")
    page.wait_for_timeout(200)
    expect(status).to_have_text(hint(page))
    expect(page.locator("#palette [role=option]")).to_have_count(0)
    step10.shoot(page, shots, "palette-wide-empty")
    ok("hint @wide", "empty or blank, it names what it searches and the shortcut; no results")
    page.keyboard.type("lantern")
    page.keyboard.press("Escape")
    closed(page)
    chord(page)
    opened(page)
    expect(status).to_have_text(hint(page))
    page.keyboard.press("Escape")
    closed(page)
    ok("opens empty @wide", "typed in, closed, opened again: the box is empty, the hint shows")

    ada.goto("/")
    settle(ada)
    ada.locator("#sidebar [hx-get='/projects/new']").click()
    ada.wait_for_function("document.getElementById('dialog').open")
    ada.locator("#dialog input[name=name]").fill("Half-typed")
    record_prevented(ada)
    chord(ada)
    ada.wait_for_timeout(200)
    assert not is_open(ada) and ada.evaluate("document.getElementById('dialog').open")
    assert ada.input_value("#dialog input[name=name]") == "Half-typed"
    assert ada.evaluate("window.prevented") is True
    ada.keyboard.press("Escape")
    ada.wait_for_function("!document.getElementById('dialog').open")
    ok("other dialog blocks chord @wide", "over a half-typed form: no palette, the text kept")

    ada.goto(workshop)
    settle(ada)
    delete = ada.locator(".section__delete[hx-confirm]").first
    delete.hover()
    delete.click()
    ada.wait_for_function("document.getElementById('confirm').open")
    chord(ada)
    ada.wait_for_timeout(200)
    assert not is_open(ada) and ada.evaluate("document.getElementById('confirm').open")
    ada.keyboard.press("Escape")
    ada.wait_for_function("!document.getElementById('confirm').open")
    ok("confirm blocks chord @wide", "over a section's delete confirm: no palette")


def opening_on_the_phone(page: Page, world: SimpleNamespace, ok, shots) -> None:
    page.goto("/")
    settle(page)
    chord(page)
    opened(page)
    page.keyboard.press("Escape")
    closed(page)
    ok("chord opens @phone", "Cmd/Ctrl+K opens it at the phone's width too")

    button = control(page)
    assert button.bounding_box()["height"] >= 44
    button.tap()
    opened(page)
    ok("control @phone", "the top bar's Search, 44 px tall, opens it by tap")

    rect = page.locator("#palette").evaluate(
        "(d) => { const r = d.getBoundingClientRect(); return [r.x, r.y, r.width, r.height]; }"
    )
    assert rect == [0, 0, 393, 852], rect
    box = page.locator("#palette-box").bounding_box()
    close = page.get_by_role("button", name="Close search").bounding_box()
    assert box["y"] + box["height"] <= 120, box
    assert box["height"] >= 44 and close["height"] >= 44, (box, close)
    step10.no_sideways(page, "the open palette")
    wide, room = page.locator("#palette").evaluate("(d) => [d.scrollWidth, d.clientWidth]")
    assert wide <= room, (wide, room)
    ok("full screen @phone", "the whole viewport, box at the top, 44 px targets, no sideways")
    expect(page.locator("#palette-status")).to_have_text(hint(page))
    expect(page.locator("#palette [role=option]")).to_have_count(0)
    step10.shoot(page, shots, "palette-phone-empty")
    ok("hint @phone", "the hint, and no results")
    page.get_by_role("button", name="Close search").tap()
    closed(page)

    page.goto(f"/t/{world.call}")
    settle(page)
    in_sheet = control(page, "#pane")
    in_sheet.tap()
    opened(page)
    page.get_by_role("button", name="Close search").tap()
    closed(page)
    ok("control over task sheet @phone", "a task's sheet has its own Search, which opens it")


def results_at_wide(page: Page, bo: Page, world: SimpleNamespace, ok, shots) -> None:
    for who, at in (("ada", page), ("bo", bo)):
        at.goto("/")
        settle(at)
        chord(at)
        opened(at)
        for text in ("lantern", "e", "program"):
            search(at, text)
            assert shown(at) == expected(world, who, text), (who, text)
    ok("results match search @wide", "Ada's and Bo's groups and links are the search's own")

    search(page, "finished poster")
    meta = option_text(page, f"palette-task-{world.poster}", "meta")
    assert meta == "Spring Workshop Done", meta
    search(page, "quokka")
    hit = f"palette-comment-{world.quokka}"
    assert option_text(page, hit, "title") == "Draft the call for papers"
    assert option_text(page, hit, "meta") == "by Bo Example"
    search(page, "cy example")
    assert option_text(page, f"palette-person-{world.cy}", "meta").startswith("cy · ccc")
    search(bo, "cy example")
    assert option_text(bo, f"palette-person-{world.cy}", "meta") == "cy"
    search(page, "almanac")
    assert option_text(page, f"palette-project-{world.almanac}", "meta") == "Archived"
    search(page, "ledger")
    assert option_text(page, f"palette-project-{world.ledger}", "meta") == "Private"
    ok("result details @wide", "homes and Done; a comment's task and author; username, email")

    searched = ("lant", "flo")
    search(page, " ".join(searched))
    spans = page.locator("#palette-results .palette__title, #palette-results .palette__excerpt")
    marked_any = False
    for each in spans.evaluate_all(
        "els => els.map((e) => [e.textContent, [...e.querySelectorAll('mark')].map((m) =>"
        " m.textContent)])"
    ):
        text, marks = each
        words = [w for w in re.findall(r"\w+", text) if w.lower().startswith(searched)]
        assert marks == words, (text, marks)
        marked_any |= bool(marks)
    assert marked_any
    ok("marks @wide", "every mark is a word a searched word starts, and every such word is marked")

    search(page, "gala")
    title = page.locator(f"#palette-task-{world.markup} .palette__title")
    assert title.text_content() == MARKUP
    assert page.locator(f"#palette-task-{world.markup}").locator("b, strong").count() == 0
    ok("literal text @wide", "a title holding <b> and ** shows those characters")

    search(page, "xylophone")
    expect(page.locator("#palette-status")).to_have_text(NOTHING)
    expect(page.locator("#palette-results [role=group]")).to_have_count(0)
    ok("nothing found @wide", "a text that matches nothing says so, with no headings")

    held = Held(page)
    held.texts.add("lantern")
    page.fill("#palette-box", "lantern")
    held.sent("lantern")
    search(page, "program")
    held.release()
    page.wait_for_timeout(300)
    assert held.asked.count("lantern") == 1 and "program" in held.asked, held.asked
    assert shown(page) == expected(world, "ada", "program")
    assert page.locator("#palette-results").get_attribute("data-q") == "program"
    ok("late answer dropped @wide", "an answer for earlier text, let go late, never shows")

    search(page, "lantern")
    where = page.evaluate("[location.href, history.length]")
    held.texts.add("program")
    page.fill("#palette-box", "program")
    expect(page.locator("#palette-results")).to_have_attribute("aria-busy", "true")
    page.locator("#palette-results a[role=option]").first.click()
    page.locator("#palette-results a[role=option]").first.click(modifiers=["ControlOrMeta"])
    page.wait_for_timeout(200)
    assert page.evaluate("[location.href, history.length]") == where and is_open(page)
    assert page.context.pages[-1] == page  # no new tab
    held.release()
    page.wait_for_function("!document.getElementById('palette-results').hasAttribute('aria-busy')")
    ok(
        "stale results inert @wide",
        "while the answer is out, a click on the old results does nothing",
    )

    held.texts.add("finished")
    page.fill("#palette-box", "finished")
    held.sent("finished")
    page.keyboard.press("Enter")
    page.wait_for_timeout(300)
    assert page.evaluate("[location.href, history.length]") == where and is_open(page)
    first = answer(world, "ada", "finished").tasks.results[0].url
    held.release()
    page.wait_for_url(f"**{first}")
    closed(page)
    assert page.evaluate("history.length") == where[1] + 1
    page.goto("/")
    settle(page)
    chord(page)
    opened(page)
    held.texts.add("finished")
    held.asked.clear()
    page.fill("#palette-box", "finished")
    held.sent("finished")
    page.keyboard.press("Enter")
    url = page.url
    search(page, "xylophone")
    held.release()
    page.wait_for_timeout(300)
    assert page.url == url and is_open(page)
    held.done()
    ok("enter waits for current text @wide", "Enter waits for its text's answer; a change drops it")

    text = "lantern" + " " * 1020 + "zzqq"
    assert len(text) > 1024 and expected(world, "ada", "lantern zzqq") == []  # whole, nothing
    search(page, text)
    assert shown(page) == expected(world, "ada", text) == expected(world, "ada", "lantern")
    expect(page.locator("#palette-status")).not_to_have_text(FAILED)
    ok("long text @wide", "past 1,024 characters it shows what the search answers, no error")

    search(page, "lantern")
    step10.shoot(page, shots, "palette-wide-results")
    options = page.locator("#palette-results [role=option]")
    count = options.count()
    assert count > 5 and page.locator("#palette-more-task").count() == 1

    def at_highlight() -> int:
        state = page.evaluate(
            """() => {
              const all = [...document.querySelectorAll('#palette-results [role=option]')];
              const on = all.filter((o) => o.getAttribute('aria-selected') === 'true');
              const list = document.getElementById('palette-results').getBoundingClientRect();
              const r = on[0] && on[0].getBoundingClientRect();
              return [on.length, all.indexOf(on[0]),
                document.getElementById('palette-box').getAttribute('aria-activedescendant')
                  === (on[0] && on[0].id),
                Boolean(r) && r.top >= list.top - 1 && r.bottom <= list.bottom + 1];
            }"""
        )
        assert state[0] == 1 and state[2] and state[3], state
        return state[1]

    assert at_highlight() == 0
    for n in range(1, count + 1):
        page.keyboard.press("ArrowDown")
        assert at_highlight() == min(n, count - 1)
    for n in range(count - 2, -2, -1):
        page.keyboard.press("ArrowUp")
        assert at_highlight() == max(n, 0)
    ok(
        "highlight moves and stops @wide",
        f"Down and Up walk all {count} options and stop at the ends",
    )

    box = page.locator("#palette-box")
    listbox = page.locator("#palette-results")
    assert box.get_attribute("role") == "combobox" and listbox.get_attribute("role") == "listbox"
    assert box.get_attribute("aria-controls") == "palette-results"
    assert box.get_attribute("aria-expanded") == "true"
    assert page.evaluate(
        """() => [...document.querySelectorAll('#palette-results [role=option]')].every((o) => {
          const g = o.closest('[role=group]');
          const h = g && document.getElementById(g.getAttribute('aria-labelledby'));
          return h && h.textContent.trim().length > 0;
        })"""
    )
    assert page.locator("#palette-status").get_attribute("aria-live") == "polite"
    search(page, "xylophone")
    assert box.get_attribute("aria-expanded") == "false"
    ok(
        "aria combobox @wide",
        "a combobox controlling a listbox, options in named groups, polite status",
    )

    search(page, "lantern")
    links = page.evaluate(
        """() => [...document.querySelectorAll('#palette-results [role=option]')].map((o) =>
          [o.tagName, o.getAttribute('href'), o.dataset.more || null])"""
    )
    urls = [url for _, group in expected(world, "ada", "lantern") for url in group]
    assert [h for tag, h, more in links if not more] == urls, links
    assert all((tag == "A") != bool(more) for tag, _, more in links), links
    ok("results are links @wide", "each result is a link to its url; a more item is not")
    page.keyboard.press("Escape")
    closed(page)


def going_there_at_wide(page: Page, world: SimpleNamespace, ok) -> None:
    def go(text: str, kind: str, how: str = "Enter") -> str:
        page.goto("/")
        settle(page)
        start = page.evaluate("history.length")
        page.locator("#sidebar a[data-nav='/']").focus()
        chord(page)
        opened(page)
        search(page, text)
        first = page.locator("#palette-results [role=option]").first
        assert first.get_attribute("data-kind") == kind, (text, first.get_attribute("id"))
        url = first.get_attribute("href")
        first.click() if how == "click" else page.keyboard.press("Enter")
        closed(page)
        page.wait_for_function("(u) => location.pathname + location.hash === u", arg=url)
        settle(page)
        assert page.evaluate("history.length") == start + 1
        assert not focused(page, "#sidebar a[data-nav='/']")
        return url

    url = go("reading group", "project", how="click")
    expect(page.locator("#view .project")).to_be_visible()
    ok("open by click @wide", f"a click on a result opens it ({url}) and closes the palette")
    url = go("finished poster", "task")
    expect(page.locator(f"#pane [data-task-id='{world.poster}']")).to_have_count(1)
    ok("open task @wide", f"Enter opens the task in the pane at {url}")
    url = go("reading group", "project")
    expect(page.locator(f"#view [data-project-id='{world.reading}']").first).to_be_visible()
    ok("open project @wide", f"Enter opens the project at {url}")
    url = go("cy example", "person")
    expect(page.locator("#view h1")).to_have_text("Cy Example")
    ok("open person @wide", f"Enter opens the person's page at {url}")
    url = go("program committee", "team")
    expect(page.locator("#view h1")).to_have_text("Program committee")
    ok("open team @wide", f"Enter opens the team's page at {url}")
    url = go("quokka", "comment")
    expect(page.locator(f"#pane [data-task-id='{world.call}']")).to_have_count(1)
    ok("open comment @wide", f"Enter opens the comment's task in the pane at {url}")
    page.go_back()
    page.wait_for_function("location.pathname === '/'")
    settle(page)
    expect(page.locator("#topbar-title")).to_have_text("My Tasks")
    ok("back returns @wide", "Back shows the page the palette was opened on")


def when_search_fails(page: Page, state: dict, world: SimpleNamespace, ok) -> None:
    page.goto("/")
    settle(page)
    url = page.url
    chord(page)
    opened(page)
    status = page.locator("#palette-status")

    def fails(text: str) -> None:
        search(page, text)
        expect(status).to_have_text(FAILED)
        assert page.input_value("#palette-box") == text and page.url == url
        expect(page.locator("#palette-results [role=option]")).to_have_count(0)

    page.route("**/palette?*", lambda route: route.abort())
    with step10.expect_refusal(offline=True):
        fails("lantern")
    ok("unavailable offline @wide", "with the network gone it says so and keeps the text")
    page.unroute("**/palette?*")
    page.context.clear_cookies()
    with step10.expect_refusal(401):
        fails("lantern 0")
    assert is_open(page)
    ok("unavailable signed out @wide", "signed out it says so, stays put, keeps the text")
    page.context.add_cookies(state["cookies"])
    page.route("**/palette?*", lambda route: route.fulfill(status=500, body="no"))
    with step10.expect_refusal(500):
        fails("lantern 01")
    ok("unavailable server error @wide", "on a server error it says so and keeps the text")
    page.unroute("**/palette?*")
    search(page, "lantern 02")
    assert shown(page) == expected(world, "bo", "lantern 02")
    expect(status).to_have_text("")
    ok("retry on change @wide", "the next change, with search back, shows results")
    page.keyboard.press("Escape")


def results_on_the_phone(page: Page, ada: Page, world: SimpleNamespace, ok, shots) -> None:
    page.goto("/")
    settle(page)
    control(page).tap()
    opened(page)
    for text in ("lantern", "e", "program"):
        search(page, text)
        assert shown(page) == expected(world, "bo", text), text
    ok("results match search @phone", "Bo's groups and links are the search's own")

    search(page, "lantern")
    step10.shoot(page, shots, "palette-phone-results")
    first = page.locator("#palette-results [role=option]").first.bounding_box()
    assert first["y"] < 426, first
    ok("first result high @phone", f"the first result's top is at {first['y']:.0f} px")
    heights = page.locator("#palette-results [role=option]").evaluate_all(
        "els => els.map((e) => e.getBoundingClientRect().height)"
    )
    close = page.get_by_role("button", name="Close search").bounding_box()["height"]
    box = page.locator("#palette-box").bounding_box()["height"]
    assert min(heights) >= 44 and close >= 44 and box >= 44, (min(heights), close, box)
    ok("targets 44px @phone", f"{len(heights)} options, the close button and the box")
    listbox = page.locator("#palette-results")
    assert listbox.evaluate("(l) => l.scrollHeight > l.clientHeight")
    if engine.only(
        "chromium",
        "results scroll inside @phone",
        "Playwright's mobile WebKit has no mouse wheel, and a scroll made in the page can't show"
        " the page behind holding still",
    ):
        behind = (
            "() => [document.getElementById('view').scrollTop,"
            " document.getElementById('pane').scrollTop, scrollY]"
        )
        still = page.evaluate(behind)
        middle = listbox.bounding_box()
        page.mouse.move(middle["x"] + middle["width"] / 2, middle["y"] + middle["height"] / 2)
        page.mouse.wheel(0, 600)
        page.wait_for_function("document.getElementById('palette-results').scrollTop > 0")
        assert page.evaluate(behind) == still
        ok("results scroll inside @phone", "the results scroll; the page behind doesn't")

    search(page, "wayfinding")
    step10.no_sideways(page, "a 200-character title")
    for selector in ("#palette", "#palette-results"):
        wide, room = page.locator(selector).evaluate("(e) => [e.scrollWidth, e.clientWidth]")
        assert wide <= room, (selector, wide, room)
    ada.goto("/")
    settle(ada)
    control(ada).tap()
    opened(ada)
    search(ada, "cy example")
    assert ada.locator(f"#palette-person-{world.cy}").count() == 1
    step10.no_sideways(ada, "a 200-character email")
    for selector in ("#palette", "#palette-results"):
        wide, room = ada.locator(selector).evaluate("(e) => [e.scrollWidth, e.clientWidth]")
        assert wide <= room, (selector, wide, room)
    ok("no sideways @phone", "an unbroken title and email wrap; nothing scrolls sideways")

    start = page.evaluate("history.length")
    search(page, "reading group")
    page.locator("#palette-results [role=option]").first.tap()
    closed(page)
    page.wait_for_url(f"**/p/{world.reading}")
    settle(page)
    assert page.evaluate("history.length") == start + 1
    ok("open by tap @phone", "a tap on a result opens it")
    page.go_back()
    page.wait_for_function("location.pathname === '/'")
    settle(page)
    expect(page.locator("#topbar-title")).to_have_text("My Tasks")
    ok("back returns @phone", "Back shows My Tasks, where the palette was opened")

    ada.locator("#palette-results [role=option]").first.tap()
    ada.wait_for_url(f"**/people/{world.cy}")
    settle(ada)
    expect(ada.locator("#topbar-title")).to_have_text("Cy Example")
    step10.no_sideways(ada, "a person's page")
    rows = ada.locator("#view .task-row")
    for index in range(rows.count()):
        assert rows.nth(index).bounding_box()["height"] >= 44
    expect(ada.locator("#view")).to_contain_text("Not on a team.")
    ok("person page @phone", "a person result opens their page: name, teams, rows, no sideways")


_TARGET = """(id) => {
  const comment = document.getElementById(id).getBoundingClientRect();
  const pane = document.getElementById('pane').getBoundingClientRect();
  const bar = document.querySelector('#pane .detail__bar').getBoundingClientRect();
  const sticky = getComputedStyle(document.querySelector('#pane .detail__bar')).position
    === 'sticky';
  const top = Math.max(pane.top, 0, sticky ? bar.bottom : 0);
  return [comment.top, top, Math.min(pane.bottom, innerHeight)];
}"""


def marked(page: Page) -> list[str]:
    return page.locator(".comment--target").evaluate_all("els => els.map((e) => e.id)")


def lands(page: Page, world: SimpleNamespace, where: str) -> None:
    """The pane shows the call for papers with Bo's quokka comment marked, and in view."""
    target = f"comment-{world.quokka}"
    expect(page.locator(f"#pane [data-task-id='{world.call}']")).to_have_count(1)
    expect(page.locator(".comment--target")).to_have_count(1)
    assert marked(page) == [target], marked(page)
    page.wait_for_timeout(300)  # htmx's scroll, after the settle
    top, above, below = page.evaluate(_TARGET, target)
    assert above - 1 <= top < below, (where, top, above, below)


def by_palette(page: Page, text: str) -> None:
    chord(page)
    opened(page)
    search(page, text)
    page.keyboard.press("Enter")
    closed(page)
    settle(page)


def comments_at_wide(page: Page, world: SimpleNamespace, ok, errors: list[str]) -> None:
    page.goto("/")
    settle(page)
    by_palette(page, "quokka")
    page.wait_for_function(f"location.hash === '#comment-{world.quokka}'")
    lands(page, world, "wide")
    ok("comment in view @wide", "opened from the palette, the comment is in the pane's view")

    page.goto(f"/t/{world.call}#comment-{world.quokka}")
    settle(page)
    lands(page, world, "wide, loaded")
    ok("comment in view on load @wide", "loaded by its URL, the comment is in the pane's view")

    colour = "(e) => getComputedStyle(e).backgroundColor"
    target = page.locator(f"#comment-{world.quokka}").evaluate(colour)
    other = page.locator(".comment:not(.comment--target)").first.evaluate(colour)
    assert target != other, (target, other)
    ok("one comment marked @wide", "exactly the target carries the mark, and it shows")

    before = page.locator("#pane .comment").count()
    page.fill("#pane .comment-form textarea", "Catering confirmed by phone")
    page.locator("#pane .comment-form button[type=submit]").click()
    expect(page.locator("#pane .comment")).to_have_count(before + 1)
    settle(page)
    assert marked(page) == [f"comment-{world.quokka}"], marked(page)
    ok("mark kept on redraw @wide", "a comment added redraws the list; the mark stays put")

    by_palette(page, "finished poster")
    expect(page.locator(f"#pane [data-task-id='{world.poster}']")).to_have_count(1)
    assert marked(page) == []
    by_palette(page, "draft the call")
    expect(page.locator(f"#pane [data-task-id='{world.call}']")).to_have_count(1)
    assert page.evaluate("location.hash") == "" and marked(page) == []
    ok("mark ends with task @wide", "another task in the pane, then the same task again: unmarked")

    page.goto(f"/t/{world.call}#comment-{world.walrus}")
    settle(page)
    expect(page.locator(f"#pane [data-task-id='{world.call}']")).to_have_count(1)
    page.wait_for_timeout(300)
    assert marked(page) == [] and not errors, errors
    assert not page.evaluate("document.getElementById('toast').matches(':popover-open')")
    ok("deleted comment @wide", "a deleted comment's link opens its task: nothing marked, no error")


def comments_on_the_phone(page: Page, world: SimpleNamespace, ok, shots) -> None:
    page.goto("/")
    settle(page)
    control(page).tap()
    opened(page)
    search(page, "quokka")
    page.locator("#palette-results [role=option]").first.tap()
    closed(page)
    settle(page)
    lands(page, world, "phone")
    step10.shoot(page, shots, "palette-phone-comment")
    ok("comment in view @phone", "opened from the palette, below the sheet's bar")
    page.goto(f"/t/{world.call}#comment-{world.quokka}")
    settle(page)
    lands(page, world, "phone, loaded")
    ok("comment in view on load @phone", "loaded by its URL, below the sheet's bar")


def pages(world: SimpleNamespace, who: str, text: str, kind: str) -> list[list[str]]:
    """The search's one-kind answer for this person and text, page by page, as links."""
    conn = connect(world.data / "cairn.db", readonly=True)
    try:
        me, cursor, found = users.get(conn, getattr(world, who)), None, []
        while True:
            page = search_for(conn, me, text, kind=kind, limit=PAGE, cursor=cursor)
            found.append([hit.url for hit in page.results])
            if not (cursor := page.next):
                return found
    finally:
        conn.close()


def links(page: Page) -> list[str]:
    return page.locator("#palette-results a[role=option]").evaluate_all(
        "els => els.map((e) => e.getAttribute('href'))"
    )


def to_end(page: Page) -> None:
    """Scroll the results to their end, from their top: one scroll event that reaches the end."""
    page.evaluate(
        """async () => {
          const list = document.getElementById('palette-results');
          const frame = () => new Promise((done) => requestAnimationFrame(done));
          list.scrollTop = 0;
          await frame();
          list.scrollTop = list.scrollHeight;
          await frame();
        }"""
    )


def choose_more(page: Page, kind: str) -> None:
    """Down to the kind's "more" option, and Enter: that kind's first page, alone."""
    for _ in range(40):
        if page.locator(f"#palette-more-{kind}").get_attribute("aria-selected") == "true":
            break
        page.keyboard.press("ArrowDown")
    page.keyboard.press("Enter")
    page.wait_for_function(
        "!document.getElementById('palette-results').hasAttribute('aria-busy')"
        " && document.querySelectorAll('#palette-results [role=group]').length <= 1"
    )


def one_kind_at_wide(page: Page, world: SimpleNamespace, ok, errors: list[str]) -> None:
    asked: list[str] = []
    page.on("request", lambda r: asked.append(r.url) if "/palette?" in r.url else None)

    def paged() -> list[str]:
        return [url for url in asked if "cursor=" in url]

    status = page.locator("#palette-status")
    page.goto("/")
    settle(page)
    chord(page)
    opened(page)

    for text in ("lantern", "poster"):
        search(page, text)
        found = answer(world, "ada", text)
        for kind, name in GROUPS.items():
            has = page.locator(f"#palette-more-{kind}").count() == 1
            assert has is getattr(found, name).more, (text, kind)
    ok("more item @wide", "a group ends with More exactly when the search has more")

    search(page, "lantern")
    want = pages(world, "ada", "lantern", "task")
    assert len(want) == 2 and len(want[0]) == PAGE, [len(p) for p in want]
    choose_more(page, "task")
    assert links(page) == want[0] and not paged()
    expect(page.locator("[data-palette-all]")).to_be_visible()
    for _ in range(PAGE - 1):
        page.keyboard.press("ArrowDown")
    expect(page.locator("#palette-results a[role=option]")).to_have_count(PAGE + len(want[1]))
    ok("pages by highlight @wide", f"Down to the {PAGE}th result fetched the next page")

    shown_now = page.evaluate(_GROUPS)
    assert [heading for heading, _ in shown_now] == [HEADINGS["task"]]
    assert links(page) == want[0] + want[1] and len(set(links(page))) == len(links(page))
    ok("one kind in order @wide", f"Tasks alone, {len(links(page))} in the search's order, once")

    before = len(paged())
    page.keyboard.press("ArrowUp")
    page.keyboard.press("ArrowDown")
    to_end(page)
    page.wait_for_timeout(300)
    assert len(paged()) == before, paged()
    ok("paging ends @wide", "at the end of the last page, reaching it again asks nothing")

    page.locator("[data-palette-all]").click()
    page.wait_for_function(
        "!document.getElementById('palette-results').hasAttribute('aria-busy')"
        " && document.querySelectorAll('#palette-results [role=group]').length > 1"
    )
    assert shown(page) == expected(world, "ada", "lantern")
    expect(page.locator("[data-palette-all]")).to_be_hidden()
    expect(page.locator("#palette-box"), "the box isn't focused after All results").to_be_focused()
    ok("all kinds again @wide", "All results shows every kind for the same text")

    choose_more(page, "task")
    search(page, "lantern 1")
    assert links(page) == pages(world, "ada", "lantern 1", "task")[0]
    ok("retype in one kind @wide", "a new text in one kind shows that kind's first page for it")

    search(page, "almanac")
    expect(status).to_have_text(NOTHING)
    expect(page.locator("#palette-results [role=group]")).to_have_count(0)
    ok("nothing found in one kind @wide", "a text with no tasks says so, with no heading")

    search(page, "lantern")
    assert links(page) == want[0]
    page.route("**/palette?*cursor=*", lambda r: r.fulfill(status=400, body="stale cursor text"))
    before = len(paged())
    with step10.expect_refusal(400):
        to_end(page)
        for _ in range(40):
            if len(paged()) > before:
                break
            page.wait_for_timeout(50)
        page.wait_for_timeout(200)
    assert len(paged()) == before + 1, paged()
    expect(status).to_have_text("")
    expect(page.locator("#palette")).not_to_contain_text("stale cursor")
    assert not page.evaluate("document.getElementById('toast').matches(':popover-open')")
    assert links(page) == want[0]
    to_end(page)
    page.wait_for_timeout(300)
    assert len(paged()) == before + 1, paged()
    page.unroute("**/palette?*cursor=*")
    ok("no page-token error @wide", "a 400 for a page ends paging and shows nothing of it")

    search(page, "lantern ")  # a new text: a fresh first page, and paging again
    page.route("**/palette?*cursor=*", lambda r: r.abort())
    with step10.expect_refusal(offline=True):
        to_end(page)
        expect(status).to_have_text(FAILED)
    assert links(page) == want[0]
    page.unroute("**/palette?*cursor=*")
    to_end(page)
    expect(page.locator("#palette-results a[role=option]")).to_have_count(PAGE + len(want[1]))
    expect(status).to_have_text("")
    ok("paging failure shown @wide", "a failed page says so, keeps the results, and tries again")
    assert not errors, errors
    page.keyboard.press("Escape")


def one_kind_on_the_phone(page: Page, world: SimpleNamespace, ok, shots) -> None:
    page.goto("/")
    settle(page)
    control(page).tap()
    opened(page)
    search(page, "lantern")
    want = pages(world, "bo", "lantern", "task")
    page.locator("#palette-more-task").tap()
    page.wait_for_function(
        "!document.getElementById('palette-results').hasAttribute('aria-busy')"
        " && document.querySelectorAll('#palette-results [role=group]').length === 1"
    )
    assert links(page) == want[0]
    step10.shoot(page, shots, "palette-phone-kind")
    box = page.locator("#palette-results").bounding_box()
    page.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    for _ in range(30):
        if len(links(page)) > len(want[0]):
            break
        if engine.webkit():
            engine.instead("pages by scroll @phone", "one scroll event at the end: no wheel")
            to_end(page)
        else:
            page.mouse.wheel(0, 1500)
        page.wait_for_timeout(100)
    expect(page.locator("#palette-results a[role=option]")).to_have_count(sum(map(len, want)))
    assert links(page) == [url for each in want for url in each]
    ok("pages by scroll @phone", "More tasks, then scrolled to the end: the next page came")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--port", type=int, default=PORT)
    parser.add_argument("--shots", type=Path, default=None, help="save screenshots here")
    parser.add_argument("--headed", action="store_true", help="show the browser")
    args = parser.parse_args()
    if args.shots:
        args.shots.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="cairn-palette-") as scratch:
        data = Path(scratch) / "data"
        world = seed(data)
        with step10.serve(data, args.port) as base, sync_playwright() as playwright:
            browser = engine.launch(playwright, args.headed)
            step10.watch(browser)
            try:
                print(
                    f"the palette at {WIDE['width']} and {step10.PHONE['width']} px against {base}"
                )
                with engine.no_workers():
                    palette(browser, base, world, args.shots)
            finally:
                browser.close()
    if logged := step10.taken():
        print(f"the palette step FAILED: the console logged {logged}")
        return 1
    print("the palette step passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
