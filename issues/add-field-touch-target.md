---
status: unshaped
kind: fix
appetite: small
lane: public
---

# By touch, the "Add a field" button shares its gap with the last column's menu

> **Candidate, not a contract.** `code cairn feature` promotes it into `spec/{slug}/GOAL.md`,
> where appetite, non-goals and R-IDs are negotiated. Body sections mirror the GOAL template so
> promotion is a move-and-fill.

## Problem

A project editor's list head ends in a "+" button that opens the "Add a field" dialog
(`src/cairn/web/templates/projects/list.html:105`). With a mouse it is 24 px square, centred in
the head's last 28 px track (`src/cairn/web/static/css/cairn.css:640` for the tracks, `:1196` for
the button). Under a coarse pointer, where the head still shows (720 px and wider; it is hidden
only on a phone, `:1985`), the touch rule makes every `.icon-btn` 44 px square (`:2102`). That
rule comes later in the file with the same specificity, so it wins over `.list__add-field`.

A 44 px button centred in a 28 px track reaches 8 px past each side. The head's column gap is
`--s2`, 8 px (`:40`, `:646`), so the button's box covers the whole gap before it. The last field
column's menu chevron already reaches into that gap: by touch it is 30 px wide (`:2198`) with a
44 px ring centred on it (`:2199`–`:2202`), so the ring reaches 7 px past the chevron. Where the
chevron sits at its column's end (a number column, or a name long enough to fill the column), the
ring ends 7 px into the 8 px gap, over the button's box. The chevron is positioned
(`position: relative`, `:2196`) and the button isn't, so the ring is painted on top: a tap on the
"+" button's left edge opens the column's menu instead.

**Confirmed from the CSS, not measured.** The list-sort review recorded "the touch overlap of
'Add a field', already on main" and left it for a seed (`spec/list-sort/REVIEW.md:220`). Smoke
step 14 checks that no head button's box enters another column's track, rings included; the
button's box stops exactly at the track's edge, so that check passes with the two sharing the gap.

## Why it was deferred

Found by list-sort's review and left out of that cycle as pre-existing on `main`: the button's
size predates list-sort, which only gave the chevrons their rings and checked that each ring ends
in the gap.

## Outcome / vision

By touch, the "+" button and the last column's chevron each own their own target: a tap anywhere
on either opens that control, and their targets don't overlap. The button keeps at least a 44 px
target.

## Sketch of the acceptance criteria

- **R1** — WHILE the pointer is coarse and the list head shows, the "Add a field" button's target
  SHALL NOT overlap any other control's target in the head, rings included, at any width and with
  field names up to 60 characters.
- **R2** — The button's target SHALL stay at least 44 by 44 px by touch.
- **R3** — With a mouse, the head SHALL look as it does today.

## Notes

- Likely fix: widen the head's last track by touch to fit the button, or keep the button 28 px
  and give it a ring that, like the chevrons', ends in the gap.
- Step 14's head checks are the place to pin it: add the "+" button to the targets they compare,
  by its box and not only by its track.
- Related: `spec/list-sort/` (the head's touch rings: TECH, review cycle 2's F5).
- Found by: `list-sort` review (`spec/list-sort/REVIEW.md:220`); checked against the CSS on
  2026-12-02.
