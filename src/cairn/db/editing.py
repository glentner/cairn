"""Who may change what (B19), in one place, beside `cairn.db.visibility`.

The whole rule is `can_edit(conn, user, target, action)`. Nothing can be changed that can't be
seen, so it asks visibility first; then:

- **Project editors** of a project are its owner, the users and teams listed as its editors
  (`project_editor`), and admins.
- `PROJECT`: the project and its structure (name, colour, icon, archiving, sections, its
  columns, its editors, creating tasks in it, adding a task to it or taking one out, moving
  and reordering its tasks): its project editors.
- `VISIBILITY`: public or private: its owner alone, and never the Inbox. Making a project
  private hides it from everyone else, its editors and admins included, so only the person
  who keeps seeing it may do that.
- `TASK`: a task's own content (title, notes, dates, custom-field values, completing, its
  subtasks): its assignee, the members of its owning team, the project editors of any of its
  homes, and admins. A subtask inherits: its parent's assignee and team count for it too.
- `ASSIGN`: a task's assignments (assignee, owning team, the people involved or interested),
  and adding it to another project: the project editors of any of its homes, and admins.
- `TRASH`: deleting a task or bringing it back: the project editors of every one of its
  homes, since the trash takes it out of all of them.
- `RESTORE`: putting back a value from a task's history: as `ASSIGN`.
- `FIELD`: a library field's name, settings and options, which are project structure: the
  project editors of any project the user can see that shows it (projects they can't see
  don't hold them back); a field shown nowhere, its creator; admins.
- `COMMENT`: anyone who can see the task. `COMMENT_EDIT`: the author, and admins.

Only homes the user can see count towards being a project editor of a task. Everyone's own
settings, keys and password, and `/admin` for admins, are guarded where they live.

`require()` is `can_edit` that raises `PermissionDeniedException` with the rule's sentence;
pages show it in a toast and `/api/v1` answers `403 {"error": …}` with the same words.
`can_edit` is also what templates ask (`can_edit(id, action)`, `cairn.web.http`), so the
interface offers exactly the edits the routes will take.
"""

from __future__ import annotations

import sqlite3
from enum import StrEnum

from litestar.exceptions import PermissionDeniedException

from cairn.db.users import User
from cairn.db.visibility import can_see_task, project_visible


class Action(StrEnum):
    PROJECT = "project"
    VISIBILITY = "visibility"
    TASK = "task"
    ASSIGN = "assign"
    TRASH = "trash"
    RESTORE = "restore"
    FIELD = "field"
    COMMENT = "comment"
    COMMENT_EDIT = "comment_edit"


# What a refusal says, the same on a page and through the API. `{what}` names the part.
RULES: dict[Action, str] = {
    Action.PROJECT: "Only this project's editors can change {what}.",
    Action.VISIBILITY: "Only the project's owner can make it public or private.",
    Action.TASK: (
        "Only the assignee, the owning team and the project's editors can change {what}."
    ),
    Action.ASSIGN: "Only the project's editors can change {what}.",
    Action.TRASH: "Only the editors of every project this task is in can {what}.",
    Action.RESTORE: "Only the project's editors can restore {what}.",
    Action.FIELD: "Only the editors of a project showing this field can change {what}.",
    Action.COMMENT: "Only people who can see this task can comment on it.",
    Action.COMMENT_EDIT: "Only its author can change {what}.",
}
DEFAULT_WHAT: dict[Action, str] = {
    Action.PROJECT: "it",
    Action.TASK: "this task",
    Action.ASSIGN: "who this task is assigned to",
    Action.TRASH: "delete it",
    Action.RESTORE: "this task's history",
    Action.FIELD: "it",
    Action.COMMENT_EDIT: "a comment",
}


def project_editor(alias: str = "p") -> str:
    """A WHERE fragment: `:me` is a project editor of the project row `alias` (admins aside)."""
    return (
        f"({alias}.owner_id = :me OR EXISTS (SELECT 1 FROM project_editor pe"
        f" WHERE pe.project_id = {alias}.id AND (pe.user_id = :me OR pe.team_id IN"
        " (SELECT tm.team_id FROM team_member tm WHERE tm.user_id = :me))))"
    )


# `:me` edits the project `p`: it is visible to them, and they are admin or its editor.
_EDITS = f"({project_visible('p')} AND (:admin OR {project_editor('p')}))"

# `:me` is a project editor of a home of `:target` they can see.
_EDITS_A_HOME = (
    "SELECT 1 FROM task_home h JOIN project p ON p.id = h.project_id"
    f" WHERE h.task_id = :target AND {_EDITS} LIMIT 1"
)

# A home of `:target` that `:me` doesn't edit: trashing needs there to be none.
_HOME_NOT_EDITED = (
    "SELECT 1 FROM task_home h JOIN project p ON p.id = h.project_id"
    f" WHERE h.task_id = :target AND NOT {_EDITS} LIMIT 1"
)

# `:me` is the assignee, or on the owning team, of `:target` or of a task above it.
_HOLDS = """
WITH RECURSIVE up(id, parent_id, assignee_id, team_id) AS (
    SELECT id, parent_id, assignee_id, team_id FROM task WHERE id = :target
    UNION ALL
    SELECT t.id, t.parent_id, t.assignee_id, t.team_id FROM task t JOIN up ON t.id = up.parent_id
)
SELECT 1 FROM up
 WHERE up.assignee_id = :me
    OR up.team_id IN (SELECT tm.team_id FROM team_member tm WHERE tm.user_id = :me)
 LIMIT 1
"""

# The projects that show a field as a column.
_SHOWN_IN = "SELECT pf.project_id AS id FROM project_field pf WHERE pf.field_id = :target"

# `:me` edits a project they can see that shows the field `:target`.
_EDITS_A_SHOWING = (
    "SELECT 1 FROM project_field pf JOIN project p ON p.id = pf.project_id"
    f" WHERE pf.field_id = :target AND {_EDITS} LIMIT 1"
)


def can_edit(conn: sqlite3.Connection, user: User, target: int, action: Action | str) -> bool:
    """Whether `user` may make the change `action` names on `target` (a project, task, field
    or comment id, by the action). The one rule; see the module's docstring."""
    action = Action(action)
    params = {"me": user.id, "admin": int(user.is_admin), "target": target}

    def found(query: str) -> bool:
        return conn.execute(query, params).fetchone() is not None

    match action:
        case Action.PROJECT:
            return found(f"SELECT 1 FROM project p WHERE p.id = :target AND {_EDITS}")
        case Action.VISIBILITY:
            return found(
                "SELECT 1 FROM project p WHERE p.id = :target AND p.owner_id = :me"
                " AND p.is_inbox = 0"
            )
        case Action.TASK:
            if not can_see_task(conn, user.id, target):
                return False
            return user.is_admin or found(_EDITS_A_HOME) or found(_HOLDS)
        case Action.ASSIGN | Action.RESTORE:
            return can_see_task(conn, user.id, target) and (user.is_admin or found(_EDITS_A_HOME))
        case Action.TRASH:
            return can_see_task(conn, user.id, target) and not found(_HOME_NOT_EDITED)
        case Action.FIELD:
            field = conn.execute("SELECT created_by FROM field WHERE id = ?", (target,)).fetchone()
            if field is None:
                return False
            if user.is_admin or found(_EDITS_A_SHOWING):
                return True
            return field["created_by"] == user.id and not found(_SHOWN_IN)
        case Action.COMMENT:
            return can_see_task(conn, user.id, target)
        case Action.COMMENT_EDIT:
            comment = conn.execute(
                "SELECT task_id, author_id FROM comment WHERE id = ? AND deleted_at IS NULL",
                (target,),
            ).fetchone()
            return (
                comment is not None
                and can_see_task(conn, user.id, comment["task_id"])
                and (user.is_admin or comment["author_id"] == user.id)
            )


def refusal(action: Action | str, what: str | None = None) -> str:
    """The sentence a refused `action` answers with."""
    action = Action(action)
    return RULES[action].format(what=what or DEFAULT_WHAT.get(action, "it"))


def require(
    conn: sqlite3.Connection,
    user: User,
    target: int,
    action: Action | str,
    what: str | None = None,
) -> None:
    """`can_edit`, or a 403 naming the rule (`what` names the part being changed)."""
    if not can_edit(conn, user, target, action):
        raise PermissionDeniedException(refusal(action, what))


def who_can_edit(conn: sqlite3.Connection, viewer: User, task_id: int) -> list[str]:
    """Whom to ask about a task the viewer can't change (`Action.TASK`), briefly: its assignee,
    its owning team, then the project editors of its homes the viewer can see (owners, listed
    people, listed teams). Admins, who can always, go unnamed. Short names, each once."""
    task = conn.execute(
        "SELECT t.assignee_id, u.display_name AS assignee, tm.name AS team FROM task t"
        " LEFT JOIN user u ON u.id = t.assignee_id LEFT JOIN team tm ON tm.id = t.team_id"
        " WHERE t.id = ?",
        (task_id,),
    ).fetchone()
    if task is None:
        return []
    names = []
    if task["assignee"]:
        names.append(task["assignee"].split()[0])
    if task["team"]:
        names.append(f"the {task['team']}")
    rows = conn.execute(
        "SELECT o.display_name AS person, NULL AS team, 0 AS listed, p.id"
        "  FROM task_home h JOIN project p ON p.id = h.project_id JOIN user o ON o.id = p.owner_id"
        f" WHERE h.task_id = :task AND {project_visible('p')}"
        " UNION ALL"
        " SELECT u.display_name, t.name, 1, p.id"
        "  FROM task_home h JOIN project p ON p.id = h.project_id"
        "  JOIN project_editor e ON e.project_id = p.id"
        "  LEFT JOIN user u ON u.id = e.user_id LEFT JOIN team t ON t.id = e.team_id"
        f" WHERE h.task_id = :task AND {project_visible('p')}"
        " ORDER BY 4, 3",
        {"task": task_id, "me": viewer.id},
    ).fetchall()
    for row in rows:
        names.append(f"the {row['team']}" if row["team"] else row["person"].split()[0])
    return list(dict.fromkeys(names))
