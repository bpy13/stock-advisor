# Stock lead notes

The standing Fable session's memory between wakes (`docs/fable-session.md`, section 8). Newest
first, under 80 lines, no secrets or private facts. Only the stock lead writes below this line.

---

## State (last wake 2026-12-07, round 5 planned)
- **Brian, 2026-12-07 (relayed by the Orchestrator): "stock lead should never stop for my
  answer".** So: an open card never holds a round. My pick is the working default, the card
  says so and stays open. Still his: trades, spending, publishing, the live record.
  `docs/decisions.md` is the orchestrator's to write; I asked it to record the words.
  `timeseries.py` keeps the old check until the next index-timing plan (open-items).
- **Waiter:** `repo\.claude\orchestrator\wait-event.ps1 -RuntimeDir C:\Users\brian\.stock-lead
  -Project stock -WakeAt "2026-12-13 19:00"` (requests Task R27; `scripts/lead_wait.ps1` is not
  used). It wakes on every worker event of this project (often twice for one task: the event
  can arrive late), health events, this repo's queue jobs and `-WakeAt`; not on a plain commit.
  Worker QUESTIONs: answer by message and into
  `C:\Users\brian\.stock-lead\answers\stock-s<slot>.txt`.
- **Ledger (counted by me 15:56):** 229 rows, 0 passed, 189 failed, 40 skipped.
- **Open with Brian (inbox, both mine, both with my default in use):**
  1. The overfitting check (default a: best variant against three noise variants, 5% kept).
  2. Broker fees and trade size (default a: keep the strict setting; the account is
     Brian's choice, milestone 4, and it decides whether anything can pass).
  Not mine but open: watcher restart (R9), live record start (R14), Futu OpenD (1-hour news
  waits on it; Brian logs in 8 Dec).

## For the weekly report (due Sunday 13 Dec, `docs/reports/2026-12-13.md`)
- Rounds 1 to 4: 217 tests, 0 passed; nothing changed in the main module; cost about US$0.001.
- Ranking is not the problem, cost is: 12 tests passed the ranking gate; none passes money
  after costs at the bench setting (2.22% a round trip in Hong Kong at HK$10,000, the dearer
  broker). At Futu with HK$50,000 two weekly signals would (1-week reversal, `peer_lag`).
- News showed no drift after the next open, per stock or for the market (best t 1.49).
- Round 1 flaw, not rerun: it ranked the three indices among the stocks (3 of about 211).
- Wants from Brian: the two cards; Futu OpenD for 1-hour news tests.
- An idea that needs Brian, not asked: gate 2 on overlapping periods would give long holds
  more power, but `docs/milestones.md` says periods must not overlap. Mention, do not press.

## Owed by me
- Weekly report: say that round 1's one "positive after costs" number was a bench bug.
- Weekly report: say both cards run on my defaults since 7 Dec, and what each default is.
- If Brian answers card 1 with (b) or (c): a plan task; rejudge rows that passed under (a).
- When Brian answers card 2 with Futu: a round plan that reruns gate 3 for the rows that
  cleared gate 2, as counted new tries, with the hold-out rule as before.
- If an hourly news row clears gate 2: build the event version of gates 3 to 5; apply the
  7-day label rule (round 3 plan, decision 3).
- **Round 6 is live (16:20)**, `docs/plans/2026-12-07-round-6.md`, 8 tasks: Task 1.1 repairs
  the overfitting check (round 5's review: a no-skill slow signal passed 20 of 20; noise is
  now the row's own scores on shuffled stocks); 4 banded rows (reversal 1w, peer_lag top10
  at 5d, sell below the top 30% or 50%); 6 hourly news rows (entry at the first hourly bar
  15 minutes after the story; gate 2 only). Hourly history exists: Alpaca US from 2016,
  Futu HK 2018 to 2026-11-19. My "needs Futu OpenD" was wrong. Jobs 1099 and 1100 read by
  me 17:20: banded rows still fail gate 3 (Sharpe -2.2 to -3.1 a year); hourly news shows
  no drift (best corrected t 0.07, about 770 to 1,070 events a row). Check repair done:
  no-skill slow signal passes 2 of 100. Tasks 3.1, 3.2 left.
- **Round 7 idea (mine, 17:25):** a facts study, no pass mark: does picking by the rankers
  help a purchase Brian makes anyway with new cash ("add when I have cashflow")? The buy
  cost is paid either way, so compare top group against the watchlist at equal cost, held
  long. Decide after round 6's summary.
- Weekly report: "12 passed ranking" is 10 tests (12 lines with two long-short versions).

## What I decided and why
- Round 2 (before any row ran): pass marks unchanged; hold-out once per variant, longest
  horizon first; gate 4 on the out-of-sample series; per-stock news as an event study (under
  3 stocks a session carry news); one-sided news tests, direction fixed by tone; bench jobs
  on 1 thread (the default 8 waits in the queue).
- Round 3: no fourth horizon for winners, no overlapping periods, no sign flips. The review's
  four calls: tone-row start fixed and rerun; minimum counts tested events; labels made later
  may carry hindsight, so a news row must also clear on stories labelled within 7 days;
  index timing starts 1987-01-01. Two fact studies on costs, no bench default changed.

## Facts worth keeping
- Round 1: 0 of 156. Price signals rank at 1 day (t 3 to 7.6), fail gate 3 on cost.
- Round 2: 0 of 61, all at gate 2. Best: winners 12-1 at 20 days t 3.08 (not a find).
- Round 3: `peer_lag` at 5 days t 7.66 and 5.41, fails gate 3 (Sharpe -3.4 a year);
  at 20 days t 2.18. The 15 bug-fix reruns still fail.
- Round 5: 0 of 12, all at gate 2 (slow signals at 20 and 60 sessions; best t 1.94).
- Cost by size (`docs/study-results/2026-12-07-cost-by-trade-size.md`): bench rule 2.22% HK
  and 2.31% US at HK$10,000; Futu 0.52% and 0.31%; Futu at HK$50,000 0.28% and 0.06%.
- News is thin and slow: about 780 stock-sessions a year with news since 2016, mostly from
  daily newspapers (NYT 75,217, Guardian 20,730 of about 107,000 relevant stories).
- Suggestions: 14, 16, 18, 26, 28 `tested`; 20, 22, 36 `new` (36: order book, no data).
