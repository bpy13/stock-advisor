# Stock lead notes

The standing Fable session's memory between wakes (`docs/fable-session.md`, section 8). Newest
first, under 80 lines, no secrets or private facts. Only the stock lead writes below this line.

---

## State (last wake 2026-12-07 17:40 Hong Kong time)
- **Waiter:** `repo\.claude\orchestrator\wait-event.ps1 -RuntimeDir C:\Users\brian\.stock-lead
  -Project stock -WakeAt "2026-12-13 19:00"`, in the background. It wakes on every worker
  event of this project (often twice for one task), health events, this repo's queue jobs
  and `-WakeAt`; not on a plain commit. Worker QUESTIONs: answer by message and into
  `C:\Users\brian\.stock-lead\answers\stock-s<slot>.txt`.
- **Brian, 2026-12-07 (relayed by the Orchestrator): "stock lead should never stop for my
  answer".** An open card never holds a round: my pick is the working default, the card
  says so and stays open. Still his: trades, spending, publishing, the live record.
  `docs/decisions.md` is the orchestrator's to write (it recorded these words).
- **Round 7 is live (17:40)**, `docs/plans/2026-12-07-round-7.md`, 9 tasks: SEC reported
  earnings with filing dates (Task 1.1 reads the service's access rules first and stops if
  scripts are forbidden); `results_surprise` (eps and revenue, 20 and 60 sessions, 4 rows,
  US only); a fact sheet with no pass mark on picking a planned purchase by the rankers;
  Task 1.4 makes the overfitting check's noise copies respect listing dates.
- **Rounds 1 to 6 are done.** Ledger (round 6 review's count): 239 rows, 0 passed, 199
  failed (185 at gate 2, 14 at gate 3), 40 skipped.
- **Open with Brian (inbox, both mine, both with my default in use):**
  1. The overfitting check (default a, repaired in round 6: a row's own scores against
     three copies handed to other stocks; each variant judged on its own).
  2. Broker fees and trade size (default a: the strict setting stays).
  Not mine but open: watcher restart (R9), live record start (R14), Futu OpenD.
- After each round's review: I draft the next round at the summary and publish it when
  the review ends (both may touch `gates.py`). When the health check releases a report
  task it strips the job ids: I add a "The jobs" note naming the run folders.

## For the weekly report (due Sunday 13 Dec, `docs/reports/2026-12-13.md`)
- Six rounds: 239 tests, 0 passed; nothing changed in the main module; cost about US$0.001.
- Cost is the wall, not ranking: 14 tests reached the money gate, all daily or weekly
  price rankings (1-week reversal, lagging one's peers, past winners). They earn about 0.6%
  a round trip before costs; the bench charges 2.2% (the dearer broker, HK$10,000). Futu's
  fees are 0.52% (HK) and 0.31% (US) at HK$10,000, and 0.28% and 0.06% at HK$50,000.
- Selling less often (round 6) does not change the 0.6%. Slow signals (round 5) do not rank.
- News: no drift from the next open (rounds 2, 3) or within the hour (round 6, best t 0.07).
- Bench repairs this week: round 1's one "positive after costs" number was a bug (8-K
  basket); the new overfitting check was flawed and is repaired; both cards run on my
  defaults since 7 Dec.
- Round 1 flaw, not rerun: it ranked the three indices among the stocks.
- Wants from Brian: the two cards (card 2 decides whether any weekly ranker can go on).
- Mention, do not press: gate 2 on overlapping periods would give long holds more power,
  but `docs/milestones.md` says periods must not overlap.

## Owed by me
- If Brian answers card 1 with (b) or (c): a plan task; rejudge rows that passed under (a).
- If Brian answers card 2 with Futu: a round that reruns gate 3 for the rows that cleared
  gate 2, as counted new tries, with the hold-out rule as before.
- If an hourly news row ever clears gate 2: build the event version of gates 3 to 5; adjust
  hourly prices for splits; drop last-bar entries; apply the 7-day label rule.
- The index-timing runner (`bench/timeseries.py`) keeps the old overfitting check until
  the next index-timing plan (open-items).
- Kept for later: share 22 (review tone, free set ends Sept 2023); index changes (today's
  watchlist holds under 100 past additions).

## What I decided and why
- Round 2: pass marks unchanged; hold-out once per variant, longest horizon first;
  per-stock news as an event study; one-sided news tests; bench jobs on 1 thread.
- Round 3: no sign flips; labels made in 2026 may carry hindsight, so a news row must also
  clear on stories labelled within 7 days; index timing starts 1987-01-01.
- Round 5: no long-term reversal test (today's watchlist holds only survivors); a floor of
  60 periods for a 60-session row.
- Round 6: hourly rows leave out stories stamped exactly on the hour (date stamps; in the
  end 2 pairs in-sample); hourly rows stop at gate 2; no in-session-only cut after seeing
  the data.
- Round 7: the planned-purchase study is facts only; it changes no gate and no ledger row.

## Facts worth keeping
- Round 1: 0 of 156. Price signals rank at 1 day (t 3 to 7.6), fail gate 3 on cost.
- Round 2: 0 of 61, all at gate 2. Best: winners 12-1 at 20 days t 3.08 (not a find).
- Round 3: `peer_lag` at 5 days t 7.66 and 5.41, fails gate 3; at 20 days t 2.18.
- Round 4: gate 3 held stocks with no filing for `filing_8k`; L0035 rerun fails (-1.96).
- Round 5: 0 of 12, all at gate 2 (slow signals at 20 and 60 sessions; best t 1.94).
- Round 6: 0 of 10. Banded rows t 5.91 and 5.41, Sharpe -2.2 to -3.1 a year, break-even
  0.56% to 0.66% (about 0.52% to 0.63% after the review's undercount of trades); unbanded
  0.56% and 0.55%, 44.8 round trips a year against 27 to 35.
- Hourly history: Alpaca US from 2016-01-04; Futu HK 2018-11-06 to 2026-11-19. Hourly news
  events in-sample: about 2,700 US, under 50 a kind in Hong Kong.
- News is thin: about 780 stock-sessions a year with news since 2016, mostly newspapers.
- Suggestions: 14, 16, 18, 26, 28 `tested`; 20, 22, 36 `new` (36: order book, no data).
