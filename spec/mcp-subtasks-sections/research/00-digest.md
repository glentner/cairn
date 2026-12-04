# 00 — Digest

One brief ([`01-surfaces.md`](01-surfaces.md)); no contradictions to resolve. Decisions taken
from it into PLAN:

1. The four section actions and the subtask action live in `src/cairn/web/api/write.py`, beside
   `add_section` (which grows) and the dependency pair, the module's stated home for an action
   "its route goes through, and that the MCP's tools call too". The web routes call them, importing
   `write` inside the handler as `add_blocker` does.
2. Every action keeps the web's order of checks: the surface's 404, then `editing.require` inside
   the write, then the request's values. The web's leniency (blank name: nothing; long name: cut;
   a stray drop neighbour: ignored) stays in the web route, around the strict action.
3. The MCP's section tools are `as_sent`, so `after_id` left out and `after_id: null` differ, as
   `PATCH` bodies do. `create_task` stays a plain tool and gains `parent_id`.
4. No new history wording: nothing this cycle logs is a row the web doesn't already write.

Questions checkpoint: none that the design can't carry. One reading is recorded as a deviation
row in PLAN (the web's move expressed as "after the section above it").
