# Stock lead notes

The standing Fable session's memory between wakes (`docs/fable-session.md`, section 8). Newest
first, under 80 lines, no secrets or private facts. Only the stock lead writes below this line.

---

## State (last wake 2026-12-07 18:35 Hong Kong time)
- **Waiter:** `repo\.claude\orchestrator\wait-event.ps1 -RuntimeDir C:\Users\brian\.stock-lead
  -Project stock -WakeAt "2026-12-13 19:00"`, in the background. It wakes on every worker
  event of this project (often twice for one task), health events, this repo's queue jobs
  and `-WakeAt`; not on a plain commit. Worker QUESTIONs: answer by message and into
  `C:\Users\brian\.stock-lead\answers\stock-s<slot>.txt`.
- **Brian, 2026-12-07 (relayed by the Orchestrator): "stock lead should never stop for my
  answer".** An open card never holds a round: my pick is the working default, the card
  says so and stays open. Still his: trades, spending, publishing, the live record.
  `docs/decisions.md` is the orchestrator's to write.
- **Brian, 2026-12-07: Futu fees may be used.** His exact words are in
  `C:\Users\brian\.stock-lead\private-notes.md`; a tracked file says only that, with
  generic trade sizes. Nothing private in this repo, commit messages included.
- **Round 9 is live (18:35)**, `docs/plans/2026-12-07-round-9.md`, 7 tasks, no new signal:
  a bug-fix rerun of the results-surprise rows L0240 to L0243; a study of how many tries
  the money gate should count (15 families today, 251 tests); a study of whether a
  universe without survivors can be built (and the index-change test with it).
- **Rounds 1 to 7 are done; round 8 has its review left.** Ledger (counted by me 18:30):
  251 rows, 0 passed, 211 failed, 40 skipped.
- **Open with Brian (inbox):** the overfitting check, my default (a) in use, repaired in
  rounds 6 and 7. Not mine: watcher restart (R9), live record (R14), Futu OpenD.
- Habits: I draft the next round at a round's summary and publish it when no open task
  shares its files. When the health check releases a report task it strips the job ids;
  the report worker finds them in the queue task's board file.

## For the weekly report (due Sunday 13 Dec, `docs/reports/2026-12-13.md`)
- Eight rounds: 251 tests, 0 passed; nothing changed in the main module; cost about US$0.001.
- Only two signals rank stocks: last week's losers (reversal) and stocks lagging their
  peers, both at one week. They earn about 0.6% a round trip before costs.
- Costs: Hang Seng Bank 2.2% a round trip at HK$10,000; Futu 0.52% (HK) and 0.31% (US);
  Futu at HK$3,333 a trade 1.16% and 0.92%; at HK$2,000 1.72% and 1.54%.
- At Futu's fees (round 8): the group of top stocks fails the money gate; baskets of 3 and
  5 small positions fail on minimum fees; one position of HK$10,000 passed three gates for
  reversal and then lost on the unseen two years (-0.93% a week against +0.77%); for
  peer lag it failed in the US. So nothing survives at a small size.
- News: no drift from the next open or within the hour. Slow signals and results
  surprises do not rank.
- Planned purchase: picking by the rankers adds 0.4% to 0.5% in the first week, mostly in
  Hong Kong; nothing measurable after.
- Bench repairs this week: the 8-K basket bug; the overfitting check (twice); a look-ahead
  in the results-surprise score (rerun in round 9).
- Wants from Brian: none needed. One question he may want: close the search as "no signal
  proven yet" (the milestone allows it), or keep testing as data arrives.

## Owed by me
- Round 9's tries study: if the count should change, an inbox card with my default in use.
- Round 8's review: read its calls when it lands; decide in round 10's plan.
- If Brian answers the overfitting card with (b) or (c): a plan task.
- If an hourly news row is ever tried again: adjust hourly prices for splits; drop
  last-bar entries; apply the 7-day label rule.
- The index-timing runner (`bench/timeseries.py`) keeps the old overfitting check until
  the next index-timing plan (open-items).

## What I decided and why
- Rounds 2, 3: hold-out once per variant, longest horizon first; bench jobs on 1 thread;
  a news row must also clear on stories labelled within 7 days (hindsight in 2026 labels).
- Round 5: no long-term reversal test (survivors only); 60-period floor at 60 sessions.
- Round 6: hourly rows stop at gate 2; no in-session-only cut after seeing the data.
- Round 7: the planned-purchase study is facts only.
- Round 8: only the two weekly rankers rerun at Futu's fees (8 counted tries), not every
  older row. No "Hong Kong only" or other cut chosen after seeing round 8's results.
- Round 9: test the bench before more signals; the hold-out of reversal's one-position
  row is spent.

## Facts worth keeping
- Round 1: 0 of 156. Round 2: 0 of 61 (winners 12-1 at 20 days t 3.08, not a find).
  Round 3: `peer_lag` at 5 days t 7.66. Round 5: 0 of 12 (best t 1.94). Round 7: 0 of 4
  (best t 1.36).
- Round 6: banded rows break even at 0.56% to 0.66% (about 0.52% to 0.63% after the
  undercount of trades); unbanded 0.56% and 0.55%. Hourly news best corrected t 0.07.
- Round 8 (job 1113): L0245 reversal, 1 position, Futu HK$10,000: gate 3 deflated 0.966,
  gate 4 passed (overfitting 0.013), hold-out opened 2026-12-07 and failed. L0249 peer
  lag, 1 position: gate 3 0.964, gate 4 failed (US only negative), hold-out closed.
  One-position break-even 1.94% and 1.62%; top group 0.33 and 0.21 deflated.
- Hourly history: Alpaca US from 2016-01-04; Futu HK 2018-11-06 to 2026-11-19.
- SEC earnings: 102 US stocks, quarters from 2009, in `data/cache/fundamentals/`.
- Suggestions: 14, 16, 18, 26, 28 `tested`; 20, 22, 36 `new` (36: order book, no data).
