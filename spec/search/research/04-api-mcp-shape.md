# Research 04 — `GET /api/v1/search` and the MCP `search` tool

Scope: where the route and tool live, the JSON, paging and its token, the 400s, docs and tests
(R10, R11, Q7). The index, the writes and the SQL are other briefs'; this one assumes
`cairn.db.search` answers "the visible matches of kind K for person P, in R5's order, after
position X, at most N+1 rows" and returns plain rows.

## 1. Where it lives

- **New `src/cairn/web/api/search.py`**, shaped like `api/fields.py`: one function of the
  connection and the caller, `search_for(conn, me, q, *, kind=None, limit=None, cursor=None)`,
  then a thin `@get("/search")` over `db.read`, and `ROUTES = [search]`. Join it in
  `api/__init__.py` (`*search.ROUTES`) and name it in that module's docstring. Import the db
  module under an alias (`from cairn.db import search as index`), as `api/fields.py` imports
  `cairn.db.fields as library`. In `mcp.py`, import the API module under an alias too
  (`from cairn.web.api import search as finding`), since the tool function is `search`.
- **Query params:** `q: FromQuery[str] = ""`, `kind: FromQuery[str | None] = None`,
  `limit: FromQuery[int | None] = None`, `cursor: FromQuery[str | None] = None` (`cairn.web.http`
  re-exports `FromQuery`). Probed: Litestar's type error already goes through
  `api.refused` and names the param, `400 {"error": "limit: Expected \`int | null\`, got \`str\`"}`
  (also for `limit=true` and `limit=`). Unknown params are ignored, as on every GET route. A
  repeated `q` takes the last.
- **Range and meaning checks go in `search_for`,** raised as `cairn.db.tasks.Invalid` with the
  param first. The API maps `Invalid` to 400 (`api.invalid`); the MCP's `tool()` passes its
  words through. That gives the same sentence on both surfaces with no new plumbing. House style
  for the words: `kind: Pick one of task, project, person, team or comment.`,
  `limit: Give a number from 1 to 50.`, `cursor: …` (§ 4).
- **Validate everything first, then short-circuit a blank query** (after `split()`), so
  `?q=&kind=bogus` is still a 400. Treat an empty `kind=` or `cursor=` as absent:
  `URLSearchParams` sends empty values, and that mirrors a blank `q`.

## 2. The JSON

msgspec Structs in `api/schemas.py`, used by both surfaces: the route returns the Struct, the
tool returns `plain(...)` of it. One tagged base, `class Hit(Struct, tag_field="kind")`, with a
subclass per kind (`tag="task"` and so on). msgspec writes the tag **first**, so every result
starts `{"kind": …, "id", "title", "excerpt", "url", …}` (probed). Kind values are the `kind`
param's singular words. Group keys are plural, and `person` becomes **`people`**: `tasks`,
`projects`, `people`, `teams`, `comments`, always all five and in R5's order, empty or not.
A query that finds only invisible things then has the same shape as one that finds nothing (R3).

- Grouped: `Found{tasks: Group, projects, people, teams, comments}`, `Group{results, more: bool}`.
- One kind: `Page{results, next: str | None}`. `next` is null on the last page, never absent.
- Extras, kept consistent with today's shapes:
  - **task:** `homes: list[Home]` (the existing `{project_id, project, section_id, section}`,
    from `visibility.visible_homes_of` as `shape.task_list` uses it); `completed: bool` (the
    API's existing name; `completed_at` isn't needed for R10); `parent: {id, title} | null`.
    `parent` is a new `TaskRef{id, title}` Struct. Today's API uses `parent_id`, but a palette
    and a model both want the title. It is null when there is no parent, **and when the parent
    isn't visible or is trashed**, so the two can't be told apart (R3). Subtask rows in flight
    may change this.
  - **comment:** `task: TaskRef`; `author: Ref` (`{id, name}`, as `schemas.Comment.author` is
    today, not username or display_name). `title` = **the task's title**: that is what a person
    recognises, and the match itself is in `excerpt`.
  - **person:** `title` = display_name; `username`; `email: str | UnsetType = UNSET`, present
    only for an admin and **absent** otherwise, exactly like `schemas.Person` and `people_for`.
    Don't copy `list_people`'s `"you": true` extra: R11 means the tool adds nothing.
  - **project:** `archived: bool` and `visibility: "public" | "private"`, the API's existing
    words (`schemas.Project`). A `private` bool would also meet R10, but would be a second word
    for the same thing.
  - **team:** no extras.
- `excerpt` is always a string: `""` when the match is the title and there is nothing more to
  show. It is never null and never markup.

## 3. `url`

Use root-relative paths, like the API's one existing link (`Attachment.download`,
`/api/v1/attachments/<id>/file`). That needs no `base.url` and is what a same-origin palette
wants. Task `/t/<id>`; comment `/t/<task_id>#comment-<id>` (the anchor is
`components/comment.html`'s `id="comment-{{ comment.id }}"`, in the pane `/t/<id>` loads);
project `/p/<id>`; team `/teams/<id>`.

**A person has no page this cycle.** The options, against R10's "each result SHALL carry … its
web link":

| Option | Meets R10's letter? | Cost |
| --- | --- | --- |
| `null` | No: the result has no link | Honest. The palette cycle fills it in when R6's page lands. |
| The future page's path (`/people/<id>`) | On paper | It 404s until the palette ships, and fixes a path the palette cycle hasn't chosen. |
| `/admin/people` for admins, null for others | No | Not the person's link, and different for different viewers. |

**Recommend `url: null` for a person**, typed `str | None` on `Hit`, with `docs/api.md` saying a
person has no page yet. None of the options meets R10 as written, so **this is a question for
the human**: accept null (R10 read as "its web link, where it has one"), or reserve the person
page's path now as a dead link until `search-palette` lands. A third answer, building a minimal
person page here, conflicts with the non-goal "This cycle changes no template".

## 4. Paging and the cursor

- `limit`: one rule for both modes. It is 5 unless given, from 1 to 50, per kind when grouped
  and the page size when one kind is given. Fetch `limit + 1` to set `more`, and `next` in the
  one-kind mode. Visibility is filtered before the `+1`, so `more` never counts the invisible.
- Ask the SQL brief for a **keyset**: R5's order made total by ending in `id`, with
  `cairn.db.search` taking `after=<the last row's sort key>` and returning each row's key.
  Keyset stays stable while tasks are added. Offset is the fallback if the order includes a
  float bm25 score the SQL can't compare reliably.
- **Cursor:** unpadded urlsafe base64 of `msgspec.json` `[1, kind, qkey, *after]`. `1` is a
  format version. `qkey` is the first 16 hex characters of the sha256 of the query's folded
  words, the same folding the search uses, so `Bud  rev` and `bud rev` share a cursor. Don't
  sign it. A forged cursor only moves the start, and every page is filtered for visibility
  again, so it can reveal nothing.
- A **400 naming `cursor`**, one sentence (`cursor: This page token doesn't fit this search;
  search again without it.`), for each of: bad base64 or JSON, the wrong shape (convert to a
  Struct with `forbid_unknown_fields`), an unknown version, a kind other than the request's, a
  `qkey` other than the request's, or **a cursor without `kind`**. Grouped results never page,
  so refuse it rather than infer the kind from the cursor.
- `q` missing is the same as blank: empty results in the requested shape. R8 says blank answers
  with nothing, and a palette's empty box is exactly that. The tool's `query` stays required in
  its schema, as Q7 writes it.
- A cap on the length of `q` (e.g. the first 200 characters, or a set number of words) belongs
  to the SQL brief for R9. Cut it silently rather than refuse: R10 lists only three 400s.

## 5. The MCP tool

- `@tool(read_only=True, as_sent=("kind", "limit", "cursor"))` gives `readOnlyHint: true`.
  `query: Annotated[str, Field(description=…)]` is checked as usual. The three Raw arguments
  are converted through a small `schemas.SearchArgs` Struct (`kind: str | None`,
  `limit: int | None`, `cursor: str | None`) with `mcp.convert(…)` (lax, as Litestar converts a
  query). So `limit="7"` works, `limit=true` is refused as
  `limit: Expected \`int | null\`, got \`bool\``, and `tool()`'s `_invalid` writes it as the
  route does (probed). Then it calls `finding.search_for(c.db.read, c.user, query, …)` and
  returns `plain(...)`. The return annotation is **`dict[str, Any]`**.
- **Same JSON on both surfaces (probed, FastMCP 4.2.6):** a `dict` return becomes
  `structuredContent` as is, with no `{"result": …}` wrapper (only a list is wrapped). Nested
  `null`s survive the wire's `exclude_none`, and `.data` equals `structured_content`. Litestar
  and `msgspec.to_builtins` encode the same Struct identically: tag first, `UNSET` dropped,
  `None` as null. The order is the Struct's field order on both.
- The docstring has to work without the docs: the kinds and what each matches; word starts,
  every word, case and accents ignored, every character plain text; grouped shape and keys;
  that `more` means calling again with `kind`; `limit` 5, up to 50; `next` passed back as
  `cursor` with the same `query` and `kind`; each kind's fields; that it only finds what you
  can see. Give each argument a `Field(description=…)`, and list `kind`'s choices with
  `json_schema_extra={"enum": [...]}`, checked by Cairn as `Kind` and `Colour` are.
- Add a paragraph to `INSTRUCTIONS`: "search finds tasks, projects, people, teams and comments
  you can see by the words they start with; use it before reading lists, then get_task." Update
  `mcp.py`'s docstring (Rights names the API modules) and `docs/architecture.md`'s map:
  `api/search.py`, `db/search.py`, and the MCP paragraph's module list.
- Auth and limits: the usual bearer token or MCP key. Reads have no rate limit today, and R9's
  bound makes one unnecessary.

## 6. Tests (house style)

- New `tests/test_search.py`; this brief covers its API and MCP part. Reuse `surface`, `Api`
  and `Mcp` from `tests/test_field_tools.py`, as that module imports `tests.test_editing`'s
  fixtures (`# ruff: noqa: F811`). Add `search(**args)` to both adapters: the API builds the
  query string with `q`, and the MCP sends `query`.
- **R11 equality,** not parameterised but walking both surfaces in one test: for Ada (admin), Bo
  and Di, over a world with a private project, a task homed in it and in a public one, a
  completed task, an archived project, a subtask, a comment, an email-only match and an accented
  title, assert that `GET /search` JSON == the tool's `structured_content`. Cover grouped
  results, each kind, and a paging walk following `next` to null. The pages joined must equal
  one `limit=50` page.
- **400s,** with `surface` and `subtests`: `kind` = `bogus`, `tasks` (the plural), `PERSON`;
  `limit` = `0`, `51`, `-1`, `abc`, `true` (MCP); `cursor` = garbage, from another query, from
  another kind, sent without `kind`. Each case checks that the API answers 400 and that the
  error starts with `<param>:` on both surfaces, with the same sentence. Also: a blank,
  all-space or missing query keeps the shape and is empty in both modes.
- **Describes itself** (as `test_list_and_add_describe_themselves`): `search` is listed with
  `read_only_hint is True`; the description names the five kinds, `limit`, `cursor`, `next`,
  `more` and the group keys; each argument has a description; `"search"` is in `INSTRUCTIONS`;
  `docs/mcp.md` has `search(query, kind?, limit?, cursor?)`; `docs/api.md` has `GET /search`,
  the tie order R5 asks it to state, `cursor` and the 400s.
- `tests/test_mcp.py::TOOLS` gains `"search"` (16).
  `test_editing.py::test_every_write_route_asks_can_edit` skips GET, HEAD and OPTIONS, so a GET
  route needs no change there, and no test lists the API's routes.

## 7. Docs

- `docs/api.md`: a row in the Routes table, and a **Search** section with the params, both
  shapes as examples, each kind's fields, the order with its stated tie-break, paging, the 400s,
  the person `url`, and a `curl` example.
- `docs/mcp.md`: a row in the Tools table and a short paragraph that points to `docs/api.md` →
  Search for the shape (Conventions: "point to a rule").
