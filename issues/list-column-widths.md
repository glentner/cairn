---
status: adopted:list-column-widths
kind: feature
appetite: big
lane: public
---

# Drag a list column to the width you want, as a project default or for yourself

> **Candidate, not a contract.** `code cairn feature` promotes it into `spec/{slug}/GOAL.md`,
> where appetite, non-goals and R-IDs are negotiated. Body sections mirror the GOAL template so
> promotion is a move-and-fill.

## Problem

Good default widths (`spec/list-wide-columns/`) still guess, and people read a project
differently. One wants a wide notes column; another wants every field narrow so more fit on
screen. Today no one can change a column's width.

## Why it was deferred

Raised by the maintainer on 2026-12-02, alongside the sideways-scroll seed. It is the second of
the two cycles and builds on the first.

## Outcome / vision

Each column name in the list has a handle on its right edge. Drag it to set the column's width.
Widths are kept the way sort and group-by are:
- **an editor can make the widths the project's default**;
- **each person can set their own**, and their widths follow them from device to device.

Double-clicking a handle puts that column back to its default. A focused handle takes the arrow
keys, so widths can be set without a mouse.

## Sketch of the acceptance criteria

- **R1** — A person SHALL be able to set any field column's width, and the task column's, by
  dragging the column name's edge. A minimum and maximum SHALL apply.
- **R2** — A width a person sets SHALL apply only to that person's view of that project. It SHALL
  be kept on the server, so the same person sees it in any browser or on any device.
- **R3** — A project editor SHALL be able to make their current widths the project's default.
  People who haven't set their own SHALL see the project's default.
- **R4** — Double-clicking a handle SHALL put that column back to the width it would have without
  that person's setting.
- **R5** — A focused handle SHALL take the arrow keys to narrow or widen its column, and SHALL be
  named for screen readers.
- **R6** — At phone width there SHALL be no handles, and widths SHALL NOT apply.

## Notes

- **Storage.** Use the view-settings tables from list-sort (`views.py`: `view_default` and
  `view_personal`) under one new key, mapping each column to a width. No migration should be
  needed.
  - A field that is deleted drops out of the map, as a deleted section's folds do (see
    `views.live_sections`).
  - A new field starts at its content default.
- **Reset.** Open question for shaping: should "Reset to the project's view" drop a person's
  widths? Today it drops their sort and group-by but keeps their folds. The foreman's lean is
  that widths reset too, since they are part of how the list looks.
- **Saving while dragging.** Save once when the drag ends, not on every move.
- **API and MCP.** Widths are presentation only. They stay out of `/api/v1` and the MCP unless
  shaping finds a reason to include them.
- **Order.** Comes after `list-wide-columns` (#22, `spec/list-wide-columns/`), so the handles
  have a scrolled list to live in.
- Must fix `list-wide-columns-focus-under-pin` (keyboard focus lands under the pinned column):
  its R-IDs include that focus moved by keyboard lies wholly right of the pinned column.
- **Found by:** the maintainer, 2026-12-02.
