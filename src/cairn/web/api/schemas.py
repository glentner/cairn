"""The API's JSON, both ways: every body `/api/v1` takes or gives is a msgspec Struct here.

Requests are strict: unknown keys are refused, dates are `YYYY-MM-DD`, ids are integers. A
PATCH tells "leave alone" (the key is absent, `UNSET`) from "clear" (`null`).
"""

from __future__ import annotations

from datetime import date
from typing import Any

from msgspec import UNSET, Struct, UnsetType

# Asked ----------------------------------------------------------------------------------


class TokenRequest(Struct, forbid_unknown_fields=True):
    key_id: str
    secret: str


class NewTask(Struct, forbid_unknown_fields=True):
    title: str
    notes: str = ""
    section_id: int | None = None
    assignee_id: int | None = None
    team_id: int | None = None
    due_date: date | None = None
    start_date: date | None = None
    milestone: bool = False


class NewSubtask(NewTask, forbid_unknown_fields=True):
    # A subtask lives where its parent does: a project here is refused, by the action, with
    # that reason (as a `section_id` is), never as an unknown key; `null`, like a `null`
    # `section_id`, names none.
    project_id: int | UnsetType | None = UNSET


class TaskChanges(Struct, forbid_unknown_fields=True):
    title: str | UnsetType = UNSET
    notes: str | UnsetType = UNSET
    # Moves the task to the end of a section of one of its projects; `null` (no section)
    # needs `project_id` to say which project.
    section_id: int | UnsetType | None = UNSET
    project_id: int | UnsetType = UNSET
    # Puts it right after, or right before, another task, in that task's section; `null` puts
    # it first (after_id) or last (before_id), in its section or in `section_id`'s.
    after_id: int | UnsetType | None = UNSET
    before_id: int | UnsetType | None = UNSET
    assignee_id: int | UnsetType | None = UNSET
    team_id: int | UnsetType | None = UNSET
    due_date: date | UnsetType | None = UNSET
    start_date: date | UnsetType | None = UNSET
    completed: bool | UnsetType = UNSET
    milestone: bool | UnsetType = UNSET
    # Custom-field values, typed as a task's `fields` reads them; `null` clears. A key is a
    # field's id or its name as the task's `field_ids` shows it, and a select's value an
    # option's id or its label. Keys are strings, as JSON's are, so a name can be one.
    fields: dict[str, Any] | UnsetType = UNSET


class ProjectChanges(Struct, forbid_unknown_fields=True):
    name: str | UnsetType = UNSET
    icon: str | UnsetType = UNSET
    colour: str | UnsetType = UNSET
    visibility: str | UnsetType = UNSET
    archived: bool | UnsetType = UNSET


class NewSection(Struct, forbid_unknown_fields=True):
    name: str
    # Right after this section of the project; `null`: first; left out: at the end.
    after_id: int | UnsetType | None = UNSET


class SectionChanges(Struct, forbid_unknown_fields=True):
    name: str | UnsetType = UNSET
    # Right after this section of the project; `null`: first; left out: where it is.
    after_id: int | UnsetType | None = UNSET


class NewHome(Struct, forbid_unknown_fields=True):
    project_id: int
    section_id: int | None = None


class NewDependency(Struct, forbid_unknown_fields=True):
    blocked_by: int


class NewLink(Struct, forbid_unknown_fields=True):
    url: str
    name: str | None = None


class NewColumn(Struct, forbid_unknown_fields=True):
    field_id: int


class NewOption(Struct, forbid_unknown_fields=True):
    label: str
    colour: str | None = None  # one of the twelve; else the next round the wheel


class NewField(Struct, forbid_unknown_fields=True):
    project_id: int  # every field is made on a project, as its last column
    name: str
    type: str
    # A select's options in order, each a label or {label, colour}.
    options: list[str | NewOption] = []
    precision: int | None = None  # a number's decimal places
    unit: str | None = None  # a number's unit


class AttachmentChanges(Struct, forbid_unknown_fields=True):
    name: str | UnsetType = UNSET
    trashed: bool | UnsetType = UNSET


# Answered -------------------------------------------------------------------------------


class Token(Struct):
    access_token: str
    expires_in: int
    token_type: str = "bearer"


class Me(Struct):
    id: int
    username: str
    display_name: str
    email: str
    is_admin: bool


class Person(Struct):
    id: int
    username: str
    display_name: str
    email: str | UnsetType = UNSET  # only for an admin asking


class Ref(Struct):
    """Someone or something a task points at, by id and name."""

    id: int
    name: str


class Group(Struct):
    """The lane a task is in: the grouping's key, and its value's id and name."""

    key: str
    id: int
    name: str


class Team(Struct):
    id: int
    name: str
    slug: str
    colour: str
    description: str
    member_ids: list[int]


class Section(Struct):
    id: int
    name: str


class Project(Struct):
    id: int
    name: str
    icon: str
    colour: str
    visibility: str
    owner_id: int
    is_inbox: bool
    archived: bool
    sections: list[Section]


class Home(Struct):
    """One of a task's projects the caller can see, and the task's section there."""

    project_id: int
    project: str
    section_id: int | None
    section: str | None


class Task(Struct):
    id: int
    title: str
    notes: str
    parent_id: int | None
    assignee: Ref | None
    team: Ref | None
    start_date: str | None
    due_date: str | None
    due_time: str | None
    completed: bool
    completed_at: str | None
    milestone: bool
    created_at: str
    updated_at: str
    homes: list[Home]
    # Custom fields of the caller's visible homes: {name: value} and {name: field id}.
    fields: dict[str, Any]
    field_ids: dict[str, int]
    # In a project's list, the task's section there; elsewhere None.
    section_id: int | None = None
    section: str | None = None
    # In a grouped project's list, the task's lane there (None for "No value"); absent when
    # the answer is ungrouped, and everywhere else.
    group: Group | UnsetType | None = UNSET


class Subtask(Struct):
    id: int
    title: str
    assignee: Ref | None
    due_date: str | None
    completed: bool


class TaskPerson(Struct):
    id: int
    display_name: str
    role: str


class NewComment(Struct, forbid_unknown_fields=True):
    body: str


class Comment(Struct):
    id: int
    author: Ref
    body: str
    created_at: str
    edited_at: str | None


class Dependency(Struct):
    """A task another waits on, or one waiting on it: only one the caller sees, never trashed."""

    id: int
    title: str
    completed: bool


class TaskDetail(Task):
    subtasks: list[Subtask] = []
    people: list[TaskPerson] = []
    comments: list[Comment] = []
    blocked_by: list[Dependency] = []
    blocking: list[Dependency] = []


class FieldOption(Struct):
    id: int
    label: str
    colour: str


class CustomField(Struct):
    """A field of the shared library: a number's places and unit (`unit` null when it has
    none), null for every other type; a select's live options in order, `[]` for the rest."""

    id: int
    name: str
    type: str  # text, number, date, datetime, single_select, multi_select, person, team
    precision: int | None
    unit: str | None
    options: list[FieldOption]


class Provider(Struct):
    slug: str
    label: str


class Attachment(Struct):
    """A file Cairn stores (`kind` "file": `bytes`, `mime`, `download`) or a link to
    something kept elsewhere (`kind` "link": `url`, `provider` when known)."""

    id: int
    kind: str
    name: str
    type: str  # pdf, table, markdown, text, image, slides, archive, generic, web
    task_id: int | None
    project_id: int | None
    added_by: Ref
    added_at: str
    trashed: bool
    url: str | None = None
    provider: Provider | None = None
    bytes: int | None = None
    mime: str | None = None
    sha256: str | None = None
    download: str | None = None


# Search: each result is tagged by its `kind`, which is written first. Every result has an
# `id`, a `title` (a task's title, a project's or team's name, a person's display name, a
# comment's task's title), a plain-text `excerpt` around the match, and its page's `url`.


class TaskRef(Struct):
    id: int
    title: str


class Hit(Struct, tag_field="kind"):
    id: int
    title: str
    excerpt: str
    url: str  # root-relative


class TaskHit(Hit, tag="task"):
    homes: list[Home]
    completed: bool
    parent: TaskRef | None  # None for a parent the caller can't see, or one in the trash


class ProjectHit(Hit, tag="project"):
    archived: bool
    visibility: str


class PersonHit(Hit, tag="person"):
    username: str
    email: str | UnsetType = UNSET  # only for an admin asking


class TeamHit(Hit, tag="team"):
    pass


class CommentHit(Hit, tag="comment"):
    task: TaskRef
    author: Ref


AnyHit = TaskHit | ProjectHit | PersonHit | TeamHit | CommentHit


class KindResults(Struct):
    """One kind's results, and whether more match than it holds."""

    results: list[AnyHit]
    more: bool


class Found(Struct):
    """A search's results, grouped by kind in the order they rank."""

    tasks: KindResults
    projects: KindResults
    people: KindResults
    teams: KindResults
    comments: KindResults


class Page(Struct):
    """One kind's results, a page at a time: `next` is what to send as `cursor` for the next
    page, null on the last."""

    results: list[AnyHit]
    next: str | None


class SearchArgs(Struct, forbid_unknown_fields=True):
    """The search tool's arguments besides its query, converted as the route's query string."""

    kind: str | None = None
    limit: int | None = None
    cursor: str | None = None


class Error(Struct):
    error: str
