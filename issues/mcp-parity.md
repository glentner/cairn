---
status: unshaped
kind: feature
appetite: big
lane: public
---

# Everything the web can do to a project's structure, the MCP can do

> **Candidate, not a contract.** `code cairn feature` promotes it into `spec/{slug}/GOAL.md`,
> where appetite, non-goals and R-IDs are negotiated. Body sections mirror the GOAL template so
> promotion is a move-and-fill. This seed is split into several cycles, each promoting the
> items it takes; the list below says which.

## Problem

A caller loaded a whole plan into a project over the MCP (2026-12-03): 48 tasks and milestones,
8 fields, 67 dependencies and 72 links, in about 200 calls. Tasks, milestones, fields,
dependencies and links all worked. Every step below had no MCP tool: it fell back to a person in
the web pages, or was left undone (checklists went into notes as `- [ ]` lines, a file stayed
off the project, a task sat below the milestone it comes before).

## Why it was deferred

The MCP was built to a first set of tools (`docs/mcp.md`); the web grew past it.

## Outcome / vision

A caller can build and keep a project end to end from the MCP. Each item gets an MCP tool and a
`/api/v1` route to match, under the same rights rule the web uses, and is logged in the activity
history as made through the API.

**Hit on 2026-12-03 (first, in this order):**

1. **Subtasks.** `parent_id` on `create_task`; moving a task under another parent, or out, on
   `update_task`. Today only the web route `/t/{id}/subtasks` makes one.
2. **Sections.** Create (at the end, or after a given section), rename, move, delete. The web
   has all four (`/p/{id}/sections`, `/s/{id}`, `/s/{id}/move`, `/s/{id}/delete`); REST has create
   only; the MCP has none.
3. **File uploads.** A file onto a task or a project, from base64 bytes plus a name (or a path
   the client reads), under the existing size cap and type detection. REST has it; the MCP has
   `add_link` only.
4. **Order within a section.** Put a task at a position in the manual order: first, last, or
   before or after another task. A task moved by `section_id` lands at the end today.
5. **Projects.** Create one (name, icon, colour, visibility) and update one (rename, restyle,
   archive, visibility; REST already has `PATCH /projects/{id}`).

**The same path, next:**

6. **Homes.** Add a task to another project and section, and take it out (REST has both).
7. **People on a task.** Add or remove someone as involved or interested.
8. **Project settings.** Editors (add, remove); the default view, sort, grouping and column
   order; the order of its fields, and removing one.
9. **Fields and teams.** Edit a select's options (add, rename, recolour, archive); create a team
   and set its members and colour.
10. **Cleanup.** Trash and restore a task; rename and trash an attachment; edit and delete a
    comment (REST has the last four).

**Cost, its own small cycle:** every write answers with the whole task, notes and attachments
included, so a bulk load spends most of a model's context on echoes. Offer a compact answer (id,
title, section, and what changed), and consider a batch form of `create_task` and
`add_dependency`.

## Sketch of the acceptance criteria

- **R1** — For each item above, the MCP SHALL offer a tool and `/api/v1` a route that does what
  the web does, refused where the web refuses.
- **R2** — Each change made through them SHALL be logged in the activity history as made through
  the API.
- **R3** — `docs/mcp.md` and `docs/api.md` SHALL list each new tool and route.

## Notes

- Order: the maintainer's, 2026-12-03. Items 1–4 first; each cycle sized by the foreman.
- The milestone marker and its look are out of scope.
- Fixtures stay invented.
- Cycle `mcp-subtasks-sections` (2026-12-03) takes items 1 (subtasks) and 2 (sections); the
  rest stay here for later cycles.
- Split at `mcp-subtasks-sections`' gate (the foreman, 2026-12-03): item 1's second half,
  moving a task under another parent or out of one on `update_task`, rides with item 6
  (homes) in a later "reparent + homes" cycle; that GOAL's Non-goals keep the analysis.
- Cycle `mcp-uploads-order` (2026-12-04) takes items 3 (file uploads) and 4 (order within a
  section), stacked on `mcp-subtasks-sections`; the rest stay here for later cycles.
