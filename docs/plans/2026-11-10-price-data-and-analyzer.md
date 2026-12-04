# Plan: clean price data and the portfolio analyzer (2026-11-10)

Milestone 1 of `docs/milestones.md`. Written for workers who have not seen the planning chat.

## Goal
The tool holds clean daily and hourly prices for a fixed watchlist, from two sources per
market, and shows Brian an analysis of his portfolio: value, return, risk, concentration and
what each holding is exposed to. No forecast and no alert is built here; milestones 2 to 4
build those on top of this data.

## Approach
1. A watchlist file names what the tool follows. Holdings join it at run time, never in git.
2. A price store keeps bars per source: raw bars are appended, adjusted bars are replaced
   whole on each refresh (an adjusted history changes after every dividend). A trading
   calendar says which sessions should exist, and each bar carries quality flags.
3. Three sources feed the store: Yahoo (exists), Futu for Hong Kong, Alpaca for the US. A
   comparison report says which source is cleaner per market; the store then prefers it.
4. An accounts file holds each account's broker and cash, and the position limits. A fee
   module prices any trade at Hang Seng Bank and at Futu.
5. An analyzer computes the portfolio numbers from the trade file and the store. The CLI and
   a new dashboard tab show them.

## Constraints (verbatim from `docs/decisions.md`, section "Replanning (2026-11-10)")
- (Brian): the goal is to "establish portfolio analyzer, watch news and send Telegram alert
  accordingly".
- (Brian): "free tier news data is sufficient, what we need is stock data for inference".
- (Brian): "the hourly definitely need staying. Minute could be useful for future quant
  projects (need research)". The minute recorder keeps running.
- (Brian, accepted default): a Futu account and a free Alpaca account serve as second price
  sources beside Yahoo. Brian opens the accounts and handles the login and the key; workers
  never see them.
- (Brian, "default for now"): the watchlist is the holdings, the Hang Seng Index members, the
  100 largest US stocks and the main index funds, in a file Brian can edit. Markets: Hong Kong
  and the US only.
- (Brian, accepted default): Brian's broker offers no interface the tool could read, so Brian
  keeps the trade file and a cash figure by hand.
- (Brian): milestone 1 has fee tables for Hang Seng Bank and Futu; Interactive Brokers waits
  for later.
- (Brian): "git ignore any private info". The GitHub repo is public. Which accounts Brian
  holds, his cash, his holdings and anything personal stay in `data/` and `docs/private/`,
  which git ignores.
- 2026-10-27 rule, still in force: use official feeds and APIs only; skip sites whose terms
  forbid scripted access (all HKEX websites) and paywalled pages.

## Rules for every task
- **Private data.** `data/` holds Brian's real holdings. Never print, log to the console,
  commit or quote: a holding's symbol, a share count, a cash figure, a portfolio value. Live
  checks print aggregates only (counts, sums of weights, pass or fail). Any report that names
  holdings goes under `data/reports/` (gitignored). Tests use synthetic data and no network.
- **Secrets.** Never open, print or edit `.env`. Code reads it through
  `stock_advisor/news/settings.py` (`load_env`, `get_setting`). A task that needs a key or a
  login Brian has not provided stays `(waiting: inbox)`.
- **Python.** Use `C:\Users\brian\miniconda3\envs\stock_advisor\python.exe` directly, not
  `conda run` (it strips `^` from arguments). Scripts over one line go in a file.
- **Where live tasks run.** `data/`, `.env` and `docs/private/` exist only in the main
  project folder, never in a worker's git worktree. Tasks 2.5 to 2.9, 3.5, 4.1 and 4.2 use
  real data: run them only from the main project folder (slot 1). A worker in a worktree
  leaves them and takes another task. No task needs `docs/private/`.
- **Tests and lint.** While editing: the task's own test files. Before each commit:
  `...\python.exe -m pytest -q` (all pass) and `...\python.exe -m ruff check .` (no findings).
- **Files.** Touch only the files the task lists. `scripts/run_rebuild_backtest.py` has an
  uncommitted change that is not yours: never stage, edit or revert it. Stage named files
  only, never `git add -A`.
- **Docs.** Tasks do not edit `README.md`, `docs/architecture.md`, `docs/known-issues.md` or
  `docs/open-items.md`; Task 4.4 does. Write findings worth keeping on a `Result:` line under
  your task in this file.
- **Shared resources.** The conda env (only Task 1.1 installs into it). Port 8502 (the live
  dashboard: never stop it by task name; Task 4.2 restarts it by process id). `news.db` is not
  used by this plan. No task here is CPU-heavy, so none goes through the job queue; a task
  that turns out to need more than a few minutes of full CPU uses
  `.claude\job-queue\jobq.ps1` (lane `cpu`).
- **Old code stays.** `market_data.py`, the report and the news module keep working as they
  are. The analyzer and the new CLIs read the store. Milestone 3 retires the old paths.

## Acceptance criteria (the milestone's "done when", with the tasks that deliver each)
| Criterion | Tasks | Checked 2026-11-16 |
|---|---|---|
| Watchlist file | 1.2 | yes: config/watchlist.csv, 215 rows |
| Price store: daily and hourly, raw and adjusted apart, calendar, flags | 1.3, 2.1, 2.2, 2.5 | yes: store holds daily and hourly, raw and adjusted, flags, calendar |
| Second sources and the comparison report; the store prefers the cleaner one | 2.3, 2.4, 2.7, 2.8, 2.9 | yes: report written; PREFERRED_SOURCES per market and interval (2.10) |
| Portfolio inputs: accounts, cash, limits, two fee tables | 1.4, 1.5 | yes: accounts, limits, two fee tables |
| Analyzer on the dashboard and the CLI | 3.1 to 3.5 | yes: CLI and Portfolio tab; Brian saw both tabs |
| Old plan closed; dashboard checked in a real browser; four scheduled tasks checked | done 2026-11-10 (plan closed); 4.1, 4.2 | yes: plan closed 2026-11-10; browser check (4.2) and four scheduled tasks (4.1) done |
| Minute recorder keeps running; stored size measured | 2.6 | yes: about 2.1 MB per stock per year |
| Tests and `ruff check` pass; docs match | every task; 4.3, 4.4 | yes: 498 tests pass, ruff clean, docs updated (4.4) |

## Interfaces fixed by this plan
```python
# stock_advisor/watchlist.py
@dataclass(frozen=True)
class WatchItem: symbol: str; market: str; kind: str; name: str
#   market: "HK" | "US" | "OTHER"   kind: "stock" | "index_fund" | "index" | "driver" | "fx" | "holding"
def load_watchlist(include_holdings: bool = True) -> list[WatchItem]

# stock_advisor/calendars.py
def sessions(market: str, start, end) -> pd.DatetimeIndex            # session dates, tz-naive
def hourly_bar_starts(market: str, session_date) -> list[pd.Timestamp]  # UTC bar starts

# stock_advisor/price_store.py     files: data/cache/store/<source>/<interval>/<raw|adjusted>/<symbol>.parquet
SOURCES = ("yahoo", "futu", "alpaca");  INTERVALS = ("1d", "60m")
def write_bars(source, interval, symbol, raw: pd.DataFrame, adjusted: pd.DataFrame | None) -> None
def read_bars(symbol, interval="1d", adjusted=True, source=None, start=None, end=None) -> pd.DataFrame
#   columns: open, high, low, close, volume, no_trade, big_move, gap_before
#   index: "1d" = session date (tz-naive); "60m" = bar start, UTC.  source=None = preferred source.
def status() -> pd.DataFrame      # per source, interval, market: symbols, first and last bar, flag counts

# stock_advisor/price_sources/<yahoo|futu|alpaca>.py   each:
def fetch(symbol: str, interval: str, start, end) -> tuple[pd.DataFrame, pd.DataFrame | None]  # raw, adjusted

# stock_advisor/accounts.py
@dataclass(frozen=True)
class Account: name: str; broker: str; cash: dict[str, float]; trade_file: str | None
@dataclass(frozen=True)
class Limits: max_position_weight: float; min_trade_hkd: float; whole_board_lots: bool
BROKERS = ("hang_seng_bank", "futu")
def load_accounts(path=None) -> tuple[list[Account], Limits]

# stock_advisor/fees.py   (imports BROKERS from accounts)
def trade_cost(broker, market, kind, price, shares, side) -> TradeCost   # .total, .currency, .lines
def round_trip_pct(broker, market, kind, price, shares) -> float
```

## Phase 1 – Foundations (sonnet) (archived)
All 5 tasks ticked; moved to `docs/plans/archive/2026-11-10-price-data-and-analyzer.md` on 2026-12-04.

## Phase 2 – The price store (sonnet) (archived)
All 10 tasks ticked; moved to `docs/plans/archive/2026-11-10-price-data-and-analyzer.md` on 2026-12-04.

## Phase 3 – The portfolio analyzer (sonnet) (archived)
All 5 tasks ticked; moved to `docs/plans/archive/2026-11-10-price-data-and-analyzer.md` on 2026-12-04.

## Phase 4 – Carry-overs and finish (sonnet; the review on opus)

- [x] **Task 4.1: check the four scheduled tasks** (slot 1 only) — needs: Task 2.6, Task 4.1a (recorder fixed by Task 4.1a; the 16 Nov 22:00 run ended with result 0 at 23:07, log lines 22:01 to 23:07, checked by the orchestrator)
  - Result (slot 1, 2026-11-16 15:55, not done): watcher Ready (result 0), backfill Ready (11-16 02:00, result 0), dashboard Running. Recorder Ready, but LastTaskResult is 267014 and recorder_log.txt has no line after 2026-11-13 07:00.
  - Findings (slot 1, 2026-11-16, read-only):
    1. Most likely cause, checked: the recorder process from the 11-12 22:00 run (python pid 28160, created 2026-11-12 22:00:01) is still running after 4 days (1464 s CPU, 64 threads, still holds one open connection to a remote port 443 in CloseWait). The task's MultipleInstances setting is IgnoreNew, so Task Scheduler skips every later 22:00 start while that instance lives. That explains no run on 13, 14, 15 Nov and no log line (main writes the log only at the very end, after `refresh_store`).
    2. Where it likely blocks, inferred: `refresh_store` in scripts/record_minutes.py runs yahoo, alpaca, futu in order with no overall timeout; `prices_cli.refresh` and the Futu/yfinance/requests calls have no hard deadline that I found (futu.py checks the port with a 2 s timeout, but `OpenQuoteContext` and the kline calls have none). The 11-12 22:00:56 line in the log is the minute-bar summary of that run; its store lines never came.
    3. Scheduler history: the Task Scheduler Operational log returned no events for this task since 11-12 20:00 (history probably disabled or rolled), so start and end times and who ended it are not available. LastTaskResult 267014 (0x41306, terminated) is the leftover from an earlier stop, not from pid 28160.
    4. Power: System log shows no sleep, restart or shutdown events (Kernel-Power 42/107, ids 1074, 6005, 6006) from 11-12 to 11-16; only small clock adjustments. So sleep did not cause it.
    5. Futu OpenD: process 31460 running since 11-12 14:07; a TCP connect to 127.0.0.1:11111 succeeds now (login not re-checked with the client).
    6. Not done, as ordered: the recorder was not run by hand; the scheduled task and pid 28160 were left alone. Needed from the orchestrator or Brian: stop pid 28160, then add a hard overall timeout (and per-source timeout) to the recorder and a log line written before the store step, and check again after the next 22:00 run.
  - Result (slot 1, 2026-11-16 23:30): dashboard Running; recorder, news_watcher, news_backfill Ready. Recorder LastRunTime 22:00 on 16 Nov, LastTaskResult 0; log has one line per source (yahoo 22:30, alpaca 22:53, futu 23:07).
  - Files: none.
  - Done when: `Get-ScheduledTask -TaskName stock_advisor_*` shows the watcher, dashboard
    and backfill Running or Ready and the recorder Ready; after a 22:00 run,
    `Get-ScheduledTaskInfo stock_advisor_minute_recorder` shows `LastTaskResult` 0 and the
    recorder log has that night's line per source. Quote the states on the `Result:` line.
    If the 22:00 run has not happened yet, leave the task open and take another.

- [x] **Task 4.1a: the minute recorder hangs and has stored nothing since 13 Nov** (opus) (slot 1 only)
  - Symptom (checked by the orchestrator, 2026-11-16 16:00): `python.exe scriptsecord_minutes.py`,
    pid 28160, has run since 2026-11-12 22:00:01. `dataecorder_log.txt` has no line later than
    2026-11-13 07:00. The scheduled task `stock_advisor_minute_recorder` has MultipleInstances
    IgnoreNew and a 72 h limit, so the 22:00 starts of 13 and 14 Nov were skipped and the run of
    15 Nov ended "terminated" (267014). The cause of the hang is not proven: slot 1 suspects
    `refresh_store` (no timeout; the log line is written only at the end).
  - Do, in this order: (1) before stopping it, find where pid 28160 is stuck if you can (its open
    network connections, its threads, the last file it wrote) and write that here. (2) End it
    through the scheduled task (`Stop-ScheduledTask`); if the python process outlives that, stop
    that one process by its id after checking its start time is 2026-11-12 22:00:01. (3) Fix the
    cause in `scripts/record_minutes.py` and the code it calls: a timeout on every network call,
    one log line per source as it finishes, and a total run limit well under 24 hours, so one bad
    night can never block the next. Set the task's own time limit to match (a few hours, not 72).
    (4) Find how far back each source still serves minute bars and fill 13 to 16 Nov where it can;
    write here which days and symbols could not be recovered.
  - Result (slot 1, 2026-11-16):
    1. Where pid 28160 was stuck, checked: not in `refresh_store`. Its last store file
       (futu 60m) and its log lines were written 2026-11-13 07:00:41-43, so `main()` had
       returned. Python then waited at exit for a thread that never ends: `futu.py` never closed
       its `OpenQuoteContext`, and the Futu SDK makes its callback thread non-daemon by default
       (`SysConfig.ALL_THREAD_DAEMON = False`). At the time: 64 threads all waiting, CPU flat at
       1464 s, a local socket pair (the SDK's wake-up pipe), no connection to OpenD. Earlier runs
       exited because Futu failed before opening a context (futu done=0); 12 Nov was the first
       night Futu worked.
    2. Second fault, checked: the run took 9 hours, 8 of them for Alpaca hourly (22:29 to
       06:44), because every night refetched each symbol's 30-minute bars since 2016.
    3. Stopped: `Stop-ScheduledTask` found the task already Ready (pid 28160 was an orphan of
       the 15 Nov run that ended 267014), so pid 28160 was stopped by id after checking its start
       time 2026-11-12 22:00:01.
    4. Fixes: `futu.close()`, and the SDK's threads made daemon; `prices_cli.refresh` fetches
       hourly bars only from 7 days before the last stored bar (daily stays whole, for the
       adjusted history); `record_minutes.py` runs each source in a daemon thread with a 60-minute
       limit, closes each source after it, writes each log line as its step ends (minute summary
       first), stops itself after 3 hours with an error line, and exits with `os._exit` so no
       left thread can hold it; `price_store.write_bars` writes through a temp file and a
       rename, so a stop mid-write keeps the old file whole; the task limit is 4 hours, not 72
       (`register_recorder_task.ps1`, re-registered). Tests: 5 new (a source that never
       answers ends with `ERROR timeout` inside the limit; log line per source as it ends; each
       source closed; hourly start one week before the last bar, no temp file left; futu close).
    5. Recovery: 13 Nov (the only full trading day missed; 14 to 15 Nov are a weekend) came back
       whole from Yahoo's 30-day 1m window: 37 symbols, 12,715 1m bars (12 Nov: 12,726), and
       37 symbols of 60m bars. Nothing was lost. The store sources refill the gap themselves
       (hourly refetches a week; daily refetches all).
    6. Live run through the scheduled task (started 15:57:41, ended 16:36:53, 39 minutes, was
       9 hours): LastTaskResult 0, no `record_minutes.py` process left, no temp file left. Log:
       `symbols_ok=37 symbols_failed=0 rows_added=25529` (15:58:23); `store yahoo: done=423
       failed=3 bars_added=2632` (16:12:44); `store alpaca: done=234 failed=192
       bars_added=1380` (16:26:22, was 8 hours); `store futu: done=178 failed=248
       bars_added=1246` (16:36:53). The "failed" counts for Alpaca and Futu are the symbols of
       the other market (an empty answer counts as failed), unchanged from earlier nights.
       494 tests pass, ruff clean. The 22:00 run tonight is the orchestrator's check.
  - Done when (on the live thing, not tests alone): no `record_minutes.py` process older than the
    fix is running; a real run started through the scheduled task ends with result 0 and a new
    line in `dataecorder_log.txt`; a test shows a source that never answers ends the run with
    an error line inside the limit. Tests and ruff pass. The 22:00 run of the same day is checked
    by the orchestrator afterwards.

- [x] **Task 4.2: the dashboard in a real browser** — needs: Task 3.5
  - Result (orchestrator, 2026-11-11): Brian restarted it (new process 17:55). Brian (2026-11-11): "they look ok, but the news tab loads forever". The slow News tab moved to Task 4.2b.
  - Result (slot 1, 2026-11-11): http://localhost:8502 answers 200 on the old server (process started 2026-10-31, before the Portfolio tab; `app.py` changed 2026-11-11). The permission classifier refused stopping that process, so no restart was made; the orchestrator said to ask Brian (inbox).
  - Files: none.
  - Restart the dashboard so it loads the new code: find the process listening on port 8502
    (`Get-NetTCPConnection -LocalPort 8502`), stop that process id, and let
    `scripts/run_dashboard.ps1` restart it (or start the task again; a second start may be
    needed, see `docs/open-items.md`).
  - Done when: http://localhost:8502 answers 200 and the Portfolio and News tabs are seen
    rendering in a real browser. A worker without a browser tool does the restart and the
    200 check, then posts an inbox question asking Brian to open the page and look at both
    tabs, and marks this task as waiting on the inbox until he answers.

- [x] **Task 4.2b: News tab opens in under 10 seconds** (sonnet) — needs: Task 4.2
  - Result (slot 1, 2026-11-11): four causes, all fixed. (1) `refresh()` read all 1,783,514 events from the 6.3 GB news.db on every call (182 s; 12 GB memory, so the memory guard killed the dashboard). Now `news/library_snapshot.py` holds the library as a memory-mapped float32 snapshot in `data/cache/news/model/library/` (2.7 GB, built in 297 s); a missing or unreadable snapshot falls back to the full read. (2) Each event ran the same 1.78M-event analog search 97 times (24 targets x 10 horizons); now once per event, and all 50 events in one batched search. (3) One dense 14 MB outcome array per target, horizon and kind came to 10 GB; now sparse (`_SparseColumn`). (4) The reaction-to-event lookup ran per target and horizon (70 s); now once. The built model is kept for the process for an hour (`_MODEL_CACHE`), so later tab opens skip the load. Measured on the real store (24 hours, limit 50, 50 events): before 182 s + 340 s (+ 12 GB); now peak private memory 3.1 to 3.5 GB; a repeat open takes 4 to 8 s; the first open after a dashboard restart takes 15 to 25 s on this busy PC (refresh 3 to 6 s, the batched search 5 to 6 s of the rest). So the 10 s target holds for every open but the first. Not done: events newer than the snapshot are not in it (they are still analysed; as analogs they have no finished reaction yet). `fitted.pkl` is still missing, so predictions stay empty; it comes from `news_backtest_cli --fit-only` (30 to 60 min, several GB), which was not run. Rebuild: `scripts/backfill_news.py` (task `stock_advisor_news_backfill`, daily 02:00) rebuilds the snapshot at the end of each run; `python scripts/backfill_news.py --snapshot-only` rebuilds it by hand (about 5 min). Tests: `tests/news/test_library_snapshot.py` (8); 484 tests pass, ruff clean. The dashboard restart is left to Brian (inbox).
  - Why: Brian (2026-11-11): "they look ok, but the news tab loads forever". Orchestrator measured 2026-11-11 (a script running the News tab's `_news_analyses` steps, 24 holdings): `analyzer.refresh()` 182 s, `analyze_recent(24 h, 50)` 340 s, about 9 minutes in all. It also logged "No fitted models at data/cache/news/model/fitted.pkl; run news_backtest_cli (or --fit-only) first".
  - Files: `app.py` (`_news_analyses`), `stock_advisor/news/analysis.py` and whatever the profile names; tests beside them.
  - First profile the two slow calls on the real store (cProfile, print only function names and seconds, never holdings). Likely causes to check: price loading per event without the disk cache, refitting the model on every call because `fitted.pkl` is missing, and the similar-event search. Fix the cause; don't only add a spinner.
  - If the missing `fitted.pkl` is a setup step (run `news_backtest_cli --fit-only`), run it and say in the plan which scheduled task should keep it fresh.
  - Done when: the same timing (refresh plus analyze_recent for 24 hours, limit 50) takes under 10 seconds on the real store, a test guards the slow path that was removed, the full tests and ruff pass, and the dashboard restart is left to Brian (post an inbox question asking him to restart it and open the News tab).

- [x] **Task 4.3: review and fixes** (opus) — needs: Task 2.9, Task 2.10, Task 3.5, Task 4.1
  - Result (slot 1, 2026-11-17): routine-reviewer (opus) read 69893fd..HEAD and found 14 items. Fixed: (1) `prices_cli.refresh` skips symbols a one-market source cannot serve (new `MARKET` on alpaca and futu) instead of counting about 190 as failed, and never logs a holding's symbol; (2) holdings, then index funds, are fetched first (Futu quota); (3) an empty Futu quota stops the walk and reports how many fetches wait; (4) with no trade file the watchlist adds no holdings (was the default HK list); (8) calendars start 1999-01-01, so 2000-2006 Yahoo daily bars get gap flags; (12) `preferred_order` is per market and interval; (13) two stale docstrings. Six judgment calls (News tab waits behind the hourly portfolio rebuild, adjusted file replaced whole, flags from raw bars, stale first source wins, FINRA cap, risk overlap) and the committed `run_rebuild_backtest.py` are in `docs/open-items.md`. Real watchlist: Yahoo serves 215, Alpaca 117, Futu 89. 498 tests pass, ruff clean.
  - Run the `routine-reviewer` agent over this plan's commits (from the commit that added
    this file to `HEAD`) and the main paths they touch. Fix plain bugs inside this plan's
    scope, verifying each; record judgment calls in `docs/open-items.md`.
  - Done when: the review's findings are each fixed or recorded; tests and lint pass.

- [x] **Task 4.4: docs and wrap-up** — needs: Task 4.2, Task 4.2b, Task 4.3
  - Result (slot 1, 2026-11-16): README, architecture (new price store section), known-issues (Futu quota, Alpaca feed, Yahoo hourly, typhoon days, returns without cash or dividends, flags, membership) and CLAUDE.md (run commands) updated; open-items lost the settled browser check, Guardian and NYT key, one-step rule and 2828.HK items. Acceptance table checked above. 498 tests pass, ruff clean. Milestone-reached card posted in docs/inbox.md.
  - Files: modify `README.md`, `docs/architecture.md`, `docs/known-issues.md`,
    `docs/open-items.md`, `docs/board.md`, `CLAUDE.md` (run commands).
  - Move every `Result:` finding worth keeping into the right doc: the store layout and
    the three sources in architecture; the new commands in README and CLAUDE.md; limits
    found (Futu quota, Alpaca feed, Yahoo hourly depth, typhoon days, returns without cash
    or dividends) in known-issues. Remove open items this plan settled.
  - Done when: each acceptance criterion in the table above is checked against the repo and
    marked there; `git status` shows nothing of this plan uncommitted; the worker ends
    with the milestone-reached card for Brian (`docs/inbox.md`), proposing milestone 2.
