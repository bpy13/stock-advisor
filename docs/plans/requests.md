# Requests: stock

Goal: answer Brian's requests that fit this project's scope, outside any milestone plan. Each request
becomes one task here, written by the orchestrator with Brian's words, and a worker builds it (repo
CLAUDE.md, docs/decisions.md and the project rules apply). Drafts (emails, answers, interview prep,
cheat sheets) are written to a file the task names; the orchestrator checks them and passes them on.

Constraints: as in docs/decisions.md and CLAUDE.md. A request outside the project's scope, or one
that needs a decision only Brian can make, goes to docs/inbox.md instead.

Acceptance: each task's "Done when" line.

## Tasks

- [x] **Task R1: carry over what the pinned session knew, before it retires** (sonnet) `[parallel-ok]`
  - Why: Brian is retiring the pinned sessions and handing new requests to the orchestrator's workers (Brian, 2026-11-26: "I'm not retiring the project, only the pinned session. Honestly it should cover all the currently pinned session except for hk-games marketing, and dating"). A worker sees only repo files, so what the session learned in chat must be written into the repo.
  - Source: the pinned session local_7ab67b27 "Stock"; transcripts are the .jsonl files in `C:\Users\brian\.claude\projects\C--Users-brian-OneDrive-Documents-workspace-repo-stock-advisor\` (each /clear starts a new file: read all of them, Brian's own messages first).
  - What: (1) Brian's rulings and preferences given only in chat go into docs/decisions.md as decisions, each ending `(Brian, <date>: "<his words>")`; (2) facts and how-tos the session learned (setup steps, how to run or restart a live service, where data lives, known pitfalls) go into CLAUDE.md or a docs file; (3) lines in CLAUDE.md or docs that are now stale or wrong are corrected (for example "not run by the orchestrator's workers" or "not registered": the project is now registered); (4) anything unfinished in the session becomes an entry in docs/open-items.md (or the inbox if only Brian can decide).
  - Done when: the commit lists each added decision and fact with its source date; nothing contradicts docs/decisions.md; `git diff --stat` touches only docs and CLAUDE.md; pushed. Report the count of rulings and facts added.
  - Notes: read only from the transcripts; never read `.env` or `secrets`; never copy tokens, keys, passwords, phone numbers or other people's names or messages into the repo; no code changes.

- [x] **Task R2: which market-position data can we get: order book depth, open interest, crowded positioning** (sonnet) `[parallel-ok]` (checkpoint)
  - Why: Brian, 2026-11-26, on what "market position" data the strategies should use: "I'm thinking of order book depth, open interest, or crowded positioning".
  - What: for the markets the tool covers, find for each of the three where the data comes from, whether it is free or what it costs, how far back it goes and how often it updates, and any terms that forbid our use. Order book depth: the data feed the project already holds (for example Futu OpenAPI levels) or exchange feeds. Open interest: HKEX stock options and futures, US options. Crowded positioning: SFC short positions (already stored), short interest, CFTC Commitments of Traders, fund holdings, insider trades (already stored). Fetch one real sample of each free source the project can already reach (read-only, no paid sign-up, no new key).
  - Done when: `docs/research/market-position-sources.md` has a table (data / source / cost / history / update frequency / sample fetched yes-no / terms) with links, a recommendation of which one or two to add first and what each would add to a strategy, and an inbox question to Brian: which to build (default: the recommended ones). Pushed. No code changes; no paid API or sign-up.

- [x] **Task R3: can we get Futu order book depth, and on what terms** (sonnet) `[parallel-ok]` (slot 1 only)
  - Why: Brian, 2026-11-26, after Task R2 left Futu order book depth unchecked (OpenD was not running): "what's up with Futu depth?", then "I mean can you check".
  - What: (1) from Futu's own OpenAPI documentation (with links): what order-book depth an account gets for HK and US stocks without paying (levels, delay), what quote right (for example HK LV2) full 10-level depth needs and its price, and how many stocks can be subscribed at once at each quota tier; (2) on this PC, read-only: whether OpenD is installed, where, and whether this repo already has Futu config or code (say which files); (3) if OpenD is already running and logged in, fetch one HK order book (for example 00700) with `get_order_book` and record how many levels came back. Do not start OpenD, log in, or type any password, passkey or code: if it is not running, say so and stop that step.
  - Done when: a "Futu order book depth" section is added to `docs/research/market-position-sources.md` with the free vs paid levels, the quota numbers, OpenD's state on this PC and the sample (or why none), and the R2 inbox question is updated with what it means for option (d). Pushed. No code changes, no purchase, no sign-up.

- [x] **Task R4: collect HKEX stock-option open interest and CFTC positioning** (sonnet) `[parallel-ok]` CFTC half built and live-run 2026-11-26 (6,835 rows, latest week 2026-11-17, 02:00 backfill runs it); HKEX half stopped: its terms forbid scripted access, question in `docs/inbox.md`.
  - Why: Brian, 2026-11-26, on Task R2's card: "go with the recommended route and discard Futu".
  - What: two new collectors in the project's existing source pattern (see how the SFC short positions and insider trades are stored, and `docs/research/market-position-sources.md` for URLs): (1) HKEX Stock Options Daily Market Report: per underlying stock, calls and puts open interest and volume per day, with a backfill as far back as the files go (say how far); (2) CFTC Commitments of Traders (Socrata JSON, no key): weekly speculator and commercial positions for the futures markets the tool already watches (say which), with history. Each runs on the existing schedule, skips days already stored, and is read-only toward the outside. Check HKEX's terms of use for scripted download first; if they forbid it, stop (1) and put it in the inbox.
  - Done when: tests for both parsers (failing first) pass with the full suite; a live run stores the latest HKEX day and the latest CFTC week (row counts given); the scheduled job runs them; docs (CLAUDE.md data list, decisions) updated; pushed. If a live service must pick up the change, restart it through its scheduled task and check its log. No paid API.


- [x] **Task R5: backtest the two trading ideas Brian shared on 2026-11-28** (opus) (slot 1 only) `[parallel-ok]` Done 2026-11-28 by slot 1: `docs/research/2026-11-28-shared-ideas-backtest.md`.
  - Why: Brian, 2026-11-28: "I also sent another one, backtest both" (after "it should ask Stock to test"). Decision of 2026-11-17: the tool should test trading ideas that come from social media.
  - Source: `C:\Users\brian\OneDrive\Documents\workspace\repo\research-inbox\data\shared\items.jsonl` (read only), items 14 (a claimed Buffett/Munger "screen line" S&P 500 timing rule with a free TradingView indicator; note "Check with Stock") and 16 (note "Check for stock"; still being summarised at 11:58, wait for its status `done` there). Read each item's summary and answer; nothing is fetched from Instagram.
  - What: for each idea, (1) write the rule exactly as the post states it (entry, exit, instrument, timeframe), and where the post is vague, the most literal reading plus at most one alternative, each named; (2) backtest it on the project's own price data (fetch only from sources the project already uses) over the longest history available, against buy-and-hold of the same instrument: total and yearly return, max drawdown, number of trades, time in the market, and the result split into halves to show whether it holds out of sample; costs of 0.1 % a trade; (3) a plain verdict in two lines: does it beat holding, and is it the claim the post makes. If an idea cannot be made into a testable rule, say why in one line.
  - Done when: `docs/research/2026-11-28-shared-ideas-backtest.md` with each rule, the table, one equity-curve picture per idea (PNG, readable on a phone) and the verdicts; the backtest script committed with a test on a small synthetic series whose result is known; pushed. Report the two verdicts in under 100 words.
  - Notes: no orders, no broker calls; nothing personal in the committed files.
- [ ] **Task R6: Telegram alerts retry, keep an outbox and log each alert** (sonnet) `[parallel-ok]` (slot 1 only) (taken: slot 1, 2026-11-28 12:00)
  - Why: Brian, 2026-11-28: "And make telegram a skill so all services that use this can adopt the same skillset (probably need tailored spec for each app)"; the claude-framework Task R2 worker listed this app's gaps in `docs/telegram-spec.md` ("Gaps against the skill's rules"). Brian, 2026-11-28, on those gap fixes: "I thought I already ordered the fix, please go ahead".
  - What: per the shared skill (`/telegram-bot`) and `docs/telegram-spec.md`'s gaps: a failed send is retried with backoff; one still unsent goes to an outbox on disk and is sent next run (marked late); each alert logs one line (sent / queued / failed, never the token); a restart script that stops and starts the alert service and checks its log, so Brian no longer types the stop step. Failing test first. Update the gaps section. The repo is PUBLIC: no personal data in commits.
  - Done when: tests show retry, outbox and resend; full suite and ruff pass; the service restarted with the new script and its log shows it running; pushed. No test Telegram message to Brian.

## Self-review
- Each task quotes Brian's request and has a Done when line.
  - Closed 2026-11-26: CFTC built and stored; HKEX half dropped on Brian's "Skip HKEX".

