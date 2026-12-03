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
| Add-field dialog | `#dialog` | not a search, but the dialog closes on any redraw, what was typed in it lost (Q3) |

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
- **R6** — WHEN a redraw lands while the app's dialog is open (adding a field), and the change it
  answers was sent from outside the dialog, the dialog SHALL stay open with what was typed in
  it. A change sent from inside the dialog (the field added) SHALL still close it, as today. The
  browser smoke SHALL check both at desktop width (Q3).

## Non-goals (no-gos)

- Keeping which choice the keyboard had highlighted: the blocker search has no keyboard
  highlight today.
- Any change to what the blocker search finds, its debounce, or its markup beyond what the rule
  needs.
- New search-with-choices controls: the rule should cover them (Outcome), but none is built here.

## Clarifications

- **Q1** — After the redraw, are the choices those shown before it, or those the text finds
  now? — **A:** (a), asked again. A held search field asks again for its text by the same
  mechanism the open picker already uses (one rule for both, not a second one beside it), and
  the choices on show stay until the new ones land. R2 stands: a pick clears the field and its
  choices, and the ask must not bring choices back under an empty field; that holds by
  construction (the ask is for what the field holds when it is sent), not by timing. (resolved
  2026-12-03, foreman's ruling.) *Not chosen:* (b) asked again, the list blank meanwhile; (c)
  kept as they were, with no request.
- **Q2** — Where does R5's browser check live? — **A:** (a), `tests/browser/redraw.py` (smoke
  step 19); merge the Safari smoke cycle first if it lands first. (resolved 2026-12-03,
  foreman's ruling.)
- **Q3** — The add-field dialog closes on any redraw that lands while it is open (`land()` in
  `cairn.js` closes `#dialog` unconditionally, though its comment says "an open dialog whose
  change this answers"); found by this cycle's survey, probe case 5. In scope? — **A:** yes, as
  R6, provided the fix is the narrow condition its comment already states (close only the
  dialog whose change this answers), a few lines, with a step-19 check; otherwise filed as a
  seed. It is the second "a redraw loses what a person is in the middle of" finding in this
  area. (resolved 2026-12-03, foreman's ruling.) The plan confirmed the narrow condition fits:
  see PLAN.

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
