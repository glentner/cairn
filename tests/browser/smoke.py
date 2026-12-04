"""The acceptance smoke: §5 steps 1 to 13, then sorting a list as step 14, grouping one as
step 15, opening subtasks in one as step 16, the search palette as step 17, scrolling a list
wider than its view as step 18, a change morphed into the page as step 19, what a task
waits on as step 20, milestones as step 21, a list's column widths as step 22, long names in
pills as step 23, a project's board as step 24, a row dragged by touch as step 25 and a
project's graph as step 26, in order, in a real headless browser: Chromium, or WebKit
(Safari's engine).

    uv run python -m tests.browser.smoke                  # PASS or FAIL per step
    uv run python -m tests.browser.smoke --shots DIR      # and screenshots per step in DIR
    uv run python -m tests.browser.smoke --engine webkit  # in WebKit (or CAIRN_SMOKE_ENGINE=webkit)
    uv run python -m tests.browser.smoke --keep-going     # a failure skips only what needs it
    uv run python -m tests.browser.smoke --steps 18-26    # only these steps (CI's halves)
    uv run python -m tests.browser.smoke --late-transitions 400  # as a loaded runner draws

It starts from nothing: a fresh data directory, `cairn init`, and the first admin through a
door made by the real `cairn invite --admin`. From there everything a person does happens in
the browser (clicks and typing), the API parts through HTTP with a key minted in the browser,
and `cairn restore` through the real command into a second fresh data directory, which it then
serves. Step 10 is `tests/browser/step10.py`'s phone flow, on its own seeded data. Step 12
uploads sample files made here from invented content (`tests/samples.py`). Step 13 connects
FastMCP's own client to the server's `/mcp` over HTTP, with a key minted in the browser. Step
14 is `tests/browser/sorting.py`, sorting a list at desktop and phone widths, step 15
`tests/browser/grouping.py`, grouping one into lanes, folding and dragging, step 16
`tests/browser/subtasks.py`, opening tasks to show their subtasks and working in those rows,
step 17 `tests/browser/palette.py`, the search palette at wide and phone widths, step 18
`tests/browser/columns.py`, a list wider than its view, step 19 `tests/browser/redraw.py`, a
change's answer morphed into the page, step 20 `tests/browser/dependencies.py`, what a
task waits on, step 21 `tests/browser/milestones.py`, milestones, step 22
`tests/browser/widths.py`, dragging a list's columns to the widths you want, step 23
`tests/browser/pills.py`, long names in pills, step 24 `tests/browser/board.py`, a project's
board, step 25 `tests/browser/touch.py`, a row dragged with a finger and a list swiped on a
phone, and step 26 `tests/browser/graph.py`, a project's graph, each on its own seeded data.
Cairn runs on 127.0.0.1: port 8791 for the main server, 8792 for the restored one, 8793 for
the phone, 8794 for sorting, 8795 for grouping, 8796 for subtasks, 8797 for the palette, 8798
for step 18, 8799 for step 19, 8800 for step 20, 8801 for step 21, 8802 for step 22, 8806 for
step 23, 8804 for step 24, 8803 for step 25 and 8805 for step 26.
Links are only ever read, never followed: nothing leaves 127.0.0.1.

The database is only ever read here: for ids, and to confirm what the screens can't show (a
door's tries left, that removing someone from a team changed no task, a backup's
`quick_check`, the blobs a backup names).

Each step prints one PASS or FAIL line with its reason; the first failure skips the rest
(they build on each other) and the exit status is non-zero. With `--keep-going`, as CI's WebKit
jobs run it, a failure skips only the steps that build on it (1 to 9 and 11 to 13 build on each
other; 10 and 14 to 25 stand on their own data), so one run shows every step that fails.
`--steps FIRST-LAST` runs only those steps, taking all of 1 to 9 and 11 to 13 or none of them;
CI runs WebKit's smoke in two such halves. A step fails too on any console error or uncaught
error in any of its pages, but the refusals it causes on purpose (`step10.watch`,
`step10.expect_refusal`) and the lines an engine logs on its own (`engine.DIFFER`), and on a
`#main` left without its `#view`.

Every step waits for a still page one way (`tests/browser/waits.py`): nothing htmx sent is out,
swapping or settling, and no view transition is pending or running, since every swap runs in
one and while it does every point hit-tests to `<html>`. `--late-transitions MS` holds every
view transition MS after its swap before it starts, as a loaded runner is late to start one:
the smoke passes under it too, and it shows by hand a check that acts before the page is still.

`tests/browser/engine.py` chooses the engine, for every step. The run's first line names it and
its version; a check that only one engine can make says on its step's PASS line that the other
skipped it, and why, and a check WebKit fails for a reason a seed records says `known`.
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import io
import os
import re
import sqlite3
import subprocess
import sys
import tempfile
import time
import traceback
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager, redirect_stdout
from pathlib import Path
from urllib.parse import urlsplit

import httpx
from fastmcp import Client
from fastmcp.client.transports import StreamableHttpTransport
from playwright.sync_api import Browser, BrowserContext, Page, expect, sync_playwright

from tests import samples
from tests.browser import (
    board,
    columns,
    dependencies,
    engine,
    graph,
    grouping,
    milestones,
    palette,
    pills,
    redraw,
    sorting,
    step10,
    subtasks,
    touch,
    waits,
    widths,
)
from tests.browser.waits import settle, still

MAIN, RESTORED, PHONE_PORT, SORTING_PORT, GROUPING_PORT = 8791, 8792, 8793, 8794, 8795
SUBTASKS_PORT = 8796
PALETTE_PORT = 8797
COLUMNS_PORT = 8798
REDRAW_PORT = 8799
DEPENDENCIES_PORT = 8800
MILESTONES_PORT = 8801
WIDTHS_PORT = 8802
BOARD_PORT = 8804
GRAPH_PORT = 8805
PILLS_PORT = 8806
TOUCH_PORT = 8803
# The steps that build on each other's data, in order; the rest stand on their own.
CHAIN = frozenset({1, 2, 3, 4, 5, 6, 7, 8, 9, 11, 12, 13})
DESK = {"width": 1440, "height": 960}

ADMIN = {"email": "mara@example.org", "username": "mara", "name": "Mara Quill"}
SECOND = {"email": "bo@example.org", "username": "bo", "name": "Bo Lindqvist"}
ADMIN_PW = "the first admin's passphrase"
SECOND_PW = "the second person's passphrase"
NEW_PW = "a fresh passphrase after the reset"

PUBLIC, PRIVATE, TEAM = "Spring Colloquium", "Chairs only", "Program committee"
TASK, LOOSE = "Invite the keynote speaker", "Book the lecture hall"
TRAVEL, TRAINS = "Speaker travel", "Book the trains"
BADGES = "Order the name badges"
SHEET = "https://docs.google.com/spreadsheets/d/1XmplEsAmpleOnlyNotReal/edit#gid=0"
ELSEWHERE = "https://intranet.example.org/rooms/plan"
NO_MATCH = "That didn't match"

# One field of each type: (name, type, options or settings, how the list edits it).
FIELDS = (
    ("Room", "text", {}, "Hall B"),
    ("Budget", "number", {"unit": "$"}, "1200"),
    ("Decide by", "date", {}, "2026-12-14"),
    ("Meeting", "datetime", {}, "2026-12-10T15:30"),
    ("Stage", "single_select", {"options": "Draft\nReview\nFinal"}, ["Review"]),
    ("Tags", "multi_select", {"options": "Urgent\nMoney\nTravel"}, ["Urgent", "Travel"]),
    ("Reviewer", "person", {}, [ADMIN["name"]]),
    ("Reviewed by", "team", {}, [TEAM]),
)


class StepFailed(Exception):
    pass


def check(condition: object, message: str) -> None:
    if not condition:
        raise StepFailed(message)


# The command line and the database ---------------------------------------------------------


def cairn(data: Path, *args: str) -> str:
    """Run the real `cairn` command on `data`; its output, or a failure with its stderr."""
    env = {**os.environ, "CAIRN_MODE": "development", "CAIRN_DATA": str(data)}
    done = subprocess.run(
        [sys.executable, "-m", "cairn", *args], env=env, capture_output=True, text=True
    )
    check(done.returncode == 0, f"`cairn {' '.join(args)}` failed: {done.stderr.strip()[-300:]}")
    return done.stdout


def peek(data: Path, query: str, *params) -> list[tuple]:
    """Read the live database (WAL lets a reader in beside the server), read-only."""
    conn = sqlite3.connect(f"file:{data / 'cairn.db'}?mode=ro", uri=True)
    try:
        return conn.execute(query, params).fetchall()
    finally:
        conn.close()


def door_from(text: str) -> tuple[str, str]:
    """The path and code of a door printed by `cairn invite` or shown in /admin."""
    link = re.search(r"https?://\S+/door/(\S+)", text)
    code = re.search(r"\b(\d{4} \d{4})\b", text)
    check(link and code, f"no link and code in: {text.strip()[:200]}")
    return f"/door/{link.group(1)}", code.group(1)


# The browser --------------------------------------------------------------------------------


def desk(browser: Browser, base: str) -> BrowserContext:
    return browser.new_context(base_url=base, viewport=DESK)


def sign_in(page: Page, login: str, password: str) -> None:
    page.goto("/login")
    page.fill("#login", login)
    page.fill("#password", password)
    page.click("button[type=submit]")
    page.wait_for_url("**/")
    expect(page.locator("#view h1")).to_have_text("My Tasks")


def walk_door(page: Page, path: str, email: str, code: str) -> None:
    page.goto(path)
    # Its autofocus, before typing: a field focused later takes what is typed into the next.
    expect(page.locator("#email")).to_be_focused()
    page.fill("#email", email)
    page.fill("#code", code)
    page.click("button[type=submit]")


def nav_to(page: Page, label: str) -> None:
    """Follow a sidebar link by its label, as a click does (htmx swaps the view)."""
    page.locator("#sidebar .nav-item", has_text=label).first.click()
    expect(page.locator("#view h1")).to_have_text(label)
    settle(page)


def row(page: Page, title: str):
    return step10.task_row(page, title)


@contextmanager
def answered(page: Page, ending: str) -> Iterator:
    """Wait for the answer to a request whose path ends with `ending`, then for htmx to
    settle, so the next action meets the new elements with their handlers on. Opening a dialog
    needs it too: a control used the moment it appears can beat htmx to it, and a select changed
    then sends nothing (CI's slower runner, 2026-11-30)."""
    with page.expect_response(lambda r: urlsplit(r.url).path.endswith(ending)) as answer:
        yield answer
    settle(page)


def titles_on(page: Page) -> list[str]:
    """The titles of the list's rows: an editor's inputs or a viewer's text."""
    return page.locator(".task-row .task-row__title").evaluate_all(
        "els => els.map((e) => (e.value ?? e.textContent).trim())"
    )


def words_of(locator) -> str:
    """A row's text together with what its inputs hold."""
    values = locator.locator("input").evaluate_all("els => els.map((e) => e.value)")
    return " ".join(" ".join([locator.text_content(), *values]).split())


def open_task(page: Page, title: str) -> None:
    with page.expect_response(lambda r: "/t/" in r.url and r.request.method == "GET"):
        row(page, title).locator(".task-row__open").click()  # the row's chevron, "Details"
    expect(page.locator("#pane .detail")).to_be_visible()
    settle(page)


def toast_after(page: Page, method: str, url: str, values: dict | None = None) -> tuple[int, str]:
    """Send what a control would (htmx, with the page's CSRF header) and read the answer:
    its status, and what the toast then says (a refusal's sentence)."""
    page.evaluate("document.getElementById('toast').textContent = ''")
    with answered(page, url) as answer:
        page.evaluate(
            "([m, u, v]) => { htmx.ajax(m, u, {values: v, swap: 'none', source: document.body}); }",
            [method, url, values or {}],
        )
    status = answer.value.status
    if status >= 400:
        expect(page.locator("#toast")).not_to_have_text("")
    return status, page.locator("#toast").text_content().strip()


def pick(page: Page, scope, labels: list[str]) -> None:
    """Open a select or person cell's popover and choose each label in turn."""
    for label in labels:
        button = scope.locator(".fval__pick")
        if not page.locator(".pop:popover-open").count():
            button.click()
        item = page.locator(".pop:popover-open .picker__item", has_text=label)
        with page.expect_response(lambda r: "/fields/" in r.url and r.request.method == "POST"):
            item.click()
        settle(page)
    page.keyboard.press("Escape")
    expect(page.locator(".pop:popover-open")).to_have_count(0)


def where(error: Exception) -> str:
    """The smoke's own lines the failure came through, outermost first, for the FAIL line: a
    shared helper's line alone (`answered`) doesn't say which action it was waiting on."""
    frames = [f for f in traceback.extract_tb(error.__traceback__) if f.filename == __file__]
    lines = [str(f.lineno) for f in frames if f.name != "main"]
    return f" (smoke.py:{' → '.join(lines)})" if lines else ""


def failed_line(number: int, error: Exception) -> str:
    """A step's FAIL line: its error cut to 400 characters, and then whole, whatever came
    before it, the report of an act that got no answer (`waits.answered`): where its inputs
    landed, whether a view transition ran, and what lies there now."""
    message = " ".join(str(error).split())[:400]
    if (report := " ".join(waits.report_of(error).split())) and report not in message:
        message += f" … the act: {report}"
    return f"FAIL {number:>2}  {type(error).__name__}: {message}{where(error)}"


# The run ------------------------------------------------------------------------------------


class Smoke:
    def __init__(self, browser: Browser, scratch: Path, shots: Path | None) -> None:
        self.browser = browser
        self.scratch = scratch
        self.shots = shots
        self.data = scratch / "data"
        self.base = f"http://127.0.0.1:{MAIN}"
        self.ids: dict[str, int] = {}
        self.pages: dict[str, Page] = {}
        self.key: tuple[str, str] | None = None

    def shoot(self, page: Page, name: str) -> None:
        """A picture of the page once its finite animations (a pane sliding in) are done."""
        if self.shots is None:
            return
        still(page)
        page.screenshot(path=str(self.shots / f"{name}.png"), full_page=True)

    def page(self, who: str) -> Page:
        return self.pages[who]

    def new_page(self, who: str) -> Page:
        context = desk(self.browser, self.base)
        self.pages[who] = context.new_page()
        return self.pages[who]

    def id_of(self, query: str, *params) -> int:
        rows = peek(self.data, query, *params)
        check(len(rows) == 1, f"expected one row for {query!r}, found {len(rows)}")
        return rows[0][0]

    def api(self, token: str | None = None) -> httpx.Client:
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        return httpx.Client(base_url=f"{self.base}/api/v1", headers=headers, timeout=10)

    def token(self) -> str:
        key_id, secret = self.key
        with self.api() as client:
            answer = client.post("/auth/token", json={"key_id": key_id, "secret": secret})
        check(answer.status_code == 200, f"token trade answered {answer.status_code}")
        return answer.json()["access_token"]

    # Step 1 --------------------------------------------------------------------------------

    def step1(self, admin_door: tuple[str, str]) -> str:
        page = self.new_page("admin")
        path, code = admin_door
        walk_door(page, path, ADMIN["email"], code)
        page.wait_for_url("**/door/password")
        expect(page.locator("#display_name")).to_be_focused()  # its autofocus, as at the door
        page.fill("#display_name", ADMIN["name"])
        page.fill("#username", ADMIN["username"])
        page.fill("#password", ADMIN_PW)
        page.fill("#again", ADMIN_PW)
        page.click("button[type=submit]")
        page.wait_for_url("**/")
        expect(page.locator("#sidebar .nav-item", has_text="Admin")).to_be_visible()

        # The admin makes a door for a second email in /admin.
        page.locator("#sidebar .nav-item", has_text="Admin").click()
        page.wait_for_url("**/admin/people")
        page.fill("#invite-email", SECOND["email"])
        page.fill("#invite-note", "Program committee")
        page.get_by_role("button", name="Invite", exact=True).click()
        made = page.locator("#door-result .door-made")
        expect(made).to_be_visible()
        self.shoot(page, "01-admin-door-made")
        path, code = door_from(made.text_content())
        door = self.id_of(
            "SELECT id FROM door WHERE email = ? AND used_at IS NULL", SECOND["email"]
        )

        def tries() -> int:
            return peek(self.data, "SELECT tries_left FROM door WHERE id = ?", door)[0][0]

        bo = self.new_page("bo")
        start = tries()
        wrong = f"{(int(code.replace(' ', '')) + 1) % 10**8:08d}"
        with step10.expect_refusal(400):
            walk_door(bo, path, SECOND["email"], f"{wrong[:4]} {wrong[4:]}")
            first = bo.locator("[role=alert]").text_content().strip()
        check(tries() == start - 1, "the wrong code didn't cost a try")
        with step10.expect_refusal(400):
            walk_door(bo, path, "someone.else@example.org", code)
            second = bo.locator("[role=alert]").text_content().strip()
        check(tries() == start - 2, "another email didn't cost a try")
        check(first == second and NO_MATCH in first, f"different messages: {first!r} / {second!r}")
        self.shoot(bo, "01-door-no-match")

        walk_door(bo, path, SECOND["email"], code)
        bo.wait_for_url("**/door/password")
        expect(bo.locator("h1")).to_have_text("Make yourself at home")
        expect(bo.locator("#display_name")).to_be_focused()
        bo.fill("#display_name", SECOND["name"])
        bo.fill("#username", SECOND["username"])
        bo.fill("#password", SECOND_PW)
        bo.fill("#again", SECOND_PW)
        bo.click("button[type=submit]")
        bo.wait_for_url("**/")
        expect(bo.locator("#view h1")).to_have_text("My Tasks")
        expect(bo.locator(".nav-item--me")).to_contain_text(SECOND["name"])

        again = desk(self.browser, self.base).new_page()
        with step10.expect_refusal(404):
            answer = again.goto(path)
            expect(again.locator("body")).to_contain_text("This link doesn't open anymore")
        self.shoot(again, "01-spent-link")
        again.context.close()
        check(answer.status >= 400, f"the spent link answered {answer.status}")
        self.ids["admin"] = self.id_of("SELECT id FROM user WHERE email = ?", ADMIN["email"])
        self.ids["bo"] = self.id_of("SELECT id FROM user WHERE email = ?", SECOND["email"])
        return (
            f"admin joined by the CLI door; 2 misses cost {start}→{tries()} tries with one "
            "message; Bo joined; the spent link refuses"
        )

    # Step 2 --------------------------------------------------------------------------------

    def new_project(self, name: str, visibility: str, colour: str, sections: list[str]) -> int:
        page = self.page("admin")
        with answered(page, "/projects/new"):  # the dialog's controls wired up before use
            page.locator("#sidebar button", has_text="New project").click()
        dialog = page.locator("#dialog")
        expect(dialog.locator("#project-name")).to_be_visible()
        dialog.locator("#project-name").fill(name)
        dialog.locator(f"label.swatch:has(input[value={colour}])").click()
        dialog.locator(f".segmented label:has(input[value={visibility}])").click()
        dialog.get_by_role("button", name="Create project").click()
        page.wait_for_url(re.compile(r"/p/\d+$"))
        expect(page.locator("#view h1")).to_have_text(name)
        project_id = int(page.url.rsplit("/", 1)[1])
        for section in sections:
            field = page.locator(".add-section input[name=name]")
            field.fill(section)
            with answered(page, f"/p/{project_id}/sections"):
                field.press("Enter")
            expect(page.locator(f".section__name[value='{section}']")).to_have_count(1)
            settle(page)
        return project_id

    def step2(self) -> str:
        page = self.page("admin")
        self.ids["public"] = self.new_project(PUBLIC, "public", "peach", ["Program", "Venue"])
        self.shoot(page, "02-public-project")
        self.ids["private"] = self.new_project(PRIVATE, "private", "slate", ["Shortlist"])
        expect(page.locator("#sidebar")).to_contain_text(PUBLIC)
        expect(page.locator("#sidebar")).to_contain_text(PRIVATE)

        page.locator("#sidebar .nav-item", has_text="Admin").click()
        page.get_by_role("link", name="Teams").click()
        page.wait_for_url("**/admin/teams")
        page.fill("#team-name", TEAM)
        page.fill("#team-description", "Talks, reviews and the schedule")
        page.get_by_role("button", name="Make team").click()
        card = page.locator(".team-card", has_text=TEAM)
        expect(card).to_be_visible()
        settle(page)
        with answered(page, "/members"):
            card.locator("select.chip-add").select_option(label=SECOND["name"])
        expect(
            card.locator(".team-card__members .person-chip", has_text=SECOND["name"])
        ).to_be_visible()
        self.shoot(page, "02-team")
        self.ids["team"] = self.id_of("SELECT id FROM team WHERE name = ?", TEAM)
        found = peek(
            self.data,
            "SELECT p.visibility, count(s.id) FROM project p JOIN section s ON s.project_id = p.id"
            " WHERE p.is_inbox = 0 GROUP BY p.id ORDER BY p.id",
        )
        check(found == [("public", 2), ("private", 1)], f"projects and sections: {found}")
        return "a public project (2 sections), a private one (1), and a team holding Bo"

    # Step 3 --------------------------------------------------------------------------------

    def step3(self) -> str:
        page = self.page("admin")
        nav_to(page, PUBLIC)
        add = page.locator(f"#section-{self.section('Program')} .add-task input[name=title]")
        add.fill(TASK)
        with answered(page, f"/p/{self.ids['public']}/tasks"):
            add.press("Enter")
        expect(row(page, TASK)).to_be_visible()
        task = self.id_of("SELECT id FROM task WHERE title = ?", TASK)
        self.ids["task"] = task
        open_task(page, TASK)
        pane = page.locator("#pane")
        with answered(page, f"/t/{task}"):
            pane.locator(f"#team-{task}").select_option(label=TEAM)
        with answered(page, f"/t/{task}/homes"):
            pane.locator("select[aria-label='Add to another project']").select_option(
                label=f"{PRIVATE} · Shortlist"
            )
        expect(pane.locator(".chips .chip", has_text=PRIVATE)).to_be_visible()
        with answered(page, f"/t/{task}/people"):
            pane.locator("select[aria-label='Add someone involved']").select_option(
                label=ADMIN["name"]
            )
        with answered(page, f"/t/{task}/people"):
            pane.locator("select[aria-label='Add someone interested']").select_option(
                label=SECOND["name"]
            )
        self.shoot(page, "03-task-pane")
        homes = peek(self.data, "SELECT project_id FROM task_home WHERE task_id = ?", task)
        check(
            sorted(h[0] for h in homes) == sorted([self.ids["public"], self.ids["private"]]),
            f"homes: {homes}",
        )
        team = peek(self.data, "SELECT team_id FROM task WHERE id = ?", task)[0][0]
        check(team == self.ids["team"], "the team didn't take")
        people = peek(self.data, "SELECT user_id, role FROM task_person WHERE task_id = ?", task)
        check(
            sorted(people)
            == sorted([(self.ids["admin"], "involved"), (self.ids["bo"], "interested")]),
            f"people: {people}",
        )
        return "one task in both projects, owned by the team, Mara involved, Bo interested"

    def section(self, name: str, project: str = "public") -> int:
        return self.id_of(
            "SELECT id FROM section WHERE project_id = ? AND name = ?", self.ids[project], name
        )

    # Step 4 --------------------------------------------------------------------------------

    def step4(self) -> str:
        page = self.page("admin")
        task = self.ids["task"]
        page.goto(f"/p/{self.ids['public']}")
        for name, kind, extra, _ in FIELDS:
            with answered(page, "/fields/new"):
                page.locator(".list__add-field").click()
            form = page.locator("#dialog form.new-field")
            expect(form).to_be_visible()
            form.locator("#field-name").fill(name)
            form.locator(f"label.kind:has(input[value={kind}])").click()
            if "unit" in extra:
                form.locator("#field-unit").fill(extra["unit"])
            if "options" in extra:
                form.locator("#field-options").fill(extra["options"])
            with answered(page, f"/p/{self.ids['public']}/fields"):
                form.get_by_role("button", name="Add field").click()
            expect(page.locator(".list__head .list__col-name", has_text=name)).to_be_visible()
            settle(page)
        ids = dict(
            peek(
                self.data,
                "SELECT f.name, f.id FROM field f JOIN project_field pf ON pf.field_id = f.id"
                " WHERE pf.project_id = ?",
                self.ids["public"],
            )
        )
        check(len(ids) == len(FIELDS), f"columns: {sorted(ids)}")
        self.ids.update({f"field:{name}": ids[name] for name, *_ in FIELDS})

        # Edit each one in the list, on the task's row.
        for name, kind, _, value in FIELDS:
            cell = page.locator(f"#fv-row-{task}-{ids[name]}")
            url = f"/t/{task}/fields/{ids[name]}"
            if kind in ("text", "number"):
                box = cell.locator("input")
                box.click()
                box.fill(value)
                with answered(page, url) as answer:
                    box.press("Enter")
                check(answer.value.ok, f"{name}: {answer.value.status}")
            elif kind in ("date", "datetime"):
                # The row's button opens the browser's own picker; type into its input.
                with answered(page, url) as answer:
                    cell.locator("input.fval__native").fill(value, force=True)
                check(answer.value.ok, f"{name}: {answer.value.status}")
            else:
                pick(page, cell, value)
        settle(page)
        page.reload()
        row_text = words_of(row(page, TASK)).replace("1,200", "1200")
        self.shoot(page, "04-fields-in-list")
        stored = peek(
            self.data,
            "SELECT count(*) FROM (SELECT field_id FROM task_value WHERE task_id = ?"
            " UNION SELECT field_id FROM task_value_option WHERE task_id = ?)",
            task,
            task,
        )[0][0]
        check(stored == len(FIELDS), f"{stored} of {len(FIELDS)} values stored")
        for expected in ("Hall B", "1200", "Review", "Urgent", "Travel", "Mara", TEAM):
            check(expected in row_text, f"the row doesn't show {expected!r}: {row_text[:200]}")
        # The task's owning team is the same team, so look in the team field's own cell.
        team_cell = page.locator(f"#fv-row-{task}-{ids['Reviewed by']} .pill", has_text=TEAM)
        expect(team_cell).to_be_visible()
        return "one field of each of the 8 types added to the public project and set in its list"

    # Step 5 --------------------------------------------------------------------------------

    def step5(self) -> str:
        bo = self.page("bo")
        bo.goto("/")
        sidebar = bo.locator("#sidebar")
        expect(sidebar).to_contain_text(PUBLIC)
        check(PRIVATE not in sidebar.text_content(), "the private project is in Bo's sidebar")
        mine = row(bo, TASK)
        expect(mine).to_be_visible()
        chips = [c.strip() for c in mine.locator(".task-row__chips .chip").all_text_contents()]
        check(chips == [PUBLIC], f"My Tasks chips: {chips}")
        self.shoot(bo, "05-bo-my-tasks")
        nav_to(bo, PUBLIC)
        open_task(bo, TASK)
        homes = [
            c.split("\n")[0].strip() for c in bo.locator("#pane .chips .chip").all_inner_texts()
        ]
        check(len(homes) == 1 and homes[0].startswith(PUBLIC), f"pane chips: {homes}")
        check(PRIVATE not in bo.content(), "the private project's name reached Bo's page")
        self.shoot(bo, "05-bo-task-pane")
        with step10.expect_refusal(404):
            answer = bo.goto(f"/p/{self.ids['private']}")
        check(answer.status == 404, f"the private project answered Bo {answer.status}")
        return (
            "Bo sees the public project and the task with only its public chip, never the "
            "private project; the task is in his My Tasks through the team"
        )

    # Step 6 --------------------------------------------------------------------------------

    def snapshot(self) -> list:
        return [
            peek(self.data, f"SELECT * FROM {table} ORDER BY 1, 2")
            for table in ("task", "task_home", "task_person", "task_value", "task_value_option")
        ] + [peek(self.data, "SELECT count(*) FROM activity")]

    def step6(self) -> str:
        page = self.page("admin")
        before = self.snapshot()
        page.goto("/admin/teams")
        card = page.locator(".team-card", has_text=TEAM)
        with page.expect_response(lambda r: "/members/" in r.url and r.url.endswith("/remove")):
            card.locator(".person-chip", has_text=SECOND["name"]).hover()  # its actions show
            card.get_by_role("button", name=f"Take {SECOND['name']} off {TEAM}").click()
        settle(page)
        expect(
            card.locator(".team-card__members .person-chip", has_text=SECOND["name"])
        ).to_have_count(0)
        self.shoot(page, "06-team-without-bo")
        bo = self.page("bo")
        bo.goto("/")
        expect(bo.locator("#view h1")).to_have_text("My Tasks")
        expect(row(bo, TASK)).to_have_count(0)
        self.shoot(bo, "06-bo-my-tasks")
        check(self.snapshot() == before, "a task (or its homes, people, values, history) changed")
        return (
            "off the team, the task left Bo's My Tasks; no task, home, person, value or "
            "history row changed"
        )

    # Step 7 --------------------------------------------------------------------------------

    def step7(self) -> str:
        bo = self.page("bo")
        bo.locator(".nav-item--me").click()
        bo.wait_for_url("**/settings")
        bo.fill("#key-label", "Smoke assistant")
        bo.get_by_role("button", name="Make a key").click()
        expect(bo.locator("#new-key-secret")).to_be_visible()
        self.key = (
            bo.locator("#new-key-id").inner_text(),
            bo.locator("#new-key-secret").inner_text(),
        )
        self.shoot(bo, "07-api-key")
        token = self.token()
        with self.api(token) as client:
            listed = client.get(f"/projects/{self.ids['public']}/tasks")
            projects = client.get("/projects")
            private = client.get(f"/projects/{self.ids['private']}/tasks")
        check(listed.status_code == 200, f"listing answered {listed.status_code}")
        titles = [t["title"] for t in listed.json()]
        check(TASK in titles, f"tasks listed: {titles}")
        homes = next(t for t in listed.json() if t["title"] == TASK)["homes"]
        check([h["project"] for h in homes] == [PUBLIC], f"the task's homes: {homes}")
        names = [p["name"] for p in projects.json()]
        check(PRIVATE not in names, "the API lists the private project")
        check(
            private.status_code == 404,
            f"the private project's tasks answered {private.status_code}",
        )
        return (
            f"key minted in settings, traded for a token; /api/v1 lists the public project's "
            f"{len(titles)} task(s) and not the private project"
        )

    # Step 8 --------------------------------------------------------------------------------

    def step8(self) -> str:
        page = self.page("admin")
        page.goto("/admin/people")
        person = page.locator("#people tr", has_text=SECOND["email"])
        person.get_by_role("button", name="Reset password").click()
        made = page.locator("#door-result .door-made")
        expect(made).to_contain_text(f"Reset for {SECOND['email']}")
        self.shoot(page, "08-reset-door")
        path, code = door_from(made.text_content())
        old_token = self.token()

        fresh = self.new_page("bo-after")
        walk_door(fresh, path, SECOND["email"], code)
        fresh.wait_for_url("**/door/password")
        expect(fresh.locator("h1")).to_have_text("Choose a new password")
        expect(fresh.locator("form")).to_contain_text("revokes your API keys")
        expect(fresh.locator("#password")).to_be_focused()
        fresh.fill("#password", NEW_PW)
        fresh.fill("#again", NEW_PW)
        fresh.click("button[type=submit]")
        fresh.wait_for_url("**/")
        expect(fresh.locator(".nav-item--me")).to_contain_text(SECOND["name"])

        old = self.page("bo")
        old.goto("/")
        check("/login" in old.url, f"the old session still opens {old.url}")
        self.shoot(old, "08-old-session-signed-out")
        stranger = desk(self.browser, self.base).new_page()
        stranger.goto("/login")
        stranger.fill("#login", SECOND["username"])
        stranger.fill("#password", SECOND_PW)
        with step10.expect_refusal(400):
            stranger.click("button[type=submit]")
            expect(stranger.locator("[role=alert]")).to_be_visible()
        check("/login" in stranger.url, "the old password signed in")
        stranger.context.close()
        with self.api(old_token) as client:
            ended = client.get("/me").status_code
            key_id, secret = self.key
            traded = client.post("/auth/token", json={"key_id": key_id, "secret": secret})
        check(ended == 401, f"a token from before the reset answered {ended}")
        check(traded.status_code == 401, f"the key from before the reset traded: {traded}")
        old.context.close()
        self.pages["bo"] = self.pages.pop("bo-after")
        # The reset revoked Bo's keys: he makes a new one for the steps after.
        fresh.goto("/settings")
        fresh.fill("#key-label", "Smoke assistant, again")
        fresh.get_by_role("button", name="Make a key").click()
        expect(fresh.locator("#new-key-secret")).to_be_visible()
        self.key = (
            fresh.locator("#new-key-id").inner_text(),
            fresh.locator("#new-key-secret").inner_text(),
        )
        return (
            "reset door walked, new password set; the old session is signed out, the old "
            "password, an old token and the old API key refused"
        )

    # Step 9 --------------------------------------------------------------------------------

    def step9(self) -> str:
        page = self.page("admin")
        page.goto("/admin/system")
        with answered(page, "/admin/system/backup"):
            page.get_by_role("button", name="Back up now").click()
        last = page.locator("#backups .backups__last code")
        expect(last).to_be_visible()
        backup = last.inner_text().strip()
        self.shoot(page, "09-backup")
        check(re.fullmatch(r"\d{8}T\d{6}Z\.db", backup), f"backup named {backup!r}")
        made = self.data / "backups" / backup
        check(made.exists(), f"{made} isn't there")
        conn = sqlite3.connect(f"file:{made}?mode=ro", uri=True)
        try:
            verdict = conn.execute("PRAGMA quick_check").fetchone()[0]
        finally:
            conn.close()
        check(verdict == "ok", f"quick_check: {verdict}")

        fresh = self.scratch / "restored"
        fresh.mkdir()
        said = cairn(fresh, "restore", str(made))
        expected = {
            name: sorted(
                t
                for (t,) in peek(
                    self.data,
                    "SELECT t.title FROM task t JOIN task_home h ON h.task_id = t.id"
                    " JOIN project p ON p.id = h.project_id WHERE p.name = ?"
                    " AND t.parent_id IS NULL AND t.deleted_at IS NULL",
                    name,
                )
            )
            for name in (PUBLIC, PRIVATE)
        }
        with step10.serve(fresh, RESTORED) as base:
            context = desk(self.browser, base)
            view = context.new_page()
            sign_in(view, ADMIN["username"], ADMIN_PW)
            for name, titles in expected.items():
                nav_to(view, name)
                shown = sorted(titles_on(view))
                check(shown == titles, f"{name}: restored list {shown}, expected {titles}")
                self.shoot(view, f"09-restored-{name.split()[0].lower()}")
            context.close()
        counts = said.strip().rsplit(": ", 1)[-1]
        return (
            f"Back up now wrote {backup} (quick_check ok); `cairn restore` into a fresh "
            f"directory ({counts}) serves both projects and their tasks"
        )

    # Step 10 -------------------------------------------------------------------------------

    def step10(self) -> str:
        data = self.scratch / "phone"
        world = step10.seed(data)
        said = io.StringIO()
        try:
            with step10.serve(data, PHONE_PORT) as base, redirect_stdout(said):
                step10.step10(self.browser, base, world, self.shots)
        except Exception as error:
            done = [line.strip() for line in said.getvalue().splitlines() if line.strip()]
            raise StepFailed(
                f"after {len(done)} checks ({done[-1] if done else 'none'}): {error}"
            ) from error
        checks = [line for line in said.getvalue().splitlines() if line.strip().startswith("ok")]
        size = f"{step10.PHONE['width']}x{step10.PHONE['height']}"
        return (
            f"{len(checks)} phone checks at {size}: sign in, drawer, switch projects, sheet "
            "and back, complete, quick-add, manifest, icons, home-screen icon, worker, offline"
        )

    # Step 14 -------------------------------------------------------------------------------

    def step14(self) -> str:
        data = self.scratch / "sorting"
        world = sorting.seed(data)
        said = io.StringIO()
        try:
            with step10.serve(data, SORTING_PORT) as base, redirect_stdout(said):
                sorting.sorting(self.browser, base, world, self.shots)
        except Exception as error:
            done = [line.strip() for line in said.getvalue().splitlines() if line.strip()]
            raise StepFailed(
                f"after {len(done)} checks ({done[-1] if done else 'none'}): {error}"
            ) from error
        checks = [
            line.strip().removeprefix("ok").split(":")[0].strip()
            for line in said.getvalue().splitlines()
            if line.strip().startswith("ok")
        ]
        return f"{len(checks)} sorting checks at {sorting.SIZES} px: {', '.join(checks)}"

    # Step 15 -------------------------------------------------------------------------------

    def step15(self) -> str:
        data = self.scratch / "grouping"
        world = grouping.seed(data)
        said = io.StringIO()
        try:
            with step10.serve(data, GROUPING_PORT) as base, redirect_stdout(said):
                grouping.grouping(self.browser, base, world, self.shots)
        except Exception as error:
            done = [line.strip() for line in said.getvalue().splitlines() if line.strip()]
            raise StepFailed(
                f"after {len(done)} checks ({done[-1] if done else 'none'}): {error}"
            ) from error
        checks = [
            line.strip().removeprefix("ok").split(":")[0].strip()
            for line in said.getvalue().splitlines()
            if line.strip().startswith("ok")
        ]
        return f"{len(checks)} grouping checks at 1440 and 375 px: {', '.join(checks)}"

    # Step 16 -------------------------------------------------------------------------------

    def step16(self) -> str:
        data = self.scratch / "subtasks"
        world = subtasks.seed(data)
        said = io.StringIO()
        try:
            with step10.serve(data, SUBTASKS_PORT) as base, redirect_stdout(said):
                subtasks.subtasks(self.browser, base, world, self.shots)
        except Exception as error:
            done = [line.strip() for line in said.getvalue().splitlines() if line.strip()]
            raise StepFailed(
                f"after {len(done)} checks ({done[-1] if done else 'none'}): {error}"
            ) from error
        checks = [
            line.strip().removeprefix("ok").split(":")[0].strip()
            for line in said.getvalue().splitlines()
            if line.strip().startswith("ok")
        ]
        return f"{len(checks)} subtask checks at 1280 and 375 px: {', '.join(checks)}"

    # Step 17: the search palette -------------------------------------------------------------

    def step17(self) -> str:
        data = self.scratch / "palette"
        world = palette.seed(data)
        said = io.StringIO()
        try:
            with (
                step10.serve(data, PALETTE_PORT) as base,
                redirect_stdout(said),
                engine.no_workers(),
            ):
                palette.palette(self.browser, base, world, self.shots)
        except Exception as error:
            done = [line.strip() for line in said.getvalue().splitlines() if line.strip()]
            raise StepFailed(
                f"after {len(done)} checks ({done[-1] if done else 'none'}): {error}"
            ) from error
        checks = [
            line.strip().removeprefix("ok").split(":")[0].strip()
            for line in said.getvalue().splitlines()
            if line.strip().startswith("ok")
        ]
        return f"{len(checks)} palette checks at 1280 and 393 px: {', '.join(checks)}"

    # Step 18 -------------------------------------------------------------------------------

    def step18(self) -> str:
        data = self.scratch / "columns"
        world = columns.seed(data)
        said = io.StringIO()
        try:
            with step10.serve(data, COLUMNS_PORT) as base, redirect_stdout(said):
                columns.columns(self.browser, base, world, self.shots)
        except Exception as error:
            done = [line.strip() for line in said.getvalue().splitlines() if line.strip()]
            raise StepFailed(
                f"after {len(done)} checks ({done[-1] if done else 'none'}): {error}"
            ) from error
        checks = [
            line.strip().removeprefix("ok").split(":")[0].strip()
            for line in said.getvalue().splitlines()
            if line.strip().startswith("ok")
        ]
        widths = "1280, 1440, 1024, 768 and 375 px"
        return f"{len(checks)} wide-list checks at {widths}: {', '.join(checks)}"

    # Step 19 -------------------------------------------------------------------------------

    def step19(self) -> str:
        data = self.scratch / "redraw"
        world = redraw.seed(data)
        said = io.StringIO()
        try:
            with (
                step10.serve(data, REDRAW_PORT) as base,
                redirect_stdout(said),
                engine.no_workers(),
            ):
                redraw.redraw(self.browser, base, world)
        except Exception as error:
            done = [line.strip() for line in said.getvalue().splitlines() if line.strip()]
            raise StepFailed(
                f"after {len(done)} checks ({done[-1] if done else 'none'}): {error}"
            ) from error
        lines = [line.strip() for line in said.getvalue().splitlines()]
        checks = [
            line.removeprefix("ok").split(":")[0].strip() for line in lines if line.startswith("ok")
        ]
        merged = next((line for line in lines if line.startswith("merge:")), "")
        return f"{len(checks)} redraw checks at 1440 and 375 px ({merged}): {', '.join(checks)}"

    # Step 20: what a task waits on -----------------------------------------------------------

    def step20(self) -> str:
        data = self.scratch / "dependencies"
        world = dependencies.seed(data)
        said = io.StringIO()
        try:
            with step10.serve(data, DEPENDENCIES_PORT) as base, redirect_stdout(said):
                dependencies.dependencies(self.browser, base, world, self.shots)
        except Exception as error:
            done = [line.strip() for line in said.getvalue().splitlines() if line.strip()]
            raise StepFailed(
                f"after {len(done)} checks ({done[-1] if done else 'none'}): {error}"
            ) from error
        checks = [
            line.strip().removeprefix("ok").split(":")[0].strip()
            for line in said.getvalue().splitlines()
            if line.strip().startswith("ok")
        ]
        return f"{len(checks)} dependency checks at 1440 and 375 px: {', '.join(checks)}"

    # Step 21: milestones -----------------------------------------------------------------------

    def step21(self) -> str:
        data = self.scratch / "milestones"
        world = milestones.seed(data)
        said = io.StringIO()
        try:
            with step10.serve(data, MILESTONES_PORT) as base, redirect_stdout(said):
                milestones.milestones(self.browser, base, world, self.shots)
        except Exception as error:
            done = [line.strip() for line in said.getvalue().splitlines() if line.strip()]
            raise StepFailed(
                f"after {len(done)} checks ({done[-1] if done else 'none'}): {error}"
            ) from error
        checks = [
            line.strip().removeprefix("ok").split(":")[0].strip()
            for line in said.getvalue().splitlines()
            if line.strip().startswith("ok")
        ]
        return f"{len(checks)} milestone checks at 1440 and 375 px: {', '.join(checks)}"

    # Step 22: a list's column widths ------------------------------------------------------------

    def step22(self) -> str:
        data = self.scratch / "widths"
        world = widths.seed(data)
        said = io.StringIO()
        try:
            with (
                step10.serve(data, WIDTHS_PORT) as base,
                redirect_stdout(said),
                engine.no_workers(),
            ):
                widths.widths(self.browser, base, world, self.shots)
        except Exception as error:
            done = [line.strip() for line in said.getvalue().splitlines() if line.strip()]
            raise StepFailed(
                f"after {len(done)} checks ({done[-1] if done else 'none'}): {error}"
            ) from error
        checks = [
            line.strip().removeprefix("ok").split(":")[0].strip()
            for line in said.getvalue().splitlines()
            if line.strip().startswith("ok")
        ]
        return f"{len(checks)} column-width checks at 1280, 1024 and 375 px: {', '.join(checks)}"

    # Step 23: long names in pills -------------------------------------------------------------

    def step23(self) -> str:
        data = self.scratch / "pills"
        world = pills.seed(data)
        said = io.StringIO()
        try:
            with step10.serve(data, PILLS_PORT) as base, redirect_stdout(said):
                pills.pills(self.browser, base, world, self.shots)
        except Exception as error:
            done = [line.strip() for line in said.getvalue().splitlines() if line.strip()]
            raise StepFailed(
                f"after {len(done)} checks ({done[-1] if done else 'none'}): {error}"
            ) from error
        checks = [
            line.strip().removeprefix("ok").split(":")[0].strip()
            for line in said.getvalue().splitlines()
            if line.strip().startswith("ok")
        ]
        return f"{len(checks)} pill checks at 1440 and 375 px: {', '.join(checks)}"

    # Step 24: a project's board ---------------------------------------------------------------

    def step24(self) -> str:
        data = self.scratch / "board"
        world = board.seed(data)
        said = io.StringIO()
        try:
            with (
                step10.serve(data, BOARD_PORT) as base,
                redirect_stdout(said),
                engine.no_workers(),
            ):
                board.board(self.browser, base, world, self.shots)
        except Exception as error:
            done = [line.strip() for line in said.getvalue().splitlines() if line.strip()]
            raise StepFailed(
                f"after {len(done)} checks ({done[-1] if done else 'none'}): {error}"
            ) from error
        checks = [
            line.strip().removeprefix("ok").split(":")[0].strip()
            for line in said.getvalue().splitlines()
            if line.strip().startswith("ok")
        ]
        return f"{len(checks)} board checks at 1440 and 375 px: {', '.join(checks)}"

    # Step 25 -------------------------------------------------------------------------------

    def step25(self) -> str:
        data = self.scratch / "touch"
        world = touch.seed(data)
        said = io.StringIO()
        try:
            with step10.serve(data, TOUCH_PORT) as base, redirect_stdout(said):
                touch.touch(self.browser, base, world, self.shots)
        except Exception as error:
            done = [line.strip() for line in said.getvalue().splitlines() if line.strip()]
            raise StepFailed(
                f"after {len(done)} checks ({done[-1] if done else 'none'}): {error}"
            ) from error
        checks = [
            line.strip().removeprefix("ok").split(":")[0].strip()
            for line in said.getvalue().splitlines()
            if line.strip().startswith("ok")
        ]
        size = f"{step10.PHONE['width']}x{step10.PHONE['height']}"
        return f"{len(checks)} touch checks at {size}: {', '.join(checks)}"

    # Step 26: a project's graph ---------------------------------------------------------------

    def step26(self) -> str:
        data = self.scratch / "graph"
        world = graph.seed(data)
        said = io.StringIO()
        try:
            with (
                step10.serve(data, GRAPH_PORT) as base,
                redirect_stdout(said),
                engine.no_workers(),
            ):
                graph.graph(self.browser, base, world, self.shots)
        except Exception as error:
            done = [line.strip() for line in said.getvalue().splitlines() if line.strip()]
            raise StepFailed(
                f"after {len(done)} checks ({done[-1] if done else 'none'}): {error}"
            ) from error
        checks = [
            line.strip().removeprefix("ok").split(":")[0].strip()
            for line in said.getvalue().splitlines()
            if line.strip().startswith("ok")
        ]
        return f"{len(checks)} graph checks at 1440 and 375 px: {', '.join(checks)}"

    # Step 11 -------------------------------------------------------------------------------

    def step11(self) -> str:
        admin, bo = self.page("admin"), self.page("bo")
        public, task = self.ids["public"], self.ids["task"]
        room = self.ids["field:Room"]

        # Setting the scene as the admin: Bo back on the team, and a task owned by no one he
        # belongs to.
        admin.goto("/admin/teams")
        card = admin.locator(".team-card", has_text=TEAM)
        with answered(admin, "/members"):
            card.locator("select.chip-add").select_option(label=SECOND["name"])
        admin.goto(f"/p/{public}")
        add = admin.locator(f"#section-{self.section('Venue')} .add-task input[name=title]")
        add.fill(LOOSE)
        with answered(admin, f"/p/{public}/tasks"):
            add.press("Enter")
        loose = self.id_of("SELECT id FROM task WHERE title = ?", LOOSE)
        inbox = self.id_of(
            "SELECT id FROM project WHERE owner_id = ? AND is_inbox = 1", self.ids["bo"]
        )

        # The marks, as Bo, who isn't a project editor.
        bo.goto(f"/p/{public}")
        marks = []
        expect(bo.locator(".project__readonly")).to_be_visible()
        marks.append("pill")
        for absent in (
            "[aria-label='Project settings']",
            ".add-section",
            ".add-task",
            ".list__add-field",
        ):
            expect(bo.locator(absent)).to_have_count(0)
        expect(row(bo, LOOSE).locator(".tick--still")).to_be_visible()
        expect(row(bo, TASK).locator("button.tick")).to_be_visible()
        marks.append("dotted checkbox")
        open_task(bo, LOOSE)
        expect(bo.locator("#pane .view-only")).to_contain_text("View only")
        expect(bo.locator("#pane h2.detail__title--text")).to_have_text(LOOSE)
        marks.append("pane line")
        self.shoot(bo, "11-view-only-pane")
        open_task(bo, TASK)
        expect(bo.locator("#pane .view-only")).to_have_count(0)
        locked = bo.locator("#pane .locked").all_inner_texts()
        labels = sorted(" ".join(t.split()) for t in locked)
        check(
            labels == ["Assignee", "Interested", "Involved", "Projects", "Team"],
            f"row locks: {labels}",
        )
        marks.append("row locks")
        for absent in (
            f"#pane select#assignee-{task}",
            f"#pane select#team-{task}",
            "#pane select[aria-label='Add to another project']",
            "#pane .chip__x",
        ):
            expect(bo.locator(absent)).to_have_count(0)
        self.shoot(bo, "11-team-task-pane")

        # What Bo may not do, through the browser (what the control would send; the toast says
        # why) and through the API, refused in the same words.
        token = self.token()
        refused = {
            "rename the project": (
                ("POST", f"/p/{public}", {"name": "Renamed", "colour": "peach"}),
                ("PATCH", f"/projects/{public}", {"name": "Renamed"}),
            ),
            "add a section": (
                ("POST", f"/p/{public}/sections", {"name": "Extra"}),
                ("POST", f"/projects/{public}/sections", {"name": "Extra"}),
            ),
            "create a task": (
                ("POST", f"/p/{public}/tasks", {"title": "Sneaky"}),
                ("POST", f"/projects/{public}/tasks", {"title": "Sneaky"}),
            ),
            "change the assignee": (
                ("POST", f"/t/{task}", {"assignee_id": str(self.ids["bo"])}),
                ("PATCH", f"/tasks/{task}", {"assignee_id": self.ids["bo"]}),
            ),
            "change the team": (
                ("POST", f"/t/{task}", {"team_id": ""}),
                ("PATCH", f"/tasks/{task}", {"team_id": None}),
            ),
            "change the homes": (
                ("POST", f"/t/{task}/homes", {"place": f"{inbox}:"}),
                ("POST", f"/tasks/{task}/homes", {"project_id": inbox}),
            ),
            "edit a task owned by no one he belongs to": (
                ("POST", f"/t/{loose}", {"title": "Mine now"}),
                ("PATCH", f"/tasks/{loose}", {"title": "Mine now"}),
            ),
        }
        before = self.snapshot()
        with self.api(token) as client, step10.expect_refusal(403):
            for what, ((method, url, values), (api_method, api_url, body)) in refused.items():
                status, said = toast_after(bo, method, url, values)
                answer = client.request(api_method, api_url, json=body)
                check(status == 403, f"{what}: the page answered {status}")
                check(answer.status_code == 403, f"{what}: the API answered {answer.status_code}")
                check(
                    said == answer.json()["error"],
                    f"{what}: page said {said!r}, API said {answer.json()['error']!r}",
                )
        check(self.snapshot() == before, "a refused edit changed something")
        check(
            peek(self.data, "SELECT name FROM project WHERE id = ?", public)[0][0] == PUBLIC,
            "renamed",
        )

        # What Bo may do, through the browser...
        bo.goto(f"/t/{task}")
        settle(bo)
        title = bo.locator(f"#detail-title-{task}")
        title.fill(f"{TASK}, confirmed")
        with answered(bo, f"/t/{task}") as answer:
            title.press("Enter")
        check(answer.value.ok, f"title: {answer.value.status}")
        box = bo.locator(f"#fv-pane-{task}-{room} input")
        box.fill("Hall C")
        with answered(bo, f"/t/{task}/fields/{room}") as answer:
            box.press("Enter")
        check(answer.value.ok, f"field: {answer.value.status}")
        with answered(bo, f"/t/{task}/complete") as answer:
            bo.locator(f"#detail-done-{task}").click()
        check(answer.value.ok, f"complete: {answer.value.status}")
        comment = bo.locator(f"#comments-{task} textarea[name=body]")
        comment.fill("I'll ask the speaker about Thursday.")
        with answered(bo, f"/t/{task}/comments"):
            bo.locator(f"#comments-{task}").get_by_role("button", name="Comment").click()
        expect(bo.locator(f"#comments-{task} .comment")).to_contain_text("ask the speaker")

        # ...and through the API.
        with self.api(token) as client:
            done = client.patch(
                f"/tasks/{task}",
                json={"title": TASK, "completed": False, "fields": {str(room): "Hall D"}},
            )
            said = client.post(f"/tasks/{task}/comments", json={"body": "And through the API."})
        check(done.status_code == 200, f"API PATCH answered {done.status_code}: {done.text[:120]}")
        check(said.status_code == 201, f"API comment answered {said.status_code}")
        state = peek(self.data, "SELECT title, completed_at FROM task WHERE id = ?", task)[0]
        check(state == (TASK, None), f"the task after the API: {state}")

        # The history shows who changed what, and which came through the API.
        bo.goto(f"/t/{task}")
        history = bo.locator(f"#history-{task}")
        lines = [
            " ".join(t.split())
            for t in history.locator(".history__line .history__body").all_inner_texts()
        ]
        bo_lines = [line for line in lines if line.startswith("Bo ")]
        check(len(bo_lines) >= 6, f"Bo's history lines: {bo_lines}")
        check(any("via API" in line for line in bo_lines), "no line marked via API")
        check(any("Hall C" in line for line in bo_lines), "the field change isn't in the history")
        self.shoot(bo, "11-history")

        # The admin makes the team a project editor: the marks vanish, the refused edits work.
        admin.goto(f"/p/{public}")
        with answered(admin, f"/p/{public}/edit"):
            admin.locator(".project__header [aria-label='Project settings']").click()
        editors = admin.locator(f"#editors-{public}")
        with answered(admin, f"/p/{public}/editors"):
            editors.locator("select[aria-label='Add an editor']").select_option(label=TEAM)
        expect(editors.locator(".editors__team", has_text=TEAM)).to_be_visible()
        self.shoot(admin, "11-team-as-editor")
        admin.keyboard.press("Escape")

        bo.goto(f"/p/{public}")
        expect(bo.locator(".project__readonly")).to_have_count(0)
        expect(bo.locator(".add-section")).to_be_visible()
        expect(row(bo, LOOSE).locator("button.tick")).to_be_visible()
        expect(bo.locator(".tick--still")).to_have_count(0)
        open_task(bo, LOOSE)
        expect(bo.locator("#pane .view-only")).to_have_count(0)
        open_task(bo, TASK)
        expect(bo.locator("#pane .locked")).to_have_count(0)
        self.shoot(bo, "11-marks-gone")

        # Each refused edit, again, through the controls now there.
        pane = bo.locator("#pane")
        with answered(bo, f"/t/{task}"):
            pane.locator(f"select#assignee-{task}").select_option(label=SECOND["name"])
        with answered(bo, f"/t/{task}"):
            pane.locator(f"select#team-{task}").select_option(label="No team")
        with answered(bo, f"/t/{task}/homes"):
            pane.locator("select[aria-label='Add to another project']").select_option(label="Inbox")
        open_task(bo, LOOSE)
        title = bo.locator(f"#detail-title-{loose}")
        title.fill(f"{LOOSE} for March")
        with answered(bo, f"/t/{loose}") as answer:
            title.press("Enter")
        check(answer.value.ok, f"the other task's title: {answer.value.status}")
        bo.goto(f"/p/{public}")
        section = bo.locator(".add-section input[name=name]")
        section.fill("Catering")
        with answered(bo, f"/p/{public}/sections"):
            section.press("Enter")
        expect(bo.locator(".section__name[value='Catering']")).to_have_count(1)
        add = bo.locator(f"#section-{self.section('Venue')} .add-task input[name=title]")
        add.fill("Order name badges")
        with answered(bo, f"/p/{public}/tasks"):
            add.press("Enter")
        expect(row(bo, "Order name badges")).to_be_visible()
        with answered(bo, f"/p/{public}/edit"):
            bo.locator(".project__header [aria-label='Project settings']").click()
        bo.locator("#project-name").fill(f"{PUBLIC} 2027")
        bo.locator("#dialog").get_by_role("button", name="Save").click()
        expect(bo.locator("#view h1")).to_have_text(f"{PUBLIC} 2027")
        self.shoot(bo, "11-edits-succeed")
        with self.api(token) as client:
            api = [
                client.patch(f"/projects/{public}", json={"name": PUBLIC}).status_code,
                client.post(f"/projects/{public}/sections", json={"name": "Extra"}).status_code,
                client.post(f"/projects/{public}/tasks", json={"title": "Via API"}).status_code,
                client.patch(f"/tasks/{task}", json={"team_id": self.ids["team"]}).status_code,
            ]
        check(api == [200, 201, 201, 200], f"the API, now allowed, answered {api}")
        final = peek(self.data, "SELECT assignee_id, team_id FROM task WHERE id = ?", task)[0]
        check(final == (self.ids["bo"], self.ids["team"]), f"the task's assignments: {final}")
        homes = {
            h
            for (h,) in peek(self.data, "SELECT project_id FROM task_home WHERE task_id = ?", task)
        }
        check(inbox in homes, "the task didn't join Bo's Inbox")
        return (
            f"7 refusals alike in page and API; title, field, completion and comments allowed; "
            f"history shows Bo, via API too; marks ({', '.join(marks)}) vanish once the "
            "team edits, and the refused edits succeed"
        )

    # Step 12 -------------------------------------------------------------------------------

    def step12(self) -> str:
        admin, bo = self.page("admin"), self.page("bo")
        folder = self.scratch / "samples"
        folder.mkdir(exist_ok=True)
        made = {
            "programme.pdf": samples.pdf(),
            "sessions.csv": samples.CSV,
            "notes.md": samples.MARKDOWN,
            "seating.png": samples.png(96, 56),
            "agenda.html": samples.HTML,
        }
        for name, content in made.items():
            (folder / name).write_bytes(content)

        # A public project Bo sees but doesn't edit, and a task in it.
        self.ids["travel"] = self.new_project(TRAVEL, "public", "sky", ["Trains"])
        add = admin.locator(
            f"#section-{self.section('Trains', 'travel')} .add-task input[name=title]"
        )
        add.fill(TRAINS)
        with answered(admin, f"/p/{self.ids['travel']}/tasks"):
            add.press("Enter")
        task = self.id_of("SELECT id FROM task WHERE title = ?", TRAINS)
        open_task(admin, TRAINS)
        pane = admin.locator("#pane")
        listed = pane.locator(f"#attachments-task-{task}")

        # On the task: a PDF, a CSV, a Markdown file and a PNG...
        for name in ("programme.pdf", "sessions.csv", "notes.md", "seating.png"):
            with answered(admin, f"/t/{task}/attachments") as answer:
                pane.locator(".att-upload__input").set_input_files(str(folder / name))
            check(answer.value.ok, f"uploading {name}: {answer.value.status}")
            expect(listed.locator(".att__name", has_text=name)).to_be_visible()
        # ...and a Google Sheets link and one to somewhere unknown.
        for url, name in ((SHEET, "Travel budget"), (ELSEWHERE, "")):
            pane.locator(".att-link > summary").click()
            form = pane.locator(".att-link__form")
            form.locator("input[name=url]").fill(url)
            form.locator("input[name=name]").fill(name)
            with answered(admin, f"/t/{task}/links"):
                form.get_by_role("button", name="Add").click()
        expect(listed.locator(".att")).to_have_count(6)

        # Each shows its origin and what it is (a provider's mark for a known link).
        def icons(name: str) -> tuple[str, str]:
            item = listed.locator(".att", has=admin.locator(".att__name", has_text=name))
            origin = item.locator(".att-icon--origin").get_attribute("aria-label")
            what = item.locator(".att__icons > svg").nth(1).get_attribute("aria-label")
            return origin, what

        stored, remote = "Stored in Cairn", "A link, kept elsewhere"
        expected = {
            "programme.pdf": (stored, "PDF"),
            "sessions.csv": (stored, "Table"),
            "notes.md": (stored, "Markdown"),
            "seating.png": (stored, "Image"),
            "Travel budget": (remote, "Google Sheets"),
            "intranet.example.org": (remote, "Web page"),
        }
        seen = {name: icons(name) for name in expected}
        check(seen == expected, f"the icons: {seen}")
        sheet = listed.locator(".att", has_text="Travel budget")
        check(sheet.locator("[data-mark=googlesheets]").count() == 1, "no Google Sheets mark")
        link = sheet.locator("a.att__name")
        check(
            (link.get_attribute("href"), link.get_attribute("target")) == (SHEET, "_blank"),
            "the link doesn't open where it lives",
        )
        listed.scroll_into_view_if_needed()
        self.shoot(admin, "12-attachments-pane")
        if self.shots:
            sheet.screenshot(path=str(self.shots / "12-link-provider-mark.png"))

        # Each viewer opens.
        dialog = admin.locator("#dialog")

        def viewer_opens(page: Page):
            return page.expect_response(lambda r: re.search(r"/a/\d+$", urlsplit(r.url).path))

        def view(name: str, kind: str):
            with viewer_opens(admin):
                listed.locator(".att__name", has_text=name).click()
            settle(admin)
            shown = dialog.locator(f".viewer[data-viewer={kind}]")
            expect(shown).to_be_visible()
            return shown

        with admin.expect_response(lambda r: re.search(r"/a/\d+/file$", r.url)) as pdf:
            shown = view("programme.pdf", "pdf")
        check(pdf.value.headers["content-type"] == "application/pdf", "the PDF's type")
        check(pdf.value.headers["content-disposition"].startswith("inline"), "PDF not inline")
        check(pdf.value.headers.get("x-content-type-options") == "nosniff", "no nosniff")
        expect(shown.locator("iframe.viewer__pdf")).to_be_visible()
        self.shoot(admin, "12-viewer-pdf")
        admin.keyboard.press("Escape")
        expect(dialog).to_be_hidden()

        shown = view("sessions.csv", "csv")
        expect(shown.locator("table.csv tbody tr")).to_have_count(5)
        expect(shown.locator("table.csv thead th").nth(2)).to_have_text("Speaker")
        expect(shown.locator(".viewer__note")).to_contain_text("5 rows")
        self.shoot(admin, "12-viewer-csv")
        admin.keyboard.press("Escape")

        shown = view("notes.md", "markdown")
        expect(shown.locator(".viewer__rendered h1")).to_have_text("Programme notes")
        expect(shown.locator(".viewer__rendered")).to_contain_text("<b>raw html stays text</b>")
        self.shoot(admin, "12-viewer-markdown")
        shown.locator(".viewer__tabs label", has_text="Source").click()
        expect(shown.locator(".viewer__source .hl")).to_be_visible()
        expect(shown.locator(".viewer__rendered")).to_be_hidden()
        self.shoot(admin, "12-viewer-markdown-source")
        admin.keyboard.press("Escape")

        shown = view("seating.png", "image")
        image = shown.locator("img.viewer__image")
        expect(image).to_be_visible()
        check(image.evaluate("img => img.complete && img.naturalWidth") == 96, "the image")
        admin.keyboard.press("Escape")

        # An HTML upload downloads rather than renders.
        with answered(admin, f"/t/{task}/attachments"):
            pane.locator(".att-upload__input").set_input_files(str(folder / "agenda.html"))
        html_id = self.id_of("SELECT id FROM attachment WHERE name = 'agenda.html'")
        raw = admin.request.get(f"/a/{html_id}/file")
        check(raw.headers["content-disposition"].startswith("attachment"), "HTML served inline")
        check(raw.headers["content-type"] == "application/octet-stream", "HTML's served type")
        item = listed.locator(".att", has_text="agenda.html")
        with admin.expect_download() as saved:
            item.locator("a[download]").click()
        check(saved.value.suggested_filename == "agenda.html", "the HTML's download name")
        shown = view("agenda.html", "text")
        expect(shown.locator(".viewer__code")).to_contain_text("<script>alert('never runs')")
        check(shown.locator("iframe").count() == 0, "the HTML was framed")
        admin.keyboard.press("Escape")

        # A non-editor views and downloads, and can't add or trash.
        bo.goto(f"/t/{task}")
        bo_list = bo.locator(f"#attachments-task-{task}")
        expect(bo_list.locator(".att")).to_have_count(7)
        expect(bo_list.locator(".att-upload, .att-link, .att__trash")).to_have_count(0)
        with bo.expect_download() as saved:
            bo_list.locator(".att", has_text="sessions.csv").locator("a[download]").click()
        check(Path(saved.value.path()).read_bytes() == samples.CSV, "Bo's download")
        with viewer_opens(bo):
            bo_list.locator(".att__name", has_text="sessions.csv").click()
        expect(bo.locator("#dialog .viewer[data-viewer=csv]")).to_be_visible()
        expect(bo.locator("#dialog input.viewer__name")).to_have_count(0)
        bo.keyboard.press("Escape")
        csv_id = self.id_of("SELECT id FROM attachment WHERE name = 'sessions.csv'")
        with step10.expect_refusal(403):
            trashed = toast_after(bo, "POST", f"/a/{csv_id}/trash")
        with self.api(self.token()) as client:
            api = [
                client.post(
                    f"/tasks/{task}/attachments", files={"file": ("x.txt", b"x", "text/plain")}
                ).status_code,
                client.post(f"/tasks/{task}/links", json={"url": ELSEWHERE}).status_code,
                client.delete(f"/attachments/{csv_id}").status_code,
                client.get(f"/attachments/{csv_id}/file").status_code,
            ]
        check(trashed[0] == 403 and "attachments" in trashed[1], f"Bo's trash: {trashed}")
        check(api == [403, 403, 403, 200], f"Bo through the API: {api}")
        self.shoot(bo, "12-view-only")

        # A backup's copy names every blob, and the blobs are present and whole.
        admin.goto("/admin/system")
        with answered(admin, "/admin/system/backup"):
            admin.get_by_role("button", name="Back up now").click()
        newest = admin.locator("#backups .backups__last code").inner_text().strip()
        conn = sqlite3.connect(f"file:{self.data / 'backups' / newest}?mode=ro", uri=True)
        try:
            named = [sha for (sha,) in conn.execute("SELECT sha256 FROM blob")]
        finally:
            conn.close()
        check(len(named) == 5, f"the backup names {len(named)} blobs")
        for sha in named:
            blob = self.data / "files" / sha[:2] / sha
            check(blob.is_file(), f"blob {sha[:12]} is missing")
            check(hashlib.sha256(blob.read_bytes()).hexdigest() == sha, f"blob {sha[:12]}")
        last = peek(self.data, "SELECT ok, error FROM backup_run ORDER BY id DESC LIMIT 1")[0]
        check(last == (1, ""), f"the backup run: {last}")

        # Drag the pane wider, reload, and it keeps its width.
        admin.goto(f"/t/{task}")
        expect(admin.locator("#pane .detail")).to_be_visible()
        still(admin)
        before = admin.locator("#pane").bounding_box()["width"]
        handle = admin.locator(".pane-handle")
        box = handle.bounding_box()
        x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
        admin.mouse.move(x, y)
        admin.mouse.down()
        for step in range(1, 11):
            admin.mouse.move(x - 22 * step, y)
        self.shoot(admin, "12-resize-mid-drag")
        admin.mouse.up()
        wider = admin.locator("#pane").bounding_box()["width"]
        check(abs(wider - (before + 220)) <= 2, f"dragged from {before} to {wider}")
        admin.reload()
        expect(admin.locator("#pane .detail")).to_be_visible()
        still(admin)
        kept = admin.locator("#pane").bounding_box()["width"]
        check(abs(kept - wider) <= 1, f"after a reload the pane is {kept}, not {wider}")
        handle.focus()
        admin.keyboard.press("ArrowRight")
        check(
            abs(admin.locator("#pane").bounding_box()["width"] - (kept - 16)) <= 1,
            "the arrow key didn't move the handle",
        )
        check(handle.get_attribute("role") == "separator", "the handle isn't a separator")
        admin.keyboard.press("ArrowLeft")

        # And on a phone the pane is a sheet, its list of attachments the same.
        context = step10.phone(self.browser, self.base)
        phone = context.new_page()
        sign_in(phone, ADMIN["username"], ADMIN_PW)
        phone.goto(f"/t/{task}")
        phone_list = phone.locator(f"#attachments-task-{task}")
        phone_list.scroll_into_view_if_needed()
        expect(phone_list.locator(".att")).to_have_count(7)
        check(phone.locator(".pane-handle").is_hidden(), "the handle shows on a phone")
        still(phone)
        if self.shots:
            phone.screenshot(path=str(self.shots / "12-attachments-phone.png"))
        context.close()
        return (
            "a PDF, CSV, Markdown file and PNG uploaded, a Google Sheets and an unknown link "
            "added, each with its two icons; the PDF, CSV, Markdown and image viewers open; "
            "HTML downloads (attachment, octet-stream); Bo views and downloads but is refused "
            "add and trash in page and API; the backup names 5 blobs, all present and whole; "
            f"the pane dragged {before:.0f} → {wider:.0f} px and kept it after a reload"
        )

    # Step 13 -------------------------------------------------------------------------------

    def mcp(self, credential: str, work: Callable) -> object:
        """`work(session)` in FastMCP's own client, connected to this server's /mcp over HTTP.
        Playwright's sync API keeps an event loop on this thread, so the client runs on its own."""

        async def run() -> object:
            headers = {"Authorization": f"Bearer {credential}"}
            transport = StreamableHttpTransport(f"{self.base}/mcp", headers=headers)
            async with Client(transport, timeout=10) as session:
                return await work(session)

        with ThreadPoolExecutor(max_workers=1) as pool:
            return pool.submit(asyncio.run, run()).result()

    def step13(self) -> str:
        admin = self.page("admin")
        admin.goto("/settings")
        admin.fill("#key-label", "Smoke MCP")
        admin.get_by_role("button", name="Make a key").click()
        expect(admin.locator("#new-key-secret")).to_be_visible()
        key_id = admin.locator("#new-key-id").inner_text()
        secret = admin.locator("#new-key-secret").inner_text()
        self.shoot(admin, "13-mcp-key")
        me = self.id_of("SELECT id FROM user WHERE username = ?", ADMIN["username"])
        public, travel = self.ids["public"], self.ids["travel"]
        trains = self.id_of("SELECT id FROM task WHERE title = ?", TRAINS)
        room, stage = self.ids["field:Room"], self.ids["field:Stage"]

        with httpx.Client(base_url=self.base, timeout=10) as client:
            wrong = client.post(
                "/mcp", json={}, headers={"Authorization": f"Bearer {key_id}.not-it"}
            )
        check(wrong.status_code == 401, f"a wrong secret answered {wrong.status_code}")

        async def work(session) -> dict:
            async def call(name: str, /, **arguments) -> object:
                return (await session.call_tool(name, arguments)).data

            seen = {"tools": {t.name for t in await session.list_tools()}}
            seen["before"] = await call("my_tasks")
            seen["made"] = await call(
                "create_task",
                project_id=public,
                title=BADGES,
                assignee_id=me,
                due_date="2026-12-18",
            )
            seen["mine"] = await call("my_tasks")
            seen["found"] = await call("search", query=BADGES.split()[0])
            seen["done"] = await call("complete_task", task_id=seen["made"]["id"])
            seen["after"] = await call("my_tasks")
            missing = await session.call_tool("get_task", {"task_id": 999999}, raise_on_error=False)
            seen["missing"] = (missing.is_error, missing.content[0].text)

            # Custom fields on Speaker travel, which shows none yet: make a select there, be
            # refused a name step 4 put in the library, add Room from it (twice: no change),
            # then set the trains' values by name and label, by id, and back by label.
            booking = await call(
                "create_field",
                project_id=travel,
                name="Booking",
                type="single_select",
                options=["Pending", {"label": "Booked", "colour": "mint"}],
            )
            seen["booking"] = booking
            taken = await session.call_tool(
                "create_field",
                {"project_id": travel, "name": "  stage ", "type": "text"},
                raise_on_error=False,
            )
            seen["taken"] = (taken.is_error, taken.content[0].text)
            seen["added"] = [
                await call("add_field_to_project", project_id=travel, field_id=room)
                for _ in range(2)
            ]
            pending, booked = (o["id"] for o in booking["options"])
            seen["set"] = await call(
                "update_task", task_id=trains, fields={"Booking": "Booked", "Room": "Platform 4"}
            )
            seen["by_id"] = await call(
                "update_task", task_id=trains, fields={str(booking["id"]): pending}
            )
            seen["back"] = await call("update_task", task_id=trains, fields={"Booking": "booked"})
            seen["booked"] = booked
            seen["library"] = await call("list_fields")
            seen["columns"] = await call("list_fields", project_id=travel)
            return seen

        async def as_bo(session) -> tuple[bool, str]:
            refused = await session.call_tool(
                "create_field",
                {"project_id": travel, "name": "Seat", "type": "text"},
                raise_on_error=False,
            )
            return refused.is_error, refused.content[0].text

        seen = self.mcp(f"{key_id}.{secret}", work)
        check(len(seen["tools"]) == 18, f"the tools: {sorted(seen['tools'])}")
        made = seen["made"]
        check(made["title"] == BADGES and made["due_date"] == "2026-12-18", f"made: {made}")
        check(made["assignee"] == {"id": me, "name": ADMIN["name"]}, f"its assignee: {made}")
        check(
            BADGES not in [t["title"] for t in seen["before"]]
            and BADGES in [t["title"] for t in seen["mine"]],
            "the new task isn't in My Tasks",
        )
        found = [t["id"] for t in seen["found"]["tasks"]["results"]]
        check(made["id"] in found, f"search didn't find the new task: {seen['found']}")
        check(seen["done"]["completed"] is True, "complete_task didn't complete it")
        check(BADGES not in [t["title"] for t in seen["after"]], "a done task stays in My Tasks")
        check(seen["missing"] == (True, "not found"), f"a missing task: {seen['missing']}")
        used = peek(self.data, "SELECT last_used_at FROM api_key WHERE key_id = ?", key_id)
        check(used and used[0][0], "the key's last use wasn't stamped")

        # The task's history, in the browser: made and completed by Mara, through the API.
        admin.goto(f"/t/{made['id']}")
        history = admin.locator(f"#history-{made['id']}")
        expect(history).to_be_visible()
        lines = [
            " ".join(t.split())
            for t in history.locator(".history__line .history__body").all_inner_texts()
        ]
        first = ADMIN["name"].split()[0]
        for said in ("created this task", "completed it"):
            check(
                any(
                    line.startswith(first) and said in line and "via API" in line for line in lines
                ),
                f"no '{said}' line via the API in: {lines}",
            )
        check(all("via API" in line for line in lines), f"a line not via the API: {lines}")
        history.scroll_into_view_if_needed()
        self.shoot(admin, "13-mcp-history")

        # Custom fields, through the tools.
        booking = seen["booking"]
        check(
            [(o["label"], o["colour"]) for o in booking["options"]]
            == [("Pending", "sky"), ("Booked", "mint")],
            f"Booking's options: {booking['options']}",
        )
        check(
            seen["taken"][0] and f"(id {stage})" in seen["taken"][1],
            f"a name in the library: {seen['taken']}",
        )
        for added in seen["added"]:
            check(
                [f["name"] for f in added] == ["Booking", "Room"],
                f"after adding Room: {[f['name'] for f in added]}",
            )
        check(
            seen["set"]["fields"]["Booking"] == {"id": seen["booked"], "label": "Booked"}
            and seen["set"]["fields"]["Room"] == "Platform 4",
            f"values by name and label: {seen['set']['fields']}",
        )
        check(seen["by_id"]["fields"]["Booking"]["label"] == "Pending", "Booking by its ids")
        check(seen["back"]["fields"]["Booking"]["label"] == "Booked", "Booking back by label")
        names = {f["name"] for f in seen["library"]}
        check({"Booking", "Stage"} <= names, f"the library: {sorted(names)}")
        check(
            [f["name"] for f in seen["columns"]] == ["Booking", "Room"]
            and seen["columns"][0]["options"] == booking["options"],
            f"Speaker travel's fields: {seen['columns']}",
        )
        key_id, secret = self.key  # Bo's: he sees Speaker travel but doesn't edit it
        refused = self.mcp(f"{key_id}.{secret}", as_bo)
        check(
            refused == (True, "Only this project's editors can change its columns."),
            f"Bo making a field: {refused}",
        )

        # In the browser: the two columns, and the mint pill the tools chose.
        admin.goto(f"/p/{travel}")
        # The text as written, not as the header's small capitals render it.
        heads = [
            " ".join(t.split())
            for t in admin.locator(".list__head .list__col-name").all_text_contents()
        ]
        check(heads == ["Booking", "Room"], f"the columns: {heads}")
        cell = admin.locator(f"#fv-row-{trains}-{booking['id']}")
        expect(cell.locator("span.pill.c-mint", has_text="Booked")).to_be_visible()
        self.shoot(admin, "13-mcp-fields")
        values = peek(
            self.data,
            "SELECT via_api FROM activity WHERE target_kind = 'task' AND target_id = ?"
            " AND field LIKE 'field:%'",
            trains,
        )
        check(len(values) == 4 and all(v for (v,) in values), f"value rows via API: {values}")
        library = peek(
            self.data, "SELECT via_api FROM field_activity WHERE field_id = ?", booking["id"]
        )
        check(len(library) == 3 and all(v for (v,) in library), f"Booking's log: {library}")
        return (
            f"key minted in settings; FastMCP's client over HTTP lists {len(seen['tools'])} "
            f"tools and My Tasks ({len(seen['before'])}), creates '{BADGES}' (in My Tasks), "
            f"finds it by searching '{BADGES.split()[0]}', "
            "completes it (gone from My Tasks); a wrong secret is a 401, a missing task "
            f"'not found'; its history shows {len(lines)} lines by {first}, all via API; "
            "on Speaker travel it makes Booking (sky, mint), is refused a second Stage, adds "
            "Room twice (once shown), sets the trains' values by name, label and id, lists "
            "both, and Bo is refused; the list shows both columns and the mint Booked pill, "
            "every value and library row via API"
        )


def step_range(text: str) -> range:
    """`FIRST-LAST`, both counted: a run of steps that takes the chain whole or leaves it."""
    first, _, last = text.partition("-")
    if not (first.isdigit() and last.isdigit() and 1 <= int(first) <= int(last)):
        raise argparse.ArgumentTypeError(f"{text!r} isn't FIRST-LAST")
    chosen = range(int(first), int(last) + 1)
    if CHAIN & set(chosen) not in (set(), set(CHAIN)):
        raise argparse.ArgumentTypeError(
            f"{text!r} splits steps 1-9 and 11-13, which build on each other"
        )
    return chosen


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--shots", type=Path, default=None, help="save screenshots here")
    parser.add_argument("--headed", action="store_true", help="show the browser")
    parser.add_argument(
        "--engine",
        choices=engine.ENGINES,
        default=None,
        help="the browser engine (default: $CAIRN_SMOKE_ENGINE, else chromium)",
    )
    parser.add_argument(
        "--steps",
        type=step_range,
        default=None,
        metavar="FIRST-LAST",
        help="run only these steps: all of 1-9 and 11-13, or none of them",
    )
    parser.add_argument(
        "--keep-going",
        action="store_true",
        help="after a failure, run every step that doesn't build on it",
    )
    parser.add_argument(
        "--late-transitions",
        type=int,
        default=0,
        metavar="MS",
        help="hold every view transition MS after its swap before it starts (default: 0)",
    )
    args = parser.parse_args()
    if args.engine:
        engine.use(args.engine)
    waits.late(args.late_transitions)
    if args.shots:
        args.shots.mkdir(parents=True, exist_ok=True)
    os.environ.update(
        {
            "CAIRN_MODE": "development",
            "CAIRN_BASE_URL": f"http://127.0.0.1:{MAIN}",
            "CAIRN_BACKUP_INTERVAL": "0",
        }
    )
    failed = False
    broke: set[int] = set()  # the steps a failure leaves without what they build on
    with tempfile.TemporaryDirectory(prefix="cairn-smoke-") as scratch_dir:
        scratch = Path(scratch_dir)
        data = scratch / "data"
        data.mkdir()
        with sync_playwright() as playwright:
            browser = engine.launch(playwright, args.headed)
            print(f"engine: {engine.name()} {browser.version}", flush=True)
            step10.watch(browser)
            smoke = Smoke(browser, scratch, args.shots)
            admin_door: tuple[str, str] | None = None

            def init_and_invite() -> None:
                nonlocal admin_door
                cairn(data, "init")
                admin_door = door_from(
                    cairn(data, "invite", "--email", ADMIN["email"], "--admin", "--note", "smoke")
                )

            steps: list[tuple[int, Callable[[], str]]] = [
                (1, lambda: smoke.step1(admin_door)),
                (2, smoke.step2),
                (3, smoke.step3),
                (4, smoke.step4),
                (5, smoke.step5),
                (6, smoke.step6),
                (7, smoke.step7),
                (8, smoke.step8),
                (9, smoke.step9),
                (10, smoke.step10),
                (11, smoke.step11),
                (12, smoke.step12),
                (13, smoke.step13),
                (14, smoke.step14),
                (15, smoke.step15),
                (16, smoke.step16),
                (17, smoke.step17),
                (18, smoke.step18),
                (19, smoke.step19),
                (20, smoke.step20),
                (21, smoke.step21),
                (22, smoke.step22),
                (23, smoke.step23),
                (24, smoke.step24),
                (25, smoke.step25),
                (26, smoke.step26),
            ]
            if args.steps is not None:
                if args.steps[-1] > len(steps):
                    parser.error(f"--steps: the smoke has {len(steps)} steps")
                steps = [(number, run) for number, run in steps if number in args.steps]
            try:
                init_and_invite()
                with step10.serve(data, MAIN):
                    for number, run in steps:
                        if failed and not (args.keep_going and number not in broke):
                            print(f"SKIP {number:>2}  (an earlier step failed)")
                            continue
                        began = time.monotonic()
                        engine.notes()
                        try:
                            reason = run()
                            if logged := step10.taken():
                                raise StepFailed(f"the console logged {logged}")
                        except Exception as error:
                            failed = True
                            if number in CHAIN:
                                broke.update(CHAIN)
                            print(failed_line(number, error))
                            for name, page in list(smoke.pages.items()):
                                if not page.is_closed():
                                    smoke.shoot(page, f"{number:02d}-FAILED-{name}")
                        else:
                            took = time.monotonic() - began
                            noted = "".join(f"; {line}" for line in engine.notes())
                            print(f"PASS {number:>2}  {reason}{noted} ({took:.1f}s)")
                        sys.stdout.flush()
            except StepFailed as error:
                failed = True
                print(f"FAIL  1  {error}")
            finally:
                browser.close()
    if not failed and (differed := engine.unexpected({number for number, _ in steps})):
        failed = True
        print(f"FAIL     {engine.name()} made checks differently than listed: {differed}")
    print("smoke: FAILED" if failed else f"smoke: all {len(steps)} steps passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
