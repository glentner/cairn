---
status: unshaped
kind: fix
appetite: small
lane: public
---

# Search's excerpts fold words as the index does

> **Candidate, not a contract.** `code cairn feature` promotes it into `spec/{slug}/GOAL.md`,
> where appetite, non-goals and R-IDs are negotiated. Body sections mirror the GOAL template so
> promotion is a move-and-fill.

## Problem

Search decides what matches with the index's tokenizer (unicode61, `remove_diacritics 2`), and
since review cycle 2 it decides which query words are repeats the same way
(`cairn.db.search.reading`). Where a result's excerpt starts, and which of its texts is shown (a
task's title or its notes, a team's name or its description, a person's display name, username
or email), is still decided by a Python fold (NFKD, accents dropped, casefolded), which folds
more than the index does: `ß` reads as `ss`, and Greek accents are dropped.

So the excerpt can centre on a word the index didn't match. A task with "Straße" early in its
notes and "strassburg" later, found by `strass`, shows the window around "Straße". What is found,
and for whom, is not affected: only which window of text is shown.

## Outcome / vision

The excerpt, and the choice of text it comes from, find the matching word exactly as the index
read it, in every script.

## Notes

- Found by: `search` remediation 2 (`spec/search/TECH.md`, Build amendments, review 2), while
  fixing review 2's G2 (repeats decided by Python's fold).
- The words' side already asks the tokenizer (`reading`, `tokenize`); a per-character reading
  of the text, cached like `_fold_char`, would let `_locate` use it. Mind the bench: notes run to
  thousands of characters.
