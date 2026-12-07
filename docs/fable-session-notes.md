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
- **Round 7 is live**, `docs/plans/2026-12-07-round-7.md`: Phase 1 done 18:00 (SEC earnings
  loaded, 102 stocks from 2009; `results_surprise` rows L0240 to L0243; planned-purchase
  fact sheet; noise copies respect listing dates). Job 1109 read by me 18:10: all 4 fail
  gate 2 (best revenue surprise at 20 sessions t 1.36). Left: 2.1b, 3.1, 3.2.
- **Rounds 1 to 6 are done.** Ledger (round 6 review's count): 239 rows, 0 passed, 199
  failed (185 at gate 2, 14 at gate 3), 40 skipped.
- **Card 2 answered 17:39 (Brian, via the Orchestrator): Futu fees may be used.** His exact
  words stay in `C:\Users\brian\.stock-lead\private-notes.md`; a tracked file says only
  "Futu fees may be used; small-account cost lines requested", generic trade sizes.
- **Round 8 is live (18:05)**, `docs/plans/2026-12-07-round-8.md`, 6 tasks: gate 3 by
  broker, trade size and a fixed number of positions; 8 rows (reversal and peer_lag, exit
  50%: top group at Futu HK$10,000 a trade; 1, 3, 5 positions at HK$10,000, 3,333, 2,000
  a trade); a small-trade cost table.
- **Open with Brian (inbox):** card 1, the overfitting check, my default (a) in use,
  repaired in round 6. Not mine: watcher restart (R9), live record (R14), Futu OpenD.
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
- Wants from Brian: the two cards (card 2 decides whether any weekly ranker can go on).

## Owed by me
- If Brian answers card 1 with (b) or (c): a plan task; rejudge rows that passed under (a).
- Weekly report: say which signals survive at Futu's fees and at small trade sizes (round 8).
- If an hourly news row ever clears gate 2: build the event version of gates 3 to 5; adjust
  hourly prices for splits; drop last-bar entries; apply the 7-day label rule.
- The index-timing runner (`bench/timeseries.py`) keeps the old overfitting check until
  the next index-timing plan (open-items).
- Futu round trip by trade size (HK / US): HK$10,000 0.52% / 0.31%; 5,000 0.82% / 0.62%;
  3,333 1.16% / 0.92%; 2,000 1.72% / 1.54% (`2026-12-07-small-trade-cost.md`).
- Planned purchase (round 7 fact sheet): the rankers' top 10% beat the average stock by
  0.4% to 0.5% over 5 sessions (t about 5, mostly HK); nothing at 20 to 250 sessions.

## What I decided and why
- Rounds 2, 3: hold-out once per variant, longest horizon first; bench jobs on 1 thread;
  a news row must also clear on stories labelled within 7 days (hindsight in 2026 labels).
- Round 5: no long-term reversal test (survivors only); 60-period floor at 60 sessions.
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
- Suggestions: 14, 16, 18, 26, 28 `tested`; 20, 22, 36 `new` (36: order book, no data).
