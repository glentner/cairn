---
status: adopted:team-pill-ellipsis
kind: fix
appetite: small
lane: public
---

# A long team name in a pill is cut off with no ellipsis

> **Candidate, not a contract.** `code cairn feature` promotes it into `spec/{slug}/GOAL.md`,
> where appetite, non-goals and R-IDs are negotiated. Body sections mirror the GOAL template so
> promotion is a move-and-fill.

## Problem

A team field's value shows as the team's colour pill, in a list cell and in the pane
(`src/cairn/web/templates/components/field_value.html:27` and `:69`). A team's name may be up to
80 characters (`admin/team_new.html:7`), and a team column is 120 px wide
(`src/cairn/db/fields.py:63`). A name longer than the cell is cut off at the cell's edge,
mid-letter, with no ellipsis, so nothing shows that it goes on. The full name is only in the
pill's `title`, which a touch screen never shows.

The cause is the shared `.pill` rule (`src/cairn/web/static/css/cairn.css:336`–`:345`). It asks
for `overflow: hidden; text-overflow: ellipsis`, but it is `display: inline-flex`, and
`text-overflow` applies only to block containers, so the text is clipped and never ellipsized. The
places that do end a pill in an ellipsis make it `inline-block` first: a lane's header pill
(`:702`–`:706`), and the row's owning-team pill in a narrow view (`:1568`, "block, to ellipsize",
and `:1820`). A team field's pill gets no such rule (`.fval__pick .pill`, `:1259`, only lets it
shrink).

Single- and multi-select option pills use the same markup (`field_value.html:20`, `:23`, `:60`,
`:63`), and the row's owning-team pill keeps `inline-flex` in a wide view (`task_row.html:75`,
`cairn.css:772`), so they are likely cut the same way. That is not yet checked on screen.

## Why it was deferred

Found by section-groups' review, outside that cycle's diff: "a team cell's pill is clipped
without an ellipsis at desktop and phone widths" (`spec/section-groups/REVIEW.md:115`), in the
code `team-field` added. Pre-existing on `main`.

## Outcome / vision

A pill too long for its place ends in an ellipsis, wherever it is drawn, and its full text stays
reachable: the pill's `title` with a mouse, the task's pane by touch.

## Sketch of the acceptance criteria

- **R1** — WHEN a team's name is longer than the pill's room in a list cell or the pane, the pill
  SHALL end in an ellipsis inside its colour, at desktop and phone widths.
- **R2** — Shaping decides whether R1 covers every `.pill` that holds a name (select options, the
  owning team), or the team field's alone; the GOAL says which.
- **R3** — A pill that fits SHALL look as it does today.

## Notes

- Likely fix: an inner label span that ellipsizes, or `display: inline-block` for a pill holding
  only text, as the lane header does. A pill with an icon beside its text (`.pill .lock`, `:632`)
  needs the inner span.
- A browser check with an 80-character team name, at desktop and phone widths, in a cell, the
  pane and a lane header, pins it.
- Related: `spec/team-field/`, `spec/section-groups/REVIEW.md:115`.
- Found by: `section-groups` review; checked against the CSS on 2026-12-02.
- 2026-12-02, `list-wide-columns`: every field value's pills (`.fcell .pill`,
  `src/cairn/web/static/css/cairn.css`) are now `inline-block` and end in an ellipsis, select
  options and teams alike, in a list cell and in the pane, which draws its values through the
  same `components/field_cell.html`. A team column is no longer 120 px (Problem's
  `fields.py:63`): it is sized by its longest team name, 104 to 240 px (`fields.widths`). What
  still clips is the row's owning-team pill in a wide view (`task_row.html`, `.task-row__team`),
  a flex box that only the narrow grids make `inline-block`.
