# Measured: what a tick costs at 300 rows (R7)

`tests/bench/redraw.py` builds one project of 300 tasks in three sections. The list has two
field columns, with a value on every row, and two parents' subtask rows open, so 310 rows are
drawn. A task's pane is open beside it. The bench ticks one task from its row, done and undone
in turn, through the app in process: routing, the session, the write, the drawing and the
compression are timed, the network is not. It takes twenty runs per row of each table, after a
warm-up, with and without `Accept-Encoding: gzip`. The same file runs on both trees: on the base
with `PYTHONPATH` at a worktree of the merge-base, `1261aa4`. With `--browser PORT` it then
serves the list and ticks five rows in headless Chromium at 1440 px.

Host class: Apple M2 Pro laptop (10 cores, 32 GB), macOS, Python 3.14, Litestar 2.25.0,
Playwright 1.65.2 (Chromium headless shell). The numbers are one run each; three more runs agreed
within a few milliseconds, except the outliers noted.

## The answer to a tick, on the server

| Tree | Encoding | p50 | p95 | Bytes sent |
|---|---|---:|---:|---:|
| base `1261aa4` | raw (the app does not compress) | 1.3 ms | 1.4 ms | 2,293 |
| base `1261aa4` | gzip -6 of the same body, by the bench | — | — | 873 |
| head | raw (`Accept-Encoding: identity`) | 32.4 ms | 34.9 ms | 746,672 |
| head | gzip (the app compresses) | 35.5 ms | 36.3 ms | 31,262 |

On the base, the answer is the ticked row and whatever `_around` added. On the head, it is the
page: the list of 310 rows and the pane, drawn by the code that draws a load. Compression costs
about 3 ms per answer and sends 24 times fewer bytes.

## Loads beside it

| Tree | Load | Encoding | p50 | p95 | Bytes sent |
|---|---|---|---:|---:|---:|
| base | the list | raw | 32.6 ms | 33.2 ms | 745,824 (gzip -6: 28,902) |
| head | the list | raw | 31.4 ms | 72.5 ms | 738,053 |
| head | the list | gzip | 34.0 ms | 34.8 ms | 28,852 |
| base | the pane | raw | 1.1 ms | 1.3 ms | 9,392 (gzip -6: 2,642) |
| head | the pane | raw | 1.1 ms | 1.2 ms | 9,483 |
| head | the pane | gzip | 1.3 ms | 1.3 ms | 2,650 |

A tick on the head costs what a load of the list costs on either tree. The head's raw list load
has a p95 of 72 to 78 ms in all three runs, from a few slow requests. Its gzip runs, which come
after it, don't show this.

## In the browser

The time runs from a tick's answer arriving (`htmx:beforeOnLoad`) to its swap settled
(`htmx:afterSettle`, which includes htmx's 20 ms settle delay). Each value is the median of five
ticks of different rows, in headless Chromium at 1440 px, with 310 rows drawn and the pane open.

| Tree | Run 1 | Run 2 | Run 3 |
|---|---:|---:|---:|
| base: the row swapped in | 46 ms | 48 ms | 53 ms |
| head: the page morphed in | 109 ms | 107 ms | 110 ms |
| head after review 1: morphed in, no view transition | 84 ms | 84 ms | 83 ms |

Single ticks on the head ranged from 101 to 121 ms; on the base, from 45 to 55 ms. Step 19 of the
smoke times its largest list, 28 rows, from the swap starting (`htmx:beforeSwap`) to settled:
a median of 62 ms (59 to 71 ms).

After review 1 (2026-12-02), a redraw lands through `land()` in `cairn.js`: at once, without a
view transition, and only in the regions that still show what the change was sent from. The
browser time fell to a median of 83 to 84 ms; single ticks ranged from 79 to 94 ms. On the
server, a tick is unchanged (p50 31.5 to 31.8 ms raw, 34.9 to 35.1 ms gzipped), and its answer
is 42 bytes larger (746,714 B raw, 31,294 B gzipped). Step 19 now times its
merge from the answer arriving (`htmx:beforeOnLoad`), since the swap starts inside `cairn.js`'s
own `htmx:beforeSwap` listener: a median of 40 ms at 21 rows.
