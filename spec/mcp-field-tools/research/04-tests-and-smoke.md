# Research 04 — tests and the smoke for mcp-field-tools

Read on `feature/mcp-field-tools` (a709690) and `fix/field-library-activity` (3128611). This
worktree is **not yet based on** the cycle-1 branch (`git merge-base --is-ancestor` fails), so any
test that reads `field_activity` is red for the wrong reason until the rebase lands.

## 1. Fixtures and helpers to reuse

- `tests/conftest.py:25-42`: `settings`, `db`, `client` (Litestar `TestClient` on
  127.0.0.1:8000); `:45` resets every rate limit, `limits.MCP` included; `:59-85` the `Browser`
  (CSRF, `htmx=True`).
- `tests/test_editing.py:36-53` `people` (Ada admin, Bo, Cy, Di at example.org); `:55-87` `world`:
  Ada's public `conference` with sections, `venue` (text) and `stage` (single select, one option
  `draft`, sky) as columns, `owned` (Bo's team) and `stray` tasks, teams `committee` and
  `volunteers`. `:90` `snapshot` (full `iterdump`); `:95-104` `api_for(client, browser, user)` →
  `call(method, url, body)` with a minted key exchanged for a bearer token.
- `tests/test_api.py:45-63`: `mint` (key from `/settings/keys`), `exchange`, `bearer`; `:66`
  `bo_api`. Errors read as `answer.json()["error"]`.
- `tests/test_mcp.py:56-110`: `Bridge` (httpx2 transport over the `TestClient`, nothing on a port)
  and `Session`: `call(tool, **args)` returns `.data`; `refusal(tool, **args)` asserts a
  `ToolError` and returns its text. `:121` `session_for`; `:126` `unchanged(db)` (snapshot minus
  `api_key`, whose `last_used_at` every MCP call stamps); `:131` `history(db, task)` →
  `(field, via_api, after)`. Tools are read with `session.run(lambda s: s.list_tools())` (`:192`).
  `fastmcp` 4.2.6: `Tool.annotations` is on each listed tool and the server's instructions are
  `session.initialize_result.instructions`, so R9 can be tested in process.
- `tests/test_fields.py:38` `add_field(browser, project, name, kind, **extra)` (web "+" dialog),
  `:52` `option_ids(db, field)` → `{label: id}`, archived included.
- Cycle 1 `tests/test_field_activity.py:29` imports `db, people, world` from `test_editing`
  (`# ruff: noqa: F811`); `:247` `entries(db, field)` reads `field_activity` as
  `(option_id, what, before, after)`, `:258` `counts(db)` counts `field_activity`, `field`,
  `activity`. Neither reads `via_api`; R4 needs its own select of `via_api`. `activity.of_field`
  (`src/cairn/db/activity.py:183` there) answers newest first.
- MCP error mapping (`src/cairn/web/mcp.py:131-152`): NotFound → "not found", PermissionDenied →
  its sentence, `Invalid` → its text, msgspec → `_invalid`. **There is no 409 mapping**; with
  `mask_error_details=True` an unmapped exception reaches the client as a generic error, so R8's
  "names the existing id" would be lost on the MCP. A test must pin it.

**Adapter.** A `surface` fixture with `params=["api", "mcp"]` returning a factory
`as_(username)` → an object with `create_field(**body)`, `add_field(project_id, field_id)`,
`list_fields(project_id=None)`, `update_task(task_id, fields)`, each answering
`Answer(ok, data, error, status)`. API: `api_for` + the route; MCP: `session_for` + `Session.call`,
catching `ToolError` into `error` (`status=None`). Assert `error` text on both (the MCP carries the
API's sentences), `status` only when `surface == "api"`. Put it and the cycle's tests in a new
**`tests/test_field_tools.py`**, importing `people`/`world`/`db` as cycle 1 does; leave existing
files to the pins below. Add a `fields_world` fixture on top of `world` with a number (places,
unit), date, multi select (options incl. a duplicated label via `fields.add_option`, an archived
one) and person column, plus a private project of Ada's with a field only it shows (R6 not-found).

→ New file, one parametrised adapter; every R-ID test runs twice.

## 2. Route walks and tool pins

- `tests/test_editing.py:731-851` `test_every_write_route_asks_can_edit` walks
  `client.app.routes` handlers for non-GET methods (`:812`) as Bo (no editor of `conference`).
  Each `/api/` route **must** have a body in `bodies` (`:792-808`) or the walk fails with "give
  this test a body for it" (`:826`); path params must be in `values` (`:820`; `project_id`,
  `field_id` are there). It asserts `can_edit` was asked from an AnyIO worker thread (`:830`),
  then 403 and an unchanged snapshot and `data_version`. So both new unsafe routes go **red until
  added**, which is right: add
  `("POST", "/api/v1/fields"): {"project_id": w.conference, "name": "x", "type": "text"}` and
  `("POST", "/api/v1/projects/{project_id:int}/fields"): {"field_id": w.venue}`.
  Two implementation constraints the walk enforces: register with `cairn.web.http`'s decorators
  (`threaded`, `src/cairn/web/http.py:43-55`) so the check runs in a worker thread; and in
  `add_field_to_project` ask the rule **before** the "already shown → no-op" branch (`w.venue` is
  already a column; a no-op 200 would fail the walk's 403).
- `tests/test_mcp.py:524-530` only asserts `/mcp` has no handlers the walk can see: unchanged.
  MCP write tools are walked by `test_refusals_carry_the_rule` (`:444`); add `create_field` and
  `add_field_to_project` refusals for Bo there or in the new file.
- Tool-count pins: `tests/test_mcp.py:30-43` `TOOLS` (twelve), asserted at `:193`; smoke
  `tests/browser/smoke.py:1273` `len(seen["tools"]) == 12`. Both go red with three new tools;
  update to fifteen. No test pins annotations or `INSTRUCTIONS` today.

→ Two `bodies` entries, `TOOLS` +3, smoke 12 → 15; nothing else in the walks.

## 3. Existing pins on `PATCH /api/v1/tasks/{id}` `fields`

Schema: `TaskChanges.fields: dict[int, Any]` (`src/cairn/web/api/schemas.py:45`); setter
`_set_values` (`src/cairn/web/api/write.py:145-158`). **No test pins** a non-integer key → 400 or
the "isn't one of this task's fields" sentence (`write.py:154`). Callers that must keep passing:
`tests/test_editing.py:216` (`{str(w.venue): "Hall B"}`, asserts `fields["Venue"]`),
`tests/test_api.py:516,523` (`{"fields": {}}` → 200, completion logged once), `smoke.py:889`
(`{str(room): "Hall D"}`). All send ids as strings, so they hold if a digit-only key resolves as an
id first. Nothing breaks; the PLAN should still rule a digit-only *name* (e.g. a field called
"2026") and pin it.

→ No breakage; add a test that ids-as-strings still work and one for the id/name precedence.

## 4. Smoke step 13

`tests/browser/smoke.py:1221-1312`. Mara (admin) mints "Smoke MCP" in `/settings`, reads
`#new-key-id`/`#new-key-secret`, shoots **`13-mcp-key`**; a raw POST with a wrong secret → 401.
`self.mcp(credential, work)` runs FastMCP's `Client(StreamableHttpTransport(base/mcp))` in a
thread pool (Playwright holds the loop). Calls: `list_tools`, `my_tasks`, `create_task` (BADGES on
the public project, assigned to Mara), `my_tasks`, `complete_task`, `my_tasks`, `get_task(999999)`
with `raise_on_error=False` → `(True, "not found")`. Asserts tool count, the made task, My Tasks
before/after, `last_used_at` stamped; then `/t/{id}` history lines all "via API", shoots
**`13-mcp-history`**. CI (run 46735872549, main, 2026-12-01): step 13 **1.1 s**; step 4 11.5 s;
smoke job 6m45s wall.

Reusable state: step 4 (`:461-525`) adds all seven types to `Spring Colloquium` through the "+"
dialog, so Mara's library holds Room, Budget, Decide by, Meeting, Stage (Draft/Review/Final),
Tags, Reviewer (`self.ids["field:<name>"]`). Step 12 (`:1001`) makes the public `Speaker travel`
project (`self.ids["travel"]`) with no columns and its task `Book the trains`; Bo sees it but
doesn't edit it. Bo's key is `self.key` (`:594`, re-minted `:669`).

Proposed extension (same `work`, ~10 more calls, est. +2-3 s):
1. `create_field(project_id=travel, name="Booking", type="single_select",
   options=["Pending", {"label": "Booked", "colour": "mint"}])` → options in order, colours
   `sky` (first wheel colour) and `mint`.
2. `create_field(project_id=travel, name="  stage ", type="text")` → refused, message contains
   `str(self.ids["field:Stage"])` (R8 against step 4's field).
3. `add_field_to_project(project_id=travel, field_id=field:Room)` → fields `[Booking, Room]`;
   again → same answer (no-op).
4. `update_task(task_id=trains, fields={"Booking": "Booked", "Room": "Platform 4"})`, then
   `fields={str(booking_id): "Pending"}` and back to `"Booked"` by label.
5. `list_fields()` contains Booking and Stage; `list_fields(project_id=travel)` is
   `[Booking, Room]` in order with option ids, labels, colours.
6. With Bo's `self.key`: `create_field` on travel → the editors' sentence (403 path).
7. Browser: `/p/{travel}` shows `.list__col-name` "Booking" then "Room"; Booking cell of
   `Book the trains` holds `span.pill.c-mint` "Booked" (`components/field_value.html:19`); shoot
   **`13-mcp-fields`**. API `GET /tasks/{trains}` shows `fields` Booking/Room; `peek` the
   `activity` rows `field:<id>` for the task are all `via_api = 1`, and `field_activity` holds
   Booking's created rows with `via_api = 1`.
Viewports: desktop `DESK` 1440×960 (`:56`); phone is step 10 (own server, port 8793) and step 12's
sheet. This cycle draws no UI, so no phone shot is needed.

→ Extend step 13 on `Speaker travel`; reuse step 4's library for R5 and R8.

## 5. Timing

`uv run pytest -p no:cacheprovider tests/test_mcp.py tests/test_api.py tests/test_fields.py`
(37 functions, 51 items; 4.7 + 1.6 + 1.9 s summed setup+call+teardown):

| file | items | mean | top |
|---|---|---|---|
| `test_api.py` | 32 | ~0.15 s | `test_create_validation` 9 cases 1.31 s; `test_patch_validation` 7 cases 0.86 s |
| `test_mcp.py` | 9 | 0.18 s | `test_writes_as_the_owner…` 0.31, `test_reads` 0.28, `…needs_a_live_key` 0.24 |
| `test_fields.py` | 10 | 0.19 s | `test_values_follow_visibility` 0.24 |

Setup (client, people with password hashes, `world`, key mint) is ~0.12-0.15 s per item; an MCP
call (fresh client session, initialize + call) is ~10-15 ms (`test_reads` makes ~20 in 0.2 s).
Estimate: 25 tests × 2 surfaces ≈ 50 items ≈ **8-12 s** serial. The suite runs unsharded in CI
(`uv run pytest`, "Lint and tests" 1m45s wall); well inside the 15-minute envelope.

## Recommendations for PLAN

1. New `tests/test_field_tools.py`: a parametrised `surface` adapter (api, mcp) over `api_for` and
   `Session`, one test per R-ID, plus `fields_world` with every type, a duplicated and an
   archived label, and a private project.
2. Red pins elsewhere: `test_editing.py` `bodies` +2 (POST `/api/v1/fields`, POST
   `/api/v1/projects/{id}/fields`); `test_mcp.py` `TOOLS` +3; `smoke.py:1273` 12 → 15.
3. Implementation constraints from tests: `cairn.web.http` decorators; rule before the no-op in
   add; a 409 exception the MCP wrapper maps to a `ToolError` that keeps the existing id.
4. R2/R6 atomicity: assert `unchanged(db)` and `field_activity` counts on both surfaces.
5. R9: assert annotations (`destructiveHint` False on create/add, `readOnlyHint` on list),
   argument descriptions in `list_tools`, and "field" in `initialize_result.instructions`.
6. Rule and pin digit-only key precedence (id before name); keep ids-as-strings green.
7. Extend smoke step 13 as in § 4 with screenshot `13-mcp-fields`; rebase onto
   `fix/field-library-activity` before writing R4 tests.
