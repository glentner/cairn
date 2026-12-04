"""The MCP service at `/mcp` (B20): Cairn's tasks for a model, in the same process.

FastMCP's streamable-HTTP app is mounted at `/mcp` inside the Litestar app (`endpoint`), and its
session manager runs inside Cairn's lifespan (`cairn.web.create_app`). It is stateless and
answers in plain JSON: every request stands alone, so nothing is kept between them but the
database, and nothing new is deployed.

**Auth.** Every request carries the API key itself, `Authorization: Bearer ck_<id>.<secret>`,
checked before any MCP processing the way `POST /api/v1/auth/token` checks it
(`api_keys.verify`: hashed, constant time; a revoked key or a disabled person is refused the
same as a wrong secret) and stamping the key's `last_used_at`. A refusal is a 401 with
`{"error": …}`. Wrong keys count against `/mcp`'s own limit, per address, and once it is spent
every request from that address is a 429 until the window passes; a right key costs nothing,
since a standing connection sends the key on every call.

**Rights.** A tool acts as the key's owner, exactly: the same functions as `/api/v1`
(`cairn.web.api.read`, `.write`, `.attachments`; `cairn.web.api.fields` for custom fields;
`cairn.web.api.search`, imported as `finding`, for the search), so
visibility (`cairn.db.visibility`) and B19's `can_edit` decide, and every change is in the
activity log with `via_api`. A refusal is a tool error carrying the API's sentence: "not
found" for anything missing or invisible, the rule's words for a change the owner may not
make, the reason for a change that can't be stored.
"""

from __future__ import annotations

import contextvars
import functools
import inspect
import logging
import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Annotated, Any, Literal, NotRequired, TypedDict

import anyio
import msgspec
from fastmcp import FastMCP
from fastmcp.exceptions import ToolError
from fastmcp.server.dependencies import get_http_request
from fastmcp.server.middleware import Middleware, MiddlewareContext
from litestar import Request, asgi
from litestar.exceptions import NotFoundException, PermissionDeniedException
from litestar.handlers import ASGIRouteHandler
from litestar.types import Receive, Scope, Send
from pydantic import Field, SkipValidation
from starlette.applications import Starlette

from cairn import __version__, ids
from cairn.auth import limits
from cairn.config import Settings
from cairn.db import Database, api_keys, users
from cairn.db.activity import Actor
from cairn.db.attachments import Target
from cairn.db.fields import TYPES
from cairn.db.search import KINDS
from cairn.db.tasks import Invalid
from cairn.db.users import User
from cairn.web.api import attachments, read, schemas, token, write
from cairn.web.api import fields as custom
from cairn.web.api import search as finding
from cairn.web.filters import COLOURS
from cairn.web.http import client_ip
from cairn.web.routes.attachments import Refused
from cairn.web.routes.projects import project_or_404, section_or_404

# The MCP SDK logs "Terminating session" at INFO for every stateless request; keep the
# server log for things that happened, not for each request.
logging.getLogger("mcp.server.streamable_http").setLevel(logging.WARNING)

PATH = "/mcp"
EXCLUDE = "^/mcp/?$"  # from CSRF and the session auth: a bearer key, checked here
CALLER = "cairn.mcp.caller"  # where the scope carries who is calling, for the tools
NO_KEY = "Send your API key: Authorization: Bearer ck_<id>.<secret>."
NOT_FOUND = "not found"

INSTRUCTIONS = """\
Cairn is a small team's project tracker. You act as the person whose API key you hold,
with exactly their rights: nothing you do here could not be done by them in the browser.

The model:
- Projects hold tasks, grouped into ordered sections. Every person has a private Inbox project.
- A task can live in several projects at once (its "homes"), in a section of each.
- A task has at most one assignee (a person) and at most one owning team.
- My Tasks is every open task assigned to you or owned by a team you are in.
- Tasks have subtasks, comments, people involved or interested, custom fields, and
  attachments (stored files, or links to things kept elsewhere, which Cairn never fetches).
  upload_file sends a file of up to about 3 MB in the call itself; a bigger one goes as
  multipart to the /api/v1 upload its description names.
  create_task(parent_id=…) makes a subtask: it lives in its parent's projects and sections,
  and whoever may change the parent may add one.
- A task can wait on other tasks: get_task's blocked_by (what must finish first) and
  blocking (what waits on it). add_dependency and remove_dependency change what a task
  waits on; a change that would make a task wait on itself, at any distance, is refused.
- A task can be a milestone, the end of a stretch of work: its work is what it is blocked
  by, and its progress is get_task's blocked_by, how many of those are completed.

Seeing: you see every public project and your own private ones, and a task when you can see
one of its projects. Anything else answers "not found", exactly like something that doesn't
exist.

Changing (a refused change says who may make it, and changes nothing):
- A project's structure (sections, creating tasks in it, the order of its tasks): its
  editors, and admins. update_task puts a task in its place: after_id or before_id names the
  task beside which it goes (in that task's section), null puts it first or last.
  create_section adds a section at the end, or right after another (after_id; null: first);
  update_section renames or moves one; delete_section deletes one, and its tasks move to the
  project's tasks in no section.
- A project's columns (creating a field there, adding one): its editors, and admins.
- A task's content (title, notes, dates, custom-field values, completing it, what it waits
  on, whether it is a milestone): its assignee, its owning team's members, the editors of
  its projects, and admins.
- A task's assignee and team: the editors of its projects, and admins.
- Comments: anyone who can see the task.

Custom fields: a project shows fields from a shared library as columns. list_fields finds
them; create_field makes one on a project, add_field_to_project shows a library field on
another. A task's values are set with update_task(fields=…), by a field's id or its name as
get_task's field_ids shows it ("Name #<id>" when the name doesn't pick it out alone; list_tasks
and my_tasks show the same keys); a select's option by id or label; a team by id or name.
Making or adding a column is for the project's editors, and admins; a task's values are its
content.

Finding things: search looks across the tasks, projects, people, teams and comments you can
see by the words they start with. Use it first, rather than reading list after list, then
get_task for a task in full.

Every id is an integer from these tools. Dates are YYYY-MM-DD. Every change you make is
recorded in the task's history as made through the API.
"""

server = FastMCP(
    name="Cairn",
    instructions=INSTRUCTIONS,
    version=__version__,
    mask_error_details=True,  # only the sentences below reach the client, never a traceback
)


@dataclass(frozen=True)
class Caller:
    """Who a request is from (the key's owner), the database to answer from, and the
    server's settings (an upload's cap and the file store)."""

    db: Database
    user: User
    config: Settings

    @property
    def who(self) -> Actor:
        return Actor(self.user.id, via_api=True)


def caller() -> Caller:
    found = get_http_request().scope.get(CALLER)
    if not isinstance(found, Caller):  # never: the endpoint lets no request in without one
        raise ToolError(NO_KEY)
    return found


def _invalid(error: msgspec.ValidationError) -> str:
    """msgspec's reason in the API's words: "due_date: Dates are YYYY-MM-DD.", and inside a
    list as the API says it too: "options[1].label: Expected `str`, got `int`"."""
    message = str(error)
    where = re.search(r" - at `\$\.([^`]+)`$", message)
    if where:
        message = message[: where.start()]
    if "RFC3339 encoded date" in message:
        message = "Dates are YYYY-MM-DD."
    return f"{where[1]}: {message}" if where else message


# Arguments as sent ------------------------------------------------------------------------
#
# A tool registered `as_sent` takes its arguments exactly as the client sent them, so it can
# hand them to the same msgspec conversion its route's body goes through and answer in the
# route's words: nothing of pydantic's coerces them (`true` is no id), an argument sent as null
# is null rather than left out, and an unknown one reaches the conversion, which refuses it.
# Its parameters still describe it in the tool list; each is `Raw` (`SkipValidation`), and one
# not sent arrives as `MISSING`. The arguments themselves, in the order sent, are `sent()`.
# `as_sent=("fields",)` takes just those parameters so; the rest are checked as any tool's.


class _Missing:
    def __repr__(self) -> str:
        return "MISSING"


MISSING: Any = _Missing()
_SENT: contextvars.ContextVar[dict[str, Any]] = contextvars.ContextVar("cairn.mcp.sent")
_AS_SENT: dict[str, tuple[tuple[str, ...], bool]] = {}  # tool: (its raw parameters, all?)


def sent(*, path: tuple[str, ...] = ()) -> dict[str, Any]:
    """The arguments as the client sent them, less those its route takes in the path."""
    return {key: value for key, value in _SENT.get().items() if key not in path}


def given(value: Any) -> bool:
    return value is not MISSING


def path_id(value: Any, name: str) -> int:
    """An id the route takes in its path: a number, or its digits, as a URL would carry it.
    Anything else is no route, so "not found", as the API answers it."""
    if value is MISSING:
        raise ToolError(f"Object missing required field `{name}`")
    if isinstance(value, str):
        value = ids.read(value)
    if type(value) is int:
        return value
    raise NotFoundException()


class AsSent(Middleware):
    """Keeps an `as_sent` tool's arguments as they came (`sent()`), and gives its function each
    parameter's value as sent, or `MISSING`, so FastMCP checks nothing of them."""

    async def on_call_tool(self, context: MiddlewareContext, call_next: Any) -> Any:
        found = _AS_SENT.get(context.message.name)
        if found is None:
            return await call_next(context)
        raw, every = found
        arguments = dict(context.message.arguments or {})
        _SENT.set(arguments)
        passed = {k: v for k, v in arguments.items() if not every or k in raw}
        context.message.arguments = {**passed, **{p: MISSING for p in raw if p not in arguments}}
        return await call_next(context)


server.add_middleware(AsSent())


def tool(
    fn: Callable[..., Any] | None = None,
    *,
    read_only: bool = False,
    destructive: bool = False,
    idempotent: bool = False,
    as_sent: bool | tuple[str, ...] = False,
) -> Any:
    """Register a tool, its refusals turned into tool errors carrying the API's sentences
    (`as_sent`: its arguments as the client sent them, above)."""

    def register(fn: Callable[..., Any]) -> Any:
        @functools.wraps(fn)
        def run(*args: Any, **kwargs: Any) -> Any:
            try:
                return fn(*args, **kwargs)
            except (NotFoundException, OverflowError):
                # An integer too large to store names nothing: `not found`, before the tool's
                # own checks (see `web.too_large`).
                raise ToolError(NOT_FOUND) from None
            except PermissionDeniedException as refused:
                raise ToolError(refused.detail) from None
            except Refused as refused:  # an upload's: past the cap, or crossed a clean-up
                raise ToolError(refused.message) from None
            except Invalid as error:
                raise ToolError(str(error)) from None
            except msgspec.ValidationError as error:
                raise ToolError(_invalid(error)) from None

        # MCP's hints: read-only tools change nothing; a destructive one can overwrite or
        # clear what's there (so a client may ask first); the rest only add. An idempotent
        # one can be repeated with the same arguments and changes nothing the second time.
        annotations = {"readOnlyHint": True} if read_only else {"destructiveHint": destructive}
        if idempotent:
            annotations["idempotentHint"] = True
        if as_sent:
            every = as_sent is True
            raw = tuple(inspect.signature(fn).parameters) if every else as_sent
            _AS_SENT[fn.__name__] = (raw, every)
        return server.tool(run, annotations=annotations)

    return register(fn) if fn is not None else register


def plain(value: Any) -> Any:
    """A Struct (or a list of them) as plain JSON values."""
    return msgspec.to_builtins(value)


# Arguments, described for the model -------------------------------------------------------

TaskId = Annotated[int, Field(description="The task's id.")]
ProjectId = Annotated[int, Field(description="The project's id (from list_projects).")]
Completed = Annotated[bool, Field(description="Include completed tasks too.")]
Milestone = Annotated[
    bool | None, Field(description="Whether it is a milestone, the end of a stretch of work.")
]
Day = Annotated[str | None, Field(description="A date, YYYY-MM-DD.")]
Clearable = Literal["section_id", "assignee_id", "team_id", "due_date", "start_date"]
# A type or a colour is a string whose schema lists the choices; Cairn checks it, as the API
# does, so a wrong one gets the API's sentence and a new type joins by being added to TYPES.
Kind = Annotated[
    str,
    Field(
        description="The field's type: text, number, date, datetime (wall clock),"
        " single_select, multi_select, person or team.",
        json_schema_extra={"enum": list(TYPES)},
    ),
]
Colour = Annotated[
    str | None,
    Field(
        description="One of the twelve colours; null, or left out, takes the next one round"
        " the wheel.",
        json_schema_extra={"enum": [*COLOURS, None]},
    ),
]


class Option(TypedDict):
    """An option and its colour."""

    label: str
    colour: NotRequired[Colour]


# An argument described by its type but taken as sent (see `as_sent`).
Raw = SkipValidation()


def convert(arguments: dict[str, Any], body: type[Any]) -> Any:
    """Arguments as a route's body, converted as Litestar converts it (not strictly: digits
    are a number, `true` is not), so a wrong one is refused in the route's words."""
    return msgspec.convert(arguments, body, strict=False)


# Reads -----------------------------------------------------------------------------------


@tool(read_only=True)
def my_tasks(include_completed: Completed = False) -> list[dict[str, Any]]:
    """My Tasks: the tasks assigned to you or owned by a team you're in, that you can see;
    open ones first, soonest due first (undated last).

    Each task has id, title, notes (Markdown), parent_id, assignee and team ({id, name} or
    null), start_date and due_date (YYYY-MM-DD or null), completed, milestone, homes (the
    projects it is in that you can see, with its section in each) and its custom fields
    ({name: value})."""
    c = caller()
    return plain(read.tasks_of_mine(c.db.read, c.user, completed=include_completed))


@tool(read_only=True)
def list_projects() -> list[dict[str, Any]]:
    """The projects you can see: public ones, then your private ones (your Inbox among them).
    Each has id, name, visibility ("public" or "private"), owner_id, is_inbox, archived, and
    its sections in order as [{id, name}]."""
    c = caller()
    return plain(read.projects_for(c.db.read, c.user))


@tool(read_only=True)
def list_tasks(
    project_id: ProjectId,
    include_completed: Completed = False,
    sort: Annotated[
        str | None,
        Field(
            description='The order: "manual" (the order people dragged the tasks into), or a'
            ' key with an optional direction, "<key>", "<key>:asc" or "<key>:desc". Keys: due,'
            ' title, assignee, team, start, created, completed, and "field:<id>" for one of the'
            " project's custom-field columns (its id from a task's field_ids). Leave it out"
            " for your own view of the list: your sort, else the project's, else manual."
        ),
    ] = None,
    group: Annotated[
        str | None,
        Field(
            description='The lanes inside each section: "none", "team" (the owning team),'
            ' "assignee", or "field:<id>" for one of the project\'s single-select, person or'
            " team columns. Leave it out for your own view of the list: your grouping, else the"
            ' project\'s, else none; "none" asks for no grouping.'
        ),
    ] = None,
) -> list[dict[str, Any]]:
    """A project's top-level tasks in the order its list shows them: those in no section, then
    each section's in turn, each section's tasks in your view's order or by the sort given
    (tasks with no value for it last, ties in the manual order). Each task carries section_id
    and section (its place in this project) and the project's custom fields, besides what
    my_tasks gives. When grouped, each section's tasks run lane by lane and each task carries
    group, {key, id, name} or null for "No value"."""
    c = caller()
    return plain(
        read.tasks_of_project(
            c.db.read, c.user, project_id, completed=include_completed, sort=sort, group=group
        )
    )


@tool(read_only=True)
def get_task(task_id: TaskId) -> dict[str, Any]:
    """One task in full: what my_tasks gives for a task, plus its subtasks
    ([{id, title, assignee, due_date, completed}]), people ([{id, display_name, role}], role
    "involved" or "interested"), comments ([{id, author, body, created_at, edited_at}], oldest
    first), blocked_by (the tasks it waits on) and blocking (the tasks waiting on it), each
    [{id, title, completed}] of the tasks you can see, and attachments (as list_attachments
    gives them)."""
    return _detail(caller(), task_id)


@tool(read_only=True)
def list_teams() -> list[dict[str, Any]]:
    """Every team: id, name, slug, colour, description, and member_ids (people's ids)."""
    return plain(read.teams_all(caller().db.read))


@tool(read_only=True)
def list_people() -> list[dict[str, Any]]:
    """Every active person: id, username, display_name (and email, to an admin only). The
    entry for you, the key's owner, carries "you": true."""
    c = caller()
    people = plain(read.people_for(c.db.read, c.user))
    for person in people:
        if person["id"] == c.user.id:
            person["you"] = True
    return people


@tool(read_only=True)
def list_attachments(
    task_id: Annotated[int | None, Field(description="A task's id; or give project_id.")] = None,
    project_id: Annotated[int | None, Field(description="A project's id; or task_id.")] = None,
) -> list[dict[str, Any]]:
    """The attachments of one task or one project (give exactly one id), oldest first: id,
    kind ("file" or "link"), name, type (pdf, table, markdown, text, image, slides, archive,
    generic, or web), added_by, added_at; a link adds url and provider, a file adds bytes,
    mime and download (a path under /api/v1 for its bytes)."""
    c = caller()
    return plain(attachments.list_of(c.db.read, c.user, _target(task_id, project_id)))


@tool(read_only=True, as_sent=True)
def list_fields(
    project_id: Annotated[
        int | None,
        Raw,
        Field(description="A project's id, for its fields in column order; else your library."),
    ] = None,
) -> list[dict[str, Any]]:
    """Custom fields. Without project_id, your library: the fields you may add to a project
    (ones you made, and ones a project you can see shows), by name. With project_id, that
    project's fields in column order. Each field has id, name, type (text, number, date,
    datetime, single_select, multi_select, person or team), precision and unit (a number's decimal
    places and unit, else null), and options: a select's live options in order, each
    {id, label, colour}, else []. In update_task's fields, give an option by these labels or
    ids, and a field by its id or its name as get_task's field_ids shows it."""
    c = caller()  # GET /fields, or GET /projects/{id}/fields, which ignore anything else sent
    if project_id is MISSING or project_id is None:
        return plain(custom.library_for(c.db.read, c.user))
    return plain(custom.columns_for(c.db.read, c.user, path_id(project_id, "project_id")))


@tool(read_only=True, as_sent=("kind", "limit", "cursor"))
def search(
    query: Annotated[
        str,
        Field(description="Words to find, each matched against the start of a word: bud rev."),
    ],
    kind: Annotated[
        str | None,
        Raw,
        Field(
            description="One kind only, a page at a time: task, project, person, team or comment.",
            json_schema_extra={"enum": list(KINDS)},
        ),
    ] = None,
    limit: Annotated[
        int | None,
        Raw,
        Field(description="Results of each kind, or the page's size with kind: 1 to 50 (5)."),
    ] = None,
    cursor: Annotated[
        str | None,
        Raw,
        Field(description="A page's next, for the page after it; the same query and kind."),
    ] = None,
) -> dict[str, Any]:
    """Find the tasks, projects, people, teams and comments you can see, by their words: a
    task by its title or notes, a project by its name, a person by their display name or
    username (an admin also by email), a team by its name or description, a comment by its
    words. Every word must start a word of the result; case and Latin accents are ignored;
    every character is plain text (no operators). Only what you can see is found, never
    anything in the trash, a deleted comment or a disabled person; completed tasks and archived
    projects are found, and marked.

    Without kind: {"tasks", "projects", "people", "teams", "comments"}, each {"results": [...],
    "more": bool}, up to limit results each (5 unless given); more is true when there are more,
    which you get by calling again with that kind. With kind, one of
    task, project, person, team or comment: {"results": [...], "next": ...}; pass next back as
    cursor, with the same query and kind, for the next page; it is null on the last. Within a
    kind: matches in a title or name first, open tasks before completed and live projects
    before archived, then newest first.

    Every result has kind, id, title, excerpt (plain text around the match) and url (the page's
    path). A task adds homes (the projects you can see
    it in), completed and parent ({id, title} or null); a project archived and visibility; a
    person username (and email, to an admin); a comment task ({id, title}) and author
    ({id, name}). get_task reads a task in full."""
    c = caller()  # GET /search: the query as q, the rest as its query string takes them
    given = {k: v for k, v in sent().items() if k in ("kind", "limit", "cursor")}
    args = convert(given, schemas.SearchArgs)
    found = finding.search_for(
        c.db.read, c.user, query, kind=args.kind, limit=args.limit, cursor=args.cursor
    )
    return plain(found)


def _target(task_id: int | None, project_id: int | None) -> Target:
    if (task_id is None) == (project_id is None):
        raise ToolError("Give exactly one of task_id or project_id.")
    return Target("task", task_id) if task_id is not None else Target("project", project_id)


# Writes ----------------------------------------------------------------------------------


def _given(**values: Any) -> dict[str, Any]:
    return {name: value for name, value in values.items() if value is not None}


@tool
def create_task(
    title: Annotated[str, Field(description="The task's title.")],
    project_id: Annotated[
        int | None, Field(description="The project's id (from list_projects); or parent_id.")
    ] = None,
    parent_id: Annotated[
        int | None,
        Field(description="Make it a subtask of this task, living where that task does."),
    ] = None,
    notes: Annotated[str | None, Field(description="Notes, in Markdown.")] = None,
    section_id: Annotated[
        int | None, Field(description="A section of the project (not for a subtask).")
    ] = None,
    assignee_id: Annotated[int | None, Field(description="A person's id.")] = None,
    team_id: Annotated[int | None, Field(description="The owning team's id.")] = None,
    due_date: Day = None,
    start_date: Day = None,
    milestone: Milestone = None,
) -> dict[str, Any]:
    """Add a task to a project (its editors only), at the end of a section or of the tasks in
    none. Or, with parent_id instead of project_id, add a subtask under that task: whoever may
    change the parent may, and it lives in the parent's projects and sections, so it takes no
    project_id or section_id. An assignee or team on a new subtask needs one of its projects'
    editors. Returns the new task as get_task does."""
    c = caller()
    given = _given(
        title=title,
        notes=notes,
        section_id=section_id,
        assignee_id=assignee_id,
        team_id=team_id,
        due_date=due_date,
        start_date=start_date,
        milestone=milestone,
    )
    if parent_id is not None:  # POST /tasks/{id}/subtasks: the parent in the path
        new = msgspec.convert({**given, **_given(project_id=project_id)}, schemas.NewSubtask)
        parent = read.live_task_or_404(c.db.read, c.user, parent_id)
        return _detail(c, write.add_subtask(c.db, c.user, c.who, parent, new))
    if project_id is None:
        raise ToolError("Give project_id, or parent_id for a subtask.")
    new = msgspec.convert(given, schemas.NewTask)
    project = project_or_404(c.db.read, c.user, project_id)
    task_id = write.add_task(c.db, c.user, c.who, project, new)
    return _detail(c, task_id)


# null fields is null, as PATCH takes it; a null after_id or before_id is an edge, never left out
@tool(destructive=True, as_sent=("fields", "after_id", "before_id"))
def update_task(
    task_id: TaskId,
    title: Annotated[str | None, Field(description="A new title.")] = None,
    notes: Annotated[str | None, Field(description="New notes, in Markdown (replaces).")] = None,
    section_id: Annotated[
        int | None,
        Field(
            description="Move it to this section of one of its projects: to the end, or to the"
            " place after_id or before_id names."
        ),
    ] = None,
    project_id: Annotated[
        int | None,
        Field(
            description='With clear=["section_id"], the project whose section to leave; with'
            " after_id or before_id, the project whose order to change, when the task (or the"
            " task named) is in several."
        ),
    ] = None,
    assignee_id: Annotated[int | None, Field(description="A person's id.")] = None,
    team_id: Annotated[int | None, Field(description="The owning team's id.")] = None,
    due_date: Day = None,
    start_date: Day = None,
    completed: Annotated[bool | None, Field(description="Complete it, or reopen it.")] = None,
    milestone: Milestone = None,
    clear: Annotated[
        list[Clearable] | None,
        Field(description='Fields to empty (set to none), e.g. ["due_date", "assignee_id"].'),
    ] = None,
    *,
    after_id: Annotated[
        int | None,
        Raw,
        Field(
            default_factory=lambda: MISSING,
            description="Put it right after this task, in that task's section (which may move"
            " it there); null puts it first in its section, or in section_id's.",
        ),
    ],
    before_id: Annotated[
        int | None,
        Raw,
        Field(
            default_factory=lambda: MISSING,
            description="Put it right before this task, in that task's section; null puts it"
            " last in its section, or in section_id's. Give after_id or before_id, not both.",
        ),
    ],
    fields: Annotated[
        dict[str, Any],
        Raw,
        Field(
            default_factory=lambda: MISSING,  # optional, but never null: PATCH refuses that
            description=(
                "Custom-field values to set, {key: value}. A key is a field's id or its name,"
                " exactly as get_task's field_ids shows it (list_tasks and my_tasks show the"
                ' same keys; "Name #<id>" where the name doesn\'t pick the field out alone);'
                " digits that are one of its fields' ids are that field, and a bare name two"
                " of the task's fields share is refused unless field_ids shows it. A"
                " value is text, a number, a date (YYYY-MM-DD), a select's option by id or"
                " label (for a multi select, a list of them, which replaces the set), a"
                " person's id, a team's id or its name (one team has; digits that are a"
                ' team\'s id are that team), or null to clear it ("" clears text, a number, a'
                " date, a date and time or a person; only null clears a team); a blank label"
                " or name, or any other shape, is refused."
            ),
        ),
    ],
) -> dict[str, Any]:
    """Change a task: only the arguments you give change; to empty a field, name it in clear.
    Its custom-field values are set through fields, by the names get_task's field_ids shows,
    the labels a select's options have and the names teams have, or by ids. Its content
    (title, notes, dates, custom-field values, completing, being a milestone) is for its
    assignee, its team's members and its projects' editors; its assignee and team for its
    projects' editors only. Its place in a section's order (section_id, after_id, before_id)
    is for the project's editors: after_id or before_id names a task beside which to put it,
    or null for first or last; a place it already has changes nothing.
    If any part is refused, nothing changes, and the refusal names the field it refused.
    Returns the task as get_task does."""
    c = caller()
    changes = _given(
        title=title,
        notes=notes,
        section_id=section_id,
        project_id=project_id,
        assignee_id=assignee_id,
        team_id=team_id,
        due_date=due_date,
        start_date=start_date,
        completed=completed,
        milestone=milestone,
    )
    if given(fields):
        changes["fields"] = fields
    for name, value in (("after_id", after_id), ("before_id", before_id)):
        if given(value):
            changes[name] = value
    for name in clear or ():
        if name in changes:
            raise ToolError(f"{name}: give a value or clear it, not both.")
        changes[name] = None
    body = convert(changes, schemas.TaskChanges)  # as PATCH's body: digits are an id
    task = read.live_task_or_404(c.db.read, c.user, task_id)
    write.change_task(c.db, c.user, c.who, task, body)
    return _detail(c, task_id)


@tool
def complete_task(
    task_id: TaskId,
    completed: Annotated[bool, Field(description="False reopens it.")] = True,
) -> dict[str, Any]:
    """Mark a task done (or, with completed=false, open again): its assignee, its team's
    members and its projects' editors may. Returns the task as get_task does."""
    c = caller()
    task = read.live_task_or_404(c.db.read, c.user, task_id)
    write.change_task(c.db, c.user, c.who, task, schemas.TaskChanges(completed=completed))
    return _detail(c, task_id)


@tool
def add_comment(
    task_id: TaskId, body: Annotated[str, Field(description="The comment, in Markdown.")]
) -> dict[str, Any]:
    """Comment on a task (anyone who can see it may). Returns the comment: id, author
    ({id, name}), body, created_at."""
    c = caller()
    comment_id = write.comment_on(c.db, c.user, c.who, task_id, body)
    return plain(write.comment_shape(c.db.read, comment_id))


@tool
def add_link(
    url: Annotated[str, Field(description="An http:// or https:// URL. Cairn never fetches it.")],
    task_id: Annotated[int | None, Field(description="A task's id; or give project_id.")] = None,
    project_id: Annotated[int | None, Field(description="A project's id; or task_id.")] = None,
    title: Annotated[str | None, Field(description="A name to show; else the URL's.")] = None,
) -> dict[str, Any]:
    """Attach a link (a Google Drive folder, a Sheet, any page) to one task or one project
    (give exactly one id). A task's links are for whoever may change the task; a project's for
    its editors. Returns the attachment as list_attachments gives it."""
    c = caller()
    target = _target(task_id, project_id)
    link = schemas.NewLink(url=url, name=title)
    return plain(attachments.link_on(c.db, c.user, c.who, target, link))


@tool
def upload_file(
    name: Annotated[
        str,
        Field(
            description="The file's name, with its extension (report.pdf, notes.md); a path "
            "keeps only its last part. Its type comes from its bytes first, then from this."
        ),
    ],
    task_id: Annotated[int | None, Field(description="A task's id; or give project_id.")] = None,
    project_id: Annotated[int | None, Field(description="A project's id; or task_id.")] = None,
    content_base64: Annotated[
        str | None, Field(description="The file's bytes in base64; or give text.")
    ] = None,
    text: Annotated[
        str | None,
        Field(description="The file's content as text, kept as UTF-8; or give content_base64."),
    ] = None,
) -> dict[str, Any]:
    """Upload a file to one task or one project (give exactly one id), its content as text or
    as base64 (give exactly one). A task's files are for whoever may change the task; a
    project's for its editors. A file sent here stops at about 3 MB, since the call carries it
    encoded and a call stops at 4 MB; send a bigger one as multipart to
    POST /api/v1/tasks/{id}/attachments or /api/v1/projects/{id}/attachments, up to the
    server's limit. Returns the attachment as list_attachments gives it."""
    c = caller()
    target = _target(task_id, project_id)
    if (content_base64 is None) == (text is None):
        raise ToolError("Give exactly one of content_base64 or text.")
    made = attachments.file_on(
        c.db, c.config, c.user, c.who, target, name, content_base64=content_base64, text=text
    )
    return plain(made)


@tool(as_sent=True)
def create_field(
    project_id: Annotated[ProjectId, Raw],
    name: Annotated[
        str, Raw, Field(description="Its name, as its column shows it (60 characters at most).")
    ],
    type: Annotated[Kind, Raw],
    options: Annotated[
        list[str | Option],
        Raw,
        Field(
            default_factory=lambda: MISSING,  # optional, but never null: POST /fields refuses it
            description="A select's options in order, each a label or {label, colour}"
            " (up to 100; no blank or repeated labels). Only for a select.",
        ),
    ],
    precision: Annotated[
        int | None, Raw, Field(description="A number's decimal places, 0 to 6 (default 0).")
    ] = None,
    unit: Annotated[
        str | None, Raw, Field(description='A number\'s unit, 8 characters at most ("h", "$").')
    ] = None,
) -> dict[str, Any]:
    """Make a custom field on a project (its editors only): it joins the shared library and
    shows as the project's last column. Its name must be new to your library, ignoring case:
    if list_fields() already has a field of that name, the refusal names its id, so add that
    one with add_field_to_project instead. Returns the new field as list_fields gives it, with
    its options' ids, labels and colours."""
    c = caller()
    new = convert(sent(), schemas.NewField)  # POST /fields's body, as sent
    field_id = custom.create_field(c.db, c.user, c.who, new)
    return plain(custom.one(c.db.read, field_id))


@tool(idempotent=True, as_sent=True)
def add_field_to_project(
    project_id: Annotated[ProjectId, Raw],
    field_id: Annotated[int, Raw, Field(description="A field's id, from list_fields().")],
) -> list[dict[str, Any]]:
    """Show a field from your library as a project's last column (the project's editors
    only). A field the project already shows changes nothing. Returns the project's fields in
    column order, as list_fields(project_id) gives them."""
    c = caller()  # POST /projects/{id}/fields: the project in the path, the rest its body
    project = path_id(project_id, "project_id")
    new = convert(sent(path=("project_id",)), schemas.NewColumn)
    custom.add_field_to_project(c.db, c.user, c.who, project, new.field_id)
    return plain(custom.columns_for(c.db.read, c.user, project))


SectionId = Annotated[int, Raw, Field(description="The section's id (from list_projects).")]
After = Annotated[
    int | None,
    Raw,
    Field(
        description="Put it right after this section of the same project; null puts it first.",
    ),
]


@tool(as_sent=True)
def create_section(
    project_id: Annotated[ProjectId, Raw],
    name: Annotated[str, Raw, Field(description="Its name (120 characters at most).")],
    after_id: Annotated[After, Field(default_factory=lambda: MISSING)],
) -> dict[str, Any]:
    """Add a section to a project (its editors only): at the end, or right after the section
    after_id names (null: first). Returns the section: id, name."""
    c = caller()  # POST /projects/{id}/sections: the project in the path, the rest its body
    project = project_or_404(c.db.read, c.user, path_id(project_id, "project_id"))
    new = convert(sent(path=("project_id",)), schemas.NewSection)
    section_id = write.add_section(c.db, c.user, c.who, project, new.name, new.after_id)
    return plain(write.section_shape(c.db.read, section_id))


@tool(destructive=True, idempotent=True, as_sent=True)
def update_section(
    section_id: SectionId,
    name: Annotated[str, Raw, Field(default_factory=lambda: MISSING, description="A new name.")],
    after_id: Annotated[After, Field(default_factory=lambda: MISSING)],
) -> dict[str, Any]:
    """Rename a section, move it, or both (its project's editors only): after_id puts it
    right after that section of the same project, null puts it first; left out, it stays where
    it is. Returns the section: id, name."""
    c = caller()  # PATCH /sections/{id}: the section in the path, the rest its body
    section = section_or_404(c.db.read, c.user, path_id(section_id, "section_id"))
    changes = convert(sent(path=("section_id",)), schemas.SectionChanges)
    write.change_section(c.db, c.user, c.who, section, changes)
    return plain(write.section_shape(c.db.read, section["id"]))


@tool(destructive=True, as_sent=True)
def delete_section(section_id: SectionId) -> dict[str, Any]:
    """Delete a section (its project's editors only). Its tasks stay in the project: they
    move, in their order, to the end of the tasks in no section. Returns the project as
    list_projects gives one, with the sections left."""
    c = caller()  # DELETE /sections/{id}
    section = section_or_404(c.db.read, c.user, path_id(section_id, "section_id"))
    write.delete_section(c.db, c.user, c.who, section)
    return plain(read.one_project_shape(c.db.read, section["project_id"]))


@tool(idempotent=True, as_sent=True)
def add_dependency(
    task_id: Annotated[TaskId, Raw],
    blocked_by: Annotated[int, Raw, Field(description="The id of the task it waits on.")],
) -> dict[str, Any]:
    """Say a task waits on another (blocked_by), which must finish first: whoever may change
    the task may, and the other need only be one you can see. One it already waits on changes
    nothing; one that would make a task wait on itself, at any distance, is refused. Returns
    the task as get_task does."""
    c = caller()  # POST /tasks/{id}/blocked-by: the task in the path, the rest its body
    task = path_id(task_id, "task_id")
    new = convert(sent(path=("task_id",)), schemas.NewDependency)
    write.add_dependency(c.db, c.user, c.who, task, new.blocked_by)
    return _detail(c, task)


@tool(destructive=True, idempotent=True, as_sent=True)
def remove_dependency(
    task_id: Annotated[TaskId, Raw],
    blocked_by: Annotated[int, Raw, Field(description="The id of the task it waits on.")],
) -> dict[str, Any]:
    """A task no longer waits on another (blocked_by): whoever may change the task may. One it
    doesn't wait on changes nothing. Returns the task as get_task does."""
    c = caller()  # DELETE /tasks/{id}/blocked-by/{blocked_by}: both in the path
    task = path_id(task_id, "task_id")
    write.remove_dependency(c.db, c.user, c.who, task, path_id(blocked_by, "blocked_by"))
    return _detail(c, task)


def _detail(c: Caller, task_id: int) -> dict[str, Any]:
    detail = plain(read.task_for(c.db.read, c.user, task_id))
    detail["attachments"] = plain(attachments.list_of(c.db.read, c.user, Target("task", task_id)))
    return detail


# The endpoint ----------------------------------------------------------------------------


def app() -> Starlette:
    """FastMCP's streamable-HTTP app for one Cairn app; its `lifespan` runs in Cairn's."""
    return server.http_app(
        path=PATH,
        stateless_http=True,
        json_response=True,
        # A browser can't send the bearer key without CORS, which /mcp doesn't answer, so
        # FastMCP's DNS-rebinding guard has nothing to add (and would refuse a proxied Host).
        host_origin_protection=False,
    )


def authenticate(request: Request) -> Caller | tuple[int, str]:
    """The key in the request's Authorization header, checked as the token exchange checks
    it: the caller, or the status and sentence to refuse with. Runs in a worker thread."""
    db: Database = request.app.state.db
    scheme, _, credential = request.headers.get("authorization", "").partition(" ")
    if scheme.lower() != "bearer" or not credential.strip():
        return 401, NO_KEY
    key_id, _, secret = credential.strip().partition(".")
    address = client_ip(request)
    if not limits.MCP.allow(address):  # reserve a slot first, so a burst can't slip past
        return 429, token.SLOW_DOWN
    key = api_keys.verify(db.read, key_id, secret) if secret else None
    if key is None:
        return 401, token.NO_MATCH  # the reserved slot stays spent: a miss counts
    limits.MCP.forgive(address)  # the right key: hand the slot back
    with db.write() as conn:
        api_keys.touch(conn, key["key_id"])
    user = users.get(db.read, key["user_id"])
    if user is None or user.disabled:  # verify() already refuses these; belt and braces
        return 401, token.NO_MATCH
    return Caller(db, user, request.app.state.config)


def endpoint(mcp_app: Starlette) -> ASGIRouteHandler:
    """The route at `/mcp`: refuse a request without a good key, else hand it to FastMCP with
    its caller in the scope. Excluded from the session auth and from CSRF (`cairn.web`)."""

    @asgi(PATH, copy_scope=True)
    async def mcp(scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            return
        found = await anyio.to_thread.run_sync(authenticate, Request(scope))
        if not isinstance(found, Caller):
            status, message = found
            await _refuse(send, status, message)
            return
        scope[CALLER] = found  # type: ignore[literal-required]
        scope["path"] = PATH  # "/mcp/" as well; FastMCP's route is the bare path
        await mcp_app(scope, receive, send)  # type: ignore[arg-type]

    return mcp


async def _refuse(send: Send, status: int, message: str) -> None:
    headers = [(b"content-type", b"application/json")]
    if status == 401:
        headers.append((b"www-authenticate", b'Bearer realm="cairn"'))
    await send({"type": "http.response.start", "status": status, "headers": headers})
    await send({"type": "http.response.body", "body": msgspec.json.encode({"error": message})})
