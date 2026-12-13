# Stock lead notes

The standing Fable session's memory between wakes (`docs/fable-session.md`, section 8). Newest
first, under 80 lines, no secrets or private facts. Only the stock lead writes below this line.

---

## State (last wake 2026-12-13 Hong Kong time)
- **Waiter:** `repo\.claude\orchestrator\wait-event.ps1 -RuntimeDir %USERPROFILE%\.stock-lead
  -Project stock -WakeAt "2026-12-20 19:00"`, in the background. It wakes on every worker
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
- **All eight families tested, none passed.** No test rows without new information.
- **Rounds 13 to 15:** the tool's wording marks what is unproven (live). The Orchestrator
  restarts services; I never do.
- **The owner, 2026-12-08:** recommend once a signal passes the five gates, no three-month
  wait (charter and milestones changed by the Orchestrator, 895e9fb; gates unchanged;
  each recommendation logged); the stock-loan rate is fetched; the code may make the
  read-only rate call on his Futu trading connection, nothing else there (decisions.md).
- **Rounds 19, 21 done:** the path from a proven signal to a logged recommendation
  (nightly at 22:00, the bench's schedule). What the first proven entry still needs is
  listed in `docs/open-items.md` ("Before the first signal joins the proven set").
- **Rounds 20, 22: new data, both fail gate 2.** 13F fund holdings (L0264 to L0267, best
  t 0.87) and analyst rating changes from the day after the stamp (L0268 to L0271,
  about 3,700 events, best t 0.18). Ledger: 271 rows, 0 passed. Round 22's review is left.
- **Yahoo through yfinance is allowed for data in general** (the owner, 9 Dec, inbox
  Answered; the orchestrator's reading: option c). Not changed: the skip rule for
  HKEX and FINRA. **Round 30 live 13 Dec** (`docs/plans/2026-12-13-round-30.md`): nightly
  rating read and option-chain summaries; four option signals fixed there, test ~Mar 2027.
- **Shares reach me as events since 10 Dec** (requests R31). `docs/suggestions.json`:
  share 40 is `new` (a value score: earnings yield, price-to-book). Next research round:
  test value on the fair US universe if the fundamentals store is point-in-time; run
  `ideas_cli suggest` first. Shares 20, 22, 36 keep their one-line reasons.
- **Nightly run (rounds 23, 27 live since 9 Dec):** Alpaca, Futu and stock-loan reads
  work. **Yahoo fails:** 9 and 10 Dec `done=7 failed=330+`, the hour spent on failures.
  Round 28 Task 1.1 fixed it 11 Dec (VPN made each new connection 12-14 s, past the
  library's 10 s; now 60 s, one reused thread). Live 11, 12 Dec: `done=423 failed=3`, ~14 min.
- **Round 26 closed 11 Dec:** watcher near 1.6 GB (was 4.7). Its six review calls are in
  round 28's plan. It rises about 40 MB a day; no third replay (open-items): read the
  watcher's memory lines for each weekly report; a worker looks if a day passes 2.5 GB.
- **History was rewritten 8 Dec 13:57** (R28). Before a commit, `git status -sb` must show
  main level with or just ahead of origin/main; never push from an older commit.
- **Inbox:** nothing of mine is open (my two cards closed 8 Dec; the owner may change either).

## For the weekly report (due Sunday 13 Dec, `docs/reports/2026-12-13.md`)
- Only two signals rank stocks: last week's losers (reversal) and stocks lagging their
  peers, both at one week. They earn about 0.6% a round trip before costs.
- News: no drift from the next open or within the hour. Slow signals and results
  surprises do not rank.
- **The owner, 11 Dec: the report's goal is to teach** ("learn more about the works done,
  about the stock, about the algorithm"): plain words, terms defined, phone-readable;
  format in `docs/reports/README.md`. First one written 11 Dec (`2026-12-13.md`);
  update that file if more happens before Sunday. It also goes to Telegram.
- **Before a card for the owner:** check `docs/decisions.md` and the inbox's Answered
  section; if an earlier decision settles it, go on without a card. yfinance for any Yahoo
  data is settled (9 Dec); never raise Yahoo's terms with him again.
- **Public repo guard since 8 Dec:** new lines and commit messages say "the owner", never
  his first name, and carry no absolute path under the Windows user folder. Stage,
  commit and push as three commands (a chained command passes the guard unchecked).
  Since 11 Dec every plan's rules also say: no network details of the PC (VPN provider,
  adapter names, addresses) in a tracked file, commit message or log line.
- **Round 25 closed 9 Dec:** `tests/test_no_personal_details.py` guards files outside `docs/`.

## Owed by me
- Report `2026-12-13.md` final. Next `2026-12-20.md`. First night 13 Dec: options 198 rows, 327 s;
  ratings `rows_added=0`, newest stamp 12 Nov: frozen feed? Read weekly; decide 10 Jan (open-items).
- Rounds 28, 29 closed 11 Dec; value failed gate 2 (L0272-73). Rounds 30, 31 closed 13 Dec. Summer-time call due 14 Mar.

## What I decided and why
- No cut chosen after seeing results (Hong Kong only, removals keep falling, more bands).
  The hold-out of reversal's one-position row (L0245) is spent.
