# 04 — What the redraw costs, on the base tree, at R7's workload

Measured on `$WT` as branched (no source edits), in process, on a laptop (Apple M-series, M2 Pro),
CPython 3.14. Workload: one public project, 300 top-level rows in 3 sections (100 each), 2
parents open in the viewer's view with 5 subtasks each (310 rows drawn), two columns (a text
"Venue" on half the rows, a single select "Stage" on two thirds), due dates on a third, a pane
open on one of the open parents (`HX-Current-URL: …/t/<parent>`). Median of 21 runs, two runs
of the bench agreeing within 10%.

| # | Request | Server time | Body | gzip -6 | Statements (21 / 201 / 300 top rows) |
|---|---------|------------:|-----:|--------:|------------------|
| a | htmx `GET /p/<id>` (list, empty pane) | 33–34 ms | 743 KB | 29 KB | 17 / 17 / 17 |
| b | `POST /p/<id>/view/reset` → `current_list` (list + pane), incl. its tiny write | 34–36 ms | 755 KB | 31 KB | 48 / 49 / 50 |
| c | today's tick from a row (`/t/<id>/complete`, `done=1, from=row, p=<id>`), pane open | 1.4–1.6 ms | 2.3 KB | 0.9 KB | 39 / 40 / 41 |
| c′ | same, ticking an open parent's subtask row | 1.4–1.8 ms | 5.2 KB | 1.2 KB | — |
| d | htmx `GET /t/<parent>?p=<id>` (pane alone) | 1.4–1.7 ms | 12 KB | 2.9 KB | 36 / 37 / 38 |
| — | floor: `POST …/view/fold` (204, no body) | 0.75–0.94 ms | 0 | — | — |
| — | floor: `GET /healthz` | 0.45–0.58 ms | 26 B | — | — |

- **Size is linear in rows:** ≈ 2.3 KB of HTML per row with two columns (93 KB at 31 rows drawn,
  514 KB at 211, 743 KB at 310), most of it markup and indentation repeated per row (the tick,
  the title input, one `fval` per column, a popover stub). It compresses ~25×.
- **Time is rendering:** cProfile puts nearly all of (a) under Jinja's render of
  `projects/list.html`; the reads are not the cost. Time also grows with rows (~0.1 ms a row).
- **Statements:** (a) is flat at 17 for 20, 200 and 300 rows, so § Invariants 2 / R7's "same
  number of statements" holds for a load today. (b), (c), (d) rise by one per *project in the
  database*, not per row (a fourth, 21-row project measured after the 300-row one drew 51 for
  (b)): something in `pane_context` reads per project. Not R7's budget (the list's), but the pane
  redraw inherits it, and R7's test should compare 20 vs 200 rows with the project count held.
- **Compression:** the app compresses nothing (`create_app` sets no `CompressionConfig`;
  `src/cairn/web/__init__.py`). `docs/deploy.md` puts it behind Cloudflare (proxied), whose edge
  normally compresses `text/html` to the browser; not verified on the deployment. The
  origin-to-edge hop is uncompressed.

**Method.** A script (in `$TMPDIR`, run from `$WT` with `PYTHONPATH=$WT UV_PYTHON=3.14 uv run
python`) builds an app with `tests.conftest.make_settings` + `cairn.web.create_app` in a
`litestar.testing.TestClient`, makes one user and signs in through `tests.conftest.Browser`,
then writes the world straight through `cairn.db` (`projects`, `sections`, `tasks.create`,
`fields.create/add_option/add_column/set_value`, `views.mark(…, views.EXPANDED, parent, True)`).
Each request is warmed three times, then timed wall-clock around the client call (so "server
time" includes the test client's ASGI hop, ~0.5 ms); ticks are undone (`done=0`, untimed)
between runs. Statements are counted as `tests/test_row_rights.py → statements` does:
`set_trace_callback` on `db._writer` and every `db._readers`, plus `cairn.db.connect` patched
for new readers.

## Implications for PLAN

1. **A whole-list redraw per tick is ~35 ms of server time and ~750 KB on the wire
   uncompressed (~30 KB gzipped) at R7's workload, against today's ~1.5 ms and 2–5 KB:** ~20×
   the time, ~150–300× the bytes. Tens of ms is within reason for a click; 750 KB uncompressed
   is the number the maintainer will notice, and it rides on the edge compressing.
2. **A and B cost the same server work and the same bytes;** they differ only in requests.
   A = one request (≈ b: 34–36 ms, 755 KB). B = the POST (~1 ms floor, a few hundred bytes)
   + the list GET (a: 33–34 ms, 743 KB) + the pane GET (d: ~1.5 ms, 12 KB) ≈ 37 ms of server
   time and the same ~755 KB, plus two more round trips (each ≥ one RTT through Cloudflare, and
   the two GETs only start after the POST's answer). B with one refetch of list + pane (a
   `current_list`-style GET) would still be one extra round trip. **On cost alone A wins**: same
   bytes, same render, one round trip instead of two or three. B's case would rest on simplicity
   or caching, not on this measurement.
3. **The cost to watch is per row, not per request:** render time and bytes both scale with rows
   drawn, so the 300-row number roughly doubles at 600. The obvious lever (out of scope here, a
   seed if wanted) is the row template's size: whitespace and the per-column markup.
4. **Not measured here:** the browser's side (parsing ~750 KB and idiomorph walking 310 rows
   per tick). That cost belongs beside these numbers in the PR, from the smoke or a devtools
   trace.
5. **R7's statement test** can reuse `statements()` and the shape above; hold the number of
   projects fixed between the 20- and 200-row runs, since the pane's count moves with it.
