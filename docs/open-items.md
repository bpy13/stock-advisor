# Open items

**Replanning, 2026-11-10.** The news plan is closed. Task 4.4 of
`docs/plans/2026-11-10-price-data-and-analyzer.md` removed the items settled by the plan: the
browser check, the Guardian and NYT keys, the one-step rule and the 2828.HK note (now in
known-issues). Still live: the watcher, backfill and dashboard notes, the GDELT blocker, and the
review's judgment calls. Items about the reaction rebuild, the backtest rerun, `fitted.pkl` and
re-categorizing below are void.

As of 2026-10-27. Tick off, or move to `decisions.md` when settled. A bug that will be fixed goes
here; a limit or trap we live with goes in `known-issues.md`. Each item in one place only.

## Blockers

- GDELT (Task 6.2c, 2026-10-28): no parsing bug. GDELT stamps articles per crawl batch, and
  its index had nothing newer than 2026-10-27 05:15 UTC for about 23 hours. Re-check
  `COUNT(DISTINCT published_at)` for gdelt once the watcher log's "gdelt newest seendate"
  line shows a later stamp.
- `conda run` on Windows strips `^` from arguments (cmd escape character), so
  `--targets ^HSI ^GSPC` became HSI/GSPC and prices failed to load in the end-to-end run.
  Use `^^HSI`, or call the env's python directly; consider accepting HSI/GSPC aliases.

## Waiting on the user

- Google News RSS dropped: its robots.txt disallows /rss for every crawler. Brian may
  overrule the skip; the adapter would take about an hour to build.
- HKEXnews dropped: the HKEX Terms of Use (section 5) forbid scripted access and data mining.
  The helper read the terms through a summarising fetch, not the raw page. Brian could ask
  info@hkex.com.hk for written permission; until then HK filings are not collected.

## Pending work

- Review of the price-data plan (Task 4.3, 2026-11-16, routine-reviewer). Fixed in that task:
  one-market sources skip other symbols instead of failing them, holdings go first and are
  never logged by symbol, an empty Futu quota stops the walk, no trade file adds no holdings,
  calendars reach back to 1999, and the suggested source order is per market and interval.
  Judgment calls left open (none blocks milestone 1):
  - Dashboard (`app.py` Portfolio tab): Streamlit runs every tab on each load. Once an hour the
    portfolio report rebuilds (56 s measured), so News waits behind it. Inferred from code, not
    timed in a browser. Options: render News first, build the report on a button, or accept.
  - `price_store.write_bars` replaces the adjusted daily file whole. A short history from a
    source (2 years instead of 26) would silently cut the adjusted history. Possible guard:
    refuse an adjusted frame that starts much later than the stored one.
  - Quality flags come from raw bars, so a split marks `big_move` on adjusted reads too.
    Hourly bars are never split-adjusted. Decide before milestone 3 uses the flags.
  - `read_bars` takes the first source that has a file, even if it stopped updating weeks ago.
    Options: fall back when the last bar is N sessions old, or warn in `prices_cli status`.
  - `fees.py` FINRA fee has no cap (reviewer recalls US$8.30 a trade; not checked against the
    fee page). Matters for milestone 4 recommendations.
  - `risk.py` risk shares use only the weeks all holdings share; one young holding shortens
    everyone's history, and under 2 shared weeks the report fails. Options: a minimum overlap,
    or pairwise covariance.
  - `scripts/run_rebuild_backtest.py` was committed in ed245df (CPU pinning, no throttling),
    although the plan said not to stage it. The change looks right; Brian to confirm.

- CLI report news column (Task 5.2): the live run showed "—" for every holding, because no
  predictions exist before the backfill and backtest. Re-check once results.json exists. The
  report fits the news model on every run; cache it if that gets slow. Under `conda run`,
  "—" prints as mojibake in PowerShell 5.1 (console code page); direct python is fine.

- yfinance `Ticker.news` returns nothing (Yahoo's endpoint answers 404); the Yahoo adapter
  uses the `yf.Search` fallback. Re-check after a yfinance upgrade. Search finds no headlines
  for 2800.HK and 3033.HK; Task 2.2 decides whether they stay as price targets (they still
  have prices; only headlines are missing).
- RSS feeds (Task 1.10; terms read in Task 6.4, 2026-11-17: SCMP and Investing.com removed, see rss_feeds.py). Still to do: check whether Dow Jones terms allow MarketWatch feeds;
  find working Yahoo, Nasdaq and US Treasury feed URLs. Poll
  CISA (5.7 MB per fetch) at most every 15 minutes.

- Plan: `docs/plans/2026-11-10-price-data-and-analyzer.md` (milestone 1 built; the news plan
  is closed).

- GDELT returns 429 under a full 10-query pass (one query gave up in the live run). The
  watcher polls it every 15 min; the Phase 4 backfill needs longer waits.
- EDGAR live feed gave 0 allowlisted 8-Ks in one poll. Judge the allowlist after several
  days of polling. HK holdings are not passed to EDGAR (HK companies don't file 8-Ks).
- EDGAR `fetch_range` reads quarterly indexes in form-type order, so an interrupted
  mid-quarter backfill could skip filings; Task 4.1 must keep EDGAR's cursor per quarter.

- Category thresholds (0.50 strong / 0.30 minimum) and seeds are untuned on real data. Known
  borderline: "Society for Hong Kong Studies to disband" → geopolitical_tension. Revisit after
  the backfill, using which categories the backtest shows actually move prices.

- Events (Task 3.3): financial_crisis is over-assigned. Alerts still filter on a predicted move
  of at least 1.5%. Syndicated GDELT copies inflate source counts. `events.py`
  runs its own SQL; store methods to add later: event_members, pending query, event-context
  query, batch save. (The "19% high impact" note and the `market_moving` hook are void since
  Task 8.2, 2026-12-05: an event is severe when a member story is labelled relevant, severity 3.)
- Cluster parameters chosen on real data: similarity ≥ 0.60, 12 h window (same day for
  date-only items), events span at most 48 h. The plan's 0.75 merged too little.

- Backfill (Task 4.1): the daily 02:00 task runs it; the 2026-10-28 run stopped at 07:57 HKT
  while scoring, with no trace; cause unknown. Since cf242e3 a crash writes `crashed: <type>`
  to the status file and a traceback to backfill_log.txt; read them after the next stop.
  `news_cli` took over 5 minutes to print on the full store (2026-10-28). Check:
  `conda run -n stock_advisor python scripts\backfill_news.py --status`. Sources take
  30-minute turns; Guardian and NYT stop at 480 calls a day; GDELT history from 2017 needs
  ~2 calls per day-window, so it takes a day or more. Wikipedia, NYT and EDGAR adapters
  swallow some per-page download errors, so history may have gaps: check the status file's
  last-error column after the first full pass. `fetch_severe_bodies` has no retry cap.
- Backfill still on old code (end-of-run review, 2026-12-05): the backfill process started
  2026-12-02 02:00 (pid 23912) runs the code from before Task 8.2, so it still scores with
  FinBERT and writes the retired `high_impact` column (unread; harmless). The 02:00 task on 3,
  4 and 5 Dec was refused (result 2147946720) because that run holds `backfill.lock`. The next
  start uses the new code. Nobody restarted it on purpose; the orchestrator decides whether to
  stop it (by its pid) so tonight's 02:00 run starts fresh.
- Full live backtest (Task 4.4) and window check (Task 4.5) wait for the backfill to score
  and cluster events; rerun `python -m stock_advisor.news_backtest_cli` then.

- Watcher memory (2026-10-28): the watcher reached 11.9 GB because each cycle also
  categorized and clustered the backfill's scored backlog (up to 14,744 items per cycle).
  Fixed: `process_new` now limits all three steps to the last 3 days. The running watcher
  still has the old code: restart it by process id (see the restart note below). A second
  cause: each model refresh built the all-pairs analog table for every stored event, even with
  no reactions to fit, and analyzing one event did the same. That took hours and stalled the
  main loop. Fixed too: on the real store (467k events) a refresh now takes 62 s and peaks at
  3.1 GB; the watcher keeps ~2.4 GB for the event library. Once reactions exist, the fit
  builds the full table again (needed for training): revisit with 6.2f. Since 2026-10-29
  03:54 reactions.parquet (309 MB) exists, so every 6-hourly watcher refresh will fit and
  build the full table (estimate 30–60 min, several GB) while the main loop stops polling.
  Brian chose option A on 2026-10-29: now plan Task 6.2g. The watcher and
  backfill can still both cluster the same recent pending items at once.
  2026-10-29 afternoon: the dashboard reached 18 GB on the 6.2g code too, from reading the
  whole reactions file. Fixed in Task 6.2h (streamed read, plus a memory guard that restarts
  the watcher above 8 GB and the dashboard above 10 GB). Still open: `--fit-only` and the
  backtest load the whole reactions file (14+ GB) and must run alone; fitted.pkl does not
  exist yet, so the live predictions stay n/a until that fit runs.
- Watcher (Task 5.1): WAL mode is now Task 6.2b; store.py connects with a 30 s timeout. A cold
  `news_cli --collect` can block on GDELT 429 waits for many minutes (watch mode runs GDELT
  on a side thread, so it doesn't stall). The watcher log (data\cache\news\watcher_log.txt,
  gitignored) lists holdings symbols.

- Dashboard News tab (Task 5.3) was checked with Streamlit's AppTest and an HTTP health
  check, not a real browser: the coordinator checks it in a browser in Phase 6. The forecast
  table and "⚠ unproven" badge are untested on real data until predictions exist.
  `SimilarEvent` should carry a URL (app.py looks links up itself for now).

- `Stop-ScheduledTask` does not end the watcher or dashboard (they run under conhost
  --headless); end them by process id. On 2026-10-28 a `Start-ScheduledTask` of the watcher
  right after `Stop-Process` exited at once with result 0 and no log line; a second start
  worked. Watch for this after a restart.
- Re-categorize rows categorized before commit 0fbfdf1: now Task 6.2e (use
  `store.set_category`, not `update_scores`).

## Left by the news-watch plan (end-of-run review, 2026-12-05; report `docs/reviews/2026-12-05-news-watch.md`)
- Task 9.3 (a real share reaches the store) waits on Brian sharing three posts tagged `stock` from research-inbox; the store already holds 5 `research_inbox` items (2 linked, 3 dropped) from earlier shares.
- README gives no run commands for the one-time history scripts (`link_history.py`, `label_history.py run|status`, `label_sample.py`, `label_history_quote.py`); they are listed in the file tree only. Add a "History jobs" block if they are to be rerun.
- `docs/board.md` (Task 3.5 line) says "22 holdings (19 priced, 3 unpriced)": a count only, in a public repo. Drop it if Brian wants no holding counts tracked.
- CI cannot install `tg-bot` from a `git+file:///C:/Users/brian/...` URL (requirements.txt, environment.yml); tracked as requests Task R12 (waiting on the inbox). The same line puts a personal path in two tracked files.
- Yahoo search symbols skip the linker: `add_items` keeps the symbol a Yahoo story arrives with, so every Yahoo story counts as linked (1,769 linked, 0 dropped). In 1,123 of them the linker itself finds no name ("Chicago couple lost $350K in a gold bar scam" linked to a search symbol), and Haiku called 623 of those relevant, so they reach the News tab. Option: for `yahoo`, keep a search symbol only when the linker also finds it. Weakens criterion A at the edges.
- Duplicate headlines inflate the News tab: in the last 7 days 1,007 relevant rows but 739 distinct titles (one Disney headline stored 12 times by GDELT shows 12 times under DIS); each copy was labelled and paid for. Option: one row per title and target in `_group_labelled` (`app.py`), and skip labelling a title already labelled that day.
- The history run's cost counts against the live monthly ceiling: `label_cost_in_month` sums every label row, so December holds US$7.12 of the US$10 ceiling (US$7.04 of it the one-off history job). Live labelling costs about US$0.45 a month, so December is safe; a re-label run (a new prompt version) would stop live labelling for the rest of that month. Option: leave batch rows out of the sum, or raise the ceiling for such a month.
- The News tab groups by every watchlist target (74 expanders in a 7-day window), holdings not first; the milestone line says "per holding". Option: list holdings first or add a "holdings only" filter (`holdings_symbols()` exists).
- Form 4 insider trades: the live day (`scripts/load_insider.py --day`) is not called by the watcher or the 02:00 backfill, so `insider_trades` stops at the last hand run (2026-11-13). Some rows carry a trade date after the filing date (newest 2028-05-24, a source typo): ignore trade dates later than the filing date. Milestone 2 asked for the source; a signal from it is milestone 3's.
- Minor: if the ceiling is reached between a story's first answer and its retry, the story is stored as `error` and never retried under v1; an unreadable `items.jsonl` line logs a warning on every 60-second poll of `research_inbox`; every queue job script, including `label_history_job.ps1`, holds a full `C:\Users\brian\...` path (a tracked file in a public repo; the pattern is shared, so change them together or not at all).
- Dead code the reviewer named and this task left: `MACRO_CATEGORIES` (`news/categories.py`) and `BacktestResults.market_moving()` (`news_backtest_cli.py`) are used only by tests since Task 8.2. Delete them with their tests, or keep them for milestone 3's category study.

## Later

- NYT business/world RSS feeds need no key and could join the RSS adapter. (Top Stories is
  now Task 1.12.)
- "Public attention" signal from the NYT Most Popular API: when a market story reaches
  most-viewed, ordinary investors have caught on. No history in the API, so it must be
  recorded for months before it can be backtested.

## Carried over from the pinned session (2026-11-26, Task R1)
- Brian's 2026-11-17 request "strategies should include market position data" has no signal task yet. Data in hand (milestone 2): SFC short positions (`short_selling`, weekly, about a one-week lag), CFTC positions (`cot_positions`) and Form 4 insider trades (`insider_trades`; the live day is not wired into the watcher or the backfill, see known-issues). A signal from them belongs to milestone 3.
- Tauric Research (Brian, 2026-11-17: "look up tauric research and see if there is anything we can adopt"). The session found TradingAgents (Apache-2.0) and proposed four items, none approved or built: (1) a Reddit source (its terms for the free API not yet checked; StockTwits terms unchecked); (2) a bull-versus-bear LLM explainer beside our number signal, which keeps the number signal as the decision; (3) its backtest scoring, grouping calls by type against the index; (4) FRED economic data, which would suit a whole-market trend input. Not adopted on purpose: using its LLM output as the signal (answers differ run to run) and backtesting an LLM on past dates (it may know the outcome).
- Social-media idea testing (Brian, 2026-11-17): the research-inbox route covers shared posts as news. Still unbuilt: turning a post into a testable rule (the session proposed the Claude API drafting it, about US$0.01 to 0.05 an idea, with Brian approving each rule before the backtest) and running it through the existing validation code. Built 2026-11-29 (requests Task R7, `ideas_cli`); approval is a command on the PC, not a Telegram reply.
- The 2026-10-29 design questions (which factors, severity grading, Claude for severity) were answered on 2026-10-29 and 2026-10-30; nothing else was left open in that session.

## Left by the signals bench plan (pre-release review, Task 5.1, 2026-12-06)
Judgment calls the review raised; none is fixed in code. For the stock lead to take into round 2 or ask Brian.
- **Gate 4's overfitting check with equally good variants**: measured 2026-12-07 (`docs/study-results/2026-12-07-overfitting-check.md`): two to four equally good variants pass in 2% to 6% of runs. Asked of Brian in `docs/inbox.md` (stock lead, 2026-12-07). Round 2 records such a fail apart and keeps the hold-out closed.
- **Hold-out once per variant, or per variant and horizon?** Settled for round 2 by the stock lead (`docs/plans/2026-12-07-round-2.md`, "Rules of this round"): once per variant, the longest horizon first.
- **SFC short positions are assumed public 5 calendar days after the position date** (`bench/table.py`, inferred, not measured). If the SFC publishes later, the short-interest signal sees data early.
- **5-day windows can overlap by a day** around one market's holidays: `non_overlapping` steps over the merged Hong Kong and US date list.
- **A failed paid search call logs no spend** (`news/search.py`, `search_one`): a timeout after the server ran its searches could bill money the US$10 monthly ceiling never sees. Options: log the error with a worst-case cost, or accept the gap.
- **`table_1d.parquet` has infinite forward returns for 2800.HK** (stored open 0): the cause of the "Sharpe n/a" rows; requests Task R26 (slot 3) owns the fix.

## Left by rounds 2 and 3 of the signals bench (stock lead, 2026-12-07)
Round 2's four review calls were fixed in round 3 (Task 1.1). Still standing, with the stock lead's call on each (`docs/board/2026-12-07-3.2-round-3.md`):
- Round 1 ranked ^GSPC, ^NDX and ^HSI among the stocks (3 of about 211 symbols). Not rerun; round 2 on drops them.
- **Index timing start:** ^HSI opens equal the close on about 78% of 1987 to 1988 sessions and are clean from November 1989. Round 3 started at 1987-01-01; a later test of index timing starts at 1990-01-01. The 6 rows (best t 0.86) are not rerun.
- **Two tone events that start at the same open:** the study keeps the older one. Left as it is; the 9 tone rows are far from the mark.
- **A story minutes before the open counts as tradable at that open** (28 events within 10 minutes). Left; a 1-hour test must add a delay.
- **`peer_lag` peers may include funds.** Left; the rows fail on cost by a wide margin. A later links test excludes funds.
- **The broker and trade-size study looked at three cost settings.** If Brian picks one (`docs/inbox.md`), the reruns under it are counted as new tries.
- **The index-timing runner (`bench/timeseries.py`) still uses the old overfitting check** (round 5 Task 1.1 changed the stock-ranking gate only). Stock lead's call, 2026-12-07: no task now, since round 5 has no index-timing row and no earlier one came near gate 4; the plan of the next index-timing test changes it first.
- **Round 5's review** (`docs/board/2026-12-07-3.2-round-5.md`): its four calls are decided in `docs/plans/2026-12-07-round-6.md` ("Decisions on round 5's review"); Task 1.1 there repairs the overfitting check, which passed a no-skill signal that trades rarely.
- **Round 6's review** (`docs/board/2026-12-07-3.2-round-6.md`): its six calls are decided in `docs/plans/2026-12-07-round-7.md` ("Decisions on round 6's review"). Left standing: hourly prices are not adjusted for splits; banded holding undercounts trades by 4% to 8%; a 1-hour hold entered at the last bar spans the night; the review's test gaps.
- **Round 7's review** (`docs/board/2026-12-07-3.2-round-7.md`): its six calls are decided in `docs/plans/2026-12-07-round-9.md` ("Decisions on round 7's review"). Left standing: a directly reported quarter filed later blocks the earlier derived one; revenue tags changed in 2018; the study scripts' default data path works only from a worker's folder; the review's test gaps.
- **Round 8's review** (`docs/board/2026-12-07-3.2-round-8.md`), the stock lead's calls, 2026-12-07: (1) the count of tries in the deflated Sharpe (15 families against 211 judged rows; at 50 tries both one-position rows would fail gate 3): decided in round 10 (Task 1.1): the stock lead's pick, distinct signal and variant pairs (100), is in use while its inbox card is open. (2) Hong Kong board lots are not modelled in gate 3: standing caveat for any small-trade result; lot sizes are not in the store. (3) A held name with no row on a period date is sold and charged (about 2% of periods; errs toward extra cost): left. (4) US trade sizes use HK$7.69 per US$: left, under 2% of the cost. (5) The small-trade cost study lacks the survivorship caveat: left, it reports fees. (6) Rows that share one score share one gate 2 t-stat in the false-find cap: left, it errs toward finds only when the t-stat already passes. (7) Hang Seng Bank at HK$10,000 (2.22%) is near the one-position break-even (1.94%): noted.
- **Round 10's open threads** (`docs/board/2026-12-07-2.2-round-10.md`): before an index-change test or a US universe without survivors, a later round needs a member-on-date table, a loader for names off the watchlist, a guard against reused tickers (SNDK, STI) and renames (ANDV, DNB), announcement dates, and the S&P 500 or S&P 100 choice. The count of tries waits on its inbox card. Round 11 builds these. The stock lead's calls on the review's seven points, 2026-12-07: (1) quote "15 of about 17 bought-out or delisted names reached their delisting" beside "28 of 30"; (2) renames and re-listings: a gap rule added to round 11 Task 1.2, renames not stitched, the loss reported per year; (3) noted; (4) `combine` may drop a 2001 to 2006 row that Wikipedia names at another date: left, round 11 uses 2016 on; (5) the count of tries includes planned rows and the row under test: intended, a batch is counted when it is registered; (6) `count_variants` counts skipped rows: a nit; (7) job 1132 ran no linter: noted, the linter passes now.
- **Round 11's review** (`docs/board/2026-12-07-3.2-round-11.md`): its six calls are decided in `docs/plans/2026-12-07-round-12.md` ("Decisions on round 11's review"). Left standing: spin-offs are not adjusted in the stored universe bars; 12-month scores skip each addition's first year.
- **Round 12's review** (`docs/board/2026-12-07-3.2-round-12.md`), the stock lead's calls, 2026-12-07: (1) the 40% one-day rule dropped 3 removals for moves inside the test period, likely real outcomes: the rule was fixed before the run and stays; the removal rows fail on too few events either way; a later event test applies the rule to the earlier history only. (2) Entry at the open after the effective date skips the effective day: say so when citing the published 0.2%. (3) The same-day correction barely moves the t-stat; a later test on clustered review dates also reports per-date averages. (4) The removal rows' reason cites an unverified 0.2%: round 13 Task 1.3 adds a ledger note. (5) 9 of the 32 additions left out for short history took effect before 2016-04-01, when stored bars start: a limit of the store, noted here. (6) The universe has 29 tickers the dated member lists could not settle, and the old ticker WRK was never downloaded: a later test on this universe settles or leaves them out first.
- **The signal search on the data in hand is done** (stock lead, 2026-12-07): all eight families of the milestone's list are tested, none passed; no further test rows are planned. Not tested for want of data: the index announcement effect (paid dates), hourly news on split-adjusted prices, order book, review tone, a survivor-free Hong Kong universe. Closing the search formally is Brian's call (weekly report, 13 Dec).
- **Round 14, the tool's wording** (`docs/board/2026-12-08-2.1-round-14.md`), the stock lead's calls, 2026-12-08: (1) the news backtest table's `proven` column and (6) the Report tab's method sentence: round 15 (`docs/plans/2026-12-08-round-15.md`). (2) The alert's trimming loop changed to keep room for "(more targets not shown)": accepted; near the 4,096-character limit one target line may drop where it fitted before. (3) The warning sign on "news backtest passed; not the five gates" stays: a pass of that test is not proof. (4) The note on L0252 and L0253 names only the removals' 0.2%; the additions' 0.2% in the same sentence is as unverified: read both that way; the ledger is not edited again. (5) **Waiting on Brian's word (asked by the orchestrator, 2026-12-08): a restart of the dashboard and the watcher**, which show the old wording until then. **For Brian in the weekly report:** may the dormant news step move a HOLD label to BUY on the news model's own test, before the five gates? It cannot fire today.
- **Round 16's review** (`docs/board/2026-12-08-3.2-round-16.md`), left by Task 3.2, 2026-12-08: (1) the running watcher keeps the old code, so its WAL is not trimmed until a restart (Brian's word needed) or the next 02:00 backfill; (2) the 13 GB `news.db-wal` can be reclaimed at once by hand (`wal_checkpoint(TRUNCATE)`, `docs/research/2026-12-08-news-db-wal.md`); not run; (3) the morning after the backfill, check the size of `news.db-wal` and the watcher log for the "news.db-wal holds" warning; (4) the 5-position rows charge HK$50,000 per position (about HK$250,000 in all), unlike round 8, which split one trade over the basket: the stock lead's call (board file); (5) the count of tries at gate 3 is 110, not the plan's 108 (two index-change pairs from round 12). **The stock lead's calls, 2026-12-08:** (2) no by-hand truncating checkpoint: the size limit trims the file once a process runs the new code. (4) The 5-position rows stay as run (HK$50,000 per position, about HK$250,000 in all): the plan said "5 positions at HK$50,000 a trade"; under round 8's convention they would pay more and fail by more; do not compare them with round 8's baskets. (5) 110 is right; the plan's 108 was the stock lead's miscount. Also from the board file: the summary's "the last cost lever" and "at any size tested" read as "at the sizes tested" (Hang Seng Bank's US cost falls to 0.23% at HK$100,000, untested; the rankers' US edge was negative in round 8, so no test is planned); `news/sources/insider.py` opens a write-ahead writer without the size limit (manual runs only): fix with the next change to that file; the per-cycle checkpoint's warning would repeat every minute under a stuck transaction: accepted, that is the signal wanted.
- **Before the first signal joins the proven set** (stock lead, 2026-12-08; from the reviews of rounds 19 and 21, `docs/board/2026-12-08-2.1-round-19.md` and `docs/board/2026-12-08-2.1-round-21.md`). The task that adds the entry also builds these, since none matters while the set is empty: (1) the nightly 22:00 run rebuilds the bench table before the recommendation step when the set has an entry (today nothing rebuilds it nightly, so the step would refuse a stale table every night); (2) the recommendation step gets its own time limit, as the stock-loan step has, so a slow table load cannot hit the run's 3-hour watchdog; (3) an entry's start date is compared in UTC, so a run early in the Hong Kong morning of the start day keeps that day's rows; (4) on an error the dashboard shows the error line as an error, not as the section's heading; (5) the wiring of a proven recommendation to Telegram, which the owner's rule of 2026-12-08 allows once a signal is proven; (6) a scheduled change of the basket that was missed (the PC off, a stale table) is made at the next run, and the schedule's grid stays as it was (today a missed session waits for the next multiple). The builder's other calls in `docs/board/2026-12-08-1.1-round-21.md` are settled as built: sessions are counted on both markets pooled, as gate 3 counts periods; a stale table skips every entry, not only the stale market; the section shows each entry's latest logged change.
- **Round 20's review** (`docs/board/2026-12-09-3.2-round-20.md`), the stock lead's calls, 2026-12-09: (1) the fund-holdings change compares the new quarter (reports in by its 45-day deadline) with the previous quarter as known on that same day, which includes that quarter's late filers. This is the definition the stock lead chose before the run (the worker's option A: everything known on the day, no look-ahead); the other definition (each quarter at its own deadline) ranks the stocks much the same for the fund count (rank correlation 0.98) and less so for shares (0.83). No rerun: the rows L0264 to L0267 are tests of the registered definition, all far from the mark (t at most 0.87), and a second definition tried after seeing them would be a new try chosen after the data. A later test of fund holdings uses each quarter at its own deadline and says so. (2) One company's two share classes are added one for one though their units differ; (3) security codes are matched exactly, so a filer that drops leading zeros is missed; (4) a deadline on a weekend leaves out reports filed the next business day (safe, less complete): fix (2) and (3) with the next change to the loader. (5) Absolute paths under the user folder remain in one older commit's history; removing them needs a history rewrite, which is the owner's decision through the orchestrator. (6) Broker names in this public repo follow existing practice; the owner's call.
- **Round 22's review** (`docs/board/2026-12-09-3.2-round-22.md`), the stock lead's calls, 2026-12-09: (1) Yahoo's terms forbid scripted reading, as for the prices the tool already reads there; the rating load of 2026-12-08 went against the project's own rule. Put to the owner in `docs/inbox.md`; until he answers, nothing but prices is read from Yahoo: no further rating loads, no option-price recorder. The four rating rows (L0268 to L0271) keep their results; the stored history stays unused. (2) Yahoo keeps about the newest 1,000 rows per stock, so the busiest names lose their early years: a caveat on the four rows. (3) `events()` reads every stored copy of an edited row: moot while no further load runs; first copy only, if a load is ever allowed again. (4) The abnormal return is against the other US stocks, not all of them; (5) the 40% rule is a little stricter than written; (6) the 20-session upgrade mean of +0.16% is driven by a few volatile winners (median -0.09%); (7) 190 rows stamped at midnight are treated as date only: all noted, none changes a result.
- **Round 28's review** (`docs/board/2026-12-11-2.1-round-28.md`), four calls by the stock lead, 2026-12-11: (1) the VPN provider's name, its adapter name and the internal addresses are taken out of `docs/known-issues.md`, the research file and the Task 1.1 board file (changed with this entry; "the PC's VPN tunnel" says enough); earlier commits still hold them, and no history is rewritten. (2) The deprecated yfinance switch stays until the package is next upgraded; change it to the newer switch then. (3) No early stop on repeated identical errors yet: the hour cap holds, and the first-error text now shows in the log; build it if a night's Yahoo line shows most fetches failing at 60 seconds. (4) Confirmed: round 28's criterion B (cycles with analysis steps) was not met by either replay and is closed by the decision under "The news watcher's memory". Round 28 is closed; the stock lead reads the 22:00 run's Yahoo line of 11 Dec.
- **Round 29's review** (`docs/board/2026-12-11-2.1-round-29.md`), five calls by the stock lead, 2026-12-11: all five are left as they are. Value (ledger L0272, L0273) and results surprise both stopped at the ranking gate, far from the bar, so none of the five can change a verdict, and a rerun would only add tries. **Before any signal built on SEC figures goes past the ranking gate, fix these first:** the derived fourth quarter in round 7's results surprise (off for two stocks), the split finder that takes large spin-offs for splits and misses a 5-for-4 split, the share-count filter that reads later filings, the three stocks with no earnings yield, and first-filed earnings beside restated book value.
- **The nightly Yahoo price refresh fails** (seen by the stock lead on 2026-12-11 in the recorder log): 9 and 10 Dec, 7 fetches done and 330 or more failed each night, the hour spent on failures. Alpaca and Futu refresh. Round 28 Task 1.1 (`docs/plans/2026-12-11-round-28.md`) finds and fixes it. **Fixed, confirmed live** (the stock lead read the recorder log, 2026-12-11 22:14): `store yahoo: done=423 failed=3 (first error: ValueError: no bars returned) cut_off=0 bars_added=3413 wall=763s`; the live-record line no longer names Yahoo as not refreshed. Not explained: one log line at 16:59 the same day, `minute bars: ERROR TypeError: cannot unpack non-iterable bool object`; the 22:01 minute-bar step ran clean (37 symbols, 0 failed), so a by-hand run during the day is the likely source (the stock lead's inference). A worker looks if it shows again in a 22:00 run.
- **The news watcher's memory** (round 26's review, `docs/board/2026-12-11-2.1-round-26.md`; six calls decided in round 28's plan): it sits near 1.6 GB against 4.7 GB before, accepted over the 1.5 GB target. Open: the reviewer read a rise of about 100 MB a day over 38 hours, and the 40-cycle measurement analysed no severe story. Round 28 Task 1.2 measures with real severe stories and reads the log again. Log read on 2026-12-11 (2,721 memory lines since 2026-12-09 13:09): day averages 1,562 MB (9 Dec, from 13:09), 1,610 MB (10 Dec), 1,599 MB (11 Dec, to 13:39). The 38-hour run (9 Dec 14:49 to 11 Dec 05:29) rose about 42 MB a day after its first 2 hours (first 6 hours 1,558 MB, last 6 hours 1,633 MB). The run since 11 Dec 05:31 is flat over 8 hours (1,573 then 1,572 MB). Verdict: rising slowly, about 40 MB a day within one run, well under the 6 GB restart. Measurements (round 28 Task 1.2, 40 cycles, 4 threads, on a copy): job 1546 (72 h replay) went 1,418.5 MB after cycle 1, highest 1,610.7 MB, last 1,608.9 MB; job 1555 (240 h replay) went 1,459.4 MB after cycle 1, highest 1,655.3 MB (cycle 26), last 1,616.0 MB. Both analysed 0 severe stories: the copy already knew the replayed severe events, so the analysis step stays unmeasured. **Decided by the stock lead, 2026-12-11: no third replay.** The live watcher is the measurement that counts: it analyses real severe events in the child process, writes its memory on every cycle line, warns on steady growth, and restarts itself at 6 GB (about 110 days away at 40 MB a day, estimated). A replay that forces severe events would need an edit of the copy's stored events for a risk the restart already covers. The stock lead reads the watcher's memory lines for the weekly report; this entry closes if two weeks stay under 2 GB, and a worker looks again if a day's average passes 2.5 GB. Read 2026-12-13 20:00 by the stock lead, day averages: 1,562 MB (9 Dec), 1,610 (10 Dec), 1,607 (11 Dec), 1,618 (12 Dec), 1,675 (13 Dec, to 20:00; highest line 1,771). Under 2 GB; week one of two.
- **Round 25's review** (`docs/board/2026-12-09-2.1-round-25.md`), four calls by the stock lead, 2026-12-09: (1) the two `README.md` lines that used the first name as a label now say "the owner" (changed with this entry); the test keeps its `README.md` exemption for credit lines. (2) The changed signal reason texts reach new ledger rows only and old rows keep theirs: accepted, no code compares reason text. (3) The bench-proof study file gets "the owner" at its next regeneration: accepted. (4) The two cost lines dropped from the stock lead's notes were meant (the 80-line limit; the figures stay in `docs/study-results/2026-12-07-small-trade-cost.md` and `2026-12-07-cost-by-trade-size.md`). Round 25 is closed.
- **Round 23's review** (`docs/board/2026-12-09-2.1-round-23.md`): its five calls are decided in `docs/plans/2026-12-09-round-27.md`; three are built there (limits for the minute-bar and labels steps, a stop after repeated cut-offs, an honest labels line), two are left as nits. Check the recorder log after the first 22:00 run on the new code: the price lines now carry `cut_off=`, `wall=` and `cpu=`.
- Nits: `bench_round.py --rerun` without `--cap-from` judges reruns as new rows silently; `study_cost_by_size.py` loads the hold-out before cutting (no hold-out number reaches its output).
- **The option-chain step in New York summer time** (round 30 Task 1.2, 2026-12-13): the step reads about 22:05-22:20 Hong Kong time, before the New York open in winter time but after it (10:05 New York) from 14 March 2027. Before 14 March 2027 the stock lead decides whether the step moves earlier for summer; `marketState` in `spot_source` marks each row meanwhile.
- **Explained: the stray `minute bars: ERROR TypeError` line of 2026-12-11 16:59** (round 30 Task 1.2): it and two lines of 2026-12-13 (20:06, 20:07) came from the recorder tests, whose cut-off step threads wrote to the real log after the test ended. Fixed in `tests/test_record_minutes.py`; the stray lines stay in the log (data is not deleted).
- **The analyst rating source may have stopped** (the stock lead, 2026-12-13, counts read from the store): the newest rating stamp across 101 stocks is 2026-11-12, a month before the first load of 8 Dec, and the first nightly read (13 Dec, `asked=101 answered=101 rows_added=0 marked_gone=0 wall=99s`) added nothing in five days. Either Yahoo's feed lags about a month or it froze in November (not checked which). The stock lead reads `rows_added` each week: if it is still 0 on 2027-01-10, the feed counts as frozen and a worker removes the step; if rows arrive, the gap between `stamp` and `first_read` is the feed's delay, and any rating signal must trade from `first_read`, not from the stamp.
- **First night of the option-chain store** (the stock lead, 2026-12-13): `option chains: asked=101 answered=101 no_answer=0 rows_added=198 wall=327s`; 198 rows, 101 stocks, market state CLOSED (a Sunday in New York); implied volatility present in 194 to 197 of 198 rows. These rows were written before round 31's fix (fa78f29, 22:19), so a missing bid, ask or `contracts` may be 0 in them.
- **Round 30's review** (`docs/board/2026-12-13-2.1-round-30.md`), six calls by the stock lead, 2026-12-13: (1) a step cut off at its limit keeps running in its thread until the run exits: accepted; a stop flag is built only if a night's log shows `option chains: stopped at the time limit` or the same for ratings. (2) No lock across processes on the two stores: accepted; the plan's rule stands that nobody loads by hand into the main checkout's stores during the 22:00 run. (3) `contracts` 0 for missing open interest and bid 0 for "no bid": fixed in round 31 (`docs/plans/2026-12-13-round-31.md`); a missing figure is empty. (4) The rating step marks `gone_on` on stored rows: accepted; that mark is round 22's design, and the rule "stored rows are never changed" means the source's fields. (5) ERROR lines keep the exception text: accepted; both steps read watchlist stocks only, never a holding, and the text is what makes a fault readable from the log. (6) The minute-bars line logs failed symbols, holdings included: fixed in round 31; the line keeps the count only.
