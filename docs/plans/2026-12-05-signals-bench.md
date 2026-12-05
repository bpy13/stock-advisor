# Plan: signals, their honest test, round 1 and the live record (2026-12-05)

Milestone 3 of `docs/milestones.md`, the part that may start beside milestone 2. Written for
workers who have not seen the planning chat. Written by requests Task R20.
Status: **draft, waiting for Brian's approval** (`docs/inbox.md`). Not registered with the
orchestrator: no worker builds it before Brian's "ok".

## Goal
A test bench that takes any signal through the five gates of milestone 3 and writes a report;
a ledger that records every test before it runs; one table of price inputs and slow signals per
stock per day and hour; round 1 run through the bench (price and slow signals, plus a
market-level news event study); a live record of what the tool shows each day; and the
candidate table of the intelligence module at US$0 (proposal section 6.4, option 1). Nothing is
sent to Telegram. Per-stock news signals wait for milestone 2.

## Approach
1. **Bench first, proven on known numbers.** Each statistic is code under
   `stock_advisor/bench/`, tested against the worked numbers of its source paper (formulas and
   sources: `docs/research/2026-11-10-strategy-verification.md`, sections 3a to 3g). A random
   signal must fail the gates; a planted one must pass. Only then does a real signal run.
2. **Ledger before every run.** `docs/ledger/signals.csv` gets a row (signal, reason, horizon,
   stocks, date, who asked) before the test runs; the result fills in after. Failures stay. Its
   count of independent tries deflates every Sharpe ratio.
3. **One table.** A builder writes one row per stock per day (and per hour where hourly bars
   exist) with price inputs and slow signals, each slow signal dated by when it was public, not
   by the period it describes. News columns join after milestone 2.
4. **Round 1** runs as queue jobs (build-and-queue task, then a report task), one gate report
   per signal under `docs/study-results/`, and one round summary for the standing Fable
   session, which reports to Brian weekly (`docs/fable-session.md`; changed by requests Task
   R23 on 2026-12-06 from "one card to Brian for the whole round").
5. **Live record and candidates** run inside things that already run: the nightly 22:00
   recorder writes the live record; the watcher raises and checks candidates. Both are US$0.
6. **Separation** (proposal section 3): the watcher, report and dashboard never import
   `stock_advisor/bench/`. A failed experiment cannot break them.

## Constraints (verbatim from `docs/decisions.md`)
- 2026-11-10 (Brian, "default"): every signal goes through a ledger and five gates: a written
  reason; ranking power; money after costs; robustness; a hold-out opened once. Details in
  `docs/milestones.md`, milestone 3.
- 2026-11-10 (Brian): the pass mark is the strict one, a t-stat of 3: "strict is fine, as we
  don't plan to frequently trade due to trade cost. It should be able to capture news induced
  swing in the market". Claude's reading of the second sentence: news signals are a required
  candidate family and are tested in the first round, with the event study.
- 2026-11-10 (Brian): the past-year-winners signal "should be one of the many". No candidate is
  favoured.
- 2026-11-10 (Claude's defaults, Brian may change any): the gate numbers that Brian did not
  discuss one by one: deflated Sharpe ratio of 0.95, probability of backtest overfitting at most
  0.05, false finds capped at 5% per round, a two-year hold-out that must keep half the effect,
  a three-month live record before alerts, and proving the bench on the source papers' numbers.
- 2026-11-11 (Brian): milestone 3's test bench adds a long-short version of gate 3 for pairs
  signals, reported apart from the buy-only results. Short sales go through moomoo (Futu), and
  the cost includes moomoo's interest on borrowed shares.
- 2026-11-10 (Brian): "git ignore any private info". Anything that says where Brian's money or
  shares are, which accounts he holds, his cash, his holdings or his personal circumstances
  goes under `docs/private/` or `data/`; git ignores both.
- 2026-12-05: in the intelligence module, live information comes first, before it drives a
  significant price change; a price or volume move does not raise a candidate, it may only add
  weight to the strength of a signal that live information raised.
- 2026-12-05 (Brian): milestone 3 starts now, beside milestone 2: "sure, go ahead and start
  Milestone 3 now" (inbox question "May milestone 3's test bench, signal table, first round and
  live record start now", option (a): a plan is written for his approval; per-stock news signals
  wait for milestone 2).
- 2026-11-26 (Brian, defaults): these items [research-inbox shares] never go to Telegram.

## Questions still open with Brian: this plan assumes no answer
- **The Fable managing role** (requests Task R14; ANSWERED 2026-12-06, requests Task R23): a
  standing Fable session, the stock lead (`docs/fable-session.md`), owns this plan from now on
  and writes round 2. This plan ends at round 1's summary (Task 4.4), not a card.
- **Paid web search** (requests Task R17; ANSWERED 2026-12-06, see Task 3.6): at approval no search caller was built here, not even behind a
  setting. If Brian says yes, its tasks are added then.
- **Futu OpenD** (requests Task R14): Hong Kong hourly rows are built from whatever bars the
  store holds (Futu's newest is 2026-11-19). Hong Kong 1-hour tests run only if those bars are
  fresh when Task 4.2a runs; otherwise that task records "skipped: hourly bars stale" in the
  ledger and tests daily horizons.
- **The news model's "add"** (requests Task R13): the live record stores the news model's
  forecast and its action as they are at run time; nothing here changes the action.
- **The watcher restart** (requests Task R9): Tasks 3.1 and 3.3 change watcher code. Task 3.5
  restarts it with `svc.ps1` only if workers may; otherwise it joins that inbox item.

## Defaults in this plan (Claude's; Brian may change any by answering the approval card)
- **Hold-out start: 2024-12-01**, fixed in `stock_advisor/bench/config.py`, the same for every
  round. Gate 5 opens it once per signal variant and the ledger records the opening.
- **Gate 3 cost:** the dearer of the Hang Seng Bank and Futu fee tables (`fees.py`) for each
  market, on a trade of HK$10,000 (US$1,300 for US stocks), the milestone 4 minimum, so the
  percent cost is the highest a real trade would pay. Gate 4 doubles it.
- **Bought at:** the first price Brian could have traded at: the next session's open for a
  daily signal computed after the close; the next hourly bar's open for an hourly one.
- **The universe:** today's watchlist (`watchlist.load_watchlist`). Every report states that it
  holds today's index members only, which flatters the past (milestone 3, "Honest labels").
- **The live record runs at 22:00 Hong Kong time**, inside the nightly recorder, after its price
  refresh. Hong Kong rows use that day's close, first tradable at the next 09:30 Hong Kong
  open; US rows use the last US close, first tradable at that evening's US open.
- **Tracked files carry no holding.** The ledger's "stocks" column names a universe
  ("watchlist", "HSI members", "S&P 100"), never a holding. Per-symbol detail goes under
  `data/bench/`.

## Acceptance criteria (milestone 3 lines this plan covers)
- A. **Ledger:** one tracked file records every test before it runs; failures stay; the count of
  tries comes from it. (Task 1.1)
- B. **Test bench:** one command takes a signal through five gates and writes a report; a fail
  stops the signal; long-short gate 3 for pairs. (Tasks 1.2, 1.3, 1.4)
- C. **The bench is proven first:** each statistic reproduces its source paper's numbers; a
  random signal fails, a planted one passes. (Tasks 1.2, 1.3, 1.5)
- D. **Table:** one table, a row per stock per day and per hour, price inputs and slow signals.
  News inputs join after milestone 2. (Tasks 2.1, 2.2)
- E. **Round 1:** price and slow signals and a market-level news event study, each ending in
  the ledger as passed or failed. (Tasks 4.1 to 4.4)
- F. **Live record:** stored daily, starting now, so the three-month clock runs. (Task 3.2)
- G. **Candidate table** (proposal 6.4, option 1): raised by live information only, checked by
  news, marked late when a move came first. (Tasks 3.1, 3.3, 3.4, 3.5)
- Not in this plan: the regression, honest labels on the dashboard, per-stock news signals,
  the Experiments tab, `config/signals.json`, milestone 4 sizing. They need passed signals,
  milestone 2, or a later plan.

## Shared files and resources
- `data/cache/news/news.db` has one writer at a time (`docs/known-issues.md`, "SQLite still has
  one writer"). Only Tasks 3.1 and 3.3 add tables or columns there, through `store.py`
  `_migrate`; they are not `[parallel-ok]` with each other. Bench jobs open it read-only
  (`mode=ro`).
- `stock_advisor/bench/config.py` is created by Task 1.1; later tasks only add names to it.
- `docs/ledger/signals.csv` is written only through `bench/ledger.py`.
- No port, no new scheduled task, no new dependency (`statsmodels` 0.15.0, `scipy`, `pandas`
  are installed).

## Time estimate
Basis (`orchestrator\durations.ps1`, 14 days): opus worker runs median 25.6 min across projects
(13.4 on stock, 7 runs), sonnet 6 min, fable 17.9 min; about 4 stock slots in parallel.
19 worker tasks (11 opus or fable, 8 sonnet): about 5.5 hours of worker time. The longest
chain (1.2 → 1.4 → 1.5 → 4.2a → job → 4.2b → 4.4 → 5.1) is about 2.5 hours of worker runs
plus the queue jobs, so about a day if the jobs start the same day.
Queue jobs, estimated from measured pieces on 2026-12-05 (one thread): loading the 216-symbol
daily panel 9 s; one rank-IC test with Newey-West errors over 2,640 dates 11 s; one
overfitting test (12,870 splits, 20 variants) 76 s. Round 1's price and slow job: about 8
signals x (3 horizons x 11 s + 76 s + about 30 s for gate 3), about 20 to 30 minutes. The event
study over 1.84 M events: not measured, estimated 30 to 60 minutes.
Waits named apart: queue time behind the game jobs (cpu lane, rank 3; job 276 waited days in
section 0 of the proposal); round 1 ends with a summary for the stock lead, not a card.

## Phase 1 – Ledger and test bench (opus; Task 1.1 sonnet)

- [x] **Task 1.1: ledger and bench config** (sonnet) `[parallel-ok]` <!-- task id=1.1 parallel=1 -->
  - Files: create `stock_advisor/bench/__init__.py`, `stock_advisor/bench/config.py`,
    `stock_advisor/bench/ledger.py`, `docs/ledger/signals.csv` (header only),
    `tests/test_bench_ledger.py`
  - Done when: `conda run -n stock_advisor python -m pytest -q tests/test_bench_ledger.py`
    passes, with tests that: a row is appended before a run with status `planned` and gets its
    result later without rewriting other rows; a second `planned` row for the same signal,
    variant and horizon is refused unless marked as a new variant; `count_tries(family)`
    returns the number of distinct signal families tried, and `count_variants(signal)` the
    variants of one signal (research 3d: "fifty variants of one idea are not fifty tries"); a
    "stocks" value naming a symbol in `data/transaction.csv` is refused.
  - Notes: columns `id, date, signal, family, variant, reason, horizon, universe, asked_by,
    status (planned|running|passed|failed|skipped), gate_reached, result, report_path,
    holdout_opened_at`. `config.py` holds `HOLDOUT_START = "2024-12-01"`, the gate pass marks
    (t 3.0, deflated Sharpe 0.95, overfitting 0.05, false finds 5%, hold-out half size) and
    `DATA_DIR = data/bench/`.

- [x] **Task 1.2: the statistics, each proven on its paper's numbers** (opus) `[parallel-ok]` <!-- task id=1.2 model=opus parallel=1 -->
  - Files: create `stock_advisor/bench/stats.py`, `tests/test_bench_stats.py`
  - Done when: `pytest -q tests/test_bench_stats.py` passes, with one test per statistic that
    reproduces a worked number from its source (research file sections 3a to 3e): mean rank IC
    t-stat with Newey-West errors (lag at least horizon − 1; compare with statsmodels HAC on a
    fixed series); Benjamini-Yekutieli at 5% on a worked p-value list; probabilistic and
    deflated Sharpe ratio (Bailey and Lopez de Prado 2014: the paper's worked example);
    expected maximum Sharpe of N tries (research line 40 formula); probability of backtest
    overfitting by combinatorially symmetric cross-validation (Bailey, Borwein, Lopez de
    Prado, Zhu 2017) on a case with a known answer (all variants pure noise: about 0.5; one
    variant planted with a strong edge: near 0). Each test names the paper, page or table.
  - Notes: where a paper's worked number could not be read (research line 396: the 2012 paper
    did not open), the test uses a second source's number and says which; record it in
    `docs/known-issues.md`. Pure functions on numpy arrays; no file or store access.

- [x] **Task 1.3: event-study statistics** (opus) `[parallel-ok]` <!-- task id=1.3 model=opus parallel=1 -->
  - Files: create `stock_advisor/bench/event_study.py`, `tests/test_bench_event_study.py`
  - Done when: `pytest -q tests/test_bench_event_study.py` passes, with tests that: abnormal
    returns against a market model on an estimation window ending before the event; the
    Boehmer-Musumeci-Poulsen standardised test; the Kolari-Pynnönen correction
    `sqrt((1 − r) / (1 + (N − 1)·r))` with r the mean cross-correlation, checked on a case with
    known r; events on the same day as each other are counted once per cluster; a synthetic set
    with no effect gives |t| < 3 in at least 95 of 100 seeds and a planted 1% jump gives t > 3.
  - Notes: horizons 1 hour, 1 day, 5 days; an event outside trading hours starts at the next
    open (`news/reactions.py` rule).

- [x] **Task 1.4: gate runner and `bench_cli`** (fable: purged splits, once-only hold-out and the gate-3 portfolio are open method choices) needs: Task 1.1, Task 1.2 <!-- task id=1.4 needs=1.1,1.2 model=fable -->
  - Files: create `stock_advisor/bench/gates.py`, `stock_advisor/bench_cli.py`,
    `tests/test_bench_gates.py`; modify `stock_advisor/fees.py` (moomoo borrow rate, with its
    source page and date beside it)
  - Done when: `pytest -q tests/test_bench_gates.py` passes, and
    `python -m stock_advisor.bench_cli run --signal <name> --dry-run` on a synthetic table
    writes `docs/study-results/<date>-<signal>.md` with one row per gate (value, pass mark,
    pass or fail) and stops at the first fail. Tests cover: gate 1 refuses a signal with no
    `planned` ledger row; gate 2 uses non-overlapping periods; gate 3 buys the top group
    against the whole universe at the first tradable price minus the default cost (header),
    with purged, non-overlapping train and test periods, and deflates the Sharpe by the
    ledger's count of tries; the long-short version (pairs) adds moomoo's borrow interest and
    reports apart; gate 4 checks both halves, each market and double cost, plus the
    overfitting probability across the signal's variants; gate 5 reads data from
    `HOLDOUT_START` on only once per variant (a second open is refused and logged).
  - Notes: no data before `HOLDOUT_START` minus the horizon may leak into gate 5. A daily
    signal is a function `table -> score per (symbol, date)` registered by name in
    `bench/signals.py` (created here, empty but for the synthetic ones).

- [x] **Task 1.5: prove the bench end to end** (opus) needs: Task 1.3, Task 1.4 <!-- task id=1.5 needs=1.3,1.4 model=opus -->
  - Files: create `tests/test_bench_proof.py`, `docs/study-results/bench-proof.md`
  - Done when: `pytest -q tests/test_bench_proof.py` passes: on a synthetic 200-stock, 15-year
    panel, a random signal fails at gate 2 in at least 95 of 100 seeds; a planted signal
    (forward return plus noise, IC about 0.05) passes all five gates; a planted signal whose
    edge is smaller than double the cost fails at gate 4; a planted news effect passes the
    event study and a null one fails. `bench-proof.md` lists each case and its gate table
    (synthetic data only).

## Phase 2 – The signal table (sonnet)

- [x] **Task 2.1: daily table** `[parallel-ok]` <!-- task id=2.1 parallel=1 -->
  - Files: create `stock_advisor/bench/table.py`, `tests/test_bench_table.py`
  - Done when: the tests pass on synthetic bars and tables, and
    `python -m stock_advisor.bench.table --interval 1d` builds `data/bench/table_1d.parquet`
    from the real store with one row per watchlist symbol per session, printing rows, symbols,
    first and last date and the build time. Columns: market, source, adjusted OHLCV, returns
    over the past 1, 5, 21, 252 days, forward returns at 1 and 5 days from the first tradable
    open, the current rule's z-score and percentile (`price_analysis`), distance from the
    200-day average, insider net purchases over 90 days (`insider_trades`, dated by filing
    date), SFC short position as a share of issued shares (`short_selling`, dated by the SFC
    publication day), CFTC net positioning of the matching index market (`cot_positions`,
    dated by the Friday release, not the Tuesday it describes).
  - Notes: its own `__main__` entry, so it shares no file with Task 1.4. Read-only access to
    `news.db`. The 92 Yahoo symbols that failed the last refresh
    (`store/refresh_log.txt`) are listed in the build output, not dropped silently.

- [x] **Task 2.2: hourly table** needs: Task 2.1 <!-- task id=2.2 needs=2.1 -->
  - Files: modify `stock_advisor/bench/table.py`, `tests/test_bench_table.py`
  - Done when: `python -m stock_advisor.bench.table --interval 60m` builds `data/bench/table_60m.parquet` with one
    row per symbol per hourly bar (`calendars.hourly_bar_starts`), returns over the past 1 and 7
    bars, forward returns over 1 bar and to the next close, and a `fresh_until` column per
    symbol (its newest bar). Output prints the Hong Kong and US newest-bar dates.
  - Notes: Hong Kong hourly reads Futu first (decision 2026-11-16); stale rows are kept and
    flagged, not dropped.

## Phase 3 – Live record and candidates (opus; Task 3.2 sonnet)

- [x] **Task 3.1: `fetched_at` on stories, and alert latency** (sonnet) <!-- task id=3.1 -->
  - Files: modify `stock_advisor/news/store.py` (`_migrate`: `items.fetched_at`, UTC, set on
    insert), `stock_advisor/news/notify.py` (log `alert latency: published→sent` per alert),
    tests in `tests/test_news_store.py`, `tests/test_notify.py`
  - Done when: the tests pass; a migration test on a copy of an old-schema database adds the
    column and leaves old rows with NULL.
  - Notes: proposal section 4, change 1. Live once the watcher restarts (Task 3.5).

- [x] **Task 3.2: the live record** (sonnet) `[parallel-ok]` (built 2026-12-05; the `live record: N rows` line in recorder_log.txt after the 22:00 run is still to be seen) <!-- task id=3.2 parallel=1 -->
  - Files: create `stock_advisor/live_record.py`, `tests/test_live_record.py`; modify
    `scripts/record_minutes.py` (one step after `refresh_store()`)
  - Done when: the tests pass, and
    `python -m stock_advisor.live_record --dry-run` on the real store prints one row per
    watchlist symbol: date, symbol, market, label shown (BUY, HOLD, SELL from
    `price_analysis.classify_signal`), news model forecast and action (NaN while
    `fitted.pkl` is missing), computed_at (UTC), first_tradable_at, horizon end for 1 day and 5
    days. Without `--dry-run` it appends to `data/live_record.db` (table `live_record`) and a
    second run the same day adds nothing. After the next 22:00 run, `recorder_log.txt` shows a
    `live record: N rows` line (checked by the next worker run that reads it; the task line
    records the date seen).
  - Notes: its own database, not `news.db`, so it never waits on the watcher's writes. Columns
    `raised_at` and `confirmed_at` are joined from the candidate table when one exists for
    the symbol and day (Task 3.4), left empty before. The 22:00 task starts the script fresh
    each night, so no restart is needed.

- [x] **Task 3.3: the candidate table and raising candidates** (opus) needs: Task 3.1 (built 2026-12-06: one row per evidence and symbol; the watcher cycle raises them and logs `candidates: N raised`; live after Task 3.5) <!-- task id=3.3 needs=3.1 model=opus -->
  - Files: modify `stock_advisor/news/store.py` (table `candidates`, columns of proposal 6.3),
    create `stock_advisor/news/candidates.py`, `tests/test_candidates.py`
  - Done when: the tests pass, covering: an EDGAR 8-K on a watchlist symbol raises one
    candidate with the filing's item numbers as the claim; an official RSS item (HKMA, SFC,
    news.gov.hk, RTHK, Federal Reserve) naming a watchlist stock raises one; a research-inbox
    share naming a stock raises one marked "never alerts"; a price or volume move alone raises
    none; the same filing seen twice raises one; `first_tradable_at` follows the
    `reactions.py` next-open rule; `verify_by` is 60 minutes (1 hour), the next close (1 day
    and 5 days).
  - Notes: called from the watcher cycle after new items are stored. Symbol naming uses the
    linker of milestone 2 (`news/link.py`).

- [x] **Task 3.4: checking candidates against news, move weight and the "late" mark** (opus) needs: Task 3.3 (built 2026-12-06: `check_candidates` runs in the watcher cycle after raising; live after Task 3.5) <!-- task id=3.4 needs=3.3 model=opus -->
  - Files: modify `stock_advisor/news/candidates.py`, `tests/test_candidates.py`
  - Done when: the tests pass, covering each case of proposal 6.3: confirmed by a linked story
    on the same symbol inside the window labelled relevant, same event type and new; confirmed
    at once by a matching EDGAR filing; rejected when the window closes with only "not
    relevant" or "repeat"; expired with no story; a confirmation after the window is logged
    late and never acts; weight added on a move in the claim's direction above twice the
    median range for the horizon, or volume well above usual; no weight on a move against it;
    "late" when the same kind of move came in the hour before `raised_at`; until a story has a
    Haiku label, confirmation is by symbol match only and marked `match_only`.
  - Notes: reads bars through `price_store.read_bars`; no network call.

- [x] **Task 3.5: make the watcher changes live** (sonnet) needs: Task 1.4, Task 3.1, Task 3.3, Task 3.4 (done 2026-12-06: main checkout was clean at origin/main e16ecf0; restart ready, first `cycle:` line 01:37:59; `select count(*) from candidates` = 0 at 01:40, the first `candidates:` line is still to appear within a day) <!-- task id=3.5 needs=1.4,3.1,3.3,3.4 -->
  - Orchestrator, 2026-12-06: the watcher runs from the main checkout (`repo\stock_advisor`), where the slot 1 worker of Task 1.4 has uncommitted work, so that checkout was 4 commits behind and the first restart ran old code. This task now needs Task 1.4: when its worker has pushed, the checkout is current. Before restarting, check `git -C` that checkout is at `origin/main` with no uncommitted change; if it is not, do not touch it: end blocked and say so.
  - Files: none new; `docs/known-issues.md` if a trap turns up
  - Done when: the watcher runs the new code: `svc.ps1 restart -Project stock -Service watcher`
    returns ready, and `watcher_log.txt` shows a `cycle:` line after the restart and, within a
    day, a `candidates:` line; `select count(*) from candidates` is read and written into
    this task's line. If the restart is refused, the task adds this restart to the open
    restart question (requests Task R9) in `docs/inbox.md` and is marked waiting on it.

- [x] **Task 3.6: triggered web search as paid live information** (opus) needs: Task 3.4 (built 2026-12-06: `news/search.py` runs after each slow poll; first real search US$0.024; live after Task 3.5) <!-- task id=3.6 needs=3.4 model=opus -->
  - Why: Brian, 2026-12-06, on "May the tool search the web through Claude's web search tool, as paid live information under a monthly ceiling?": "It's fine to spend money on web search with the monthly API quota from Ultra plan" (option (b)). Added by the orchestrator after the plan's approval; it replaces this plan's "no search caller is built here" line.
  - What: the search caller of `docs/proposals/2026-12-05-main-module-and-experiments.md` section 6: a Claude Haiku 5.5 call with the web search tool, run only when live information arrives (a filing, an official feed item, Brian's share, a severity-3 story), never on a price move and never as a sweep; HKEX domains blocked; each result stored as a candidate with the tool's own clock as its time and its cited links; every call's tokens, searches and cost logged; a monthly ceiling of US$10 enforced in code (the caller refuses once the month's logged cost reaches it) and set in config.
  - Done when: tests cover the triggers, the block list, the ceiling refusal and the cost log (no paid call in tests); one real triggered search is run and its cost is on the board; `python -m` status command prints the month's search cost against the ceiling; tests pass; pushed. Going live in the watcher follows Task 3.5's way.
  - Files: `stock_advisor/news/` (search caller), tests, `docs/board/<date>-3.6.md`.

## Phase 4 – Round 1 (opus; report tasks sonnet)

- [x] **Task 4.1: round 1 signals and their ledger rows** (opus) needs: Task 1.4, Task 2.1 <!-- task id=4.1 needs=1.4,2.1 model=opus -->
  - Result (slot 5, 2026-12-06): 8 signals, 18 variants in `bench/signals.py`; ledger rows L0001 to L0036
    (`planned`, 1d and 5d). No 1-hour rows: no `table_60m.parquet` exists. For Task 4.2a: call
    `signals.add_filing_column(table, signals.filing_events(conn))` before scoring `filing_8k`;
    `cftc_positioning` has `time_series=True` (two index rows a date; the rank IC needs five).
  - Files: modify `stock_advisor/bench/signals.py`, `docs/ledger/signals.csv` (through
    `ledger.py`), `tests/test_bench_signals.py`
  - Done when: the tests pass on synthetic tables, and the ledger holds one `planned` row per
    signal, variant and horizon, each with its reason from the research file: the current
    z-score and percentile rule; past-year winners (12-month return skipping the last month);
    return to the average (1-month reversal); the 200-day rule; insider net buying; SFC short
    position (as a list to avoid); CFTC positioning (index level, time-series test on ^GSPC
    and ^NDX); 8-K filing items (the filing kind of proposal 6.3, with and without move
    weight). Horizons 1 day and 5 days; 1 hour only where the hourly table is fresh.
  - Notes: variants are few and fixed now (at most 4 a signal), since gate 4 counts them.

- [x] **Task 4.2a: build and queue round 1, price and slow signals** (opus) needs: Task 1.5, Task 4.1 <!-- task id=4.2a needs=1.5,4.1 model=opus -->
  - Result (slot 1, 2026-12-06): the 10-symbol dry run (hold-out rows dropped) ran all 36 rows in about 10 minutes: 32 failed at gate 2, 4 `cftc_positioning` rows skipped (time-series signal). Queued as job 895 (cpu lane, 1 thread). Gate 2 also applies the round's false-find cap (Benjamini-Yekutieli 5%) across the round's t-stats before any later gate runs.
  - Files: create `scripts/bench_round_job.ps1` (job prelude, one thread, writes
    `result.md` to `HKQ_RUN_DIR`), `scripts/bench_round.py`
  - Done when: a dry run on a 10-symbol cut of the table finishes and writes a sample
    `result.md`; `jobq.ps1 add -Lane cpu -Script scripts\bench_round_job.ps1` queued it; the job
    id and check command (`jobq.ps1 status <id>`) are written into Task 4.2b's line; ended.
  - Notes: the job writes one `docs/study-results/2026-12-<dd>-<signal>.md` per signal to
    `HKQ_RUN_DIR`; Task 4.2b copies them into the repo. Hold-out opens only for a signal that
    passed gates 2 to 4.

- [x] **Task 4.2b: report round 1, price and slow signals** (sonnet) needs: Task 4.2a (done 2026-12-06, slot 1: job 895 results copied to `docs/study-results/`, ledger L0001 to L0036 filled: 28 failed, 4 skipped, 0 passed; `past_year_winners` and `reversal` cleared gate 2 but failed gate 3) <!-- task id=4.2b needs=4.2a -->
  - Files: copy the job's study results into `docs/study-results/`; `docs/ledger/signals.csv`
    results filled in; `docs/board/<date>-4.2b.md`
  - Done when: each round 1 ledger row is `passed`, `failed` (with the gate it failed) or
    `skipped` (with the reason), matching `result.md`; ticked.

- [x] **Task 4.3a: build and queue the market-level news event study** (opus) needs: Task 1.5, Task 1.1 (done 2026-12-06, slot 3: `bench/news_events.py`, ledger rows L0037 to L0156; queued as job 899 from a queue snapshot) <!-- task id=4.3a needs=1.5,1.1 model=opus -->
  - Files: create `stock_advisor/bench/news_events.py`, `scripts/bench_news_job.ps1`,
    `tests/test_bench_news_events.py`; ledger rows through `ledger.py`
  - Done when: tests pass on a synthetic event set; ledger rows are `planned` for each event
    kind (FinBERT category, tone sign, source count of 1, 2 to 4, 5 or more) on ^HSI and
    ^GSPC at 1 hour, 1 day and 5 days; a dry run on one month of events finishes; the job is
    queued and its id and check command are in Task 4.3b's line.
  - Notes: reads `events` and `scores` read-only; index targets need no story-to-stock link.
    Benjamini-Yekutieli across all event kinds of the round. 1-hour tests use Yahoo's 60m
    index bars (two years).

- [x] **Task 4.3b: report the news event study** (sonnet) needs: Task 4.3a (done 2026-12-06, slot 1: report `docs/study-results/2026-12-06-market-news-events.md`; L0037 to L0156 filled: 19 passed gate 2 but not news-specific, 61 failed, 40 1h skipped) <!-- task id=4.3b needs=4.3a -->
  - Files: `docs/study-results/<date>-market-news-events.md`, ledger results,
    `docs/board/<date>-4.3b.md`
  - Done when: the report has one row per event kind and horizon (t-stat, corrected t, pass
    or fail) and says how its method differs from `results.json` of 2026-10-28 (0 of 271
    proven); ledger rows filled; ticked.

- [x] **Task 4.4: round 1 summary for the stock lead** (opus) needs: Task 4.2b, Task 4.3b (done 2026-12-06, slot 2: `docs/study-results/2026-12-06-round-1.md`; 0 of 156 passed; share 28 added by requests Task R25) <!-- task id=4.4 needs=4.2b,4.3b model=opus -->
  - Files: create `docs/study-results/<date>-round-1.md` (one table: signal, gate reached,
    key number; one phone-readable picture). No card and no inbox question: the summary goes
    to the standing Fable session (`docs/fable-session.md`, section 7), which plans round 2 and
    puts the round into its weekly report (requests Task R23, Brian 2026-12-06: a weekly
    report, not a report each round).
  - Done when: the summary states the survivorship caveat, counts passed and failed, names
    any signal ready for the three-month live record, and ends with a section "For round 2":
    what is learnt, the candidates it suggests with one line why each, and every
    `docs/suggestions.json` entry still `new`; the worker's final text carries one line
    `ORCHESTRATOR: round 1 summary at docs/study-results/<date>-round-1.md for the stock lead`;
    ticked.
  - Input: Brian's suggestions list `docs/suggestions.json` (requests Task R22). Run
    `python -m stock_advisor.ideas_cli suggest` first (adds new shares, about US$0.001 each),
    commit the file, and list every entry still `new` among the round 2 options.

## Phase 5 – Review (opus)

- [x] **Task 5.1: pre-release review of this plan's commits** (opus) needs: Task 3.5, Task 4.4 (done 2026-12-06, slot 1: five plain bugs fixed (event-study gap bias, date-only news start, hold-out reopened on resume, `bench_cli` crash on index rows, atomic ledger write); judgment calls in `docs/open-items.md`; the news study rerun is Task 5.2) <!-- task id=5.1 needs=3.5,4.4 model=opus -->
  - Files: fixes within this plan's scope; judgment calls into `docs/open-items.md`
  - Done when: the pre-release-reviewer report on this plan's commit range is handled: plain
    bugs fixed and their tests pass; full suite and `ruff check .` pass in the queue test job.

- [x] **Task 5.2: rerun the market news event study after the gap fix** (opus) needs: Task 5.1 (done 2026-12-06, slot 1: job 917 reported in `docs/study-results/2026-12-06-market-news-events-rerun.md`; 0 of 80 daily rows pass, the 19 first-run passes are gone; L0037 to L0156 corrected, no new try; round 1 summary now 112 failed, 44 skipped) <!-- task id=5.2 needs=5.1 model=opus -->
  - Why: the Task 5.1 review found that every event-study CAR carried minus the mean overnight
    gap (about -0.0005 a day on ^HSI); the 19 rows of L0037 to L0156 that passed gate 2 show that
    bias, not news. Task 5.1 fixed `bench/event_study.py` and date-only starts in
    `bench/news_events.py` (`docs/known-issues.md`, "Pre-release review of the signals bench").
  - What: queue the study again as Task 4.3a did (cpu lane, read-only store), and when the job
    has ended report it as Task 4.3b did. The ledger keeps its history: L0037 to L0156 get a dated
    correction note and their new result; a rerun that fixes a bug counts no new try (as in
    requests Task R26). Update the round 1 summary's news lines and the known-issues entry.
  - Done when: the job's results are in `docs/study-results/`; each of the 120 rows carries its
    corrected result; full tests pass; pushed. If the job is still queued, write its id and check
    command here, mark the task `(waiting: job)` and end.
  - Status (slot 2, 2026-12-06): queued as job 915 (cpu lane, 1 thread, snapshot of commit
    8a03963, which holds the Task 5.1 fixes). Check: `jobq.ps1 status 915`, `jobq.ps1 log 915`;
    `result.md` and `results.csv` land in the job's run folder. Left once it has ended: report as
    Task 4.3b did, ledger correction notes on L0037 to L0156 (no new try), round 1 summary news
    lines, known-issues entry, full tests, tick.
  - Status (slot 1, 2026-12-06 07:22): job 915 ended in 5 minutes having tested nothing: `run`
    tests only `planned` ledger rows, and all 120 were filled, so every row was `skipped`. Added
    `news_events run --rerun` and `bench_news_job.ps1 -Rerun` (commit d1ce06d, test
    `test_rerun_retests_rows_that_hold_a_result`); requeued as job 917 (cpu lane, 1 thread,
    snapshot d1ce06d), running since 07:12. Check: `jobq.ps1 status 917`, `jobq.ps1 log 917`;
    `result.md` and `results.csv` land in `%LOCALAPPDATA%\hkq\runs\917\`. Left once it has
    ended: run the env's python on
    `C:\Users\brian\AppData\Local\Temp\stock_slot1\fill_ledger_52.py 917 <runs\917\results.csv>`
    (a scratch script, untested on real output; read it first) or its equivalent (each row: new result, then the dated correction note "bug-fix rerun, no try
    counted", then the first run's status and result), report as Task 4.3b did (a new
    `docs/study-results/<date>-market-news-events-rerun.md` beside the first), round 1 summary
    news lines, the known-issues gap entry (the `--rerun` lesson is already in), full tests, tick.
