"""A project's graph: the Graph switch kept per person and as the project's default, and the
timeline it draws, which is the list's tasks drawn a third way.

The nodes, their lanes and dates, and the arrows are held to an oracle computed from the
database alone (each task's home, its due date, the `dependency` rows), never to
`list_context`, which draws the list, the board and the graph, so a mistake it makes in all
three can't pass. Bo edits the Board project by name; Cy and Di only see it; Ada owns it.
"""

# The made-up people of tests/test_editing.py and the Board project of
# tests/test_group_view.py are fixtures, used here by name.
# ruff: noqa: F811

from __future__ import annotations

import html as markup
import math
import re
from dataclasses import dataclass, field
from datetime import date, timedelta
from html.parser import HTMLParser
from types import SimpleNamespace

import pytest

from cairn.db import activity, dependencies, projects, tasks, views
from cairn.db.activity import Actor
from cairn.web import filters
from tests.test_board_view import page_of, pick, post_view, switch, value_oracle
from tests.test_editing import db, main_part, people  # noqa: F401
from tests.test_group_view import board  # noqa: F401
from tests.test_projects import HTMX, on_list, sign_in
from tests.test_row_rights import statements, unsettled_asks


def is_graph(page: str) -> bool:
    return '<div class="graph" id="graph"' in page and '<div class="list"' not in page


# The setting --------------------------------------------------------------------------------


def test_the_switch_offers_list_board_and_graph_to_every_viewer(db, people, board, browser):
    for who in ("ada", "bo", "cy"):
        sign_in(browser, who)
        page = page_of(browser, board.project)
        assert not is_graph(page), who
        assert switch(page) == {"List": "true", "Board": "false", "Graph": "false"}, who
        graph = re.search(r'<button class="([^"]*)"[^>]*>Graph</button>', page, flags=re.S)
        assert graph and "layout-switch__graph" in graph[1].split(), who


def test_a_viewer_picks_the_graph_for_themselves_alone(db, people, board, browser):
    """Cy, who only sees the project, picks Graph: her page is the graph on her next load,
    Bo's and Di's stay the list, and nothing is written but her own view."""
    b = board
    _, _, cy, _ = people
    before = activity.of_project(db.read, b.project)
    sign_in(browser, "cy")
    page = pick(browser, b.project, layout="graph")
    assert is_graph(page)
    assert switch(page) == {"List": "false", "Board": "false", "Graph": "true"}
    assert views.effective(db.read, b.project, cy.id).values == {"layout": "graph"}
    assert views.default(db.read, b.project, "layout") is None
    assert activity.of_project(db.read, b.project) == before
    for who, sees in (("di", False), ("bo", False), ("cy", True)):
        sign_in(browser, who)
        assert is_graph(page_of(browser, b.project)) is sees, who
    page = pick(browser, b.project, layout="list")
    assert not is_graph(page) and switch(page)["List"] == "true"


def test_a_layout_that_isnt_one_is_still_refused(db, people, board, browser):
    _, _, cy, _ = people
    sign_in(browser, "cy")
    for bogus in ("Graph", "timeline"):
        got = post_view(browser, board.project, layout=bogus)
        assert got.status_code == 400
        assert got.text == f"layout: \"{bogus}\" isn't one of this list's layouts."
    assert views.effective(db.read, board.project, cy.id).values == {}


def test_an_editor_makes_the_graph_the_projects_view_and_reset_drops_ones_own(
    db, people, board, browser
):
    b = board
    _, _bo, cy, _ = people
    sign_in(browser, "bo")
    page = pick(browser, b.project, layout="graph")
    made = re.search(r'hx-post="/p/\d+/view/default" hx-vals=\'([^\']+)\'', page)
    assert made, "no default button"
    assert markup.unescape(made[1]) == '{"sort": "manual", "group": "none", "layout": "graph"}'
    got = post_view(browser, b.project, "/default", sort="manual", group="none", layout="graph")
    assert got.status_code == 200, got.text
    assert is_graph(main_part(got.text))
    logged = [
        (r["field"], r["before"], r["after"])
        for r in activity.of_project(db.read, b.project)
        if r["field"] in ("sort", "group", "layout")
    ]
    assert logged == [("layout", '"list"', '"graph"')]
    sign_in(browser, "cy")
    assert is_graph(page_of(browser, b.project))
    page = pick(browser, b.project, layout="board")
    assert not is_graph(page) and "Reset to the project" in page
    got = post_view(browser, b.project, "/reset")
    assert got.status_code == 200 and is_graph(main_part(got.text))
    assert views.effective(db.read, b.project, cy.id).own == frozenset()


def test_only_an_editor_makes_the_graph_the_projects_view(db, people, board, browser):
    sign_in(browser, "cy")
    before = list(db.read.iterdump())
    got = post_view(browser, board.project, "/default", layout="graph")
    assert got.status_code == 403
    assert got.text == "Only this project's editors can change its default view."
    assert list(db.read.iterdump()) == before


# The timeline --------------------------------------------------------------------------------

TODAY = date(2026, 12, 3)
SVG_TAGS = {
    "svg", "defs", "marker", "clippath", "g", "a", "rect", "circle", "line", "path", "text",
    "title",
}  # fmt: skip


@pytest.fixture(autouse=True)
def fixed_today(monkeypatch):
    monkeypatch.setattr(filters, "today", lambda: TODAY)


@dataclass
class Node:
    lane: str
    cx: float
    due: str
    name: str
    classes: list[str]
    drag: bool


@dataclass
class Drawn:
    """The graph's SVG as the browser's parser reads it: its scale, nodes and arrows, the
    lanes' order and every tag inside the <svg>."""

    scale: dict[str, str] = field(default_factory=dict)
    nodes: dict[int, Node] = field(default_factory=dict)
    order: list[int] = field(default_factory=list)
    arrows: dict[tuple[int, int], list[str]] = field(default_factory=dict)
    arrow_names: dict[tuple[int, int], str] = field(default_factory=dict)
    lanes: list[str] = field(default_factory=list)
    lane_names: dict[str, tuple[str, str]] = field(default_factory=dict)
    tags: set[str] = field(default_factory=set)

    def day(self, node: Node) -> date | None:
        """The day a node's glyph sits on, by the client's own snap; None in the tray."""
        x0, ppd = float(self.scale["data-x0"]), float(self.scale["data-ppd"])
        if node.cx < x0:
            return None
        return date.fromisoformat(self.scale["data-day0"]) + timedelta(
            days=math.floor((node.cx - x0) / ppd)
        )


class _Reader(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.out = Drawn()
        self.depth = 0  # inside the <svg>
        self.groups: list[str | None] = []
        self.node: int | None = None
        self.text: list[str] | None = None
        self.band: str | None = None

    def handle_starttag(self, tag, attrs):
        a = {k: v or "" for k, v in attrs}
        if tag == "svg" and "data-x0" in a:
            self.out.scale, self.depth = a, 1
            return
        if not self.depth:
            return
        self.depth += 1
        self.out.tags.add(tag)
        classes = a.get("class", "").split()
        if tag == "g":
            self.groups.append(a.get("data-lane"))
            if "graph__band" in classes:
                self.out.lanes.append(a["id"].removeprefix("band-"))
            if "graph__label" in classes:
                self.band = a["data-lane"]
            if "graph__node" in classes:
                self.node = int(a["id"].removeprefix("task-"))
                lane = next(g for g in reversed(self.groups) if g)
                self.out.order.append(self.node)
                self.out.nodes[self.node] = Node(
                    lane, float(a["data-cx"]), a["data-due"], "", classes, "data-drag" in a
                )
        elif tag == "a" and self.node is not None:
            self.out.nodes[self.node].name = a["aria-label"]
        elif tag == "path" and a.get("id", "").startswith("dep-"):
            _, b, t = a["id"].split("-")
            self.out.arrows[(int(b), int(t))] = classes
            self.out.arrow_names[(int(b), int(t))] = a["aria-label"]
        elif tag == "text" and "graph__lane-name" in classes:
            self.text = []

    def handle_endtag(self, tag):
        if not self.depth:
            return
        self.depth -= 1
        if tag == "g" and self.groups and self.groups.pop() is None and self.node is not None:
            self.node = None
        if tag == "text" and self.text is not None:
            full, *_ = [*self.text, ""]
            self.out.lane_names[self.band] = (full, "".join(self.text[1:]).strip())
            self.text = None

    def handle_data(self, data):
        if self.text is not None:
            self.text.append(data)


def read_graph(page: str) -> Drawn:
    reader = _Reader()
    reader.feed(page)
    assert reader.out.scale, "no graph drawn"
    return reader.out


def graph_oracle(db, project: int, *, completed: bool = False):
    """The nodes (each lane and due date), the lanes in order, and the arrows with whether
    each is late, from the database alone."""
    found = db.read.execute(
        "SELECT t.id, t.due_date, t.due_time, t.completed_at, h.section_id"
        "  FROM task_home h JOIN task t ON t.id = h.task_id"
        " WHERE h.project_id = ? AND t.parent_id IS NULL AND t.deleted_at IS NULL"
        "   AND (? OR t.completed_at IS NULL)",
        (project, int(completed)),
    ).fetchall()
    nodes = {r["id"]: (f"s-{r['section_id'] or 'none'}", r["due_date"] or "") for r in found}
    homes = db.read.execute(
        "SELECT id FROM section WHERE project_id = ? ORDER BY position", (project,)
    ).fetchall()
    lanes = [f"s-{s['id']}" for s in homes]
    if any(r["section_id"] is None for r in found) or not lanes:
        lanes.insert(0, "s-none")
    row = {r["id"]: r for r in found}

    def late(b, t) -> bool:
        b, t = row[b], row[t]
        if b["completed_at"] or not (b["due_date"] and t["due_date"]):
            return False
        if b["due_date"] != t["due_date"]:
            return b["due_date"] > t["due_date"]
        return bool(b["due_time"] and t["due_time"] and b["due_time"] > t["due_time"])

    edges = db.read.execute("SELECT blocker_id, task_id FROM dependency").fetchall()
    arrows = {(b, t): late(b, t) for b, t in edges if b in nodes and t in nodes}
    return nodes, lanes, arrows


def drawn_like_oracle(db, page: str, project: int, *, completed: bool = False) -> Drawn:
    got = read_graph(page)
    nodes, lanes, arrows = graph_oracle(db, project, completed=completed)
    assert got.lanes == lanes
    assert {i: (n.lane, n.due) for i, n in got.nodes.items()} == nodes
    for task_id, node in got.nodes.items():
        due = got.day(node)
        assert (due.isoformat() if due else "") == node.due, task_id
    assert {k: "is-late" in v for k, v in got.arrows.items()} == arrows
    assert got.tags <= SVG_TAGS, got.tags - SVG_TAGS
    return got


@pytest.fixture
def linked(db, people, board):
    """The Board project with a timeline's worth of links: a forward arrow, a late one, one
    into the tray, a milestone waiting on two tasks, a completed blocker, a subtask, a task in
    Ada's private project and one in another public project blocking tasks here (counted,
    never drawn), and a task homed here and there."""
    ada, _, _, _ = people
    i = board.ids
    with db.write() as conn:
        elsewhere = projects.create(
            conn, owner_id=ada.id, name="Elsewhere", colour="sky", visibility="public"
        )
        secret = projects.create(
            conn, owner_id=ada.id, name="Secret", colour="rose", visibility="private"
        )
        sub = tasks.create(
            conn, title="Draft the text", created_by=ada.id, parent_id=i["Write the call"]
        )
        hidden = tasks.create(conn, title="Ada's note", created_by=ada.id, project_id=secret)
        away = tasks.create(conn, title="Over there", created_by=ada.id, project_id=elsewhere)
        done = tasks.create(
            conn, title="Done deal", created_by=ada.id, project_id=board.project,
            section_id=board.where["Program"],
        )  # fmt: skip
        tasks.update(conn, done, {"due_date": "2026-12-05"})
        tasks.set_done(conn, done, True)
        tasks.update(conn, i["Sign the lease"], {"milestone": True})
        tasks.add_home(conn, i["Sign the lease"], elsewhere)
        for waiter, blocker in (
            ("Find chairs", i["Loose end"]),  # forward
            ("Write the call", i["Old idea"]),  # late
            ("Book the keynote", i["Write the call"]),  # into the tray
            ("Sign the lease", i["Find chairs"]),  # the milestone's
            ("Sign the lease", i["Print the schedule"]),
            ("Sign the lease", done),  # a completed blocker
            ("Loose end", sub),  # a subtask: counted, no arrow
            ("Print the schedule", hidden),  # private: counted for Ada alone
            ("Write the call", away),  # another project: counted, no arrow
        ):
            dependencies.add(conn, Actor(ada.id), i[waiter], blocker)
    return SimpleNamespace(done=done, sub=sub, hidden=hidden, away=away, elsewhere=elsewhere)


def on_graph(browser, project: int, who: str, query: str = "", **view: str) -> str:
    sign_in(browser, who)
    pick(browser, project, layout="graph", **view)
    return page_of(browser, project, query)


@pytest.mark.parametrize(
    ("sort", "completed"), [("manual", False), ("due:asc", False), ("title:desc", True)]
)
def test_the_nodes_and_arrows_are_the_databases(
    db, people, board, linked, browser, sort, completed
):
    page = on_graph(browser, board.project, "cy", "?completed=1" if completed else "", sort=sort)
    got = drawn_like_oracle(db, page, board.project, completed=completed)
    assert (linked.done, board.ids["Sign the lease"]) in got.arrows or not completed
    assert linked.done in got.nodes or not completed
    i = board.ids
    assert got.arrows[(i["Old idea"], i["Write the call"])] == ["graph__arrow", "is-late"]
    assert got.nodes[i["Book the keynote"]].cx < float(got.scale["data-x0"])


def test_nodes_come_lane_by_lane_by_date(db, people, board, linked, browser):
    got = read_graph(on_graph(browser, board.project, "cy"))
    lanes = [got.nodes[i].lane for i in got.order]
    assert lanes == sorted(lanes, key=got.lanes.index)
    for lane in got.lanes:
        mine = [got.nodes[i] for i in got.order if got.nodes[i].lane == lane]
        tray = [n for n in mine if not n.due]
        assert mine[: len(tray)] == tray
        assert [n.due for n in mine[len(tray) :]] == sorted(n.due for n in mine[len(tray) :])


def test_a_blocker_out_of_sight_counts_only_for_those_who_see_it(
    db, people, board, linked, browser
):
    """The private blocker is never drawn; Ada's mark counts it, Cy's doesn't. The subtask and
    the other project's task count for both, and draw no arrow."""
    i = board.ids
    for who, printing in (("ada", 1), ("cy", 0)):
        got = read_graph(on_graph(browser, board.project, who))
        assert ", blocked by 1 open task" in got.nodes[i["Loose end"]].name, who
        named = got.nodes[i["Print the schedule"]].name
        assert ("blocked by" in named) is bool(printing), (who, named)
        assert ", blocked by 2 open tasks" in got.nodes[i["Write the call"]].name, who
        ends = {e for pair in got.arrows for e in pair}
        assert not {linked.hidden, linked.sub, linked.away} & ends


def test_a_node_is_named_and_opens_its_task(db, people, board, linked, browser):
    i = board.ids
    page = on_graph(browser, board.project, "cy", "?completed=1")
    got = read_graph(page)
    assert got.nodes[i["Loose end"]].name == (
        "Loose end, due Dec 1, overdue, Bo Example, open, blocked by 1 open task"
    )
    assert got.nodes[i["Book the keynote"]].name == (
        "Book the keynote, no due date, unassigned, open, blocked by 1 open task"
    )
    assert got.nodes[i["Sign the lease"]].name == (
        "Milestone: Sign the lease, due Dec 20, Bo Example, open, 1 of 3 done"
    )
    assert got.nodes[linked.done].name == "Done deal, due Saturday, unassigned, done"
    assert "is-done" in got.nodes[linked.done].classes
    assert got.arrow_names[(i["Old idea"], i["Write the call"])] == (
        "Old idea is due after Write the call, which waits on it"
    )
    assert got.arrow_names[(i["Loose end"], i["Find chairs"])] == "Loose end blocks Find chairs"
    opener = re.search(rf'<g [^>]*id="task-{i["Loose end"]}".*?<a ([^>]*)>', page, flags=re.S)
    assert f'hx-get="/t/{i["Loose end"]}"' in opener[1] and 'hx-target="#pane"' in opener[1]
    overdue = re.search(
        rf'id="task-{i["Loose end"]}".*?<text class="graph__due is-overdue"[^>]*>([^<]+)<',
        page,
        flags=re.S,
    )
    assert overdue and overdue[1] == "Dec 1"
    got = browser.get(f"/t/{i['Loose end']}", headers=HTMX)
    assert got.status_code == 200 and "Loose end" in got.text


def test_a_task_whose_blockers_are_all_done_shows_no_blocked_mark(db, people, board, browser):
    """An open task, not a milestone, waiting only on done tasks: no blocked mark after its
    title and no "blocked by" in its name; one open blocker more, and both show."""
    ada, _, _, _ = people
    i = board.ids
    with db.write() as conn:
        done = [
            tasks.create(conn, title=f"Finished {n}", created_by=ada.id, project_id=board.project)
            for n in (1, 2)
        ]
        for blocker in done:
            tasks.set_done(conn, blocker, True)
            dependencies.add(conn, Actor(ada.id), i["Find chairs"], blocker)

    def drawn(page: str) -> str:
        found = re.search(rf'<g [^>]*id="task-{i["Find chairs"]}".*?</g>', page, flags=re.S)
        assert found
        return found[0]

    page = on_graph(browser, board.project, "cy")
    named = read_graph(page).nodes[i["Find chairs"]].name
    assert "blocked by" not in named and named.endswith(", open"), named
    assert "graph__blocked" not in drawn(page) and "graph__count" not in drawn(page)
    with db.write() as conn:
        dependencies.add(conn, Actor(ada.id), i["Find chairs"], i["Loose end"])
    page = page_of(browser, board.project)
    assert read_graph(page).nodes[i["Find chairs"]].name.endswith(", blocked by 1 open task")
    assert "graph__blocked" in drawn(page)


def test_a_done_task_with_an_open_blocker_shows_no_blocked_mark(db, people, board, browser):
    """Show completed on: a done task still waiting on an open one draws as done, with no
    blocked mark after its title and no "blocked by" in its name."""
    ada, _, _, _ = people
    i = board.ids
    with db.write() as conn:
        dependencies.add(conn, Actor(ada.id), i["Find chairs"], i["Loose end"])
        tasks.set_done(conn, i["Find chairs"], True)
    page = on_graph(browser, board.project, "cy", "?completed=1")
    named = read_graph(page).nodes[i["Find chairs"]].name
    assert "blocked by" not in named and named.endswith(", done"), named
    found = re.search(rf'<g [^>]*id="task-{i["Find chairs"]}".*?</g>', page, flags=re.S)
    assert found and "is-done" in found[0] and "graph__blocked" not in found[0]


def test_a_task_homed_here_and_elsewhere_draws_once_in_this_projects_lane(
    db, people, board, linked, browser
):
    got = read_graph(on_graph(browser, board.project, "cy"))
    assert got.nodes[board.ids["Sign the lease"]].lane == f"s-{board.where['Venue']}"
    there = read_graph(on_graph(browser, linked.elsewhere, "cy"))
    assert set(there.nodes) == {board.ids["Sign the lease"], linked.away}
    assert there.lanes == ["s-none"]


def test_a_long_lane_name_is_cut_with_its_full_name_in_its_title(db, people, board, browser):
    name = "A section with a much longer name than fits"
    with db.write() as conn:
        conn.execute("UPDATE section SET name = ? WHERE id = ?", (name, board.where["Later"]))
    got = read_graph(on_graph(browser, board.project, "cy"))
    full, shown = got.lane_names[f"s-{board.where['Later']}"]
    assert full == name and shown.endswith("…") and len(shown) < len(name)
    assert got.lane_names[f"s-{board.where['Venue']}"] == ("Venue", "Venue")


def test_an_empty_project_draws_one_lane_and_points_to_the_list(db, people, browser):
    ada, _, _, _ = people
    with db.write() as conn:
        empty = projects.create(conn, owner_id=ada.id, name="Empty", visibility="public")
    page = on_graph(browser, empty, "ada")
    got = read_graph(page)
    assert got.lanes == ["s-none"] and not got.nodes
    assert "Tasks added in List show here" in page


def test_the_phone_note_switches_back_to_the_list(db, people, board, browser):
    page = on_graph(browser, board.project, "di")
    note = re.search(r'<p class="graph-note">(.*?)</p>', page, flags=re.S)
    assert note and "needs a wider screen" in note[1]
    assert re.search(r'hx-post="/p/\d+/view" hx-vals=\'\{"layout": "list"\}\'', note[1])
    assert "Graph" in note[1]


# What it costs ------------------------------------------------------------------------------


@pytest.mark.parametrize("viewer", ["bo", "di"])
def test_the_graph_spends_no_more_than_the_list(
    client, db, people, board, linked, browser, monkeypatch, viewer
):
    """For one person and one view, the graph's page asks the rule as often as the list's and
    spends no more statements, its arrows included; fewer while the list has a subtask open,
    since the graph walks none. Every answer it reads was settled before it rendered."""
    b = board
    sign_in(browser, viewer)
    who = db.read.execute("SELECT id FROM user WHERE username = ?", (viewer,)).fetchone()[0]

    def measure(layout: str) -> tuple[int, int]:
        pick(browser, b.project, layout=layout)
        page_of(browser, b.project)  # once unmeasured: every reader opened
        with unsettled_asks(client) as missed, statements(db, monkeypatch) as seen:
            got = browser.get(f"/p/{b.project}", headers=HTMX)
        assert got.status_code == 200 and not missed, missed
        return sum(s.rights for s in seen), len(seen)

    listed, graphed = measure("list"), measure("graph")
    assert listed[0] >= 1, "the rule was never asked"
    assert graphed == listed, (graphed, listed)
    with db.write() as conn:
        views.set_own(conn, b.project, who, "expanded", [b.ids["Write the call"]])
    listed, graphed = measure("list"), measure("graph")
    assert graphed[0] == listed[0] and graphed[1] < listed[1], (graphed, listed)


# The drag -----------------------------------------------------------------------------------


def dragged(browser, project: int, task: int, day: date | None):
    """What cairn.js posts when a node is dropped on a day: the canvas's path (none: the
    task's own) and the day, from the page showing the graph."""
    return browser.post(
        f"/t/{task}",
        {"p": str(project), "due_date": day.isoformat() if day else ""},
        htmx=True,
        headers=on_list(f"/p/{project}"),
    )


def logged(db, task: int, key: str = "due_date") -> list[tuple]:
    return [
        (r["field"], r["before"], r["after"])
        for r in db.read.execute(
            "SELECT * FROM activity WHERE target_kind = 'task' AND target_id = ? AND field = ?"
            " ORDER BY id",
            (task, key),
        )
    ]


def test_a_drag_sets_the_date_as_the_panes_date_field_does(db, people, board, browser):
    """Bo drags Write the call three days on: the task holds the day, keeps its due time, and
    logs the one row the pane's date field writes on a twin; the graph redrawn puts the node's
    glyph on that day, by the client's own snap."""
    b = board
    card = b.ids["Write the call"]
    with db.write() as conn:
        tasks.update(conn, card, {"due_time": "09:30"})
        twin = tasks.create(conn, title="Twin", created_by=b.who["bo"], project_id=b.project)
        tasks.update(conn, twin, {"due_date": "2026-12-11", "due_time": "09:30"})
    page = on_graph(browser, b.project, "bo")
    assert read_graph(page).nodes[card].drag
    to = date(2026, 12, 14)
    got = dragged(browser, b.project, card, to)
    assert got.status_code == 200, got.text
    held = tasks.get(db.read, card)
    assert (held["due_date"], held["due_time"]) == ("2026-12-14", "09:30")
    drawn = read_graph(main_part(got.text))
    assert drawn.day(drawn.nodes[card]) == to
    pane = browser.post(
        f"/t/{twin}", {"due_date": "2026-12-14"}, htmx=True, headers=on_list(f"/p/{b.project}")
    )
    assert pane.status_code == 200, pane.text
    assert logged(db, card) == logged(db, twin) == [("due_date", '"2026-12-11"', '"2026-12-14"')]


def test_who_drags_a_node(db, people, board, linked, browser):
    """Bo, an editor, drags every node, a completed one and one in the tray too; Cy, who holds only
    the call, drags it alone; Di drags none, and a drop she forces is refused, naming the rule,
    and changes nothing."""
    b = board
    page = on_graph(browser, b.project, "bo", "?completed=1")
    nodes = read_graph(page).nodes
    assert all(n.drag for n in nodes.values())
    assert nodes[linked.done].drag
    got = dragged(browser, b.project, linked.done, date(2026, 12, 6))
    assert got.status_code == 200 and tasks.get(db.read, linked.done)["due_date"] == "2026-12-06"
    page = on_graph(browser, b.project, "cy")
    assert [i for i, n in read_graph(page).nodes.items() if n.drag] == [b.ids["Write the call"]]
    page = on_graph(browser, b.project, "di")
    assert "data-drag" not in page
    before = list(db.read.iterdump())
    got = dragged(browser, b.project, b.ids["Find chairs"], date(2026, 12, 9))
    assert got.status_code == 403
    assert got.text.startswith("Only the assignee, the owning team and the project's editors")
    assert list(db.read.iterdump()) == before


# Lanes by the view's grouping ---------------------------------------------------------------


def value_lanes_oracle(db, b, by: str) -> list[tuple[str, list[int]]]:
    """A grouped graph's lanes and their tasks from the database alone: by Stage, the board's
    columns (every live option in order, an archived one only while held); by assignee or
    owning team, each value held, by name; "No value" last, always."""
    if by == "stage":
        return [
            (c.removeprefix("board-"), ids) for c, ids in value_oracle(db, b, b.stage, "option")
        ]
    column, table, name = {
        "assignee": ("assignee_id", "user", "display_name"),
        "team": ("team_id", "team", "name"),
    }[by]
    nodes, _, _ = graph_oracle(db, b.project)
    held = {
        i: db.read.execute(f"SELECT {column} FROM task WHERE id = ?", (i,)).fetchone()[0]
        for i in nodes
    }
    named = {r[0]: r[1] for r in db.read.execute(f"SELECT id, {name} FROM {table}")}
    known = sorted({v for v in held.values() if v}, key=lambda v: (named[v].casefold(), v))
    return [(f"{by}-{v or 'none'}", [i for i in nodes if held[i] == v]) for v in [*known, None]]


@pytest.mark.parametrize("by", ["stage", "assignee", "team"])
def test_a_grouped_graph_draws_a_lane_per_value(db, people, board, linked, browser, by):
    """Grouped, the lanes are the values across every section, as the board's columns are,
    "No value" last; each node in its value's lane at its due date, the arrows unchanged, a
    lane's header named as its value with a swatch of its colour."""
    b = board
    group = f"field:{b.stage}" if by == "stage" else by
    page = on_graph(browser, b.project, "bo", group=group)
    got = read_graph(page)
    want = value_lanes_oracle(db, b, by)
    nodes, _, arrows = graph_oracle(db, b.project)
    assert got.lanes == [lane for lane, _ in want]
    assert {i: n.lane for i, n in got.nodes.items()} == {i: k for k, ids in want for i in ids}
    assert {i: n.due for i, n in got.nodes.items()} == {i: due for i, (_, due) in nodes.items()}
    assert {k: "is-late" in v for k, v in got.arrows.items()} == arrows
    assert got.lane_names[want[-1][0]][0] == "No value"
    swatches = re.findall(r'class="graph__swatch( is-none| c-[a-z]+)"', page)
    assert len(swatches) == len(want) and swatches[-1] == " is-none"
    if by == "stage":
        stage = {o: f"field-{b.stage}-{i}" for o, i in b.options.items()}
        assert got.lane_names[stage["Review"]][0] == "Review"
        assert got.tags <= SVG_TAGS


@pytest.mark.parametrize("by", ["assignee", "team"])
def test_a_drag_in_a_value_lane_sets_the_date_alone(db, people, board, browser, by):
    """On a graph by assignee or owning team, Cy, who holds only the call, drags it to another
    day: the task keeps its assignee, its team and its lane, and the one row logged is the
    date's."""
    b = board
    card = b.ids["Write the call"]
    page = on_graph(browser, b.project, "cy", group=by)
    lane = read_graph(page).nodes[card].lane
    assert [i for i, n in read_graph(page).nodes.items() if n.drag] == [card]
    before = dict(tasks.get(db.read, card))
    logged_before = db.read.execute("SELECT coalesce(max(id), 0) FROM activity").fetchone()[0]
    got = dragged(browser, b.project, card, date(2026, 12, 15))
    assert got.status_code == 200, got.text
    after = dict(tasks.get(db.read, card))
    assert {k for k in before if before[k] != after[k]} <= {"due_date", "updated_at"}
    assert after["due_date"] == "2026-12-15"
    rows = db.read.execute(
        "SELECT field FROM activity WHERE id > ? AND target_kind = 'task'", (logged_before,)
    ).fetchall()
    assert [r["field"] for r in rows] == ["due_date"]
    assert read_graph(main_part(got.text)).nodes[card].lane == lane


# The tray -----------------------------------------------------------------------------------


def test_a_drag_into_the_tray_clears_the_date_and_out_of_it_sets_one(db, people, board, browser):
    """Each lane's tray names what a drop on it sends, no date; an undated node drags too. Bo
    drags Write the call into the tray: the task loses its date and its due time, with the rows
    the pane's date field writes clearing a twin's; dragged out onto the axis, it takes the day
    it lands on, and the graph draws it there."""
    b = board
    card = b.ids["Write the call"]
    with db.write() as conn:
        tasks.update(conn, card, {"due_time": "09:30"})
        twin = tasks.create(conn, title="Twin", created_by=b.who["bo"], project_id=b.project)
        tasks.update(conn, twin, {"due_date": "2026-12-11", "due_time": "09:30"})
    page = on_graph(browser, b.project, "bo")
    trays = re.findall(r'<rect class="graph__tray"[^>]*>', page)
    assert trays and all(
        'data-drop-path=""' in t and 'data-drop-values=\'{"due_date": ""}\'' in t for t in trays
    )
    drawn = read_graph(page)
    assert (
        drawn.nodes[b.ids["Book the keynote"]].drag
        and not drawn.nodes[b.ids["Book the keynote"]].due
    )
    got = dragged(browser, b.project, card, None)
    assert got.status_code == 200, got.text
    held = tasks.get(db.read, card)
    assert (held["due_date"], held["due_time"]) == (None, None)
    drawn = read_graph(main_part(got.text))
    assert drawn.day(drawn.nodes[card]) is None
    pane = browser.post(
        f"/t/{twin}", {"due_date": ""}, htmx=True, headers=on_list(f"/p/{b.project}")
    )
    assert pane.status_code == 200, pane.text
    for key in ("due_date", "due_time"):
        assert logged(db, card, key) == logged(db, twin, key) and logged(db, card, key), key
    got = dragged(browser, b.project, card, date(2026, 12, 9))
    assert got.status_code == 200, got.text
    assert tasks.get(db.read, card)["due_date"] == "2026-12-09"
    drawn = read_graph(main_part(got.text))
    assert drawn.day(drawn.nodes[card]) == date(2026, 12, 9)
