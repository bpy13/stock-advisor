# Stock lead notes

The standing Fable session's memory between wakes (`docs/fable-session.md`, section 8). Newest
first, under 80 lines, no secrets or private facts. Only the stock lead writes below this line.

---

## State (last wake 2026-12-08 13:40 Hong Kong time)
- **Waiter:** `repo\.claude\orchestrator\wait-event.ps1 -RuntimeDir %USERPROFILE%\.stock-lead
  -Project stock -WakeAt "2026-12-13 19:00"`, in the background. It wakes on every worker
  event of this project (often twice for one task), health events, this repo's queue jobs
  and `-WakeAt`; not on a plain commit. Worker QUESTIONs: answer by message and into
  `%USERPROFILE%\.stock-lead\answers\stock-s<slot>.txt`.
- **The owner, 2026-12-07 (relayed by the Orchestrator): "stock lead should never stop for my
  answer".** An open card never holds a round: my pick is the working default, the card
  says so and stays open. Still his: trades, spending, publishing, the live record.
  `docs/decisions.md` is the orchestrator's to write.
- **The owner, 2026-12-07: Futu fees may be used.** His exact words are in
  `%USERPROFILE%\.stock-lead\private-notes.md`; a tracked file says only that, with
  generic trade sizes. Nothing private in this repo, commit messages included.
- Built: a fair US universe (`data/cache/universe/`); gate 3 counts signal-variant pairs.
- **All eight families tested, none passed.** No test rows without new information.
- **Rounds 13 to 15:** the tool's wording marks what is unproven (live). The Orchestrator
  restarts services; I never do.
- **The owner, 2026-12-08:** recommend once a signal passes the five gates, no three-month
  wait (charter and milestones changed by the Orchestrator, 895e9fb; gates unchanged;
  each recommendation logged); the stock-loan rate is fetched; the code may make the
  read-only rate call on his Futu trading connection, nothing else there (decisions.md).
- **Rounds 17, 18:** stock-loan rate store and nightly read (22:00 run, read-only call).
- **Rounds 19, 21 done:** the path from a proven signal to a logged recommendation
  (nightly at 22:00, the bench's schedule). What the first proven entry still needs is
  listed in `docs/open-items.md` ("Before the first signal joins the proven set").
- **Rounds 20, 22: new data, both fail gate 2.** 13F fund holdings (L0264 to L0267, best
  t 0.87) and analyst rating changes from the day after the stamp (L0268 to L0271,
  about 3,700 events, best t 0.18). Ledger: 271 rows, 0 passed. Round 22's review is left.
- **Yahoo through yfinance is allowed for data in general** (the owner, 9 Dec, inbox
  Answered; the orchestrator's reading: option c). Not changed: the skip rule for
  HKEX and FINRA. Next, after round 23's review: a round of recorders (option-chain
  summaries nightly; the rating store kept current).
- First stock-loan rate read worked: 9 Dec 00:47, 206 rates, 2 stocks not shortable.
- **Round 23 is live (9 Dec 00:20)**, `docs/plans/2026-12-09-round-23.md`: the nightly
  price refresh times out most nights (Yahoo, Alpaca) and can starve the last steps;
  diagnose, reorder (stock-loan read first), fix.
- **History was rewritten 8 Dec 13:57** (R28). Before a commit, `git status -sb` must show
  main level with or just ahead of origin/main; never push from an older commit.
- `news.db-wal` is 64 MB since 8 Dec evening: the size limit works (checked 21:18).
- Ledger (round 16 summary's count): 263 rows, 0 passed.
- **Inbox:** nothing of mine is open (my two cards closed 8 Dec; the owner may change either).

## For the weekly report (due Sunday 13 Dec, `docs/reports/2026-12-13.md`)
- Only two signals rank stocks: last week's losers (reversal) and stocks lagging their
  peers, both at one week. They earn about 0.6% a round trip before costs.
- News: no drift from the next open or within the hour. Slow signals and results
  surprises do not rank.
- Question for the owner: close the search as "no signal proven yet", or keep it open for data.

- **Before a card for the owner:** check `docs/decisions.md` and the inbox's Answered
  section; if an earlier decision settles it, go on without a card. yfinance for any Yahoo
  data is settled (9 Dec); never raise Yahoo's terms with him again.
- **Public repo guard since 8 Dec:** new lines and commit messages say "the owner", never
  his first name, and carry no absolute path under the Windows user folder. Stage,
  commit and push as three commands (a chained command passes the guard unchecked).
- **Round 25 is live (9 Dec 01:25)**, `docs/plans/2026-12-09-round-25.md`: the owner's first
  name and personal paths out of every current file (his word, 9 Dec); no history rewrite.

## Owed by me
- Weekly report: 16 rounds, 263 tests, 0 passed, all eight families tested; at HK$50,000
  a trade the rankers still fail at Futu's fees and earn nothing at Hang Seng Bank's; the dashboard
  rule does not rank a fair US universe; the US$378 file is not worth buying (round 12).
- Weekly report: round 14's wording is a main-module change (list it); ask the owner whether
  the dormant news step may move a label before the five gates.

## What I decided and why
- No cut chosen after seeing results (Hong Kong only, removals keep falling, more bands).
  The hold-out of reversal's one-position row (L0245) is spent.

## Facts worth keeping
- Round 8: L0245 reversal, 1 position, Futu HK$10,000: gate 3 0.966 at 15 tries (0.856 at
  100), hold-out opened 2026-12-07 and failed. L0249 peer lag: gate 4 failed (US).
