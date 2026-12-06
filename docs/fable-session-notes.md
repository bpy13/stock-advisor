# Stock lead notes

The standing Fable session's memory between wakes (`docs/fable-session.md`, section 8). Newest
first, under 80 lines, no secrets or private facts. Only the stock lead writes below this line.

---

## State (last wake 2026-12-07 05:15 Hong Kong time)
- **Waiter:** `repo\.claude\orchestrator\wait-event.ps1 -RuntimeDir C:\Users\brian\.stock-lead
  -Project stock -WakeAt "2026-12-13 19:00"` (requests Task R27; `scripts/lead_wait.ps1` is not
  used). It wakes on every worker event of this project (often twice for one task: the event
  can arrive late), health events, this repo's queue jobs and `-WakeAt`; not on a plain commit.
  Worker QUESTIONs: answer by message and into
  `C:\Users\brian\.stock-lead\answers\stock-s<slot>.txt`.
- **Round 3 is live:** `docs/plans/2026-12-07-round-3.md`, 7 tasks, written 05:15. Small on
  purpose: review fixes and 15 bug-fix reruns (9 news tone rows, 6 `index_trend` rows), one
  new family (`peer_lag`, links between stocks, 4 rows, long-short too), and a cost-by-trade-
  size table (facts only).
- **Round 3 Phase 1 is done (05:35):** Tasks 1.1, 1.2 and 1.3 ticked. The tone fix moves 2,246
  of 3,565 tone events (63%) a session earlier, so the 9 reruns matter. `peer_lag` rows are
  L0214 to L0217. Next: Task 2.1a queues the two jobs.
- **Round 3 jobs 1060 and 1061 ended (05:44), read by me from their `result.md`, not yet
  in the ledger:** `peer_lag` at 5 days clears gate 2 (t 7.66 top5, 5.41 top10) and fails
  gate 3 on costs (Sharpe -3.4 a year, long-short worse); at 20 days t 2.18 and 1.78, fails
  gate 2. The 6 `index_trend` reruns fail (best t 0.86); the 9 tone reruns fail (best 0.27).
- **Added Task 2.2 (05:50):** gate 3 under Futu's cost, facts only. If rows would clear gate
  3 under Futu, write Brian a card: which broker's fees should the tests assume (his choice,
  milestone 4). If none would, no card; say so in the weekly report.
- **Cost table** (`docs/study-results/2026-12-07-cost-by-trade-size.md`): at HK$10,000 the
  bench charges 2.22% (HK) and 2.31% (US) a round trip, the dearer broker (Hang Seng Bank);
  Futu alone is 0.52% and 0.31%. At HK$50,000: 0.72% and 0.46%. Six of round 1's eight gate-3
  rows never break even up to HK$200,000 (edge about 0.03% a day); winners 12-1 at 5 days
  breaks even at HK$50,000. So a larger trade alone does not rescue them.
- **Round 2 is done** (`docs/plans/2026-12-07-round-2.md`, all 11 tasks ticked, about 90
  minutes): 61 rows, all failed gate 2. Ledger: 213 rows, 0 passed, 173 failed, 40 skipped.
  Summary `docs/study-results/2026-12-07-round-2.md`; review `docs/board/2026-12-07-5.1.md`.
- **Open with Brian:** inbox card "How should the test bench check that a signal was not
  picked by luck among its versions?" (my default: best variant against three noise variants,
  5% mark kept; sent to the Orchestrator 04:08). Blocks nothing. Not mine but open: watcher
  restart (R9), live record start (R14), Futu OpenD (Brian logs in 8 Dec).
- **Weekly report** due Sunday 13 Dec, `docs/reports/2026-12-13.md`.

## For the weekly report (13 Dec)
- Rounds 2 and 3 results; 0 passed so far; nothing changed in the main module; cost US$0 for
  the rounds (suggest calls about US$0.0003 each).
- Round 1 flaw, not rerun: it ranked the three indices among the stocks (3 of about 211).
- The cost table of round 3 Task 1.3: what a HK$10,000 trade costs against larger trades.
  If it shows costs are the wall, say so plainly; the trade size is Brian's (milestone 4).
- What I want from Brian: the overfitting-check card; Futu OpenD for 1-hour news tests.
- An idea that needs Brian, not asked yet: gate 2 on overlapping periods would give long
  holds more power, but `docs/milestones.md` says periods must not overlap. Mention, do not
  press; the research file says the usual correction is imperfect.

## Owed by me
- When Brian answers the card: a plan task to change the check.
- If a news row ever clears gate 2: the event version of gates 3 to 5 first, and the 7-day
  label rule (round 3 plan, decision 3).
- After round 3's Task 3.1: plan round 4 only if there is a real candidate. Kept: 1-hour
  news once Hong Kong hourly bars are fresh; share 22 (review tone, free set ends Sept 2023);
  index changes need a dated list and removed members.
- After round 3's Task 3.2: move its judgment calls into `docs/open-items.md`.

## What I decided and why
- Round 2 (all before any row ran): pass marks unchanged; hold-out once per variant, longest
  horizon first; gate 4 on the out-of-sample series; per-stock news as an event study because
  under 3 stocks a session carry news; one-sided news tests with the direction fixed by tone;
  a row cleared at gate 4 after its variant's hold-out opened is `failed`, gate 4, with a
  plain text; bench jobs run on 1 thread.
- Round 3: no fourth horizon for winners, no overlapping periods, no sign flips (reasons in
  the plan). The review's four calls: tone-row start fixed and rerun; minimum counts tested
  events; hindsight in labels becomes a rule (labels within 7 days of publication must also
  clear); index timing starts 1987-01-01.

## Facts worth keeping
- Round 1: 0 of 156 passed. Price signals rank at 1 day (t 3 to 7.6) but fail gate 3 on a
  2.2% round-trip cost. Round 2 best: winners 12-1 at 20 days t 3.08 (not a find); SFC short
  change 2.57; 8-K results weighted 2.46; index trend 1.59; news 1.49; overnight -2.55.
- News is thin and slow: about 780 stock-sessions a year with news since 2016; the labelled
  relevant stories are mostly daily newspapers (NYT 75,217, Guardian 20,730 of about 107,000).
- The overfitting check: 2 to 4 equally good variants pass in 2% to 6% of 100 runs
  (`docs/study-results/2026-12-07-overfitting-check.md`).
- Labels: 137,718 labelled stories, 1990 to 2026. Table: 779,390 rows, 211 symbols.
- Suggestions: 14, 16, 18, 26, 28 `tested`; 20, 22, 36 `new` (36: order book, no data).
