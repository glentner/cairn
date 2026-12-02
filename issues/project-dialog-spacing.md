---
status: adopted:project-dialog-spacing
kind: fix
appetite: small
lane: public
---

# The project dialog's visibility label sits on its switch, and "Colour" crowds the emoji box

> **Candidate, not a contract.** `code cairn feature` promotes it into `spec/{slug}/GOAL.md`,
> where appetite, non-goals and R-IDs are negotiated. Body sections mirror the GOAL template so
> promotion is a move-and-fill.

## Problem

In the new-project and project-settings dialog (`projects/form.html`), two labels crowd:

- **"Who can see it" overlaps the top of the switch.** The label is the `<legend>` of
  `fieldset.segmented`, and the fieldset itself is the grey pill (`background`, `padding`,
  `border-radius` on `.segmented`). A rendered legend sits on its fieldset's top edge, so the
  pill's background runs up behind the label. It shows most in the dark theme.
- **"Colour" sits against the emoji box.** `.field + .field` spaces fields, but the swatches
  fieldset follows `.project-form__name`, a `div`, so it gets no top margin.

## Why it was deferred

Reported by the maintainer on 2026-12-02 after #13 merged. The markup and these rules haven't
changed since early builds, and a screenshot from the spike's new-project slice shows both, so it
isn't a regression.

## Outcome / vision

Each label in the dialog sits above its control with the dialog's usual gap, in both themes, at
desktop and phone widths.

## Sketch of the acceptance criteria

- **R1** — The visibility label SHALL sit fully above the switch, clear of its background.
- **R2** — The Colour label SHALL have the same gap above it as every other field in the dialog.

## Notes

- Likely fix: put the pill styling on an inner wrapper around the two labels, not on the
  fieldset, so the legend is outside it; and give the swatches fieldset the field gap.
- Check other `fieldset.segmented` uses, such as the theme setting in Settings.
- Found by: the maintainer, 2026-12-02.
