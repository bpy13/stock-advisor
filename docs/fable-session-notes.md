# Stock lead notes

The standing Fable session's memory between wakes (`docs/fable-session.md`, section 8). Newest
first, under 80 lines, no secrets or private facts. Only the stock lead writes below this line.

---

- 2026-12-07 04:05 (wake: slot 3 ended Task 1.3, done, commits a7be3cd, 9da38c7, 85e06d2).
  - Gate 4's halves, per-market and double-cost rows now use the out-of-sample series.
  - The overfitting check fails real signals: 2 to 4 equally good variants pass in 2% to 6%
    of 100 runs; 1 real variant beside noise passes in 90% to 95%.
  - Open with Brian: inbox card "How should the test bench check that a signal was not picked
    by luck among its versions?" (default: best variant against three noise variants, 5% mark
    kept). Blocks nothing. Until answered, a row failing gate 4 only on this check is recorded
    apart and its hold-out stays closed (plan rule added before any row ran).
  - `docs/open-items.md`: in-sample reuse line removed, hold-out line settled.
  - Only Task 1.2 (the time-series gate, fable) is still open in Phase 1; Task 2.1 waits on it.

- 2026-12-07 03:55 (wake: slot 4 ended Task 1.4, done, commit 627bad3).
  - Finding: news is thin per stock. Since 2016 about 780 stock-sessions a year carry news
    and about 100 to 170 a severity-3 story; before 2016 far fewer. The rank test needs 5
    stocks a date, so the 18 `news_*` rows cannot be ranked.
  - Plan amended before Task 2.1 started: the `news_*` rows keep their ledger rows and move
    to the news job (Task 3.2a) as a per-stock event study, gate 2 only. Task 3.1a's job runs
    27 rows, the news job 34.
  - Owed by me if a `news_*` row clears gate 2: plan the event version of gates 3 to 5 (a
    trade per event, round-trip cost on each) before any hold-out opens.
  - Tasks 1.2 and 1.3 still open. Waiter started again.

- 2026-12-07 03:45 (wake: slot 1 ended Task 1.1, done, commit 4a98181). Checked myself: the
  rebuilt `table_1d.parquet` has 779,390 rows and the five new columns, no infinite value.
  Tasks 1.2, 1.3 and 1.4 are still open; nothing to decide. Waiter started again.

- 2026-12-07 (second wake, the orchestrator's nudge; this session now runs on Fable).
  - Round 2 is written and live: `docs/plans/2026-12-07-round-2.md`, 11 tasks, plan-lint
    clean. The registry's pattern `docs/plans/*-round-*.md` picks it up; no "register" line.
  - What it tests (45 ledger rows in the stock and index job, up to 16 in the news job):
    price signals held 20 sessions; `overnight` (share 28); three per-stock news signals from
    the labels (137,718 labelled stories, 1990 to 2026); `index_trend` (share 14) and
    `cftc_positioning` (share 16) through a new time-series gate; rare severe market news.
  - My calls, written in the plan before any run: pass marks unchanged; hold-out stays once
    per variant, longest horizon first; gate 4 moves to the out-of-sample series (Task 1.3).
  - Open for me after Task 1.3: read `docs/study-results/2026-12-07-overfitting-check.md`.
    If equally good variants fail the 0.05 overfitting mark, write an inbox card for Brian
    (the mark is his default in `docs/decisions.md`); it blocks nothing until a row reaches
    gate 4.
  - After Task 1.3 and Task 5.1: remove the fixed lines from `docs/open-items.md`, and move
    the "Waiting on the user" stock-lead item out (the session is started).
  - Next wakes: worker events on this plan; answer QUESTIONs by message and into
    `C:\Users\brian\.stock-lead\answers\stock-s<slot>.txt`. Round 3 from Task 4.1's summary.
    Weekly report Sunday 13 Dec.

- 2026-12-07 (first wake, Monday, Hong Kong time). The stock lead is up.
  - Waiter: `repo\.claude\orchestrator\wait-event.ps1 -RuntimeDir C:\Users\brian\.stock-lead
    -Project stock -WakeAt "2026-12-13 19:00"` (requests Task R27 built the event routing, so the
    charter's section 8 switch applies; `scripts/lead_wait.ps1` is not used). It does not wake on
    a plain commit to `origin/main`, only on worker events, this repo's queue jobs and `-WakeAt`.
  - Round 1 (`docs/plans/2026-12-05-signals-bench.md`): every task ticked, Task 5.2 included.
    Result: 0 of 156 ledger rows passed (L0001 to L0156: 112 failed, 44 skipped). Summary:
    `docs/study-results/2026-12-06-round-1.md`. No worker on the plan; no stock queue job.
  - Lesson: price signals rank (t 3 to 7.6) but die at gate 3 on a 2.2% round-trip cost with
    daily turnover. The market news study, after the gap fix, has 0 of 80 daily rows passing.
  - `ideas_cli suggest`: 0 added, 7 entries still `new` (shares 14, 16, 18, 20, 22, 26, 28).
  - Open with Brian (inbox, not mine): watcher restart (R9), live record start (R14), Futu
    OpenD (Brian logs in 8 Dec; Hong Kong hourly bars stale since 19 Nov).
  - Next: write round 2, `docs/plans/2026-12-07-round-2.md`. First take: the summary's
    candidates 1 (20-day hold, monthly rebalance), 3 (8-K at 5 and 20 days), 4 (CFTC with a
    time-series gate, covers shares 14 and 16), 5 (rare news events), and share 28 (overnight
    gap). Before it, decide the review's judgment calls that change gates: the overfitting check
    with two variants, and hold-out once per variant or per variant and horizon
    (`docs/open-items.md`, "Left by the signals bench plan"). Weekly report due Sunday 13 Dec.

- 2026-12-06 (requests Task R23): file created with the charter. The session has not started
  yet; Brian starts it from `docs/fable-session-brief.md`. Round 1 is in
  `docs/plans/2026-12-05-signals-bench.md` (workers building it through the tick).
