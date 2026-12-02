# 04 — Tests and the browser smoke: how to build them, what they cost

Read-only research on `main` (63cb502), `feature/list-sort` (plan only, aca1e0a) and
`refactor/rights-before-render` (P1 at a5cff89; its P2 test module was staged, not committed,
when this was written). Nothing here was run: no pytest, no smoke.

## 1. The harness a grouping module reuses

Every test gets a fresh data directory and app (`tests/conftest.py`): `settings` (:26), `db`
(:31), `client` (:38, a Litestar `TestClient` on 127.0.0.1:8000), the autouse rate-limit reset
(:45), `Browser` with CSRF on writes and `sign_in` (:59, :79), `browser` (:84).
`tests/samples.py` holds only attachment bytes; nothing for this cycle.

| Need | Helper | Where |
|---|---|---|
| Four made-up people, Ada an admin | `people` fixture | `tests/test_editing.py:37` |
| Two sections, a select (Stage, one option), a text column, two teams, an owned and an unowned task | `world` fixture | `tests/test_editing.py:56` |
| Sign in by username | `sign_in`, `PASSWORD`, `HTMX` | `tests/test_projects.py:46`, `:14`, `:15` |
| Project, editor, task in a section | `make_project`, `make_editor`, `make_task` | `tests/test_projects.py:51`, `:58`, `:70` |
| Team with members | `make_team` | `tests/test_teams.py:46` |
| Field through the "+" dialog (`options="A\nB"`, kind `person`) | `add_field`, `option_ids`, `value_of`, `set_value` | `tests/test_fields.py:38`, `:52`, `:56`, `:60` |
| `/api/v1` as a person | `api_for` | `tests/test_editing.py:95` |
| MCP as a person; a tool error's text | `session_for`, `Session.refusal` | `tests/test_mcp.py:121`, `:107` |
| Nothing changed; nothing but the key stamp changed | `snapshot`, `unchanged` | `tests/test_editing.py:90`, `tests/test_mcp.py:126` |
| A task's history (field, via API, after) | `history` | `tests/test_mcp.py:131` |
| Edit affordances in a fragment (add-task, grip, sortable) | `edit_controls`, `main_part` | `tests/test_editing.py:107`, `:127` |
| An out-of-band swap is present | `oob` | `tests/test_projects.py:77` |
| The route walk and its allow-lists | `ALLOWED`, `ANYONE_WHO_SEES`, `test_every_write_route_asks_can_edit` | `tests/test_editing.py:694`, `:708`, `:731` |

Seeds go through `db.write()` (`sections.create`, `fields.create`/`add_option`/`add_column`/
`set_value`, `tasks.update(conn, id, {"assignee_id", "team_id"})`, `tasks.move`) except where the
route is under test; fixtures are borrowed by assignment (`people = test_editing.people`, as
`test_mcp.py` does). `list-sort`'s `cairn.db.views` (`set_own`, `reset`, `set_default`) and its
test modules don't exist yet: read their landed names after the rebase.

## 2. No upgrade test is needed

`list-sort`'s PLAN § Extension says this cycle adds keys (`group` in `VIEW_KEYS`;
`section_folds`, `group_folds` as list state) to its two tables, with no migration. So there is
no upgrade fixture to build. Two cheap guards instead:

- In the phase verify, no file under `src/cairn/db/migrations/` changes on the branch. The
  gate needs `$( )`, so set it with `set_phase.py --verify-file`.
- One test: a project with no `group` row renders and lists ungrouped, the same rows in the same
  order as before, for the owner and for someone else.

Old browser folds (`cairn:folded` in `localStorage`, `cairn.js` around line 352) are not carried
(GOAL non-goal). Pin that it is ignored, not that it is migrated: in the smoke, seed the stale key
with `context.add_init_script` and check the section draws open.

The row goldens (`tests/golden/rows/`) draw the fold toggle and the view control, so moving
folds to the server means one deliberate `CAIRN_GOLDEN=write` rewrite, its expected changes named
in the commit body (as `list-sort` P2 plans); any other golden change is a finding.

## 3. R14: reuse the rights spy

`rights-before-render` P2 brings `tests/test_row_rights.py` with:

- `statements(database, monkeypatch)`, a context manager: a SQLite trace callback on the
  writer, every reader and readers opened later. It yields `Statement(sql, rights,
  templates)`, and `rights` is true when a `cairn/db/editing.py` frame is on the stack.
- `more_rows(db, w, "project", start, stop)` and the `counted` fixture: a project with
  sections A, B and loose tasks, owned by the Crew or by no one, assigned to Ivy, Venue values,
  Stage as a column.
- `unsettled_asks(client)`: every template ask for a key the handler didn't settle.

Its probe on that page (Ted, an editor through a team): 6 rights and 15 statements in total,
at both N = 2 and N = 40.

Import `statements` (and `more_rows`, aliasing `world` and `counted` the `test_mcp.py` way); don't
copy the spy. R14 test: same project, same N, one render unmeasured first, then rights counted
ungrouped and grouped by owning team, assignee, Stage, a person field and a team field. Assert
`rights_grouped == rights_ungrouped >= 1`. Equal is stricter than the GOAL's "no more" and is
what a settled-once design gives. Add a second assert that grouped totals don't grow from N = 2
to N = 40 while the number of lanes grows. That catches a per-lane "may set this value" ask,
which a fixed-lane fixture would miss. Run it as an editor (lane add rows count) and as a
view-only person. Grouped totals may exceed ungrouped by a constant (the view read).
`unsettled_asks` over the grouped page covers the lanes' add rows.

## 4. The browser smoke

**Shape.** `tests/browser/smoke.py` runs steps 1–13 on 8791 (8792 restored, 8793 phone); each
prints `PASS n reason (t s)`, and the first failure skips the rest and shoots `NN-FAILED-*`.
Step 10 is the model for a self-contained step: `tests/browser/step10.py` exports `seed(data)`,
`serve(data, port)` (`python -m cairn serve --host 127.0.0.1`, polled on `/healthz`),
`phone(browser, base, **opts)`, `no_sideways`, `sign_in`, `shoot`, `task_row` and a `main()`;
`smoke.step10` (smoke.py:733) runs it on its own data dir under `redirect_stdout` and turns its
`ok` lines into the reason. Dark is `new_context(color_scheme="dark")`; desktop is `DESK`
1440 × 960. `list-sort` plans step 14, `tests/browser/sorting.py` on 8794.

**Proposed step 15**, `tests/browser/grouping.py` on 127.0.0.1:8795, its own data dir. Seed:
two sections and loose tasks; a Stage select with three options in a known order, one option
used in both sections; tasks with no value; Ada an editor, Bo another person, Cy view-only. A
long option name. Named checks:

```text
desktop 1440x960, Ada
  group-by-select      pick Stage in the view control; label "Manual order · Grouped by Stage"
  lanes-and-counts     per section: lane headers in option order, "No value" last, each
                       count == its rows; no empty lane; an empty section has one bare add row
  fold-lane-section    fold one lane in section A (same value in B stays open), fold section B
  reload-keeps-folds   reload: same folds, drawn folded by the server (check before JS settles)
  same-person-elsewhere  a second context signed in as Ada sees both folds (R5)
  others-unchanged     Bo's context: nothing folded
  stale-local-folds    a context with an old cairn:folded entry: the section is open
  add-in-lane          add a task in A/"Review": it lands in that lane, its Stage cell reads
                       Review; under "No value" the cell is empty
  drag-in-lane         drag a row within its lane; reload keeps the order
  drag-across-sections drag into the "Review" lane of section B; reload: section changed,
                       value unchanged
  no-foreign-drop      for every .rows[data-sortable-tasks]:
                       Sortable.get(el).option('group').name is shared exactly by the
                       same value's lanes and differs between values
  view-only            Cy: headers, counts, folds work; zero add rows, zero grips
phone 375x812 touch, Ada
  phone-lanes          lane toggle bounding_box height >= 44; pill, name and count share one
                       line (same top within 2px); long name truncated (scrollWidth >
                       clientWidth on the name); no_sideways()
shots (--shots)        group-desk-light, group-desk-dark, group-phone-light, group-phone-dark:
                       a sectioned, grouped list for the PR
```

Sortable 1.15.7 normalises `group` into an object, so read `option('group').name`. A shared
name per value is how a same-value drop would cross sections, so the check tests the design. A
real drop uses Sortable's native HTML5 drag: `mouse.down` on `.task-row__grip`, several
`mouse.move` steps, `mouse.up` (as step 12 drags the pane), waiting on the `/t/<id>/move`
response.

**Cost.** Build-host smoke runs on 2026-12-01 (three logs): steps 1–13 take about 50 s (step 10,
the closest analogue with its own seed, server and three contexts, 10.7 s; step 11 8.2 s; step 12
8.7 s). `list-sort` cites CI at about 68 s of steps in a 6 min 45 s job (15 min timeout), about
1.35× the build host. Step 15 has four or five contexts, about 15 navigations, two drags and four
shots: about **12–18 s** on the host, **16–25 s** in CI. With step 14, the smoke goes from about 50
to 75–85 s (host) and the job stays well under its timeout.

## 5. Can it run in a sandbox?

It binds 127.0.0.1 ports and launches headless Chromium (`playwright install --only-shell`). The
logs above show it passing on the build host. `list-sort`'s planning sandbox saw step 1 time out
waiting for the sign-in page, with no step passing. Treat the smoke as runnable at build time
(outside the planning sandbox) and in CI only. The standalone `python -m tests.browser.grouping`
is the quick loop for the build.

## 6. pytest cost

Build-host logs: 224 tests in 31–33 s (base), 260 in 37.8 s and 304 in 44.4 s
(rights-before-render P1 and P2): about **0.13–0.15 s per added test**, golden and N = 40
renders included (the `client` fixture alone is ~0.08 s). After `list-sort`'s ~40 (+4–6 s) the
base is ~49–50 s; 50–70 new tests add **~7–11 s** (MCP calls, each an `asyncio.run` and a
FastMCP session, at the top of the range), so ~57–62 s. CI's pytest job times out at 10 min.

## Recommendations

1. Two modules, as `list-sort` does. `tests/test_list_groups.py` covers the order, the API and
   the MCP (R1–R4, R9–R11), driven by `/api/v1` and `list_tasks`. `tests/test_group_view.py`
   covers the page, add rows, folds, drag routes and view-only (R5–R8, R12, R14). Seed from
   `test_editing.world` plus a person and a multi-select column.
2. R14 imports `statements` from `tests/test_row_rights.py`: equal rights grouped and ungrouped,
   and flat totals from N = 2 to N = 40 with more lanes.
3. The fold routes are personal: they join `ALLOWED` in `test_editing.py` and the walk's form,
   as `list-sort`'s view routes do.
4. Step 15 on 8795; `smoke.py`'s docstring and step list and `AGENTS.md` § Commands (steps
   1–15, ports 8791–8795) in the same commit.
5. No upgrade test: the migrations-untouched gate and the stale-`localStorage` check.

## Open questions

- **R14: assert equal or ≤?** Recommended: equal rights counts (stricter, and what settling
  once gives), plus the N-growth check.
- **Gate a real drag, or the group names only?** Recommended: both. If the real drag is flaky
  after two tries in the build, keep the group-name check plus pytest on `/t/<id>/move` with a
  lane, and log the friction.
- **Where the R14 test lives:** its own module, or a grouped case in `test_row_rights.py`'s
  `PAGES`? Recommended: this cycle's module, importing the spy, so `rights-before-render`'s
  file stays as it landed.
- **Golden rewrite scope:** the fold toggle's markup changes on every project-list golden.
  Recommended: rewrite once in the phase that moves folds, with the expected diff named in
  the commit body.
