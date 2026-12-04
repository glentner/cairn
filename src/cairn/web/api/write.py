"""The API's writes: change a project, add, change or delete a section, add a task to a
project, change a task (its fields, custom-field values, section, completion), give it a home
or take one away, say what it waits on, comment on it, and edit or delete a comment.

Each write is one small action function (`change_project`, `add_section`, `change_section`,
`delete_section`, `add_task`, `add_subtask`, `change_task`, `place_task`, `add_home`,
`remove_home`, `add_dependency`, `remove_dependency`, `comment_on`) that its route goes through,
and that the MCP's tools (`cairn.web.mcp`) call too; the web's section, subtask, drop and
dependency routes call theirs as well, so a change is made one way whichever surface asks. An
action asks the rule before it reads the request's values, as the pages always have. The route
has already
answered 404 for anything the caller can't see; the action asks B19's rule
(`cairn.db.editing`) inside its transaction, exactly as the pages do, and a refusal answers
`403 {"error": …}` with the same sentence a page shows. An API key carries exactly its
owner's rights. Every change records itself in `cairn.db.activity` with `via_api`.

A task's custom-field values are keyed by a field's id or by its key as the task's
`field_ids` shows it (`shape.field_keys`, which every read uses), a select's option by its id
or its label, and a team by its id or its name, so a program or a model can use the names a
person sees. Ids mean exactly what they always have: digits that are one of the task's fields'
ids are that field. A key `field_ids` shows reaches the field it is shown for; then a
field's own name, where a bare name two of the task's fields share is refused, not guessed;
and only then `Name #<id>`, a field of that name and id. A key a read shows always writes the
field it was shown for; past that, a literal name beats a parsed `#<id>` (`_field_for`). A
value of a shape its field's type doesn't take is refused too.
`null` clears any value, and `""` a text, number, date, date-and-time or person value, as it
always has; a blank select label names no option and is refused, and a team takes only `null`
to clear.

A change that can't be stored raises `tasks.Invalid`, which rolls the write back and answers
400 with its message (`cairn.web.api`).
"""

from __future__ import annotations

import sqlite3
from typing import Any

from litestar import Request
from litestar.exceptions import NotFoundException
from litestar.params import JSONBody
from msgspec import UNSET

from cairn import ids
from cairn.db import (
    Database,
    activity,
    comments,
    dependencies,
    editing,
    fields,
    projects,
    sections,
    tasks,
    teams,
    views,
    visibility,
)
from cairn.db.activity import Actor
from cairn.db.editing import Action
from cairn.db.fields import Field
from cairn.db.users import User
from cairn.web.api import read, schemas, shape
from cairn.web.api.read import live_task_or_404
from cairn.web.http import DB, FromPath, actor, delete, patch, post
from cairn.web.routes.fields import VALUES
from cairn.web.routes.projects import (
    ARCHIVING,
    LOOK,
    NAME_MAX,
    SECTIONS,
    clean_project,
    project_or_404,
    section_or_404,
)
from cairn.web.routes.tasks import (
    SUBTASKS,
    TASK_ORDER,
    TASKS,
    created,
    moved,
    place,
    require_changes,
)

Invalid = tasks.Invalid
WAITS_ON = "what this task waits on"
SUBTASK_LIVES = "A subtask lives where its parent does."
NOT_THERE = "That task isn't in that section."
_EDITABLE = ("title", "notes", "assignee_id", "team_id", "due_date", "start_date", "milestone")


def _edits(body: schemas.NewTask | schemas.TaskChanges) -> dict[str, Any]:
    """The plain fields a body sets, as `tasks.update` takes them (dates as text)."""
    edits = {}
    for name in _EDITABLE:
        value = getattr(body, name)
        if value is not UNSET:
            edits[name] = value.isoformat() if hasattr(value, "isoformat") else value
    return edits


# A new task's parts as `NewTask` has them when none is given: none of them is a change.
_UNGIVEN = _edits(schemas.NewTask(title=""))


# The actions ----------------------------------------------------------------------------


def add_task(db: Database, me: User, who: Actor, project: sqlite3.Row, new: schemas.NewTask) -> int:
    """Add a task to a project the caller can see and edit; returns its id."""
    with db.write() as conn:
        editing.require(conn, me, project["id"], Action.PROJECT, TASKS)
        if new.section_id is not None:
            section = sections.get(conn, new.section_id)
            if section is None or section["project_id"] != project["id"]:
                raise Invalid("That section isn't in this project.")
        task_id = tasks.create(
            conn,
            title=new.title,
            created_by=me.id,
            project_id=project["id"],
            section_id=new.section_id,
        )
        created(conn, who, task_id, project["id"])
        edits = _edits(new)
        edits.pop("title")
        before = tasks.get(conn, task_id)
        activity.task_edits(conn, who, before, tasks.update(conn, task_id, edits))
    return task_id


def add_subtask(
    db: Database, me: User, who: Actor, parent: sqlite3.Row, new: schemas.NewTask
) -> int:
    """A subtask of a task the caller may change, living in each of its parent's homes, as the
    web's "Add subtask…" makes one; returns its id. Each other part given is set under the rule
    for changing it on the new subtask, so an assignee or a team needs one of its projects'
    editors. A project or a section is refused: a subtask lives where its parent does."""
    with db.write() as conn:
        editing.require(conn, me, parent["id"], Action.TASK, SUBTASKS)
        if getattr(new, "project_id", None) not in (UNSET, None) or new.section_id is not None:
            raise Invalid(SUBTASK_LIVES)
        sub_id = tasks.create(conn, title=new.title, created_by=me.id, parent_id=parent["id"])
        sub = tasks.get(conn, sub_id)
        activity.task(conn, who, sub_id, "created", None, True)
        made = {"id": sub_id, "title": sub["title"]}
        activity.task(conn, who, parent["id"], "subtask", None, made)
        edits = {k: v for k, v in _edits(new).items() if k != "title" and v != _UNGIVEN[k]}
        if edits:
            require_changes(conn, me, sub_id, edits)
            activity.task_edits(conn, who, sub, tasks.update(conn, sub_id, edits))
    return sub_id


def change_task(
    db: Database, me: User, who: Actor, task: sqlite3.Row, changes: schemas.TaskChanges
) -> None:
    """Change a task the caller can see: its fields, its section in one of its projects, and
    whether it is done; each part only if B19 lets the caller change it."""
    edits = _edits(changes)
    with db.write() as conn:
        require_changes(conn, me, task["id"], edits)
        if changes.completed is not UNSET:
            editing.require(conn, me, task["id"], Action.TASK, "whether this task is done")
        activity.task_edits(conn, who, task, tasks.update(conn, task["id"], edits))
        if changes.section_id is not UNSET or _places(changes):
            _move(conn, me, who, task, changes)
        elif changes.project_id is not UNSET:
            raise Invalid(
                "Send project_id only with section_id, after_id or before_id, to say where to"
                " move it."
            )
        if changes.completed is not UNSET and changes.completed != bool(task["completed_at"]):
            tasks.set_done(conn, task["id"], changes.completed)
            activity.task(
                conn, who, task["id"], "completed", bool(task["completed_at"]), changes.completed
            )
        if changes.fields is not UNSET:
            _set_values(conn, me, who, task["id"], changes.fields)


def _places(changes: schemas.TaskChanges) -> bool:
    return changes.after_id is not UNSET or changes.before_id is not UNSET


def _move(
    conn: sqlite3.Connection, me: User, who: Actor, task: sqlite3.Row, changes: schemas.TaskChanges
) -> None:
    """Where `section_id`, `after_id` and `before_id` put a task in one of its projects.

    `section_id` alone puts it at the end of that section (`null`: no section, which needs
    `project_id` to say which project). A neighbour named by `after_id` or `before_id` puts it
    right after or right before that task, in that task's section, which fixes the project
    too; `null` puts it first (`after_id`) or last (`before_id`), in `section_id`'s section or
    its own. Only homes the caller can see count, and a hidden neighbour answers as a missing
    one. A place it already has writes nothing.
    """
    if task["parent_id"]:
        raise Invalid(SUBTASK_LIVES)
    if _places(changes) and UNSET not in (changes.after_id, changes.before_id):
        raise Invalid("Give after_id or before_id, not both.")
    after = changes.after_id is not UNSET
    anchor = changes.after_id if after else changes.before_id  # UNSET, None (an edge) or an id
    section_id, project_id = changes.section_id, changes.project_id
    if section_id not in (UNSET, None):
        section = sections.get(conn, section_id)
        if section is not None and not visibility.can_see_project(
            conn, me.id, section["project_id"]
        ):
            section = None  # a private project's section answers like a missing one
        if section is None or project_id not in (UNSET, section["project_id"]):
            raise Invalid("That section isn't in that project.")
        project_id = section["project_id"]
    elif section_id is None and project_id is UNSET:
        raise Invalid("To take a task out of its section, send the project_id too.")
    homes = {h["id"]: h for h in visibility.visible_homes(conn, me.id, task["id"])}
    if anchor not in (UNSET, None):
        project_id, its_section = _neighbour_home(conn, me, task["id"], anchor, project_id)
        if section_id not in (UNSET, its_section):
            raise Invalid(NOT_THERE)
        section_id = its_section
    elif project_id is UNSET:
        if len(homes) != 1:
            raise Invalid("This task is in several projects: send project_id to say which.")
        project_id = next(iter(homes))
    if project_id not in homes:
        raise Invalid("The task isn't in that project.")
    if section_id is UNSET:
        section_id = homes[project_id]["section_id"]
    editing.require(conn, me, project_id, Action.PROJECT, TASK_ORDER)
    others = [t for t in tasks.section_order(conn, project_id, section_id) if t != task["id"]]
    if anchor is UNSET:
        at = len(others)  # `section_id` alone: the end, and nothing when it is there already
    elif anchor is None:
        at = 0 if after else len(others)
    else:
        at = others.index(anchor) + after
    if homes[project_id]["section_id"] == section_id and (
        anchor is UNSET
        or tasks.section_order(conn, project_id, section_id)
        == [*others[:at], task["id"], *others[at:]]
    ):
        return
    below = others[at] if at < len(others) else None  # none: the end, `move_to_end`'s
    above = others[at - 1] if below is not None and at > 0 else None
    place_task(conn, me, who, task, project_id, section_id, above, below)


def _neighbour_home(
    conn: sqlite3.Connection, me: User, task_id: int, neighbour: int, project_id: int | object
) -> tuple[int, int | None]:
    """The project and section of a task named as a neighbour: its home in `project_id`, or
    its only home the caller can see. A missing, hidden, trashed or nested task, or the task
    itself, is not there; an id past SQLite's range is checked before it is bound."""
    if neighbour == task_id or not 0 < neighbour < 2**63:
        raise Invalid(NOT_THERE)
    row = tasks.get(conn, neighbour)
    if row is None or row["deleted_at"] is not None or row["parent_id"] is not None:
        raise Invalid(NOT_THERE)
    homes = {h["id"]: h for h in visibility.visible_homes(conn, me.id, neighbour)}
    if project_id is UNSET:
        if len(homes) > 1:
            raise Invalid("That task is in several projects: send project_id to say which.")
        project_id = next(iter(homes), None)
    if project_id not in homes:
        raise Invalid(NOT_THERE)
    return project_id, homes[project_id]["section_id"]


def place_task(
    conn: sqlite3.Connection,
    me: User,
    who: Actor,
    task: sqlite3.Row,
    project_id: int,
    section_id: int | None,
    above: int | None,
    below: int | None,
) -> None:
    """Put a task's home in one project into a section, between two of its tasks, or at its
    end when neither is named: the web's drop, and `PATCH`'s and `update_task`'s places. The
    neighbours keep `tasks.move`'s forgiving reading (one no longer there is ignored), so a
    page's stale drop still lands where it always has. Inside the caller's write; the rule
    first, then one `position` row."""
    editing.require(conn, me, project_id, Action.PROJECT, TASK_ORDER)
    if task["parent_id"]:
        raise Invalid(SUBTASK_LIVES)
    before = place(conn, task["id"], project_id)
    if above is None and below is None:
        tasks.move_to_end(conn, task["id"], project_id=project_id, section_id=section_id)
    else:
        tasks.move(
            conn, task["id"], project_id=project_id, section_id=section_id, above=above, below=below
        )
    moved(conn, who, task["id"], project_id, before)


def _set_values(
    conn: sqlite3.Connection, me: User, who: Actor, task_id: int, values: dict[str, Any]
) -> None:
    """Custom-field values, each typed as the task's `fields` reads it, keyed by a field's id
    or its name as the task's `field_ids` shows it; a select's options by id or label, a team
    by id or name.

    Labels and team names become ids before `fields.set_value`, so the type checks, a multi select's
    replacing and the history rows are the ones an edit in the browser writes. A refusal names
    the key as it was sent, and rolls back the whole request with the write it is in.
    """
    editing.require(conn, me, task_id, Action.TASK, VALUES)
    shown = fields.of_task(conn, me.id, task_id)
    for key, value in values.items():
        fld = _field_for(key, shown)
        before = activity.raw(fld, fields.value(conn, task_id, fld.id))
        try:
            fields.set_value(conn, task_id, fld, _raw(fld, _by_id(conn, fld, value)))
        except Invalid as error:
            raise Invalid(f"fields: {key}: {error}") from None
        after = activity.raw(fld, fields.value(conn, task_id, fld.id))
        activity.task(conn, who, task_id, f"field:{fld.id}", before, after)


def _field_for(key: str, shown: list[Field]) -> Field:
    """The task's field a key names, or a refusal.

    In this order, and no other: digits that are one of its fields' ids name that field, so
    every request that worked with ids alone means what it did; a key exactly as `field_ids`
    shows it (`shape.field_keys`) names the field it is shown for; a field's own name names it,
    and a name more than one field has is refused, naming the key `field_ids` shows for each;
    only text no field has as its name is read as `Name #<id>`, a field of that name and id.
    A key a read shows always writes its field; past that, a literal name beats a parsed `#<id>`.
    """
    by_id = {f.id: f for f in shown}
    if (ident := ids.read(key)) in by_id:
        return by_id[ident]
    keys = shape.field_keys(shown)
    by_key = {k: by_id[i] for i, k in keys.items()}
    if key in by_key:
        return by_key[key]
    named = [f for f in shown if f.name == key]
    if len(named) > 1:
        listed = " or ".join(f'"{keys[f.id]}"' for f in named)
        raise Invalid(
            f'fields: {key}: more than one of this task\'s fields is named "{key}"; give the'
            f" one you mean as {listed}, or by its id."
        )
    if named:
        return named[0]
    name, mark, ident = key.rpartition(" #")
    found = by_id.get(ids.read(ident)) if mark else None
    if found is not None and found.name == name:
        return found
    raise Invalid(f"fields: {key} isn't one of this task's fields.")


def _by_id(conn: sqlite3.Connection, fld: Field, value: Any) -> Any:
    """A select's value with each label turned into its option's id, and a team field's name
    into its team's id; any other value, and a multi select's text (ids comma-joined, as
    before), as it came. A blank label or name names nothing, so it is refused rather than
    clearing."""
    if fld.type == "team":
        return _team_for(conn, fld, value)
    if fld.type == "single_select":
        return _option_for(conn, fld, value)
    if fld.type == "multi_select" and isinstance(value, list):
        return [_option_for(conn, fld, item) for item in value]
    if fld.type == "multi_select" and isinstance(value, str) and not value.strip():
        return _option_for(conn, fld, value)
    return value


def _option_for(conn: sqlite3.Connection, fld: Field, value: Any) -> Any:
    """One option of a select. An id stays as it came: a number, the `{id, label}` object a
    task reads back, or digits that are one of this field's options' ids (archived ones too,
    so `set_value` refuses those as before). Other text is a label, matched against the live
    options with case and extra spaces ignored; it must name exactly one (a blank one names
    none)."""
    if not isinstance(value, str):
        return value
    label = " ".join(value.split())
    every = fields.options(conn, fld.id, archived=True)
    if ids.read(label) in {o["id"] for o in every}:
        return value
    named = [o for o in every if _folded(o["label"]) == _folded(label)]
    live = [o["id"] for o in named if not o["archived_at"]]
    if len(live) == 1:
        return live[0]
    if live:
        raise Invalid(f'more than one option is labelled "{label}"; give its id.')
    if named:
        raise Invalid(f'"{label}" is archived.')
    raise Invalid(f'no option is labelled "{label}".')


def _team_for(conn: sqlite3.Connection, fld: Field, value: Any) -> Any:
    """A team field's value. An id stays as it came: a number, the `{id, name}` object a task
    reads back, or digits that are a team's id, as a select's option's digits are. Other text
    is a name, matched against every team with case and extra spaces ignored
    (`teams.named`); it must name exactly one. A blank one names no team and is refused, not
    taken as a clear: only `null` clears a team."""
    if not isinstance(value, str):
        return value
    name = " ".join(value.split())
    if not name:
        raise _wrong(fld)
    team_id = ids.read(name)
    if team_id is not None and teams.get(conn, team_id) is not None:
        return name
    found = teams.named(conn, name)
    if len(found) == 1:
        return found[0]["id"]
    if found:
        raise Invalid(f'{len(found)} teams are called "{name}"; give the one you mean by its id.')
    raise Invalid(f'No team is called "{name}".')


def _folded(text: str) -> str:
    return " ".join(text.split()).casefold()


# What a value of each type is, in a refusal's words, and the keys of the object a task reads
# back for the types that may be given one (a select's option, a person).
TAKES = {
    "text": "text",
    "number": "a number",
    "date": "a date, YYYY-MM-DD",
    "datetime": "a date and time, YYYY-MM-DDTHH:MM",
    "single_select": "an option's id or label",
    "multi_select": "a list of its options' ids or labels",
    "person": "a person's id",
    "team": "a team's id or name",
}
READ_BACK = {
    "single_select": {"id", "label"},
    "multi_select": {"id", "label"},
    "person": {"id", "name"},
    "team": {"id", "name"},
}
WORDS = ("text", "date", "datetime")  # these take text only: a number or true isn't one
WHOLE = ("team",)  # an id only: 1.5 is a number but no team's id


def _raw(fld: Field, value: Any) -> str:
    """A JSON value as the field editors send it, if it is a shape the field's type takes:
    `null` (which clears); text; a number, or an id, as a number or its digits; the `{id, …}`
    object a task reads back for a select's option, a person or a team; and for a multi select,
    a list of those (or ids comma-joined, as before). Anything else is refused, so a mistaken
    shape never clears or changes a value."""
    if value is None:
        return ""
    if fld.type == "multi_select" and isinstance(value, list):
        return ",".join(_one(fld, item) for item in value)
    return _one(fld, value)


def _one(fld: Field, value: Any) -> str:
    """One value (one item of a multi select's list) as text, or a refusal saying what the
    field takes."""
    if isinstance(value, str):
        return value
    number = isinstance(value, int | float) and not isinstance(value, bool)
    if number and fld.type not in WORDS and (isinstance(value, int) or fld.type not in WHOLE):
        return str(value)
    if isinstance(value, dict) and fld.type in READ_BACK:
        ident = value.get("id")
        if set(value) <= READ_BACK[fld.type] and type(ident) is int:
            return str(ident)
    raise _wrong(fld)


def _wrong(fld: Field) -> Invalid:
    """The refusal of a value of a shape the field's type doesn't take, saying what it takes."""
    return Invalid(f"this field takes {TAKES.get(fld.type, 'no value')}, or null to clear it.")


def change_project(
    db: Database, me: User, who: Actor, project: sqlite3.Row, changes: schemas.ProjectChanges
) -> None:
    """Rename, restyle, archive or unarchive a project; make it public or private (its owner)."""
    looks = {
        key: getattr(changes, key)
        for key in ("name", "icon", "colour", "visibility")
        if getattr(changes, key) is not UNSET
    }
    with db.write() as conn:
        if looks:
            editing.require(conn, me, project["id"], Action.PROJECT, LOOK)
            values, error = clean_project({**dict(project), **looks})
            if error:
                raise Invalid(error)
            if values["visibility"] != project["visibility"]:
                editing.require(conn, me, project["id"], Action.VISIBILITY)
            projects.update(conn, project["id"], **values)
            for key in ("name", "icon", "colour", "visibility"):
                activity.project(conn, who, project["id"], key, project[key], values[key])
        if changes.archived is not UNSET:
            editing.require(conn, me, project["id"], Action.PROJECT, ARCHIVING)
            was = project["archived_at"] is not None
            if changes.archived and project["is_inbox"]:
                raise Invalid("The Inbox can't be archived.")
            if changes.archived != was:
                (projects.archive if changes.archived else projects.unarchive)(conn, project["id"])
                activity.project(conn, who, project["id"], "archived", was, changes.archived)


def add_section(
    db: Database,
    me: User,
    who: Actor,
    project: sqlite3.Row,
    name: str,
    after: int | object | None = UNSET,
) -> int:
    """A new section at the end of a project, or right after one of its sections (`None`:
    first)."""
    with db.write() as conn:
        editing.require(conn, me, project["id"], Action.PROJECT, SECTIONS)
        name = section_name(name)
        section_id = sections.create(conn, project["id"], name)
        if after is not UNSET:
            _place(conn, section_id, project["id"], after)
        activity.project(conn, who, project["id"], "section", None, _ref(section_id, name))
    return section_id


def change_section(
    db: Database, me: User, who: Actor, section: sqlite3.Row, changes: schemas.SectionChanges
) -> None:
    """Rename a section, put it right after another of its project's (`None`: first), or both;
    a name or a place it already has changes nothing."""
    project_id = section["project_id"]
    with db.write() as conn:
        editing.require(conn, me, project_id, Action.PROJECT, SECTIONS)
        if changes.name is not UNSET:
            name = section_name(changes.name)
            if name != section["name"]:
                sections.rename(conn, section["id"], name)
                before, after = _ref(section["id"], section["name"]), _ref(section["id"], name)
                activity.project(conn, who, project_id, "section", before, after)
        if changes.after_id is not UNSET:
            order = [s["id"] for s in sections.of_project(conn, project_id)]
            _place(conn, section["id"], project_id, changes.after_id)
            now = [s["id"] for s in sections.of_project(conn, project_id)]
            activity.project(conn, who, project_id, "section_order", order, now)


def delete_section(db: Database, me: User, who: Actor, section: sqlite3.Row) -> None:
    """Delete a section; its tasks move, in their order, to the end of the project's tasks in
    no section, and no one's folds keep it."""
    project_id = section["project_id"]
    with db.write() as conn:
        editing.require(conn, me, project_id, Action.PROJECT, SECTIONS)
        sections.delete(conn, section["id"])
        views.forget_section(conn, project_id, section["id"])
        activity.project(conn, who, project_id, "section", _ref(section["id"], section["name"]))


def section_name(name: str) -> str:
    """A section's name with its spaces folded, or a refusal."""
    name = " ".join(name.split())
    if not name:
        raise Invalid("A section needs a name.")
    if len(name) > NAME_MAX:
        raise Invalid(f"Section names stop at {NAME_MAX} characters.")
    return name


def _place(conn: sqlite3.Connection, section_id: int, project_id: int, after: int | None) -> None:
    """Put a section right after another of its project's, or first (`None`). Any other
    neighbour, the section itself included, is refused. A place it has already writes nothing."""
    order = [s["id"] for s in sections.of_project(conn, project_id)]
    others = [i for i in order if i != section_id]
    if after is not None and after not in others:
        raise Invalid("That section isn't in this project.")
    at = 0 if after is None else others.index(after) + 1
    if [*others[:at], section_id, *others[at:]] == order:
        return
    above = others[at - 1] if at else None
    below = others[at] if at < len(others) else None
    sections.move(conn, section_id, above=above, below=below)


def _ref(section_id: int, name: str) -> dict[str, object]:
    """A section, as the activity log keeps it: its id and the name it had."""
    return {"id": section_id, "name": name}


def add_home(db: Database, me: User, who: Actor, task: sqlite3.Row, new: schemas.NewHome) -> None:
    """Put a task in another project, at the end of one of its sections (or of none)."""
    with db.write() as conn:
        editing.require(conn, me, task["id"], Action.ASSIGN, "which projects this task is in")
        if task["parent_id"]:
            raise Invalid(SUBTASK_LIVES)
        project_or_404(conn, me, new.project_id)
        editing.require(conn, me, new.project_id, Action.PROJECT, TASKS)
        if new.section_id is not None:
            section = sections.get(conn, new.section_id)
            if section is None or section["project_id"] != new.project_id:
                raise Invalid("That section isn't in that project.")
        if tasks.add_home(conn, task["id"], new.project_id, new.section_id):
            home = {"project": new.project_id}
            activity.task(conn, who, task["id"], "homes", None, home, project_id=new.project_id)


def remove_home(db: Database, me: User, who: Actor, task: sqlite3.Row, project_id: int) -> None:
    """Take a task out of one of its projects; its last one you can see stays."""
    with db.write() as conn:
        homes = {h["id"] for h in visibility.visible_homes(conn, me.id, task["id"])}
        if project_id not in homes:
            raise NotFoundException()
        editing.require(conn, me, project_id, Action.PROJECT, TASKS)
        if task["parent_id"]:
            raise Invalid(SUBTASK_LIVES)
        if len(homes) <= 1 or not tasks.remove_home(conn, task["id"], project_id):
            raise Invalid("A task needs at least one project. Add it somewhere else first.")
        home = {"project": project_id}
        activity.task(conn, who, task["id"], "homes", home, None, project_id=project_id)


def add_dependency(db: Database, me: User, who: Actor, task_id: int, blocker_id: int) -> None:
    """Say a task waits on another. Both must be live and visible (else 404, the blocker
    before the rights, so a hidden task is not found for everyone); then whoever may change
    the waiting task may (B19). Adding one that is there changes nothing; one that would close
    a loop is refused (`cairn.db.dependencies`)."""
    with db.write() as conn:
        live_task_or_404(conn, me, task_id)
        live_task_or_404(conn, me, blocker_id)
        editing.require(conn, me, task_id, Action.TASK, WAITS_ON)
        dependencies.add(conn, who, task_id, blocker_id)


def remove_dependency(db: Database, me: User, who: Actor, task_id: int, blocker_id: int) -> None:
    """A task no longer waits on another, under `add_dependency`'s checks; removing one that
    isn't there changes nothing."""
    with db.write() as conn:
        live_task_or_404(conn, me, task_id)
        live_task_or_404(conn, me, blocker_id)
        editing.require(conn, me, task_id, Action.TASK, WAITS_ON)
        dependencies.remove(conn, who, task_id, blocker_id)


# The routes -----------------------------------------------------------------------------


@patch("/projects/{project_id:int}")
def update_project(
    request: Request, db: DB, project_id: FromPath[int], data: JSONBody[schemas.ProjectChanges]
) -> schemas.Project:
    project = project_or_404(db.read, request.user, project_id)
    change_project(db, request.user, actor(request), project, data)
    return read.one_project_shape(db.read, project_id)


@post("/projects/{project_id:int}/sections")
def create_section(
    request: Request, db: DB, project_id: FromPath[int], data: JSONBody[schemas.NewSection]
) -> schemas.Section:
    project = project_or_404(db.read, request.user, project_id)
    section_id = add_section(db, request.user, actor(request), project, data.name, data.after_id)
    return section_shape(db.read, section_id)


@patch("/sections/{section_id:int}")
def update_section(
    request: Request, db: DB, section_id: FromPath[int], data: JSONBody[schemas.SectionChanges]
) -> schemas.Section:
    section = section_or_404(db.read, request.user, section_id)
    change_section(db, request.user, actor(request), section, data)
    return section_shape(db.read, section_id)


@delete("/sections/{section_id:int}")
def remove_section(request: Request, db: DB, section_id: FromPath[int]) -> schemas.Project:
    """Delete a section; answers with its project, as `GET /projects/{id}` gives it."""
    section = section_or_404(db.read, request.user, section_id)
    delete_section(db, request.user, actor(request), section)
    return read.one_project_shape(db.read, section["project_id"])


def section_shape(conn: sqlite3.Connection, section_id: int) -> schemas.Section:
    return schemas.Section(id=section_id, name=sections.get(conn, section_id)["name"])


@post("/tasks/{task_id:int}/subtasks")
def create_subtask(
    request: Request, db: DB, task_id: FromPath[int], data: JSONBody[schemas.NewSubtask]
) -> schemas.TaskDetail:
    parent = live_task_or_404(db.read, request.user, task_id)
    sub_id = add_subtask(db, request.user, actor(request), parent, data)
    return shape.task_detail(db.read, request.user, sub_id)


@post("/tasks/{task_id:int}/homes")
def create_home(
    request: Request, db: DB, task_id: FromPath[int], data: JSONBody[schemas.NewHome]
) -> schemas.TaskDetail:
    task = live_task_or_404(db.read, request.user, task_id)
    add_home(db, request.user, actor(request), task, data)
    return shape.task_detail(db.read, request.user, task_id)


@delete("/tasks/{task_id:int}/homes/{project_id:int}")
def delete_home(
    request: Request, db: DB, task_id: FromPath[int], project_id: FromPath[int]
) -> schemas.TaskDetail:
    task = live_task_or_404(db.read, request.user, task_id)
    remove_home(db, request.user, actor(request), task, project_id)
    return shape.task_detail(db.read, request.user, task_id)


@post("/tasks/{task_id:int}/blocked-by")
def create_dependency(
    request: Request, db: DB, task_id: FromPath[int], data: JSONBody[schemas.NewDependency]
) -> schemas.TaskDetail:
    add_dependency(db, request.user, actor(request), task_id, data.blocked_by)
    return shape.task_detail(db.read, request.user, task_id)


@delete("/tasks/{task_id:int}/blocked-by/{blocker_id:int}")
def delete_dependency(
    request: Request, db: DB, task_id: FromPath[int], blocker_id: FromPath[int]
) -> schemas.TaskDetail:
    remove_dependency(db, request.user, actor(request), task_id, blocker_id)
    return shape.task_detail(db.read, request.user, task_id)


@post("/projects/{project_id:int}/tasks")
def create_task(
    request: Request, db: DB, project_id: FromPath[int], data: JSONBody[schemas.NewTask]
) -> schemas.TaskDetail:
    project = project_or_404(db.read, request.user, project_id)
    task_id = add_task(db, request.user, actor(request), project, data)
    return shape.task_detail(db.read, request.user, task_id)


@patch("/tasks/{task_id:int}")
def update_task(
    request: Request, db: DB, task_id: FromPath[int], data: JSONBody[schemas.TaskChanges]
) -> schemas.TaskDetail:
    task = live_task_or_404(db.read, request.user, task_id)
    change_task(db, request.user, actor(request), task, data)
    return shape.task_detail(db.read, request.user, task_id)


@post("/tasks/{task_id:int}/comments")
def add_comment(
    request: Request, db: DB, task_id: FromPath[int], data: JSONBody[schemas.NewComment]
) -> schemas.Comment:
    """Comment on a task the caller can see (anyone who sees it may)."""
    comment_id = comment_on(db, request.user, actor(request), task_id, data.body)
    return comment_shape(db.read, comment_id)


def comment_on(db: Database, me: User, who: Actor, task_id: int, body: str) -> int:
    """Comment on a live task the caller can see; returns the comment's id."""
    live_task_or_404(db.read, me, task_id)
    with db.write() as conn:
        editing.require(conn, me, task_id, Action.COMMENT)
        try:
            comment_id = comments.add(conn, task_id, me.id, body)
        except comments.Invalid as error:
            raise Invalid(str(error)) from None
        comments.log(conn, who, task_id, None, comments.ref(comments.get(conn, comment_id)))
    return comment_id


def comment_shape(conn: sqlite3.Connection, comment_id: int) -> schemas.Comment:
    made = conn.execute(
        "SELECT c.id, c.author_id, u.display_name AS author_name, c.body, c.created_at,"
        " c.edited_at FROM comment c JOIN user u ON u.id = c.author_id WHERE c.id = ?",
        (comment_id,),
    ).fetchone()
    return schemas.Comment(
        id=made["id"],
        author=schemas.Ref(id=made["author_id"], name=made["author_name"]),
        body=made["body"],
        created_at=made["created_at"],
        edited_at=made["edited_at"],
    )


def _live_comment_or_404(conn: sqlite3.Connection, me: User, comment_id: int) -> sqlite3.Row:
    """A live comment on a live task the caller can see."""
    found = comments.get(conn, comment_id)
    if found is None or found["deleted_at"] is not None:
        raise NotFoundException()
    live_task_or_404(conn, me, found["task_id"])
    return found


@patch("/comments/{comment_id:int}")
def update_comment(
    request: Request, db: DB, comment_id: FromPath[int], data: JSONBody[schemas.NewComment]
) -> schemas.Comment:
    """Change a comment's words: its author's, or an admin's."""
    found = _live_comment_or_404(db.read, request.user, comment_id)
    with db.write() as conn:
        editing.require(conn, request.user, comment_id, Action.COMMENT_EDIT, "a comment")
        try:
            comments.edit(conn, comment_id, data.body)
        except comments.Invalid as error:
            raise Invalid(str(error)) from None
        after = comments.ref(comments.get(conn, comment_id))
        comments.log(conn, actor(request), found["task_id"], comments.ref(found), after)
    return comment_shape(db.read, comment_id)


@delete("/comments/{comment_id:int}")
def delete_comment(request: Request, db: DB, comment_id: FromPath[int]) -> schemas.TaskDetail:
    """Delete a comment (softly): its author's, or an admin's. Answers with the task."""
    found = _live_comment_or_404(db.read, request.user, comment_id)
    with db.write() as conn:
        editing.require(conn, request.user, comment_id, Action.COMMENT_EDIT, "a comment")
        comments.delete(conn, comment_id)
        comments.log(conn, actor(request), found["task_id"], comments.ref(found), None)
    return shape.task_detail(db.read, request.user, found["task_id"])


ROUTES = [
    update_project,
    create_section,
    update_section,
    remove_section,
    create_task,
    create_subtask,
    update_task,
    create_home,
    delete_home,
    create_dependency,
    delete_dependency,
    add_comment,
    update_comment,
    delete_comment,
]
