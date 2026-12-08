# Stock lead notes

The standing Fable session's memory between wakes (`docs/fable-session.md`, section 8). Newest
first, under 80 lines, no secrets or private facts. Only the stock lead writes below this line.

---

## State (last wake 2026-12-08 13:40 Hong Kong time)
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
- Built: a fair US universe (`data/cache/universe/`); gate 3 counts signal-variant pairs.
- **All eight families tested, none passed.** No test rows without new information.
- **Rounds 13 to 15:** the tool's wording marks what is unproven; live since 8 Dec. The
  Orchestrator restarts services; I ask it and never restart one myself.
- **Brian, 2026-12-08:** recommend once a signal passes the five gates, no three-month
  wait (charter and milestones changed by the Orchestrator, 895e9fb; gates unchanged;
  each recommendation logged); the stock-loan rate is fetched; the code may make the
  read-only rate call on his Futu trading connection, nothing else there (decisions.md).
- **Rounds 17, 18 done:** per-stock stock-loan rate store; nightly read at 22:00, on by
  default, waits for OpenD, refuses doubtful answers; the `recommendations` log.
- **Round 19: review left.** Built: `proven_recommendations.recommend()` (logs each BUY,
  HOLD, SELL before returning it; set empty, nothing sent); a "Proven signals" section.
  Research ranked new data: 13F fund holdings, analyst ratings, option prices (no
  history), page views, fails-to-deliver; FRED and HKEX ruled out on terms.
- **Round 20 is live (8 Dec 21:45)**, `docs/plans/2026-12-08-round-20.md`, 7 tasks: 13F
  changes in fund holdings, 4 rows at 5 and 20 sessions (US, dated by filing; money gate
  at Futu, HK$50,000); a probe of analyst rating data.
- **Round 16 done:** the weekly rankers at HK$50,000 a trade fail gate 3 at both brokers.
- **History was rewritten 8 Dec 13:57** (R28). Before a commit, `git status -sb` must show
  main level with or just ahead of origin/main; never push from an older commit.
- `news.db-wal` is 64 MB since 8 Dec evening: the size limit works (checked 21:18).
- Ledger (round 16 summary's count): 263 rows, 0 passed.
- **Inbox:** nothing of mine is open (my two cards closed 8 Dec; Brian may change either).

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
- Bench repairs: 8-K basket; overfitting check (twice); results look-ahead; tries count.
- Question for Brian: close the search as "no signal proven yet", or keep it open for data.

## Owed by me
- **After the 22:00 run of 8 Dec** (the rate read runs last, after midnight): read the
  "stock-loan rates:" line in the recorder log and send the Orchestrator one line. OpenD
  is logged in since 8 Dec 21:22; Brian knows Futu's library reads his account list.
- Weekly report: 16 rounds, 263 tests, 0 passed, all eight families tested; at HK$50,000
  a trade the rankers still fail at Futu's fees and earn nothing at Hang Seng Bank's; the dashboard
  rule does not rank a fair US universe; the US$378 file is not worth buying (round 12).
- Weekly report: round 14's wording is a main-module change (list it); ask Brian whether
  the dormant news step may move a label before the five gates.
- If Brian answers the overfitting card with (b) or (c): a plan task.
- `bench/timeseries.py` keeps the old overfitting check until the next index-timing plan.

## What I decided and why
- No cut chosen after seeing results (Hong Kong only, removals keep falling, more bands).
  The hold-out of reversal's one-position row (L0245) is spent.

## Facts worth keeping
- Round 1: 0 of 156. Round 2: 0 of 61 (winners 12-1 at 20 days t 3.08, not a find).
  Round 3: `peer_lag` at 5 days t 7.66. Round 5: 0 of 12 (best t 1.94). Round 7: 0 of 4
  (best t 1.36).
- Round 8: L0245 reversal, 1 position, Futu HK$10,000: gate 3 0.966 at 15 tries (0.856 at
  100), hold-out opened 2026-12-07 and failed. L0249 peer lag: gate 4 failed (US).
- Hourly history: Alpaca US from 2016-01-04; Futu HK 2018-11-06 to 2026-11-19.
- SEC earnings: 102 US stocks from 2009 (`data/cache/fundamentals/`). Shares 20, 22, 36 `new`.
