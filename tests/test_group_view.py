"""A grouped list on its page: lanes inside each section, drawn like their values, the view
control's grouping, the lane's add row, what a view-only person sees, and what it costs.

Page tests read what the page rendered (each lane's rows, its add row's hidden `group` and
`value` and its `hx-target`) and post exactly that, never a form the test builds itself. Bo
edits the board by name; Cy and Di only see it; Ada owns it and is an admin.
"""

# The made-up people of tests/test_editing.py are its fixtures, used here by name.
# ruff: noqa: F811

from __future__ import annotations

import html as markup
import re
from dataclasses import dataclass
from types import SimpleNamespace

import pytest

from cairn.db import activity, editing, fields, sections, tasks, teams, views
from cairn.db.editing import Action
from tests.test_editing import api_for, db, edit_controls, main_part, people  # noqa: F401
from tests.test_projects import HTMX, make_editor, make_project, on_list, sign_in
from tests.test_row_rights import statements, unsettled_asks

# Each task: (section, stage option, assignee, owning team, lead, due, squad). People by
# username. The squad (a team column) is never the task's owning team.
BOARD = {
    "Loose end": (None, "Draft", "bo", "Crew", "cy", "2026-12-01", "Desk"),
    "Write the call": ("Program", "Draft", "cy", "Crew", "bo", "2026-12-11", "Desk"),
    "Book the keynote": ("Program", "Review", None, "Desk", None, None, "Crew"),
    "Print the schedule": ("Program", None, "eve", None, "eve", "2026-12-04", None),
    "Old idea": ("Program", "Retired", "bo", "Desk", "cy", "2026-12-20", "Crew"),
    "Sign the lease": ("Venue", "Review", "bo", "Crew", None, "2026-12-20", None),
    "Find chairs": ("Venue", None, None, None, "bo", "2026-12-02", "Crew"),
}
OPTIONS = (("Draft", "sky"), ("Review", "butter"), ("Retired", "rose"), ("Done", "mint"))


@pytest.fixture
def board(db, people):
    """Ada's public Board: a loose task, then Program, Venue and an empty Later, with columns
    Stage (a single select, Retired archived), Lead (a person), Squad (a team), Tags (a multi
    select), Notes (text) and When (a date); teams Crew and Desk; Eve, who is disabled,
    holds two values. Bo is its editor by name."""
    ada, bo, cy, _ = people
    project = make_project(db, ada, "Board")
    make_editor(db, project, bo)
    with db.write() as conn:
        eve = tasks_person(conn)
        who = {"bo": bo.id, "cy": cy.id, "eve": eve}
        # Made out of name order, so lanes by id would run Desk before Crew.
        desk = teams.create(conn, name="Desk", colour="sky")
        crew = teams.create(conn, name="Crew", colour="mint")
        squads = {"Crew": crew, "Desk": desk}
        where = {None: None}
        for name in ("Program", "Venue", "Later"):
            where[name] = sections.create(conn, project, name)

        def column(name: str, kind: str) -> int:
            field_id = fields.create(conn, name=name, type=kind, created_by=ada.id)
            fields.add_column(conn, project, field_id)
            return field_id

        stage = column("Stage", "single_select")
        options = {label: fields.add_option(conn, stage, label, c) for label, c in OPTIONS}
        lead = column("Lead", "person")
        squad = column("Squad", "team")
        tags = column("Tags", "multi_select")
        notes = column("Notes", "text")
        when = column("When", "date")
        stage_f, lead_f = fields.get(conn, stage), fields.get(conn, lead)
        squad_f = fields.get(conn, squad)
        ids = {}
        for title, (section, option, assignee, team, person, due, crew) in BOARD.items():
            ids[title] = tasks.create(
                conn, title=title, created_by=ada.id, project_id=project, section_id=where[section]
            )
            tasks.update(
                conn,
                ids[title],
                {
                    "assignee_id": who[assignee] if assignee else None,
                    "team_id": squads[team] if team else None,
                    "due_date": due,
                },
            )
            if option:
                fields.set_value(conn, ids[title], stage_f, str(options[option]))
            if person:
                fields.set_value(conn, ids[title], lead_f, str(who[person]))
            if crew:
                fields.set_value(conn, ids[title], squad_f, str(squads[crew]))
        fields.archive_option(conn, options["Retired"])
        conn.execute("UPDATE user SET disabled = 1 WHERE id = ?", (eve,))
    return SimpleNamespace(
        project=project,
        who=who,
        squads=squads,
        where=where,
        stage=stage,
        options=options,
        lead=lead,
        squad=squad,
        tags=tags,
        notes=notes,
        when=when,
        ids=ids,
    )


def tasks_person(conn) -> int:
    from cairn.db import users

    return users.create(
        conn,
        username="eve",
        display_name="Eve Example",
        email="eve@example.org",
        password_hash="x",
    )


def keys(b) -> list[str]:
    return ["team", "assignee", f"field:{b.stage}", f"field:{b.lead}", f"field:{b.squad}"]


def listing(browser, project: int) -> str:
    got = browser.get(f"/p/{project}", headers=HTMX)
    assert got.status_code == 200, got.text
    return main_part(got.text)


def choose(browser, project: int, **data: str) -> str:
    """Pick a grouping (and a sort) for your own view, as the control's items post them."""
    got = browser.post(f"/p/{project}/view", data, htmx=True, headers=on_list(f"/p/{project}"))
    assert got.status_code == 200, got.text
    return main_part(got.text)


@dataclass
class Drawn:
    """One lane as the page drew it."""

    section: str  # a section's id, or "" for the tasks in no section
    head: str  # the header's HTML
    count: int
    rows_id: str
    data_lane: str
    tasks: list[int]
    form: dict[str, str] | None  # the add row: its hx-post, hx-target and hidden inputs


def sections_of(page: str) -> list[tuple[str, str]]:
    """(section id or "", its HTML) for each section the page drew, in order."""
    out = []
    for chunk in re.split(r'(?=<section class="section)', page)[1:]:
        found = re.search(r'data-section-id="(\d+)"', chunk.split(">", 1)[0])
        out.append((found[1] if found else "", chunk))
    return out


def form_of(html: str) -> dict[str, str] | None:
    found = re.search(r'<form class="add-task"([^>]*)>(.*?)</form>', html, flags=re.S)
    if not found:
        return None
    attrs = dict(re.findall(r'([\w:-]+)="([^"]*)"', found[1]))
    form = {"hx-post": attrs["hx-post"], "hx-target": attrs["hx-target"]}
    for name, value in re.findall(r'<input type="hidden" name="(\w+)" value="([^"]*)"', found[2]):
        form[name] = markup.unescape(value)
    return form


def lanes_of(page: str) -> list[Drawn]:
    out = []
    for section, chunk in sections_of(page):
        for lane in re.split(r'(?=<div class="lane[ "])', chunk)[1:]:
            head = re.search(r'<h3 class="lane__head">(.*?)</h3>', lane, flags=re.S)[1]
            rows = re.search(r'<div class="rows" id="([^"]+)"([^>]*)>', lane)
            out.append(
                Drawn(
                    section=section,
                    head=head,
                    count=int(re.search(r'<span class="lane__count">(\d+)</span>', head)[1]),
                    rows_id=rows[1],
                    data_lane=re.search(r'data-lane="([^"]*)"', rows[2])[1],
                    tasks=[int(t) for t in re.findall(r'id="task-(\d+)"', lane)],
                    form=form_of(lane),
                )
            )
    return out


def order(page: str) -> list[int]:
    return [int(t) for t in re.findall(r'id="task-(\d+)"', page)]


def value_name(b, key: str, title: str) -> str | None:
    """The name of a task's value under a grouping, as the fixture set it."""
    _, option, assignee, team, person, _, crew = BOARD[title]
    raw = {
        "team": team,
        "assignee": assignee,
        f"field:{b.stage}": option,
        f"field:{b.squad}": crew,
    }.get(key, person)
    if raw is None:
        return None
    return {"bo": "Bo Example", "cy": "Cy Example", "eve": "Eve Example"}.get(raw, raw)


# lanes, drawn like their values -------------------------------------------------------------------


def test_a_grouped_page_draws_a_lane_per_value_per_section(db, people, board, browser):
    """Grouped by each key, every section (and the tasks in no section) has one lane per value
    present, each header naming its value and counting its rows, and every task is in the
    lane of its value; an empty section draws no lane and one plain add row."""
    b = board
    sign_in(browser, "bo")
    titles = {v: k for k, v in b.ids.items()}
    for key in keys(b):
        page = choose(browser, b.project, group=key)
        drawn = lanes_of(page)
        assert drawn, key
        assert sorted(t for lane in drawn for t in lane.tasks) == sorted(b.ids.values()), key
        for lane in drawn:
            assert lane.tasks and lane.count == len(lane.tasks), (key, lane.head)
            names = {value_name(b, key, titles[t]) for t in lane.tasks}
            assert len(names) == 1, (key, names)
            (name,) = names
            text = re.sub(r"<[^>]+>", " ", lane.head)
            assert (name or "No value") in text, (key, text)
            sid = {str(v): k for k, v in b.where.items() if v}.get(lane.section)
            assert all(BOARD[titles[t]][0] == sid for t in lane.tasks), key
            assert "hx-" not in lane.head, key
        if key != f"field:{b.stage}":
            # Every lane but an option's runs by its value's name ignoring case, "No value" last.
            program = [
                value_name(b, key, titles[lane.tasks[0]])
                for lane in drawn
                if lane.section == str(b.where["Program"])
            ]
            named = [name for name in program if name]
            assert len(named) >= 2, key
            assert program == sorted(named, key=str.casefold) + [None] * (
                len(program) - len(named)
            ), key
        later = dict(sections_of(page))[str(b.where["Later"])]
        assert '<div class="lane' not in later
        assert len(re.findall(r'<form class="add-task"', later)) == 1
        assert '<input type="hidden" name="group"' not in later


def test_person_lanes_run_by_name_not_by_when_the_person_was_made(
    client, db, people, board, browser
):
    """The board's people were made in name order, so one more, Abe, is made last and named
    first: as the assignee and the Lead of a Program task, his lanes still come first on the
    page, by name, with "No value" last, and the page's order is the API's."""
    from cairn.db import users

    b = board
    write = b.ids["Write the call"]
    with db.write() as conn:
        abe = users.create(
            conn,
            username="abe",
            display_name="Abe Example",
            email="abe@example.org",
            password_hash="x",
        )
        tasks.update(conn, write, {"assignee_id": abe})
        fields.set_value(conn, write, fields.get(conn, b.lead), str(abe))
    assert abe > max(b.who.values())
    titles = {v: k for k, v in b.ids.items()}
    names = {"assignee": "Abe Example", f"field:{b.lead}": "Abe Example"}
    api = api_for(client, browser, "bo")
    sign_in(browser, "bo")
    for key in ("assignee", f"field:{b.lead}"):
        page = choose(browser, b.project, group=key)
        program = [
            names[key] if lane.tasks[0] == write else value_name(b, key, titles[lane.tasks[0]])
            for lane in lanes_of(page)
            if lane.section == str(b.where["Program"])
        ]
        named = [name for name in program if name]
        assert len(named) == 3 and program[0] == "Abe Example", (key, program)
        assert program == [*sorted(named, key=str.casefold), None], (key, program)
        answer = api("GET", f"/projects/{b.project}/tasks?group={key}")
        assert order(page) == [task["id"] for task in answer.json()], key


def test_a_header_draws_its_value_as_it_is_drawn_elsewhere(db, people, board, browser):
    """An option's lane draws the option's colour pill, a team's the team's (owning team and a
    team column alike), a person's their avatar and name; "No value" an outlined pill."""
    b = board
    sign_in(browser, "bo")
    heads = {
        key: [lane.head for lane in lanes_of(choose(browser, b.project, group=key))]
        for key in keys(b)
    }
    stage = heads[f"field:{b.stage}"]
    assert any('class="pill c-sky"' in h and ">Draft<" in h for h in stage)
    assert any('class="pill c-butter"' in h and ">Review<" in h for h in stage)
    assert any('class="pill pill--none"' in h and ">No value<" in h for h in stage)
    assert any('class="pill c-mint"' in h and ">Crew<" in h for h in heads["team"])
    squad = heads[f"field:{b.squad}"]
    assert any('class="pill c-sky"' in h and ">Desk<" in h for h in squad)
    assert any('class="pill c-mint"' in h and ">Crew<" in h for h in squad)
    assert any('class="pill pill--none"' in h and ">No value<" in h for h in squad)
    for key in ("assignee", f"field:{b.lead}"):
        person = [h for h in heads[key] if "Cy Example" in h]
        assert person and 'class="avatar' in person[0] and "person-chip" in person[0], key
        assert "person-chip__btn" not in "".join(heads[key])


@pytest.mark.parametrize("sort", ["manual", "due:desc"])
def test_the_page_order_is_the_apis(client, db, people, board, browser, sort):
    """For every grouping, under the manual order and a sort, the page draws the tasks in the
    order `/api/v1` gives them."""
    b = board
    api = api_for(client, browser, "bo")
    sign_in(browser, "bo")
    for key in keys(b):
        page = choose(browser, b.project, group=key, sort=sort)
        answer = api("GET", f"/projects/{b.project}/tasks?group={key}&sort={sort}")
        assert answer.status_code == 200
        assert order(page) == [t["id"] for t in answer.json()], (key, sort)


# the view control ---------------------------------------------------------------------------------


def group_items(page: str) -> list[tuple[str, str, bool]]:
    """The control's Group by items: (the key each posts, its name, whether it is marked)."""
    return [
        (key, markup.unescape(name), "is-on" in cls)
        for cls, key, name in re.findall(
            r'<button class="picker__item([^"]*)" type="button" hx-post="/p/\d+/view"'
            r' hx-vals=\'\{"group": "([^"]+)"\}\'[^>]*><span class="picker__label">([^<]+)</span>',
            page,
        )
    ]


def label(page: str) -> str:
    found = re.search(r'<button class="btn btn--small btn--quiet view-sort.*?</button>', page, re.S)
    return " ".join(re.sub(r"<[^>]+>", " ", found[0]).split())


@pytest.mark.parametrize("viewer", ["bo", "cy"])
def test_the_control_offers_exactly_the_groupings(db, people, board, browser, viewer):
    """Every viewer's control lists None, Owning team, Assignee and each single-select, person
    and team column by name, marks the current one, and names it after the order."""
    b = board
    sign_in(browser, viewer)
    page = listing(browser, b.project)
    want = [
        ("none", "None"),
        ("team", "Owning team"),
        ("assignee", "Assignee"),
        (f"field:{b.stage}", "Stage"),
        (f"field:{b.lead}", "Lead"),
        (f"field:{b.squad}", "Squad"),
    ]
    assert [(k, n) for k, n, _ in group_items(page)] == want
    assert [on for *_, on in group_items(page)] == [True, False, False, False, False, False]
    assert label(page) == "Manual order"
    page = choose(browser, b.project, group=f"field:{b.stage}")
    assert [on for *_, on in group_items(page)] == [False, False, False, True, False, False]
    assert label(page) == "Manual order · Grouped by Stage"
    page = choose(browser, b.project, group=f"field:{b.squad}")
    assert [on for *_, on in group_items(page)] == [False, False, False, False, False, True]
    assert label(page) == "Manual order · Grouped by Squad"
    page = choose(browser, b.project, group="team", sort="due")
    assert label(page) == "Due date ↑ , ascending · Grouped by owning team"
    assert choose(browser, b.project, group="none").count('class="lane') == 0


def test_a_grouping_that_isnt_the_lists_is_refused(db, people, board, browser):
    """The view route refuses a grouping the list doesn't offer, in the words the API uses,
    and keeps nothing."""
    b = board
    _, _, cy, _ = people
    sign_in(browser, "cy")
    for group in (f"field:{b.tags}", f"field:{b.notes}", "Team", "field:99999"):
        got = browser.post(
            f"/p/{b.project}/view", {"group": group}, htmx=True, headers=on_list(f"/p/{b.project}")
        )
        assert got.status_code == 400
        assert got.text == f"group: \"{group}\" isn't one of this list's groupings."
    assert views.effective(db.read, b.project, cy.id).values == {}


def test_an_editor_makes_the_projects_grouping(db, people, board, browser):
    """ "Make this the project's view" posts the sort and the grouping; the grouping's default
    writes one activity row; Cy, with no grouping of her own, sees it; Bo's own goes; "Reset"
    shows while a person has their own grouping, and drops it."""
    b = board
    _, bo, cy, _ = people
    sign_in(browser, "bo")
    page = choose(browser, b.project, group="team")
    made = re.search(r'hx-post="/p/\d+/view/default" hx-vals=\'([^\']+)\'', page)
    sent = '{"sort": "manual", "group": "team", "layout": "list"}'
    assert made and markup.unescape(made[1]) == sent
    assert "Reset to the project" in page
    got = browser.post(
        f"/p/{b.project}/view/default",
        {"sort": "manual", "group": "team"},
        htmx=True,
        headers=on_list(f"/p/{b.project}"),
    )
    assert got.status_code == 200
    assert "Reset to the project" not in got.text
    assert views.effective(db.read, b.project, bo.id).own == frozenset()
    logged = [
        (r["field"], r["before"], r["after"])
        for r in activity.of_project(db.read, b.project)
        if r["field"] in ("sort", "group")
    ]
    assert logged == [("group", '"none"', '"team"')]
    sign_in(browser, "cy")
    assert lanes_of(listing(browser, b.project))
    page = choose(browser, b.project, group="assignee")
    assert "Reset to the project" in page
    got = browser.post(
        f"/p/{b.project}/view/reset", {}, htmx=True, headers=on_list(f"/p/{b.project}")
    )
    assert {lane.data_lane.split(":")[0] for lane in lanes_of(got.text)} == {"team"}
    assert views.effective(db.read, b.project, cy.id).own == frozenset()


def test_only_an_editor_makes_the_projects_grouping(db, people, board, browser):
    b = board
    sign_in(browser, "cy")
    got = browser.post(
        f"/p/{b.project}/view/default",
        {"group": "team"},
        htmx=True,
        headers=on_list(f"/p/{b.project}"),
    )
    assert got.status_code == 403
    assert views.default(db.read, b.project, "group") is None


# a stale grouping on the page ---------------------------------------------------------------------


def test_a_stale_grouping_draws_the_default_then_none(db, people, board, browser):
    """A person's own grouping on a column the project no longer shows draws the project's
    default lanes, the control naming the default's grouping and offering "Reset"; a stale
    default with no own grouping draws no lanes and the control names none."""
    b = board
    _, _, cy, _ = people
    with db.write() as conn:
        views.set_default(conn, b.project, "group", "team", "none")
        views.set_own(conn, b.project, cy.id, "group", f"field:{b.lead}")
        fields.remove_column(conn, b.project, b.lead)
    sign_in(browser, "cy")
    page = listing(browser, b.project)
    assert {lane.data_lane.split(":")[0] for lane in lanes_of(page)} == {"team"}
    assert label(page) == "Manual order · Grouped by owning team"
    assert "Reset to the project" in page
    with db.write() as conn:
        views.drop_own(conn, b.project, cy.id, ["group"])
        views.set_default(conn, b.project, "group", f"field:{b.stage}", "none")
        fields.remove_column(conn, b.project, b.stage)
    page = listing(browser, b.project)
    assert not lanes_of(page)
    assert label(page) == "Manual order"
    assert next(on for *_, on in group_items(page)) is True


# adding in a lane ---------------------------------------------------------------------------------


def history(db, task_id: int) -> list[tuple[str, object]]:
    return [
        (r["field"], r["after"])
        for r in db.read.execute(
            "SELECT field, after FROM activity WHERE target_kind = 'task' AND target_id = ?"
            " ORDER BY id",
            (task_id,),
        )
    ]


def test_an_editor_adds_a_task_in_each_lane(db, people, board, browser):
    """Every lane but an archived option's and a disabled person's has an add row; its form
    names its own section and value and targets its own rows; posting exactly that makes a
    task in that section with the value set, its history "created" and the value. The
    "No value" lane's form sets nothing."""
    b = board
    sign_in(browser, "bo")
    for key in keys(b):
        page = choose(browser, b.project, group=key)
        for n, lane in enumerate(lanes_of(page)):
            text = " ".join(re.sub(r"<[^>]+>", " ", lane.head).split())
            closed = "Retired" in text or "Eve Example" in text
            assert (lane.form is None) == closed, (key, text)
            if closed:
                continue
            form = lane.form
            assert form["hx-target"] == f"#{lane.rows_id}"
            assert form["section"] == lane.section
            value = lane.data_lane.rsplit(":", 1)[1]
            if value == "none":
                assert "group" not in form and "value" not in form, key
            else:
                assert (form["group"], form["value"]) == (key, value)
            title = f"New {n} for {key}"
            data = {k: v for k, v in form.items() if not k.startswith("hx-")}
            sent = {**data, "title": title}
            got = browser.post(form["hx-post"], sent, htmx=True, headers=on_list(f"/p/{b.project}"))
            assert got.status_code == 200, got.text
            made = db.read.execute("SELECT id FROM task WHERE title = ?", (title,)).fetchone()[0]
            home = tasks.home(db.read, made, b.project)
            assert str(home["section_id"] or "") == lane.section
            row = tasks.get(db.read, made)
            logged = history(db, made)
            assert logged[0] == ("created", "true")
            if value == "none":
                assert logged == [("created", "true")]
            elif key in ("team", "assignee"):
                assert row[f"{key if key == 'team' else 'assignee'}_id"] == int(value)
                assert logged[1][0] == f"{'team_id' if key == 'team' else 'assignee_id'}"
            else:
                field_id = int(key.split(":")[1])
                held = fields.value(db.read, made, field_id)
                got_id = (held.option or held.person or held.team)["id"]
                assert got_id == int(value)
                assert logged[1][0] == key


def lane_form(browser, b, key: str, value: str) -> dict[str, str]:
    page = choose(browser, b.project, group=key)
    lane = next(lane for lane in lanes_of(page) if lane.data_lane == f"{key}:{value}")
    return {k: v for k, v in lane.form.items() if not k.startswith("hx-")}


def test_a_lane_add_that_cant_be_made_leaves_nothing(db, people, board, browser, monkeypatch):
    """A non-editor's post is a 403, a group the list doesn't offer a 400, and an add whose
    value the rule refuses (here, with assigning refused) a 403; none leaves a task."""
    b = board
    cy = b.who["cy"]
    sign_in(browser, "bo")
    form = lane_form(browser, b, "assignee", str(cy))
    count = lambda: db.read.execute("SELECT count(*) FROM task").fetchone()[0]  # noqa: E731
    before = count()
    url = f"/p/{b.project}/tasks"
    got = browser.post(url, {**form, "group": f"field:{b.tags}", "title": "Bad"}, htmx=True)
    assert got.status_code == 400
    assert got.text == f"group: \"field:{b.tags}\" isn't one of this list's groupings."
    real = editing.can_edit

    def no_assigning(conn, user, target, action):
        return False if Action(action) == Action.ASSIGN else real(conn, user, target, action)

    monkeypatch.setattr(editing, "can_edit", no_assigning)
    got = browser.post(url, {**form, "title": "Refused"}, htmx=True)
    assert got.status_code == 403
    monkeypatch.setattr(editing, "can_edit", real)
    sign_in(browser, "cy")
    got = browser.post(url, {**form, "title": "Not mine"}, htmx=True)
    assert got.status_code == 403
    assert count() == before


def test_a_field_lane_add_the_task_rule_refuses_leaves_nothing(
    db, people, board, browser, monkeypatch
):
    """A field lane's add asks the rule for the new task's fields, apart from adding to the
    project: with that answer refused (adding still allowed), the post is a 403 naming the
    task's fields, and no task, value or history row is left."""
    b = board
    stage = f"field:{b.stage}"
    sign_in(browser, "bo")
    form = lane_form(browser, b, stage, str(b.options["Draft"]))
    count = lambda table: db.read.execute(f"SELECT count(*) FROM {table}").fetchone()[0]  # noqa: E731
    before = {
        table: count(table) for table in ("task", "task_value", "task_value_option", "activity")
    }
    real = editing.can_edit

    def no_task_edits(conn, user, target, action):
        return False if Action(action) == Action.TASK else real(conn, user, target, action)

    monkeypatch.setattr(editing, "can_edit", no_task_edits)
    got = browser.post(f"/p/{b.project}/tasks", {**form, "title": "Refused"}, htmx=True)
    assert got.status_code == 403
    assert editing.refusal(Action.TASK, "this task's fields") in got.text
    assert {table: count(table) for table in before} == before


# a view-only person -------------------------------------------------------------------------------


def test_a_view_only_person_sees_lanes_and_nothing_to_edit(db, people, board, browser):
    """Di, who only sees the board (nothing on it is hers), gets every lane's header, count and
    fold toggle, every cell in the view-only marks, and no add row, grip, Sortable or edit
    control."""
    b = board
    sign_in(browser, "di")
    for key in keys(b):
        page = choose(browser, b.project, group=key)
        drawn = lanes_of(page)
        assert drawn and all(lane.form is None for lane in drawn)
        assert all("data-collapse" in lane.head for lane in drawn)
        assert edit_controls(page) == [], key
        assert page.count("task-row__title--text") == len(b.ids)
        assert "fval--still" in page and "data-sortable" not in page


# grouped asks the rule no more --------------------------------------------------------------------


FAR = 100_000  # past every task's id


def far(conn, table: str, made: int, k: int) -> int:
    """Move a row just made to id `FAR + k`, so its id names no task on the page and an answer
    asked by a value's id can't pass for one settled by a task's."""
    conn.execute(f"UPDATE {table} SET id = ? WHERE id = ?", (FAR + k, made))
    return FAR + k


def more_rows(db, b, start: int, stop: int) -> None:
    """Rows `start` to `stop`, each with its own team and its own option, so lanes multiply;
    those teams' and options' ids fall outside the tasks'."""
    with db.write() as conn:
        stage = fields.get(conn, b.stage)
        for k in range(start, stop):
            made = tasks.create(
                conn,
                title=f"Row {k}",
                created_by=b.who["bo"],
                project_id=b.project,
                section_id=(b.where["Program"], b.where["Venue"], None)[k % 3],
            )
            team = far(conn, "team", teams.create(conn, name=f"Team {k}", colour="mint"), k)
            tasks.update(conn, made, {"team_id": team, "assignee_id": b.who["cy"]})
            option = far(
                conn, "field_option", fields.add_option(conn, b.stage, f"Option {k}", "sky"), k
            )
            fields.set_value(conn, made, stage, str(option))
    assert db.read.execute("SELECT max(id) FROM task").fetchone()[0] < FAR


@pytest.mark.parametrize("layout", ["list", "board", "graph"])
@pytest.mark.parametrize("viewer", ["bo", "di"])
def test_a_grouped_list_asks_the_rule_no_more_than_ungrouped(
    client, db, people, board, browser, monkeypatch, viewer, layout
):
    """Grouped by each key, a page's rights statements are at most the ungrouped page's, at
    2 extra rows and at 40, and its totals don't grow as rows and lanes multiply; every answer
    it reads was settled before it rendered. The same for the board, whose columns are the
    lanes, and which asks no more than the list grouped the same way; and for the graph, which
    spends exactly the list's statements, its arrows included."""
    b = board
    sign_in(browser, viewer)
    url = f"/p/{b.project}"

    def measure(group: str, shown: str = layout) -> tuple[int, int, int]:
        choose(browser, b.project, group=group, layout=shown)
        browser.get(url, headers=HTMX)  # once unmeasured: every reader opened
        with unsettled_asks(client) as missed, statements(db, monkeypatch) as seen:
            got = browser.get(url, headers=HTMX)
        assert got.status_code == 200 and not missed, missed
        page = main_part(got.text)
        lanes = (
            page.count('class="board__col"')
            if shown == "board"
            else page.count('class="graph__band')
            if shown == "graph"
            else len(lanes_of(page))
        )
        return sum(s.rights for s in seen), len(seen), lanes

    counts = {}
    for n, (start, stop) in ((2, (0, 2)), (40, (2, 40))):
        more_rows(db, b, start, stop)
        plain_rights, _, _ = measure("none")
        assert plain_rights >= 1
        for key in ("team", f"field:{b.stage}", "assignee"):
            rights, total, lanes = measure(key)
            assert rights <= plain_rights, (key, n)
            counts[(key, n)] = (total, lanes)
            if layout == "board":
                assert rights <= measure(key, "list")[0], (key, n)
            if layout == "graph":
                assert total == measure(key, "list")[1], (key, n)
    for key in ("team", f"field:{b.stage}"):
        if layout != "graph":  # the graph's lanes are its sections until it draws values
            assert counts[(key, 40)][1] > counts[(key, 2)][1] + 30, key  # the lanes multiplied
        assert counts[(key, 40)][0] == counts[(key, 2)][0], key
