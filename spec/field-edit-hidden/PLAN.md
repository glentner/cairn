# PLAN — A field you can't reach answers as missing, on every route

> **Status:** Draft for review · **Last updated:** 2026-12-01
> **Authoritative technical design.** The *how*. Vision/contract is [`GOAL.md`](GOAL.md);
> the phased executable roadmap is [`TECH.md`](TECH.md). Backing detail is in
> [`research/`](research/). Every design element traces to a GOAL R-ID.

## 1. Summary

The routes that reach the shared library by id (`/f/{id}…`, `/o/{id}…`) resolve the field
through the person's library (`fields.usable`) before they ask the editing rule. A field outside
it raises the same `NotFoundException` a missing id raises, so the answer is the same 404, on a
direct load and through htmx, for everyone, admins included. One source file changes; the rest
is tests: per-route checks, pins for `/api/v1` and the MCP, and a walk over every registered
`/f/` and `/o/` route that a later route can't slip past. Two phases.

## 2. Design

**The library check, in the routes** (`src/cairn/web/routes/fields.py`):

- `field_or_404(conn, me, field_id)` takes the person. It raises `NotFoundException()` when
  `fields.get` finds nothing **or** `fields.usable(conn, me.id, field_id)` is false, and returns
  the field otherwise. Its docstring says a field outside the library answers as a missing one,
  for everyone, and that the editing rule is asked only of a field the person can reach.
- `edit_field`, `update_field` and `add_option` call it with `request.user` before
  `editing.require`. In `edit_field` the lookup already precedes the rule; no reordering.
- `option_or_404(conn, me, option_id)` raises 404 for a missing option, then resolves the
  option's field through `field_or_404(conn, me, …)`, then asks the rule, as now. So
  `update_option`, `archive_option` and `move_option` inherit the check.
- `move_option`'s answer re-reads the field with `field_or_404(db.read, request.user, …)`.
- Nothing else calls either helper (`grep` on the base).

Why the routes and not `editing.py` or `visibility.py`: the editing rule answers 403, so the
routes would need the check anyway; the rule's answers feed templates and goldens; and the GOAL
keeps it as it is. The library already has one definition (`fields.usable`), used by `/api/v1`,
the MCP and the "+" dialog. See [`research/01-where-the-check-lives.md`](research/01-where-the-check-lives.md).
Neither file on the human-gate list is touched.

For a field in the library the check passes and every line after it is today's code, so R4
holds by construction; its test pins it.

**Tests.**

- `tests/test_field_reach.py` (new). Fixture `reach` on top of `tests/test_editing.py`'s
  `people` and `world`. Outside Bo's and Ada's library, a field of each kind with its own
  branches: Weather (a select, with options) and Depth (a number), shown only by Cy's private
  Diary; Spare (a select) and Note (text), which Cy made and no project shows. Bo's Tent is a
  select only Diary shows, so it is in Bo's library (he made it) though he sees no project
  showing it. `answer()` returns the status, the body and every header that could tell two
  answers apart (`hx-*`, `location`, `allow`, `set-cookie`, `content-type`); a GET carries the
  form as its query string.
  - *A field out of reach answers as a missing one* (R1, R2): Bo (sees Conference) and Ada (an
    admin), each of the six routes (archive twice, with and without `restore`), direct and
    htmx; the four fields (under `/f/`) or the two options (under `/o/`) against id 999999,
    whose answer must be a 404: answers equal.
  - *A field out of reach is left as it was* (R3): the same requests; the database dump and
    `PRAGMA data_version` unchanged, and `field_activity`'s count with them.
  - *A field in reach answers as before* (R4): Ada on Stage and Cy on Weather and Tent get
    200/204; Bo on Stage and on Tent gets 403 with the rule's sentence, literal in the test
    ("…can change it." for the dialog and the save, "…can change its options." for the
    rest); once Bo edits Conference, he saves Stage.
  - *Every library route answers a field out of reach as missing* (R7): reads
    `client.app.routes`, keeps paths under `/f/` and `/o/`, and for every method each handler
    registers (OPTIONS, which Litestar adds, included), as Bo and as Ada, direct and htmx,
    sends one form holding every key a library route takes (`EVERY_FORM`, `p` among it), to
    the unreachable ids and to 999999. Answers equal, and the database unchanged. Requests go
    through the client's `request(method, …)` with the CSRF header, so a PUT, PATCH or DELETE
    route is walked as itself. It fails, by name, on what it can't walk honestly:
    - a path whose first parameter isn't `field_id` (under `/f/`) or `option_id` (under
      `/o/`) ("the walk fills only…"), or that has a second one ("give this walk a value…");
    - a handler taking a parameter outside `FILLED` (`request`, `db`, `scope`, the id, `data`,
      `p`, `mine`): a JSON body, a header, a new query parameter ("give this walk a value…");
    - a route with no `route_handlers`, such as an ASGI route ("the walk can't reach…");
    - a missing id not answered 404 (OPTIONS aside), so a request the walk shapes wrong
      can't pass as "alike" ("the walk's request…");
    - a field in reach (Stage, Draft) answered 404, the positive control ("a field in reach
      answered 404");
    - fewer than the six known `(method, path)` pairs reached.
- `tests/test_field_tools.py` (both surfaces, `/api/v1` and the MCP):
  - `ADDING_REFUSED` gains `not-an-editor-unseen-field` (Conference, Mood): the 403 sentence,
    the same one `not-an-editor-missing-field` gets (R5).
  - *A field outside an admin's library is not found* (R5): Ada adds a field only Cy's private
    project shows, to her Inbox and to Conference: the answer equals the 999999 answer,
    "not found" (404 on the API), and nothing changes.
  - *A value for a field out of reach is refused as a missing id* (R6): the task is also homed
    in Cy's private project; as Bo and as Ada, the field's id, name and `Name #<id>` are each
    refused with the 999999 refusal's words, the key as sent in place of `999999`, and the same
    status; nothing changes.
  - Line 35's comment carries spec ids (`GOAL R3 and Q5`), which the cycle's id gate refuses
    (`git grep -P '\b[RPQ][0-9]+\b' -- src tests`). It is reworded in P1 to name the lists by
    what they are. A sibling cycle touching the same line conflicts trivially at rebase.

**Gate for the walk** (`spec/field-edit-hidden/verify/walk_mutants.py`, drafted and dry-run).
It copies the index into `.local/walk-mutants/tree/`, checks that the copy is what imports and
that the walk passes unplanted, then plants thirteen mutants one at a time and requires the walk
to fail naming the planted route or its own message:

- each guard dropped (`/f/`, `/o/`), and a number's settings written before the guard;
- new routes: a GET that shows a field's name, a DELETE that answers the rule's 403, a POST
  that writes and then answers 404, a GET that differs on a direct load only, a POST that
  takes JSON, a GET keyed on a new query parameter, a 404 that carries an `HX-Trigger`
  header, an ASGI route, a route with a second id, and a route whose id is named otherwise.

The working tree is never edited. Three mutants anchor on lines P1 writes, which TECH names
exactly; a missing anchor stops the harness by name. About 30 s.

### Requirement → design map

| R-ID | Design element(s) that satisfy it |
|------|-----------------------------------|
| R1   | `field_or_404` asks `fields.usable`; `edit_field`, `update_field`, `add_option` call it before the rule. Test: *a field out of reach answers as a missing one* (`/f/` routes, both kinds of request, Bo and Ada). |
| R2   | `option_or_404` resolves the option's field through `field_or_404`. Same test (`/o/` routes). |
| R3   | The 404 is raised before any write. Test: *a field out of reach is left as it was*. |
| R4   | No change for a field in the library (the check passes, the code after it is today's). Test: *a field in reach answers as before* (pin). |
| R5   | No change. `ADDING_REFUSED`'s new row; *a field outside an admin's library is not found* (pins). |
| R6   | No change. *A value for a field out of reach is refused as a missing id* (pin). |
| R7   | The tests above, per route and tool; *every library route answers a field out of reach as missing*, the walk; `verify/walk_mutants.py` shows it has teeth. |

**Which tests fail on the base.** R1, R2, R3 and the R7 walk fail on `origin/main` and pass
with the fix (dry-run on the prototype, both directions). R4, R5 and R6 are pins: they pass on
both.

## 3. Invariant gate (AGENTS.md constitution check)

Walked before research and again against this design.

- **§ 1 Visibility — invisible answers like missing.** This change is that rule, applied to a
  field id in the path: a field outside the library raises the same exception, so the same
  handler (`web/__init__.py`, `not_found`) answers. The library's definition stays in one place
  (`fields.usable`); no route writes its own.
- **§ 2 Editing.** `can_edit` and its sentences are untouched; every unsafe library route still
  calls `editing.require` before writing, for a field the person can reach. `tests/test_editing.py`'s
  walk (`test_every_write_route_asks_can_edit`) still reaches these routes with Venue and Draft,
  which Bo can reach, so it still sees the rule asked. Refused requests write nothing, so no
  activity rows (§ 2's logging rule, and `field-library-activity` R6, hold).
- **§ 8 Interface.** The answers are the existing 404 handler's: the not-found page on a direct
  load, an empty 404 through htmx. No template changes; the list goldens don't move.
- **§ 9 Tests.** Pytest's own data directories; made-up people at `example.org` (the
  `test_editing` fixtures); no goldens rewritten.
- **§ Conventions.** No spec ids in source or tests (and one removed); no user-visible change
  for anyone who can reach a field, so no README or `docs/` change, and `docs/api.md` and
  `docs/mcp.md` stay as they are (a non-goal); no module added or moved.

### Deviation justifications

| Deviation | Why needed | Simpler alternative rejected because |
|-----------|-----------|--------------------------------------|
| R6's "word for word" is read as: the refusal for a key equals the refusal a missing id gets, with the key as sent in its place. | The refusal names the key as sent (`fields: <key> isn't one of this task's fields.`), so two different keys can't produce identical bytes. | Comparing bytes would make R6 unsatisfiable on any surface; comparing only the status would let the words drift. |

## 4. Rabbit holes (resolved)

- **Routes or the rule underneath?** → Routes; see
  [`research/01-where-the-check-lives.md`](research/01-where-the-check-lives.md). Trigger 2
  (high blast radius) does not fire.
- **Does a direct load's 404 carry anything per id?** → No. The not-found page and the empty
  htmx 404 are the same for two ids (probed). The page differs per person, so each comparison
  is made as one person.
- **Do the project- and task-path routes (non-goals) answer alike?** → Yes, for an outsider and
  an admin, both kinds of request (probed on the base). No new seed.
- **Adversarial review of the walk** (trigger 3: the walk is the guard). One pass, by a fresh
  reviewer, against the GOAL, this design, the prototype and the harness. It found the fix
  sound, the R1–R3 tests able to catch a half-done fix and the R5/R6 pins real, and five holes
  in the walk, each shown with a planted route the first walk passed. All five are folded in,
  and each is now a mutant the harness requires the walk to kill:
  - a request the walk shaped wrong (a JSON route) got the same 400 for both ids → the missing
    id must be answered 404, and a field in reach must not be;
  - a GET read no query string → GET sends the form as its query, and a handler parameter the
    walk doesn't fill fails it;
  - only selects were out of reach, while number-only and select-only branches exist → a number and a
    text field joined them;
  - headers weren't compared → `hx-*`, `location`, `allow`, `set-cookie` and `content-type`
    are;
  - an ASGI route would have been skipped silently → it fails the walk.

## 5. Risks & open questions

- **A leak the walk's single form can't provoke** (a route that answers differently only for a
  form value it doesn't send, such as `mine=1`, or a branch on a field kind it lacks, such as a
  person or date field). New handler parameters fail the walk until it fills them; new form
  keys and values don't. Residual; the walk's docstring names the one form it sends.
- **Routes outside `/f/` and `/o/`** that reach a field by id are out of the walk by the GOAL's
  scope; the project- and task-path routes were probed alike today.
- **Suite time.** The new tests take about 5.4 s (`--junitxml`, `time=` of the new cases) on a
  93 s base run (`tests="612" time="93.147"`): about +6%. P2's gate, mutants and smoke included,
  ran in 3 min.
- **Rebase.** The comment reworded in `tests/test_field_tools.py` may also be touched by a
  sibling cycle; trivial conflict.

## 6. Verification strategy

- P1: the narrowed suite (`tests/test_field_reach.py`, `tests/test_field_activity.py`,
  `tests/test_editing.py`, `tests/test_fields.py`, `tests/test_row_html.py`,
  `tests/test_field_tools.py`), ruff, and the id gate.
- P2: the walk's mutant harness, then the profile's full verify, and the id gate.
- No CLI drive: the change is a route's status and body, which the tests read directly from
  the app as a browser would.

What no gate can see: nothing should change for someone who can reach a field, and the browser
smoke doesn't open the field dialog. So P2 carries a checklist item for a human: in a throwaway
instance, open a field's dialog from a project's list and from My Tasks, rename the field and
add, rename, move and archive an option, and see each take.

---

*Backing research: [`research/01-where-the-check-lives.md`](research/01-where-the-check-lives.md);
the prototype's diff against the GOAL commit: [`research/prototype.patch`](research/prototype.patch).*
