"""A number field's unit, emptied in its dialog, is gone.

The dialog posts its whole form on every change, so a save that empties the unit box carries
`unit=""`. That save leaves the field with no unit: its values show bare in a project's list, a
task's pane and the dialog, `/api/v1` and the MCP list its unit as null, and the library's log
records the unit going from its old value to none. A save that leaves the unit as it was, or
carries none at all, keeps it; a number's places and every other setting behave as they did.
"""

# The made-up people and world of tests/test_editing.py are its fixtures, used here by name.
# ruff: noqa: F811

from __future__ import annotations

import pytest

from cairn.db import fields
from tests.test_editing import db, people, world  # noqa: F401
from tests.test_field_activity import entries
from tests.test_field_tools import Surface, fields_world  # noqa: F401
from tests.test_fields import add_field
from tests.test_projects import HTMX, on_list, sign_in

# Two ways a person empties the box: nothing left, or only spaces.
EMPTIED = pytest.mark.parametrize("emptied", ["", "   "], ids=["empty", "spaces"])


def save(browser, field_id: int, **form: str) -> int:
    return browser.post(f"/f/{field_id}", form, htmx=True).status_code


def seen(browser, w) -> dict[str, str]:
    """The Hours value as the signed-in person meets it: in Conference's list and in the
    pane of the task that holds it."""
    return {
        "list": browser.get(
            f"/p/{w.conference}/list", headers={**HTMX, **on_list(f"/p/{w.conference}")}
        ).text,
        "pane": browser.get(f"/t/{w.owned}", headers=HTMX).text,
    }


def dialog(browser, w) -> str:
    return browser.get(f"/f/{w.hours}/edit?p={w.conference}", headers=HTMX).text


def listed_unit(surface: Surface, field_id: int):
    answer = surface("ada").list_fields()
    assert answer.ok, answer.error
    (found,) = [f for f in answer.data if f["id"] == field_id]
    return found["unit"]


@pytest.fixture
def hours(db, fields_world):
    """`fields_world`, with 1.5 in Hours (one place, in h) on the task Bo's committee owns."""
    w = fields_world
    with db.write() as conn:
        fields.set_value(conn, w.owned, fields.get(conn, w.hours), "1.5")
    return w


# Emptying the unit -------------------------------------------------------------------------


@EMPTIED
def test_emptying_the_unit_shows_bare_numbers_everywhere(db, client, browser, hours, emptied):
    w = hours
    # An editor sees an input with the unit beside it; a viewer sees the number as text.
    editor = ('<span class="fval__unit">h</span>', 'aria-label="Hours (h)"')
    viewer = ('<span class="fval__text">1.5 h</span>',)
    sign_in(browser, "cy")
    assert all(mark in page for page in seen(browser, w).values() for mark in viewer)
    sign_in(browser, "ada")
    assert all(mark in page for page in seen(browser, w).values() for mark in editor)
    assert 'name="unit" type="text" value="h"' in dialog(browser, w)

    assert save(browser, w.hours, name="Hours", precision="1", unit=emptied) == 204

    assert fields.get(db.read, w.hours).settings == {"precision": 1}
    for page in seen(browser, w).values():
        assert 'value="1.5"' in page
        assert not any(mark in page for mark in editor), page
    assert 'name="unit" type="text" value=""' in dialog(browser, w)
    sign_in(browser, "cy")
    for page in seen(browser, w).values():
        assert '<span class="fval__text">1.5</span>' in page
        assert not any(mark in page for mark in viewer), page
    for name in ("api", "mcp"):
        assert listed_unit(Surface(name, client, browser), w.hours) is None


@EMPTIED
def test_emptying_the_unit_logs_it_going_to_none(db, browser, hours, emptied):
    w = hours
    sign_in(browser, "ada")
    assert save(browser, w.hours, name="Hours", precision="1", unit=emptied) == 204
    assert entries(db, w.hours) == [(None, "unit", "h", None)]
    # The same none a field made without a unit has: no unit in its settings at all.
    bare = add_field(browser, w.conference, "Seats", "number", precision="1", unit="")
    assert fields.get(db.read, bare).settings == fields.get(db.read, w.hours).settings


# Saves that leave the unit alone -----------------------------------------------------------


def test_a_save_that_keeps_the_unit_keeps_it(db, browser, hours):
    w = hours
    sign_in(browser, "ada")
    assert save(browser, w.hours, name="Duration", precision="1", unit="h") == 204
    assert save(browser, w.hours, name="Duration", precision="2", unit="h") == 204
    assert fields.get(db.read, w.hours).settings == {"precision": 2, "unit": "h"}
    assert [what for _, what, _, _ in entries(db, w.hours)] == ["name", "precision"]


def test_a_save_with_no_unit_keeps_it(db, browser, hours):
    w = hours
    sign_in(browser, "ada")
    assert save(browser, w.hours, name="Duration") == 204
    assert save(browser, w.hours, precision="2") == 204
    assert fields.get(db.read, w.hours).settings == {"precision": 2, "unit": "h"}
    assert [what for _, what, _, _ in entries(db, w.hours)] == ["name", "precision"]


@EMPTIED
def test_emptying_an_empty_unit_changes_nothing(db, people, browser, world, emptied):
    with db.write() as conn:
        seats = fields.create(
            conn, name="Seats", type="number", created_by=people[0].id, settings={"precision": 0}
        )
        fields.add_column(conn, world.conference, seats)
    sign_in(browser, "ada")
    assert save(browser, seats, name="Seats", precision="0", unit=emptied) == 204
    assert fields.get(db.read, seats).settings == {"precision": 0}
    assert entries(db, seats) == []


# A number's places, and the rest, as they were ---------------------------------------------


def test_places_sent_empty_are_zero_and_places_not_sent_are_kept(db, browser, hours):
    w = hours
    sign_in(browser, "ada")
    assert save(browser, w.hours, name="Hours", unit="h") == 204
    assert fields.get(db.read, w.hours).settings == {"precision": 1, "unit": "h"}
    assert save(browser, w.hours, name="Hours", precision="", unit="h") == 204
    assert fields.get(db.read, w.hours).settings == {"precision": 0, "unit": "h"}
    assert entries(db, w.hours) == [(None, "precision", 1, 0)]


def test_setting_replacing_and_refusing_a_unit_as_before(db, people, browser, hours):
    w = hours
    with db.write() as conn:
        seats = fields.create(
            conn, name="Seats", type="number", created_by=people[0].id, settings={"precision": 0}
        )
    sign_in(browser, "ada")
    assert save(browser, seats, name="Seats", precision="0", unit=" $ ") == 204
    assert fields.get(db.read, seats).settings == {"precision": 0, "unit": "$"}
    assert entries(db, seats) == [(None, "unit", None, "$")]
    assert save(browser, w.hours, name="Hours", precision="1", unit="min") == 204
    assert fields.get(db.read, w.hours).settings == {"precision": 1, "unit": "min"}
    too_long = browser.post(f"/f/{w.hours}", {"unit": "kilograms"}, htmx=True)
    assert too_long.status_code == 400 and "Units stop at 8 characters." in too_long.text
    assert fields.get(db.read, w.hours).settings == {"precision": 1, "unit": "min"}
    assert entries(db, w.hours) == [(None, "unit", "h", "min")]
    # A field that isn't a number keeps the settings it has, whatever the form carries.
    assert save(browser, w.venue, name="Room", precision="3", unit="") == 204
    assert fields.get(db.read, w.venue).settings == {}
