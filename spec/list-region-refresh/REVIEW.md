# Review: list-region-refresh

## Cycle 1: blind, at d9c07c4 (2026-12-02)

One fresh reviewer worked from the GOAL, the rubric (without Verdict & loop), the mutation guide
and the spec-excluded diff against `origin/main`. It ran the gate and the full smoke (19 steps,
green), drove the real program in Playwright at 375 and 1440 px on a throwaway server, and
planted 14 mutants. Evidence is in `.local/review1/`.

**Verdict: changes requested.**

| ID | Grade | Where | Finding |
|---|---|---|---|
| F1 | MEDIUM, CONFIRMED | `layouts/app.html:27`, `routes/tasks.py` `redraw` | A change queued behind a pane being opened goes out carrying the old pane's URL. Its answer redraws the old pane over the new one, or empties it, while the address bar names the new task. 3/3 with the GET held (`probe_queue.py`). This breaks R1. |
| F2 | MEDIUM, CONFIRMED | `layouts/app.html:27` | Every request from the view and the pane queues behind an upload. Opening a row or ticking one does nothing until the upload ends, then all of it fires at once (`probe_browser.py`). |
| F3 | MEDIUM, CONFIRMED | `static/js/cairn.js:350-364` | The morph overwrites state the person holds in the page. An unsent URL in "Add link" is wiped and its `<details>` closes; a History section the person closed reopens; an open column menu loses its position. The notes draft is kept only because it is a textarea. |
| F4 | LOW, CONFIRMED | `tests/browser/redraw.py` (phone-drag) | The phone's drag check is an `ok` that asserts nothing, though R2 asks for it at 375 px. The behaviour itself is right (the reviewer's probe). |
| F5 | LOW, CONFIRMED | (tests) | Surviving mutants. M2: the redraw's pane visibility guard is untested; without it, a pane on a task the viewer can no longer see answers 500 after the write. M6: the `/api/v1/attachments/<id>/file` gzip exclusion is untested. M9: the new row's flash (Q3) is unpinned. |
| F6 | MEDIUM, CONFIRMED | `AGENTS.md`, `docs/architecture.md` | `tests/bench/redraw.py` is a new runnable bench, named in neither, while the search bench is named in both. |
| F7 | LOW, PLAUSIBLE | `README.md:94`, vendored `idiomorph-ext.min.js` | The README says 0BSD, the GOAL says BSD, and the vendored file carries no licence notice. |

**Requirements.** R3–R7, Q5 and Q (build) met. R1 met except under F1. R2 met except F3, and at
the phone's drag (F4). The gzip exclusions hold (the reviewer's probe). Mutants killed: 10 of
14. M12 is equivalent.

**Scope.** The view and column routes now answer with `redraw` too, and `current_list` is gone.
This follows from R1 and Q (build), so it is accepted, not creep.

## Foreman ruling (2026-12-02)

F1 and F2 are one class: the single queue on `<main>` holds reads behind changes and sends a
change with the page state from when it was clicked. F3 is one class: the morph overwrites state
the person holds and hasn't sent. Each is fixed by one rule, not by a patch per instance.

1. **One staleness rule for both regions (F1).** A request carries what the list and the pane show
   when it is actually sent (`Cairn-List`, and the pane's URL beside it). The answer names both.
   `beforeSwap` morphs a region only if it still shows the same thing. If it doesn't, that
   region's part of the answer is dropped, which the list's guard already does.
2. **Changes take turns; reads never wait (F2).** Only requests that change something queue on
   `<main>`. Opening or closing a pane and moving between views go straight out. With rule 1, a
   change answered after a read is safe. An upload is a change, so changes wait for it, but
   opening a row never does.
3. **The morph never undoes what the person holds (F3).** These survive a redraw:
   - any form control whose value differs from its default, of any type;
   - a `<details>`'s open or closed state;
   - an open menu's position.

   This rule replaces the textarea and text-input special case.

F4–F7 are fixed:
- F4: the phone drag check asserts what the reviewer's probe showed.
- F5: tests kill M2, M6 and M9; the reviewer's probes may be adopted.
- F6: the bench is named in `AGENTS.md`'s commands and in `docs/architecture.md`.
- F7: check idiomorph 0.8.0's licence at its source, and say it right in the README. If the
  licence needs its notice shipped, prepend the notice to the vendored file.

## Cycle 2: foreman-scoped, at acacb0a (2026-12-02)

The remediation is small and follows the ruling, so the foreman verified it against cycle 1's
own evidence instead of running a fresh blind pass. R1 (d6d65fd, goldens 4c8ac66) and R1b
(acacb0a) add net +97 production lines, under the ~+120 bound. No rule needed a second rule.

**R1b (foreman addendum to rule 2).** The builder found that dropping the queue for reads also
dropped their order: pane A's late answer could overwrite B. Rule 2 now reads "changes take
turns; a read never waits, and the latest read of a region of `<main>` wins". The earlier read's
answer is dropped at `htmx:beforeOnLoad` rather than aborted, because htmx logs an abort as a
console error; accepted. Its one limit, a pane opened while a view read is in flight keeps the
old list until the next redraw, is the last click winning, and is accepted.

**Re-run of cycle 1's probes** (`.local/review2/`):

| Finding | Probe | Cycle 1 | Cycle 2 |
|---|---|---|---|
| F1 | `probe_queue.py`, GET held, pane before | pane shows 58, address /t/8 (3/3) | pane shows the opened task, address agrees (3/3) |
| F1 | `probe_queue.py`, GET held, no pane before | pane empty (3/3) | pane shows the opened task (3/3) |
| F1 | `probe_queue.py`, not held | right (4/4) | right (4/4) |
| F2 | `probe_browser.py` upload-blocks | pane GET held behind the upload | pane GET sent at once, tick waits |
| F3 | link-draft, link-draft-named, history-fold, menu-position | wiped / reopened / moved | kept in all four |
| F4 | phone-drag | (no assertion) | held mid-drag, landed after drop; now asserted in step 19 |

`probe_queue.py` stops on a sign-in wait after its tenth case in both cycles (probe harness, not
the app). `probe_http.py`'s completed-task case sends the old `HX-Current-URL` and not
`Cairn-Pane`, so it fails by protocol change; the same case, sending `Cairn-Pane`, is now
`tests/test_redraw.py::test_completing_the_open_task_hides_its_row_and_keeps_its_pane`.

**F5–F7.** M2, M6 and M9 each killed by a new test (builder's runs, `.local/r1/mutants-final.txt`).
The bench is named in AGENTS.md and `docs/architecture.md`. Idiomorph 0.8.0 is 0BSD, which asks
for no notice; the README says so.

**Accepted side effect.** The attachment trash stays open after a Restore, as rule 3 says.

**Gate** (builder, final tree, under the smoke lock): pytest 4944 passed, 153 s; full smoke, 19
steps, 245 s; ruff, spec-id scan, `gone.sh`, `lines.sh` clean. The browser tick at 300 rows fell
from about 108 ms (P4) to 84 ms (MEASURED.md).

**Verdict: approved.**
