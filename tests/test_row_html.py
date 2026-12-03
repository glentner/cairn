"""The lists' HTML and the editing rule's answers, pinned as they were before rights moved.

Three things are kept here, so a change to how pages get their editing answers can be graded
against what the pages drew before it, not against itself:

- **Golden HTML** (`tests/golden/rows/<view>.<viewer>.html`): the project list, a team's page,
  a person's page and My Tasks for an admin, a team member and a view-only person, one full
  page of each, a task opened beside its list, and a few answers to a change (each the page,
  redrawn: `tests/test_redraw.py` holds every change's answer to a fresh load), each for one
  viewer in one fixed world. A response is normalised before it is
  compared, and in one way only: the CSRF token, the asset version (`?v=`), relative times and
  the history's instants (stamped by SQLite's clock) become constants, then runs of whitespace
  become one space and whitespace between tags goes. The files keep one tag per line for
  reading; the line breaks are not part of what is compared.
- **The rule's answers** (`tests/golden/rows/rights.json`): `editing.can_edit` for every
  person, every target and every action that applies to it, by name.
- **The answers a page uses:** every answer the template global gives during a request is
  checked against `editing.can_edit` on a fresh read once the request is over, so a page can
  only draw what the rule says after the change it made.

A cycle that changes this HTML on purpose rewrites the goldens with
`CAIRN_GOLDEN=write uv run pytest tests/test_row_html.py`, in a commit of its own, so the
change shows as a diff of the goldens alone. A missing golden fails unless that variable is
set, and so does a file under `tests/golden/rows/` that no case reads.

`matrix` builds the world; other modules import it. Every date in it is absolute and the
pages' "today" is fixed, so the goldens don't move with the calendar.
"""

from __future__ import annotations

import json
import os
import re
from collections import Counter
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from argon2 import PasswordHasher
from jinja2 import pass_context

from cairn.db import editing, fields, projects, sections, tasks, teams, users
from cairn.db.editing import Action
from cairn.db.views import set_own
from cairn.web import filters
from cairn.web.routes import mine as mine_routes
from tests.test_projects import HTMX, PASSWORD, on_list, sign_in

ROOT = Path(__file__).resolve().parents[1]
GOLDEN = ROOT / "tests" / "golden" / "rows"
ACTUAL = ROOT / ".local" / "golden" / "rows"  # a mismatch's normalised HTML, for reading
WRITE = os.environ.get("CAIRN_GOLDEN") == "write"

TODAY = date(2026, 6, 10)  # a Wednesday
MISSING = 10_000  # no row has this id

# Signing in verifies the hash with the parameters stored in it; cheap ones keep the many
# sign-ins here fast. Nothing here tests passwords.
HASHED = PasswordHasher(time_cost=1, memory_cost=8, parallelism=1).hash(PASSWORD)

# The people, each a cell of the rule:
PEOPLE = (
    "ada",  # an admin who owns nothing
    "asa",  # an assignee who edits no project
    "tom",  # on the Crew, which owns tasks
    "uma",  # an editor of the Conference by name, also listed on Owen's private Budget
    "ted",  # on the Stewards, who edit the Conference and are listed on the Budget
    "owen",  # owns the public Conference and Garden, and the private Budget
    "ivy",  # involved in a task, an editor of the Garden alone
    "oz",  # an outsider: holds nothing, edits nothing
)

TASK_ACTIONS = (Action.TASK, Action.ASSIGN, Action.TRASH, Action.RESTORE, Action.COMMENT)
PROJECT_ACTIONS = (Action.PROJECT, Action.VISIBILITY)
FIELD_ACTIONS = (Action.FIELD,)
ODD_TARGETS: dict[str, Any] = {"missing": MISSING, "5": "5", "None": None}

# The marks a view-only row or page shows (design §3 → Editing → The interface).
MARKS = ("tick--still", "task-row__title--text", "fval--still", "project__readonly")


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


def matrix(db) -> SimpleNamespace:
    """The world every case draws from: each person, project and task is a cell of the rule
    that a plausible wrong query would get wrong.

    Tasks, by name: `owned` (the Crew's) and `stray` (no one's) at the top level; `badges`
    outside any section; `parent` (Asa's) and its subtask `child` (Ivy's, so not its parent's
    assignee); `top_a` → `mid_a` → `leaf_a`, held only through the top by Asa, and `top_t` →
    `mid_t` → `leaf_t`, held only through the top by the Crew; `owned_sub`, the Crew's
    subtask; `split`, in the public Garden and the private Budget, whose listed editors can't
    see it; `hidden`, only in the Budget, with an assignee and a team; `shared`, in the
    Conference and the Garden, with Ivy involved; `binned`, Asa's, in the trash. The call
    waits on the hall, and the desk's middle step on the badges.
    """
    with db.write() as conn:
        ids = {
            name: users.create(
                conn,
                username=name,
                display_name=f"{name.capitalize()} Example",
                email=f"{name}@example.org",
                password_hash=HASHED,
                is_admin=name == "ada",
            )
            for name in PEOPLE
        }
        crew = teams.create(conn, name="Crew", colour="lilac")
        stewards = teams.create(conn, name="Stewards", colour="mint")
        teams.add_member(conn, crew, ids["tom"])
        teams.add_member(conn, stewards, ids["ted"])

        def project(name: str, visibility: str, colour: str) -> int:
            return projects.create(
                conn, name=name, owner_id=ids["owen"], visibility=visibility, colour=colour
            )

        conference = project("Conference", "public", "sky")
        garden = project("Garden", "public", "mint")
        budget = project("Budget", "private", "rose")
        for listed in (conference, budget):
            projects.add_editor(conn, listed, added_by=ids["owen"], user_id=ids["uma"])
            projects.add_editor(conn, listed, added_by=ids["owen"], team_id=stewards)
        projects.add_editor(conn, garden, added_by=ids["owen"], user_id=ids["ivy"])
        program = sections.create(conn, conference, "Program")
        later = sections.create(conn, conference, "Later")

        venue = fields.create(conn, name="Venue", type="text", created_by=ids["owen"])
        stage = fields.create(conn, name="Stage", type="single_select", created_by=ids["owen"])
        draft = fields.add_option(conn, stage, "Draft", "sky")
        spare = fields.create(conn, name="Spare", type="text", created_by=ids["uma"])
        fields.add_column(conn, conference, venue)
        fields.add_column(conn, conference, stage)

        def task(title: str, home: int, section: int | None = None, **changes: Any) -> int:
            made = tasks.create(
                conn, title=title, created_by=ids["owen"], project_id=home, section_id=section
            )
            if changes:
                tasks.update(conn, made, changes)
            return made

        def sub(title: str, parent: int, **changes: Any) -> int:
            made = tasks.create(conn, title=title, created_by=ids["owen"], parent_id=parent)
            if changes:
                tasks.update(conn, made, changes)
            return made

        made: dict[str, int] = {}
        made["owned"] = task(
            "Draft the call", conference, program, team_id=crew, due_date="2026-06-09"
        )
        made["stray"] = task("Book the hall", conference, program, due_date="2026-06-10")
        made["badges"] = task("Order badges", conference, assignee_id=ids["asa"])
        tasks.update(conn, made["badges"], {"due_date": "2026-06-11", "due_time": "09:30"})
        made["parent"] = task(
            "Plan the program", conference, later, assignee_id=ids["asa"], due_date="2026-06-13"
        )
        made["child"] = sub(
            "Invite speakers", made["parent"], assignee_id=ids["ivy"], due_date="2026-07-01"
        )
        made["top_a"] = task(
            "Print signs", conference, later, assignee_id=ids["asa"], due_date="2027-01-05"
        )
        made["mid_a"] = sub("Pick the fonts", made["top_a"])
        made["leaf_a"] = sub("Ask the printer", made["mid_a"])
        made["top_t"] = task("Run the desk", conference, later, team_id=crew)
        made["mid_t"] = sub("Staff the desk", made["top_t"])
        made["leaf_t"] = sub("Make a rota", made["mid_t"])
        made["owned_sub"] = sub("Proofread the call", made["owned"], team_id=crew)
        made["split"] = task("Rent chairs", garden)
        tasks.add_home(conn, made["split"], budget)
        made["hidden"] = task(
            "Count the money", budget, assignee_id=ids["asa"], team_id=crew, due_date="2026-06-09"
        )
        made["shared"] = task("Hang lights", conference, program)
        tasks.add_home(conn, made["shared"], garden)
        tasks.set_person(conn, made["shared"], ids["ivy"], "involved")
        made["binned"] = task("Old banner", conference, program, assignee_id=ids["asa"])
        tasks.trash(conn, made["binned"])

        # The call waits on the hall; the desk's middle step on the badges.
        for task, blocker in (("owned", "stray"), ("mid_t", "badges")):
            conn.execute(
                "INSERT INTO dependency (task_id, blocker_id) VALUES (?, ?)",
                (made[task], made[blocker]),
            )

        fields.set_value(conn, made["owned"], fields.get(conn, venue), "Hall A")
        fields.set_value(conn, made["stray"], fields.get(conn, stage), str(draft))

    return SimpleNamespace(
        people={name: users.get(db.read, user_id) for name, user_id in ids.items()},
        teams={"crew": crew, "stewards": stewards},
        projects={"conference": conference, "garden": garden, "budget": budget},
        inboxes={name: projects.inbox_of(db.read, user_id) for name, user_id in ids.items()},
        sections={"program": program, "later": later},
        fields={"venue": venue, "stage": stage, "spare": spare},
        tasks=made,
    )


# The rule's answers -------------------------------------------------------------------------


def targets(world: SimpleNamespace, action: Action) -> dict[str, Any]:
    """Every target `action` applies to, by name, and the odd ones (a missing id, a string,
    None)."""
    if action in TASK_ACTIONS:
        named = world.tasks
    elif action in PROJECT_ACTIONS:
        named = {**world.projects, **{f"inbox-{p}": i for p, i in world.inboxes.items()}}
    else:
        named = world.fields
    return {**named, **ODD_TARGETS}


def truth(conn, world: SimpleNamespace) -> dict[str, dict[str, dict[str, bool]]]:
    """`editing.can_edit` for every person, action and target, by name."""
    return {
        person: {
            action.value: {
                name: editing.can_edit(conn, user, target, action)
                for name, target in targets(world, action).items()
            }
            for action in (*TASK_ACTIONS, *PROJECT_ACTIONS, *FIELD_ACTIONS)
        }
        for person, user in world.people.items()
    }


def pinned_rights() -> dict[str, dict[str, dict[str, bool]]]:
    path = GOLDEN / "rights.json"
    if not path.exists():
        pytest.fail(f"no golden {path.relative_to(ROOT)}; capture with CAIRN_GOLDEN=write")
    return json.loads(path.read_text())


def test_the_matrix_holds_the_cells_it_names(db, world):
    """The world means what `matrix` says, so the pinned answers cover each cell."""
    w, can = world, editing.can_edit
    t, p = w.tasks, w.people
    assert not can(db.read, p["ada"], t["hidden"], Action.TASK)  # admins see first
    assert can(db.read, p["ada"], t["split"], Action.TASK)
    assert not can(db.read, p["asa"], t["hidden"], Action.TASK)  # holding needs seeing
    assert can(db.read, p["asa"], t["child"], Action.TASK)  # the parent's assignee
    assert can(db.read, p["ivy"], t["child"], Action.TASK)  # the subtask's own
    assert not can(db.read, p["ivy"], t["parent"], Action.TASK)  # never downwards
    assert can(db.read, p["asa"], t["leaf_a"], Action.TASK)  # two levels up, by assignee
    assert can(db.read, p["tom"], t["leaf_t"], Action.TASK)  # two levels up, by team
    assert not can(db.read, p["uma"], t["split"], Action.TASK)  # an editor of an unseen home
    assert not can(db.read, p["ted"], t["split"], Action.TASK)
    assert can(db.read, p["ted"], t["stray"], Action.TASK)  # an editor by team
    assert can(db.read, p["asa"], t["binned"], Action.TASK)  # the trash doesn't count
    assert can(db.read, p["ivy"], t["shared"], Action.TASK)  # through the Garden alone
    assert not can(db.read, p["asa"], t["badges"], Action.ASSIGN)  # content, not assignments
    assert not any(can(db.read, p["oz"], i, Action.TASK) for i in t.values())


def test_the_rule_answers_as_it_did(db, world):
    """`editing.can_edit` gives the answers pinned in `rights.json`, cell by cell."""
    live = truth(db.read, world)
    if WRITE:
        GOLDEN.mkdir(parents=True, exist_ok=True)
        (GOLDEN / "rights.json").write_text(json.dumps(live, indent=1, sort_keys=True) + "\n")
        return
    pinned = pinned_rights()
    changed = [
        (person, action, name)
        for person, actions in pinned.items()
        for action, answers in actions.items()
        for name, answer in answers.items()
        if live.get(person, {}).get(action, {}).get(name) != answer
    ]
    assert not changed, changed
    assert live == pinned


# The answers a page uses ---------------------------------------------------------------------


@contextmanager
def answers_used(client) -> Iterator[list[tuple[Any, Any, str, bool]]]:
    """Record every answer the template global gives, as (user, target, action, answer)."""
    env = client.app.template_engine.engine
    real = env.globals["can_edit"]
    seen: list[tuple[Any, Any, str, bool]] = []

    @pass_context
    def recording(context, target, action):
        answer = real(context, target, action)
        request = context.get("request")
        user = request.scope.get("user") if request is not None else None
        seen.append((user, target, action, answer))
        return answer

    env.globals["can_edit"] = recording
    try:
        yield seen
    finally:
        env.globals["can_edit"] = real


def assert_the_rules(db, seen: list[tuple[Any, Any, str, bool]], html: str) -> None:
    """Each answer used is `editing.can_edit`'s, asked now, after the request. A response
    that draws a row has asked (an empty My Tasks asks nothing)."""
    assert seen or 'id="task-' not in html, "rows were drawn and no template asked the rule"
    wrong = [
        (user.username if user else None, action, target, answer)
        for user, target, action, answer in seen
        if user is None or answer != editing.can_edit(db.read, user, target, action)
    ]
    assert not wrong, wrong


def test_every_answer_a_list_page_uses_is_the_rules(client, browser, db, world):
    """Every person, on every project list, team page, Asa's page and My Tasks they can open."""
    w = world
    urls = [f"/p/{i}" for i in w.projects.values()]
    urls += [f"/teams/{i}" for i in w.teams.values()] + ["/", asa(w)]
    opened = asked = 0
    for person in w.people:
        sign_in(browser, person)
        for url in urls:
            with answers_used(client) as seen:
                response = browser.get(url, headers=HTMX)
            assert response.status_code in (200, 404), (person, url)
            if response.status_code == 200:
                assert_the_rules(db, seen, response.text)
                opened += 1
                asked += len(seen)
    assert asked
    assert opened == len(w.people) * (len(urls) - 1) + 1  # only Owen opens the Budget


# The HTML -------------------------------------------------------------------------------------


def normalise(html: str) -> str:
    """The response as compared: tokens, versions, relative times and instants made constant,
    then whitespace collapsed. Fails if that touched a row's id or a view-only mark."""
    out = re.sub(r'"x-csrftoken": "[^"]*"', '"x-csrftoken": "CSRF"', html)
    out = re.sub(r'name="_csrf_token" value="[^"]*"', 'name="_csrf_token" value="CSRF"', out)
    out = re.sub(r'\?v=[^"&\s]*', "?v=", out)
    out = re.sub(r"just now|[0-9]+ min ago|[0-9]+ h ago", "WHEN", out)
    # The history's instants come from SQLite's clock (the `at` column's default).
    out = re.sub(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z", "INSTANT", out)
    out = re.sub(r"[0-9]{4}-[0-9]{2}-[0-9]{2} [0-9]{2}:[0-9]{2}:[0-9]{2} UTC", "INSTANT", out)
    out = re.sub(r"\s+", " ", out)
    out = re.sub(r">\s+<", "><", out).strip()
    rows = re.compile(r'id="task-[0-9]+"')
    assert Counter(rows.findall(html)) == Counter(rows.findall(out))
    for mark in MARKS:
        assert html.count(mark) == out.count(mark), mark
    return out


def matches_golden(name: str, html: str) -> None:
    got = normalise(html)
    path = GOLDEN / f"{name}.html"
    if WRITE:
        GOLDEN.mkdir(parents=True, exist_ok=True)
        path.write_text(got.replace("><", ">\n<") + "\n")
        return
    if not path.exists():
        pytest.fail(f"no golden {path.relative_to(ROOT)}; capture with CAIRN_GOLDEN=write")
    if path.read_text().replace("\n", "") != got:
        ACTUAL.mkdir(parents=True, exist_ok=True)
        actual = ACTUAL / path.name
        actual.write_text(got.replace("><", ">\n<") + "\n")
        pytest.fail(f"{name} differs from its golden; the normalised HTML is in {actual}")


Run = Callable[[Any, SimpleNamespace, dict[str, Any]], Any]


@dataclass(frozen=True)
class Case:
    """One request, as one person, compared with `tests/golden/rows/<name>.html`.

    `prepare` makes what the request needs (an activity row to restore) and returns it.
    `check` asserts what the case is there to show, beyond the golden.
    """

    name: str
    run: Run
    prepare: Callable[[Any, SimpleNamespace], dict[str, Any]] | None = None
    check: Callable[[SimpleNamespace, str], None] | None = None

    @property
    def viewer(self) -> str:
        return self.name.rsplit(".", 1)[1]


def htmx_get(url: Callable[[SimpleNamespace], str]) -> Run:
    return lambda browser, w, _: browser.get(url(w), headers=HTMX)


def full_get(url: Callable[[SimpleNamespace], str]) -> Run:
    return lambda browser, w, _: browser.get(url(w))


def htmx_post(
    url: Callable[[SimpleNamespace, dict[str, Any]], str],
    data: Callable[[SimpleNamespace], dict[str, str]],
    *,
    pane_open: str | None = None,
) -> Run:
    """A POST as htmx sends it, with the list the page shows (Conference's for `p`, My Tasks for
    `mine`); `pane_open` names the task whose pane the page shows."""

    def run(browser, w, made):
        sent = data(w)
        listed = f"/p/{sent['p']}" if "p" in sent else "/"
        pane = f"/t/{w.tasks[pane_open]}" if pane_open is not None else None
        return browser.post(url(w, made), sent, htmx=True, headers=on_list(listed, pane))

    return run


def in_list(w: SimpleNamespace, **data: str) -> dict[str, str]:
    """A request from the Conference's list (`p`), as its rows send it."""
    return {"p": str(w.projects["conference"]), **data}


def in_mine(_: SimpleNamespace, **data: str) -> dict[str, str]:
    """A request from My Tasks, as its rows send it."""
    return {"mine": "1", **data}


def comes_back_view_only(w: SimpleNamespace, html: str) -> None:
    """Ivy edited the task only through the Garden; once it's out of the Garden, its pane,
    redrawn beside her My Tasks, offers her nothing."""
    pane = html.split('<aside class="pane" id="pane"')[1]
    assert f'data-task-id="{w.tasks["shared"]}"' in pane and "done-btn--still" in pane
    assert "detail__title--text" in pane and 'name="title"' not in pane


OPENED = ("parent", "top_a", "mid_a", "top_t", "mid_t", "owned")


def rows_opened(db, w: SimpleNamespace) -> dict[str, Any]:
    """Tom, Ivy and Oz each opened every task with subtasks in the Conference, at every
    level, as their chevrons would store it."""
    with db.write() as conn:
        for person in ("tom", "ivy", "oz"):
            opened = sorted(w.tasks[name] for name in OPENED)
            set_own(conn, w.projects["conference"], w.people[person].id, "expanded", opened)
    return {}


def middle_opened(db, w: SimpleNamespace) -> dict[str, Any]:
    """Tom opened the desk's middle step before; its top is about to open."""
    with db.write() as conn:
        middle = [w.tasks["mid_t"]]
        set_own(conn, w.projects["conference"], w.people["tom"].id, "expanded", middle)
    return {}


def opened_by(person: str, *names: str) -> Callable[[Any, SimpleNamespace], dict[str, Any]]:
    """A `prepare`: this person opened these tasks in the Conference's list."""

    def prepare(db, w: SimpleNamespace) -> dict[str, Any]:
        with db.write() as conn:
            opened = sorted(w.tasks[name] for name in names)
            set_own(conn, w.projects["conference"], w.people[person].id, "expanded", opened)
        return {}

    return prepare


def laid_out(person: str, **view: Any) -> Callable[[Any, SimpleNamespace], dict[str, Any]]:
    """A `prepare`: this person's own view of the Conference (its board, say; a value may be a
    function of the world), with the tasks that have subtasks opened, which a board draws none
    of."""

    def prepare(db, w: SimpleNamespace) -> dict[str, Any]:
        with db.write() as conn:
            for key, value in view.items():
                value = value(w) if callable(value) else value
                set_own(conn, w.projects["conference"], w.people[person].id, key, value)
            opened = sorted(w.tasks[name] for name in OPENED)
            set_own(conn, w.projects["conference"], w.people[person].id, "expanded", opened)
        return {}

    return prepare


def graphed(db, w: SimpleNamespace) -> dict[str, Any]:
    """Tom's graph of the Conference: dated tasks and undated ones in the tray, the call
    waiting on the hall due after it (a late arrow), and the program a milestone waiting on
    the call and on the desk, which is undated."""
    laid_out("tom", layout="graph")(db, w)
    with db.write() as conn:
        tasks.update(conn, w.tasks["parent"], {"milestone": True})
        for blocker in ("owned", "top_t"):
            conn.execute(
                "INSERT INTO dependency (task_id, blocker_id) VALUES (?, ?)",
                (w.tasks["parent"], w.tasks[blocker]),
            )
    return {}


def waiting(db, w: SimpleNamespace) -> dict[str, Any]:
    """The Crew's call waits on the hall (as in every case), on the hidden money count (only
    Owen and Ada see it) and on the binned banner; the program waits on the call."""
    with db.write() as conn:
        for task, blocker in (
            ("owned", "hidden"),
            ("owned", "binned"),
            ("parent", "owned"),
        ):
            conn.execute(
                "INSERT INTO dependency (task_id, blocker_id) VALUES (?, ?)",
                (w.tasks[task], w.tasks[blocker]),
            )
    return {}


def milestones(db, w: SimpleNamespace) -> dict[str, Any]:
    """The Crew's call (which waits on the hall), Asa's signs and Ivy's invitation (the
    program's subtask) are milestones; the call also waits on its own proofreading, done (so
    its row carries both counts), on the hidden money count and on the binned banner, and Ivy
    opened the program in the Conference's list."""
    with db.write() as conn:
        for name in ("owned", "top_a", "child"):
            tasks.update(conn, w.tasks[name], {"milestone": True})
        tasks.set_done(conn, w.tasks["owned_sub"], True)
        for blocker in ("owned_sub", "hidden", "binned"):
            conn.execute(
                "INSERT INTO dependency (task_id, blocker_id) VALUES (?, ?)",
                (w.tasks["owned"], w.tasks[blocker]),
            )
        set_own(conn, w.projects["conference"], w.people["ivy"].id, "expanded", [w.tasks["parent"]])
    return {}


def conference(w: SimpleNamespace, *_: Any) -> str:
    return f"/p/{w.projects['conference']}"


def crew(w: SimpleNamespace, *_: Any) -> str:
    return f"/teams/{w.teams['crew']}"


def asa(w: SimpleNamespace, *_: Any) -> str:
    return f"/people/{w.people['asa'].id}"


def task_url(name: str, suffix: str = "") -> Callable[..., str]:
    return lambda w, *_: f"/t/{w.tasks[name]}{suffix}"


CASES = (
    # The three list pages, as htmx asks for them, and once each in full.
    *(Case(f"project-list.{who}", htmx_get(conference)) for who in ("ada", "tom", "oz")),
    *(Case(f"team.{who}", htmx_get(crew)) for who in ("ada", "tom", "oz")),
    *(Case(f"person.{who}", htmx_get(asa)) for who in ("ada", "tom", "oz")),
    *(Case(f"mine.{who}", htmx_get(lambda w: "/")) for who in ("ada", "tom", "asa", "ivy", "oz")),
    Case("project-list-full.tom", full_get(conference)),
    Case("team-full.tom", full_get(crew)),
    Case("person-full.tom", full_get(asa)),
    Case("mine-full.tom", full_get(lambda w: "/")),
    # A task opened beside its list, on a direct load.
    Case("task-full.tom", full_get(task_url("owned"))),
    Case("task-full-mine.ivy", full_get(task_url("child", "?mine=1"))),
    # A task's pane with what it waits on and what waits on it: for Tom, who may change it
    # (the Crew's), and for Oz, who may not.
    *(
        Case(f"task-dependencies.{who}", htmx_get(task_url("owned")), prepare=waiting)
        for who in ("tom", "oz")
    ),
    # A few answers, each the page redrawn (tests/test_redraw.py walks every change).
    Case(
        "add-task.uma",
        htmx_post(
            lambda w, _: f"{conference(w)}/tasks",
            lambda w: {"title": "Print the badges", "section": str(w.sections["program"])},
        ),
    ),
    Case(
        "complete-row-pane.tom",
        htmx_post(
            task_url("owned", "/complete"), lambda w: in_list(w, done="1"), pane_open="owned"
        ),
    ),
    Case(
        "complete-row-mine.tom",
        htmx_post(task_url("owned", "/complete"), lambda w: in_mine(w, done="1")),
    ),
    Case(
        "remove-home-mine.ivy",
        htmx_post(
            lambda w, _: f"/t/{w.tasks['shared']}/homes/{w.projects['garden']}/remove",
            lambda w: in_mine(w),
            pane_open="shared",
        ),
        check=comes_back_view_only,
    ),
    # A project's list with tasks opened to show their subtasks, and a chevron opening one.
    *(
        Case(f"project-list-expanded.{who}", htmx_get(conference), prepare=rows_opened)
        for who in ("tom", "ivy", "oz")
    ),
    Case(
        "expand.tom",
        htmx_post(
            lambda w, _: f"{conference(w)}/view/expanded/{w.tasks['top_t']}",
            lambda w: in_list(w, open="1"),
        ),
        prepare=middle_opened,
    ),
    # Working in subtask rows: a new one under its open parent, one ticked in the pane.
    Case(
        "add-subtask-row.asa",
        htmx_post(
            task_url("parent", "/subtasks"),
            lambda w: in_list(w, title="Book the caterer"),
        ),
        prepare=opened_by("asa", "parent"),
    ),
    # Milestones: their rows (a control for Tom, the Crew's, and still for Oz), a subtask row
    # under its opened parent, My Tasks, a person's page, their panes, a parent's pane with a
    # milestone's line, and marking one from its pane.
    *(
        Case(f"milestone-list.{who}", htmx_get(conference), prepare=milestones)
        for who in ("tom", "ivy", "oz")
    ),
    Case("milestone-mine.asa", htmx_get(lambda w: "/"), prepare=milestones),
    Case("milestone-person.oz", htmx_get(asa), prepare=milestones),
    *(
        Case(f"milestone-task.{who}", htmx_get(task_url("owned")), prepare=milestones)
        for who in ("tom", "oz")
    ),
    Case("milestone-parent.ivy", htmx_get(task_url("parent")), prepare=milestones),
    Case(
        "mark-milestone.tom",
        htmx_post(
            task_url("owned_sub"), lambda w: in_list(w, milestone="1"), pane_open="owned_sub"
        ),
    ),
    # A project's board: Tom's, who edits the Crew's tasks, and Oz's, who only reads it.
    *(
        Case(f"project-board.{who}", htmx_get(conference), prepare=laid_out(who, layout="board"))
        for who in ("tom", "oz")
    ),
    # Tom's board by Stage: a column per option and "No value", the drops that set it.
    Case(
        "project-board-stage.tom",
        htmx_get(conference),
        prepare=laid_out("tom", layout="board", group=lambda w: f"field:{w.fields['stage']}"),
    ),
    # Tom's graph: a lane per section, the tray, a late arrow, a milestone and its rule.
    Case("project-graph.tom", htmx_get(conference), prepare=graphed),
    # Tom's graph by Stage: a lane per option and "No value", each headed by a swatch.
    Case(
        "project-graph-stage.tom",
        htmx_get(conference),
        prepare=laid_out("tom", layout="graph", group=lambda w: f"field:{w.fields['stage']}"),
    ),
    Case(
        "complete-subtask-pane-open.tom",
        htmx_post(
            task_url("mid_t", "/complete"), lambda w: in_list(w, done="1"), pane_open="top_t"
        ),
        prepare=opened_by("tom", "top_t"),
    ),
)


@pytest.mark.parametrize("case", CASES, ids=lambda case: case.name)
def test_a_view_draws_what_it_drew(client, browser, db, world, case):
    """The response matches its golden, and every answer it used is the rule's."""
    made = case.prepare(db, world) if case.prepare else {}
    sign_in(browser, case.viewer)
    with answers_used(client) as seen:
        response = case.run(browser, world, made)
    assert response.status_code == 200, response.text
    assert_the_rules(db, seen, response.text)
    if case.check:
        case.check(world, response.text)
    matches_golden(case.name, response.text)


def test_every_golden_is_a_case():
    """No golden is missing, and none is left that no case reads."""
    expected = {f"{case.name}.html" for case in CASES} | {"rights.json"}
    assert len(expected) == len(CASES) + 1  # names are unique
    present = {path.name for path in GOLDEN.iterdir()} if GOLDEN.exists() else set()
    assert present == expected, {"missing": expected - present, "unread": present - expected}
