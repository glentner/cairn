---
status: unshaped
kind: feature
appetite: big
lane: public
---

# Search ignores the accents of every script

> **Candidate, not a contract.** `code cairn feature` promotes it into `spec/{slug}/GOAL.md`,
> where appetite, non-goals and R-IDs are negotiated. Body sections mirror the GOAL template so
> promotion is a move-and-fill.

## Problem

Search ignores case and accents, but only the accents its index folds. The index's tokenizer
(unicode61, `remove_diacritics 2`) drops the diacritics of Latin script and keeps every other
script's marks. So `σισ` doesn't find "Σίσυφος": the Greek tonos on its second letter counts,
and a person who types Greek without accents, as many do, finds nothing. The same holds for the
marks of other scripts the tokenizer doesn't fold.

The search cycle ruled that this is what "accents" means for now (its GOAL, Q13 (a)), and
`docs/api.md` says so.

## Outcome / vision

A word typed without its accents finds the word with them, in any script people write Cairn's
text in, as it already does for Latin.

## Notes

- Found by: `search` review cycle 3 (H4), ruled as Q13 (a); this seed is Q13's option (b).
- The index's tokenizer is declared by the search migration for all five tables and read by
  `cairn.db.search.TOKENIZER`; query words are read by the same tokenizer (`reading`), so the
  two stay together. Folding more means a different tokenizer (a custom one, or a fold applied
  to the text before it is indexed), a migration that rebuilds the five tables, and the
  excerpts' fold kept in step (`issues/search-excerpt-fold.md`).
- Mind the bench (`uv run python -m tests.bench.search`) and the save cost: both are measured
  against the current tokenizer.
