# GOAL — File uploads and a task's place in its section, through the MCP and `/api/v1`

> **Origin spec.** The *what* and *why*, the locked contract review grades against.
> The *how* lives in [`PLAN.md`](PLAN.md) and [`TECH.md`](TECH.md), written at the plan step.

- **slug:** mcp-uploads-order
- **kind:** feature
- **appetite:** small · *items 3 and 4 of `issues/mcp-parity.md`, set by the foreman. The cycle
  touches two high-blast-radius paths (`src/cairn/web/mcp.py`; `src/cairn/files.py` or the
  attachments routes beside it, AGENTS.md § 6), so its plan runs research.*

## Problem

A caller loaded a whole plan into a project over the MCP on 2026-12-03. A file stayed off the
project, because the MCP can attach a link but not a file; and a task sat below the milestone it
comes before, because a task moved by `section_id` lands at the end of the section and nothing
else puts it anywhere. The web does both: a file dropped on the pane, a row dragged between two
others. `/api/v1` uploads a file (multipart) but cannot place a task.

Measured on 21fbf37 (this branch's base, `mcp-subtasks-sections`) by
`.local/mcp-uploads-order/probe.py` (a fresh database, the app in process, one project editor
signed in to the web and holding a key), and the size limit again on a real `cairn serve` at
port 8901 (`.local/mcp-uploads-order/serve_probe.sh`):

| Change | Web | `/api/v1` | MCP |
|---|---|---|---|
| Upload a file to a task or a project | the pane's *Attach file*, a drop: made | multipart `POST /tasks/{id}/attachments`, `/projects/{id}/attachments`: 201, type from the bytes (PNG bytes named `.txt` → image), logged through the API; JSON with base64: 400 "Send the file as multipart/form-data, in a field named file."; cap + 1 byte: 413 "Files stop at 25 MB." | no tool (`list_attachments` and `add_link` only); `upload_file`: unknown tool |
| Put a task first, last, or between two others | drop: `POST /t/{id}/move` with the neighbours above and below: placed | `PATCH /tasks/{id}` with `before_id`, `after_id` or `position`: 400 unknown field; `POST /tasks/{id}/move`: 404 | `update_task(before_id=…)`: unexpected argument; no tool names an order |
| Move a task to another section | drop: between its new neighbours | `section_id`: to the end; its own section: nothing | `section_id`: to the end |

**The MCP's request size.** `/mcp` refuses any request over 4 MiB (4,194,304 bytes: 200;
4,194,305: 413, plain text "Request body too large"), on the real server as in process. The
limit is the MCP SDK's default (`StreamableHTTPSessionManager(max_request_body_size=4 MiB)`);
FastMCP 4.2.6 builds the manager without passing one, so Cairn has no setting for it. It reads
the whole body into memory before parsing. A file sent as base64 in a tool argument therefore
tops out near **3.0 MiB** (3,145,578 bytes, less the envelope), against the upload cap's
25 MiB (whose base64 alone is 34,952,536 bytes). A model writing base64 itself spends about one
output token per two or three characters, so a model's own uploads are small files in practice;
a program speaking MCP can send up to the limit.

**A path the client reads is not possible.** `/mcp` is a remote HTTP service in Cairn's process:
a path in a tool argument would be read on the server's disk, not the caller's, letting any
key's holder read the server's files. The MCP has no standard way for a server to read a
client's file. A client that can read a file sends its bytes (base64), or uses `curl -F
file=@path` against `/api/v1` (Non-goals).

Confirmation reads beside the probe:

- **Uploads are one pipeline today** for the web and `/api/v1` (`routes/attachments.upload`):
  the rule is asked before a byte of the body is read (`require_attach`: a task's attachments
  are its content, `Action.TASK`, "this task's attachments"; a project's are its structure,
  `Action.PROJECT`, "its attachments"), the multipart body streams into `files/.partial/` under
  the cap (`files.Store.incoming`, hashed and sniffed as it comes), then, outside the write lock,
  the blob is put in place, and inside it the rule is asked again and the row and the activity
  row (`attachment`, `via_api` from the surface) are made. AGENTS.md § 6 says uploads "stream to
  disk under `CAIRN_MAX_UPLOAD` and are refused while they stream in, not after"; a base64
  argument can't stream, since the transport has already read it whole (Q3).
- **A task's place is per home.** `task_home` keeps a section and a fractional position for each
  project a task is in; the probe's A, in Alpha and Beta, has an order in each, and a drop in one
  leaves the other alone. Subtask rows are drawn under their parent, never by their own
  position; the page drags a top-level row with its subtasks.
- **The web's drop** (`routes/tasks.move_task`, `db.tasks.move`) asks `Action.PROJECT`, "the
  order of its tasks", on the drop's project, and is forgiving by design: a neighbour no longer
  in that section is ignored, both stale puts it at the end, neighbours sent crossed keep the
  one above, and a drop naming neither goes to the end even within its own section (a sorted
  board's column, `move_to_end`). The probe's drops show each but the last. Each drop logs one
  `position` row on
  the task (project, section, position before and after). `PATCH`'s `section_id` asks the same
  rule, refuses a subtask ("A subtask lives where its parent does."), and does nothing when the
  task is already in that section.
- **A crafted drop moves a subtask away from its parent.** `POST /t/{subtask}/move` naming
  another section answers 204 and leaves the subtask's home in Two while its parent's is in One
  (probe). The page never sends it; `/api/v1` refuses the same move (Q10).

Where the gaps came from: pre-factory. The MCP was built to a first set of tools (`c44631c`,
"An MCP service at /mcp, in-process"); uploads (`a189c42`, "Attachments, and a resizable pane")
and the web's drop (`09b58fd`) came without a spec, and the API's `section_id` move (`54eafeb`)
took the end of a section only.

## Outcome / vision

A model or a program with a key can attach the files a plan needs and put each task where it
belongs in its section, with exactly its owner's rights, leaving the history a person in the
browser would leave, marked as made through the API.

Each change is made in one place, as `mcp-subtasks-sections` set the pattern: the web route, the
`/api/v1` route and the MCP tool call the same function, which asks the rule, changes the data
and logs it; a surface only reads its own request and draws its own answer. For an upload, that
function begins once the bytes are in hand: the web and `/api/v1` keep streaming a multipart
body into it, and the MCP hands it the decoded argument. For a place, the web's drop keeps its
forgiving reading of a page's neighbours by construction (the prior cycle's F1), while the API
and the MCP say exactly where and are told when they name a place that isn't there.

This cycle draws no control on the web.

## Acceptance criteria (the contract)

"The caller" is the key's owner. "Through the API" means the history marks the change as made
through the API (`via_api`). Each MCP tool or argument has a `/api/v1` route or field that does
the same thing with the same rights and answers, and each criterion holds for both. "Nothing
changes" means nothing is written, stored or logged.

**Uploads**

- **R1** — WHEN the caller uploads a file through the MCP (`upload_file`: one of `task_id` or
  `project_id`, a `name`, and the bytes as Q1 says), Cairn SHALL attach it exactly as a
  multipart upload of the same bytes and name to the matching `/api/v1` route does (Q4): its
  type detected from the bytes, refined by the name's extension, the bytes stored once by their
  hash, one activity row on the task or project through the API, and the answer the attachment
  as `list_attachments` gives it. The same bytes and name through either surface SHALL give
  attachments that differ only in their id and time.
- **R2** — IF the task or project is missing, can't be seen, or (a task) is in the trash, THEN
  the upload SHALL answer "not found". IF the caller may not change its attachments, THEN it
  SHALL be refused with the rule's sentence ("Only the assignee, the owning team and the
  project's editors can change this task's attachments.", or "Only this project's editors can
  change its attachments."). IF the bytes aren't valid base64, or the arguments don't name
  exactly one target and one content, THEN it SHALL be refused with the reason. IF the file is
  larger than `CAIRN_MAX_UPLOAD`, THEN it SHALL be refused with the multipart route's sentence
  ("Files stop at 25 MB." at the default). The rule SHALL be asked before the bytes are decoded
  or written. In each case nothing changes, and no partial file is left in `files/.partial/`.
- **R3** — The MCP SHALL take a file in one request up to the transport's limit (Q2). A request
  over it SHALL be refused before any of it is decoded or written, and nothing changes.
  `upload_file`'s description and `docs/mcp.md` SHALL give the largest file it takes and send
  larger ones to the multipart route.

**A task's place in its section**

- **R4** — WHEN one of a project's editors puts a task first or last in its section, or right
  before or right after another task (Q5, Q6), optionally moving it into another section of
  that project at that place, Cairn SHALL put it there in that project only (Q7), leave its
  place in its other projects unchanged, log the move as the web logs a drop (`position`)
  through the API, and answer as `update_task` and `PATCH /api/v1/tasks/{id}` answer today. A
  place it already has SHALL change nothing. `section_id` given alone SHALL behave exactly as it
  does today.
- **R5** — IF the task is missing, can't be seen or is in the trash, THEN it SHALL answer "not
  found". IF the caller isn't one of that project's editors, THEN it SHALL be refused with "Only
  this project's editors can change the order of its tasks.". IF the task is a subtask, THEN
  "A subtask lives where its parent does." (Q10). IF the neighbour named isn't a live, visible,
  top-level task in that section of that project, or is the task itself, or the place is named
  two ways, or the project isn't clear (Q7: several homes and none named), THEN it SHALL be refused with the reason (Q8). In
  each case nothing changes.

**Both**

- **R6** — The web's uploads (the pane's *Attach file*, a file dropped on the pane, a project's
  attachments sheet), `/api/v1`'s multipart uploads and the web's drops of a task (list and
  board, within and between sections, stale and crossed neighbours included) SHALL behave
  exactly as they do today, refusals and activity rows included, and SHALL make their change
  through the same function as the matching MCP tool (Q9). The one exception: a crafted
  `POST /t/{id}/move` for a subtask, which the page never sends, is refused ("A subtask lives
  where its parent does.") and changes nothing (Q10).
- **R7** — The MCP's tool list SHALL describe `upload_file` and every new `update_task`
  argument well enough to use them without the docs: what each takes, who may call it, what it
  answers, and the largest file. `upload_file` SHALL be annotated as changing data but not
  destructive. The server's instructions SHALL say how a file is attached and how a task is put
  in its place. `docs/mcp.md` and `docs/api.md` SHALL describe every new tool, field and
  argument; AGENTS.md § 6 SHALL say how an MCP upload is bounded (Q3).

## Non-goals (no-gos)

- **A path the client reads.** Not possible for a remote server (Problem); the tool takes bytes.
  A client that can read a file sends its bytes, or uploads through `/api/v1` (`curl -F
  file=@path`). Never a path read on the server.
- **Files larger than the MCP transport takes**, by raising its limit (Q2 (b)), chunked
  uploads across several calls, or upload sessions. Larger files use the multipart route.
- **Fetching a URL into a file.** Cairn never fetches a link (AGENTS.md § 6).
- **Renaming or trashing an attachment, a subtask's order, homes, people, projects and the rest
  of `issues/mcp-parity.md`:** later cycles' items. Renaming and trashing attachments ride with
  item 10.
- **A compact answer.** These writes answer in today's shapes; a later cycle offers a compact
  one, and nothing here shapes it.
- **Ordering while a project's view is sorted.** The manual order is data; a saved sort is how a
  view draws it. Placing a task through the API changes the manual order whatever the view's
  sort, as the web's route does (the page only hides its drag handles on a sorted list).
- **New rights.** Every refusal is one the web's rule (B19) already makes.
- **The milestone marker** and its look.

## Clarifications

- **The maintainer's order (2026-12-03, a signed directive to the foreman).** (3) A file onto a
  task or a project, from base64 bytes plus a name (or a path the client reads), under the
  existing size cap and type detection: REST has it, the MCP has `add_link` only. (4) Put a task
  at a position in its section's manual order: first, last, or before/after another task; today
  a task moved by `section_id` lands at the end. Each with an MCP tool and a matching `/api/v1`
  route, the web's rights rule, logged as through the API.
- **The foreman's brief (2026-12-04).** This cycle takes items 3 and 4 of
  `issues/mcp-parity.md` only, appetite small, stacked on `mcp-subtasks-sections` (21fbf37) and
  following its patterns: one shared action called by the web route, the `/api/v1` route and the
  MCP tool; refusals identical across REST and MCP; history rows `via_api`; docs in
  `docs/mcp.md` and `docs/api.md`; a phase that changes the MCP tool list runs smoke step 13 in
  its own gate. The plan runs research (`mcp.py` and `files.py` are high-blast-radius). A later
  cycle adds compact write answers: not designed here.

- **The foreman's rulings (2026-12-04).** Both items stay in this cycle. Q1 (b); Q2 (a), with
  no reaching inside FastMCP; Q3 (a), § 6 amended narrowly in this cycle as Q3 (a) words it, and
  the plan says it amends an invariant, which the maintainer sees at merge; Q4 (a); Q5 (a); Q6
  (a); Q7 a simplified (a), below; Q8 (a), a hidden neighbour worded as a missing one; Q9 (a),
  the web's drop byte-for-byte as today, probed against the base as the prior cycle's review
  did; Q10 (a), R6 naming the crafted post as its one exception.
  - *Q7 as ruled.* A named neighbour fixes the section, and so the project: its own. For first
    or last, the project is `section_id`'s, else `project_id`'s, else the task's only home; a
    task with several homes and neither given is refused (400) with a sentence asking for one.
    No inference from projects the task and the neighbour share; a project the caller can't
    see never counts.
  - *Sub-note (the shaper, 2026-12-04), a code fact the ruling met.* A neighbour can itself
    live in several projects, with a section in each. Its "own section" is then its section in
    the project `section_id` or `project_id` names; with neither, its only home the caller can
    see; a neighbour with several such homes and neither given is refused with the same
    sentence. The ruling's two readings agree (no shared-project inference), so this is a
    sub-note, not a new question. A task not in the project so fixed is refused, as `section_id`
    refuses it today ("The task isn't in that project.").

Shaping's questions, as asked and ruled:

- **Q1 (2026-12-04): How an MCP client sends the bytes.**
  **Ruled (b), by the foreman, 2026-12-04.**
  - **(a)** `content_base64` (standard base64, padded) and a required `name`, the file's name
    with its extension, as the multipart upload's file name. Exactly the order's words.
  - **(b) Recommended, ruled.** As (a), or `text` instead of `content_base64`: the file's contents as
    a string, stored as its UTF-8 bytes; exactly one of the two. A model attaching a Markdown
    note, a CSV or a script it wrote sends it as is, rather than base64-encoding it by hand
    (costly in output tokens and easy to get wrong). The bytes then go the same way, type
    detection included; `/api/v1`'s multipart route already takes text files as bytes, so it
    needs no counterpart.
- **Q2 (2026-12-04): The size an MCP upload can reach.**
  **Ruled (a), by the foreman, 2026-12-04.**
  - **(a) Recommended, ruled.** Keep the transport's 4 MiB request limit: about 3 MB of file through
    the MCP, `CAIRN_MAX_UPLOAD` still checked on the decoded bytes (it decides when an operator
    sets it lower). `upload_file`'s description, the instructions and `docs/mcp.md` say so and
    send larger files to the multipart route. A larger request gets the transport's 413
    "Request body too large" before Cairn sees it.
  - **(b)** Raise the transport's limit to the cap's base64 plus an envelope (about 34 MB at the
    default). FastMCP has no setting for it, so Cairn would reach into the session manager it
    builds, and each such request is held whole in memory and parsed as one JSON string.
  - **(c)** As (a), and `/mcp`'s endpoint answers a request whose declared length is over the
    limit with Cairn's own JSON `{"error": …}` naming the multipart route, as its 401 and 429
    are answered. A request sent without a length still gets the transport's plain 413.
- **Q3 (2026-12-04): AGENTS.md § 6, "uploads stream … and are refused while they stream in".**
  An MCP upload arrives whole, already read by the transport (bounded by Q2's limit), and is
  decoded in memory before it is written.
  **Ruled (a), by the foreman, 2026-12-04.**
  - **(a) Recommended, ruled.** Amend § 6 in this cycle (a human-gated invariant): multipart uploads
    stream as now; an MCP upload is bounded by the transport's request limit, its decoded size
    checked against the cap before any of it is written, and the rule asked before it is
    decoded.
  - **(b)** Leave § 6 as written and record the MCP path as a deviation in the plan.
- **Q4 (2026-12-04): The `/api/v1` route matching `upload_file`.**
  **Ruled (a), by the foreman, 2026-12-04.**
  - **(a) Recommended, ruled.** The existing multipart routes (`POST /api/v1/tasks/{id}/attachments`,
    `/projects/{id}/attachments`) are its match: same target, rights, refusals, answer and
    activity, through the same function once the bytes are in hand. No new route.
  - **(b)** Those routes also take a JSON body `{name, content_base64}`. Matches the tool's
    arguments, but adds a second way to send a file to REST and a body that, near the cap, is
    a third larger than the router's limit.
- **Q5 (2026-12-04): Where a place is named.**
  **Ruled (a), by the foreman, 2026-12-04.**
  - **(a) Recommended, ruled.** `update_task` and `PATCH /api/v1/tasks/{id}` take `after_id` and
    `before_id` (Q6), beside `section_id` and `project_id`, which already move a task. One call
    says "into section Two, right after X", as a drop does; `update_section`'s `after_id` set
    the shape. The rule is the one `section_id` already asks.
  - **(b)** A tool `move_task(task_id, project_id?, section_id?, after_id?, before_id?)` and
    `POST /api/v1/tasks/{id}/move`, the web's path under `/api/v1`. `update_task` stays about
    content; a 23rd tool to learn, and two ways to change a task's section.
- **Q6 (2026-12-04): How first, last, before and after are said.**
  **Ruled (a), by the foreman, 2026-12-04.**
  - **(a) Recommended, ruled.** A neighbour names the place: `after_id: X` puts it right after X and
    `before_id: X` right before X, in X's section; `after_id: null` puts it first and
    `before_id: null` last, in `section_id`'s section when given, else the one it is in. At
    most one of the two; with `section_id`, a named neighbour must be in that section.
    `after_id: null` = first is what `update_section` already means.
  - **(b)** `position: "first" | "last"`, or `after_id` / `before_id` naming a task (never
    null); exactly one of the three. Plainer words for the edges, a third argument.
- **Q7 (2026-12-04): Whose order, for a task with several homes.**
  **Ruled (a, simplified), by the foreman, 2026-12-04: see "Q7 as ruled" above.**
  - **(a) Recommended; ruled in a simpler form.** The project is `section_id`'s when it is given (as today), else
    `project_id`'s, else the one project the task (and the neighbour named) is in among those
    the caller can see; when that is more than one, refused (400, "This task is in several
    projects: send project_id to say which one's order."). A home the caller can't see never
    counts, so the refusal tells nothing of it.
  - **(b)** Any order argument needs `project_id` or `section_id`. One rule, and every call
    longer for the common one-home task.
- **Q8 (2026-12-04): A neighbour that isn't there.**
  **Ruled (a), by the foreman, 2026-12-04.**
  - **(a) Recommended, ruled.** Refused (400, "That task isn't in that section."), whether it is
    missing, hidden, in the trash, a subtask, in another section or project, or the task
    itself: a hidden one answers like a missing one (§ 1), as `update_section`'s `after_id`
    does. Nothing changes.
  - **(b)** The web's forgiveness: a stale neighbour is ignored and the task lands at the end.
    The caller is never told its id was wrong.
- **Q9 (2026-12-04): The web's drop through the shared function.**
  The prior cycle's F1: its web drop went through a one-neighbour action and a stale neighbour
  moved a section to the top.
  **Ruled (a), by the foreman, 2026-12-04.**
  - **(a) Recommended, ruled.** The shared function takes the pair of neighbours `db.tasks.move`
    already takes (above, below, either empty) and does the rule, the move and the `position`
    row. The web passes the page's pair untouched, so every drop keeps base's meaning by
    construction; the API and the MCP turn `after_id` / `before_id` into a checked pair (Q8)
    before calling it.
  - **(b)** The shared function takes one neighbour, and the web works out which one its pair
    means, as F1's fix did for sections: a second reading of `tasks.move` to keep in step.
- **Q10 (2026-12-04): A subtask's place.**
  **Ruled (a), by the foreman, 2026-12-04.**
  - **(a) Recommended, ruled.** The shared function refuses a subtask ("A subtask lives where its
    parent does.", 400), on the web's route too. The page never sends one (a top-level row
    drags with its subtasks), so no drop the page makes changes; a crafted post stops putting a
    subtask in a section its parent isn't in.
  - **(b)** The API and the MCP refuse it; the web's route stays as it is, and the quirk is
    seeded for a later cycle.

## Related materials

- Seed: `issues/mcp-parity.md`, items 3 and 4 (multi-cycle; its status stays `unshaped`).
- Probes: `.local/mcp-uploads-order/probe.py` and `serve_probe.sh` (gitignored), run lines in
  their headers; output on 21fbf37 in `.local/mcp-uploads-order/probe-base.txt`.
- Prior contracts on the same paths: `spec/mcp-subtasks-sections/` (the pattern: one action,
  refusals alike, F1 on a drop's stale neighbours), `spec/mcp-field-tools/GOAL.md` (`as_sent`
  arguments), `spec/subtask-rows/GOAL.md` (a branch drags with its subtasks).
- Invariants: AGENTS.md § 1 (ids inside a request answer like missing), § 2 (one editing rule;
  activity in the same transaction, with `via_api`), § 6 (uploads stream under the cap; type from
  the bytes; nothing on disk named from input), § 7 (the MCP's tools are thin over `/api/v1`),
  and the high-blast-radius paths `src/cairn/web/mcp.py` and `src/cairn/files.py`.
- Source paths: `src/cairn/web/mcp.py`, `src/cairn/web/api/attachments.py`,
  `src/cairn/web/routes/attachments.py` (`upload`, `require_attach`), `src/cairn/files.py`
  (`Store.incoming`, `detect`), `src/cairn/db/attachments.py` (`add_file`),
  `src/cairn/web/api/write.py` (`change_task`, `_move`), `src/cairn/web/api/schemas.py`
  (`TaskChanges`), `src/cairn/web/routes/tasks.py` (`move_task`, `place`, `moved`),
  `src/cairn/db/tasks.py` (`move`, `move_to_end`), `docs/api.md`, `docs/mcp.md`, `AGENTS.md`.
- Avoids `cairn.js` and `columns.py` (`safari-drag-scrolls-back`, in flight); reads
  `cairn.js`'s drop code only.
