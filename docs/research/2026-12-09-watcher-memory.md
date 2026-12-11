# Why the news watcher held 4.7 GB (round 26, Task 1.1)

**Cause.** The watcher has no per-cycle leak: numpy's, scipy's and torch's maths libraries set
aside buffers for each of the PC's 20 logical CPUs, about 1.1 GB before any work (checked by R29).
The event model, loaded at the first severe event, added about 2.5 GB, and Windows kept about
1.3 GB of it after Python freed it (checked by R29).

Source: requests Task R29 (`docs/plans/requests.md`), its board file `docs/board/2026-12-09-R29.md`,
and its commits a50b01d (the fix) and a42d50f (restart limit, known issue). Per the stock lead's
release (2026-12-09 02:45), this task ran no measurement of its own. "Checked" below means R29
measured it; "inferred" means it follows from the code or R29's numbers but nobody measured it.

## The numbers

| What | Memory | Mark |
|---|---|---|
| Live watcher before the fix (2026-12-09, before 02:40) | 4,705 MB | checked |
| Framework memory review: 25 and 43 min after a start (2026-12-09) | 2.76 / 2.77 GB | checked (review R58) |
| Framework memory review: after 5 hours, night before | 4.4 GB (1.4 GB at its start) | checked (review R58) |
| Imports plus both scoring models, 20 threads (old default) | 2,285 MB | checked |
| Same, 4 threads | 1,208 MB | checked |
| Event model (1.84M events, reactions, daily prices), added at first severe event | about 2.5 GB | checked |
| Still committed after dropping the event model in the same process | about 1.3 GB | checked |
| Live watcher after the fix, at start (02:40) | 1,396 MB | checked |
| Same, after 20 minutes | 1,502 MB | checked |
| Step in that 20 minutes | one 95 MB step at the first labelling and search run, then flat | checked |
| Analysis child, per batch of new severe events | about 30 s, up to about 2.5 GB, all returned on exit | checked (time); size inferred from the model's size |
| Watcher process tree during a batch | up to about 5 GB | inferred (R29's known-issue note) |
| Parent during a live child check (2 analyses returned) | 181 MB | checked |

The before-fix pattern fits the cause: about 1.4 GB at a fresh start (threads' buffers plus
models), a step to 2.8 GB or more at the first severe event, then higher after later model
rebuilds (inferred: R29 named no per-rebuild size; the 6-hour `MODEL_REFRESH` rebuild is the
likely source of the step from 2.8 to 4.4-4.7 GB).

## The three guesses from the plan

- **A model loaded again each cycle: no** (checked by R29: no per-cycle growth). The event model
  loaded once at the first severe event and was rebuilt every 6 hours (`MODEL_REFRESH`), not each
  cycle (checked in the code, `stock_advisor/news_cli.py`).
- **A cache of stories or embeddings that only grows: not supported** (checked by R29: after the
  fix the watcher stayed flat at about 1.5 GB for 20 minutes). A slow growth over hours is not
  ruled out: the 2-hour reading is Task 1.2's (inferred: still open).
- **A leak inside a library: partly.** It is not a leak, but two library behaviours cost the
  memory (checked by R29): OpenBLAS (numpy's and scipy's own copy) and torch's OpenMP reserve
  buffers per logical CPU; and freed memory stays committed to the process on Windows (1.3 GB of
  2.5 GB). R29 did not name library versions or a smallest loop that reproduces it.

## What the fix does and costs

1. `scripts/run_watcher.ps1` sets `OPENBLAS_NUM_THREADS`, `OMP_NUM_THREADS` and `MKL_NUM_THREADS`
   to 4 before it starts the watcher. Saves about 1.1 GB (checked). Cost: maths on 4 threads, not
   20; the watcher scores a few stories per cycle, so the slowdown is small (inferred, not
   measured). A watcher started by hand without the wrapper still takes the 20-thread buffers.
2. New severe events are analyzed in a child process (`NewsAnalyzer.analyze_in_child`,
   `stock_advisor/news/analysis.py`; `watch(..., isolate=True)`, set when no test data is
   injected). The child loads the model, analyzes, and exits, so the watcher never keeps the
   2.5 GB. Cost: about 30 s per batch of new severe events (checked), instead of a model kept
   warm; a cycle with no new severe event costs nothing extra (checked in the code: the child
   starts only when `new` is not empty). The 6-hour model refresh no longer applies to the
   live watcher: each child builds a fresh model (inferred from the code).
3. `service.json` restarts the watcher's process tree above 6 GB (`restartAboveGB`), not 4: the
   tree includes the child during a batch (checked in the commit).

## Measuring script

R29 left no measuring script in the repo, so this task adds `scripts/measure_watcher_memory.py`
for Task 1.2 to rerun. It runs the real watcher (`--watch --no-alerts`) on a copy of the news
store for `--cycles` cycles and writes one JSON line per step (collect, process, analysis) and per
cycle, with the process's private memory; `--trace` adds `tracemalloc` growth by source line and
the commonest object types; `--threads` sets the maths threads (default 4, as the wrapper).
Example: `conda run -n stock_advisor python scripts/measure_watcher_memory.py --cycles 40`.
It was checked with `--help` and ruff only; it was not run (the lead's instruction). It sends no
alerts and makes no paid calls. Since the round 26 review it polls no live news source: it replays
the copy's stored stories of the last 72 hours (`--replay-hours`, `--per-cycle`) as new ones, and
deletes the temp copy it made. Job 1334 ran before that change, on live sources; the analysis child takes about 2.5 GB,
so a run goes through the job queue on a PC with memory free.

## Open

- The 2-hour reading (stays under about 1.5 GB, no steady growth): Task 1.2, with its per-cycle
  memory line.
- Library versions and a smallest reproducing loop for the per-CPU buffers: not measured; not
  needed for the fix.
