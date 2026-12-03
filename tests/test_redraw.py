"""A change to a task answers with the page, drawn as a load draws it.

Every change a list page or its pane offers (rename, a value typed or toggled, complete and
reopen, a task or subtask added, a drag, a home added and removed, a file attached, a value
put back from the history, trash and restore) answers with the page's list and its open pane,
redrawn by the code that draws them on a load (`routes/tasks.py` → `redraw`), so what a person
sees after it is what a reload would show, every row. These tests walk the changes on eight
pages (a project's list plain, with "Show completed" and open subtask rows, sorted, grouped;
My Tasks with and without completed tasks; a team's page; a person's page), each as one
viewer, and compare every answer with fresh htmx loads of the list's own URL and of the
pane's URL.

Nothing here writes the page's identity by hand: the list's URL (`Cairn-List`) is read from
the `data-list-url` the page drew, the page's URL (`HX-Current-URL`) is where the walk went
(the pane's pushed URL once a pane is open), and each request's body is the `hx-vals` of the
control as drawn and its ancestors, as htmx sends them. Where one change can be made from two
places, the second answer equals the first: the answer never depends on where it came from.

The world is `tests/test_subtask_rows.py`'s `tree`, with tasks for Ted (on the Stewards, who
edit the Conference): his own, his team's, and a subtask of a task that isn't his.
"""

# The fixtures imported from the other modules are asked for by name.
# ruff: noqa: F811

from __future__ import annotations

import difflib
import json
import math
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, timedelta
from html.parser import HTMLParser
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from urllib.parse import urlencode

import pytest

from cairn.db import fields, sections, tasks, views
from cairn.web import filters
from cairn.web.routes import mine as mine_routes
from tests.test_projects import HTMX, sign_in
from tests.test_row_html import TODAY, answers_used, assert_the_rules, matrix, normalise
from tests.test_row_rights import PAGES, counted, more_rows, statements, waits  # noqa: F401
from tests.test_subtask_rows import tree  # noqa: F401 (a fixture, by this name)

TEMPLATES = Path(__file__).resolve().parents[1] / "src" / "cairn" / "web" / "templates"
# Marks that name the task just acted on or opened: drawn by an answer, never by a bare load.
MARKS = ("just-done", "is-fresh", "is-open")


@pytest.fixture(autouse=True)
def fixed_today(monkeypatch):
    monkeypatch.setattr(filters, "today", lambda: TODAY)
    monkeypatch.setattr(mine_routes, "today", lambda: TODAY)


@pytest.fixture
def db(client):
    return client.app.state.db


@pytest.fixture
def world(db):
    return matrix(db)


@pytest.fixture
def teds(db, tree):
    """The tree, with Ted's tasks: the hall and the sign are the Stewards', the keynote (a
    subtask of Asa's program) and the invites (completed) are his, and the sign gets a live
    subtask. The Conference shows a multi select, Tags, beside Venue and Stage."""
    w = tree
    t, ted = w.tasks, w.people["ted"].id
    with db.write() as conn:
        owen = w.people["owen"].id
        w.fields["tags"] = fields.create(conn, name="Tags", type="multi_select", created_by=owen)
        for label, colour in (("Loud", "rose"), ("Quiet", "sky")):
            fields.add_option(conn, w.fields["tags"], label, colour)
        fields.add_column(conn, w.projects["conference"], w.fields["tags"])
        for name in ("stray", "lonely"):
            tasks.update(conn, t[name], {"team_id": w.teams["stewards"]})
        for name in ("child_b", "done_top"):
            tasks.update(conn, t[name], {"assignee_id": ted})
        t["lonely_open"] = tasks.create(
            conn, title="Buy tape", created_by=w.people["owen"].id, parent_id=t["lonely"]
        )
    return w


# The page as drawn --------------------------------------------------------------------------------


@dataclass
class Node:
    tag: str
    attrs: dict[str, str]
    parent: Node | None
    children: list[Node] = field(default_factory=list)

    def walk(self):
        yield self
        for child in self.children:
            yield from child.walk()

    def find(self, test: Callable[[Node], bool]) -> Node | None:
        return next((node for node in self.walk() if test(node)), None)

    def vals(self) -> dict[str, str]:
        """What htmx sends from this element: every `hx-vals` from the outermost ancestor in,
        the nearest winning, and the element's own name and value."""
        chain, node = [], self
        while node is not None:
            chain.append(node)
            node = node.parent
        sent: dict[str, str] = {}
        for node in reversed(chain):
            sent.update(json.loads(node.attrs.get("hx-vals") or "{}"))
        if "name" in self.attrs:
            sent[self.attrs["name"]] = self.attrs.get("value", "")
        return sent

    def form(self, **typed: str) -> dict[str, str]:
        """What htmx sends from a form: its fields as drawn, what was typed, then the `hx-vals`
        of the form and its ancestors."""
        fields = {
            n.attrs["name"]: n.attrs.get("value", "")
            for n in self.walk()
            if n.tag in ("input", "select") and "name" in n.attrs and n.attrs.get("type") != "file"
        }
        return {**fields, **typed, **self.vals()}


VOID = {"area", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "wbr"}


class Tree(HTMLParser):
    def __init__(self, html: str) -> None:
        super().__init__(convert_charrefs=True)
        self.root = self.at = Node("root", {}, None)
        self.feed(html)
        self.close()

    def handle_starttag(self, tag, attrs):
        node = Node(tag, {k: v or "" for k, v in attrs}, self.at)
        self.at.children.append(node)
        if tag not in VOID:
            self.at = node

    def handle_endtag(self, tag):
        node = self.at
        while node is not None and node.tag != tag:
            node = node.parent
        if node is not None and node.parent is not None:
            self.at = node.parent


def by_id(html: str, element_id: str) -> Node:
    found = Tree(html).root.find(lambda n: n.attrs.get("id") == element_id)
    assert found is not None, f"#{element_id} isn't drawn"
    return found


def inside(node: Node, test: Callable[[Node], bool], what: str) -> Node:
    found = node.find(test)
    assert found is not None, f"no {what} inside #{node.attrs.get('id')}"
    return found


def classed(name: str) -> Callable[[Node], bool]:
    return lambda n: name in n.attrs.get("class", "").split()


# The page, its loads and its answers ------------------------------------------------------------


@dataclass
class Page:
    """Where the walk is: the list's URL as drawn, the page's URL, and the pane's, if open."""

    browser: Any
    list_url: str
    location: str
    pane_url: str | None = None

    def pane_task(self) -> int:
        return int(re.match(r"/t/(\d+)", self.pane_url)[1]) if self.pane_url else 0

    def load(self) -> tuple[str, str, str | None]:
        """Fresh htmx loads: the title, the list's view, the pane (or None)."""
        got = self.browser.get(self.list_url, headers=HTMX)
        assert got.status_code == 200, got.text
        found = re.fullmatch(
            r'\s*<title>(.*?)</title>(.*)<aside class="pane" id="pane" aria-label="Task detail"'
            r' hx-swap-oob="true"></aside>\s*',
            got.text,
            re.S,
        )
        assert found, "the list's load isn't a fragment"
        pane = None
        if self.pane_url:
            opened = self.browser.get(self.pane_url, headers=HTMX)
            assert opened.status_code == 200, opened.text
            pane = opened.text
        return found[1], found[2], pane

    def send(self, url: str, body: dict[str, str], files: dict | None = None):
        pane = re.match(r"/t/\d+", self.pane_url or "")
        headers = {"cairn-pane": pane[0] if pane else ""}
        listed = re.search(r'data-list-url="([^"]*)"', self.load()[1])
        if listed:
            headers["cairn-list"] = listed[1]
        return self.browser.post(url, body, htmx=True, headers=headers, files=files)


def split_answer(html: str) -> tuple[str, str, str] | None:
    """The redrawn page's title, view and pane, or None for any other answer."""
    found = re.fullmatch(
        r'\s*<title>(.*?)</title>\s*<section class="view" id="view">(.*)</section>\s*'
        r'<div class="pane-handle"[^>]*></div>\s*'
        r'<aside class="pane" id="pane" aria-label="Task detail">(.*)</aside>\s*',
        html,
        re.S,
    )
    return (found[1], found[2], found[3]) if found else None


def orphans(answer, page: tuple[str, str, str | None]) -> list[str]:
    """Each place the answer swaps into (its retarget, every out-of-band piece) that the page it
    answers doesn't draw. A piece aimed at a list of places needs one of them."""
    drawn = {"main", "view", "pane", *re.findall(r'id="([^"]+)"', page[1] + (page[2] or ""))}
    aims = [[answer.headers["hx-retarget"]]] if "hx-retarget" in answer.headers else []
    for tag in re.findall(r"<[^>]*hx-swap-oob=[^>]*>", answer.text):
        swap = re.search(r'hx-swap-oob="([^"]*)"', tag)[1]
        own = re.search(r'\bid="([^"]*)"', tag)
        aims.append(swap.split(":", 1)[1].split(",") if ":" in swap else [own[1] if own else "?"])
    return [",".join(aim) for aim in aims if not any(a.lstrip("#") in drawn for a in aim)]


def unmarked(html: str, acted: int | None, opened: int | None) -> str:
    """The answer with its marks taken off, each first found only on its own task: the tick's
    bloom and a new row's flash on the task acted on, the open row on the pane's task."""
    for tag in re.findall(r"<[^>]*\b(?:just-done|is-fresh|is-open)\b[^>]*>", html):
        if "just-done" in tag:
            assert f'hx-post="/t/{acted}/complete"' in tag, tag
        if "is-fresh" in tag:
            assert f'id="task-{acted}"' in tag, tag
        if "is-open" in tag:
            assert f'id="task-{opened}"' in tag, tag
    return re.sub(r" (?:just-done|is-fresh|is-open)(?=[ \"])", "", html)


def diff(want: str, got: str) -> str:
    lines = difflib.unified_diff(
        want.replace("><", ">\n<").splitlines(), got.replace("><", ">\n<").splitlines(), lineterm=""
    )
    return "\n".join(list(lines)[:40])


@dataclass
class Walk:
    page: Page
    db: Any
    client: Any
    failures: list[str] = field(default_factory=list)
    last: dict[str, str] = field(default_factory=dict)

    def change(
        self, label: str, url: str, body: dict[str, str], acted: int, files: dict | None = None
    ) -> str:
        """Send one change and hold its answer to fresh loads; returns the answer as compared."""
        before = self.page.load()
        with answers_used(self.client) as seen:
            answer = self.page.send(url, body, files)
        if answer.status_code != 200:
            self.failures.append(f"{label}: {answer.status_code} {answer.text[:200]}")
            return ""
        assert_the_rules(self.db, seen, answer.text)
        headers = answer.headers
        problems = [f"sent to {aim}, not on the page" for aim in orphans(answer, before)]
        # One target, `#main`, which every page draws: no piece can miss its place.
        if "hx-swap-oob" in answer.text:
            problems.append("an out-of-band piece")
        want = {"hx-retarget": "#main", "hx-reswap": "morph:innerHTML", "hx-push-url": "false"}
        got = {key: headers.get(key) for key in want}
        if got != want:
            problems.append(f"headers {got}")
        parts = split_answer(answer.text)
        if parts is None:
            self.failures.append(f"{label}: not the page redrawn; " + "; ".join(problems))
            return ""
        title, view, pane = parts
        opened = self.page.pane_task()
        loaded_title, loaded_view, loaded_pane = self.page.load()
        if headers.get("cairn-list") != re.search(r'data-list-url="([^"]*)"', loaded_view)[1]:
            problems.append(f"Cairn-List {headers.get('cairn-list')}")
        compared = normalise(unmarked(view, acted, opened))
        if title != loaded_title:
            problems.append(f"title {title!r} for {loaded_title!r}")
        if compared != normalise(loaded_view):
            problems.append("view\n" + diff(normalise(loaded_view), compared))
        shown = normalise(unmarked(pane, acted, opened))
        if shown != normalise(loaded_pane or ""):
            problems.append("pane\n" + diff(normalise(loaded_pane or ""), shown))
        if problems:
            self.failures.append(f"{label}: " + "\n".join(problems))
        whole = compared + shown
        self.last[label] = whole
        return whole

    def same(self, label: str, first: str, second: str) -> None:
        if self.last.get(first) != self.last.get(second):
            self.failures.append(f"{label}: the answer depends on where the change came from")


# The setups ---------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Setup:
    """A page as the walk finds it: its list's URL, the task whose pane is open (opened from
    its row), the row the walk changes, and the viewer's stored view of the Conference."""

    url: Callable[[SimpleNamespace], str]
    row: str
    pane: str | None = None
    view: dict[str, Any] = field(default_factory=dict)


def conference(w: SimpleNamespace) -> str:
    return f"/p/{w.projects['conference']}"


SETUPS = {
    "project": Setup(conference, row="badges", pane="stray"),
    "project-completed-open": Setup(
        lambda w: conference(w) + "?completed=1",
        row="child_c",
        pane="child",
        view={"expanded": ("parent", "top_t")},
    ),
    "project-sorted-open": Setup(
        conference, row="stray", view={"sort": "title:asc", "expanded": ("parent", "top_a")}
    ),
    "project-grouped": Setup(
        conference, row="stray", pane="parent", view={"group": "stage", "expanded": ("parent",)}
    ),
    # The board: the Conference's tasks as cards, a pane open beside it; then sorted, with
    # "Show completed" on.
    "board": Setup(conference, row="badges", pane="stray", view={"layout": "board"}),
    "board-sorted-completed": Setup(
        lambda w: conference(w) + "?completed=1",
        row="stray",
        pane="parent",
        view={"layout": "board", "sort": "title:asc"},
    ),
    # By Stage: a column per option and "No value", a drop setting the value; then sorted.
    "board-grouped": Setup(
        conference, row="badges", pane="stray", view={"layout": "board", "group": "stage"}
    ),
    "board-grouped-sorted": Setup(
        conference,
        row="stray",
        pane="parent",
        view={"layout": "board", "group": "stage", "sort": "title:asc"},
    ),
    # The graph: the Conference's tasks on a timeline by section, a pane open beside it.
    "graph-sectioned": Setup(conference, row="badges", pane="stray", view={"layout": "graph"}),
    # By Stage: a lane per option and "No value"; sorted, with "Show completed" on.
    "graph-grouped": Setup(
        lambda w: conference(w) + "?completed=1",
        row="badges",
        pane="stray",
        view={"layout": "graph", "group": "stage", "sort": "title:asc"},
    ),
    "mine": Setup(lambda w: "/", row="child_b", pane="lonely"),
    "mine-completed": Setup(lambda w: "/?completed=1", row="child_b"),
    "team": Setup(lambda w: f"/teams/{w.teams['stewards']}", row="lonely", pane="stray"),
    "person": Setup(lambda w: f"/people/{w.people['asa'].id}", row="badges"),
}


def arrive(db, browser, w: SimpleNamespace, setup: Setup) -> Page:
    """Ted's stored view, then his page as he opens it: its list, then the pane from a row."""
    ted = w.people["ted"].id
    with db.write() as conn:
        for key, value in setup.view.items():
            if key == "expanded":
                value = sorted(w.tasks[name] for name in value)
            elif key == "group":
                value = f"field:{w.fields[value]}"
            views.set_own(conn, w.projects["conference"], ted, key, value)
    sign_in(browser, "ted")
    url = setup.url(w)
    page = Page(browser, url, url)
    drawn = page.load()[1]
    page.list_url = re.search(r'data-list-url="([^"]*)"', drawn)[1]
    if setup.pane:
        opener = by_id(drawn, f"task-{w.tasks[setup.pane]}")
        if "hx-get" not in opener.attrs:  # a graph's node opens by the link inside it
            opener = inside(opener, lambda n: "hx-get" in n.attrs, "a node's link")
        open_from(page, opener)
    return page


# The walk -----------------------------------------------------------------------------------------


def row_control(page: Page, task: int, test: Callable[[Node], bool]) -> Node | None:
    view = page.load()[1]
    if f'id="task-{task}"' not in view:
        return None
    return by_id(view, f"task-{task}").find(test)


def pane_control(page: Page, element_id: str) -> Node | None:
    pane = page.load()[2]
    if not pane or f'id="{element_id}"' not in pane:
        return None
    return by_id(pane, element_id)


def is_title(node: Node) -> bool:
    return node.tag == "input" and classed("task-row__title")(node)


def is_tick(node: Node) -> bool:
    return node.tag == "button" and classed("tick")(node)


def rename(walk: Walk, label: str, node: Node, task: int, title: str) -> None:
    walk.change(label, node.attrs["hx-post"], {**node.vals(), "title": title}, task)


def press(walk: Walk, label: str, node: Node, task: int) -> None:
    walk.change(label, node.attrs["hx-post"], node.vals(), task)


def tick_and_untick(walk: Walk, where: str, find: Callable[[], Node | None], task: int) -> bool:
    """Complete from a control, then reopen from the same control if the page still draws it
    (with "Show completed" off a completed row leaves the list); otherwise put it back by hand
    so the walk goes on from the same world."""
    node = find()
    if node is None:
        return False
    press(walk, f"complete from {where}", node, task)
    again = find()
    if again is not None and again.vals().get("done") == "0":
        press(walk, f"reopen from {where}", again, task)
    else:
        with walk.db.write() as conn:
            tasks.set_done(conn, task, False)
    return True


@pytest.mark.parametrize("name", SETUPS)
def test_every_change_answers_what_a_load_draws(client, browser, db, teds, name):
    """Rename and complete or reopen, from a row, the pane and a subtask's line: each answer is
    the page as fresh loads draw it, with no piece sent out of band; from two places, the same.
    A board's card changes nothing but its tick, so there the rest comes from the pane."""
    w, setup = teds, SETUPS[name]
    graph = setup.view.get("layout") == "graph"
    if graph:  # the walk's two tasks on the timeline, a week apart
        with db.write() as conn:
            tasks.update(conn, w.tasks[setup.row], {"due_date": "2026-12-08"})
            tasks.update(conn, w.tasks[setup.pane], {"due_date": "2026-12-15"})
    page = arrive(db, browser, w, setup)
    walk = Walk(page, db, client)
    row = w.tasks[setup.row]
    pane = w.tasks[setup.pane] if setup.pane else None
    before = re.findall(r'id="task-(\d+)"', page.load()[1])
    board = setup.view.get("layout") == "board"

    title = row_control(page, row, is_title)
    if graph:
        assert title is None and row_control(page, row, is_tick) is None, "a node with controls"
        assert 'class="graph__canvas"' in page.load()[1], "no graph drawn"
    elif board:
        assert title is None and row_control(page, row, is_tick), "the card isn't a card"
        rename(
            walk,
            "rename from the pane, beside the board",
            by_id(page.load()[2], f"detail-title-{pane}"),
            pane,
            f"Zz {tasks.get(db.read, pane)['title']}",
        )
    else:
        assert title is not None, "the walk's row has no title to edit"
        rename(walk, "rename from a row", title, row, f"Zz {tasks.get(db.read, row)['title']}")
    if "sort" in setup.view and not graph:  # a graph's nodes run by date, whatever the sort
        after = re.findall(r'id="task-(\d+)"', page.load()[1])
        assert after != before, "the rename didn't move the row under the sort"
    if pane is not None:
        named = f"Zz {tasks.get(db.read, pane)['title']}"
        rename(
            walk, "rename from the pane", by_id(page.load()[2], f"detail-title-{pane}"), pane, named
        )
        if (own := row_control(page, pane, is_title)) is not None:
            rename(walk, "rename again from its row", own, pane, named)
            walk.same("rename", "rename from the pane", "rename again from its row")

    ticked = graph or tick_and_untick(walk, "a row", lambda: row_control(page, row, is_tick), row)
    assert ticked, "the walk's row has no tick"
    if "completed" not in page.list_url and not graph:
        node = row_control(page, row, is_tick)
        press(walk, "complete it again", node, row)
        assert f'id="task-{row}"' not in walk.last["complete it again"], "a ticked row stayed"
        with db.write() as conn:
            tasks.set_done(conn, row, False)
    if pane is not None:
        find = lambda: pane_control(page, f"detail-done-{pane}")  # noqa: E731
        tick_and_untick(walk, "the pane", find, pane)
        if (own := row_control(page, pane, is_tick)) is not None:
            press(walk, "complete from the pane", find(), pane)
            press(walk, "complete again from its row", own, pane)
            walk.same("complete", "complete from the pane", "complete again from its row")
            with db.write() as conn:
                tasks.set_done(conn, pane, False)
        lines = [s["id"] for s in tasks.subtasks(db.read, pane)]
        line = next((s for s in lines if pane_control(page, f"subtask-{s}")), None)
        if line is not None:
            find = lambda: pane_control(page, f"subtask-{line}").find(is_tick)  # noqa: E731
            tick_and_untick(walk, "a subtask's line", find, line)

    set_values(walk, w, row, pane, board=board or graph)
    add_tasks(walk, w, pane)
    if graph:
        change_the_graph(walk, row, pane)
    if pane is not None:
        change_the_pane(walk, w, pane)
    assert not walk.failures, "\n\n".join(walk.failures)
    assert wanted(db, w, setup) <= set(walk.last), wanted(db, w, setup) - set(walk.last)


def wanted(db, w: SimpleNamespace, setup: Setup) -> set[str]:
    """The changes a setup's page offers, each of which the walk must have made."""
    want = {"rename from a row", "complete from a row"}
    if setup.view.get("layout") == "graph":
        want = {"set the date in the pane", "set another date in the pane", "drag a node"}
        want |= {"the same date from the pane", "drag into the tray", "drag out of the tray"}
        want |= {f"{what} a blocker in the pane" for what in ("add", "remove", "add back")}
        want |= {"trash a blocker", "restore a blocker"}
    elif setup.view.get("layout") == "board":
        want = {"rename from the pane, beside the board", "complete from a row"}
        want |= {"move where the list drags", "drop in another column"}
    elif "/p/" in setup.url(w):
        want |= {"set a value in a row", "toggle a multi select in a row", "add a task"}
        want |= {"add a subtask in the list"} if "expanded" in setup.view else set()
        want |= {"move where the list drags"} if "sort" not in setup.view else set()
    if setup.pane:
        want |= {f"{what} in the pane" for what in ("set a value", "toggle a multi select")}
        want |= {"rename from the pane", "complete from the pane", "add a subtask in the pane"}
        want |= {"attach a file", "restore a value from history", "trash", "restore"}
        if not tasks.get(db.read, w.tasks[setup.pane])["parent_id"]:  # a subtask's are its parent's
            want |= {"add a home", "remove a home"}
    return want


def is_input(node: Node) -> bool:
    return node.tag == "input" and "hx-post" in node.attrs


def picked(page: Page, pop: Node, option: int) -> tuple[str, dict[str, str]]:
    """An option's toggle in a multi select's picker, as the popover loads it into the page."""
    drawn = page.browser.get(pop.attrs["hx-get"], headers=HTMX)
    assert drawn.status_code == 200, drawn.text
    item = Tree(drawn.text).root.find(lambda n: n.attrs.get("value") == str(option))
    return item.attrs["hx-post"], {**pop.vals(), **item.vals()}


def set_values(
    walk: Walk, w: SimpleNamespace, row: int, pane: int | None, *, board: bool = False
) -> None:
    """A Venue typed and a Tags option toggled, in the row's cells where the list has columns
    and in the pane; then the pane's task from its row, the same value: the same answer. A
    board's card only shows its values."""
    page, venue, tags = walk.page, w.fields["venue"], w.fields["tags"]
    loud = fields.options(walk.db.read, tags)[0]["id"]
    cell = row_control(page, row, lambda n: n.attrs.get("id") == f"fv-row-{row}-{venue}")
    if board:
        assert cell is None or cell.find(is_input) is None, "a card offers a cell to edit"
        cell = None
    if cell is not None:
        node = inside(cell, is_input, "venue input")
        walk.change(
            "set a value in a row", node.attrs["hx-post"], {**node.vals(), "value": "Hall Z"}, row
        )
        pop = row_control(page, row, lambda n: n.attrs.get("id") == f"pop-row-{row}-{tags}")
        url, body = picked(page, pop, loud)
        walk.change("toggle a multi select in a row", url, body, row)
    if pane is None:
        return
    cell = pane_control(page, f"fv-pane-{pane}-{venue}")
    assert cell is not None, "the pane shows no Venue"
    node = inside(cell, is_input, "venue input")
    walk.change(
        "set a value in the pane", node.attrs["hx-post"], {**node.vals(), "value": "Hall Y"}, pane
    )
    own = row_control(page, pane, lambda n: n.attrs.get("id") == f"fv-row-{pane}-{venue}")
    if own is not None and not board:
        node = inside(own, is_input, "venue input")
        walk.change(
            "set it again in its row",
            node.attrs["hx-post"],
            {**node.vals(), "value": "Hall Y"},
            pane,
        )
        walk.same("set a value", "set a value in the pane", "set it again in its row")
    url, body = picked(page, pane_control(page, f"pop-pane-{pane}-{tags}"), loud)
    walk.change("toggle a multi select in the pane", url, body, pane)


def next_id(db) -> int:
    return db.read.execute("SELECT max(id) + 1 FROM task").fetchone()[0]


def add_tasks(walk: Walk, w: SimpleNamespace, pane: int | None) -> None:
    """A task from the list's add row (a project's section or lane, My Tasks' quick-add), a
    subtask from an open row's add row, one from the pane's, and a drag where the list drags."""
    page, db = walk.page, walk.db
    view = Tree(page.load()[1]).root
    form = view.find(
        lambda n: n.tag == "form" and classed("add-task")(n) and "data-add-subtask" not in n.attrs
    )
    if form is not None:
        walk.change(
            "add a task", form.attrs["hx-post"], form.form(title="Zz new task"), next_id(db)
        )
    form = view.find(lambda n: n.tag == "form" and "data-add-subtask" in n.attrs)
    if form is not None:
        walk.change(
            "add a subtask in the list",
            form.attrs["hx-post"],
            form.form(title="Zz new sub"),
            next_id(db),
        )
    if pane is not None:
        form = Tree(page.load()[2]).root.find(
            lambda n: n.tag == "form" and classed("add-task--sub")(n)
        )
        walk.change(
            "add a subtask in the pane",
            form.attrs["hx-post"],
            form.form(title="Zz pane sub"),
            next_id(db),
        )
    view = Tree(page.load()[1]).root
    rows = view.find(lambda n: "data-sortable-tasks" in n.attrs and len(items(n)) > 1)
    if rows is not None:
        moved, *rest = items(rows)
        dropped_on(walk, "move where the list drags", moved, rows, rest[-1])
    view = Tree(page.load()[1]).root
    lists = [n for n in view.walk() if "data-sortable-tasks" in n.attrs]
    there = next((n for n in lists[1:] if "data-drop-path" in n.attrs), None)
    there = there if there is not None and classed("board__cards")(there) else None
    if there is not None and items(lists[0]):
        dropped_on(walk, "drop in another column", items(lists[0])[0], there, None)


def dropped_on(walk: Walk, what: str, item: Node, target: Node, above: Node | None) -> None:
    """A drop of `item` into the drag list `target` under `above` (None: at its top), posted
    as cairn.js posts it, from what the list draws: its path and values, and the neighbours
    unless the list keeps no order of its own (`data-no-reorder`)."""
    task = int(item.attrs["data-task-id"])
    body = {**target.vals(), **json.loads(target.attrs["data-drop-values"])}
    if "data-no-reorder" not in target.attrs:
        body |= {"above": above.attrs["data-task-id"] if above else "", "below": ""}
        if above is None and items(target):
            body["below"] = items(target)[0].attrs["data-task-id"]
    walk.change(what, f"/t/{task}{target.attrs['data-drop-path']}", body, task)


def items(rows: Node) -> list[Node]:
    """A sortable list's items: its rows and branches, as Sortable sees them."""
    return [n for n in rows.children if "data-task-id" in n.attrs]


def change_the_graph(walk: Walk, row: int, pane: int) -> None:
    """What moves a graph's nodes and arrows, from the pane beside it: the task's due date set
    twice from its date field, its node dragged three days on (posting what the node draws, as
    cairn.js does) and that day set again from the pane, which draws the same page, then into
    its lane's tray (posting what the tray names) and out of it again; the row
    made one of its blockers, taken away and made one again, and that blocker trashed and
    restored, its arrow going and coming back."""
    page = walk.page
    for label, day in (("set the date", "2026-12-20"), ("set another date", "2026-12-02")):
        field = pane_control(page, f"due-{pane}")
        assert field is not None and field.attrs.get("name") == "due_date", "no date field"
        body = {**field.vals(), "due_date": day}
        walk.change(f"{label} in the pane", field.attrs["hx-post"], body, pane)
    drawn = Tree(page.load()[1]).root
    svg = drawn.find(lambda n: n.tag == "svg" and "data-day0" in n.attrs)
    node = drawn.find(lambda n: n.attrs.get("id") == f"task-{pane}")
    assert svg is not None and node is not None and "data-drag" in node.attrs, "no node to drag"
    x0, ppd = float(svg.attrs["data-x0"]), int(svg.attrs["data-ppd"])
    moved = math.floor((float(node.attrs["data-cx"]) + 3 * ppd - x0) / ppd)
    day = (date.fromisoformat(svg.attrs["data-day0"]) + timedelta(days=moved)).isoformat()
    body = {**svg.vals(), "due_date": day}
    dragged = walk.change("drag a node", f"/t/{pane}{svg.attrs['data-drop-path']}", body, pane)
    field = pane_control(page, f"due-{pane}")
    same = walk.change(
        "the same date from the pane",
        field.attrs["hx-post"],
        {**field.vals(), "due_date": day},
        pane,
    )
    assert dragged and same == dragged, "the pane's same date drew another graph"
    drawn = Tree(page.load()[1]).root
    nodes = drawn.find(
        lambda n: "data-lane" in n.attrs and n.find(lambda m: m.attrs.get("id") == f"task-{pane}")
    )
    band = drawn.find(lambda n: n.attrs.get("id") == f"band-{nodes.attrs['data-lane']}")
    tray = band.find(lambda n: "graph__tray" in n.attrs.get("class", "").split())
    body = {**tray.vals(), **json.loads(tray.attrs["data-drop-values"])}
    walk.change("drag into the tray", f"/t/{pane}{tray.attrs['data-drop-path']}", body, pane)
    assert tasks.get(walk.db.read, pane)["due_date"] is None, "the tray kept the date"
    body = {**svg.vals(), "due_date": day}
    walk.change("drag out of the tray", f"/t/{pane}{svg.attrs['data-drop-path']}", body, pane)
    arrow = f'id="dep-{row}-{pane}"'
    walk.change("add a blocker in the pane", f"/t/{pane}/blockers", {"blocker": str(row)}, pane)
    assert arrow in page.load()[1], "no arrow for the blocker added"
    walk.change("remove a blocker in the pane", f"/t/{pane}/blockers/{row}/remove", {}, pane)
    assert arrow not in page.load()[1], "the arrow stayed"
    walk.change(
        "add back a blocker in the pane", f"/t/{pane}/blockers", {"blocker": str(row)}, pane
    )
    walk.change("trash a blocker", f"/t/{row}/trash", {}, row)
    assert arrow not in page.load()[1], "an arrow from the trash"
    walk.change("restore a blocker", f"/t/{row}/restore", {}, row)
    assert arrow in page.load()[1], "the arrow didn't come back"


def change_the_pane(walk: Walk, w: SimpleNamespace, pane: int) -> None:
    """From the pane: a home added and removed, a file attached, a value put back from the
    history, the task trashed and restored."""
    page = walk.page
    drawn = Tree(page.load()[2]).root
    place = drawn.find(lambda n: n.tag == "select" and n.attrs.get("name") == "place")
    if place is not None:
        offered = place.find(lambda n: n.tag == "option" and n.attrs["value"].endswith(":"))
        assert offered is not None, "the homes picker offers no project"
        there = offered.attrs["value"].rstrip(":")
        body = {**place.vals(), "place": offered.attrs["value"]}
        walk.change("add a home", place.attrs["hx-post"], body, pane)
        drawn = Tree(page.load()[2]).root
        x = drawn.find(lambda n: n.attrs.get("hx-post") == f"/t/{pane}/homes/{there}/remove")
        assert x is not None, "no way to remove the home just added"
        press(walk, "remove a home", x, pane)
    else:
        assert tasks.get(walk.db.read, pane)["parent_id"], "a top-level pane with no homes picker"
    upload = inside(drawn, lambda n: n.tag == "form" and classed("att-upload")(n), "upload form")
    files = {"file": ("plan.txt", b"the plan", "text/plain")}
    walk.change("attach a file", upload.attrs["hx-post"], upload.form(), pane, files)
    restore = Tree(page.load()[2]).root.find(lambda n: "/history/" in n.attrs.get("hx-post", ""))
    assert restore is not None, "no history line to restore"
    press(walk, "restore a value from history", restore, pane)
    trash = Tree(page.load()[2]).root.find(lambda n: n.attrs.get("hx-post") == f"/t/{pane}/trash")
    press(walk, "trash", trash, pane)
    back = Tree(page.load()[2]).root.find(lambda n: n.attrs.get("hx-post") == f"/t/{pane}/restore")
    press(walk, "restore", back, pane)


def open_from(page: Page, link: Node) -> None:
    """Open a pane from a link the page draws, as htmx does: its URL pushed, its GET's query
    the link's `hx-vals` and its ancestors'."""
    page.location = link.attrs["hx-push-url"]
    get = link.attrs["hx-get"]
    page.pane_url = get + ("&" if "?" in get else "?") + urlencode(link.vals())


def test_the_rows_the_routing_sent_to_nowhere_are_drawn_as_a_load_draws(client, browser, db, teds):
    """The changes whose answers carried a row the page doesn't draw: ticking your subtask of
    your own hidden, completed task in My Tasks; unticking a hidden completed subtask's line
    in its parent's pane; renaming, from My Tasks, the pane of a task that isn't yours;
    setting a column's value in a subtask's pane while its parent's row is closed; restoring
    a subtask under its trashed parent, then renaming it, in a project's list and in My
    Tasks (its pane opened from its URL)."""
    w = teds
    t = w.tasks
    with db.write() as conn:
        tasks.update(conn, t["under_done"], {"assignee_id": w.people["ted"].id})
    page = arrive(db, browser, w, Setup(lambda w: "/", row="under_done"))
    walk = Walk(page, db, client)
    tick = row_control(page, t["under_done"], is_tick)
    press(walk, "tick a subtask of a hidden task", tick, t["under_done"])

    keep = Setup(conference, row="parent", pane="parent", view={"expanded": ("parent",)})
    page = arrive(db, browser, w, keep)
    walk.page = page
    line = pane_control(page, f"subtask-{t['done_sub']}").find(is_tick)
    assert line.vals()["done"] == "0"
    press(walk, "untick a hidden subtask's line", line, t["done_sub"])

    page = arrive(db, browser, w, Setup(lambda w: "/", row="lonely", pane="lonely"))
    walk.page = page
    own = t["lonely_open"]
    open_from(page, pane_control(page, f"subtask-{own}").find(classed("subtask__title")))
    rename(
        walk, "rename a pane in My Tasks", by_id(page.load()[2], f"detail-title-{own}"), own, "X"
    )

    page = arrive(db, browser, w, Setup(conference, row="stray", pane="parent"))
    walk.page = page
    open_from(page, pane_control(page, f"subtask-{t['child']}").find(classed("subtask__title")))
    cell = pane_control(page, f"fv-pane-{t['child']}-{w.fields['venue']}")
    node = inside(cell, is_input, "venue input")
    body = {**node.vals(), "value": "Hall Q"}
    walk.change("set a value in a closed parent's subtask", node.attrs["hx-post"], body, t["child"])

    sub = t["child_b"]
    for url, opened in ((conference(w), f"/t/{sub}"), ("/", f"/t/{sub}?mine=1")):
        with db.write() as conn:
            tasks.trash(conn, sub)
            tasks.trash(conn, t["parent"])
        page = arrive(db, browser, w, Setup(lambda w, url=url: url, row="stray"))
        page.location, page.pane_url = f"/t/{sub}", opened
        walk.page = page
        back = Tree(page.load()[2]).root.find(
            lambda n: n.attrs.get("hx-post") == f"/t/{sub}/restore"
        )
        press(walk, f"restore under the trash on {url}", back, sub)
        title = by_id(page.load()[2], f"detail-title-{sub}")
        rename(walk, f"rename under the trash on {url}", title, sub, f"Zz keynote {url}")
        with db.write() as conn:
            tasks.restore(conn, t["parent"])
    assert len(walk.last) == 8 and not walk.failures, "\n\n".join(walk.failures)


def test_a_change_beside_no_list_answers_the_pane_alone(client, browser, db, teds):
    """A task opened over a page with no list (Settings, from the search palette) answers with
    its pane alone; with no pane either, nothing."""
    w = teds
    sign_in(browser, "ted")
    stray = w.tasks["stray"]
    assert "data-list-url" not in browser.get("/settings", headers=HTMX).text
    done = by_id(browser.get(f"/t/{stray}", headers=HTMX).text, f"detail-done-{stray}")
    headers = {"cairn-pane": f"/t/{stray}"}
    answer = browser.post(done.attrs["hx-post"], done.vals(), htmx=True, headers=headers)
    assert answer.status_code == 200, answer.text
    assert answer.headers["hx-retarget"] == "#pane"
    assert answer.headers["hx-reswap"] == "morph:innerHTML" and "cairn-list" not in answer.headers
    pane = browser.get(f"/t/{stray}", headers=HTMX).text
    assert normalise(unmarked(answer.text, stray, None)) == normalise(pane)
    headers: dict[str, str] = {}
    answer = browser.post(f"/t/{stray}/complete", {"done": "0"}, htmx=True, headers=headers)
    assert answer.status_code == 204 and not answer.text


def test_a_list_the_viewer_cant_see_answers_the_pane_alone(client, browser, db, teds):
    """The change is written before the list is drawn, so a list the viewer can no longer see
    is never a 404: the pane comes back alone."""
    w = teds
    sign_in(browser, "ted")
    stray = w.tasks["stray"]
    headers = {
        "cairn-pane": f"/t/{stray}",
        "cairn-list": f"/p/{w.projects['budget']}",
    }
    answer = browser.post(f"/t/{stray}/complete", {"done": "1"}, htmx=True, headers=headers)
    assert answer.status_code == 200 and answer.headers["hx-retarget"] == "#pane"
    assert tasks.get(db.read, stray)["completed_at"]


def test_every_page_that_names_its_list_has_a_drawer(client, browser, db, teds):
    """Each template that draws `data-list-url` is a page `redraw` draws: a tick sent with the
    URL it draws answers with that page. A new one fails here until it has a drawer."""
    w = teds
    sign_in(browser, "ted")
    naming = {
        str(path.relative_to(TEMPLATES))
        for path in TEMPLATES.rglob("*.html")
        if "data-list-url=" in path.read_text()
    }
    urls = {
        "projects/list.html": conference(w),
        "mine/list.html": "/",
        "teams/team.html": f"/teams/{w.teams['stewards']}",
        "people/person.html": f"/people/{w.people['asa'].id}",
    }
    assert naming == set(urls)
    stray = w.tasks["stray"]
    for url in urls.values():
        listed = re.search(r'data-list-url="([^"]*)"', browser.get(url, headers=HTMX).text)[1]
        headers = {"cairn-list": listed}
        answer = browser.post(f"/t/{stray}/complete", {"done": "0"}, htmx=True, headers=headers)
        assert answer.headers.get("hx-retarget") == "#main", url
        assert answer.headers.get("cairn-list") == listed


def test_a_list_url_no_page_draws_is_an_error(client, browser, db, teds):
    w = teds
    sign_in(browser, "ted")
    headers = {"cairn-list": "/settings"}
    stray = w.tasks["stray"]
    answer = browser.post(f"/t/{stray}/complete", {"done": "1"}, htmx=True, headers=headers)
    assert answer.status_code == 500


# The redraw's cost --------------------------------------------------------------------------------

# Who ticks on each page: one who can, of the rows `more_rows` makes there.
TICKERS = {
    "project": "ted",
    "board": "ted",
    "graph": "ted",
    "team": "asa",
    "mine": "oz",
    "person": "oz",
}


def grow(db, w: SimpleNamespace, page: str, start: int, stop: int) -> None:
    """Rows `start` to `stop` of a page; a project's list, and its board, also gain open
    parents, each with two subtask rows that wait on other tasks, the first a milestone (the
    board draws the parents alone), and lanes (it is grouped by Venue, which `more_rows` sets
    per row)."""
    more_rows(db, w, page, start, stop)
    if page == "graph":  # and a lane, a dated row in it and an arrow into it, per ten rows
        with db.write() as conn:
            for k in range(start, stop, 10):
                lane = sections.create(conn, w.extra["rows"], f"Lane {k}")
                made = tasks.create(
                    conn,
                    title=f"Laned {k}",
                    created_by=w.people["owen"].id,
                    project_id=w.extra["rows"],
                    section_id=lane,
                )
                tasks.update(conn, made, {"due_date": "2026-11-20", "team_id": w.teams["crew"]})
                conn.execute(
                    "INSERT INTO dependency (task_id, blocker_id) VALUES (?, ?)",
                    (made, w.extra["previous"]),
                )  # late: the row it waits on is due after it
        return
    if page not in ("project", "board"):
        return
    owen, ted = w.people["owen"].id, w.people["ted"].id
    rows = w.extra["rows"]
    with db.write() as conn:
        parents = []
        for k in range(start, stop, 10):
            top = tasks.create(conn, title=f"Parent {k}", created_by=owen, project_id=rows)
            for n in range(2):
                kid = tasks.create(conn, title=f"Sub {k}.{n}", created_by=owen, parent_id=top)
                waits(conn, w, kid, k + n)
                if n == 0:
                    tasks.update(conn, kid, {"milestone": True})
            parents.append(top)
        opened = views.expanded(views.effective(conn, rows, ted))
        views.set_own(conn, rows, ted, "expanded", sorted({*opened, *parents}))
        views.set_own(conn, rows, ted, "group", f"field:{w.fields['venue']}")


@pytest.mark.parametrize("page", PAGES)
def test_a_redraw_spends_the_same_statements_for_20_rows_and_200(
    client,
    browser,
    db,
    counted,
    monkeypatch,
    page,
):
    """A tick's answer, its list and an open pane, costs the same statements, and the same
    statements of the rule, at 20 rows as at 200: one read of the view, one walk of subtask
    rows, one settled answer for every row. The number of projects is held. On the graph,
    whose nodes draw no tick, the change is a due date set from the pane, and its rows are
    dated and linked, late links and lanes growing with them."""
    w = counted
    viewer = TICKERS[page]
    url = PAGES[page][1](w) if page != "person" else f"/people/{w.people['oz'].id}"
    sign_in(browser, viewer)
    grow(db, w, page, 0, 20)
    drawn = browser.get(url, headers=HTMX).text
    pattern = (
        r'class="graph__node[^"]*" id="task-(\d+)"'
        if page == "graph"
        else (r'hx-post="/t/(\d+)/complete"')
    )
    ticked = [int(i) for i in re.findall(pattern, drawn)]
    assert len(ticked) >= 2, "nothing to tick"
    tick, pane = ticked[0], ticked[1]
    headers = {"cairn-pane": f"/t/{pane}", "cairn-list": url}
    if page == "graph":
        act, undo = (f"/t/{tick}", {"due_date": "2026-12-30"}), {"due_date": "2026-12-29"}
    else:
        act, undo = (f"/t/{tick}/complete", {"done": "1"}), {"done": "0"}

    def measure(rows: int) -> tuple[int, int]:
        with statements(db, monkeypatch) as seen:
            answer = browser.post(*act, htmx=True, headers=headers)
        assert answer.status_code == 200 and answer.headers["hx-retarget"] == "#main"
        assert len(re.findall(r'id="task-[0-9]+"', answer.text)) >= rows - 1
        if page == "graph":
            assert answer.text.count('class="graph__band') >= rows // 10
            assert 'class="graph__arrow is-late"' in answer.text
        browser.post(act[0], undo, htmx=True, headers=headers)
        return sum(s.rights for s in seen), len(seen)

    measure(20)  # once unmeasured: every reader opened
    at_20 = measure(20)
    grow(db, w, page, 20, 200)
    at_200 = measure(200)
    assert at_20[0] >= 1, "the rule was never asked"
    assert at_20 == at_200


def test_a_task_added_flashes_its_new_row_alone(client, browser, db, world):
    """The new row is marked for its motion (`is-fresh`), and no other row is."""
    url = conference(world)
    sign_in(browser, "uma")
    made = next_id(db)
    body = {"title": "Print the badges", "section": str(world.sections["program"])}
    answer = browser.post(f"{url}/tasks", body, htmx=True, headers={"cairn-list": url})
    assert answer.status_code == 200, answer.text
    fresh = re.findall(r'class="task-row[^"]*\bis-fresh\b[^"]*"\s+id="task-(\d+)"', answer.text)
    assert fresh == [str(made)]


def test_a_pane_the_viewer_cant_see_is_not_drawn(client, browser, db, world):
    """A change sent beside a pane on a task the viewer can't see (Tom, the private Budget's)
    redraws the list and leaves the pane empty: nothing of that task is drawn."""
    conf, hidden, owned = world.projects["conference"], world.tasks["hidden"], world.tasks["owned"]
    sign_in(browser, "tom")
    headers = {"cairn-list": f"/p/{conf}", "cairn-pane": f"/t/{hidden}"}
    answer = browser.post(f"/t/{owned}/complete", {"done": "1"}, htmx=True, headers=headers)
    assert answer.status_code == 200, answer.text
    _, view, pane = split_answer(answer.text)
    assert pane.strip() == "" and f'id="task-{owned}"' not in view
    assert "Budget" not in answer.text and f"task-{hidden}" not in answer.text
    assert answer.headers["cairn-pane"] == f"/t/{hidden}"


def htmx_load(browser, list_url: str, pane_url: str | None) -> tuple[str, str]:
    """A list's view and a pane, as htmx loads them."""
    got = browser.get(list_url, headers=HTMX).text
    view = re.fullmatch(r"\s*<title>(.*?)</title>(.*)<aside class=\"pane\".*", got, re.S)[2]
    return view, browser.get(pane_url, headers=HTMX).text if pane_url else ""


def test_a_redraw_offers_no_one_a_control_they_cant_use(client, browser, db, world):
    """Asa, the parent's assignee and no editor of the Conference: her redraw is her load,
    with no control she can't use, and her completed task leaves the list."""
    conf, parent, stray = world.projects["conference"], world.tasks["parent"], world.tasks["stray"]
    sign_in(browser, "asa")
    headers = {"cairn-list": f"/p/{conf}"}
    answer = browser.post(f"/t/{parent}/complete", {"done": "1"}, htmx=True, headers=headers)
    assert answer.status_code == 200, answer.text
    _, view, _ = split_answer(answer.text)
    loaded, _ = htmx_load(browser, f"/p/{conf}", None)
    assert normalise(unmarked(view, parent, None)) == normalise(loaded)
    assert f'id="task-{stray}"' in view and f'hx-post="/t/{stray}/complete"' not in view
    assert f'id="task-{parent}"' not in view


def test_completing_the_open_task_hides_its_row_and_keeps_its_pane(client, browser, db, world):
    conf, parent = world.projects["conference"], world.tasks["parent"]
    sign_in(browser, "asa")
    headers = {"cairn-list": f"/p/{conf}", "cairn-pane": f"/t/{parent}"}
    answer = browser.post(f"/t/{parent}/complete", {"done": "1"}, htmx=True, headers=headers)
    _, view, pane = split_answer(answer.text)
    assert f'id="task-{parent}"' not in view
    assert f'data-task-id="{parent}"' in pane and "is-checked" in pane
    loaded_view, loaded_pane = htmx_load(browser, f"/p/{conf}", f"/t/{parent}?p={conf}")
    assert normalise(unmarked(view, parent, parent)) == normalise(loaded_view)
    assert normalise(unmarked(pane, parent, parent)) == normalise(loaded_pane)
