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
- **Rounds 9 to 11 done.** Gate 3 counts distinct signal and variant pairs (card open).
  Fair US universe built: S&P 500 members on each date from 2016, Alpaca bars under
  `data/cache/universe/`. Survivors flattered the dashboard rule; no ranker ranks it.
- **Round 12: review left.** Index changes after the effective date: additions t -1.38 and
  -0.51 (149 events); removals too few events (86, 85; they kept falling, -3.15% at 20
  sessions, not to be registered). All eight families of the milestone's list are tested.
- **I add no more test rows on the data in hand** (each would be a cut after the data).
  Closing the search formally is Brian's call: weekly report.
- **Round 13: review left.** Audit: 26 items, 9 sound proven but are not (BUY/HOLD/SELL on
  dashboard and report, the method table, three ideas verdicts, a dormant "(proven: add)");
  no survivor statement. Tests: 6 pass, 11 strict expected failures. I was wrong to say
  the dashboard already marked its rule unproven.
- **Next: publish round 14 when round 13's review ends.** Draft in my scratchpad
  (`2026-12-07-round-14.md`): the audit's List 2 wording changes, words only, labels and
  "add" kept; then tell the Orchestrator the dashboard needs a restart to show them.
- Ledger (counted by me 18:30):
  255 rows, 0 passed, 215 failed, 40 skipped (21:40).
- **Open with Brian (inbox), my defaults in use:** the overfitting check (a); the count of
  tries (a, sent to the Orchestrator 19:00). Not mine: watcher restart (R9), live record (R14), Futu OpenD.
- Habit: I draft the next round at a round's summary and publish it when no open task
  shares its files. Report workers find job ids in the queue task's board file.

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
- Planned purchase: the rankers add 0.4% to 0.5% in the first week, mostly in Hong Kong.
- Bench repairs: 8-K basket; overfitting check (twice); results look-ahead; tries count.
- Question for Brian: close the search as "no signal proven yet", or keep it open for data.

## Owed by me
- Weekly report: 12 rounds, 255 tests, 0 passed, all eight families tested; the dashboard
  rule does not rank a fair US universe; the US$378 file is not worth buying (round 12).
- Weekly report: round 14's wording is a main-module change (list it); ask Brian whether
  the dormant news step may move a label before the five gates.
- If Brian answers the overfitting card with (b) or (c): a plan task.
- The index-timing runner (`bench/timeseries.py`) keeps the old overfitting check until
  the next index-timing plan (open-items).

## What I decided and why
- No cut chosen after seeing results (Hong Kong only, removals keep falling, more bands).
  The hold-out of reversal's one-position row (L0245) is spent.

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
- SEC earnings: 102 US stocks from 2009 (`data/cache/fundamentals/`). Shares 20, 22, 36 `new`.
