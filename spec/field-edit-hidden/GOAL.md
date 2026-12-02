# GOAL — A field you can't reach answers as missing, on every route

> **Origin spec.** The *what* and *why*, the locked contract `code-review` grades against.
> The *how* lives in [`PLAN.md`](PLAN.md) and [`TECH.md`](TECH.md) (written by `code-plan`).

- **slug:** field-edit-hidden
- **kind:** fix
- **appetite:** small

## Problem

§ Invariants § 1 says what someone can't see answers as missing: 404, never 403, and that covers
ids inside a request as well as the path. The shared field library is reached by id, through the
field's dialog (`/f/{id}…`), the option routes under it (`/o/{id}…`), `/api/v1` and the MCP's
field tools. This cycle hardens all of them to that rule, one route at a time, and pins the
ones that already keep it, so a route added later can't drift from it. Detail is in the security
lane's seed (`.security/`, gitignored).

Here and below, a field **outside a person's library** is one they didn't make and that no
project they can see shows, as `docs/api.md` defines the library (`GET /fields`).

## Outcome / vision

Every field-library route answers a field the person can't reach exactly as it answers a field
that doesn't exist, on the web, through `/api/v1` and through the MCP. Someone probing ids learns
nothing from the answers. The routes that already answer alike stay that way, now held there by
tests, and someone who can reach a field keeps today's answers.

## Acceptance criteria (the contract)

- **R1** — WHEN a person requests a field's dialog, saves a field or adds an option to it
  (`GET /f/{id}/edit`, `POST /f/{id}`, `POST /f/{id}/options`) for a field outside their library,
  Cairn SHALL answer with the same status and body as for a field id that doesn't exist, on a
  direct load and on an htmx request alike.
- **R2** — WHEN a person renames, recolours, archives, restores or moves an option
  (`POST /o/{id}`, `POST /o/{id}/archive`, `POST /o/{id}/move`) of a field outside their library,
  Cairn SHALL answer with the same status and body as for an option id that doesn't exist.
- **R3** — IF a request in R1 or R2 carries a change, THEN the field, its options and the field
  library's activity log SHALL read the same after it as before.
- **R4** — WHEN a person requests a route in R1 or R2 for a field in their library, Cairn SHALL
  answer as it does on `main` today: the dialog or the save for someone who may change the field,
  and the refusal naming the rule (403) for someone who may not.
- **R5** — WHEN an `/api/v1` or MCP caller adds a field outside their library to a project's
  columns (`POST /projects/{id}/fields`, `add_field_to_project`), the answer SHALL be the one a
  field id that doesn't exist gets (404 / "not found"), and for a caller who may not edit the
  project, the same 403 sentence either way. This holds on `main` today; the cycle keeps it.
- **R6** — WHEN an `/api/v1` or MCP caller sets a task's custom-field value keyed by a field
  outside their library (its id, its name or `Name #<id>`), the refusal SHALL be word for word the
  one a field id that doesn't exist gets. This holds on `main` today; the cycle keeps it.
- **R7** — The test suite SHALL check R1–R6 for each route and tool named there, and SHALL walk
  every `/f/{id}…` and `/o/{id}…` route the app registers, so a route added later that answers a
  field outside the person's library differently from a missing one fails it.

## Non-goals (no-gos)

- Routes that reach a field through a project's or a task's path (`/p/{id}/fields/{id}/…`,
  `/t/{id}/fields/{id}…`): they are outside the seed's scope. The plan reports any of them that
  answers differently, as a new seed.
- Changing who may edit a field. The editing rule (§ Invariants § 2) decides who may change a
  field the person can reach, and its 403 sentence stays as it is.
- Any change to `/api/v1` or MCP behaviour (R5, R6 pin it; they don't change it), or to
  `docs/api.md` and `docs/mcp.md`.
- Fields of other kinds of record, the list pages, and the field picker's rendering.

## Clarifications

- **Q (open):** Do R1–R3 hold for an admin as for anyone else, so that a field outside an
  admin's library answers as missing to them too? [NEEDS CLARIFICATION: (a) yes, admins
  included: visibility has no admin exception, and the design says nothing can be edited that
  can't be seen; (b) no, admins are out of this cycle's scope, recorded as a non-goal.
  **Recommended: (a).**]

## Related materials

- Seed: the security lane's seed, `field-edit-hidden` (`.security/`, gitignored).
- Found by the blind review of `field-library-activity` (`spec/field-library-activity/`).
- Earlier contracts, consistent with this one: `spec/mcp-field-tools/GOAL.md` R6 (a field outside
  the library is "not found" when added) and `spec/field-library-activity/GOAL.md` R6 (a refused
  library change logs nothing).
- Source: `src/cairn/web/routes/fields.py` (the `/f/` and `/o/` routes),
  `src/cairn/web/api/fields.py`, `src/cairn/web/api/write.py`, `src/cairn/web/mcp.py`,
  `src/cairn/db/fields.py` (`usable`), `src/cairn/db/editing.py` (`Action.FIELD`).
- High-blast-radius: `src/cairn/db/editing.py` and `src/cairn/web/mcp.py` are on the human-gate
  list if the plan touches them. The change isn't expected to touch the list page, `mcp.py`'s
  `list_tasks` or the migrations.
- Tests: `tests/test_field_activity.py` (refused library changes),
  `tests/test_field_tools.py` (`ADDING_REFUSED`, the unseen-home value keys),
  `tests/test_editing.py` (the walk of unsafe routes).
