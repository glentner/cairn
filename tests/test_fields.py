"""Slice 6: custom fields (B11), every type, through the app."""

from __future__ import annotations

import re

import pytest

from cairn.auth import passwords
from cairn.db import fields, tasks, teams, users
from tests.test_projects import HTMX, PASSWORD, make_project, make_task, on_list, plan, sign_in


@pytest.fixture
def db(client):
    return client.app.state.db


@pytest.fixture
def people(db):
    """Three made-up people: Ada (an admin), Bo and Cy, each with an Inbox."""
    hashed = passwords.hash_password(PASSWORD)
    with db.write() as conn:
        made = [
            users.create(
                conn,
                username=name,
                display_name=f"{name.capitalize()} Example",
                email=f"{name}@example.org",
                password_hash=hashed,
                is_admin=name == "ada",
            )
            for name in ("ada", "bo", "cy")
        ]
    return tuple(users.get(db.read, u) for u in made)


def add_field(browser, project_id: int, name: str, kind: str, **extra) -> int:
    """Make a new field through the "+" dialog; it lands as the project's last column."""
    answer = browser.post(
        f"/p/{project_id}/fields",
        {"name": name, "type": kind, **extra},
        htmx=True,
        headers=on_list(f"/p/{project_id}"),
    )
    assert answer.status_code == 200, answer.text
    assert answer.headers["hx-retarget"] == "#main"
    found = browser.client.app.state.db.read.execute(
        "SELECT id FROM field WHERE name = ?", (name,)
    ).fetchall()
    assert len(found) == 1
    return found[0]["id"]


def option_ids(db, field_id: int) -> dict[str, int]:
    return {o["label"]: o["id"] for o in fields.options(db.read, field_id, archived=True)}


def value_of(db, task_id: int, field_id: int):
    return fields.value(db.read, task_id, field_id)


def set_value(browser, task_id: int, field_id: int, value: str, *, where="row", p=None):
    """A value set on project `p`'s list, from the task's row or with its pane open."""
    pane = f"/t/{task_id}" if where == "pane" else None
    headers = on_list(f"/p/{p}", pane) if p else {}
    url = f"/t/{task_id}/fields/{field_id}"
    return browser.post(url, {"value": value}, htmx=True, headers=headers)


def stored_rows(db, task_id: int) -> list[tuple]:
    rows = db.read.execute(
        "SELECT field_id, value_text, value_number, option_id, user_id, team_id FROM task_value"
        " WHERE task_id = ? ORDER BY field_id",
        (task_id,),
    )
    chosen = db.read.execute(
        "SELECT field_id, option_id FROM task_value_option WHERE task_id = ? ORDER BY option_id",
        (task_id,),
    )
    return [tuple(r) for r in rows] + [tuple(r) for r in chosen]


# §5 step 4: one field of each type, added to the public project and edited in the list ------


def test_spike_step_4_every_type_edited_in_the_list(db, people, browser):
    ada, bo, cy = people
    club = make_project(db, ada, "Garden club")
    task = make_task(db, ada, club, "Plan the spring beds")
    with db.write() as conn:
        diggers = teams.create(conn, name="Diggers", colour="sand")
        planters = teams.create(conn, name="Planters", colour="mint")
    sign_in(browser, "ada")

    # The "+" opens the dialog: every kind on offer, and the library so far (none).
    dialog = browser.get(f"/p/{club}/fields/new", headers={"hx-request": "true"})
    assert dialog.status_code == 200
    for label in fields.TYPES.values():
        assert label in dialog.text
    assert "From the library" not in dialog.text

    notes = add_field(browser, club, "Notes", "text")
    hours = add_field(browser, club, "Estimate", "number", precision="1", unit="h")
    sow = add_field(browser, club, "Sow by", "date")
    meet = add_field(browser, club, "Meet at", "datetime")
    stage = add_field(
        browser, club, "Stage", "single_select", options="Seed\nSprout\n\nBloom\nSprout"
    )
    tags = add_field(browser, club, "Tags", "multi_select", options="Shade\nSun\nWater")
    lead = add_field(browser, club, "Lead", "person")
    crew = add_field(browser, club, "Crew", "team")

    shown = fields.columns(db.read, club)
    assert [f.name for f in shown] == [
        "Notes", "Estimate", "Sow by", "Meet at", "Stage", "Tags", "Lead", "Crew",
    ]  # fmt: skip
    assert {f.type for f in shown} == set(fields.TYPES)
    assert fields.get(db.read, hours).settings == {"precision": 1, "unit": "h"}
    assert list(option_ids(db, stage)) == ["Seed", "Sprout", "Bloom"]  # blanks, repeats dropped
    stages = option_ids(db, stage)
    tag = option_ids(db, tags)

    # The list names each column in its sticky header, and every row has a cell for each.
    page = browser.get(f"/p/{club}").text
    for name in ("Notes", "Estimate", "Sow by", "Meet at", "Stage", "Tags", "Lead", "Crew"):
        assert f'<span class="list__col-name">{name}</span>' in page
    for field_id in (notes, hours, sow, meet, stage, tags, lead, crew):
        assert f'id="fv-row-{task}-{field_id}"' in page
    assert "--field-cols:" in page

    # Set, then change, each value through the list's edit routes.
    edits = [
        (notes, "  Compost   first ", "Compost and mulch"),
        (hours, "2.25", "1,234.5 h"),
        (sow, "2030-03-01", "2030-03-15"),
        (meet, "2030-03-02T09:30", "2030-03-02T14:05"),
        (stage, str(stages["Seed"]), str(stages["Bloom"])),
        (tags, f"{tag['Shade']},{tag['Sun']}", str(tag["Water"])),
        (lead, str(bo.id), str(cy.id)),
        (crew, str(diggers), str(planters)),
    ]
    for field_id, first, second in edits:
        for value in (first, second):
            answer = set_value(browser, task, field_id, value, p=club)
            assert answer.status_code == 200, (field_id, value, answer.text)
            assert f'id="fv-row-{task}-{field_id}"' in answer.text  # the list, redrawn

    assert value_of(db, task, notes).text == "Compost and mulch"
    assert value_of(db, task, hours).number == 1234.5
    assert value_of(db, task, sow).text == "2030-03-15"
    assert value_of(db, task, meet).text == "2030-03-02T14:05"
    assert value_of(db, task, stage).option["id"] == stages["Bloom"]
    assert [o["id"] for o in value_of(db, task, tags).options] == [tag["Water"]]
    assert value_of(db, task, lead).person["id"] == cy.id
    assert value_of(db, task, crew).team["id"] == planters

    # One row per value, each in its type's column; the multi select in its own table.
    by_field = {r[0]: r for r in stored_rows(db, task) if len(r) == 6}
    assert by_field[notes][1:] == ("Compost and mulch", None, None, None, None)
    assert by_field[hours][1:] == (None, 1234.5, None, None, None)
    assert by_field[sow][1:] == ("2030-03-15", None, None, None, None)
    assert by_field[stage][1:] == (None, None, stages["Bloom"], None, None)
    assert by_field[lead][1:] == (None, None, None, cy.id, None)
    assert by_field[crew][1:] == (None, None, None, None, planters)
    assert tags not in by_field

    # The list shows them: the number at its precision with its unit, pills, the person.
    page = browser.get(f"/p/{club}").text
    assert 'value="1,234.5"' in page and '<span class="fval__unit">h</span>' in page
    assert ">Bloom</span>" in page and ">Water</span>" in page
    assert "Cy" in page and "14:05" in page

    # Clearing deletes the row(s).
    for field_id in (notes, hours, sow, meet, stage, tags, lead, crew):
        assert set_value(browser, task, field_id, "", p=club).status_code == 200
    assert stored_rows(db, task) == []


def test_a_value_belongs_to_the_task_across_projects(db, people, browser):
    ada, _, _ = people
    club = make_project(db, ada, "Garden club")
    fair = make_project(db, ada, "Harvest fair")
    task = make_task(db, ada, club, "Book the tent")
    with db.write() as conn:
        tasks.add_home(conn, task, fair)
    sign_in(browser, "ada")
    budget = add_field(browser, club, "Budget", "number", precision="2", unit="$")
    browser.post(
        f"/p/{fair}/fields", {"field": str(budget)}, htmx=True, headers=on_list(f"/p/{fair}")
    )
    assert [f.id for f in fields.columns(db.read, fair)] == [budget]

    # Set from the club's list; the fair's list shows the same one value.
    set_value(browser, task, budget, "$120", p=club)
    for project in (club, fair):
        page = browser.get(f"/p/{project}").text
        assert 'value="120.00"' in page
        assert '<span class="fval__unit">$</span>' in page  # a currency reads first
    # Changed from the fair's pane: one value, and the club's row follows when it shows it.
    answer = set_value(browser, task, budget, "99.5", where="pane", p=fair)
    assert f'id="fv-pane-{task}-{budget}"' in answer.text
    assert f'id="fv-row-{task}-{budget}"' in answer.text
    assert value_of(db, task, budget).number == 99.5
    assert db.read.execute("SELECT count(*) FROM task_value").fetchone()[0] == 1

    # The pane shows the field once, though both homes show it.
    pane = browser.get(f"/t/{task}", headers={"hx-request": "true"}).text
    assert pane.count(f'id="fv-pane-{task}-{budget}"') == 1


def test_removing_a_column_keeps_the_value(db, people, browser):
    ada, _, _ = people
    club = make_project(db, ada, "Garden club")
    task = make_task(db, ada, club, "Order seeds")
    sign_in(browser, "ada")
    notes = add_field(browser, club, "Supplier", "text")
    set_value(browser, task, notes, "Example Seeds Co", p=club)

    answer = browser.post(
        f"/p/{club}/fields/{notes}/remove", htmx=True, headers=on_list(f"/p/{club}")
    )
    assert answer.status_code == 200
    assert fields.columns(db.read, club) == []
    assert "Supplier" not in browser.get(f"/p/{club}").text
    assert value_of(db, task, notes).text == "Example Seeds Co"

    # Back from the library, the value is still there.
    dialog = browser.get(f"/p/{club}/fields/new", headers={"hx-request": "true"}).text
    assert "From the library" in dialog and "Supplier" in dialog
    browser.post(
        f"/p/{club}/fields", {"field": str(notes)}, htmx=True, headers=on_list(f"/p/{club}")
    )
    assert 'value="Example Seeds Co"' in browser.get(f"/p/{club}").text


def test_columns_move_left_and_right(db, people, browser):
    ada, _, _ = people
    club = make_project(db, ada, "Garden club")
    sign_in(browser, "ada")
    one, two, three = (add_field(browser, club, name, "text") for name in ("One", "Two", "Three"))
    browser.post(
        f"/p/{club}/fields/{three}/move", {"to": "left"}, htmx=True, headers=on_list(f"/p/{club}")
    )
    assert [f.id for f in fields.columns(db.read, club)] == [one, three, two]
    browser.post(
        f"/p/{club}/fields/{one}/move", {"to": "left"}, htmx=True, headers=on_list(f"/p/{club}")
    )  # already first
    browser.post(
        f"/p/{club}/fields/{one}/move", {"to": "right"}, htmx=True, headers=on_list(f"/p/{club}")
    )
    assert [f.id for f in fields.columns(db.read, club)] == [three, one, two]


def test_multi_select_toggles(db, people, browser):
    ada, _, _ = people
    club = make_project(db, ada, "Garden club")
    task = make_task(db, ada, club, "Prune roses")
    sign_in(browser, "ada")
    tags = add_field(browser, club, "Tags", "multi_select", options="Shade\nSun\nWater")
    tag = option_ids(db, tags)

    def toggle(label):
        answer = browser.post(
            f"/t/{task}/fields/{tags}/toggle",
            {"option": str(tag[label])},
            htmx=True,
            headers=on_list(f"/p/{club}"),
        )
        assert answer.status_code == 200, answer.text
        return answer

    def chosen():
        value = value_of(db, task, tags)
        return [o["label"] for o in value.options] if value else []

    answer = toggle("Water")
    assert f'id="fv-row-{task}-{tags}"' in answer.text  # the list, redrawn
    toggle("Shade")
    assert chosen() == ["Shade", "Water"]  # in the options' order
    toggle("Water")
    assert chosen() == ["Shade"]
    toggle("Shade")
    assert chosen() == []
    assert db.read.execute("SELECT count(*) FROM task_value_option").fetchone()[0] == 0

    # The picker loads its choices when it opens, marking what's on.
    toggle("Sun")
    picker = browser.get(f"/t/{task}/fields/{tags}/pick?where=row", headers={"hx-request": "true"})
    assert picker.status_code == 200
    assert re.search(rf'is-on"[^>]*value="{tag["Sun"]}"', picker.text)
    assert "Shade" in picker.text and "Edit options" in picker.text


def test_invalid_values_are_refused_gently(db, people, browser):
    ada, bo, cy = people
    club = make_project(db, ada, "Garden club")
    task = make_task(db, ada, club, "Fix the gate")
    sign_in(browser, "ada")
    hours = add_field(browser, club, "Hours", "number")
    stage = add_field(browser, club, "Stage", "single_select", options="Open\nDone")
    tags = add_field(browser, club, "Tags", "multi_select", options="Wood\nMetal")
    other = add_field(browser, club, "Colour", "single_select", options="Green")
    lead = add_field(browser, club, "Lead", "person")
    when = add_field(browser, club, "When", "date")
    green = option_ids(db, other)["Green"]
    with db.write() as conn:
        users.set_disabled(conn, cy.id, True)

    refusals = [
        (hours, "a dozen", "That isn't a number."),
        (hours, "nan", "That isn't a number."),
        (stage, "99999", "That isn't one of this field's options."),
        (stage, str(green), "That isn't one of this field's options."),  # another field's
        (tags, str(green), "That isn't one of this field's options."),
        (lead, str(cy.id), "That person isn't here."),  # disabled
        (lead, "99999", "That person isn't here."),
        (when, "next week", "That isn't a date."),
    ]
    for field_id, value, message in refusals:
        answer = set_value(browser, task, field_id, value, p=club)
        assert answer.status_code == 400, (field_id, value)
        assert answer.text == message
        assert answer.headers["content-type"].startswith("text/plain")
    toggled = browser.post(f"/t/{task}/fields/{tags}/toggle", {"option": str(green)}, htmx=True)
    assert toggled.status_code == 400
    assert stored_rows(db, task) == []

    # An archived option leaves the picker and can't be chosen; a task holding it keeps it.
    done = option_ids(db, stage)["Done"]
    assert set_value(browser, task, stage, str(done), p=club).status_code == 200
    browser.post(f"/o/{done}/archive", htmx=True)
    assert value_of(db, task, stage).option["label"] == "Done"
    other_task = make_task(db, ada, club, "Oil the hinge")
    assert set_value(browser, other_task, stage, str(done), p=club).status_code == 400
    assert bo  # Bo stays active and pickable
    assert set_value(browser, task, lead, str(bo.id), p=club).status_code == 200

    # A field that none of the task's projects shows isn't one to write through it.
    with db.write() as conn:
        stray = fields.create(conn, name="Stray", type="text", created_by=ada.id)
    assert set_value(browser, task, stray, "lost", p=club).status_code == 404
    assert browser.get(f"/t/{task}/fields/{hours}/pick").status_code == 404  # not a picker


def test_values_follow_visibility(db, people, browser):
    ada, bo, _ = people
    secret = make_project(db, ada, "Ada's private", visibility="private")
    club = make_project(db, ada, "Garden club")
    hidden = make_task(db, ada, secret, "Surprise party")
    shared = make_task(db, ada, secret, "Shared chore")
    with db.write() as conn:
        tasks.add_home(conn, shared, club)
    sign_in(browser, "ada")
    mood = add_field(browser, secret, "Mood", "text")
    size = add_field(browser, club, "Size", "number")
    assert set_value(browser, hidden, mood, "giddy", p=secret).status_code == 200

    sign_in(browser, "bo")
    # A task Bo can't see: every value route answers 404, and nothing changes.
    assert set_value(browser, hidden, mood, "spoiled").status_code == 404
    assert (
        browser.post(f"/t/{hidden}/fields/{mood}/toggle", {"option": "1"}, htmx=True).status_code
        == 404
    )
    assert browser.get(f"/t/{hidden}/fields/{mood}/pick").status_code == 404
    assert value_of(db, hidden, mood).text == "giddy"
    # A private project's columns aren't Bo's to change either.
    assert (
        browser.post(
            f"/p/{secret}/fields/{mood}/remove", htmx=True, headers=on_list(f"/p/{secret}")
        ).status_code
        == 404
    )
    assert browser.get(f"/p/{secret}/fields/new").status_code == 404

    # On a task Bo can see, only the fields of homes Bo can see are his to edit or see; and
    # only once it's his to work on (B19): assigned to him.
    assert set_value(browser, shared, size, "3", p=club).status_code == 403
    with db.write() as conn:
        tasks.update(conn, shared, {"assignee_id": bo.id})
    assert set_value(browser, shared, mood, "nosy").status_code == 404
    assert set_value(browser, shared, size, "3", p=club).status_code == 200
    pane = browser.get(f"/t/{shared}", headers={"hx-request": "true"}).text
    assert f'id="fv-pane-{shared}-{size}"' in pane
    assert "Mood" not in pane


def test_field_dialog_renames_and_edits_options(db, people, browser):
    ada, _, _ = people
    club = make_project(db, ada, "Garden club")
    task = make_task(db, ada, club, "Water the beds")
    sign_in(browser, "ada")
    stage = add_field(browser, club, "Stage", "single_select", options="Low\nHigh")
    hours = add_field(browser, club, "Hours", "number")

    dialog = browser.get(f"/f/{stage}/edit?p={club}", headers={"hx-request": "true"}).text
    assert f'data-refresh-on-close="/p/{club}/list"' in dialog
    assert "Low" in dialog and "High" in dialog

    assert browser.post(f"/f/{stage}", {"name": "Priority"}, htmx=True).status_code == 204
    assert fields.get(db.read, stage).name == "Priority"
    assert browser.post(f"/f/{stage}", {"name": "  "}, htmx=True).status_code == 400
    browser.post(f"/f/{hours}", {"name": "Hours", "precision": "2", "unit": "h"}, htmx=True)
    assert fields.get(db.read, hours).settings == {"precision": 2, "unit": "h"}
    assert browser.post(f"/f/{hours}", {"precision": "9"}, htmx=True).status_code == 400

    added = browser.post(f"/f/{stage}/options", {"label": "Urgent"}, htmx=True)
    assert added.status_code == 200 and "Urgent" in added.text
    ids = option_ids(db, stage)
    assert list(ids) == ["Low", "High", "Urgent"]

    browser.post(f"/o/{ids['Urgent']}", {"label": "Now", "colour": "coral"}, htmx=True)
    now_option = fields.option(db.read, ids["Urgent"])
    assert (now_option["label"], now_option["colour"]) == ("Now", "coral")
    assert browser.post(f"/o/{ids['Low']}", {"colour": "plaid"}, htmx=True).status_code == 400

    moved = browser.post(f"/o/{ids['Urgent']}/move", {"to": "up"}, htmx=True)
    assert moved.status_code == 200
    assert list(option_ids(db, stage)) == ["Low", "Now", "High"]
    browser.post(f"/o/{ids['Low']}/move", {"to": "up"}, htmx=True)  # already first
    assert list(option_ids(db, stage)) == ["Low", "Now", "High"]

    browser.post(f"/o/{ids['High']}/archive", htmx=True)
    assert [o["label"] for o in fields.options(db.read, stage)] == ["Low", "Now"]
    browser.post(f"/o/{ids['High']}/archive", {"restore": "1"}, htmx=True)
    assert [o["label"] for o in fields.options(db.read, stage)] == ["Low", "Now", "High"]

    # The list, redrawn when the dialog closes, shows the new names.
    set_value(browser, task, stage, str(ids["Urgent"]), p=club)
    page = browser.get(f"/p/{club}/list", headers={**HTMX, **on_list(f"/p/{club}")}).text
    assert '<span class="list__col-name">Priority</span>' in page and ">Now</span>" in page


def test_a_list_loads_its_values_in_set_queries(db, people):
    ada, _, _ = people
    club = make_project(db, ada, "Garden club")
    with db.write() as conn:
        made = [
            tasks.create(conn, title=f"Task {i}", created_by=ada.id, project_id=club)
            for i in range(40)
        ]
        kinds = ("text", "single_select", "multi_select", "person", "team")
        field_ids = [fields.create(conn, name=k, type=k, created_by=ada.id) for k in kinds]
        for field_id in field_ids:
            fields.add_column(conn, club, field_id)
        # Two teams at least: after ANALYZE, SQLite scans a LEFT JOIN target of one row.
        for name in ("Program committee", "Volunteers"):
            teams.create(conn, name=name, colour="lilac")
        conn.execute("ANALYZE")
    params = {"tasks": str(made), "fields": str(field_ids)}
    for query in (fields.VALUES_QUERY, fields.CHOSEN_QUERY):
        steps = plan(db.read, query, params)
        scans = [s for s in steps if s.startswith("SCAN") and "json_each" not in s]
        assert not scans, f"a full scan loading values: {steps}"
    # A team value's name and colour come from the same read, by the team's primary key.
    steps = plan(db.read, fields.VALUES_QUERY, params)
    assert any(re.match(r"SEARCH (tm|team) USING INTEGER PRIMARY KEY", s) for s in steps), steps


def test_a_forged_list_parameter_never_renders_a_private_project_s_columns(db, people, browser):
    """Review finding 1: an edit's `Cairn-List` names the list its answer redraws. A project
    the viewer can't see (or that isn't the task's home) must not lend the row its columns."""
    ada, _, _ = people
    secret = make_project(db, ada, "Ada's private", visibility="private")
    club = make_project(db, ada, "Garden club")
    shared = make_task(db, ada, secret, "Shared chore")
    with db.write() as conn:
        tasks.add_home(conn, shared, club)
    sign_in(browser, "ada")
    mood = add_field(browser, secret, "Chairs secret rating", "text")
    assert set_value(browser, shared, mood, "TOPSECRET-VALUE", p=secret).status_code == 200

    sign_in(browser, "bo")
    for pane in (f"/t/{shared}", None):
        answer = browser.post(f"/t/{shared}", {}, htmx=True, headers=on_list(f"/p/{secret}", pane))
        assert "TOPSECRET-VALUE" not in answer.text
        assert "Chairs secret rating" not in answer.text
