# PLAN — A redraw keeps a typed search's choices, not only its text

> **Status:** Draft for review · **Last updated:** 2026-12-03
> **Authoritative technical design.** The *how*. Vision/contract is [`GOAL.md`](GOAL.md);
> the phased executable roadmap is [`TECH.md`](TECH.md). Lean plan (`kind: fix`, appetite
> small): no `research/` briefs; the drafted red tests and the prototype are in
> [`research/`](research/).

## 1. Summary

The morph's held-state rule gains one notion, a **control in use that loads what it shows**: an
open picker (today's special clause) or a field the person holds that fetches its choices (the
"Blocked by" search). While a redraw merges, what such a control loads into is left as shown;
once the change's answer has been handled, the control asks again for what it holds *then*, by
its own request. The picker's clause becomes this rule, so there is one rule for both. A pick
clears its search in the answer's own handler, before the ask is sent, so the search asks for
nothing and its choices go; the field's own `hx-sync="this:replace"` makes the newest ask the
one that shows. Separately (R6), `land()` closes the app's dialog only when the change it
answers was sent from inside it, as its comment already says.

## 2. Design

All production code is in `src/cairn/web/static/js/cairn.js`, around the held rule (the comment
above `held`, `beforeNodeMorphed`, `put`, `land` and the two places that call `land`).

**A control in use** — `inUse(node)`: `node.matches(":popover-open") || held(node)`, taken over
the elements with `hx-get` in the region a redraw merges into. Today that finds exactly two
kinds: an open `.pop` picker (`components/field_cell.html`) and the blocker search's `<input>`
when it holds typed text (`components/task_dependencies.html`). Task rows carry `hx-get` but are
neither open popovers nor fields. **What it loads into** — `loadsInto(node)`: its `hx-target`
when that names an element, else itself (`hx-target="this"`, the picker).

**In `put(redraw)`**, before `htmx.swap`: collect the controls in use (`using`) and a map
`asking` from what each loads into to the control. **In `beforeNodeMorphed`**: a node in
`asking` returns `false`, so it and what it shows stay as they are (no blank). This replaces the
`.pop[hx-get]:popover-open` clause, which made the same `return false` and sent its ask from
inside the morph. **After the swap**: `asking` is emptied, and `queueMicrotask` asks each
control still on the page again: `htmx.ajax("GET", node.getAttribute("hx-get"), { source: node })`.
With `source` alone, htmx takes the control's own `hx-target`, `hx-swap`, `hx-sync` and values
(the field's `q`), so the ask is exactly what opening the picker or typing sends.

**Why a microtask, and why "ask again" rather than "ask if still held".** A redraw is merged
from inside htmx's handling of the answer (`htmx:beforeSwap` → `land` → `put`, or `stillHere`'s
`htmx:beforeOnLoad`), and the answer's own `htmx:afterRequest` handlers run after it in the same
task: the add control's `hx-on::after-request` clears the field after a successful pick, and
reaches the control even when the pick's button has left the page (htmx's hierarchy). A
microtask queued in `put` runs when that task ends, so the ask is made for what the field holds
after the pick's clear. That ordering is the event loop's, not a timer's. The ask is made
whatever the field holds then (the empty search answers with no choices,
`routes/tasks.py` → `blocker_choices` → `search_for`'s blank `q`), because skipping it would
leave the region kept by the merge showing the old choices under an empty field, and because a
newer ask from the field is what supersedes an older one still on its way (`this:replace`): an
ask for "pick" sent by an earlier redraw can't land after the pick's ask for nothing.

**The dialog (R6).** `land(xhr, html, from)` gets the element the change was sent from:
`event.detail.elt` in the `htmx:beforeSwap` handler, `event.target` in `stillHere`. It closes
`#dialog` only when `dialog.contains(from)`. The add-field form (inside the dialog) still closes
it; a tick sent before the dialog opened no longer does. A control that has left the page is
contained by nothing, so its late answer leaves the dialog alone. The other redraw answers
(`routes/fields.py`'s column moves and removal from a column menu, `views.py`'s view menu,
`refresh_list` on a field dialog's close, attachments) are sent from outside the dialog, or
from a dialog already closed, so nothing they did changes.

**Docs.** `docs/architecture.md`'s paragraph on the merge ("an open menu or picker") names the
typed search with the picker, and the dialog rule. The comments above `held` and `land` say the
same, each in a sentence.

### Design fit

- **Seam:** the morph's held-state construction in `cairn.js` (`held`, `beforeNodeMorphed`),
  fed by `put`, which every redraw passes through.
- **Adds:** one concept, a control in use that loads what it shows: what it loads into stays,
  and it asks again, once the answer is handled, for what it holds then.
- **Cost:** +12 / −4 code lines for R1–R4 and +5 / −4 for R6, +17 / −8 in all, comments apart
  (counted on `research/prototype.patch`), all in `cairn.js`; tests in `tests/browser/redraw.py`
  only.
- **Case analyses:** none grown. The picker's clause is folded into the general rule rather
  than a search clause added beside it.
- **Deleted:** the `.pop[hx-get]:popover-open` special case in `beforeNodeMorphed`, and its
  explicit `target`/`swap` (the control's own attributes say the same).

### Requirement → design map

| R-ID | Design element(s) that satisfy it |
|------|-----------------------------------|
| R1 | `inUse` (a held field), `asking` (its choices skipped by the morph: no blank), the microtask ask with `source` (asked again for the text) |
| R2 | The ask is made after the answer's handlers (microtask), for what the field holds then (nothing), newest ask wins (`this:replace`) |
| R3 | A field not held is not in use: its choices are morphed to what the page draws (none) |
| R4 | The picker is the same rule (`:popover-open`); the palette is outside `<main>`; selects keep `held` as before |
| R5 | `tests/browser/redraw.py` → `held_search` at both widths; `picker_kept` (desk) guards R4's picker |
| R6 | `land(…, from)` and `dialog.contains(from)`; `tests/browser/redraw.py` → `dialog_kept` (desk) |

## 3. Invariant gate (AGENTS.md constitution check)

Touched: § 8 (the interface), § 9 (tests), § Conventions; the profile's `coupled core` entry
for `src/cairn/web/static/`. No high-blast-radius path is touched.

- § 8, "A change to a task answers with the page … morphed in": unchanged; the server draws as
  before and no route learns where a change came from. The dialog rule reads where the change
  came from on the client only, to decide what the *client* closes, which § 8 doesn't govern.
- § 8, "Built for every width": the checks run at 1440 and 375 px; no new control.
- § 8, the search palette reads `search_for` only through `/palette`, and the blocker choices
  through `/t/<id>/blockers/choices`: the ask goes to that same route; nothing new reads search.
- § 9: the smoke binds 127.0.0.1, uses invented names (a Picnic of Ada's), and makes its own data.
- Coupled core: `assets.VERSION` is a digest of `static/`, so the changed script is served under
  a new version with no edit; the service worker precaches by that version.
- § Conventions: the user-visible change updates `docs/architecture.md` in the same commit;
  comments say why; no spec ids in `src/` or `tests/`.

### Deviation justifications

| Deviation | Why needed | Simpler alternative rejected because |
|-----------|-----------|--------------------------------------|
| After a pick, the old choices stay on show until the empty ask answers (one round trip), where today the morph empties them at once | The merge can't know the field will be cleared: the clear runs after it, in the answer's own handler | Clearing the field before the merge (`hx-on::before-swap` on the add control) takes away the linger, but misses the path where the pick's button has left the page (`stillHere`, no `beforeSwap`), lets an older ask land after the pick, and adds a second rule in a template the pane-rights cycle is changing. Drawing the region as the page drew it when the control is no longer in use is a third branch and still lets an older ask land late. R2's end state holds once the page settles; the smoke waits for that state |

## 4. Rabbit holes (resolved)

- **Does `htmx.ajax` with `source` alone send what the control's own trigger sends?** Yes, in
  the vendored htmx 2.0.11: the target and swap come from the source's attributes when none are
  given, its values (the field's `q`) are included, and `hx-sync` applies to it. The prototype
  shows the field's choices reloaded for its text and the picker's reloaded into itself
  (`research/prototype.patch`; step 19 green).
- **Ordering of the pick's clear and the ask.** `htmx:afterRequest` (and its hierarchy re-fire
  on a parent when the button has left) runs synchronously after the swap in the xhr's `onload`;
  a microtask queued in `put` runs after `onload` returns. Mutant `sync-ask` (ask inside `put`)
  is red on the pick check; see below.
- **A name clash.** `cairn.js` already has `ask` (the soft confirm). The prototype's first cut
  reused the name and the script failed to load; the helper is `askAgain`.
- **Adversarial pass (run by the planner, against the prototype and the drafted checks).** Eight
  mutants of the prototype, each run against step 19 alone, all red
  (`.local/held-search-choices/mutants.log`): `sync-ask` (the ask sent inside `put`) and
  `ask-only-in-use` (no ask once the field is cleared) on the pick check, the old choices left
  under the empty field; `no-skip` on "blank for a moment"; `no-ask` on "not asked for again";
  `search-out` and `picker-out` (each control dropped from `inUse`) on their own checks;
  `dialog-always` and `dialog-never` on the two dialog checks. `picker-out` first went red by a
  30 s locator timeout; the picker check now reads the taken choice without waiting, and goes
  red on "blank for a moment, its choices (3 then 0), the choice taken". The
  questions asked of the checks: does "choices kept" pass on a page that blanks and refills? (A
  `MutationObserver` flags any moment with no choice, and the count of choices requests proves
  the ask.) Does the pick check pass while a late ask is still on its way? (It waits for the
  blocked-by entry, then for nothing htmx sent to be out, so the microtask's ask has been sent
  and answered before it reads.) Does the dialog check pass because the tick never landed? (It
  waits for the ticked row to leave first.)

## 5. Risks & open questions

- The linger after a pick (deviation row): on a local server it is a few milliseconds.
- `stillHere`'s `from` is a control that has left the page, so a late answer to a change sent
  from a dialog whose content has since been replaced leaves the dialog open. That is the rule
  as the comment states it (the dialog has moved on), and no current flow does it.
- `tests/browser/` is also changed by the Safari smoke cycle; that branch has no changes to
  `redraw.py` yet. If it lands first, merge it before P2's gate.
- The pane-rights cycle changes the pane templates; this plan edits none of them.

## 6. Verification strategy

- P1: ruff, then smoke step 19 alone (`uv run python -m tests.browser.redraw --port 9082`, this
  cycle's port, never the smoke's), whose new checks are red on the base for the stated reasons
  (`.local/held-search-choices/red-base.log`: "the choices … then [], blank for a moment, not
  asked for again"), and the spec-id scan.
- Each phase's gate was dry-run on its own tree: P1's on the P1 prototype with only P1's checks
  (green, `.local/held-search-choices/dry-p1-gate.log`), step 19 on the P2 prototype with every
  check (green, `proto-p2.log`). The full suite and smoke are owed by P2's own gate, run in this
  same session.
- P2: the profile's full verify, the smoke under the shared lock, with the spec-id scan; the new
  dialog check is red on the P1 tree ("the dialog open False",
  `.local/held-search-choices/proto-p1.log`).
- What no gate sees: how the kept choices and the linger after a pick look to a person, at both
  widths. P2's body has a checklist item to look at it in a throwaway and say what was seen.

---

*Backing evidence: [`research/prototype.patch`](research/prototype.patch),
[`research/red-tests-p1.patch`](research/red-tests-p1.patch),
[`research/red-tests-p2.patch`](research/red-tests-p2.patch).*
