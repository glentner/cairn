# GOAL — Settle the pane's editing rights before rendering

> **Origin spec.** The *what* and *why*, the locked contract review grades against.
> The *how* lives in [`PLAN.md`](PLAN.md) and [`TECH.md`](TECH.md), written at the plan step.

- **slug:** pane-rights-before-render
- **kind:** refactor
- **appetite:** small

## Problem

`rights-before-render` moved the list pages and every fragment that redraws a row onto answers
their handler settles before rendering (`http.settle`, from `editing.can_edit_many`). Every
other template still asks the `can_edit(id, action)` global as it renders, and each new question
is a SQLite read made on the event loop's thread, in the middle of rendering. The `blockers(id)`
global does the same for the pane's tick questions.

Measured on `bf6a7e8` with the probe (`.local/pane-rights-before-render/probe.py`; a task in
two projects with 2 subtasks, 2 comments and two links, viewed by its assignee, its owning team,
the owner, a listed editor, an admin and a view-only person):

| Surface | rights statements | of them while rendering | blocker counts while rendering |
|---|---|---|---|
| The pane (`GET /t/<id>`, htmx), each viewer | 17–21 | 14–16 | 0–3 |
| The pane in a page (`GET /t/<id>`) | 21 | 14 | 2 |
| A task write that redraws list and pane (`redraw`) | 24 | 16 | 2 |
| The conversation after a comment | 8 | 7 | 0 |
| One comment (`GET /c/<id>`) | 2 | 2 | 0 |
| Notes (`GET /t/<id>/notes`) | 1 | 1 | 0 |
| Attachments: task list, project sheet, viewer | 1 | 1 | 0 |
| A project's link added (`attachments/changed.html`) | 2 | 1 | 0 |
| The project form (`GET /p/<id>/edit`) | 2 | 1 | 0 |
| The field picker (`…/pick?where=pane`) | 3 | 2 | 0 |

The pane's cost grows with one task: each subtask line adds one rights statement and one blocker
count while rendering (2 → 20 subtasks: 16 → 34 and 3 → 21), and each comment adds two rights
statements (2 → 20 comments: 16 → 52). Over the whole suite, 32 handlers let a template ask an
answer they hadn't settled (`.local/pane-rights-before-render/asks-bf6a7e8.json`): `task_view` and
17 task writes that answer through `redraw`, all drawing the pane from `pane_context`, and 14
comment, notes, people, attachment, picker and project-form handlers. One surface the
suite never renders, `GET /c/<id>` (a comment's *Cancel*), also asks.

This is pre-existing behaviour, not a defect: the answers are right; only where and when they are
read is at issue. `rights-before-render` (GOAL Q1, A) left it for this cycle, and allowed the pane's
templates to ask as they render (`tests/test_row_rights.py`, `PANE`); R8 takes that allowance away.

## Outcome / vision

No template reads SQLite to decide a right. Every handler that renders an edit control settles
its answers first, the way the list pages do, with the same call (`http.settle`) widened to the
actions and targets the pane and its parts draw; the rule stays one rule in `cairn.db.editing`,
answering exactly as it does now. The template global becomes a reader of settled answers only:
a reader of any template can see that `can_edit(…)` there is a lookup, and a handler that forgot
to settle something is found by the first test that renders it, not by a silent query.

Nobody using Cairn sees any difference.

## Acceptance criteria (the contract)

Measured with the probe's world and surfaces (Problem), and the suite.

- **R1** — WHILE any template renders (the pane, alone or in a page or a redraw, and its parts:
  title, tick, notes, people, team, homes, subtask lines, the conversation and each comment,
  attachments, history), and WHILE the attachments list, sheet and viewer, the project form, the
  field picker or any other page or fragment renders, no SQLite statement SHALL run from
  `cairn.db.editing` to decide an editing right. The probe's `rights_in_render` SHALL be 0 on
  every surface it records.
- **R2** — WHEN the pane renders a task with 20 subtasks, the SQLite statements spent deciding
  editing rights SHALL be the same in number as for the same task with 2 subtasks, for every
  viewer the probe signs in as. (Comments are settled one at a time, as the rule answers them:
  Q3.)
- **R3** — For every surface the probe records, the SQLite statements spent deciding editing
  rights SHALL be no more than on the base the branch lands on.
- **R4** — The `can_edit` and `blockers` template globals SHALL answer only from the answers the
  request's handler settled, and SHALL run no statement. IF a template asks either for an answer
  its handler didn't settle, THEN the render SHALL fail, in the suite and in production alike,
  with an error that names the global, the action (for `can_edit`) and the target, and says to
  settle it in the handler (Q1, Q2).
- **R5** — For every person, target and action the surfaces of R1 draw from, the answer a
  template reads SHALL equal `cairn.db.editing.can_edit`'s for the same person, target and
  action: the assignee, the owning team, a subtask's inherited assignee and team, the owner, a
  listed editor by person and by team, an admin, a comment's author, a project's owner for its
  visibility, a field shown in a project the viewer edits, and a view-only person.
- **R6** — For the same data and viewer, every surface the probe records SHALL render the same
  HTML, byte for byte after the probe's normalisation (CSRF tokens and instants), as the base the
  branch lands on; `tests/test_row_html.py`'s goldens SHALL pass unchanged.
- **R7** — Every editing answer SHALL still come from `cairn.db.editing`, and the request's
  answers SHALL still be written only in `cairn.web.http`, from `can_edit_many`'s result:
  `tests/test_row_rights.py::test_only_the_rule_decides_who_may_edit` and
  `tests/test_editing.py`'s route walk SHALL pass with no route left out of the walk.
- **R8** — The suite SHALL render each surface of R1 the probe records, `GET /c/<id>` included,
  under the check that no rights statement runs while rendering, with no template exempt
  (`tests/test_row_rights.py`'s `PANE` allowance goes).
- **R9** — § Invariants 2 in `AGENTS.md`, and the docstrings of `cairn.db.editing` and
  `cairn.web.http` that describe how templates get their answers, SHALL say every template reads
  answers its handler settled, and SHALL no longer say that other templates ask as they render.

## Non-goals (no-gos)

- **No change to the rule.** Who may do what stays exactly as B19 and `cairn.db.editing`'s
  docstring say: no new action, no changed answer, no new refusal wording.
- **No visible change,** at any width or theme: no new control, mark or wording.
- **No schema change** and no migration.
- **Other reads in the pane.** Homes, fields, history, people and dependency lists are read in
  the handler already and are not rights; `view_only()`'s line and `who_can_edit` stay as they
  are.
- **A route's own guard.** Each unsafe route still calls `editing.require` before it writes;
  settling for the render doesn't replace it.
- **The API and the MCP:** they ask `editing.require` per write and draw nothing.
- **Other cycles' files,** where avoidable: `projects/list.html`, `routes/views.py`,
  `db/views.py`, `cairn.css`, `cairn.js` (list column widths); `web/api/shape.py`,
  `web/api/write.py`, `web/mcp.py` (field ids); `db/migrate.py`, the CLI, `web/__init__.py`'s
  lifespan (concurrent migrate); `tests/conftest.py` (test logging).

## Clarifications

- **Base (2026-12-03, foreman):** list-column-widths landed; the branch merged `origin/main` at
  `53e6290`, and R3's and R6's base is that commit or whatever the branch lands on after it. The
  probe's counts on `53e6290` equal `bf6a7e8`'s on every surface; the HTML of the two surfaces
  that draw a list (the pane in a page, `redraw`) differs, from that cycle.
- **Appetite:** small, from the seed and the foreman's brief (2026-12-03). The scope is every
  template, by construction of R4, but the settle sites are few: `redraw` and `task_view` draw
  the pane for 18 of the 32 handlers, and the other 14 go through about nine handlers or helpers in
  `routes/tasks.py`, `routes/attachments.py`, `routes/fields.py` and `routes/projects.py`.
- **Q1 — R4: what an unsettled ask does outside the suite.** **Ruled A (2026-12-03, foreman):
  fail everywhere.** One behaviour: an unsettled ask is a programming error, and the error names
  the action and target and says to settle it in the handler. R8 renders every probed surface in
  the suite, `GET /c/<id>` included, so no reachable surface is left that the suite doesn't draw.
  The census (`asks_plugin.py`) rerun at the end lists zero unsettled asks.
  - **A. Fail everywhere.** One behaviour: the global raises, in the suite and in production;
    a missed settle is a programming error, like an undefined name, and a 500 in production
    names it. R8 makes the suite render every probed surface, `GET /c/<id>` included.
    **Recommended.**
  - **B. Fail under the suite, ask the rule in production.** Today's fallback kept for
    production: never a 500, but a missed settle there is a silent query again, and the global
    has two behaviours.
  - **C. Fail under the suite, answer "no" in production** (the view-only marks), with a
    warning in the log. Never a 500 and never a query, but a person who may edit can be shown
    plain text, and the global has two behaviours.
  - **D. No global.** Handlers put the answers in the template's context by name and templates
    read those. No ask can be unsettled, but it is a new way of passing rights beside the list
    pages', and every template's call sites change.
- **Q2 — R4: the `blockers` global.** **Ruled A (2026-12-03, foreman): `blockers` follows the
  same rule.** The pane's tick questions
  (`blocked_confirm.html`, from the done button and each subtask line) and its milestone count
  (`task_dependencies.html`) ask `blockers(id)` as they render, one count per subtask line.
  - **A. The same rule:** `blockers` reads settled answers only, and fails as Q1 rules on an
    unsettled one. `settle(tasks=…)` already settles a task's blockers with its rights, so the
    pane's task and subtasks cost one statement. **Recommended:** the two globals then read the
    same way, and the pane's per-subtask count goes with the per-subtask right.
  - **B. Rights only,** as the seed says; `blockers` keeps asking as it renders, and a seed is
    filed for it.
- **Q3 — R2: comments.** **Ruled A (2026-12-03, foreman): settle `comment_edit` in the handler
  as it is; `cairn.db.editing` changes by docstring only (R9).** The rule answers a comment's edit
  control (`comment_edit`) one comment at a time, two statements each; `can_edit_many` does the same. A
  subtask's right (`task`) already has a set form, so R2 holds for subtasks once they are settled.
  - **A. Settle them in the handler as they are:** off the render, still two statements per
    comment. No change to `cairn.db.editing` (high-blast-radius). **Recommended:** a task's
    comments are bounded by one task, and the cycle's point is that no read happens while
    rendering, which A gives.
  - **B. A set form for `comment_edit`** in `cairn.db.editing`, one statement for every comment
    of the task, and R2 holds for 20 comments as for 2. Touches the rule's module, beside
    `_editable_tasks`.

## Related materials

- Seed: [`issues/pane-rights-before-render.md`](../../issues/pane-rights-before-render.md)
- Prior cycle: [`spec/rights-before-render/`](../rights-before-render/GOAL.md) (R2–R7 and Q1,
  which this extends; `http.settle`, `editing.can_edit_many`).
- Design: `spec/spike-0.1.0/DESIGN.md` → B19 and § Editing; B18 (one set of templates).
- Profile: `AGENTS.md` § Invariants 2 (Editing), High-blast-radius paths
  (`src/cairn/db/editing.py`, `src/cairn/web/http.py`).
- Source: `src/cairn/web/http.py` (`can_edit`, `settle`, `blockers`); `src/cairn/db/editing.py`
  (`can_edit_many`, `_answer`); `src/cairn/web/routes/tasks.py` (`pane_context`, `redraw`,
  `task_view`, `_comments`, `_comment`, `notes`, `people_context`);
  `src/cairn/web/routes/attachments.py` (`section_context`, `_answer`, `view`);
  `src/cairn/web/routes/fields.py` (`pick`); `src/cairn/web/routes/projects.py` (`_form`).
  Templates: `components/task_detail.html:15-18`, `detail_title.html`, `done_button.html`,
  `notes.html`, `task_people.html`, `team_field.html`, `task_homes.html`, `check.html`,
  `blocked_confirm.html`, `task_dependencies.html`, `comment.html`, `task_comments.html`,
  `attachments.html`, `attachments/viewer.html`, `projects/form.html`, `fields/picker.html`.
- Tests: `tests/test_row_rights.py` (`PANE`, `statements`, `unsettled_asks`),
  `tests/test_row_html.py` (goldens), `tests/test_editing.py` (route walk).
- Measurements (untracked, in the worktree): `.local/pane-rights-before-render/probe.py` (run line
  in its docstring; base run in `base-bf6a7e8/`, `counts.json` and `html/`) and
  `asks_plugin.py` (the suite's unsettled asks by handler, `asks-bf6a7e8.json`).
