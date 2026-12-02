"""Smoke step: the search palette, in a real headless browser, at wide and phone widths.

    uv run python -m tests.browser.palette                 # the step; prints each check
    uv run python -m tests.browser.palette --shots DIR     # and screenshots into DIR

It seeds a fresh data directory like step 10 (`step10.seed`: Ada, an admin, and Bo, on the
Program committee, with Ada's two public projects), adds what the palette's checks need (a
private project of Ada's, a word in more tasks than a page holds, a title holding markup, an
unbroken title and email, a completed task and an archived project, enough projects that the
sidebar scrolls, Cy and a disabled Zed, and comments), serves Cairn on 127.0.0.1 (port 8797
unless --port), and drives Chromium at 1280 by 800 ("wide") and at 393 by 852 with touch
("phone"). What the search answers is read in-process with `search_for`, on a read-only
connection to the step's database, for the same person and text.

The pieces (`seed`, `palette`) are importable, for the full smoke to run as one of its steps.
"""

from __future__ import annotations

import argparse
import sqlite3
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

from playwright.sync_api import Browser, BrowserContext, Page, expect, sync_playwright

from cairn.db import Database, projects, tasks
from tests.browser import step10
from tests.browser.sorting import desk, settle

PORT = 8797
WIDE = {"width": 1280, "height": 800}
HINT = "Search tasks, projects, people, teams and comments · "
LANTERNS = 24  # tasks sharing one word: more than a group shows (5) and than a page holds (20)
COMMITTEES = 30  # public projects, so the sidebar scrolls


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
            projects.create(conn, name=f"Committee {n:02}", owner_id=ada, visibility="public")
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
    assert page.evaluate("document.activeElement.id") == "palette-box", "the box isn't focused"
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
    assert focused(page, field), "focus didn't return to the quick-add field"
    tick = page.locator(".task-row button.tick").first
    tick.focus()
    chord(page)
    opened(page)
    chord(page)
    closed(page)
    assert page.evaluate("(t) => document.activeElement === t", tick.element_handle())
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
            browser = playwright.chromium.launch(headless=not args.headed)
            try:
                print(
                    f"the palette at {WIDE['width']} and {step10.PHONE['width']} px against {base}"
                )
                palette(browser, base, world, args.shots)
            finally:
                browser.close()
    print("the palette step passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
