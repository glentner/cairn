
## Cycle 1: the foreman's check, at ee2f5d7 (2026-12-04)

No blind review: the maintainer asked this week's work to run lean on tokens, and the change
touches no path on AGENTS.md's high-blast-radius list (CI's script and workflow, their tests,
AGENTS.md § 9). The foreman checked instead:

- **Evidence on real runners** (`verify/ci_evidence.py`): cold 47288405886/1 kept and saved every
  set; warm 47381819178/1 installed every browser from the cache with no mirror contact
  (Chromium 13.6 s, WebKit 23.6–24.6 s, against medians of 18.7 and 36.1 s); 47381819178/2's
  re-run on another cloud found the set didn't fit its base packages and fell back to the mirror
  as designed, smoke green. Main's run 47381550288, without this change, stalled 13 minutes in
  WebKit's install and timed out: the class this cycle removes.
- **The fallback's wording:** `from_cache` returns 2 for a sound set that doesn't fit the runner,
  and the warning says so without the `gh cache delete` advice, which a damaged set still gets.
- **Gate:** ruff, shellcheck, actionlint, `verify/workflow.py` (worst case inside each job's
  timeout), the shards' partition, pytest; all green after merging main.

Deferred, recorded in TECH's ledger: a hash of the runner's base packages in the key, so each
cloud keeps its own set.

## Foreman ruling (2026-12-04)

Approved.
