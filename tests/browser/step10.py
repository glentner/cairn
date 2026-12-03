"""§5 step 10, the phone smoke (B18), in a real headless browser.

    uv run python -m tests.browser.step10                 # the smoke; prints each step
    uv run python -m tests.browser.step10 --shots DIR     # and screenshots into DIR

It seeds a fresh data directory with made-up people and projects, serves Cairn on
127.0.0.1 (port 8787 unless --port), and drives Chromium at §5's phone viewport (393 by
852, touch on, an iPhone user agent): sign in; the manifest and its icons; the service
worker registers, takes control and serves the offline page; open the drawer and close it
on the scrim; switch projects; open a task as a sheet, edit a field, complete it, close it
with the back control, and with the back gesture; complete a task from its row; quick-add
one. Every screen it visits must not scroll sideways. As someone who isn't a project editor
it checks the view-only marks (B19) at that width. With --shots it also photographs the
list in dark, and at 1440 and 900 px wide for comparison.

The pieces (`seed`, `serve`, `phone`, `step10`) are importable, for the full smoke to reuse.
"""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.request
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace

from playwright.sync_api import Browser, BrowserContext, Page, expect, sync_playwright

from cairn.auth import passwords
from cairn.db import Database, fields, projects, sections, tasks, teams, users
from cairn.db.migrate import migrate
from tests.browser import engine

PASSWORD = "a long enough passphrase"
IPHONE = (
    "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 "
    "(KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1"
)
PHONE = {"width": 393, "height": 852}  # §5 step 10


# Fixtures --------------------------------------------------------------------------------


def seed(data: Path) -> SimpleNamespace:
    """Made-up people and a made-up committee: Ada (an admin) owns two public projects; Bo is
    on the Program committee, which owns one task; one project has a select, a number and a
    team column with values."""
    data.mkdir(parents=True, exist_ok=True)
    hashed = passwords.hash_password(PASSWORD)
    with Database(data / "cairn.db") as db:
        migrate(db, data / "backups")
        with db.write() as conn:
            ada = users.create(
                conn,
                username="ada",
                display_name="Ada Example",
                email="ada@example.org",
                password_hash=hashed,
                is_admin=True,
            )
            bo = users.create(
                conn,
                username="bo",
                display_name="Bo Example",
                email="bo@example.org",
                password_hash=hashed,
            )
            committee = teams.create(conn, name="Program committee", colour="lilac")
            teams.add_member(conn, committee, bo)
            workshop = projects.create(
                conn,
                name="Spring Workshop",
                owner_id=ada,
                visibility="public",
                colour="peach",
                icon="🌷",
            )
            reading = projects.create(
                conn, name="Reading Group", owner_id=ada, visibility="public", colour="mint"
            )
            program = sections.create(conn, workshop, "Program")
            venue = sections.create(conn, workshop, "Venue")

            def task(title: str, project: int, section: int | None = None, **changes) -> int:
                made = tasks.create(
                    conn, title=title, created_by=ada, project_id=project, section_id=section
                )
                if changes:
                    tasks.update(conn, made, changes)
                return made

            call = task(
                "Draft the call for papers",
                workshop,
                program,
                assignee_id=ada,
                due_date="2026-12-04",
            )
            keynote = task("Invite the keynote speaker", workshop, program, team_id=committee)
            task("Build the session schedule", workshop, program, due_date="2026-12-11")
            hall = task("Book the lecture hall", workshop, venue, assignee_id=ada)
            task("Order coffee and pastries", workshop, venue)
            task("Pick the first book", reading, None)
            task("Find a room for March", reading, None)

            stage = fields.create(conn, name="Stage", type="single_select", created_by=ada)
            draft = fields.add_option(conn, stage, "Draft", "sky")
            fields.add_option(conn, stage, "Review", "butter")
            budget = fields.create(
                conn, name="Budget", type="number", created_by=ada, settings={"unit": "$"}
            )
            reviewed = fields.create(conn, name="Reviewed by", type="team", created_by=ada)
            fields.add_column(conn, workshop, stage)
            fields.add_column(conn, workshop, budget)
            fields.add_column(conn, workshop, reviewed)
            fields.set_value(conn, call, fields.get(conn, stage), str(draft))
            fields.set_value(conn, hall, fields.get(conn, budget), "1200")
            fields.set_value(conn, hall, fields.get(conn, reviewed), str(committee))
    return SimpleNamespace(
        ada=ada,
        bo=bo,
        committee=committee,
        workshop=workshop,
        reading=reading,
        call=call,
        keynote=keynote,
        hall=hall,
        budget=budget,
        reviewed=reviewed,
    )


@contextmanager
def serve(data: Path, port: int = 8787, grace: float = 10) -> Iterator[str]:
    """`cairn serve` on 127.0.0.1 in development mode, until the block ends.

    A server still running `grace` seconds after it is asked to stop is killed, and that is said
    on stderr with the end of its log. It never raises: the block's own result, a pass or its
    error, is the step's result, and a slow stop isn't a failed step."""
    env = {**os.environ, "CAIRN_MODE": "development", "CAIRN_DATA": str(data)}
    log = (data / "serve.log").open("w")
    command = [sys.executable, "-m", "cairn", "serve", "--host", "127.0.0.1", "--port", str(port)]
    server = subprocess.Popen(command, env=env, stdout=log, stderr=subprocess.STDOUT)
    base = f"http://127.0.0.1:{port}"
    try:
        for _ in range(100):
            try:
                with urllib.request.urlopen(f"{base}/healthz", timeout=1) as answer:
                    if answer.status == 200:
                        break
            except OSError:
                time.sleep(0.1)
        else:
            raise RuntimeError(f"cairn didn't start; see {data / 'serve.log'}")
        yield base
    finally:
        server.terminate()
        try:
            server.wait(timeout=grace)
        except subprocess.TimeoutExpired:
            server.kill()
            server.wait()
            said = data / "serve.log"
            tail = said.read_text(errors="replace").splitlines()[-20:]
            sys.stdout.flush()  # so the note lands after the step's own lines in a CI log
            print(
                f"cairn serve on port {port} didn't stop within {grace:g} s; killed it. "
                f"The end of {said}:",
                *(f"    {line}" for line in tail),
                sep="\n",
                file=sys.stderr,
                flush=True,
            )
        log.close()


def phone(browser: Browser, base: str, **options) -> BrowserContext:
    """An iPhone-sized, touch-first browser."""
    return browser.new_context(
        base_url=base,
        viewport=PHONE,
        device_scale_factor=2,
        is_mobile=True,
        has_touch=True,
        user_agent=IPHONE,
        **options,
    )


# The watcher -----------------------------------------------------------------------------

# Every console error and uncaught error since the last `taken()`, from every context the
# watched browser opened, but those an `expect_refusal` names.
SEEN: list[str] = []
REFUSALS: list[re.Pattern[str]] = []

# A page whose `<main>` lost `#view` after a swap says so where the watcher hears it.
VIEW_KEPT = """document.addEventListener("htmx:afterSettle", () => {
  const main = document.getElementById("main");
  if (main && !main.querySelector(":scope > #view")) console.error("#main lost #view");
});"""


def watch(browser: Browser) -> None:
    """Watch every context `browser.new_context` makes from now on (each step's second people
    too): htmx's swap and target errors, a failed answer, an exception in the morph, any
    uncaught error, and a `#main` left without `#view`. Called once per browser."""
    if getattr(browser, "watched", False):
        return
    make = browser.new_context

    def new_context(*args, **kwargs) -> BrowserContext:
        context = make(*args, **kwargs)
        context.add_init_script(VIEW_KEPT)
        context.on(
            "console",
            lambda m: m.type == "error" and heard(m.text, m.page, m.location.get("url", "")),
        )
        context.on("weberror", lambda e: heard(f"uncaught: {e.error}", e.page))
        return context

    browser.new_context = new_context
    browser.watched = True


def heard(text: str, page: Page | None, source: str = "") -> None:
    """A console error, matched against the refusals as `<text> @ <the URL it names>`, unless
    the engine logs it on its own (`engine.logged`)."""
    if engine.logged(text):
        return
    said = f"{text} @ {source}" if source else text
    if not any(pattern.search(said) for pattern in REFUSALS):
        at = page.url if page else "?"
        SEEN.append(f"{text} (at {at}{f', for {source}' if source and source != at else ''})")


@contextmanager
def expect_refusal(*codes: int, offline: bool = False) -> Iterator[None]:
    """Around an action refused on purpose: the errors it logs aren't failures. Each status
    names htmx's `Response Status Error Code <code>` and the browser's own line for it;
    `offline`, a request the network never carried (htmx's `sendError` and the `afterRequest`
    it logs beside it, `net::ERR_…`)."""
    named = [re.compile(rf"(Error Code|status of) {code}\b") for code in codes]
    if offline:
        named.append(re.compile(r"sendError|^htmx:afterRequest\b|net::ERR_"))
    REFUSALS.extend(named)
    try:
        yield
    finally:
        for pattern in named:
            REFUSALS.remove(pattern)


@contextmanager
def expect_logged(pattern: str | None) -> Iterator[None]:
    """Around an action that logs one known console error: `pattern`, matched against
    `<text> @ <the URL it names>`, isn't a failure (none, when `pattern` is None)."""
    named = [re.compile(pattern)] if pattern else []
    REFUSALS.extend(named)
    try:
        yield
    finally:
        for each in named:
            REFUSALS.remove(each)


def taken() -> list[str]:
    """What the watcher heard since the last call, and an empty list from then on."""
    heard_now = SEEN.copy()
    SEEN.clear()
    return heard_now


# Checks ----------------------------------------------------------------------------------


def no_sideways(page: Page, where: str) -> None:
    """The page never scrolls sideways (B18), at this width, on this screen."""
    wide, view = page.evaluate("[document.documentElement.scrollWidth, innerWidth]")
    assert wide <= view, f"{where}: the page is {wide}px wide in a {view}px viewport"


# Each row's line under its title (B18): its due date's offset from the line's start, when it
# has one, and the line's items that are drawn with no width (an empty cell still in the line).
_LINE = """() => [...document.querySelectorAll('.task-row')].map((row) => {
  const line = row.querySelector('.task-row__meta'), start = line.getBoundingClientRect().left;
  const due = row.querySelector('.task-row__due');
  const drawn = (e) => getComputedStyle(e).display !== 'none';
  return {
    title: (row.querySelector('.task-row__title').value
      ?? row.querySelector('.task-row__title').textContent).trim(),
    due: due.textContent.trim() ? Math.round(due.getBoundingClientRect().left - start) : null,
    empty: [...line.children].filter((e) => drawn(e) && e.getBoundingClientRect().width === 0)
      .map((e) => e.className),
  };
})"""


def lines_lead_with_the_date(page: Page, where: str) -> int:
    """On a phone, every dated row's line under its title starts with its due date, and no
    line holds an empty item: how many dated rows were measured (never none)."""
    rows = page.evaluate(_LINE)
    dated = [r for r in rows if r["due"] is not None]
    assert dated, f"{where}: no dated rows to measure"
    assert all(r["due"] == 0 for r in dated), (where, dated)
    assert not any(r["empty"] for r in rows), (where, [r for r in rows if r["empty"]])
    return len(dated)


def sign_in(page: Page, login: str) -> None:
    page.goto("/login")
    no_sideways(page, "sign in")
    if page.viewport_size["width"] < 720:
        size = page.eval_on_selector("#login", "el => parseFloat(getComputedStyle(el).fontSize)")
        assert size >= 16, f"sign-in fields are {size}px, so iOS would zoom on focus"
    page.fill("#login", login)
    page.fill("#password", PASSWORD)
    page.click("button[type=submit]")
    page.wait_for_url("**/")
    expect(page.locator("#topbar-title")).to_have_text("My Tasks")


def shoot(page: Page, shots: Path | None, name: str) -> None:
    if shots is not None:
        page.screenshot(path=str(shots / f"{name}.png"))


def task_row(page: Page, title: str):
    """A list row by its title: an input's value for an editor, plain text for a viewer."""
    return page.locator(
        f'.task-row:has(input.task-row__title[value="{title}"]),'
        f' .task-row:has(.task-row__title--text:text-is("{title}"))'
    ).first


def tap_row(page: Page, title: str) -> None:
    """Open a task by tapping its row (on a phone, a tap on the title opens the sheet)."""
    row = task_row(page, title)
    with page.expect_response(lambda r: "/t/" in r.url and r.request.method == "GET"):
        row.locator(".task-row__name").tap()
    expect(page.locator("#pane .detail")).to_be_visible()
    page.evaluate(
        "Promise.all(document.getElementById('pane').getAnimations().map((a) => a.finished))"
    )


# Step 10 ---------------------------------------------------------------------------------


def step10(browser: Browser, base: str, world: SimpleNamespace, shots: Path | None = None):
    """Each step prints as it passes; any failure raises."""

    def ok(what: str) -> None:
        print(f"  ok  {what}")

    context = phone(browser, base)
    page = context.new_page()
    errors: list[str] = []
    page.on("pageerror", lambda error: errors.append(str(error)))

    sign_in(page, "ada")
    no_sideways(page, "My Tasks")
    dated = lines_lead_with_the_date(page, "My Tasks")
    shoot(page, shots, "phone-my-tasks-light")
    ok(
        f"signed in at {PHONE['width']}x{PHONE['height']} with touch; My Tasks fits; its"
        f" {dated} dated rows lead with the date"
    )

    # The manifest parses, names Cairn, and its icons load.
    manifest = page.evaluate(
        """async () => {
          const link = document.querySelector('link[rel=manifest]');
          const answer = await fetch(link.href);
          const body = await answer.json();
          const icons = await Promise.all(body.icons.map(async (icon) => {
            const got = await fetch(icon.src);
            return [icon.src, got.status, got.headers.get('content-type')];
          }));
          return {type: answer.headers.get('content-type'), body, icons};
        }"""
    )
    assert manifest["type"].startswith("application/manifest+json"), manifest["type"]
    body = manifest["body"]
    assert body["short_name"] == "Cairn" and body["display"] == "standalone", body
    assert body["start_url"] == "/" and body["scope"] == "/", body
    assert any(i.get("purpose") == "maskable" for i in body["icons"]), body["icons"]
    for src, status, kind in manifest["icons"]:
        assert status == 200 and kind == "image/png", (src, status, kind)
    ok(f"manifest parses; its {len(manifest['icons'])} icons load")

    # The home-screen icon Safari takes is the page's apple-touch-icon: a 180 px PNG.
    icon = page.evaluate(
        """async () => {
          const link = document.querySelector('link[rel=apple-touch-icon]');
          const got = await fetch(link.href);
          const drawn = await createImageBitmap(await got.blob());
          return [got.status, got.headers.get('content-type'), drawn.width, drawn.height];
        }"""
    )
    assert icon == [200, "image/png", 180, 180], icon
    ok("the home-screen icon (apple-touch-icon) loads, a 180 by 180 PNG")

    # The service worker registers and takes control.
    state = page.evaluate(
        """Promise.race([
          navigator.serviceWorker.ready.then((r) => r.active && r.active.state),
          new Promise((done) => setTimeout(() => done("not active in 20 s"), 20000)),
        ])"""
    )
    assert state in ("activating", "activated"), f"the service worker never became active: {state}"
    page.reload()
    controlled = page.evaluate("Boolean(navigator.serviceWorker.controller)")
    assert controlled, "the service worker doesn't control the page after a reload"
    cached = page.evaluate(
        "caches.keys().then(async (keys) => (await Promise.all(keys.map(async (k) =>"
        " (await (await caches.open(k)).keys()).map((r) => new URL(r.url).pathname)))).flat())"
    )
    assert "/offline" in cached and "/static/css/cairn.css" in cached, cached
    assert not any(p.startswith(("/t/", "/p/", "/api/")) or p == "/" for p in cached), cached
    ok("service worker registered, controls the page, precaches only the shell")

    # Open the drawer; it traps focus and the page behind is inert; the scrim closes it.
    page.locator(".topbar__menu").tap()
    sidebar = page.locator("#sidebar")
    expect(sidebar).to_be_visible()
    assert page.evaluate("document.querySelector('.app > .main').inert"), "main isn't inert"
    expect(page.locator("#sidebar:focus-within"), "focus left the open drawer").to_have_count(1)
    page.wait_for_timeout(350)  # let the spring settle for the picture
    no_sideways(page, "the open drawer")
    shoot(page, shots, "phone-drawer-light")
    page.touchscreen.tap(370, 600)  # the scrim, beside the drawer
    expect(sidebar).to_be_hidden()
    ok("drawer opens from the mark, traps focus, closes on the scrim")

    # Switch projects through the drawer.
    for name in ("Reading Group", "Spring Workshop"):
        page.locator(".topbar__menu").tap()
        page.locator("#sidebar .nav-item", has_text=name).tap()
        expect(page.locator("#topbar-title")).to_have_text(name)
        expect(sidebar).to_be_hidden()
        no_sideways(page, name)
    assert page.url.endswith(f"/p/{world.workshop}"), page.url
    expect(page.locator(".list__head")).to_be_hidden()
    meta = task_row(page, "Draft the call for papers").locator(".task-row__meta")
    expect(meta).to_contain_text("Draft")  # the select's value, folded under the title
    dated = lines_lead_with_the_date(page, "the workshop")
    shoot(page, shots, "phone-list-light")
    ok(f"switched projects from the drawer; fields fold under the title, {dated} led by the date")

    # Open a task as a full-screen sheet; its URL is the task's.
    tap_row(page, "Book the lecture hall")
    assert page.url.endswith(f"/t/{world.hall}"), page.url
    box = page.locator("#pane").bounding_box()
    assert box["x"] <= 0 and box["width"] >= PHONE["width"], box
    back = page.locator("#pane .detail__back")
    expect(back).to_be_visible()
    expect(back).to_contain_text("Spring Workshop")
    page.wait_for_timeout(300)
    no_sideways(page, "the task sheet")
    shoot(page, shots, "phone-sheet-light")
    ok("task opens as a full-screen sheet at /t/<id>, with a back control")

    # Edit a field in the sheet: the budget.
    budget = page.locator(f"#fv-pane-{world.hall}-{world.budget} input")
    size = budget.evaluate("el => parseFloat(getComputedStyle(el).fontSize)")
    assert size >= 16, f"the sheet's fields are {size}px"
    budget.tap()
    budget.fill("1350")
    with page.expect_response(lambda r: f"/fields/{world.budget}" in r.url) as answer:
        budget.press("Enter")
    assert answer.value.ok, answer.value.status
    ok("edited a custom field in the sheet")

    # The team field's picker in the sheet: every team as its pill, each row a touch target.
    team = page.locator(f"#fv-pane-{world.hall}-{world.reviewed} .fval__pick")
    expect(team.locator(".pill", has_text="Program committee")).to_be_visible()
    with page.expect_response(lambda r: f"/fields/{world.reviewed}/pick" in r.url):
        team.tap()
    items = page.locator(".pop:popover-open .picker__item")
    expect(items.first).to_be_visible()
    page.evaluate(  # measured once the popover's opening scale has run
        "Promise.all(document.querySelector('.pop:popover-open')"
        ".getAnimations({subtree: true}).map((a) => a.finished.catch(() => null)))"
    )
    expect(page.locator(".pop:popover-open .picker__item .pill")).to_have_text(
        ["Program committee"]
    )
    rows = items.count()
    for box in (items.nth(i).bounding_box() for i in range(rows)):
        assert box and box["height"] >= 44, f"a team picker row is {box}"
    no_sideways(page, "the team picker")
    shoot(page, shots, "phone-team-picker-light")
    page.evaluate("document.querySelector('.pop:popover-open').hidePopover()")
    expect(page.locator(".pop:popover-open")).to_have_count(0)
    ok(f"the team picker's {rows} rows are 44 px touch targets; it fits")

    # The "+" dialog's Team kind. The list's "+" sits in its column head, which a phone
    # folds away, so the dialog is asked for as that button asks for it.
    with page.expect_response(lambda r: r.url.endswith(f"/p/{world.workshop}/fields/new")):
        page.evaluate(
            f"htmx.ajax('GET', '/p/{world.workshop}/fields/new',"
            " {target: '#dialog', swap: 'innerHTML'})"
        )
    kind = page.locator("#dialog label.kind:has(input[value=team])")
    expect(kind).to_be_visible()
    page.evaluate(
        "Promise.all(document.getElementById('dialog').getAnimations({subtree: true})"
        ".map((a) => a.finished.catch(() => null)))"
    )
    expect(kind).to_contain_text("Team")
    box = kind.bounding_box()
    assert box["height"] >= 44, f"the Team kind is {box}"
    wide = page.evaluate("(d => [d.scrollWidth, d.clientWidth])(document.getElementById('dialog'))")
    assert wide[0] <= wide[1], f"the field dialog scrolls sideways: {wide}"
    no_sideways(page, "the field dialog")
    shoot(page, shots, "phone-field-kinds-light")
    page.locator("#dialog .add-field button[aria-label=Close]").tap()
    expect(page.locator("#dialog")).to_be_hidden()
    expect(page.locator("#pane .detail")).to_be_visible()
    ok("the field dialog's Team kind is a 44 px touch target; the dialog fits")

    # Complete the task from the sheet.
    done = page.locator("#pane .done-btn")
    with page.expect_response(lambda r: r.url.endswith("/complete")) as answer:
        done.tap()
    assert answer.value.ok
    expect(page.locator("#pane .done-btn.is-checked")).to_be_visible()
    ok("completed the task from the sheet")

    # Close the sheet with the back control.
    back.tap()
    page.wait_for_url(f"**/p/{world.workshop}")
    expect(page.locator("#pane .detail")).to_have_count(0)
    no_sideways(page, "the list after the sheet")
    ok("the back control closes the sheet and returns to the list")

    # The back gesture closes a sheet too, since the URL changed.
    tap_row(page, "Order coffee and pastries")
    page.go_back()
    page.wait_for_url(f"**/p/{world.workshop}")
    expect(page.locator("#pane .detail")).to_have_count(0)
    ok("the back gesture closes the sheet")

    # Complete a task from its row.
    row = task_row(page, "Build the session schedule")
    with page.expect_response(lambda r: r.url.endswith("/complete")) as answer:
        row.locator("button.tick").tap()
    assert answer.value.ok
    ok("completed a task from its row's checkbox")

    # Quick-add: the round button focuses the add row; Enter adds the task.
    fab = page.locator(".fab")
    expect(fab).to_be_visible()
    fab_box = fab.bounding_box()
    assert fab_box["x"] + fab_box["width"] <= PHONE["width"], fab_box
    assert fab_box["y"] + fab_box["height"] <= PHONE["height"], fab_box
    fab.tap()
    expect(
        page.locator(".add-task input[name=title]:focus"),
        "quick-add didn't focus an add-task field",
    ).to_have_count(1)
    page.keyboard.type("Order name badges")
    with page.expect_response(lambda r: r.url.endswith(f"/p/{world.workshop}/tasks")) as answer:
        page.keyboard.press("Enter")
    assert answer.value.ok
    expect(task_row(page, "Order name badges")).to_be_visible()
    ok("quick-add added a task")

    # A dialog rises from the bottom as a sheet: the project's settings.
    page.locator(".project__header [aria-label='Project settings']").tap()
    dialog = page.locator("#dialog")
    expect(dialog).to_be_visible()
    page.evaluate(
        "Promise.all(document.getElementById('dialog').getAnimations().map((a) => a.finished))"
    )
    box = dialog.bounding_box()
    assert box["width"] >= PHONE["width"] - 1, box
    assert box["y"] + box["height"] >= PHONE["height"] - 1, box
    no_sideways(page, "a dialog")
    shoot(page, shots, "phone-dialog-light")
    page.keyboard.press("Escape")
    expect(dialog).to_be_hidden()
    ok("a dialog is a bottom sheet, full width")

    # Every other screen fits the phone: a team page, settings, admin, a direct /t/<id>.
    for url, name in (
        (f"/teams/{world.committee}", "phone-team-light"),
        ("/settings", "phone-settings-light"),
        ("/admin/people", "phone-admin-people-light"),
        ("/admin/teams", None),
        ("/admin/system", None),
        (f"/t/{world.call}", None),
        ("/", None),
    ):
        page.goto(url)
        no_sideways(page, url)
        if name:
            shoot(page, shots, name)
    ok("team, settings, admin and direct /t/<id> all fit the phone")

    # Offline: the worker serves the offline page for a navigation it can't make.
    context.set_offline(True)
    # The offline page links the manifest, which the worker doesn't keep (it keeps the shell).
    # Chromium says nothing when that load fails; WebKit logs it, and only that is let pass.
    manifest = re.escape(f"{base}/manifest.webmanifest")
    unfetched = rf"^Failed to load resource: WebKit encountered an internal error @ {manifest}$"
    with expect_logged(unfetched if engine.webkit() else None):
        page.goto(f"/p/{world.workshop}")
        expect(page.locator("body")).to_contain_text("You're offline")
        stage = page.eval_on_selector(".center-stage", "(e) => getComputedStyle(e).display")
        assert stage == "grid", f"the offline page has no stylesheet: .center-stage is {stage}"
    no_sideways(page, "offline")
    page.wait_for_timeout(600)  # the mark's cascade, for the picture
    shoot(page, shots, "phone-offline-light")
    context.set_offline(False)
    ok("offline, a navigation gets the offline page from the worker")
    assert not errors, errors
    ok("no script errors on the way")
    context.close()

    # Someone who isn't a project editor: the view-only marks (B19) survive on a phone.
    context = phone(browser, base)
    page = context.new_page()
    sign_in(page, "bo")
    page.goto(f"/p/{world.workshop}")
    expect(page.locator(".project__readonly")).to_be_visible()
    expect(page.locator(".add-task")).to_have_count(0)
    expect(page.locator(".fab")).to_have_count(0)
    expect(page.locator(".task-row .tick--still").first).to_be_visible()
    tap_row(page, "Draft the call for papers")
    expect(page.locator("#pane .view-only")).to_be_visible()
    page.locator("#pane .detail__back").tap()
    tap_row(page, "Invite the keynote speaker")  # Bo's team owns it
    expect(page.locator("#pane .locked").first).to_be_visible()
    no_sideways(page, "Bo's sheet")
    ok("view-only marks show at phone width: pill, dotted checkbox, pane line, row locks")
    context.close()

    # Medium width (a tablet): the drawer opens from the top bar and Esc closes it, handing
    # focus back; the pane is a sheet over the list from the right.
    context = browser.new_context(base_url=base, viewport={"width": 900, "height": 1000})
    page = context.new_page()
    sign_in(page, "ada")
    page.goto(f"/t/{world.call}")
    menu = page.locator(".topbar__menu")
    menu.click()
    expect(page.locator("#sidebar")).to_be_visible()
    page.keyboard.press("Escape")
    expect(page.locator("#sidebar")).to_be_hidden()
    expect(menu, "focus not back on the menu button").to_be_focused()
    page.evaluate(
        "Promise.all(document.getElementById('pane').getAnimations().map((a) => a.finished))"
    )
    box = page.locator("#pane").bounding_box()
    assert box["x"] > 0 and box["width"] <= 480 and box["x"] + box["width"] <= 900, box
    no_sideways(page, "900 px")
    context.close()
    ok("at 900 px: the drawer opens and Esc closes it; the pane overlays from the right")

    # The narrowest and widest phones: nothing scrolls sideways on any screen.
    for width in (320, 430):
        context = browser.new_context(
            base_url=base,
            viewport={"width": width, "height": 800},
            is_mobile=True,
            has_touch=True,
            user_agent=IPHONE,
        )
        page = context.new_page()
        page.goto("/login")
        no_sideways(page, f"sign in at {width}px")
        sign_in(page, "ada")
        for url in (
            "/",
            f"/p/{world.workshop}",
            f"/t/{world.call}",
            f"/teams/{world.committee}",
            "/settings",
            "/admin/people",
            "/admin/teams",
            "/admin/system",
            "/offline",
        ):
            page.goto(url)
            no_sideways(page, f"{url} at {width}px")
        context.close()
    ok("nothing scrolls sideways at 320 or 430 px, on any screen")

    if shots is not None:
        context = phone(browser, base, color_scheme="dark")
        page = context.new_page()
        sign_in(page, "ada")
        page.goto(f"/p/{world.workshop}")
        shoot(page, shots, "phone-list-dark")
        context.close()
        for width, height in ((1440, 900), (900, 1000)):
            context = browser.new_context(
                base_url=base, viewport={"width": width, "height": height}
            )
            page = context.new_page()
            sign_in(page, "ada")
            page.goto(f"/t/{world.call}")
            no_sideways(page, f"{width}px")
            page.wait_for_timeout(300)
            shoot(page, shots, f"list-{width}-light")
            context.close()
        ok(f"screenshots in {shots}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--port", type=int, default=8787)
    parser.add_argument("--shots", type=Path, default=None, help="save screenshots here")
    parser.add_argument("--headed", action="store_true", help="show the browser")
    args = parser.parse_args()
    if args.shots:
        args.shots.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="cairn-step10-") as scratch:
        data = Path(scratch) / "data"
        world = seed(data)
        with serve(data, args.port) as base, sync_playwright() as playwright:
            browser = engine.launch(playwright, args.headed)
            watch(browser)
            try:
                print(f"step 10 at {PHONE['width']}x{PHONE['height']} against {base}")
                step10(browser, base, world, args.shots)
            finally:
                browser.close()
    if logged := taken():
        print(f"step 10 FAILED: the console logged {logged}")
        return 1
    print("step 10 passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
