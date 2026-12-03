# Review: held-search-choices

## Cycle 1: blind, at 1ad1a86 (2026-12-03)

One fresh reviewer worked from:
- the GOAL;
- the rubric, without Verdict & loop;
- the mutation guide;
- the diff against 1ebb682, with `spec/` excluded.

It ran the gate (pytest 5,255, exit 0) and the smoke alone under the lock (22 of 22, step 19
with 45 checks). It drove the real page on head and on base (base's `cairn.js` served in head's
place), holding, failing and reordering the follow-up asks, and planted 12 JavaScript mutants
against step 19: 8 killed, 4 survived (each equivalent, or an extra GET with no R-ID effect).
Evidence is in `.local/review1/`.

| ID | Grade | Where | Finding |
|---|---|---|---|
| F1 | HIGH, CONFIRMED | `cairn.js` `put` (`using`, `asking`, the queued `askAgain`) | R2 fails until the follow-up ask lands, and for good if it fails. The pick's redraw lands while the field still holds text, so its choices are kept; the answer's handler then clears the field, and only the ask for `""` clears the box. For one round trip the old choices (the picked task among them) show under an empty field, and a click on one posts again. On base no choices show and nothing is asked. A failed ask leaves them for good. |
| F2 | MEDIUM, CONFIRMED | `cairn.js` `askAgain` | The redraw's ask goes out through `htmx.ajax` before htmx settles the morphed node, which then drops the request from the node's data; `hx-sync="this:replace"` can no longer cancel it. With answers out of order an older one wins: a field holding `pickxq` showed the choices for `pick`, and a field the person had cleared showed two choices (R3). |
| F3 | LOW, CONFIRMED | `cairn.js` `askAgain` | The promise `htmx.ajax` returns is not caught: a failed ask logs an unhandled rejection the smoke's offline allowance doesn't match. |

**Requirements.** R4 and R6 met (open pickers in a row and in the pane, native selects,
`<details>`, the palette; the dialog closes only on its own answer). R1 met when answers arrive
in order. R2 not met under latency or a failed ask (F1); R3 not met with an ask already out
(F2). R5's checks look only after every request has finished, which hides both.

**Scope.** None beyond the GOAL.

## Foreman ruling (2026-12-03)

Changes requested. F1 to F3 are one class: the follow-up ask is a second request path beside the
control's own, decided and sent before the answer's own handlers and htmx's settle have run, so
its outcome rests on timing. Q1 already required that the ask must not bring choices back under
an empty field by construction, not by timing. Fix by construction:

- **What is in use is decided after the answer's own handlers.** A pick's answer clears its field
  before the redraw decides what to keep, so the cleared search is not in use: the morph draws it
  empty, as on base, and nothing is asked. Pick whichever ordering reads simplest (land the
  redraw after the answer's handlers, or decide in use there), not a special case for the pick.
- **The ask again is the control's own request.** It goes out the way typing or opening sends
  it, after the redraw settles, so `hx-sync` governs it like any other ask: the newest one shows,
  an older answer is dropped, and htmx handles a failure (no promise to catch). No sequence
  counter or second mechanism beside `hx-sync`.
- **Pin both in step 19:** look at the choices when the pick's redraw settles, with any follow-up
  ask held (R2); and release two asks' answers out of order, with text held and with the field
  cleared (R1, R3). Route the reviewer's `probe_search.py` S1 and `probe_race.py` checks there.
- The reviewer's two observations (`loadsInto` reading only the control's own `hx-target`) are
  hardening; leave them unless the construction above touches that code anyway.
