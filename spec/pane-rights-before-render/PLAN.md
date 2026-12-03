# PLAN — Settle the pane's editing rights before rendering

> **Status:** Draft for review · **Last updated:** 2026-12-03
> **Authoritative technical design.** The *how*. Vision/contract is [`GOAL.md`](GOAL.md);
> the phased executable roadmap is [`TECH.md`](TECH.md). Lean plan (`appetite: small`, research
> skipped by the foreman's brief): no `research/`. Every design element traces to a GOAL R-ID.

## 1. Summary

Every handler that renders an edit control settles its answers with the one call the list
pages already use, `http.settle`, widened so that each keyword is an editing action
(`task=[…]`, `assign=[…]`, `comment_edit=[…]`, …). The pane settles in `pane_context`, so the
eighteen handlers that draw it (`task_view` and every write answered through `redraw`) are
covered at one site; the comment, notes, people, attachment, picker and project-form helpers
each settle what their template draws. Then both template globals become pure lookups that
raise `http.Unsettled` on an answer nobody settled. The rule, `cairn.db.editing`, is untouched
except its docstring.

## 2. Design

**`src/cairn/web/http.py`.**

- `settle(request, *, task=(), **asked)`: each keyword names an `editing.Action` and the ids
  its controls are drawn for. `task` also settles those tasks' blockers, as `tasks` did. The
  loop is the existing one, run over `(("task", tasks), *asked.items())`: `editing.Action(name)`
  (an unknown keyword raises), `can_edit_many`, `answers[(action.value, target)] = target in
  allowed`. So the shape `test_only_the_rule_decides_who_may_edit` pins stays as it is. The
  three old keywords are renamed to their actions (`tasks` → `task`, `fields` → `field`,
  `project=id` → `project=[id]`) at the five existing callers (`mine.py`, `teams.py`,
  `people.py`, `projects.py`, `views.py`). One name per action means an attachment's target
  settles as `settle(request, **{target.kind: [target.id]})`, its kind being the action.
- `can_edit(context, target, action)` and `blockers(context, task_id)` read
  `request.scope`'s answers and nothing else. A miss raises `Unsettled(LookupError)`, whose
  message names the global, the target and the action, and says to settle it in the handler
  (`http.settle(request, <action>=[...])`). No user on the request still answers False, or
  no blockers, as before.
- The scope key gets a name, `ANSWERS = "cairn.can_edit"`, beside `BLOCKERS`.

**Where each surface settles** (one call each, after the handler's own reads):

| Site | What it settles | Handlers covered |
|---|---|---|
| `routes/tasks.py` `pane_context(request, conn, task, …)` (was `conn, me, …`) | `task` = the task and its subtasks; `assign`, `trash`, `restore`, `comment` = the task; `comment_edit` = its comments; `project` = its visible homes, none for a subtask (`task_homes.html` asks only `not parent`) | `task_view`, `redraw` (17 writes) |
| `tasks.py` `_comments(request, …)` | `comment` = the task, `comment_edit` = its comments | add, edit, delete a comment |
| `tasks.py` `_comment(request, …)` | `comment_edit` = the comment, unless it is drawn as its editor | `GET /c/<id>`, its editor, an edit sent back |
| `tasks.py` `_notes(request, task, editing=…)` (new, from two inline `fragment` calls) | `task` | notes read, edited, saved |
| `tasks.py` `_people(request, conn, task)` (new, from two inline calls) | `task`, `assign` | a person set or removed |
| `routes/attachments.py` `_section(request, conn, target)` (new, wraps `attached.section_context`) | the target's kind = its id | task list, project sheet, a project's change, rename |
| `attachments.py` `view` | the item's target's kind = its id | the viewer, sheet and page |
| `routes/fields.py` `pick` | `field` = the field, for a select (its foot edits the field) | the picker |
| `routes/projects.py` `_form` | `visibility` = the project, when it is an existing project's | settings, settings sent back |

**Docs (R9).** `AGENTS.md` § Invariants 2: every template reads answers its handler settled
with `http.settle`, and an unsettled one fails the render; the "other templates ask as they
render" sentence goes. `cairn.db.editing`'s module docstring, last paragraph, says the same
(docstring only). `http.py`'s docstrings say it already (above).

**Tests.** `tests/test_row_rights.py` loses `PANE`, `ROW` and `is_the_panes` (the pane's
allowance), so its golden-case test now covers the golden cases that draw a pane. It gains:

- `SURFACES`: 31 requests in the `matrix` world, each surface of the table above with the
  viewers the rule answers apart, `GET /c/<id>` included. Each one runs under the existing
  `unsettled_asks`, `statements` and `test_row_html.answers_used` watchers. It asserts no
  unsettled ask, no rights or blockers statement while rendering, and that every answer used
  is `editing.can_edit`'s;
- `test_a_pane_spends_the_same_statements_for_2_subtasks_and_20`: rights and blocker
  statements equal for 2 and 20 subtask lines;
- `test_an_answer_nobody_settled_fails_and_reads_nothing`: both globals raise a `LookupError`
  that names the call and says "settle", on a request that carries no database. A global that
  tried to read would fail differently. A settled answer is returned as settled.

### Design fit

- **Seam:** `http.settle` and the request's answers, the path the list pages already take.
- **Adds:** nothing new to hold: "a handler settles what its templates ask" becomes true of
  every handler, and the globals become lookups. `Unsettled` is the error that rule raises.
- **Cost:** about +60 production lines net under `src/`, mostly docstrings and the four small
  helpers (prototype: +139 −79). Tests and spec apart.
- **Case analyses:** three settle calls mirror a condition their template tests on context
  the handler itself sets: a subtask's pane draws no home controls; a comment's editor draws
  no edit control; a picker draws the field's foot only for a select. The by-construction
  alternative, settling unconditionally, is simpler by one expression each. It is rejected
  because it spends statements the base doesn't on surfaces that draw no such control (R3).
  It's a deviation row below. The form's `if project` is not a new branch: it is the form's
  own "existing project" test (`editing` in `projects/form.html`).
- **Deleted:** the globals' read-through fallback, the pane allowance in
  `tests/test_row_rights.py`, and the two copies each of the notes and people fragment
  calls.

### Requirement → design map

| R-ID | Design element(s) that satisfy it |
|------|-----------------------------------|
| R1 | Every site in the table settles before rendering; the globals read only (P2). Probe gate `no-rights-in-render`; `SURFACES` test |
| R2 | `pane_context` settles `task` for the task and all subtasks in one `can_edit_many` (set form), and their blockers in one statement. Probe gate `subtasks-flat`; the 2-vs-20 test |
| R3 | Settle exactly what each template can draw (the three mirrored conditions). Probe gate `rights-no-more` |
| R4 | Lookup-only `can_edit` and `blockers`, `Unsettled` (P2); unit test; census rerun empty |
| R5 | Answers come from `can_edit_many`, which `test_the_set_form_answers_as_the_rule_did` pins; `SURFACES` checks each answer used against `editing.can_edit` |
| R6 | Probe gate `html` against the merge-base; `tests/test_row_html.py` goldens unchanged |
| R7 | `settle` keeps the pinned AST shape; no route's `editing.require` changes; existing tests |
| R8 | `SURFACES` (31 requests, `GET /c/<id>` included) and the golden cases, with no template exempt |
| R9 | `AGENTS.md` § Invariants 2, `cairn.db.editing` and `cairn.web.http` docstrings (P2) |

## 3. Invariant gate (AGENTS.md constitution check)

Walked before the design and again after it: § Invariants 1 (Visibility), 2 (Editing), the
high-blast-radius list, and § 8 (the interface) for the HTML.

- **§ 1 Visibility.** No read path changes: every handler still checks visibility first. An
  answer settled for a target the viewer can't see is the rule's False, so nothing leaks.
- **§ 2 Editing, one rule.** Every answer is `can_edit_many`'s, which is the rule's set form
  (`_answer` per target for non-task actions). No template, handler or module decides by
  hand, and the request's answers are written only in `http.py`. Each unsafe route's
  `editing.require` stays (non-goal).
- **§ 2 Templates draw from the same rule.** Unchanged answers; the HTML is checked byte for
  byte (R6).
- **High-blast-radius paths:** `src/cairn/web/http.py` changes (the globals and `settle`);
  `src/cairn/db/editing.py` changes by docstring only. No code moves out of a listed file.
  Trigger 2 would run research; the foreman's brief skipped it, so this plan pins the
  contracts by test instead: the set form's answers, the AST shape, the goldens, and the probe.
- **§ 8 The interface.** No template changes; the probe and the goldens show it.

### Deviation justifications

| Deviation | Why needed | Simpler alternative rejected because |
|-----------|-----------|--------------------------------------|
| Three settle calls mirror a template condition (subtask homes, comment editor, select picker) | R3: no surface spends more rights statements than the base | Settling unconditionally adds one to two statements on surfaces that draw no such control, against R3 |
| `settle`'s three keywords are renamed to their action names at five callers | One name per action lets the attachments sites settle by the target's kind, and leaves one keyword vocabulary instead of two | Keeping `tasks`/`project`/`fields` beside new action-named keywords would give `settle` two spellings for the same action, and a single `project` can't carry a task's several homes |

## 4. Rabbit holes (resolved)

- **Which handlers render an asking template?** Settled two ways. The census plugin over the
  suite found 32 handlers. A static closure of `include`/`extends` from every template that
  calls a global, matched to the literal template names in `routes/`, found the same sites
  plus `GET /c/<id>` and the attachment page load, which the suite never drew. Every
  `fragment` call in `routes/` names its template literally.
- **Do the handlers' own asks count against R3?** They are what the base spends too (`require`,
  `view_only`, `_places`); the plan leaves them, and the probe's `rights` total covers them.
- **Does `PYTHONPATH` really put the base's `src/` first for the probe gate?** Yes: the probe
  records the `cairn` it imported, and the gate checks it (`base-source`).
- **Prototype dry run.** The prototype was built in `$WT` from this design. Before the code,
  the drafted tests went red on `53e6290` for the reasons stated:
  - 44 failures: every `SURFACES` case and the eleven golden cases that draw a pane, each
    from its unsettled asks;
  - the subtask test at `14 != 32` rights statements;
  - the unsettled-answer test: `AttributeError` from the global reaching for a database.

  With the code they went green, and the probe gate printed every `ok`. The prototype's diff
  is kept untracked at `.local/pane-rights-before-render/prototype.patch`. The full suite passed
  on it (5262 tests, 250 s), with both globals already strict.
- **Adversarial pass** (self-run; Step 5). Attacks on the gates, and what each found:
  - **A settle that stores True for everything:** passes the no-statement checks. It is
    caught by `SURFACES`' `assert_the_rules` (oz, the view-only outsider) and by the probe's
    HTML (vic). Mutant planned in P1.
  - **A handler that forgets to settle while the globals still fall back** (P1 alone): it is
    caught by `unsettled_asks` and the in-render statement check. Mutant planned in P1.
  - **A strict global that answers False on a miss instead of raising:** it is caught by the
    unit test's `pytest.raises`, and by the probe's HTML (controls vanish). Mutant planned
    in P2.
  - **Surfaces neither the suite nor the probe draws:**
    - a subtask's pane is drawn by `pane-subtask.asa`;
    - a person or team picker settles nothing and its template asks nothing;
    - the new-project form asks nothing (`not editing`).

    The census rerun in P2 and the static closure above leave no other site.
  - **The probe gate could compare a stale base:** it derives the base at run time from
    `git merge-base HEAD origin/main` (or `GATE_BASE`) and exports it fresh. It also checks
    that both runs imported the intended `cairn` and that the base asks while rendering, so
    it can't pass vacuously.
  - **A test that accepts a 500** would hide an `Unsettled` from the suite. The census rerun
    (P2 gate) catches that, because it records the ask before the global raises.

## 5. Risks & open questions

- **A reachable surface no test draws** would answer 500 in production under Q1 A. Mitigation:
  `SURFACES` covers every site in the table, the static closure found no other, and the P2
  census is empty.
- **The census in the gate** costs one suite run with the plugin. P2's gate runs the suite
  once, with the plugin on, instead of the plain suite. Recommendation for after landing: the
  raising globals replace it, since any ask they miss fails the test that draws it. The census
  only adds coverage of a test that tolerates a 500, and the PR can record its empty result.
- **Seeds:** none expected.

## 6. Verification strategy

- **P1:** `ruff`, the full suite, then `verify/pane_gate.py` (probe on the merge-base against
  the tree: statuses, no rights or blockers in render, rights no more, flat in subtasks,
  HTML byte for byte). Mutants: settle-all-True, and a dropped pane settle.
- **P2:** `ruff`, the full suite once with `verify/asks_plugin.py` (the census) and its output
  checked empty, the probe gate, then the browser smoke alone under the shared lock. Mutant:
  the strict global answering False.
- **What no gate sees:** nothing visual changes. A human glance at a pane in the dev server is
  optional; the byte-for-byte HTML stands in for it.
