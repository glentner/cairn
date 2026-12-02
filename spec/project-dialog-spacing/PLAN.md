# PLAN — The project dialog's labels sit clear of their controls

> **Status:** Draft for review · **Last updated:** 2026-12-02
> **Authoritative technical design.** The *how*. Vision/contract is [`GOAL.md`](GOAL.md);
> the phased executable roadmap is [`TECH.md`](TECH.md). The prototype this plan was dry-run on is
> [`research/prototype.patch`](research/prototype.patch).

## 1. Summary

Two small corrections, each at its cause. The visibility switch's pill moves from the fieldset to
a `div.segmented` inside it, so the legend sits above the pill instead of on it. The dialog's
fieldset reset stops zeroing block margins, so the swatches fieldset takes the form's `.stack` gap
like any other child. One phase; two files, net two production lines.

## 2. Design

Root causes, confirmed by the gate's dry run on `main` (`9f100dc`, all 16 dialog cases red):

- **The label on the switch.** In `projects/form.html` the legend belongs to
  `fieldset.field.segmented`, and `.segmented` paints the pill (background, padding, radius) on
  that same fieldset. A rendered legend sits at its fieldset's top edge, so the legend's top equals
  the pill's top and the pill's background is behind it.
- **"Colour" with no gap.** The form is a `.stack` (`.stack > * + * { margin-top: var(--s3) }`,
  specificity 0,1,0), but `.dialog fieldset { margin: 0; … }` (0,1,1) outranks it, so the swatches
  fieldset gets no top margin. The visibility fieldset still gets its gap only because
  `.field + .field` (0,2,0) outranks the reset in turn; the swatches fieldset follows
  `div.project-form__name`, not a `.field`, so nothing restores it.

Changes:

1. **`src/cairn/web/templates/projects/form.html`:** the visibility fieldset becomes a plain
   `fieldset.field` holding the legend and a `div.segmented` that holds the two radio labels. The
   radios stay grouped by the fieldset and named by the legend, so what assistive tech announces
   and what the form posts don't change. This is the shape `fields/add.html` already uses (legend,
   then a `div.kinds` of choices).
2. **`src/cairn/web/static/css/cairn.css`:**
   - `.dialog fieldset { margin: 0; … }` becomes `margin-inline: 0`: it still removes the
     browser's 2 px side margins, but leaves block margins to the form's spacing rules, so every
     fieldset in a dialog spaces like any other field. A one-line comment says why.
   - `.segmented legend { margin-bottom: var(--s2); }` is deleted: no `.segmented` holds a visible
     legend any more (Settings' theme legend is `sr-only`, absolutely positioned, so its margin
     never moved anything). The visibility legend takes the `label, .label` rule's `--s1` below
     it, the same as Emoji, Name and Colour.

The theme switch in Settings (`account/theme_form.html`, `.theme-switch`) is not touched: it is a
`fieldset.segmented` with a hidden legend, and keeps the pill on the fieldset.

### Design fit

- **Seam:** the dialog's form markup and its two existing CSS rules (`.dialog fieldset`,
  `.segmented`).
- **Adds:** nothing new; `.segmented` is "the pill around a set of choices", which is how Settings
  already uses it, and a dialog fieldset spaces like any other field.
- **Cost:** +9 / −7 production lines in the prototype, net +2: the template's wrapper and the
  re-indent of the two labels inside it, one CSS rule changed with a comment, one deleted. The
  gate script under `spec/` apart.
- **Case analyses:** none grown. The by-construction choice is taken for the gap: the reset stops
  fighting the stack, rather than a new `.project-form__name + .field` rule beside it.
- **Deleted:** `.segmented legend`, which only existed to space a legend inside the pill.

### Requirement → design map

| R-ID | Design element(s) that satisfy it |
|------|-----------------------------------|
| R1   | `projects/form.html`: the pill is `div.segmented` inside `fieldset.field`, below the legend; the fieldset paints no background |
| R2   | `cairn.css`: `.dialog fieldset` resets only inline margins, so `.stack > * + *` gives the swatches fieldset the same `--s3` the visibility fieldset gets from `.field + .field` |
| R3   | `account/theme_form.html` and `.theme-switch` untouched; the deleted `.segmented legend` rule never moved the theme switch's `sr-only` legend |

## 3. Invariant gate (AGENTS.md constitution check)

Walked before the design and again after it; the change touches only § 8.

- **§ 8 The interface: built for every width (B18).** Touch targets keep 44 px on a phone (the
  `.segmented span` rule is unchanged and still matches); no input changes size; the gate checks
  both widths.
- **§ 8: every URL loads by itself; service worker precaches `assets.SHELL` by `VERSION`.**
  Untouched: `VERSION` digests `static/`, so the stylesheet's URL changes by itself (coupled core:
  `static/` with `assets.py`; nothing to edit in `assets.py`).
- **§ 2 Editing: templates draw from the same rule.** The visibility control is still inside
  `{% if can_change_visibility %}`; only its inner markup changes.
- **§ 9 Tests: made-up people only; servers on 127.0.0.1.** The gate seeds `step10.seed`'s
  invented people and serves on 127.0.0.1:8911.
- **§ Conventions.** No user-visible behaviour, setting or API changes, so no README or `docs/`
  edit; not a design change, so no § Invariants edit; no module added.

### Deviation justifications

| Deviation | Why needed | Simpler alternative rejected because |
|-----------|-----------|--------------------------------------|
| —         | —         | — |

## 4. Rabbit holes (resolved)

Lean path: `kind: fix`, `appetite: small`, no high-blast-radius path, root cause known; no
research fan-out, and no adversarial review (the deliverable isn't a gate).

- **Is the seed's diagnosis right?** Mostly: the pill-on-the-fieldset cause is as the seed says;
  for the gap, the deciding rule is `.dialog fieldset { margin: 0 }` beating `.stack`, not only the
  missing `.field + .field`. Fixing the reset is smaller than adding a sibling rule.
- **Does the reset change reach other dialogs?** The only other dialog fieldset is
  `fields/add.html`'s, a `fieldset.field` after a `div.field`, which already gets `--s3` from
  `.field + .field`; the browser gives fieldsets no block margins, so dropping the block reset
  adds nothing there. The team form's swatches (`admin/team_colours.html`) render on the admin
  page, outside `.dialog`, and are untouched.
- **Should Settings' theme switch move to a wrapper too?** Rejected: its legend is hidden, so the
  pill on the fieldset is correct there, and moving it would need fieldset resets in Settings for
  no visible change (and R3 asks for no change).
- **Prototype.** `research/prototype.patch` (against the GOAL commit): the gate went from 16 dialog
  FAILs on `main` to all ok, including the theme switch's pixel comparison.

## 5. Risks & open questions

- **No durable test is added.** The gate is a `spec/` record after merge, not CI. A regression
  here is cosmetic and would show in the smoke's `--shots` pictures; a CSS geometry assertion in
  the smoke would cost a few lines on every CI run for that. Recommended: none, per the decision
  to keep tests in proportion; Geoffrey may ask for one at the gate.
- **The legend's gap below shrinks from 8 px to 4 px.** That matches every other label in the
  dialog, which is the GOAL's outcome; a reviewer comparing to `main` will see it move.

## 6. Verification strategy

- `spec/project-dialog-spacing/verify/dialog_layout.py` (run with `-I`) seeds a throwaway data
  directory, serves this tree on 127.0.0.1:8911, and for light and dark at desktop and phone width
  opens both the new-project and the settings dialog and measures: the legend ends at or above the
  pill's top and its fieldset paints no background (R1); the gap above "Colour" equals the gap
  above "Who can see it" and is more than zero (R2). It renders Settings' theme switch with this
  tree's stylesheet and with the base's (served in its place by route) and requires identical
  pixels, checks `theme_form.html` is the base's, and picks Dark then System (R3). The base is
  `${GATE_BASE:-$(git merge-base HEAD origin/main)}`, so it is squash-safe.
- The profile's `verify` in full (ruff, pytest, the browser smoke), since the smoke's step 2
  drives the same dialog through `.segmented label:has(input[value=…])`.
- **What no gate sees:** whether it looks right. The gate's `--shots DIR` saves each dialog; a
  person looks at the dark-theme desktop and phone shots once, at review.
