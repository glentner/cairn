# GOAL — A redraw keeps a typed search's choices, not only its text

> **Origin spec.** The *what* and *why* — the locked contract `code-review` grades against.
> The *how* lives in [`PLAN.md`](PLAN.md) and [`TECH.md`](TECH.md) (written by `code-plan`).

- **slug:** held-search-choices
- **kind:** fix
- **appetite:** small

## Problem

A person types in the pane's "Blocked by" search ("Add a task it waits on…") and its choices
show. If a redraw lands before they pick one (the answer to an edit made a moment before, such as
ticking a row in the list), the typed text stays but the choices go blank. They have to edit the
text to see them again, and nothing tells them why the list went away.

Reproduced at `53e6290` (`.local/held-search-choices/probe.py`, Chromium, 1440 px; waits on
responses and htmx idle, no sleeps). Type "ca" in Contract's pane: one choice, "Catering". Tick
another row; the redraw lands as a morph (a sentinel on `#view` survives). After it the field
still reads "ca" and the choices are `[]`.

The same probe looked at every control on the page that shows choices for what it holds:

| Control | Where | Through a redraw |
|---|---|---|
| Pane "Blocked by" search | `#pane`, inside `<main>` | **text kept, choices emptied** (this defect) |
| Search palette | `#palette`, a dialog outside `<main>` | text and results kept: a redraw never reaches it |
| Field pickers: single and multi select, person and team values | popovers in a cell or the pane | kept: an open picker's choices load again (the held rule's picker clause) |
| Assignee, people "+ Add", team, task homes, admin editors and members | native `<select>`s | kept: the choices come with the page, and a changed `<select>` is held |
| Add-field dialog | `#dialog` | not a search; the dialog closes on any redraw, by a separate rule (see the shaping report) |

So the blocker search is the only control today that loses something, and it is the only one
whose choices are filled by its own request into a region the page draws empty. The held rule
keeps what the person typed, and reloads an open picker's choices, but nothing says that the
choices a held field fetched belong to it too.

**Where it came from:** `task-dependencies` (#27, `e00d7ed`). The morph and its held rule landed
first, with `list-region-refresh` (#25, `547abf6`); #27 then added the first control whose choices
are fetched by a field the rule holds, and no R-ID of either cycle covered the pair. On #27's
parent the control doesn't exist, so the defect can't arise there.

## Outcome / vision

A search the person holds keeps its choices through a redraw, by the rule that already keeps
what they typed and reloads an open picker. The rule is stated once, in the morph's held-state
construction: a field the person holds keeps the choices it fetched. It names no control, so the
next search-with-choices someone adds (a person or project picker that filters as you type)
keeps its choices without code of its own. The comment above the rule says so in a sentence a
reader takes in at a glance.

## Acceptance criteria (the contract)

- **R1** — WHEN a redraw lands while the pane's "Blocked by" search holds typed text and shows
  its choices, the search SHALL show, after the redraw settles, the choices that text finds, as
  it did before the redraw, with the text kept (Q1).
- **R2** — WHEN the person picks one of the search's choices, the field SHALL be empty and no
  choices SHALL show once the pick's redraw settles, as today. (The pick's answer is itself a
  redraw that lands while the field still holds text, so R1's rule must not bring the choices
  back here.)
- **R3** — WHEN a redraw lands while the search is empty, or after the person has cleared it,
  no choices SHALL show after it.
- **R4** — The controls in the Problem's table that keep their state today (the palette, an open
  picker, the native selects) SHALL keep it after this change.
- **R5** — The browser smoke SHALL check R1 to R3 at desktop width and at 375 px, waiting on
  states (a response, the page settled), never on fixed sleeps (Q2).

## Non-goals (no-gos)

- The add-field dialog closing on a redraw it doesn't answer: a separate rule (`land()` closes
  `#dialog` on every redraw), reported as a candidate seed, not changed here.
- Keeping which choice the keyboard had highlighted: the blocker search has no keyboard
  highlight today.
- Any change to what the blocker search finds, its debounce, or its markup beyond what the rule
  needs.
- New search-with-choices controls: the rule should cover them (Outcome), but none is built here.

## Clarifications

- **Q1** — [NEEDS CLARIFICATION: after the redraw, are the choices those shown before it, or
  those the text finds now?]
  - (a) **Recommended.** Asked again for the held text, as an open picker's are; the choices on
    show stay until the new ones land, so the list never blinks empty. A redraw can change what
    the text finds (a task just trashed or renamed), and a picker
    already behaves this way, so the two read as one rule.
  - (b) Asked again, and the list may show empty for the moment the request takes.
  - (c) Kept exactly as they were, with no request; may offer a task the redraw has just made
    stale.
- **Q2** — [NEEDS CLARIFICATION: where does R5's browser check live, given `tests/browser/` is
  being changed by the Safari smoke cycle?]
  - (a) **Recommended.** In `tests/browser/redraw.py` (smoke step 19), beside its other "what a
    person is in the middle of" checks, which already run at both widths and need no new seed
    (every editable pane draws the search); the build merges after the Safari cycle lands, or
    rebases onto it.
  - (b) In `tests/browser/dependencies.py`, the control's own step.
  - (c) A new step file, to stay clear of both.

## Related materials

- Seed: [`issues/held-search-choices.md`](../../issues/held-search-choices.md)
- Probe: `.local/held-search-choices/probe.py` (untracked; its docstring has the run line)
- The held rule: `src/cairn/web/static/js/cairn.js`, the comment above `held` and
  `Idiomorph.defaults.callbacks.beforeNodeMorphed`
- The control: `src/cairn/web/templates/components/task_dependencies.html` (the field and its
  `.dep-add__choices`), `components/blocker_choices.html`, `routes/tasks.py` → `blocker_choices`
- Earlier contracts: `spec/list-region-refresh/GOAL.md` R2 (a redraw keeps the focused control,
  its text and caret: extended here to the choices a held field fetched, not changed);
  `spec/task-dependencies/GOAL.md` R1 (add a blocker by its title: unchanged)
