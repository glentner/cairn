---
slug: field-edit-hidden
title: A field you can't reach answers as missing, on every route
kind: fix
appetite: small
status: blocked
branch: fix/field-edit-hidden
base: main
current_phase: done
last_updated: '2026-12-02'
phases:
- id: P1
  name: Library routes resolve the field through the person's library
  status: done
  satisfies:
  - R1
  - R2
  - R3
  - R4
  depends_on: []
  parallel: false
  hammerable: false
  hill: uphill
  verify: uv run ruff check . && uv run ruff format --check . && ! git grep -nIP '\b[RPQ][0-9]+\b' -- src tests && uv run pytest -p no:cacheprovider tests/test_field_reach.py::test_a_field_out_of_reach_answers_as_a_missing_one tests/test_field_reach.py::test_a_field_out_of_reach_is_left_as_it_was tests/test_field_reach.py::test_a_field_in_reach_answers_as_before tests/test_field_activity.py tests/test_editing.py tests/test_fields.py tests/test_row_html.py tests/test_field_tools.py
- id: P2
  name: The walk over every /f/ and /o/ route, and the API and MCP pins
  status: done
  satisfies:
  - R5
  - R6
  - R7
  depends_on:
  - P1
  parallel: false
  hammerable: false
  hill: uphill
  verify: '! git grep -nIP ''\b[RPQ][0-9]+\b'' -- src tests && uv run python -I spec/field-edit-hidden/verify/walk_mutants.py && uv run python -I spec/field-edit-hidden/remediation/C1-F1-F4-walk-mutants.py && uv run python -I spec/field-edit-hidden/remediation/C2-N1-walk-mutants.py && uv run pytest -p no:cacheprovider tests/test_field_reach.py::test_every_library_route_answers_a_field_out_of_reach_as_missing ''tests/test_field_tools.py::test_adding_refused[api-not-an-editor-unseen-field]'' ''tests/test_field_tools.py::test_adding_refused[mcp-not-an-editor-unseen-field]'' tests/test_field_tools.py::test_a_field_outside_an_admins_library_is_not_found tests/test_field_tools.py::test_a_value_for_a_field_out_of_reach_is_refused_as_a_missing_id && uv run ruff check . && uv run ruff format --check . && uv run pytest && uv run python -m tests.browser.smoke'
review:
  last_reviewed_commit: 6aae1c6
  verdict: changes-requested
  blocked_reason: cycle 3 N3-1 (LOW, a comment) fixed by the foreman; the ship call is the maintainer's
  cycle: 3
---

# TECH.md — A field you can't reach answers as missing, on every route

The **context engine and finite-state machine** for building this fix. The YAML frontmatter
above is the resume ground-truth (read it from the cycle worktree with
`uv run --no-project --with pyyaml python "$KB/bin/factory/next_phase.py" spec/field-edit-hidden/TECH.md`);
the per-phase checklists below are the work. `code-build` executes the next actionable phase,
runs its `verify:` command, updates state via
`uv run --no-project --with pyyaml python "$KB/bin/factory/set_phase.py" …`, and makes one atomic
code+state commit.

- **Vision / requirements (locked):** [`GOAL.md`](GOAL.md) — R-IDs are the contract; read
  Clarification Q1 (admins included).
- **Authoritative design:** [`PLAN.md`](PLAN.md), § 2.
- **Backing research:** [`research/01-where-the-check-lives.md`](research/01-where-the-check-lives.md);
  the prototype both phases were dry-run on: [`research/prototype.patch`](research/prototype.patch)
  (apply with `git apply`; P1 is its source change, the comment fix in `tests/test_field_tools.py`
  and `tests/test_field_reach.py` up to the walk's section; P2 is the rest).

## Conventions (apply to every phase)

- Commit conventions, code style, and load-bearing invariants come from the repo's `AGENTS.md` — it
  is the constitution. Walk the sections of its § Invariants that this change touches (§ 1, § 2,
  § 8, § 9, § Conventions); that is the curated footgun checklist.
- One phase per `code-build` invocation by default; one atomic commit containing **both** the code and
  the `TECH.md` state change. The branch commit subject is code-build's (`$KB/skill/code-build.md` →
  Step 6), not restated here; branch commits are squashed away at `code-publish` per the profile's
  `landing`. Trailers follow the profile's `branch commits`.
- The last phase carries the standing last-phase items: the deferral ledger (`code-plan` Step 6.8),
  and every item the previous cycle's last phase carried for a project-level obligation.
- A PR body (when the profile's `landing` opens one) ends with an attribution naming the actual
  harness, model, and variant.
- A CLI/feature change obeys the profile's `same-commit rules` (§ Conventions in `AGENTS.md`): the
  help text, docs, or generated files it names change **in the same commit**. This cycle changes
  no docs (`docs/api.md` and `docs/mcp.md` are a non-goal) and no goldens.
- Public repo: commit bodies and docstrings describe the change as hardening (a field a person
  can't reach answers exactly like a missing one, for everyone, admins included). No security-lane
  paths, no spec ids in `src/` or `tests/` (every gate runs the id grep).
- Every gate reads staged state: stage by path before `verify:`, as code-build's staging rule says
  (`$KB/skill/code-build.md` → Step 6). `verify/walk_mutants.py` copies the index, not the working
  copy.

---

## Phase P1 — Library routes resolve the field through the person's library
**Satisfies:** R1, R2, R3, R4 · **Depends on:** —
**Goal:** every `/f/{id}…` and `/o/{id}…` route answers a field outside the person's library
exactly as a missing one and changes nothing; a field in the library answers as today.

- [x] `src/cairn/web/routes/fields.py`: `field_or_404(conn, me, field_id)` raises
  `NotFoundException()` when `fields.get` finds nothing or `fields.usable(conn, me.id, field_id)`
  is false. Keep this exact line, which `verify/walk_mutants.py` plants against:
  `    if found is None or not fields.usable(conn, me.id, field_id):`. Docstring: a field outside
  the library answers as one that doesn't exist, for everyone, admins included; the editing rule
  is asked only of a field the person can reach.
- [x] `edit_field`, `update_field`, `add_option` pass `request.user`; keep `update_field`'s two
  opening lines as `    fld = field_or_404(db.read, request.user, field_id)` then
  `    editing.require(db.read, request.user, field_id, Action.FIELD)` (a harness anchor).
- [x] `option_or_404(conn, me, option_id)`: 404 for a missing option, then resolve its field with
  the exact line `    field_or_404(conn, me, found["field_id"])` (a harness anchor), then
  `editing.require` as now; its docstring says the option's field must be in the library.
  `move_option`'s answer re-reads the field with `field_or_404(db.read, request.user, …)`.
- [x] `tests/test_field_tools.py` line 35: reword the comment that carries spec ids ("The field
  types and colours the tools take, written out rather than read from the code they check.").
  *Amended at build (2026-12-01):* the line takes, word for word, the rewording a sibling
  cycle (`field-unit-clear`) already made of it ("The field types and option colours a person
  can pick, as the tools must offer them, written out rather than read from the code they
  check."): the same meaning, and the two branches then change the line identically, so
  they don't conflict at rebase.
- [x] `tests/test_field_reach.py` (new): the module docstring, `MISSING`, the route lists, the
  `reach` fixture (Weather and Depth in Cy's private Diary; Spare and Note shown nowhere; Bo's
  Tent shown only by Diary), `out_of_reach`, `answer` (status, body, `hx-*` and `TELLING`
  headers; GET sends the form as its query), `changes`, and three tests:
  `test_a_field_out_of_reach_answers_as_a_missing_one` (Bo and Ada; each route; direct and htmx;
  the missing answer is a 404), `test_a_field_out_of_reach_is_left_as_it_was` (database dump,
  `data_version`, `field_activity` count), `test_a_field_in_reach_answers_as_before` (the rule's
  sentences written out literally). Take them from `research/prototype.patch`.
  *Remediation, review cycle 1 (2026-12-02):* the `reach` fixture now makes one field of every
  kind in `fields.TYPES` shown only by Diary, plus Spare and Note shown nowhere, and gives each
  select among them an option in use and an archived one; it fails when a kind has no field.
  `answer` compares every header but `date`. See P2's remediation item.
  *Remediation, review cycle 2 (2026-12-02):* `answer` compares every header, `Date`
  included, and takes the htmx headers to send. See P2's cycle-2 item.
- [x] Confirm on the base that the first two tests fail and the third passes (stash the source
  change, run, restore), and say so in the commit body.
- **Verify:** the frontmatter's `verify:` (ruff, the id grep, the three tests by node id, and the
  neighbouring suites: field activity, editing, fields, row goldens, field tools).
- **Touches:** `src/cairn/web/routes/fields.py`, `tests/test_field_reach.py`,
  `tests/test_field_tools.py`.

## Phase P2 — The walk over every /f/ and /o/ route, and the API and MCP pins
**Satisfies:** R5, R6, R7 · **Depends on:** P1
**Goal:** the suite walks every registered `/f/` and `/o/` route, so a later route that answers a
field outside the library differently from a missing one fails; `/api/v1` and the MCP stay pinned.

- [x] `tests/test_field_reach.py`, section "Every route the app registers under /f/ and /o/":
  `KNOWN`, `EVERY_FORM` (with `p`), `FILLED`, `library_routes` (fails on a route with no
  `route_handlers`, naming "the walk can't reach"), `_fill`, and
  `test_every_library_route_answers_a_field_out_of_reach_as_missing` with its failure messages
  exactly as the harness reads them: "the walk fills only", "give this walk a value for", "the
  walk's request", "a field in reach answered 404". Take it from `research/prototype.patch`.
- [x] `tests/test_field_tools.py`: `ADDING_REFUSED["not-an-editor-unseen-field"]`; `private_field`;
  `test_a_field_outside_an_admins_library_is_not_found`;
  `test_a_value_for_a_field_out_of_reach_is_refused_as_a_missing_id` (parametrized `bo`, `ada`).
  These are pins: confirm they pass on the base too.
- [x] Run `verify/walk_mutants.py` and keep its output in the commit body: the unplanted
  precondition and thirteen `ok` lines.
- [ ] **Human check (no gate sees it):** in `bin/throwaway.sh`, as someone who edits a project,
  open a field's dialog from the project's list and from My Tasks, rename it, and add, rename,
  recolour, move and archive an option; each takes. Record who checked and when in the phase's
  commit body, or leave it as an open item for review.
  *Build, 2026-12-01:* left open for review; no human has run it yet.
- [x] Deferral ledger: walk P1 and P2's bodies and the build's notes for "do not fix here",
  "known limitation", "left as a follow-up" or "deferred"; each needs an `issues/` file and a
  `ROADMAP.md` entry (or the security lane, if sensitive). The plan defers nothing.
- [x] **Remediation, review cycle 1 (F1–F4, R7), tests only.** The production code is unchanged.
  The reach tests' coverage widens as one class:
  - every option state: each select out of reach has an option in use and an archived one, and
    every option route (rename, archive, restore, move) runs on both (F1);
  - every field kind: the fixture draws from `fields.TYPES` and fails on a kind with no field
    (F2);
  - every response header: `answer` compares all of them except `VARYING` (`date`), in
    place of an allow-list of telling headers (F3);
  - more ways of asking: the walk asks each route with every form key the app's pages send (each
    template field's `name` and each `hx-vals` key, the CSRF token aside) and with none, under
    no `Accept`, `text/html` and `application/json`, through htmx and not. The comment on
    `FILLED` now says plainly what the walk doesn't try (F4).
  Checker `remediation/C1-F1-F4-walk-mutants.py` (review cycle 1, F1–F4) copies the index like
  `verify/walk_mutants.py` (frozen, not edited) and plants eleven mutants: the option guard
  narrowed to options in use, the field guard narrowed to three kinds, and routes that differ
  from a missing id's answer only for some kinds, only for archived options, only by one header
  (an `X-` header, `Cache-Control`, `ETag`, `Vary`), only under a JSON `Accept`, only for one
  form key, or only with no form. *Gate retune (adds):* P2's `verify:` runs the checker right
  after the frozen harness; every other step is unchanged.
- [x] **Remediation, review cycle 2 (N1, R7), tests only.** The production code is unchanged.
  The walk's comments now say exactly what it sends, and the walk sends more of what a page
  can:
  - every key: the templates' form keys (each `name` and each `hx-vals` key), the keys
    `cairn.js` posts on a drop (`project`, `section`, `above`, `below`), and every query-string
    key a template, `cairn.js` or a route module writes into a link (`?key=`); a GET gets them
    as its query string, any other method as its body and again as its query string;
  - every htmx way: none, `HX-Request` with `HX-Current-URL` (a page the person sees), and
    those with `HX-History-Restore-Request`;
  - every header: `VARYING` is gone. The test client adds no `Date`, so `answer` compares every
    header, `Date` included, and a `Date` a handler sets is seen. This replaces cycle 1's
    "every response header but `date`" above.
  The comment on `FILLED` lists, item by item, what the walk doesn't try: other keys, some
  keys without the rest or other values, a body that isn't a form, htmx's other headers and
  any other header a handler reads itself, another `HX-Current-URL`, other cookies.
  Checker `remediation/C2-N1-walk-mutants.py` (review cycle 2, N1) copies the index like the
  cycle-1 checker and plants six routes that differ from a missing id's answer only for a drag
  key, a query-string key on a GET, a query-string key on a POST, `HX-Current-URL`, a history
  restore, or a `Date` header the handler sets. All six pass the reviewed walk (`ddbb502`) and
  fail the widened one. *Gate retune (adds):* P2's `verify:` runs it right after the cycle-1
  checker; every other step is unchanged.
- **Verify:** the frontmatter's `verify:` (the id grep, the mutant harness, the cycle-1 and
  cycle-2 checkers, the new tests by node id, then the profile's full verify).
- **Touches:** `tests/test_field_reach.py`, `tests/test_field_tools.py`,
  `spec/field-edit-hidden/remediation/`.
