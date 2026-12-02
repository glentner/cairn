"""Subtasks that open in a project's list.

A task with live subtasks has a chevron in a project's list; opening it draws its subtasks
beneath it as full rows, to any depth, each asking the editing rule for itself, in the view's
order and following "Show completed". Which rows a person has open is kept on the server, per
person and per project. A page or an expansion spends the same statements however many rows
it draws.

Built on the rights matrix of `tests/test_row_html.py` (`matrix`), with a `tree` of more
subtasks added here; the statement spy and its counted world come from
`tests/test_row_rights.py`.
"""

from __future__ import annotations

import re
from html.parser import HTMLParser
from types import SimpleNamespace

import pytest

from cairn.db import editing, fields, tasks, views
from cairn.db.editing import Action
from cairn.web import filters
from cairn.web.routes import mine as mine_routes
from tests.test_projects import HTMX, sign_in
from tests.test_row_html import MISSING, TODAY, matrix
from tests.test_row_rights import counted as counted_world  # noqa: F401 (a fixture, by this name)
from tests.test_row_rights import statements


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
def tree(db, world):
    """The matrix, with more subtasks.

    Under `parent` (Asa's; its `child` is Ivy's, due 1 July): `child_b` (due 20 June),
    `child_c` (no due date), `child_d` (due 25 June), `done_sub` (completed) and `binned_sub`
    (trashed). `done_top`, completed, with an open `under_done`. `lonely`, whose only subtask
    is trashed. `garden_top` and its `garden_sub`, in the Garden only. Venue and Stage values
    on `child` and `leaf_t`.
    """
    w = world
    t = w.tasks
    owen = w.people["owen"].id
    conference = w.projects["conference"]
    program = w.sections["program"]
    with db.write() as conn:

        def sub(title: str, parent: int, **changes: str) -> int:
            made = tasks.create(conn, title=title, created_by=owen, parent_id=parent)
            if changes:
                tasks.update(conn, made, changes)
            return made

        def top(title: str, project: int, section: int | None = None) -> int:
            return tasks.create(
                conn, title=title, created_by=owen, project_id=project, section_id=section
            )

        t["child_b"] = sub("Book the keynote", t["parent"], due_date="2026-06-20")
        t["child_c"] = sub("Write the welcome", t["parent"])
        t["child_d"] = sub("Order the coffee", t["parent"], due_date="2026-06-25")
        t["done_sub"] = sub("Reserve the room", t["parent"])
        tasks.set_done(conn, t["done_sub"], True)
        t["binned_sub"] = sub("Drop the raffle", t["parent"])
        tasks.trash(conn, t["binned_sub"])
        t["done_top"] = top("Send the invites", conference, program)
        tasks.set_done(conn, t["done_top"], True)
        t["under_done"] = sub("Check the list", t["done_top"])
        t["lonely"] = top("Fix the sign", conference, program)
        t["lonely_sub"] = sub("Find a pen", t["lonely"])
        tasks.trash(conn, t["lonely_sub"])
        t["garden_top"] = top("Water the beds", w.projects["garden"])
        t["garden_sub"] = sub("Fill the can", t["garden_top"])
        stage = fields.get(conn, w.fields["stage"])
        fields.set_value(conn, t["child"], fields.get(conn, w.fields["venue"]), "Room 2")
        fields.set_value(conn, t["leaf_t"], stage, str(fields.options(conn, stage.id)[0]["id"]))
    return w


@pytest.fixture
def volunteers(counted_world):  # noqa: F811 (the imported fixture, asked for by name)
    """The rights tests' counted world: the matrix, with the Volunteers list (two sections,
    the Venue and Stage columns; Ted edits it), for rows by the dozen."""
    return counted_world


# Reading the list -------------------------------------------------------------------------------

VOID = {"area", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "wbr"}


class Outline(HTMLParser):
    """Every element with an id: its attributes, and the ids inside it, in document order."""

    def __init__(self, html: str) -> None:
        super().__init__(convert_charrefs=True)
        self.order: list[str] = []
        self.attrs: dict[str, dict[str, str]] = {}
        self.inside: dict[str, list[str]] = {}
        self.stack: list[tuple[str, str | None]] = []
        self.feed(html)
        self.close()

    def handle_starttag(self, tag, attrs):
        found = {k: v or "" for k, v in attrs}
        element_id = found.get("id")
        if element_id:
            for _, holder in self.stack:
                if holder:
                    self.inside[holder].append(element_id)
            self.order.append(element_id)
            self.attrs[element_id] = found
            self.inside.setdefault(element_id, [])
        if tag not in VOID:
            self.stack.append((tag, element_id))

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID:
            self.stack.pop()

    def handle_endtag(self, tag):
        for at in range(len(self.stack) - 1, -1, -1):
            if self.stack[at][0] == tag:
                del self.stack[at:]
                return


def rows_in(outline: Outline, element_id: str) -> list[int]:
    """The task rows inside an element, in document order."""
    return [int(i[5:]) for i in outline.inside.get(element_id, []) if re.fullmatch(r"task-\d+", i)]


def drawn(html: str) -> list[int]:
    """Every task row a response draws, in document order."""
    return [int(i) for i in re.findall(r'id="task-(\d+)"', html)]


def row(html: str, task_id: int) -> str:
    """One row's HTML, from its id to its open link."""
    assert f'id="task-{task_id}"' in html, task_id
    return html.split(f'id="task-{task_id}"', 1)[1].split('class="task-row__open"', 1)[0]


def listing(browser, w: SimpleNamespace, query: str = "") -> str:
    response = browser.get(f"/p/{w.projects['conference']}{query}", headers=HTMX)
    assert response.status_code == 200
    return response.text


def expand(browser, w: SimpleNamespace, task_id: int, *, open: bool = True, **extra):
    """The chevron's post, as the list sends it (with the row's `from` and the list's `p`)."""
    conference = w.projects["conference"]
    data = {"p": str(conference), "from": "row", "open": "1" if open else "0"}
    return browser.post(
        f"/p/{extra.pop('project', conference)}/view/expanded/{task_id}",
        {**data, **extra.pop("data", {})},
        htmx=True,
        **extra,
    )


def keep_open(db, w: SimpleNamespace, person: str, *names: str) -> None:
    """Store a person's open rows in the Conference, as their chevrons would."""
    with db.write() as conn:
        ids = sorted(w.tasks[name] for name in names)
        views.set_own(conn, w.projects["conference"], w.people[person].id, "expanded", ids)


def stored(db, w: SimpleNamespace, person: str):
    view = views.effective(db.read, w.projects["conference"], w.people[person].id)
    return view.values.get("expanded")


# The chevron --------------------------------------------------------------------------------------


def test_a_task_with_live_subtasks_has_a_chevron_and_its_count(browser, tree):
    """Every viewer gets the chevron, the view-only one too; a task with no live subtask gets
    the empty lead cell, second in its row, like every other project row."""
    w, t = tree, tree.tasks
    for person in ("tom", "oz"):
        sign_in(browser, person)
        html = listing(browser, w)
        parent = row(html, t["parent"])
        chevron = re.search(r"<button class=\"task-row__lead task-row__chev\"[^>]*>", parent)
        assert chevron, person
        assert 'aria-expanded="false"' in chevron[0] and "aria-controls" not in chevron[0]
        assert 'aria-label="Subtasks of Plan the program"' in chevron[0]
        assert f'hx-post="/p/{w.projects["conference"]}/view/expanded/{t["parent"]}"' in chevron[0]
        assert "1/5" in parent  # done/total, live subtasks only
        for plain in ("stray", "lonely"):
            cell = '<span class="task-row__lead" aria-hidden="true"></span>'
            assert cell in row(html, t[plain]), (person, plain)
            assert "task-row__chev" not in row(html, t[plain])
        for each in drawn(html):  # the lead cell is second, after the grip slot, in the task column
            assert re.match(
                r'[^>]*>\s*<span class="list__task">\s*<span[^>]*></span>\s*'
                r'<(span|button) class="task-row__lead',
                row(html, each),
            )
        assert '<span class="list__lead"></span>' in html


def test_my_tasks_and_team_rows_have_no_lead_cell(browser, tree):
    """My Tasks and a team's page draw their rows as before, subtasks and all."""
    w = tree
    sign_in(browser, "asa")
    mine = browser.get("/", headers=HTMX).text
    assert f'id="task-{w.tasks["parent"]}"' in mine and "task-row__lead" not in mine
    sign_in(browser, "tom")
    team = browser.get(f"/teams/{w.teams['crew']}", headers=HTMX).text
    assert 'id="task-' in team and "task-row__lead" not in team


# Opening a row --------------------------------------------------------------------------------


def test_opening_a_row_draws_its_subtasks_beneath_it(browser, tree):
    """The answer is the parent's branch with its subtasks as full rows; the list then draws
    them the same way, after the parent's row, in the pane's order."""
    w, t = tree, tree.tasks
    sign_in(browser, "tom")
    answer = expand(browser, w, t["parent"])
    assert answer.status_code == 200, answer.text
    kids = [t["child"], t["child_b"], t["child_c"], t["child_d"]]
    for html in (answer.text, listing(browser, w)):
        outline = Outline(html)
        assert rows_in(outline, f"kids-{t['parent']}") == kids
        assert rows_in(outline, f"branch-{t['parent']}") == [t["parent"], *kids]
        chevron = outline.attrs[f"chev-{t['parent']}"]
        assert chevron["aria-expanded"] == "true"
        assert chevron["aria-controls"] == f"kids-{t['parent']}"
        child = row(html, t["child"])
        assert 'title="Ivy Example"' in child and "Jul 1" in child  # assignee and due date
        for field in w.fields["venue"], w.fields["stage"]:
            assert f'id="fv-row-{t["child"]}-{field}"' in child
        assert "Room 2" in child
        assert drawn(html).index(t["parent"]) + 1 == drawn(html).index(t["child"])
    assert answer.text.lstrip().startswith(f'<div class="task-branch" id="branch-{t["parent"]}"')


def test_closing_a_row_takes_its_subtasks_away(browser, tree):
    w, t = tree, tree.tasks
    sign_in(browser, "tom")
    expand(browser, w, t["parent"])
    answer = expand(browser, w, t["parent"], open=False)
    assert answer.status_code == 200
    for html in (answer.text, listing(browser, w)):
        assert t["child"] not in drawn(html) and f'id="kids-{t["parent"]}"' not in html
        assert 'aria-expanded="false"' in row(html, t["parent"])
    sign_in(browser, "uma")  # a fresh person starts closed
    assert t["child"] not in drawn(listing(browser, w))


def test_a_sub_subtask_opens_inside_its_parent(browser, tree):
    """Every level opens the same way, each inside the one above; closing a level keeps the
    levels below as they were left."""
    w, t = tree, tree.tasks
    sign_in(browser, "asa")
    expand(browser, w, t["top_a"])
    html = listing(browser, w)
    outline = Outline(html)
    assert rows_in(outline, f"kids-{t['top_a']}") == [t["mid_a"]]
    assert outline.attrs[f"chev-{t['mid_a']}"]["aria-expanded"] == "false"
    assert t["leaf_a"] not in drawn(html)

    expand(browser, w, t["mid_a"])
    outline = Outline(listing(browser, w))
    assert rows_in(outline, f"kids-{t['mid_a']}") == [t["leaf_a"]]
    assert f"kids-{t['mid_a']}" in outline.inside[f"kids-{t['top_a']}"]

    expand(browser, w, t["top_a"], open=False)
    assert stored(browser.client.app.state.db, w, "asa") == [t["mid_a"]]
    answer = expand(browser, w, t["top_a"])
    assert rows_in(Outline(answer.text), f"kids-{t['mid_a']}") == [t["leaf_a"]]


def test_a_subtask_in_another_section_is_never_a_top_level_row(db, browser, tree):
    """Only top-level tasks are a section's rows, whichever section a subtask's home names."""
    w, t = tree, tree.tasks
    with db.write() as conn:
        tasks.move_to_end(
            conn, t["child"], project_id=w.projects["conference"], section_id=w.sections["program"]
        )
    sign_in(browser, "tom")
    outline = Outline(listing(browser, w))
    assert t["child"] not in rows_in(outline, f"rows-{w.sections['program']}")
    assert t["child"] not in outline.order[: outline.order.index(f"task-{t['parent']}")]


def test_show_completed_hides_completed_subtasks_and_counts_them(db, browser, tree):
    w, t = tree, tree.tasks
    keep_open(db, w, "tom", "parent", "done_top")
    sign_in(browser, "tom")
    html = listing(browser, w)
    assert t["done_sub"] not in drawn(html) and "1/5" in row(html, t["parent"])
    assert t["under_done"] not in drawn(html)  # under a hidden, completed task
    html = listing(browser, w, "?completed=1")
    assert t["done_sub"] in rows_in(Outline(html), f"kids-{t['parent']}")
    assert rows_in(Outline(html), f"kids-{t['done_top']}") == [t["under_done"]]
    assert t["binned_sub"] not in drawn(html)


def test_show_completed_hides_completed_subtasks_at_every_depth(db, browser, tree):
    """Two levels down, a completed subtask hides like one at the first level, and so does
    what is under it; under a completed first-level subtask nothing draws. The page and the
    chevron's answer agree, and "Show completed" brings them all back."""
    w, t = tree, tree.tasks
    owen = w.people["owen"].id
    with db.write() as conn:

        def sub(title: str, parent: int) -> int:
            return tasks.create(conn, title=title, created_by=owen, parent_id=parent)

        t["deep_open"] = sub("Brief the chairs", t["child"])
        t["deep_done"] = sub("Book the chairs", t["child"])
        tasks.set_done(conn, t["deep_done"], True)
        t["under_deep_done"] = sub("Confirm the chairs", t["deep_done"])
        t["under_done_sub"] = sub("Pay the deposit", t["done_sub"])
    keep_open(db, w, "tom", "parent", "child", "deep_done", "done_sub")
    hidden = {t[n] for n in ("deep_done", "under_deep_done", "done_sub", "under_done_sub")}
    sign_in(browser, "tom")
    for label, html in (
        ("page", listing(browser, w)),
        ("expand", expand(browser, w, t["parent"]).text),
    ):
        assert rows_in(Outline(html), f"kids-{t['child']}") == [t["deep_open"]], label
        assert not hidden & set(drawn(html)), label
    for label, html in (
        ("page", listing(browser, w, "?completed=1")),
        ("expand", expand(browser, w, t["parent"], data={"completed": "1"}).text),
    ):
        assert hidden <= set(drawn(html)), label
        assert rows_in(Outline(html), f"kids-{t['deep_done']}") == [t["under_deep_done"]], label
        assert rows_in(Outline(html), f"kids-{t['done_sub']}") == [t["under_done_sub"]], label


def test_a_grouped_list_keeps_subtasks_under_their_parent(db, browser, tree):
    """Lanes group top-level tasks; a subtask never forms or joins a lane."""
    w, t = tree, tree.tasks
    keep_open(db, w, "tom", "parent")
    with db.write() as conn:
        views.set_own(conn, w.projects["conference"], w.people["tom"].id, "group", "assignee")
    sign_in(browser, "tom")
    html = listing(browser, w)
    outline = Outline(html)
    assert t["child"] in rows_in(outline, f"kids-{t['parent']}")
    assert drawn(html).count(t["child"]) == 1
    assert "Ivy Example" not in "".join(re.findall(r'<span class="lane__value">.*?</span>', html))


# Who can change what -------------------------------------------------------------------------


def test_a_subtask_row_offers_controls_exactly_where_the_rule_allows(db, browser, tree):
    """The parent's assignee, a subtask's own assignee, the owning team down a chain, an
    editor and a view-only person: each subtask row's title, checkbox and cells are controls
    exactly where `can_edit` says, and plain with the view-only marks elsewhere."""
    w, t = tree, tree.tasks
    opened = ("parent", "top_a", "mid_a", "top_t", "mid_t", "owned")
    subs = ("child", "child_b", "mid_a", "leaf_a", "mid_t", "leaf_t", "owned_sub")
    for person in ("asa", "ivy", "tom", "uma", "oz"):
        keep_open(db, w, person, *opened)
        sign_in(browser, person)
        html = listing(browser, w)
        user = w.people[person]
        mixed = set()
        for name in subs:
            cells = row(html, t[name])
            may = editing.can_edit(db.read, user, t[name], Action.TASK)
            mixed.add(may)
            assert ('name="title"' in cells) == may, (person, name)
            assert ('role="checkbox"' in cells) == may, (person, name)
            assert ('class="fval__input"' in cells) == may, (person, name)
            assert ("tick--still" in cells) == (not may), (person, name)
            assert ("task-row__title--text" in cells) == (not may), (person, name)
            assert ("fval--still" in cells) == (not may), (person, name)
        if person in ("ivy", "asa", "tom"):
            assert mixed == {True, False}, person  # each holds some subtasks and not others


def test_a_subtask_row_has_no_grip(db, browser, tree):
    w, t = tree, tree.tasks
    keep_open(db, w, "uma", "parent", "top_a", "mid_a")
    sign_in(browser, "uma")
    html = listing(browser, w)
    assert 'class="grip task-row__grip"' in row(html, t["parent"])
    for name in ("child", "child_b", "mid_a", "leaf_a"):
        assert 'class="grip' not in row(html, t[name]), name
    kids = Outline(html).inside[f"kids-{t['parent']}"]
    assert kids and not any("sortable" in str(Outline(html).attrs[i]) for i in kids)


def test_a_subtask_edited_from_its_row_is_refused_and_logged_as_from_its_pane(db, browser, tree):
    """A row posts to the pane's routes: the same refusal, with nothing written, and the
    same activity rows."""
    w, t = tree, tree.tasks
    sign_in(browser, "oz")
    before = list(db.read.iterdump())
    words = {}
    for origin in ("row", "pane"):
        data = {"p": str(w.projects["conference"]), "from": origin, "title": "Renamed"}
        answer = browser.post(f"/t/{t['child']}", data, htmx=True)
        assert answer.status_code == 403
        words[origin] = answer.text
    assert words["row"] == words["pane"]
    assert list(db.read.iterdump()) == before

    sign_in(browser, "ivy")
    logged = {}
    for origin, title in (("row", "Invite two speakers"), ("pane", "Invite three speakers")):
        data = {"p": str(w.projects["conference"]), "from": origin, "title": title}
        assert browser.post(f"/t/{t['child']}", data, htmx=True).status_code == 200
        last = db.read.execute("SELECT * FROM activity ORDER BY id DESC LIMIT 1").fetchone()
        logged[origin] = tuple(last[k] for k in ("target_kind", "target_id", "field", "actor_id"))
        logged[origin] += (last["via_api"], last["after"] == f'"{title}"')
    expected = ("task", t["child"], "title", w.people["ivy"].id, 0, True)
    assert logged["row"] == logged["pane"] == expected


# The order ----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("sort", "names"),
    (
        ("due:asc", ("child_b", "child_d", "child", "child_c")),
        ("due:desc", ("child", "child_d", "child_b", "child_c")),
        ("manual", ("child", "child_b", "child_c", "child_d")),
    ),
)
def test_subtasks_follow_the_sort_among_themselves(db, browser, tree, sort, names):
    """Under a sort, empty values last both ways; under the manual order, the pane's: oldest
    first."""
    w, t = tree, tree.tasks
    keep_open(db, w, "tom", "parent")
    with db.write() as conn:
        views.set_own(conn, w.projects["conference"], w.people["tom"].id, "sort", sort)
    sign_in(browser, "tom")
    html = listing(browser, w)
    assert rows_in(Outline(html), f"kids-{t['parent']}") == [t[n] for n in names]
    answer = expand(browser, w, t["parent"])
    assert rows_in(Outline(answer.text), f"kids-{t['parent']}") == [t[n] for n in names]


# Kept per person ----------------------------------------------------------------------------


def test_open_rows_follow_the_person_and_no_one_else(db, browser, tree):
    w, t = tree, tree.tasks
    sign_in(browser, "tom")
    expand(browser, w, t["parent"])
    assert stored(db, w, "tom") == [t["parent"]]
    sign_in(browser, "tom")  # another session, as on another device
    assert t["child"] in drawn(listing(browser, w))
    assert t["child"] in drawn(browser.get(f"/t/{t['owned']}").text)  # a direct link too
    sign_in(browser, "uma")
    assert t["child"] not in drawn(listing(browser, w))
    assert stored(db, w, "uma") is None


def test_the_expand_route_answers_like_a_missing_task(db, browser, tree):
    """Beside a visible task of this project (opened and stored), every other id answers 404
    with the same body, and nothing is written: a project the person can't see, a missing
    task, a task only in someone's private project, a visible task homed only elsewhere, a
    trashed task."""
    w, t = tree, tree.tasks
    sign_in(browser, "tom")
    control = expand(browser, w, t["parent"])
    assert control.status_code == 200 and stored(db, w, "tom") == [t["parent"]]

    missing = expand(browser, w, MISSING)
    cases = {
        "unseen project": (w.projects["budget"], t["parent"]),
        "missing task": (w.projects["conference"], MISSING),
        "private task": (w.projects["conference"], t["hidden"]),
        "homed elsewhere": (w.projects["conference"], t["garden_top"]),
        "trashed": (w.projects["conference"], t["binned"]),
        "trashed subtask": (w.projects["conference"], t["binned_sub"]),
    }
    for name, (project, task) in cases.items():
        for opening in (True, False):
            version = db.read.execute("PRAGMA data_version").fetchone()[0]
            before = list(db.read.iterdump())
            answer = expand(browser, w, task, open=opening, project=project)
            assert answer.status_code == 404, (name, opening)
            assert answer.text == missing.text, name
            assert db.read.execute("PRAGMA data_version").fetchone()[0] == version, name
            assert list(db.read.iterdump()) == before, name


def test_opening_writes_no_activity_and_reset_keeps_it(db, browser, tree):
    w, t = tree, tree.tasks
    sign_in(browser, "tom")
    logged = db.read.execute("SELECT count(*) FROM activity").fetchone()[0]
    expand(browser, w, t["parent"])
    expand(browser, w, t["top_t"])
    expand(browser, w, t["top_t"], open=False)
    assert db.read.execute("SELECT count(*) FROM activity").fetchone()[0] == logged
    with db.write() as conn:
        views.set_own(conn, w.projects["conference"], w.people["tom"].id, "sort", "due:asc")
    reset = browser.post(f"/p/{w.projects['conference']}/view/reset", htmx=True)
    assert reset.status_code == 200
    assert stored(db, w, "tom") == [t["parent"]]
    assert t["child"] in drawn(reset.text)


def test_stale_open_ids_are_ignored_and_pruned(db, browser, tree):
    """Ids the list doesn't draw are never an error; the next write keeps only live tasks of
    this project, sorted."""
    w, t = tree, tree.tasks
    with db.write() as conn:
        stale = [t["garden_top"], MISSING, t["binned"], "x", t["parent"], -1, None]
        views.set_own(conn, w.projects["conference"], w.people["tom"].id, "expanded", stale)
    sign_in(browser, "tom")
    assert t["child"] in drawn(listing(browser, w))
    expand(browser, w, t["owned"])
    assert stored(db, w, "tom") == sorted([t["owned"], t["parent"]])


def test_expanding_with_completed_shown_and_a_pane_open_draws_completed_subtasks(browser, tree):
    """ "Show completed" reaches the route from the list's `hx-vals`, since an open pane has
    pushed `/t/N` over the list's own URL."""
    w, t = tree, tree.tasks
    sign_in(browser, "tom")
    html = listing(browser, w, "?completed=1")
    assert '"completed": "1"' in html.split('class="list', 1)[1].split(">", 1)[0]
    assert '"completed"' not in listing(browser, w).split('class="list', 1)[1].split(">", 1)[0]
    pane = {"hx-current-url": f"http://127.0.0.1:8000/t/{t['child']}"}
    answer = expand(browser, w, t["parent"], data={"completed": "1"}, headers=pane)
    assert t["done_sub"] in rows_in(Outline(answer.text), f"kids-{t['parent']}")
    answer = expand(browser, w, t["parent"], headers=pane)
    assert t["done_sub"] not in drawn(answer.text)


# A page costs the same whatever it draws ----------------------------------------------------


def more_open_rows(db, w: SimpleNamespace, start: int, stop: int) -> int:
    """Top-level tasks `start` to `stop` of the Volunteers list, each with subtasks, opened for
    Ivy; returns how many rows they draw for her.

    The mix: a subtask assigned to Ivy under a parent she can't change; a sub-subtask held
    only through its grandparent's team, every level open; a completed subtask, hidden, beside
    an open one; a parent with a subtask that stays closed.
    """
    owen, ivy = w.people["owen"].id, w.people["ivy"].id
    rows, opened, count = w.extra["rows"], [], 0
    with db.write() as conn:

        def sub(title: str, parent: int) -> int:
            return tasks.create(conn, title=title, created_by=owen, parent_id=parent)

        for k in range(start, stop):
            section = (w.extra["a"], w.extra["b"], None)[k % 3]
            top = tasks.create(
                conn, title=f"Row {k}", created_by=owen, project_id=rows, section_id=section
            )
            match k % 4:
                case 0:
                    tasks.update(conn, sub(f"Ask {k}", top), {"assignee_id": ivy})
                    opened += [top]
                    count += 2
                case 1:
                    tasks.update(conn, top, {"team_id": w.teams["crew"]})
                    middle = sub(f"Middle {k}", top)
                    sub(f"Leaf {k}", middle)
                    opened += [top, middle]
                    count += 3
                case 2:
                    tasks.set_done(conn, sub(f"Done {k}", top), True)
                    sub(f"Open {k}", top)
                    opened += [top]
                    count += 2
                case 3:
                    sub(f"Closed {k}", top)
                    count += 1
        view = views.effective(conn, rows, ivy)
        ids = sorted({*(view.values.get("expanded") or []), *opened})
        views.set_own(conn, rows, ivy, "expanded", ids)
    return count


def measure(db, browser, monkeypatch, send) -> tuple[int, int, str]:
    with statements(db, monkeypatch) as seen:
        response = send()
    assert response.status_code == 200, response.text
    return sum(s.rights for s in seen), len(seen), response.text


def test_a_list_with_open_rows_spends_the_same_statements_for_2_rows_and_40(
    client, browser, db, volunteers, monkeypatch
):
    """One walk and one settled answer for every subtask row, at any depth: the rights
    statements and every statement are the same for 2 open top-level rows as for 40, and
    every subtask is drawn."""
    w = volunteers
    sign_in(browser, "ivy")
    url = f"/p/{w.extra['rows']}"

    def send():
        return browser.get(url, headers=HTMX)

    rows_2 = more_open_rows(db, w, 0, 2)
    send()  # once unmeasured: every reader opened
    rights_2, total_2, html = measure(db, browser, monkeypatch, send)
    assert len(drawn(html)) == rows_2
    rows_40 = rows_2 + more_open_rows(db, w, 2, 40)
    rights_40, total_40, html = measure(db, browser, monkeypatch, send)
    assert len(drawn(html)) == rows_40
    assert rights_2 >= 1, "the rule was never asked"
    assert (rights_2, total_2) == (rights_40, total_40)


def test_an_expansion_spends_the_same_statements_for_2_subtasks_and_40(
    client, browser, db, volunteers, monkeypatch
):
    w = volunteers
    owen, ivy = w.people["owen"].id, w.people["ivy"].id
    rows = w.extra["rows"]
    with db.write() as conn:
        parent = tasks.create(conn, title="Big", created_by=owen, project_id=rows)
    opened: list[int] = []

    def grow(start: int, stop: int) -> int:
        """Subtasks of Big: plain, open with a subtask of their own, or Ivy's."""
        with db.write() as conn:
            for k in range(start, stop):
                made = tasks.create(conn, title=f"Sub {k}", created_by=owen, parent_id=parent)
                if k % 3 == 1:
                    tasks.create(conn, title=f"Under {k}", created_by=owen, parent_id=made)
                    opened.append(made)
                elif k % 3 == 2:
                    tasks.update(conn, made, {"assignee_id": ivy})
            views.set_own(conn, rows, ivy, "expanded", sorted(opened))
        return 1 + (stop - 0) + sum(1 for k in range(stop) if k % 3 == 1)

    sign_in(browser, "ivy")

    def send():
        data = {"p": str(rows), "from": "row", "open": "1"}
        return browser.post(f"/p/{rows}/view/expanded/{parent}", data, htmx=True)

    drawn_2 = grow(0, 2)
    send()
    rights_2, total_2, html = measure(db, browser, monkeypatch, send)
    assert len(drawn(html)) == drawn_2
    drawn_40 = grow(2, 40)
    rights_40, total_40, html = measure(db, browser, monkeypatch, send)
    assert len(drawn(html)) == drawn_40
    assert rights_2 >= 1
    assert (rights_2, total_2) == (rights_40, total_40)


def test_a_chain_open_2_deep_costs_what_12_deep_does(client, browser, db, volunteers, monkeypatch):
    w = volunteers
    owen = w.people["owen"].id
    rows = w.extra["rows"]
    with db.write() as conn:
        chain = [tasks.create(conn, title="Level 0", created_by=owen, project_id=rows)]

    def deepen(to: int) -> None:
        with db.write() as conn:
            while len(chain) <= to:
                chain.append(
                    tasks.create(
                        conn, title=f"Level {len(chain)}", created_by=owen, parent_id=chain[-1]
                    )
                )
            views.set_own(conn, rows, w.people["ted"].id, "expanded", sorted(chain))

    sign_in(browser, "ted")

    def send():
        return browser.get(f"/p/{rows}", headers=HTMX)

    deepen(2)
    send()
    _, total_2, html = measure(db, browser, monkeypatch, send)
    assert len(drawn(html)) == 3
    deepen(12)
    _, total_12, html = measure(db, browser, monkeypatch, send)
    assert len(drawn(html)) == 13
    outline = Outline(html)
    assert rows_in(outline, f"kids-{chain[11]}") == [chain[12]]
    assert f"kids-{chain[11]}" in outline.inside[f"kids-{chain[0]}"]
    assert total_2 == total_12


def test_a_view_only_person_opens_rows_and_changes_nothing(db, browser, tree):
    """Opening is the person's own view: Oz, who can change nothing here, opens a row, and
    the rows it draws offer him nothing."""
    w, t = tree, tree.tasks
    sign_in(browser, "oz")
    answer = expand(browser, w, t["parent"])
    assert answer.status_code == 200
    assert 'role="checkbox"' not in answer.text and 'name="title"' not in answer.text
    assert t["child"] in drawn(answer.text)
    assert stored(db, w, "oz") == [t["parent"]]


# Working in subtask rows ----------------------------------------------------------------------


def post(browser, w: SimpleNamespace, url: str, *, pane: int | None = None, **data: str):
    """A post from the Conference's list (`p`), as htmx sends it; `pane` is the task whose
    pane the page shows."""
    headers = {"hx-current-url": f"http://127.0.0.1:8000/t/{pane}"} if pane else {}
    data = {"p": str(w.projects["conference"]), **data}
    answer = browser.post(url, data, htmx=True, headers=headers)
    assert answer.status_code == 200, answer.text
    return answer.text


def oob_row(html: str, task_id: int) -> str | None:
    """The row sent out of band for a task, or None."""
    found = re.search(
        rf'<div class="task-row[^"]*"\s+id="task-{task_id}"[^>]*hx-swap-oob="true"', html
    )
    return html[found.start() :].split('class="task-row__open"', 1)[0] if found else None


def count_of(row_html: str | None) -> str | None:
    found = re.search(r"</svg>(\d+/\d+)", row_html or "")
    return found[1] if found else None


def subtree_of(html: str, task_id: int) -> str | None:
    """The branch sent out of band for a task, or None."""
    found = re.search(
        rf'<div class="task-branch" id="branch-{task_id}"[^>]*hx-swap-oob="true"', html
    )
    return html[found.start() :] if found else None


@pytest.mark.parametrize("origin", ("row", "pane", "subtask"))
def test_completing_a_subtask_moves_its_parents_count_from_every_origin(db, browser, tree, origin):
    """From its row, its own pane or its parent's pane: the parent's row comes back with the
    new count, and the subtask's row, where it isn't the answer, because its parent is open."""
    w, t = tree, tree.tasks
    keep_open(db, w, "asa", "parent")
    sign_in(browser, "asa")
    pane = {"row": None, "pane": t["child"], "subtask": t["parent"]}[origin]
    html = post(browser, w, f"/t/{t['child']}/complete", pane=pane, done="1", **{"from": origin})
    assert count_of(oob_row(html, t["parent"])) == "2/5"
    if origin == "row":
        assert re.match(rf'<div class="task-row is-done"\s+id="task-{t["child"]}"', html.lstrip())
        assert oob_row(html, t["child"]) is None
    else:
        assert "is-done" in oob_row(html, t["child"])
    html = post(browser, w, f"/t/{t['child']}/complete", pane=pane, done="0", **{"from": origin})
    assert count_of(oob_row(html, t["parent"])) == "1/5"


def test_a_closed_parent_gets_its_count_and_no_subtask_row(db, browser, tree):
    w, t = tree, tree.tasks
    sign_in(browser, "asa")
    html = post(
        browser, w, f"/t/{t['child']}/complete", pane=t["child"], done="1", **{"from": "pane"}
    )
    assert count_of(oob_row(html, t["parent"])) == "2/5"
    assert oob_row(html, t["child"]) is None


def test_restoring_a_subtasks_completion_from_history_moves_its_parents_count(db, browser, tree):
    """Putting back "done" from the subtask's history is a completion like the checkbox: the
    open parent's row comes back with its count, and the subtask's row with its tick."""
    w, t = tree, tree.tasks
    keep_open(db, w, "uma", "parent")
    sign_in(browser, "uma")
    url = f"/t/{t['child']}/complete"
    html = post(browser, w, url, pane=t["child"], done="1", **{"from": "pane"})
    assert count_of(oob_row(html, t["parent"])) == "2/5"
    logged = db.read.execute(
        "SELECT id FROM activity WHERE target_id = ? AND field = 'completed' ORDER BY id DESC",
        (t["child"],),
    ).fetchone()["id"]
    back = f"/t/{t['child']}/history/{logged}/restore"
    html = post(browser, w, back, pane=t["child"], **{"from": "pane"})
    assert tasks.get(db.read, t["child"])["completed_at"] is None
    assert count_of(oob_row(html, t["parent"])) == "1/5"
    assert "is-done" not in oob_row(html, t["child"])


def mine_post(browser, url: str, **data: str) -> str:
    """A post from My Tasks, a row's, its pane's or a pane's subtask line's, as htmx sends
    it."""
    answer = browser.post(url, {"mine": "1", **data}, htmx=True)
    assert answer.status_code == 200, answer.text
    return answer.text


@pytest.mark.parametrize("origin", ("row", "pane", "subtask"))
def test_my_tasks_gets_a_parents_row_only_where_it_shows_the_parent(db, browser, tree, origin):
    """Ivy's `child` is in her My Tasks and its parent, Asa's, isn't: completing it there sends
    no parent row, which would have nowhere to go. Once the parent is hers too, its row comes
    back with the count, and a parent the person's team owns counts the same."""
    w, t = tree, tree.tasks
    sign_in(browser, "ivy")
    url = f"/t/{t['child']}/complete"
    html = mine_post(browser, url, done="1", **{"from": origin})
    assert f'id="task-{t["parent"]}"' not in html
    with db.write() as conn:
        tasks.update(conn, t["parent"], {"assignee_id": w.people["ivy"].id})
    html = mine_post(browser, url, done="0", **{"from": origin})
    assert count_of(oob_row(html, t["parent"])) == "1/5"
    sign_in(browser, "tom")
    html = mine_post(browser, f"/t/{t['owned_sub']}/complete", done="1", **{"from": origin})
    assert count_of(oob_row(html, t["owned"])) == "1/1"


def test_my_tasks_gets_a_subtask_lines_row_only_where_it_shows_the_subtask(db, browser, tree):
    """In a pane opened from My Tasks, ticking a subtask's line sends that subtask's row only
    when My Tasks lists the subtask: Ivy's `child` comes back as a row, `child_b` (nobody's)
    doesn't, which would have nowhere to go. The parent, hers here, gets its count either
    way."""
    w, t = tree, tree.tasks
    with db.write() as conn:
        tasks.update(conn, t["parent"], {"assignee_id": w.people["ivy"].id})
    sign_in(browser, "ivy")
    html = mine_post(browser, f"/t/{t['child_b']}/complete", done="1", **{"from": "subtask"})
    assert f'id="task-{t["child_b"]}"' not in html
    assert count_of(oob_row(html, t["parent"])) == "2/5"
    html = mine_post(browser, f"/t/{t['child']}/complete", done="1", **{"from": "subtask"})
    assert "is-done" in oob_row(html, t["child"])
    assert count_of(oob_row(html, t["parent"])) == "3/5"


@pytest.mark.parametrize("holder", ("person", "team"))
@pytest.mark.parametrize("name", ("stray", "child_b"))
def test_trashing_from_my_tasks_removes_a_row_reassigned_while_the_page_was_open(
    db, browser, tree, name, holder
):
    """Uma's task, top-level (`stray`) or a subtask (`child_b`), is in her My Tasks and its pane
    is open there. While the page is open, it goes to Ivy or to the Crew, which Uma isn't on,
    and Uma trashes it from the pane: its row is still drawn, so the answer removes it, whoever
    the task belongs to by then."""
    w, t = tree, tree.tasks
    task_id = t[name]
    with db.write() as conn:
        tasks.update(conn, task_id, {"assignee_id": w.people["uma"].id})
    sign_in(browser, "uma")
    assert f'id="task-{task_id}"' in browser.get("/", headers=HTMX).text
    moved = {
        "person": {"assignee_id": w.people["ivy"].id},
        "team": {"assignee_id": None, "team_id": w.teams["crew"]},
    }[holder]
    with db.write() as conn:
        tasks.update(conn, task_id, moved)
    assert f'id="task-{task_id}"' not in browser.get("/", headers=HTMX).text
    html = mine_post(browser, f"/t/{task_id}/trash", **{"from": "pane"})
    assert tasks.get(db.read, task_id)["deleted_at"] is not None
    assert f'hx-swap-oob="delete:#branch-{task_id},#task-{task_id}"' in html


def test_nothing_is_sent_for_rows_under_a_closed_grandparent(db, browser, tree):
    """`mid_a` is open but `top_a` isn't: neither `mid_a`'s row nor `leaf_a`'s is drawn."""
    w, t = tree, tree.tasks
    keep_open(db, w, "asa", "mid_a")
    sign_in(browser, "asa")
    html = post(
        browser, w, f"/t/{t['leaf_a']}/complete", pane=t["leaf_a"], done="1", **{"from": "pane"}
    )
    assert oob_row(html, t["leaf_a"]) is None and oob_row(html, t["mid_a"]) is None
    keep_open(db, w, "asa", "mid_a", "top_a")
    html = post(
        browser, w, f"/t/{t['leaf_a']}/complete", pane=t["leaf_a"], done="0", **{"from": "pane"}
    )
    assert oob_row(html, t["leaf_a"]) and count_of(oob_row(html, t["mid_a"])) == "0/1"


def test_renaming_a_subtask_reaches_its_row_and_its_parents_pane(db, browser, tree):
    w, t = tree, tree.tasks
    keep_open(db, w, "ivy", "parent")
    sign_in(browser, "ivy")
    html = post(
        browser,
        w,
        f"/t/{t['child']}",
        pane=t["child"],
        title="Invite five speakers",
        **{"from": "pane"},
    )
    assert 'value="Invite five speakers"' in oob_row(html, t["child"])
    assert oob_row(html, t["parent"]) is None  # a rename moves no count
    html = post(
        browser,
        w,
        f"/t/{t['child']}",
        pane=t["parent"],
        title="Invite six speakers",
        **{"from": "row"},
    )
    line = re.search(
        rf'<li class="subtask[^"]*" id="subtask-{t["child"]}"[^>]*hx-swap-oob="true"', html
    )
    assert line and "Invite six speakers" in html[line.start() :]
    html = post(browser, w, f"/t/{t['child']}", title="Invite seven speakers", **{"from": "row"})
    assert f'id="subtask-{t["child"]}"' not in html  # no pane open on its parent


def test_trashing_a_subtask_takes_its_branch_away_and_moves_the_count(db, browser, tree):
    w, t = tree, tree.tasks
    keep_open(db, w, "uma", "parent", "top_t")
    sign_in(browser, "uma")
    html = post(browser, w, f"/t/{t['child']}/trash", pane=t["child"], **{"from": "pane"})
    assert f'hx-swap-oob="delete:#branch-{t["child"]},#task-{t["child"]}"' in html
    assert count_of(oob_row(html, t["parent"])) == "1/4"
    html = post(browser, w, f"/t/{t['child']}/restore", pane=t["child"], **{"from": "pane"})
    assert count_of(oob_row(html, t["parent"])) == "1/5"
    # The last live subtask: its parent's whole branch comes back, with no chevron.
    html = post(browser, w, f"/t/{t['mid_t']}/trash", pane=t["mid_t"], **{"from": "pane"})
    branch = subtree_of(html, t["top_t"])
    assert branch and "task-row__chev" not in branch.split('class="task-row__open"')[0]
    assert f'id="kids-{t["top_t"]}"' not in branch
    html = post(browser, w, f"/t/{t['mid_t']}/restore", pane=t["mid_t"], **{"from": "pane"})
    branch = subtree_of(html, t["top_t"])
    assert branch and f'id="chev-{t["top_t"]}"' in branch
    assert rows_in(Outline(branch), f"kids-{t['top_t']}") == [t["mid_t"]]


def test_the_first_subtask_redraws_its_parents_branch_in_a_project_and_its_row_in_my_tasks(
    db, browser, tree
):
    w, t = tree, tree.tasks
    sign_in(browser, "uma")
    html = post(browser, w, f"/t/{t['stray']}/subtasks", pane=t["stray"], title="Call the venue")
    branch = subtree_of(html, t["stray"])
    assert branch and f'id="chev-{t["stray"]}"' in branch and 'aria-expanded="false"' in branch
    assert oob_row(html, t["stray"]) is None
    sign_in(browser, "asa")
    data = {"mine": "1", "title": "Find a printer"}
    answer = browser.post(f"/t/{t['badges']}/subtasks", data, htmx=True)
    assert answer.status_code == 200
    assert f'id="branch-{t["badges"]}"' not in answer.text
    assert count_of(oob_row(answer.text, t["badges"])) == "0/1"
    assert "task-row__lead" not in answer.text


def test_a_subtask_added_in_the_pane_joins_its_open_parent(db, browser, tree):
    w, t = tree, tree.tasks
    keep_open(db, w, "tom", "top_t")
    sign_in(browser, "tom")
    html = post(browser, w, f"/t/{t['top_t']}/subtasks", pane=t["top_t"], title="Print badges")
    added = re.search(rf'hx-swap-oob="beforeend:#kids-{t["top_t"]}"', html)
    assert added and '<div class="task-branch"' in html[added.end() :]
    assert count_of(oob_row(html, t["top_t"])) == "0/2"
    sign_in(browser, "asa")  # her `parent` is closed: no new row is sent
    html = post(browser, w, f"/t/{t['parent']}/subtasks", pane=t["parent"], title="Book a hotel")
    assert f"#kids-{t['parent']}" not in html and count_of(oob_row(html, t["parent"])) == "1/6"


# Adding from the list --------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("person", "has"),
    (("asa", True), ("uma", True), ("ivy", False), ("oz", False)),
)
def test_an_open_row_ends_with_add_subtask_for_who_may_change_it(db, browser, tree, person, has):
    """The parent's assignee and an editor get it; the subtask's own assignee, who can't change
    the parent, and a view-only person don't."""
    w, t = tree, tree.tasks
    keep_open(db, w, person, "parent")
    sign_in(browser, person)
    html = listing(browser, w)
    kids = html.split(f'id="kids-{t["parent"]}"', 1)[1]
    form = re.search(r'<form class="add-task add-task--sub"[^>]*data-add-subtask[^>]*>', kids)
    assert bool(form) == has
    if has:
        assert f'hx-post="/t/{t["parent"]}/subtasks"' in form[0]
        assert f'hx-target="#kids-{t["parent"]}"' in form[0] and "task-row" not in form[0]


def test_the_team_adds_down_its_chain(db, browser, tree):
    w, t = tree, tree.tasks
    keep_open(db, w, "tom", "top_t", "mid_t")
    sign_in(browser, "tom")
    html = listing(browser, w)
    for parent in ("top_t", "mid_t"):
        assert f'hx-post="/t/{t[parent]}/subtasks"' in html, parent


def test_adding_from_the_list_answers_the_new_row_its_count_and_the_panes_line(db, browser, tree):
    w, t = tree, tree.tasks
    keep_open(db, w, "asa", "parent")
    sign_in(browser, "asa")
    html = post(
        browser, w, f"/t/{t['parent']}/subtasks", title="Print name cards", **{"from": "branch"}
    )
    new = db.read.execute("SELECT max(id) FROM task").fetchone()[0]
    assert html.lstrip().startswith(f'<div class="task-branch" id="branch-{new}"')
    assert count_of(oob_row(html, t["parent"])) == "1/6"
    assert f"subtasks-{t['parent']}" not in html  # no pane open on the parent
    html = post(
        browser,
        w,
        f"/t/{t['parent']}/subtasks",
        pane=t["parent"],
        title="Print maps",
        **{"from": "branch"},
    )
    assert f'hx-swap-oob="beforeend:#subtasks-{t["parent"]}"' in html and "Print maps" in html
    listed = listing(browser, w)
    assert tasks.get(db.read, new)["parent_id"] == t["parent"]
    assert new in rows_in(Outline(listed), f"kids-{t['parent']}")


def test_the_sections_add_row_still_adds_a_top_level_task(db, browser, tree):
    w = tree
    keep_open(db, w, "uma", "parent")
    sign_in(browser, "uma")
    data = {"section": str(w.sections["later"]), "title": "Thank the speakers"}
    html = post(browser, w, f"/p/{w.projects['conference']}/tasks", **data)
    new = db.read.execute("SELECT max(id) FROM task").fetchone()[0]
    assert tasks.get(db.read, new)["parent_id"] is None
    assert html.lstrip().startswith(f'<div class="task-branch" id="branch-{new}"')
