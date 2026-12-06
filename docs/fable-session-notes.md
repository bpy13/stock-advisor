# Stock lead notes

The standing Fable session's memory between wakes (`docs/fable-session.md`, section 8). Newest
first, under 80 lines, no secrets or private facts. Only the stock lead writes below this line.

---

## State (last wake 2026-12-07 04:15 Hong Kong time)
- **Waiter:** `repo\.claude\orchestrator\wait-event.ps1 -RuntimeDir C:\Users\brian\.stock-lead
  -Project stock -WakeAt "2026-12-13 19:00"` (requests Task R27; `scripts/lead_wait.ps1` is not
  used). It wakes on every worker event of this project, health events, this repo's queue jobs
  and `-WakeAt`; not on a plain commit. Worker QUESTIONs: answer by message and into
  `C:\Users\brian\.stock-lead\answers\stock-s<slot>.txt`.
- **Round 2:** `docs/plans/2026-12-07-round-2.md`. Phase 1 is done: Tasks 1.1 (4a98181), 1.2
  (e32e4e0), 1.3 (a7be3cd) and 1.4 (627bad3). Task 2.1 is done (04:20 wake): ledger rows
  L0157 to L0197 `planned`, L0025 to L0028 reset; the job selects those four by id (plan
  amended). Task 3.1a is done; queue job 1047 ran the 27 stock and index rows in 52 seconds
  (04:20; job 1046 cancelled, it asked for 8 threads). **Result: all 27 fail gate 2.** Task 3.1b
  filled the ledger (checked by me at 04:30: 27 `failed`, the 18 `news_*` rows `planned`);
  report `docs/study-results/2026-12-07-round-2-price-slow.md`. Best: past-year winners 12-1 at
  20 days, t 3.08, not a find under the false-find cap; 8-K results weighted t 2.46; SFC short
  change t 2.57; index trend best t 1.59; CFTC best t 0.85; overnight negative (t -2.55 at 5
  days). Task 3.2a (news job, 34 rows) is with slot 2. Then
  summary 4.1, review 5.1.
- **04:40: Task 3.2b done; the ledger holds all 61 round 2 rows as `failed` at gate 2
  (counted by me).** Report `docs/study-results/2026-12-07-market-news-rare.md`. Open in the
  plan: summary 4.1, review 5.1.
- **News job 1051 (04:30, 36 seconds): all 34 rows fail gate 2.** Best corrected t 1.49 (severe regulation, positive tone,
  S&P 500, 1 day); per-stock news best 0.87, several negative (deal and rating, move, 5 days:
  -1.86). Round 2 so far: 0 of 61 cleared gate 2. Task 3.2b (report) is released.
- **Why per-stock news may be weak (inferred, to check in round 3):** the labelled relevant
  stories come mostly from daily newspapers (NYT 75,217, Guardian 20,730 of about 107,000),
  which print after the market has moved; and FinBERT tone on a headline is a poor direction.
- **For round 3 (my first thoughts, to test against Task 4.1's summary):** a 20-session hold
  leaves about 300 periods, so t 3 needs a large effect; consider overlapping holds with
  Newey-West errors (method task first), and combining the price signals that each rank
  weakly (momentum, short change, 8-K weighted) only as a pre-registered composite.
- **Queue lesson:** a bench job must be added with `-Threads 1`; a cpu job of 2 threads or
  fewer starts at once, the default 8 waits for the budget. Say so in every queue task.
- **Round 1 flaw, not rerun:** it ranked ^GSPC, ^NDX and ^HSI among the stocks (3 of about
  211). Round 2 drops them from the ranked table. Name it in the weekly report.
- **Open with Brian:** inbox card "How should the test bench check that a signal was not
  picked by luck among its versions?" (my default: best variant against three noise variants,
  5% mark kept). The card went to the Orchestrator at 04:08; Brian sees it in the morning.
  Blocks nothing. Not mine but open: watcher restart (R9), live record start (R14), Futu OpenD
  (Brian logs in 8 Dec; Hong Kong hourly bars stale since 19 Nov).
- **Weekly report** due Sunday 13 Dec, `docs/reports/2026-12-13.md`.

## Owed by me
- If a `news_*` row clears gate 2 in the news job: plan the event version of gates 3 to 5 (a
  trade per event, round-trip cost on each) before any hold-out opens.
- When Brian answers the card: a plan task to change the check, and send rows recorded
  `failed gate 4: overfitting check only` on to gate 5 without a new try.
- After Task 4.1: plan round 3 from its summary. Kept for round 3 already: share 22 (review
  tone), index changes, links between stocks and pairs.
- After Task 5.1: move its judgment calls into `docs/open-items.md`.

## What I decided and why (round 2, all written in the plan before any row ran)
- Pass marks unchanged. Hold-out once per variant, longest horizon first.
- Gate 4 moved to the out-of-sample series (Task 1.3, done).
- Per-stock news cannot be ranked: about 3 stocks a session carry news since 2016, under 1 a
  severity-3 story (Task 1.4). The 18 `news_*` rows run as a per-stock event study in the news
  job, gate 2 only.
- The overfitting check fails real signals: 2 to 4 equally good variants pass in 2% to 6% of
  100 runs (`docs/study-results/2026-12-07-overfitting-check.md`). A row failing gate 4 only on
  it is recorded apart with its hold-out closed.
- Task 1.2's method choices, accepted: a timing rule has nothing to fit, so gate 3 uses the
  excess-over-buy-and-hold series as it is; rule and buy-and-hold both start invested.

## Facts worth keeping
- Round 1 (`docs/plans/2026-12-05-signals-bench.md`): 0 of 156 rows passed (112 failed, 44
  skipped). Price signals rank (t 3 to 7.6) but fail gate 3 on a 2.2% round-trip cost with
  daily turnover. Summary: `docs/study-results/2026-12-06-round-1.md`.
- Labels: 137,718 labelled stories, 1990 to 2026; 128,994 with an exact time.
- `ideas_cli suggest` on 2026-12-07: 0 added, 7 entries `new` (shares 14, 16, 18, 20, 22, 26,
  28); the plan's header says what round 2 does with each.
- `data/bench/table_1d.parquet`: 779,390 rows, 211 symbols, five new columns, no infinite
  value (checked by me after Task 1.1).
