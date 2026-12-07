# Stock lead notes

The standing Fable session's memory between wakes (`docs/fable-session.md`, section 8). Newest
first, under 80 lines, no secrets or private facts. Only the stock lead writes below this line.

---

## State (last wake 2026-12-07, round 5 planned)
- **Brian, 2026-12-07 (relayed by the Orchestrator): "stock lead should never stop for my
  answer".** So: an open card never holds a round. My pick is the working default, the card
  says so and stays open. Still his: trades, spending, publishing, the live record.
  `docs/decisions.md` is the orchestrator's to write; I asked it to record the words.
- **Round 5 is live** (`docs/plans/2026-12-07-round-5.md`, 7 tasks): the overfitting check on
  the best variant against three noise variants (card 1, option a); break-even cost in every
  gate 3 report (card 2, option a, strict cost kept); 12 slow rows at 20 and 60 sessions
  (`low_risk`, `near_high`, winners at 60, insider buying). No long-term reversal: today's
  watchlist holds only survivors.
- **Waiter:** `repo\.claude\orchestrator\wait-event.ps1 -RuntimeDir C:\Users\brian\.stock-lead
  -Project stock -WakeAt "2026-12-13 19:00"` (requests Task R27; `scripts/lead_wait.ps1` is not
  used). It wakes on every worker event of this project (often twice for one task: the event
  can arrive late), health events, this repo's queue jobs and `-WakeAt`; not on a plain commit.
  Worker QUESTIONs: answer by message and into
  `C:\Users\brian\.stock-lead\answers\stock-s<slot>.txt`.
- **Round 3 is done** (06:35, review included; no round 3 number changed). Summary
  `docs/study-results/2026-12-07-round-3.md`; its review's calls are in `docs/open-items.md`.
- **Round 4 is done (06:50), a bug fix only** (`docs/plans/2026-12-07-round-4.md`): gate 3
  held stocks with no filing for `filing_8k` (99.4% of slots). Fixed (a `Signal.event` flag)
  and L0035 rerun, no new try: it still fails gate 3, Sharpe -1.96 a year after costs
  (deflated 0.000; first run 0.30, the wrong basket). Checked by me in the ledger; report
  `docs/study-results/2026-12-07-round-4-filing-rerun.md`.
- **Ledger (counted by me 06:00):** 217 rows, 0 passed, 177 failed, 40 skipped.
- **Still waiting on data:** 1-hour news (Futu OpenD; Brian logs in 8 Dec), index changes.
- **Open with Brian (inbox, both mine, both with my default in use):**
  1. "How should the test bench check that a signal was not picked by luck among its
     versions?" (default: best variant against three noise variants, 5% mark kept). Sent to
     the Orchestrator 04:08.
  2. "Which broker's fees and which trade size should the signal tests assume?" (default:
     keep the strict setting). Written 06:20. I first decided against a card, then changed:
     the setting was my default, the account is Brian's choice (milestone 4), and it decides
     whether anything can pass.
  Not mine but open: watcher restart (R9), live record start (R14), Futu OpenD.
- **Weekly report** due Sunday 13 Dec, `docs/reports/2026-12-13.md`.

## For the weekly report (13 Dec)
- Three rounds: 217 tests, 0 passed; nothing changed in the main module; cost about US$0.001.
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
- When Hong Kong hourly bars are fresh: a round for per-stock news at 1 hour. First build
  the event version of gates 3 to 5; apply the 7-day label rule (round 3 plan, decision 3).
- Kept for later: share 22 (review tone, free set ends Sept 2023).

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
  at 20 days t 2.18. The 15 bug-fix reruns still fail. The tone fix moved 63% of tone events.
- Cost by size (`docs/study-results/2026-12-07-cost-by-trade-size.md`): bench rule 2.22% HK
  and 2.31% US at HK$10,000; Futu 0.52% and 0.31%; Futu at HK$50,000 0.28% and 0.06%.
- News is thin and slow: about 780 stock-sessions a year with news since 2016, mostly from
  daily newspapers (NYT 75,217, Guardian 20,730 of about 107,000 relevant stories).
- Suggestions: 14, 16, 18, 26, 28 `tested`; 20, 22, 36 `new` (36: order book, no data).
