"""The redraw bench: what a tick costs the server, and what it sends, on a list of 300 rows.

    uv run python -m tests.bench.redraw [--browser PORT]
    PYTHONPATH=<another tree>/src uv run python -m tests.bench.redraw   # that tree's app

It builds, in a temporary directory, one person's project of 300 tasks in three sections, two
field columns with a value on every row, five in six rows due over twelve weeks from two weeks
ago, about 150 dependencies among them (each from an earlier row, some due after the row that
waits on them), a few milestones, two parents with their subtask rows open, and a task's pane
open beside the list. Then it ticks one task from its row, done and undone in turn, through
the app in process (routing, the session, the write, the drawing, the compression; not the
network), twenty runs each, with and without `Accept-Encoding: gzip`. It prints p50 and p95 of
the server time and the bytes of the answer as sent, and the same for loading the list and the
pane beside it. Then it draws the same project as a graph and sets a row's due date as a
drag does (`POST /t/{id}` with `due_date`), and the same post on the list, beside them; a tree
with no graph says so and draws the list. The graph's layout is timed alone too, on the same
project without its database (`plan`). Where the app sends a tick's answer uncompressed,
the bench gzips the body at level 6 to say what compression would make of it.

With `--browser PORT` it then serves the same list on 127.0.0.1:PORT and ticks five rows from
headless Chromium at 1440 px, printing the time from each answer arriving to its swap settled.

A tick is sent as both trees' pages send it (the row's form values, the list's `Cairn-List`
and the pane's `Cairn-Pane`, the page's URL), so the one file runs on either tree. Footprint:
one process, a few MB in its temporary directory (removed after), and well under a minute.
pytest doesn't collect it.
"""

from __future__ import annotations

import gzip
import logging
import statistics
import sys
import tempfile
import time
from datetime import date, timedelta
from pathlib import Path

from litestar.testing import TestClient

import cairn
from cairn.auth import passwords
from cairn.db import fields, projects, sections, tasks, users, views
from cairn.web import create_app
from tests.conftest import make_settings

ROWS, SECTIONS, PARENTS, SUBTASKS = 300, 3, 2, 5
DEPENDENCIES = 160
RUNS = 20
PASSWORD = "a long enough passphrase"
ORIGIN = "http://127.0.0.1:8000"


def build(conn, ada: int) -> dict:
    """Ada's project and its rows, written straight in one transaction."""
    project = projects.create(conn, name="Book Fair", owner_id=ada, visibility="public")
    shown = []
    for name, type_ in (("Stand", "text"), ("Stage", "single_select")):
        field = fields.create(conn, name=name, type=type_, created_by=ada)
        if type_ == "single_select":
            for label, colour in (("Main", "sky"), ("Side", "mint"), ("Yard", "amber")):
                fields.add_option(conn, field, label, colour)
        fields.add_column(conn, project, field)
        shown.append(fields.get(conn, field))
    rows: list[int] = []
    for s in range(SECTIONS):
        section = sections.create(conn, project, f"Hall {s + 1}")
        for n in range(ROWS // SECTIONS):
            task = tasks.create(
                conn,
                title=f"Stall {s * 100 + n:03d} for the fair",
                created_by=ada,
                project_id=project,
                section_id=section,
            )
            fields.set_value(conn, task, shown[0], f"Stand {n}")
            option = fields.options(conn, shown[1].id)[n % 3]
            fields.set_value(conn, task, shown[1], str(option["id"]))
            rows.append(task)
    start = date.today() - timedelta(days=14)
    for k, task in enumerate(rows):
        changes = {"milestone": k % 50 == 49}
        if k % 6 != 5:
            changes["due_date"] = (start + timedelta(days=k * 37 % 84)).isoformat()
        tasks.update(conn, task, changes)
    for k in range(DEPENDENCIES):  # earlier waits on later, so no loop
        blocker, waiter = rows[k * 7 % ROWS], rows[(k * 7 + 1 + k % 13) % ROWS]
        if blocker < waiter:
            conn.execute(
                "INSERT OR IGNORE INTO dependency (task_id, blocker_id) VALUES (?, ?)",
                (waiter, blocker),
            )
    parents = rows[1 : 1 + PARENTS]
    for parent in parents:
        for n in range(SUBTASKS):
            tasks.create(conn, title=f"Part {n + 1}", created_by=ada, parent_id=parent)
    return {"ada": ada, "project": project, "rows": rows, "parents": parents}


def plan(today: date) -> tuple[list, list, list]:
    """The project `build` writes, as the graph's geometry takes it (`cairn.web.timeline`):
    its lanes, its top-level tasks in the list's order, and its dependencies. The same
    arithmetic, without a database, so the layout is timed alone and measured in tests."""
    from cairn.web.timeline import Item, Lane

    lanes = [Lane(f"s-{s}", f"Hall {s + 1}") for s in range(SECTIONS)]
    per = ROWS // SECTIONS
    start = today - timedelta(days=14)
    items = [
        Item(
            k + 1,
            f"s-{k // per}",
            None if k % 6 == 5 else start + timedelta(days=k * 37 % 84),
            None,
            f"Stall {k:03d} for the fair",
            milestone=k % 50 == 49,
        )
        for k in range(ROWS)
    ]
    edges = set()
    for k in range(DEPENDENCIES):
        blocker, waiter = k * 7 % ROWS, (k * 7 + 1 + k % 13) % ROWS
        if blocker < waiter:
            edges.add((blocker + 1, waiter + 1))
    return lanes, items, sorted(edges)


def layout_cost() -> str:
    """The graph's layout alone on `plan`, p50 and p95 in ms; or why there is none."""
    try:
        from cairn.web import timeline
    except ImportError:
        return "  layout         (no graph on this tree)"
    today = date.today()
    lanes, items, edges = plan(today)
    timeline.layout(lanes, items, edges, today)  # warm
    times = []
    for _ in range(RUNS):
        began = time.perf_counter()
        timeline.layout(lanes, items, edges, today)
        times.append((time.perf_counter() - began) * 1000)
    times.sort()
    p95 = times[max(0, round(0.95 * len(times)) - 1)]
    return f"  layout         alone p50 {statistics.median(times):7.1f} ms   p95 {p95:7.1f} ms"


class Page:
    """Ada's browser, in process: her session, its CSRF token, the list and the pane open."""

    def __init__(self, client: TestClient, made: dict) -> None:
        self.client, self.made = client, made
        client.get("/login")
        self.csrf = client.cookies["cairn_csrf"]
        signed = client.post(
            "/login",
            data={"login": "ada", "password": PASSWORD},
            headers={"x-csrftoken": self.csrf},
            follow_redirects=False,
        )
        assert signed.status_code in (302, 303), signed.text
        self.csrf = client.cookies["cairn_csrf"]
        self.list = f"/p/{made['project']}"
        self.pane = f"/t/{made['rows'][0]}"
        for parent in made["parents"]:
            self.send("POST", f"{self.list}/view/expanded/{parent}", {"open": "1"}, True)

    def send(self, method: str, url: str, data: dict | None, packed: bool) -> tuple[float, int]:
        """One request as htmx sends it from the page: seconds, and the bytes as sent."""
        headers = {
            "hx-request": "true",
            "hx-current-url": ORIGIN + self.pane,  # the base tree's pane
            "cairn-pane": self.pane,
            "cairn-list": self.list,
            "accept-encoding": "gzip" if packed else "identity",
        }
        if method == "POST":
            headers["x-csrftoken"] = self.csrf
        start = time.perf_counter()
        with self.client.stream(method, url, data=data, headers=headers) as answer:
            body = b"".join(answer.iter_raw())
            took = time.perf_counter() - start
            assert answer.status_code == 200, (url, answer.status_code)
            encoded = answer.headers.get("content-encoding")
        assert packed or encoded is None, (url, encoded)
        self.last = (body, encoded)
        return took, len(body)


def measure(page: Page, label: str, act) -> list[str]:
    """`act` twenty times each without and with gzip: p50 and p95 in ms, and the bytes."""
    lines = []
    for packed in (False, True):
        times, sizes = [], []
        act(packed)  # warm
        for _ in range(RUNS):
            took, size = act(packed)
            times.append(took * 1000)
            sizes.append(size)
        times.sort()
        p95 = times[max(0, round(0.95 * len(times)) - 1)]
        body, encoded = page.last
        note = ""
        if packed and encoded is None:
            note = f"  (sent raw; gzip -6 makes {len(gzip.compress(body, 6)):,} B)"
        lines.append(
            f"  {label:<14} {'gzip' if packed else 'raw':<5}"
            f" p50 {statistics.median(times):7.1f} ms   p95 {p95:7.1f} ms"
            f"   {statistics.median(sizes):>9,.0f} B{note}"
        )
    return lines


def server() -> None:
    with tempfile.TemporaryDirectory(prefix="cairn-bench-redraw-") as tmp:
        settings = make_settings(Path(tmp) / "data")
        with TestClient(app=create_app(settings), base_url=ORIGIN) as client:
            with client.app.state.db.write() as conn:
                ada = users.create(
                    conn,
                    username="ada",
                    display_name="Ada Example",
                    email="ada@example.org",
                    password_hash=passwords.hash_password(PASSWORD),
                )
                made = build(conn, ada)
            page = Page(client, made)
            task = made["rows"][len(made["rows"]) // 2]
            done = [False]
            project = str(made["project"])

            def tick(packed: bool) -> tuple[float, int]:
                done[0] = not done[0]
                values = {"done": "1" if done[0] else "0", "from": "row", "p": project}
                return page.send("POST", f"/t/{task}/complete", values, packed)

            print(
                f"  {ROWS} rows in {SECTIONS} sections, 2 field columns, {PARENTS} parents'"
                f" {SUBTASKS} subtask rows open, a pane open; {RUNS} runs each"
            )
            for line in (
                *measure(page, "tick (row)", tick),
                *measure(page, "list load", lambda p: page.send("GET", page.list, None, p)),
                *measure(page, "pane load", lambda p: page.send("GET", page.pane, None, p)),
            ):
                print(line)
            days = [date.today().isoformat(), (date.today() + timedelta(days=3)).isoformat()]

            def dated(packed: bool) -> tuple[float, int]:
                days.reverse()
                return page.send("POST", f"/t/{task}", {"due_date": days[0], "p": project}, packed)

            with client.app.state.db.write() as conn:
                arrows = conn.execute("SELECT count(*) FROM dependency").fetchone()[0]
                views.set_own(conn, made["project"], made["ada"], "layout", "graph")
            page.send("GET", page.list, None, False)
            drawn = b'id="graph"' in page.last[0]
            print(
                f"  the graph, {arrows} dependencies:"
                + ("" if drawn else " (no graph on this tree: drew the list)")
            )
            for line in (
                *measure(page, "graph load", lambda p: page.send("GET", page.list, None, p)),
                *measure(page, "drag (graph)", dated),
                layout_cost(),
            ):
                print(line)
            with client.app.state.db.write() as conn:
                views.set_own(conn, made["project"], made["ada"], "layout", "list")
            for line in measure(page, "date (list)", dated):
                print(line)


def in_a_browser(port: int) -> None:
    """Ticks from rows in headless Chromium at 1440 px against `cairn serve`: the time from a
    tick's answer arriving to its swap settled, for five rows in turn."""
    from playwright.sync_api import sync_playwright

    from cairn.db import Database
    from tests.browser import step10

    with tempfile.TemporaryDirectory(prefix="cairn-bench-redraw-") as tmp:
        data = Path(tmp) / "data"
        world = step10.seed(data)
        with Database(data / "cairn.db") as db, db.write() as conn:
            made = build(conn, world.ada)
        with step10.serve(data, port) as base, sync_playwright() as playwright:
            browser = playwright.chromium.launch()
            context = browser.new_context(base_url=base, viewport={"width": 1440, "height": 900})
            page = context.new_page()
            step10.sign_in(page, "ada")
            csrf = next(c["value"] for c in context.cookies() if c["name"] == "cairn_csrf")
            for parent in made["parents"]:
                page.request.post(
                    f"/p/{made['project']}/view/expanded/{parent}",
                    form={"open": "1"},
                    headers={"x-csrftoken": csrf, "hx-request": "true"},
                )
            page.goto(f"/t/{made['rows'][0]}")
            page.wait_for_selector(f"#task-{made['rows'][-1]}")
            page.evaluate(
                """() => {
                  document.addEventListener('htmx:beforeOnLoad', () => {
                    window.benchArrived = performance.now();
                  });
                  document.addEventListener('htmx:afterSettle', () => {
                    window.benchSettled = performance.now() - window.benchArrived;
                  });
                }"""
            )
            drawn = page.locator("#view .task-row").count()
            took = []
            for task in made["rows"][150:155]:
                page.evaluate("window.benchSettled = null")
                page.locator(f"#task-{task} .tick").click()
                page.wait_for_function("window.benchSettled !== null")
                page.wait_for_timeout(300)
                took.append(page.evaluate("window.benchSettled"))
            browser.close()
    print(f"  in Chromium, {drawn} rows drawn: a tick's answer arrived to settled")
    print(f"    {', '.join(f'{t:.0f}' for t in took)} ms; median {statistics.median(took):.0f} ms")


def main() -> int:
    logging.getLogger("httpx").setLevel(logging.WARNING)
    print(f"redraw bench: the app from {Path(cairn.__file__).parent}")
    server()
    if "--browser" in sys.argv:
        in_a_browser(int(sys.argv[sys.argv.index("--browser") + 1]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
