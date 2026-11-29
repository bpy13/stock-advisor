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
- Yahoo news returns nothing in the watcher (found in Task 5.2b, 2026-11-17). Every symbol
  logs "Yahoo news for X failed (YFDataException)", so each poll fetches "yahoo 0". First day
  in `watcher_log.txt` (which starts 28 Oct): 3 Nov, with 7,592 YFDataException; then 10,895
  (4 Nov), 11,740 (5 Nov), 12,629 (6 Nov), 18,648 (7 Nov), 19,297 (8 Nov), 15,025 (9 Nov),
  10,419 (10 Nov), plus 400 to 960 IncompleteRead a day. Before 3 Nov: a few timeouts and
  HTTP errors a day only. Still failing after the 17 Nov restart. Each symbol waits about
  2.6 s, so a poll takes about 2.5 minutes instead of 60 s (about 1.5 minutes extra).
  Code fixed by Task 5.2c (slot 2, 2026-11-17; the adapter calls Search only). The live
  watcher check waits for slot 1 after the next watcher restart.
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

- Events (Task 3.3): 19% of events are high impact on the live sample, mostly lone headlines
  with strong tone; financial_crisis is over-assigned. Alerts still filter on a predicted move
  of at least 1.5%; tighten the rule with the `market_moving` hook once the backtest shows
  which categories move prices. Syndicated GDELT copies inflate source counts. `events.py`
  runs its own SQL; store methods to add later: event_members, pending query, event-context
  query, batch save.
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
  last-error column after the first full pass. `fetch_high_impact_bodies` has no retry cap.
- CPU is shared with other projects' long jobs (hk-estate backfill, holdem benchmark), so
  FinBERT scoring of the backfill runs slower than the measured 24 headlines/s.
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
  `store.set_category`, not `update_scores`, which resets high_impact).

## Later

- NYT business/world RSS feeds need no key and could join the RSS adapter. (Top Stories is
  now Task 1.12.)
- "Public attention" signal from the NYT Most Popular API: when a market story reaches
  most-viewed, ordinary investors have caught on. No history in the API, so it must be
  recorded for months before it can be backtested.

## Carried over from the pinned session (2026-11-26, Task R1)
- Brian's 2026-11-17 request "strategies should include market position data" has no plan task yet. Data in hand: SFC short positions and insider trades. Question for Brian is in `docs/inbox.md` (which kind of position data).
- Tauric Research (Brian, 2026-11-17: "look up tauric research and see if there is anything we can adopt"). The session found TradingAgents (Apache-2.0) and proposed four items, none approved or built: (1) a Reddit source (its terms for the free API not yet checked; StockTwits terms unchecked); (2) a bull-versus-bear LLM explainer beside our number signal, which keeps the number signal as the decision; (3) its backtest scoring, grouping calls by type against the index; (4) FRED economic data, which would suit a whole-market trend input. Not adopted on purpose: using its LLM output as the signal (answers differ run to run) and backtesting an LLM on past dates (it may know the outcome).
- Social-media idea testing (Brian, 2026-11-17): the research-inbox route covers shared posts as news. Still unbuilt: turning a post into a testable rule (the session proposed the Claude API drafting it, about US$0.01 to 0.05 an idea, with Brian approving each rule before the backtest) and running it through the existing validation code. Built 2026-11-29 (requests Task R7, `ideas_cli`); approval is a command on the PC, not a Telegram reply.
- The 2026-10-29 design questions (which factors, severity grading, Claude for severity) were answered on 2026-10-29 and 2026-10-30; nothing else was left open in that session.
