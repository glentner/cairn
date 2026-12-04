# 00 — Digest

One brief ([`01-surfaces.md`](01-surfaces.md)), written by the planner (trigger 2: `mcp.py` and
§ 6's paths are high-blast-radius); no contradictions to settle. What it decides:

- **Uploads.** Lift `upload`'s tail (blob into place, rule again inside the write, rows, re-keep,
  drop the partial) into `routes/attachments.attach_file`, called by the multipart path and by a
  new `api/attachments.file_on`, which the MCP's `upload_file` calls. `files.py` is untouched.
  `Caller` carries the app's `Settings`, for the files directory and the cap.
- **The transport limit** stays the SDK's 4 MiB, unreachable from Cairn and ruled so; a file a
  tool takes is under about 3 MB as base64. The tool's description and the docs say so.
- **A task's place.** One shared function takes `tasks.move`'s neighbour pair, so the web's drop
  passes the page's pair through untouched and keeps every forgiving case by construction; the
  API's `after_id` / `before_id` are resolved, strictly, into a pair of live top-level tasks
  before it is called. `section_id` alone keeps `move_to_end`.
- **Questions checkpoint:** none. Every R-ID reads one way against the rulings; the sub-note on
  a neighbour with several homes is recorded in the GOAL.
