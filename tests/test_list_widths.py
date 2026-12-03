"""A project's field columns start as wide as what they hold: dates, numbers and text at their
own fixed widths, a column of labels as wide as its widest label, between a floor and a cap."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from cairn.auth import passwords
from cairn.db import fields, teams, users
from tests.test_projects import PASSWORD, make_project, make_task, sign_in

LONG = "Waiting on the venue"  # 20 characters
TOO_LONG = "Waiting on the venue to confirm the date"  # longer than the cap holds


@pytest.fixture
def db(client):
    return client.app.state.db


@pytest.fixture
def ada(db):
    with db.write() as conn:
        made = users.create(
            conn,
            username="ada",
            display_name="Ada Example",
            email="ada@example.org",
            password_hash=passwords.hash_password(PASSWORD),
            is_admin=True,
        )
    return users.get(db.read, made)


def field(db, ada, project: int, name: str, kind: str, labels=()) -> int:
    with db.write() as conn:
        made = fields.create(conn, name=name, type=kind, created_by=ada.id)
        for label in labels:
            fields.add_option(conn, made, label, "sky")
        fields.add_column(conn, project, made)
    return made


def widths(db, project: int) -> dict[str, int]:
    shown = fields.columns(db.read, project)
    found = fields.widths(db.read, shown)
    return {f.name: found[f.id] for f in shown}


def test_dates_numbers_and_text_keep_their_widths(db, ada):
    fair = make_project(db, ada, "Fair")
    for name, kind in [("Notes", "text"), ("Cost", "number"), ("On", "date"), ("At", "datetime")]:
        field(db, ada, fair, name, kind)
    assert widths(db, fair) == {"Notes": 152, "Cost": 92, "On": 104, "At": 140}


def test_a_select_is_as_wide_as_its_longest_label(db, ada):
    fair = make_project(db, ada, "Fair")
    field(db, ada, fair, "Short", "single_select", ["Planning", "Booked"])
    field(db, ada, fair, "Long", "single_select", ["Booked", LONG])
    field(db, ada, fair, "Tags", "multi_select", ["Booked", LONG])
    field(db, ada, fair, "Huge", "single_select", [TOO_LONG])
    field(db, ada, fair, "Empty", "single_select")
    field(db, ada, fair, "Lower", "single_select", ["In progress"])
    field(db, ada, fair, "Upper", "single_select", ["IN PROGRESS"])
    got = widths(db, fair)
    assert got["Short"] == got["Empty"] == 104  # the floor: the column's name still fits
    assert got["Long"] == 172  # a pill's padding and its button's, and each character
    assert got["Tags"] == 206  # and room for the "+N" pill
    assert got["Huge"] == 240  # the cap
    assert got["Upper"] == 119 > got["Lower"] == 107  # capitals are wider


def test_an_archived_option_still_counts(db, ada):
    fair = make_project(db, ada, "Fair")
    status = field(db, ada, fair, "Status", "single_select", ["Booked", LONG])
    with db.write() as conn:
        fields.archive_option(conn, fields.options(conn, status)[1]["id"])
    assert widths(db, fair) == {"Status": 172}  # a task can still hold it


def test_teams_and_people_by_their_longest_names(db, ada):
    fair = make_project(db, ada, "Fair")
    field(db, ada, fair, "Crew", "team")
    field(db, ada, fair, "Lead", "person")
    with db.write() as conn:
        teams.create(conn, name="Ops", colour="mint")
        teams.create(conn, name="Facilities and grounds", colour="sky")  # 22 characters
        users.create(
            conn,
            username="max",
            display_name="Maximiliana Example-Longsurname",  # a row shows the first name
            email="max@example.org",
            password_hash="x",
        )
    assert widths(db, fair) == {"Crew": 186, "Lead": 117}


def test_the_list_sets_its_grid_from_the_widths(client, browser, db, ada):
    fair = make_project(db, ada, "Fair")
    field(db, ada, fair, "Notes", "text")
    field(db, ada, fair, "Status", "single_select", ["Booked", LONG])
    notes, status = (f.id for f in fields.columns(db.read, fair))
    sign_in(browser, "ada")
    page = browser.get(f"/p/{fair}").text
    assert f"--w-field-{notes}: 152px; --w-field-{status}: 172px;" in page
    assert f"--field-cols: var(--w-field-{notes}) var(--w-field-{status});" in page
    # the columns and their gaps, so a width the page changes moves the list's floor too
    assert f"--fields-w: calc(var(--w-field-{notes}) + var(--w-field-{status}) + 16px)" in page


def test_a_picked_cell_is_named_by_its_value(client, browser, db, ada):
    fair = make_project(db, ada, "Fair")
    status = field(db, ada, fair, "Status", "single_select", ["Booked", TOO_LONG])
    tags = field(db, ada, fair, "Tags", "multi_select", ["Booked", "Planning", LONG])
    task = make_task(db, ada, fair, "Book the hall")
    make_task(db, ada, fair, "Find chairs")
    with db.write() as conn:
        long_id = fields.options(conn, status)[1]["id"]
        fields.set_value(conn, task, fields.get(conn, status), str(long_id))
        for option in fields.options(conn, tags):
            fields.toggle_option(conn, task, fields.get(conn, tags), str(option["id"]))
    sign_in(browser, "ada")
    page = browser.get(f"/p/{fair}").text
    assert f'aria-label="Status: {TOO_LONG}"' in page
    assert f'aria-label="Tags: Booked, Planning, {LONG}"' in page  # all of them, not two
    assert 'aria-label="Status: choose"' in page  # the empty cell


def test_every_grid_names_the_task_columns_end():
    """The pinned task column spans up to `task-end`: a grid without the name would stretch it
    over every column."""
    css = (Path(__file__).parents[1] / "src/cairn/web/static/css/cairn.css").read_text()
    grids = re.findall(r"--cols:([^;]*);", css)
    assert len(grids) >= 3  # every list's, a project's list's lines', My Tasks' narrow one
    assert all("[task-end]" in grid for grid in grids), grids
