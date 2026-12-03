"""How a project's list splits each section into lanes: its grouping.

A grouping is one string everywhere: `none`, `team` (the owning team), `assignee`, or
`field:<id>` for one of the project's columns of a groupable type (`FIELD_LANES`). The store
(`cairn.db.views`, key `group`), the activity log, the view control, `/api/v1` and the MCP all
use that canonical form.

Grouping splits; it never orders tasks. The rows come in the view's sort (`cairn.db.ordering`),
are bucketed by section, and each section's rows are split into one lane per value present,
stably, so each lane keeps the sort's order (under the manual order, the section's). Lanes run
in a single select's option order, archived options in their place, and by name ignoring case
for everything else; "No value" is last. A lane is its value's id, never its name, so two teams
of one name are two lanes.

Which grouping a person sees is `current`'s answer, and lanes come only from `splitter`, so the
page and the API can't disagree. A board splits the whole list at once into its columns, and
asks for every value a task may be moved to (`every`): each live option of a single select, and
"No value", with or without tasks.
"""

from __future__ import annotations

import re
import sqlite3
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Any, ClassVar

from cairn import ids
from cairn.db import fields, users, views
from cairn.db.fields import Field, Value
from cairn.db.tasks import Invalid

NONE = "none"
# The groupings every list has, with what the list calls them.
LABELS = {NONE: "None", "team": "Owning team", "assignee": "Assignee"}
_FIELD = re.compile(r"field:(.+)")


@dataclass(frozen=True)
class Group:
    key: str  # "none", "team", "assignee" or "field:<id>"
    field: Field | None = None

    NONE: ClassVar[Group]

    def __str__(self) -> str:
        return self.key

    @property
    def grouped(self) -> bool:
        return self.key != NONE

    @property
    def action(self) -> str | None:
        """The rule a drop between a board's columns asks (`cairn.db.editing.Action`): the
        project's, for a section (ungrouped); the task's, for a field's value; None for the
        assignee and the owning team, which a board doesn't set by a drop."""
        if not self.grouped:
            return "project"
        return "task" if self.field is not None else None


Group.NONE = Group(NONE)


@dataclass(frozen=True)
class Tag:
    """The value a lane holds, as its header draws it: an option's or a team's colour pill,
    or a person's avatar. `settable` is whether anyone may still give a task this value: not
    an archived option, not a disabled person."""

    id: int
    name: str
    colour: str
    kind: str  # "option", "team" or "person"
    settable: bool = True


@dataclass
class Lane:
    """One value's tasks in one section; `tag` is None for "No value"."""

    key: str
    tag: Tag | None
    rows: list[sqlite3.Row] = field(default_factory=list)
    folded: bool = False  # in this person's view, in this section (the page sets it)

    @property
    def value_id(self) -> int | None:
        return self.tag.id if self.tag else None

    @property
    def label(self) -> str | None:
        return self.tag.name if self.tag else None

    @property
    def slot(self) -> str:
        """The value's id, or `none`: what tells this lane from the section's others."""
        return str(self.tag.id) if self.tag else NONE

    @property
    def token(self) -> str:
        """`<key>:<value id|none>`, the same for one value's lane in every section."""
        return f"{self.key}:{self.slot}"

    @property
    def settable(self) -> bool:
        """Whether a task added here can be given the lane's value ("No value" sets none)."""
        return self.tag.settable if self.tag else True


# A lane's value and its place among the lanes; None for a task with no value.
Placed = tuple[Tag, tuple[Any, ...]] | None


def _named(tag: Tag) -> tuple[Tag, tuple[Any, ...]]:
    return tag, (tag.name.casefold(), tag.id)


def _option(conn: sqlite3.Connection, fld: Field) -> Callable[[Value | None], Placed]:
    """An option's lane runs at the option's place in the field's order, archived or not."""
    options = fields.options(conn, fld.id, archived=True)
    place = {o["id"]: i for i, o in enumerate(options)}
    archived = {o["id"] for o in options if o["archived_at"]}

    def placed(v: Value | None) -> Placed:
        if not v or not v.option:
            return None
        o = v.option
        tag = Tag(o["id"], o["label"], o["colour"], "option", o["id"] not in archived)
        return tag, (place.get(o["id"], -1), o["id"])

    # Every value a task may still be given, for a board's columns (`every`).
    placed.live = [  # type: ignore[attr-defined]
        (Tag(o["id"], o["label"], o["colour"], "option"), (place[o["id"]], o["id"]))
        for o in options
        if not o["archived_at"]
    ]
    return placed


def _people(conn: sqlite3.Connection) -> Callable[[int, str, str], Placed]:
    """A person's lane, by name; nobody can be given a disabled person."""
    disabled = users.disabled_ids(conn)
    return lambda id_, name, colour: _named(Tag(id_, name, colour, "person", id_ not in disabled))


def _person(conn: sqlite3.Connection, fld: Field) -> Callable[[Value | None], Placed]:
    person = _people(conn)
    return lambda v: (
        person(v.person["id"], v.person["display_name"], v.person["colour"])
        if v and v.person
        else None
    )


def _team_lane(id_: int, name: str, colour: str) -> tuple[Tag, tuple[Any, ...]]:
    """A team's lane, by name, drawn as the team's colour pill. Teams are never archived, so
    every team can be given."""
    return _named(Tag(id_, name, colour, "team"))


def _team(conn: sqlite3.Connection, fld: Field) -> Callable[[Value | None], Placed]:
    return lambda v: (
        _team_lane(v.team["id"], v.team["name"], v.team["colour"]) if v and v.team else None
    )


# The field types a list groups by, and how a value of each names its lane: each entry makes,
# for one field, the function from a task's value to its lane's tag and place. A new field type
# that holds one value of a set needs an entry here to be groupable;
# `tests/test_list_groups.py` fails until every type is either here or named not groupable.
FIELD_LANES: dict[str, Callable[[sqlite3.Connection, Field], Callable[[Value | None], Placed]]] = {
    "single_select": _option,
    "person": _person,
    "team": _team,
}


def choices(columns: Sequence[Field]) -> list[tuple[str, str]]:
    """Every grouping this list offers, with its name: none, owning team, assignee, then each
    groupable column in column order (a second of one name gets ` #<id>`, as the API's field
    names do)."""
    out = list(LABELS.items())
    taken = set(LABELS.values())
    for f in columns:
        if f.type in FIELD_LANES:
            name = f.name if f.name not in taken else f"{f.name} #{f.id}"
            taken.add(name)
            out.append((f"field:{f.id}", name))
    return out


def _read(text: Any, columns: Sequence[Field]) -> Group | None:
    if not isinstance(text, str):
        return None
    if text in LABELS:
        return Group.NONE if text == NONE else Group(text)
    found = _FIELD.fullmatch(text)
    if found is None:
        return None
    field_id = ids.read(found[1])
    fld = next((f for f in columns if f.id == field_id and f.type in FIELD_LANES), None)
    return Group(f"field:{field_id}", fld) if fld else None


def parse(text: str, columns: Sequence[Field]) -> Group:
    """A requested grouping, or a refusal whose words come from the request alone, so a field
    elsewhere (another project's, a private one's, an archived one, a multi select) reads like
    one that never existed."""
    group = _read(text, columns)
    if group is None:
        raise Invalid(f"group: \"{text}\" isn't one of this list's groupings.")
    return group


def resolve(stored: Any, columns: Sequence[Field]) -> Group | None:
    """A stored grouping, or None when it is no longer one of the list's (its field is no
    longer a groupable column). Nothing is written: the row stays, and showing the column again
    brings the grouping back."""
    return _read(stored, columns)


def current(
    conn: sqlite3.Connection,
    project_id: int,
    user_id: int,
    columns: Sequence[Field],
    *,
    view: views.View | None = None,
) -> tuple[Group, bool]:
    """The grouping a person sees, and whether they have a grouping setting of their own.

    Their own grouping if the list can still use it, else the project's default if it can,
    else none, as `ordering.current` falls through for a sort. A person's own `none` is a
    grouping the list can use, so it overrides a grouped default. `view` is the person's
    `views.effective` when the caller has read it already.
    """
    if view is None:
        view = views.effective(conn, project_id, user_id)
    own = "group" in view.own
    group = resolve(view.values.get("group"), columns)
    if group is None and own:
        group = resolve(view.defaults.get("group"), columns)
    return group or Group.NONE, own


def label(group: Group, choices: Sequence[tuple[str, str]]) -> str | None:
    """What the view control calls a grouping after the order ("Grouped by owning team"): a
    built-in in lower case, a column by its name; None when ungrouped."""
    if not group.grouped:
        return None
    name = dict(choices)[group.key]
    return name.lower() if group.key in LABELS else name


def splitter(
    conn: sqlite3.Connection, group: Group, values: dict[int, dict[int, Value]]
) -> Callable[[Sequence[sqlite3.Row]], list[Lane]]:
    """A function from one section's rows, in order, to its lanes in order, only those with
    rows. `values` are the rows' field values (`fields.values_of`), read for a field grouping.
    With `every`, the lanes also hold each value a task may be given though no row has it: a
    single select's live options and "No value" (a board's columns).

    What it reads (a single select's options, or who is disabled, for a person) it reads once,
    however many sections it splits, so a page's statements don't grow with its lanes.
    """
    if not group.grouped:
        raise ValueError("an ungrouped list has no lanes")
    placed, live = _placer(conn, group, values)

    def split(rows: Sequence[sqlite3.Row], *, every: bool = False) -> list[Lane]:
        lanes: dict[int | None, tuple[tuple[Any, ...], Lane]] = {}
        if every:
            for tag, place in live:
                lanes[tag.id] = ((0, place), Lane(group.key, tag))
            lanes[None] = ((1,), Lane(group.key, None))
        for row in rows:
            got = placed(row)
            tag, place = got if got else (None, None)
            key = tag.id if tag else None
            if key not in lanes:
                lanes[key] = ((0, place) if tag else (1,), Lane(group.key, tag))
            lanes[key][1].rows.append(row)
        return [lane for _, lane in sorted(lanes.values(), key=lambda pair: pair[0])]

    return split


def _placer(
    conn: sqlite3.Connection, group: Group, values: dict[int, dict[int, Value]]
) -> tuple[Callable[[sqlite3.Row], Placed], Sequence[tuple[Tag, tuple[Any, ...]]]]:
    """A row's lane tag and place under this grouping; owning team and assignee come from the
    row itself, a field's from its value. And the values with a lane though no row holds them,
    for `every`: a single select's live options; no person or team."""
    match group.key:
        case "team":
            return (
                lambda r: (
                    _team_lane(r["team_id"], r["team_name"], r["team_colour"])
                    if r["team_id"] is not None
                    else None
                ),
                (),
            )
        case "assignee":
            person = _people(conn)
            return (
                lambda r: (
                    person(r["assignee_id"], r["assignee_name"], r["assignee_colour"])
                    if r["assignee_id"] is not None
                    else None
                ),
                (),
            )
    fld = group.field
    if fld is None or fld.type not in FIELD_LANES:
        raise ValueError(f"no lanes for {group.key}")
    of_value = FIELD_LANES[fld.type](conn, fld)
    live = getattr(of_value, "live", ())
    return lambda r: of_value(values.get(r["id"], {}).get(fld.id)), live
