# Review: field-ids-shared-names

## Cycle 1: blind, at de74cf1 (2026-12-03)

One fresh reviewer worked from:
- the GOAL;
- the rubric, without Verdict & loop;
- the mutation guide;
- the diff against bf6a7e8, with `spec/` excluded.

It ran the gate (pytest 5,200, exit 0). It swept 40 random API worlds and 8 MCP worlds for two
callers with different visibility, compared every read and write with base, counted statements
for the batched reads, checked the colour schema on both surfaces, and planted 17 mutants: 14
killed, 1 equivalent, 2 graded as coverage. Evidence is in `.local/review1/`.

| ID | Grade | Where | Finding |
|---|---|---|---|
| F1 | HIGH, CONFIRMED | `web/api/write.py` `_field_for`, the `Name #<id>` fallback before the shared-name refusal | A bare name two fields share that also reads as another field's `Name #<id>` silently writes that other field: Venue (1) plus two fields named "Venue #1"; writing "Venue #1" writes Venue. Base refused it. R4 unmet. |
| F2 | HIGH, CONFIRMED | `web/api/shape.py` `field_keys`, the long form built for every field | A field literally named "Note #3" (id 4), unique, beside a unique Note (3) is re-keyed "Note #3 #4", and writing "Note #3", which base showed and wrote to field 4, now writes Note. 47 such redirects in 40 worlds; also after a caller gains a home. R5 unmet. |
| M3 | LOW, coverage | `shape.py` | A field named with its own id is keyed `N #N`; no test pins it. |
| M8 | LOW, coverage | `fields.of_tasks` | No test pins archived fields out of API reads (base behaviour too). |
| M19 | equivalent | `of_tasks` ORDER BY | |

**Requirements.** R1, R2, R3, R6 met; R7 met except the docs' R4 sentence, which F1 breaks; R4
and R5 unmet. The batched reads are constant in rows (list 13, My Tasks 6), with no cross-task
leakage.

**Scope.** None.

## Foreman ruling (2026-12-03)

Changes requested.

F1 and F2 are one class: the write *parses* `Name #<id>` where a field's *literal name* should
decide, and the keys are built against long forms no read shows. Fix both by construction, with
one precedence rule stated once, in the code and in `docs/api.md`: **a literal name always beats
a parsed `#<id>` suffix.**

- **The write**, in this order and no other: (1) an integer id; (2) a key the map shows, exactly;
  (3) a literal name of a field the caller can see: if more than one field has it, refuse,
  naming their keys (R4); (4) only when no visible field has that text as its name, `Name #<id>`
  by id plus a name check (R5).
- **The keys:** a field is keyed by its bare name unless that name is shared, is digits naming
  another visible field's id, or equals a long key the map actually shows; computed to a fixed
  point (the reviewer's sketch is a fair start). No long form enters the clash set unless a read
  shows it.
- **Tests:** the reviewer's two cases on both surfaces, with the visibility variant (a caller
  gains a home between read and write), become regression tests that fail on de74cf1. Pin M3 (a
  field named with its own id keeps its bare name) and M8 (archived fields stay out of reads).
- The probe's base-vs-branch comparison re-run: report any redirect of a key base showed and
  wrote, each with the R-ID that sanctions it, or zero.

## Cycle 2: blind, at ac66015 (2026-12-03)

A fresh reviewer checked the fix (1d4f923..ac66015) against cycle 1's findings, the ruling and
Q4. Gate green (pytest 5,243). It re-ran cycle 1's sweep (92 of 92), a pure property check of
the key map and the write over 20,000 random adversarial field sets (no violation; the same check
on de74cf1 finds 1,329), and visibility variants on both surfaces; classified every write that
differs from base (13, all sanctioned by R1, R5 or Q4; cycle 1 had 47 redirects); argued the
fixed point's termination and uniqueness; and planted 18 mutants: 16 killed, 2 equivalent.
Evidence is in `.local/review2/`.

- **F1, F2:** fixed on API and MCP, with the visibility variants, each red on de74cf1.
- **LOW, CONFIRMED:** `update_task`'s description and `docs/mcp.md` still said a shared bare
  name is refused without Q4's exception.
- **Observation (sanctioned):** a key read earlier can name a different field after the task
  gains a home, when R1 then forces another field to that key. No keying meets R1, R5 and Q4 and
  avoids it.
- **Observation:** `_field_for`'s branch for a unique literal name is unreachable (a unique
  name not shown bare is caught by the id or the map); kept, since it states the ruled order.

## Cycle 3: foreman, at 7393614 (2026-12-03)

The description and `docs/mcp.md` now say a shared bare name is refused "unless `field_ids`
shows it", and both docs add: "Keys can change when a task gains or loses a home, so read before
you write." Words only. Ruff clean; `test_field_tools`, `test_mcp`, `test_api` and
`test_field_reach` pass.

**Verdict: approved.**
