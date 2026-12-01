# Research 03: the MCP and `/api/v1` surface for field tools (409s, schemas, annotations, routes)

Checked against fastmcp 4.2.6, mcp 2.3.0, litestar 2.25.0, msgspec 0.23.0 and pydantic 2.14.4 as
installed, with throwaway probes (a bare FastMCP server and `litestar.testing.create_test_client`
using Cairn's own `EXCEPTIONS`). The planner's hypothesis holds, with the corrections below.

## Findings

1. **The 409: make it an `Invalid` subclass, not a `ClientException`.**
   - Litestar picks a handler by status code only when a status-code key is registered, else
     by walking the exception's MRO (`litestar/middleware/_internal/exceptions/middleware.py:42-74`).
     Cairn registers no status-code keys (`src/cairn/web/__init__.py:121-126`,
     `src/cairn/web/api/__init__.py:47`), so a handler for a subclass wins over `Invalid`'s.
     A probe confirmed it: `class Taken(Invalid)` with its own handler answered
     `409 {"error": "…(id 7)", "field_id": 7}`, while a plain `Invalid` still answered 400.
   - On the MCP side, `tool()` already catches `Invalid` and passes `str(error)` through
     (`src/cairn/web/mcp.py:144-145`), so `Taken` needs **no change to `mcp.py`**.
   - `ClientException(status_code=409, detail=…)` also works for the API: `refused` renders it
     as `{"error": detail}`, 409 (probed). But the MCP's `tool()` doesn't catch it, so FastMCP
     masks it as `Error calling tool 'create_field'` (`fastmcp/server/server.py:1776-1778`,
     `mask_error_details=True`). Using it would need a new `except ClientException` arm.
   - A bare `HTTPException(409)` falls through to Litestar's default shape,
     `{"status_code":409,"detail":…}` (probed), so it's out.
   - `db.write()` rolls back on any exception (`src/cairn/db/__init__.py:105-109`), so every
     option above leaves nothing behind.
   - **Recommendation:** add `class Taken(Invalid)` carrying `field_id`, with the sentence
     naming the id, for example `A field named "Stage" is already in your library (id 7); add
     it with add_field_to_project.` In `api/__init__.py`, add `taken()` (409, `{"error": str(exc)}`,
     optionally plus `"field_id"`) and the entry `Taken: taken` in `EXCEPTIONS`. Add 409 to the
     module docstring and to the error list in `docs/api.md`. `tool()` stays as it is.

2. **Schemas: enumerate the values in the schema, check them at run time.**
   - A `Literal[...]` argument renders as `{"enum": [...], "type": "string"}`, but pydantic
     then refuses a wrong value itself. Its message is verbose (`1 validation error for
     call[create_field] type Input should be 'text', … [type=literal_error …]`) and differs from
     the API's 400 sentence, which breaks R6's "same answers".
   - `Annotated[str, Field(json_schema_extra={"enum": list(fields.TYPES)})]` gives the same
     enum in the schema, and pydantic lets `"team"` through to Cairn's own check (probed).
   - Do the same for the colour, with `list(COLOURS)`. Then `fields.create`'s `Pick a kind of
     field.` and a new `colour not in COLOURS` check answer alike on both paths. The `team`
     cycle then extends the enum by adding a key to `TYPES`, and no signature changes.
   - The msgspec bodies keep `type: str` and `colour: str | None`, like `ProjectChanges.colour`
     and `visibility`, which `clean_project` checks at run time.
   - **`options`:** type it `list[str | Option] | None`, where `Option` is a **TypedDict**
     (`label: str`, `colour: NotRequired[Annotated[str, Field(json_schema_extra={"enum": …})]]`)
     with `__pydantic_config__ = ConfigDict(extra="allow")`.
     - The schema inlines the item as `anyOf[string, {label, colour(enum)}]`, with no `$defs`
       (probed).
     - Each item arrives as a plain `str` or `dict`, so `msgspec.convert(_given(...),
       schemas.NewField)` works as in `create_task`. A pydantic model would arrive as a model
       instance and need `model_dump()`.
     - Without `extra="allow"`, pydantic silently drops unknown keys, which the API refuses.
       With it, the extra key reaches msgspec, which refuses it in the API's words (probed).
     - Don't use `colour: str | None`: an explicit `null` colour fails pydantic's `str` check.
   - **The msgspec body:** `options: list[str | NewOption] = []`, with
     `NewOption(Struct, forbid_unknown_fields=True)` holding `label: str` and
     `colour: str | None = None`, works (msgspec allows one `str` and one Struct in a union).
     Its errors come with a path, for example ``Expected `str`, got `int` - at
     `$.options[1].label` ``.
     - The API (`refused`) already renders that as `options[1].label: Expected …` (probed),
       because Litestar strips `data.` from msgspec's path and passes it as the error's `key`
       (`litestar/_signature/model.py:153-159`).
     - The MCP's `_invalid` does not: its regex ``" - at `\$\.(\w+)`$"``
       (`src/cairn/web/mcp.py:122`) only matches a top-level key, so the raw ``- at `$…` ``
       suffix leaks through.
     - **Widen the regex** to `` r" - at `\$\.([^`]+)`$" `` so the two paths say the same
       thing.
   - **`fields: dict[str, Any] | None`** renders as `{"type":"object","additionalProperties":true}`
     and arrives as a plain dict. The change from `dict[int, Any]` is **required**, not cosmetic:
     JSON keys are strings, and `msgspec.convert({"7": 1}, dict[int, Any])` fails (``Expected
     `int`, got `str` - at `key` in `$.fields` ``, probed), so the MCP can't pass ids through
     today's type. JSON decoding on the API path accepts string keys either way.
     - Nothing outside `_set_values` builds `TaskChanges(fields=…)` in Python
       (`src/cairn/web/api/write.py:108-109,145-158`). The tests send `{str(id): …}` as JSON
       (`tests/test_editing.py:216`).
     - The resolver needs one rule for a digit-only key, since a field may be named "2024".
       Suggested: try it as an id among the task's shown fields first, then as a name.

3. **Annotations.**
   - `tool()` sets `{"readOnlyHint": True}` for reads and `{"destructiveHint": destructive}`
     otherwise (`src/cairn/web/mcp.py:149-152`). A plain `@tool` therefore already sends
     `destructiveHint: false`, which is R9's "changes data but not destructive".
   - The MCP defaults when a hint is omitted (`mcp_types/_types.py:1379-1400`):
     `readOnlyHint` false, `destructiveHint` **true**, `idempotentHint` false.
   - `update_task` is `destructive=True` (`mcp.py:288`) and stays so.
   - `add_field_to_project` fits `idempotentHint: true`: under R5, a repeat with the same
     arguments changes nothing.
   - `create_field` doesn't fit: its repeat is a 409. Its second call does change nothing, but
     it's a refusal rather than the same answer, so leave the hint unset.
   - What a test sees: FastMCP's `Client.list_tools()` gives `Tool.annotations` with snake_case
     attributes (`read_only_hint`, `destructive_hint`, `idempotent_hint`), and an unset hint
     reads `None` (probed). No test reads annotations today.
   - **Recommendation:**
     - Add an `idempotent: bool = False` keyword to `tool()` that adds
       `"idempotentHint": True`.
     - Mark the tools `@tool` for `create_field`, `@tool(idempotent=True)` for
       `add_field_to_project` and `@tool(read_only=True)` for `list_fields`.
     - Assert the hints in `test_mcp.py` through `list_tools()`.
     - The smoke counts the tools: `check(len(seen["tools"]) == 12, …)`
       (`tests/browser/smoke.py:1273`) becomes 15. `TOOLS` in `tests/test_mcp.py:30-43` gains
       the three names.

4. **Routes and the walk.**
   - `cairn.web.http.post` is `litestar.post` wrapped by `threaded()` with no default status
     (`src/cairn/web/http.py:57-71`), so it answers **201** (probed). Only `delete` pins 200,
     and `token` passes `status_code=200`.
   - `POST /api/v1/fields` → 201, per Q1.
   - `POST /projects/{id}/fields` should keep 201, like `POST /tasks/{id}/homes`, which adds a
     relation and answers with the parent (`docs/api.md:82`).
   - The routes join in `api/__init__.py:51`
     (`[*token.ROUTES, *read.ROUTES, *write.ROUTES, *attachments.ROUTES]`). A new
     `api/fields.py` adds `*fields.ROUTES` there.
   - Name clash: `write.py` and the new module both need `cairn.db.fields`. Inside a module
     itself called `fields`, import it as `from cairn.db import fields as library` (or name the
     API module `library.py`). `mcp.py` doesn't import `cairn.db.fields`, so it can import the
     API module plainly.
   - `tests/test_editing.py::test_every_write_route_asks_can_edit`:
     - It walks `client.app.routes` for every non-GET method (`:812-837`). Each new
       `/api/v1` unsafe route must be in `bodies` (`:792-809`), or it fails `give this test a
       body for it`.
     - Bo must get **403** with nothing changed, and `editing.require` must be called
       (`editing.py:191`).
     - Bodies: `("POST", f"{v1}/fields"): {"project_id": w.conference, "name": "x", "type":
       "text"}` and `("POST", f"{v1}/projects/{{project_id:int}}/fields"): {"field_id": w.venue}`.
       `w.venue` is already a Conference column, so it's in Bo's library (`:66-70`).
     - **Ordering consequence:** each action must call `editing.require(…, Action.PROJECT,
       COLUMNS)` before the duplicate-name 409, the validation 400s and the "already shown"
       no-op. The web does this at `src/cairn/web/routes/fields.py:128`. Otherwise the walk
       sees 200 or 409 and no `can_edit`.
     - Suggested order: `project_or_404` → field `usable` or 404 (add only) → `require` →
       validate → `Taken` → write.
     - GET routes aren't walked. `values` already has `project_id` and `field_id`.
   - `tests/test_mcp.py::test_the_route_walk_leaves_mcp_to_this_file` (`:524-530`) only
     asserts that `/mcp` has no handlers, and needs **no change**. The new write tools join
     `test_refusals_carry_the_rule` (`:444`) instead, as its docstring says.

5. **Paths.**
   - `/api/v1/fields` (GET and POST) is new, and nothing else under `/api/v1` starts with
     `/fields`.
   - `/api/v1/projects/{project_id:int}/fields` (GET and POST) sits beside `…/tasks`,
     `…/sections`, `…/links` and `…/attachments` without overlap.
   - GET and POST may be separate handlers on one path. The same router already does it with
     `/tasks/{task_id:int}` (GET in `read`, PATCH in `write`).
   - `threaded()` avoids Litestar's double-wrap bug for a GET sharing a path with a POST
     (`http.py:44-47`).
   - The web's `/p/{id}/fields…` and `/f/{id}…` are other prefixes, outside the API router.
     No collision.

## Recommendations for PLAN

- `Taken(Invalid)` with `field_id`, plus a 409 handler in `api/__init__.EXCEPTIONS`. No new
  arm in `mcp.tool()`. Add 409 to the API docstring and `docs/api.md`.
- MCP `type` and `colour` arguments are `str` with a schema `enum` from `fields.TYPES` and
  `COLOURS` (`json_schema_extra`). The msgspec bodies use `str`. Check both at run time in the
  action, so the 400 sentences match and `team` arrives by adding a key to `TYPES`.
- `options: list[str | Option]`, with `Option` a TypedDict (`extra="allow"`). Hand it to
  `msgspec.convert(…, schemas.NewField)`, where `options: list[str | NewOption]`.
- Widen `_invalid`'s path regex to `` " - at `\$\.([^`]+)`$" `` so nested errors read
  `options[1].label: …` on both paths.
- `TaskChanges.fields: dict[str, Any] | UnsetType`. This is required for the MCP pass-through.
  Fix the rule for a digit-only key: an id first, then a name.
- `tool(idempotent=…)`: `create_field` `@tool`, `add_field_to_project`
  `@tool(idempotent=True)`, `list_fields` `@tool(read_only=True)`. Test the hints via
  `list_tools()`.
- `ROUTES` in a new API module joined at `api/__init__.py:51`. Avoid the `fields` name clash
  with `cairn.db.fields`.
- Both POSTs answer 201.
- `require` comes first in both actions. Add two bodies to `test_editing.py`'s `bodies`.
- Tool lists: `TOOLS` in `test_mcp.py` gains three names, and `smoke.py:1273` goes from 12 to
  15. The `/mcp` route-walk test is unchanged.
