# PLAN — Refuse, don't fail on, ids that only look like digits

> **Status:** Draft for review · **Last updated:** 2026-12-03
> **Authoritative technical design.** The *how*. Vision/contract is [`GOAL.md`](GOAL.md);
> the phased executable roadmap is [`TECH.md`](TECH.md). Lean plan (`kind: fix`, `appetite:
> small`, `skip research`): no `research/`. Every design element traces to a GOAL R-ID.

## 1. Summary

One small module, `cairn/ids.py`, holds the rule: an id is ASCII digits within SQLite's
integer range. Its `read(text)` gives the id or `None`, and every site that reads an id (or the
one count, a number's places) from request text calls it, then answers `None` with the sentence
it already gives an id that names nothing. Ids the frameworks hand Cairn already as integers
(a URL path id, an `/api/v1` body id, an MCP tool argument) need no reading: the one thing that
goes wrong with them is SQLite refusing to bind one past its range, and Cairn answers that
refusal, in the two places it turns errors into answers, as the not-found it gives any id that
names nothing. Two phases: the reader and its sites, then the framework ids.

## 2. Design

### The reader: `src/cairn/ids.py` (new)

- `ID_MAX = 2**63 - 1`, SQLite's largest integer.
- `read(text: str | None) -> int | None`: the id `text` names, or `None` when it can name none.
  ASCII digits only, leading zeros allowed, length checked before `int()` (which raises past
  4300 digits), at most `ID_MAX`. No stripping: a site that strips today keeps stripping at its
  call. `None` reads as `None`, so `read(data.get("x"))` needs no guard.
- *Amended 2026-12-03, in P1's build:* `read` has three answers, not two. What `str.isdigit`
  refuses (blank, words, signs, spaces) is `None`, no id, as every site's own test had it; ASCII
  digits in range are the id; digits `isdigit` takes that no row id can be (the three odd
  kinds) are `ids.NOWHERE` (−1), an id no row has. The first red run showed why: in
  `web/routes/tasks.py` `None` means "none given" (a task with no section, "Which task?"),
  which is not the answer a missing id gets (404), so two answers would have broken R1 at nine
  sites, or needed a case at each. With `NOWHERE` each site's missing-id branch answers by
  construction. The two places that read a number they never look up refuse it themselves:
  a number's places (`0 <= places <= 6`) and a fold's lane value (`>= 0`).
- `cairn.db.fields.parse_id` and `ID_MAX` move here and are deleted from `fields`; its callers
  (`db/fields.py`, `web/api/write.py`, `web/routes/tasks.py`'s pane-URL read) call
  `ids.read`. `web/routes/tasks._int` and `web/routes/fields._int` are deleted; their callers
  call `ids.read` (the fields routes keep their `.strip()` at the call).
- The module imports nothing from Cairn, so `db/`, `web/` and `web/api/` may all import it.
  `docs/architecture.md`'s map gains the line (same-commit rule).

### The sites (each answers `None` as it answers a well-formed id naming nothing today)

| Site | Change |
|---|---|
| `db/fields.clean_settings` | `places = ids.read(raw)`; `None` or `> PRECISION_MAX` → the existing `Invalid` |
| `db/tasks.clean` | assignee and team: `ids.read(value)`; `None` skips the query and raises the existing `Invalid` ("That person isn't here.", "That team isn't here."). This also serves `/api/v1` and the MCP, which hand it `str(int)` |
| `web/routes/tasks.py` | every `_int(…)` → `ids.read(…)`: new task's section; move's project, section, `above`, `below`; homes' `place` parts, project, section; people's `user`; the blocker |
| `web/routes/teams.add_member` | `ids.read(value)` → `users.get` or `None` |
| `web/routes/projects._sibling` | `ids.read(value)`, then `in allowed` |
| `web/routes/projects.add_editor` | `ids.read(value)` once, used by both arms |
| `web/routes/views.fold_view` | section: `ids.read(section)`, `None` → `NotFoundException` as a section of another project gets; lane value: `none`, or `ids.read(value)`, `None` → the existing lane refusal; `_VALUE` goes |
| `db/grouping._read` | `field:<id>`: `ids.read(found[1])`, `None` → `None` (the grouping refusal) |
| `db/views._section_of` | `ids.read(head)` (stored data, but it is the same test, and it leaves the digit test in one module) |
| `web/mcp.path_id` | text: `ids.read(value)`, `None` → `NotFoundException`; an `int` passes as today |

### Framework ids: `OverflowError` is "names nothing"

Litestar parses a `{task_id:int}` path segment, msgspec an `/api/v1` body's ids, pydantic or
msgspec an MCP tool's: each hands Cairn a Python `int`, of any size. A size past SQLite's range
reaches a query and `sqlite3` raises `OverflowError` on binding it, which nothing catches today.
Such an int names no row, so Cairn answers it as it answers an id that names nothing:

- `src/cairn/web/__init__.py`: `exception_handlers` gains `OverflowError: unheld`, a handler
  that answers exactly as `not_found` does (it calls it with a `NotFoundException`): `/api/…`
  `{"error": "not found"}` 404, an htmx request an empty 404, a page the not-found page. It sits
  at the app, so it serves the web routes, `/api/v1` and the upload router alike, and every
  route added later.
- `src/cairn/web/mcp.py`: `tool`'s wrapper gains `except OverflowError: raise
  ToolError(NOT_FOUND)`, beside the `NotFoundException` arm it already has, so every tool,
  pydantic-checked or `as_sent`, refuses a too-large id with `not found`.
- A write inside `db.write()` that raises rolls back, so nothing changes (R1's "change nothing").
- What sites in the table catch first still answers first: `tasks.clean` reads the MCP's and the
  API's `assignee_id`/`team_id` through `ids.read`, so they say "That person isn't here." on
  every surface, not `not found`. Limits (`limit`) and places (`precision`) are bounded by their
  own checks before any query, and keep their sentences.

### Design fit

- **Seam:** the request-text reads already in each route, and the app's and the MCP's existing
  error-to-answer tables (`exception_handlers`, `tool`'s `except` arms).
- **Adds:** one rule, "an id is ASCII digits within SQLite's range; anything else names
  nothing", as `ids.read` for text and as the `OverflowError` arm for integers.
- **Cost:** about +30 lines (`ids.py` ≈ 20, two handler arms ≈ 8) and −35 (the moved
  `parse_id`, two `_int` helpers, `_VALUE`, the per-site `isdigit` tests, `views.py`'s
  `str(int(…))`): net about −5 in `src/`.
- **Case analyses:** none grown. Each site keeps its one "names nothing" branch and loses its
  own digit test.
- **Deleted:** `fields.parse_id`, `fields.ID_MAX`, `routes.tasks._int`, `routes.fields._int`,
  `routes.views._VALUE`, and `path_id`'s own digit test.

### Requirement → design map

| R-ID | Design element(s) that satisfy it |
|------|-----------------------------------|
| R1 | `ids.read` at every site in the GOAL's table; each `None` takes the branch a missing id takes |
| R2 | `fold_view`'s lane value through `ids.read`, `None` → the lane refusal |
| R3 | `clean_settings` reads places through `ids.read` |
| R4 | `path_id`'s text through `ids.read`; an int past range → `OverflowError` → `not found` |
| R5 | `OverflowError` → `not_found` at the app; → `ToolError(NOT_FOUND)` in `tool` |
| R6 | `ids.read` takes exactly what `parse_id` took (ASCII digits, leading zeros, in range); no site's stripping changes; the suite stays green |
| R7 | every site calls `ids.read`; the gate `verify/id_reader_gate.py` is red on any other digit test or integer conversion in `src/` outside `ids.py`, except listed lines |

## 3. Invariant gate (AGENTS.md constitution check)

Walked before the design and again against it.

- **§ 4 Auth** (`web/__init__.py` is listed): the change adds one exception handler; CSRF,
  sessions, rate limits and the client address are untouched. A 404 for an id past range is the
  answer a missing id already gets, so it confirms nothing (§ 1's "missing and invisible look
  the same" holds: the handler answers before any visibility check, as for a row that isn't).
- **§ 7 The MCP** (`web/mcp.py` is listed): the key is still checked before any tool runs; tools
  stay thin; the wrapper gains one `except` arm. `destructiveHint`s unchanged.
- **§ 1 Visibility / § 2 Editing**: not touched (`editing._ids` reads Cairn's own ids and stays).
- **§ 9 Tests**: new tests use the fixtures' invented people and per-test data directories.
- **Conventions**: `ids.py` is a new module → `docs/architecture.md` in the same commit (P1);
  the API's and the MCP's documented not-found answer gains its range → `docs/api.md` and
  `docs/mcp.md` in the same commit (P2); no spec ids in `src/` or `tests/`.

### Deviation justifications

| Deviation | Why needed | Simpler alternative rejected because |
|-----------|-----------|--------------------------------------|
| An `/api/v1` body id past range (`section_id`, `blocked_by`, `field_id`, a home's or a new field's `project_id`) answers 404 `not found`, where the same field naming a missing row may answer 400 with its own sentence ("That section isn't in that project.") | The GOAL binds a body id to its exact sentence only for `tasks.clean` (R1's table), which `ids.read` meets; the others are bound only by "never a server error" (Outcome) | Giving each its own sentence means a range check in front of every consumer of a body id, a per-site rule the `OverflowError` arm exists to avoid |
| An MCP id given as more than 4300 digits of *text* to a pydantic-typed argument (`get_task`'s `task_id`) is refused by the MCP's argument check naming the argument, as it is today, not with `not found` | pydantic refuses text it can't make an int before any tool code runs; R5 binds integer arguments, and this is text the MCP could not make one | Catching pydantic's refusal for one shape would add a case to the argument checking every tool shares |

## 4. Rabbit holes (resolved)

- **Where Litestar parses a path id.** `litestar/_asgi/routing_trie/traversal.py` parses
  `{x:int}` with `int()` and answers any `ValueError` with 404, so `"9"*5000` and `"٣"` are
  already 404; `2**63` parses and reaches SQLite. Its parser map is module state, so plugging a
  reader into it would patch the library. A guard (`guards=[…]` at the app) was the other
  candidate: it would cover path ids only, and body ids and MCP arguments would each need their
  own mechanism, plus a rule for telling ids from other integers (`limit`, `precision`). The
  `OverflowError` arm covers all three at the two error tables Cairn already has, and fires only
  when an int actually reaches a query unrefused.
- **Can `OverflowError` mean anything else here?** A grep of `src/` for date and float
  arithmetic on request values (`timedelta(`, `fromtimestamp`, `fromordinal`, `math.`) finds
  only configuration and clock arithmetic; no request value reaches one. So the only
  `OverflowError` a request can cause is the bind. Recorded as a risk (§ 5).
- **MCP argument shapes**, probed on 1e0a50d: `get_task(task_id=2**63)`, as a number or its
  digits, and `list_tasks`, `update_task` (`task_id`, `section_id`, `assignee_id`),
  `create_task` (`section_id`), `add_dependency` (`blocked_by`), `add_field_to_project`
  (`field_id`), `list_attachments` all answer "Error calling tool …"; `search(limit=2**63)` and
  `create_field(precision=2**63)` already refuse in their own words; a missing assignee says
  "That person isn't here.".
- **`/api/v1` body ids**, probed: `NewTask.section_id`, `TaskChanges.section_id` and `team_id`,
  `NewHome.project_id` and `section_id`, `NewDependency.blocked_by`, `NewColumn.field_id`,
  `NewField.project_id` at `2**63` all answer 500. Web query ids (`?p=2**63`) already answer as a
  missing one; `/t/0_1` reads as task 1 (Python's `int()` takes underscores), which is not a
  server error and stays (GOAL non-goal: other forms keep today's treatment).
- **Adversarial pass on the R7 gate** (trigger 3, run by the planner in a fresh read of GOAL
  and this design, as the foreman directed). The question: can the gate pass while a site still
  reads an id its own way? Attacks and what they changed:
  - another digit test (`.isdecimal()`, `.isnumeric()`, `str.isnumeric(v)`,
    `filter(str.isdigit, v)`): the gate matches `.is(digit|decimal|numeric)` called or passed;
  - a regex then `int()`, `int()` in a `try`, `int (x)`: every `int(` is matched, not only an
    `isdigit`-gated one, so the gate lists every integer conversion in `src/` (54 lines on base,
    each with a reason) and reds any other;
  - `int` as a converter (`map(int, …)`, `key=int`, `msgspec.convert(v, int)`, `to_int = int`),
    `int.from_bytes`/`int.__new__`, `json.loads`, `literal_eval`, `round(float(v))`,
    `math.trunc`/`floor`/`ceil`: all matched;
  - a template's `|int` filter: templates are scanned too;
  - a copy of a listed line elsewhere in the same file: the list counts repeats;
  - a new module: every tracked `.py` and `.html` under `src/` is scanned, from the index.

  Its `--self-test` plants each of these 20 lines into the real tree's text and requires each to
  turn it red, and four harmless lines (the reader itself, a type, `sprint`/`mint`, `str | int`)
  to leave it unchanged. Dry run on base: red on exactly the 21 site lines; self-test green.
  **What it can't see**, left to the tests: a site that calls `ids.read` and then mishandles
  `None`, and the frameworks' integer conversions (R5). Binding raw text (`WHERE id = ?` with a
  string) never raises, so it isn't a way to fail.

## 5. Risks & open questions

- A future request value that reaches date or float arithmetic and overflows would answer 404
  rather than 500. Both are refusals; the arm's docstring says what it assumes, so a reviewer of
  such a change sees it.
- The gate's list is keyed by line text: a later cycle that edits a listed line must edit the
  list. It is this cycle's gate only; nothing runs it after landing.
- The prototype dry run of the green direction is the build itself (P1's verify), since the plan
  and the build run in one session; base and self-test were dry-run above.

## 6. Verification strategy

- **Red on base, then green:** a new `tests/test_id_text.py`, parametrized over the three odd
  inputs (`"²"`, 5000 digits, `"9223372036854775808"`) and every site in the GOAL's table. Each
  case first sends a well-formed id that names nothing (a missing row) and records the answer
  (status, body), then sends the odd text and requires the same answer, and a database
  snapshot (`tests.test_editing.snapshot`) unchanged. R2 and R3 compare with their named
  sentences. R6: the same sites with a well-formed existing id still succeed, and a leading-zero
  id (`"007"`-style, padded from a real id) reads as that id where it does today.
- **R4/R5:** path ids at `2**63` on the web (page and htmx) and `/api/v1` (GET, PATCH, DELETE,
  an upload route) answer as a missing id; every `/api/v1` body id above answers 404 with no
  change; MCP tools above, given `2**63` as a number and as digits, refuse with `not found`,
  except `assignee_id`/`team_id`, which say their sentence.
- **R7:** `uv run --no-project python -I spec/field-value-id-parse/verify/id_reader_gate.py`
  and its `--self-test`.
- **Whole:** the profile's `verify` (ruff, the suite, the smoke under the shared lock).
- **No gate sees:** nothing a person must look at; the answers are text and status codes.

---

*Lean plan: no `research/`; the probes are recorded in § 4.*
