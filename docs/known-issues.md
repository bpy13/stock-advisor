# Known issues

Limits and traps we live with. A bug that will be fixed goes in `open-items.md` instead.

## Data limits

- **Date-only precision.** Wikipedia Current events and old EDGAR filings carry a date, not a
  time. They are stored with `time_precision="day"` and used only for the 1-day and longer
  horizons, never for minute or hour reactions.
- **Yahoo intraday depth.** 1-minute bars reach back about 30 days (7 days per request) and
  60-minute bars about 730 days. Older events get daily reactions only. The nightly recorder
  (`record_minutes.py`) builds our own minute history from the day it starts running.
- **2828.HK has a short history.** Yahoo has daily prices only from 2024-04-24, so its backtest
  sample is small.
- **GDELT.** It starts around 2017 and returns 429 under bursts, then locks the caller out for a
  minute or more. The backfill waits longer between calls, and only one GDELT caller may run at a
  time. Its `seendate` is a crawl-batch stamp, not the article's time: on 2026-10-28 the newest
  250 articles over 72 hours carried only 3 distinct stamps, and the index added nothing for
  about 23 hours. Minute-level reactions are not meaningful for GDELT items. GDELT items
  therefore use `time_precision="batch"` and get no 1m, 5m or 15m horizons (1h and up stay).
- **Guardian and NYT daily caps.** Both APIs allow 500 calls a day; we stop at 480. The full
  Guardian archive (from 1990) takes about a week of daily runs and the NYT archive about a day.
  The daily backfill task resumes where the last run stopped.
- **`yfinance` `Ticker.news` is broken.** Yahoo's endpoint answers 404. Since 3 Nov 2026 the
  404 page says "Will be right back", so yfinance 1.7.0 raises YFDataException instead of
  returning nothing. The Yahoo adapter therefore calls `yf.Search` only. Yahoo news was empty
  from 3 to 17 Nov 2026 (Task 5.2c). Re-check after a yfinance upgrade.
- **Yahoo Search finds no Hong Kong headlines.** Search returns 0 stories for Hong Kong tickers
  (checked 2026-11-17: 0700.HK, 0005.HK, 9988.HK, 2800.HK, 3033.HK), but 18 to 20 for US stocks,
  US funds and the two indexes. Hong Kong holdings get Yahoo news only through stories filed
  under ^HSI.
- **Per-page download errors.** Some adapters log and skip a failed page, so history can have
  small gaps. The status file shows the last error per source.

## Price store and analyzer limits

- **Futu quota.** The lowest tier allows history for 100 different stocks in a rolling period
  (the account showed 300; 89 used for the Hong Kong list). `get_history_kl_quota` is checked
  first and an empty quota stops the walk. Requests are limited to 60 per 30 seconds. Futu serves
  Hong Kong only; daily bars start 2006-10-31 and hourly bars 2018-11-06. It labels hourly bars by
  end time, which the code maps to the start. OpenD must be open and logged in; without it Futu
  reports "Futu OpenD is not running" and the run goes on. `netstat` does not show OpenD's port:
  test with `futu.OpenQuoteContext`.
- **Alpaca feed.** The free key gets the `sip` feed (no fallback to `iex` was needed). Hourly
  bars are built from 30-minute bars; a first full load takes about 3 hours, later refreshes
  fetch only a week back. US stocks and funds only, first bar 2016-01-04. Share classes use
  Alpaca's `BRK.B`, mapped from Yahoo's `BRK-B`.
- **Yahoo hourly.** Depth about 725 days (it refuses 730). Hong Kong hourly bars start at :30 all
  day, so about half miss the canonical :00 grid and are dropped; Futu is preferred for Hong Kong
  hourly because of this. Yahoo's closes also differ from Futu's by more than 0.5% on 57,696 of
  339,041 Hong Kong daily bars (the sources adjust differently), so a history never mixes sources.
- **Typhoon days** are not in the trading calendar; they appear as a `gap_before` flag.
- **Flags come from raw bars.** A split marks `big_move` on adjusted reads too, and hourly bars
  are never split-adjusted.
- **Returns cover invested holdings only.** The trade file records no cash and no dividends, so
  dividends count as reinvested and deposits have no timing in the without-timing return. A
  holding with no price is valued at cost and listed as unpriced.
- **Index membership.** The watchlist holds today's Hang Seng Index and S&P 100 members, which
  flatters past results. The Hang Seng table lists 85 members although its text says 88.
- **Portfolio report time.** About 56 seconds on the real portfolio (measured 2026-11-11); the
  dashboard caches it for an hour.

## Sources we skipped

- **Google News RSS.** Its robots.txt has `Disallow: /` for every crawler.
- **HKEXnews.** The HKEX Terms of Use (section 5) forbid scripted access and data mining. So
  Hong Kong company filings are not collected, and HK company news comes only from Yahoo and
  RSS feeds. Written permission from HKEX would reopen this.
- **SCMP and Investing.com RSS.** Removed 2026-11-17: SCMP's terms ban crawlers; Investing.com
  blocks scripts and bans storing its data. Stored stories are kept.
- **Census and Statistics Department.** No RSS feed exists; it offers a JSON statistics API only.
- Paywalled articles are never fetched. Sites whose terms forbid scraping are skipped.

## Linker and labeller (Tasks 5.2, 7.1, 7.3)
- **Linking is name matching, not understanding.** `config/aliases.csv` decides. Common words are `weak` aliases that need a cue word ("Apple shares"), one- and two-letter tickers link only as "$LOW" or "NYSE: LOW", and an alias followed by "Building" or "大廈" is an address. A company missing from the file links only by a drafted ticker alias, so its stories are dropped. A dropped story is never labelled and never severe.
- **Labels are Claude Haiku 5.5 judgements.** About a quarter of the 200-story sample was called not relevant (48 of 200; report `docs/study-results/label-sample.md`). The model sees only the title, summary and linked names.
- **The labeller's ceiling.** `LABEL_MONTHLY_CEILING_USD` (default US$10, read from `.env` at start) caps each UTC month's Claude spend, summed from `labels.cost_usd`. At the ceiling the watcher logs "labelling stopped" once a month and goes on collecting and linking; new stories then stay unlabelled and not severe until the next month. A missing API key turns labelling off for that run of the watcher. Changing `PROMPT_VERSION` labels every story again under the new version (history: US$6.72 quoted, US$7.04 real, batch).
- **Cost measured.** Sample: US$0.000098 a story. History: 136,818 of 137,582 linked stories labelled for US$7.04 (job 855), 0 errors.
- **`event_items`** holds the 8-K item numbers only for 2004-08-23 onward; older filings carry free-text names in the title.

## Sources added in milestone 2 (terms read)
- **EDGAR 8-Ks and Form 4** (sec.gov, public): User-Agent "stock_advisor <email>" from `SEC_CONTACT_EMAIL`, 0.15 s between requests (SEC limit 10 a second). Without the email the adapter logs one warning and returns nothing. 100 of 101 US watchlist tickers had a CIK on 2026-11-13; the log lists the one without.
- **Form 4 history** loads from the SEC insider data sets (2006 onward); the quarters after 2026 Q1 returned 404 when loaded. The 10b5-1 flag exists only for filings from April 2023 (older rows hold NULL). The live day (`scripts/load_insider.py --day`) is **not** wired into the watcher or the 02:00 backfill; run it by hand.
- **Short selling.** SFC weekly files are loaded (section above). FINRA is not loaded (terms).
- **Hong Kong and China feeds** (terms read 2026-11-17, details in the `rss_feeds.py` header): news.gov.hk Finance (personal use, credit), SFC press releases and circulars (personal use), CNA Finance and Cross-Strait (personal non-commercial use, headline, lead and link only; its robots.txt says `ai-train=no`, so stories must never train a model). Chinese feeds are stored as published; Simplified is not converted. Rejected feeds and reasons are in the file's comment. HKEXnews stays out.
- **research_inbox.** Brian's shares tagged `stock`, read from a local file (nothing is fetched). Stored once, linked and labelled like any story, never scored, clustered, put in the digest or sent to Telegram. Three guards (end-of-run review, 2026-12-05): the watcher's and the backfill's unscored queries skip the source, and a share can never make an event severe (`SEVERE_EVENT_SQL`, `severe_event_ids`). The 5 shares stored before 2026-12-05 were scored and clustered by the backfill run that started 2 Dec on older code; their `scores.event_id` is to be cleared once that run ends (it would re-cluster them while it runs).

## Approximations in the model

- **Reaction start.** An event outside trading hours starts at the next session's open. The 60m
  bars are hourly, so the 1h and 4h points are approximate. For daily data the cutoff between
  "before the close" and "after the close" is approximate.
- **Category thresholds are untuned.** The strong (0.50) and minimum (0.30) match thresholds and
  the seed phrases were set on a small sample. Some borderline headlines land in the wrong
  category.
- **Severe events are rare.** Since Task 8.2 an event is severe only when a member story has a
  Claude label "relevant" with severity 3 (the old FinBERT tone and source-count flag is gone).
  Stories that are not linked to a holding or driver are never labelled, so their events are
  never severe. Checked 2026-12-05: 13 severe events of 7,722 in 7 days (the old flag marked
  974). Alerts, the 11:00 digest's market lines and article-body fetches follow this rule.
- **The first severe-event lookup is slow on a cold disk.** `NewsStore.severe_event_ids` took
  24 s on the first run after a while and 0.3 s once the 6 GB `news.db` pages were cached.
- **Snapshots from before Task 8.2 have no `severe` column.** `load_snapshot` then treats every
  event as not severe until the 02:00 backfill writes a new snapshot.
- **Syndicated copies** of one wire story inflate the source count of an event.
- **Small effects.** Most news is priced in within seconds, so many predictions will stay
  `unproven`. That is the honest result, not a bug.

## Running it

- **No user-folder path in `service.json` (round 25 Task 1.2b, 2026-12-09).** The service
  tool expands only `{root}`, so the two wrapper scripts find the env's python themselves
  under `$env:USERPROFILE` when `-Python` is not given. Scheduled tasks registered before
  this still pass the old `-Python` path; that keeps working until `svc.ps1 install` runs again.

- **Task Scheduler restart.** Its "restart on failure" only covers a failed launch, not a crash
  while running. `scripts/run_watcher.ps1` loops and restarts the watcher after 60 s on a
  non-zero exit code. A clean exit (code 0) ends the loop.
- **Memory guard.** The watcher exits above 8 GB of private memory and the dashboard above
  10 GB, with exit code 86 and an ERROR line in its log; the wrapper script restarts it. A
  warning appears at 75%. Override with `STOCK_ADVISOR_WATCHER_MEMORY_GB` and
  `STOCK_ADVISOR_DASHBOARD_MEMORY_GB`. Raise the limits if the news store roughly doubles: the
  event library grows with it (measured 2026-10-29 on ~467k events: ~2.7 GB after a refresh,
  peak 3.3 GB during one, 4.4 GB after analyzing 10 events). A guard exit loses work in
  progress, so repeated code-86 restarts mean a real leak or limits that are too low.
- **Where the watcher's memory went (Task R29, 2026-12-09).** It held 4.7 GB with no leak.
  OpenBLAS (numpy's and scipy's copies) and torch's OpenMP set aside buffers per logical CPU:
  1.1 GB on this 20-CPU PC. `run_watcher.ps1` now sets 4 threads: imports and both scoring
  models then take 1.2 GB instead of 2.3 GB. The event model (1.84M events, reactions, daily
  prices) adds about 2.5 GB at its peak. Dropping it frees every Python object, yet Windows
  keeps about 1.3 GB committed. So the watcher now analyzes new severe events in a child
  process (`NewsAnalyzer.analyze_in_child`), about 30 s per batch; the child gives it all back.
  A watcher started by hand without the wrapper still gets the 20-thread buffers.
  `service.json` restarts the watcher's process tree above `restartAboveGB` (6). The tree
  includes the analysis child, so for about 30 s it reaches up to about 5 GB; a limit of 4
  would kill it mid-analysis and lose that alert.
- **The watcher logs its memory each cycle (round 26 Task 1.2).** Each `cycle:` line ends with
  `memory <MB> MB (<change since the last cycle>)`, the process's private memory (not the
  analysis child's). A WARNING "memory grew 10 cycles in a row by more than 20 MB each" means
  steady growth; compare with the flat 1.5 GB of a healthy watcher. On a non-Windows PC the
  line reads `memory n/a`.
- **reactions.parquet is now compact; an old one is converted on the next backtest run.** The
  old file held a row for every event, target and horizon (119M rows on 2026-10-29, ~0.1% with
  a return). Now `reactions.parquet` keeps only rows with a return, and the sidecar
  `reactions_tried.parquet` lists every (event_id, target) pair already built, so empty pairs
  are not rebuilt. `news_backtest_cli` builds one target at a time and rewrites both files
  through temp files; it converts an old file in one streamed pass (never loaded whole).
  Until the old file is converted, never load it with `pd.read_parquet` (15+ GB);
  `analysis.read_reactions` streams either format and keeps only known rows of its targets.
  The run reads the tried file for the pairs it needs and holds the known rows in memory.
- **The watcher only runs while you are logged in.** It starts at login and stops at logout.
- **SQLite still has one writer.** `news.db` uses WAL mode, so readers no longer block on the
  backfill's writes. Two writers still take turns: a writer waits up to 30 s for the lock, so
  a long write can make another writer fail with "database is locked". WAL adds `news.db-wal`
  and `news.db-shm` files beside the database. See `architecture.md`.
- **A reader held open pins the WAL.** While any connection keeps a read open, `news.db-wal`
  cannot restart and grows with every write (13 GB on 2026-12-08, over the 55-hour backfill run).
  `NewsStore` sets `journal_size_limit` (64 MB) so the file shrinks back at the next restart, and
  the watcher logs a warning naming `news.db-wal` above about 1 GB. A checkpoint alone never
  shrinks the file. Keep reads short; never leave a cursor half-read on a long-lived connection.
  Details: `docs/research/2026-12-08-news-db-wal.md`.
- **A cold `news_cli --collect`** can wait many minutes on GDELT rate-limit pauses. Watch mode
  runs GDELT on a side thread, so it does not stall.
- **HK holdings and EDGAR.** HK companies do not file 8-Ks, so HK holdings are not passed to
  EDGAR.
- **Console encoding.** Under `conda run` in Windows PowerShell 5.1, characters such as the
  warning sign can print as garbage. Running python directly prints them correctly.

## Short-selling files (Task 6.3, read 2026-11-17)
- **FINRA short-volume and short-interest files are not loaded.** FINRA's terms of use
  (finra.org/terms-of-use, restrictions d, e, g) forbid scraping tools and robots, bulk
  copying, and building a database from the site without written consent. The files on
  cdn.finra.org open in a browser, but the 2026-10-27 rule (skip sources whose terms forbid
  scripted access) keeps them out. The US half of the short-selling signal is therefore empty
  until Brian asks FINRA for consent or names another source.
- **SFC weekly short positions load into `short_selling` (source `sfc_short`).** Files go back
  to 2012-08-31 (740 listed on 2026-11-17). The SFC publishes on Fridays, but some weeks come
  on another day (24 Dec 2025 was a Wednesday), so the adapter reads the listing page and each
  row's own Date column. Only watchlist and holding stocks are stored. The fetch runs at the
  start of the 02:00 backfill; the first run takes the whole history (about 12 minutes at one
  request a second).

## Market-position data (Task R4, 2026-11-26)
- **HKEX stock-option open interest is not collected.** HKEX's website terms of use (read 2026-11-26) forbid "programmatic, scripted or other mechanical means" and robots, scrapers and databases built from the site. The inbox holds the question (skip, manual download, or ask HKEX).
- **CFTC Commitments of Traders loads into `cot_positions`** (source `stock_advisor/news/sources/cftc_cot.py`, run at the start of the 02:00 backfill). First live run on 2026-11-26: 6,835 rows; the weekly reports start 1986-01-15 (`CL=F`, `^TNX`), 1997-09-16 (`^GSPC`) and 1999-06-22 (`^NDX`); latest week 2026-11-17. The report date is a Tuesday; the CFTC publishes on Friday. The run asks only for weeks newer than the newest stored.

## Claude web search tool (Task R17 sample, 2026-12-05)
- **Cost is tokens, not searches.** With `web_search_20260209` the tool filters pages on Anthropic's side and bills what it read as input tokens: 37,000 to 55,000 per question in a 4-question sample, so US$0.11 to 0.16 a question on Sonnet 5.5 against US$0.01 to 0.05 for the searches themselves (US$10 per 1,000). Use Haiku 5.5 and `max_uses` of 3 or less for anything that runs often.
- **Page times are rarely stated.** Three of four answers could not give a publication time; stamp a search result with the tool's own clock. Hong Kong company news came back empty, as with Yahoo Search.
- The sample script is not in the repo (it read the key from `.env`); the figures are in the proposal `docs/proposals/2026-12-05-main-module-and-experiments.md`, section 6.2.
- **Triggered search (Task 3.6, `news/search.py`).** Haiku 5.5 accepts `web_search_20260209`. First real call (2026-12-06, a severity-3 Nvidia story): 34,019 input tokens, 880 output, 2 searches, US$0.024, one claim with three cited links. Triggers need `items.fetched_at`, which the watcher writes only after its restart onto Task 3.1 code (Task 3.5); until then no trigger exists. A severity-3 story counts only if published within a day of the 2-hour lookback, so a backfill never fires searches about old news. The ceiling is checked before each call, so the month can end one call (a few cents) above it. Tests cannot build a real client (`tests/conftest.py`).

## Bench statistics sources (Task 1.2, 2026-12-05)
- **The probabilistic Sharpe ratio test uses a second source.** Bailey and Lopez de Prado's 2012 PSR paper did not open (research section 9). `tests/test_bench_stats.py` checks PSR against the 2014 deflated Sharpe paper's example (0.9004 at benchmark 0.1132 per day), plus the normal-returns closed form.
- **The DSR example's inputs are a reconstruction.** The 2014 paper's parameter list did not extract; the inputs (yearly Sharpe 2.5, T 1,250, skew -3, kurtosis 10, variance 0.5) reproduce all three of its stated outcomes (0.90 at N 100, 0.9505 at N 46, 95% at N 88 with normal returns).
- **Benjamini-Yekutieli has no worked BY number in a source read.** The test uses the Benjamini-Hochberg 1995 list of 15 p-values (BH rejects 4, the paper's count), the BY count of 3 worked by hand, and statsmodels `fdr_by` as the cross-check.
- **One PBO draw on pure noise varies widely** (0.23 to 0.88 over six seeds, 20 variants, 16 blocks): the splits share blocks. Judge the noise case on the mean of many draws, not on one.

## Learned in the pinned session (carried over 2026-11-26, Task R1)
- **Restarting a live service.** A worker's command to stop a process is refused by Claude Code's safety check, so Brian types it. The watcher and the dashboard each restart themselves about 60 s after the stop (wrapper script, then scheduled task). Each reads `.env` only at start, so a new key or token needs a restart. (2026-10-28, 2026-11-11)
- **Check a service with the real client, not `netstat`.** Futu OpenD at 127.0.0.1:11111 shows as owned by its process with a blank state, not "Listen". The proof is `futu.OpenQuoteContext("127.0.0.1", 11111).get_global_state()` returning ret 0 and `qot_logined` true. (2026-11-12)
- **Memory shown by Windows is mostly reserved, not used.** On 2026-10-28 the backtest (8.9 GB), watcher (4.7 GB) and backfill (2.5 GB) had only 12 to 18% of that in RAM. Compare `PrivateMemorySize64` with the working set before calling something a leak. A stuck Game Bar recording service had added to the memory load; Brian turned recording off and restarted the PC.
- **Dukascopy** (free datafeed) holds hourly Hang Seng bars from about 2011 to 2014, an index CFD that follows the real index closely. It answered 503 after about 20 requests. Not built: Futu and Alpaca cover hourly history. (2026-10-29)
- **Telegram setup.** The bot token never goes in chat. Telegram passes only messages sent to the bot itself and keeps them for 24 hours; `--setup` reads them without clearing them. A "hi" sent to another bot does not count. The bot works and alerts are on since 2026-10-28; the first real alert waits on a proven model.
- **Instagram cannot be read by script.** Meta's terms forbid it; the hashtag search needs a Business account, a Facebook Page and App Review, and allows 30 hashtags a week. Composio's Instagram tools act on one's own account only. Saved reels are not available to any app; a reel shared by DM arrives as an `ig_reel` attachment (per Meta docs, untested). Not built: research-inbox is the route (decisions, 2026-11-26).
- Shared-idea review test (Task R7a, `review_tone.py`): the queue job streams each Amazon Reviews 2023 category (Clothing is about 46 GB with its product file, roughly 1.5 hours) and saves only the product map midway; a job stopped during the review pass starts that pass again. Brands whose ticker no longer trades or has no SEC revenue are skipped and named in the log.

## Signal table (Task 2.1, 2026-12-05)
- **`short_pct_issued` is empty.** The store holds no dated issued-share counts, and today's count on old rows would be lookahead. The column fills only from an optional `data/bench/issued_shares.csv` (symbol,date,shares). The round 1 short-position test must say it used `short_position` (shares) or `short_value`.
- **Publication days are inferred.** SFC rows are dated position date + 5 days (kept at most 14 days); CFTC rows Tuesday + 3 days (the Friday release, at most 21 days); insiders by filing date. The store keeps no fetch time.
- **The table reads `STOCK_DATA_ROOT`** (default: the checkout's `data/`). A worker checkout has no data, so set it to the main checkout's `data` folder.
- The refresh log is UTF-16; read it with that encoding.

## Candidate check (Task 3.4, 2026-12-06)
- **Assumed readings (orchestrator's call, Brian may change them).** The claim's direction is the sign of the raising story's FinBERT tone; with no tone, only volume can add weight. An unlabelled story decides nothing while the window is open; if the window (to the next close) ends with no labelled confirmation, it confirms by symbol match only (`match_only = 1`).
- **Weight waits for bars.** Hourly bars reach the store only with the 22:00 refresh, so `move_weight` and `late` are filled a day or so after the window closes (`weighed_at` NULL until then; after 7 days the check weighs with what there is). Hong Kong hourly bars stop while Futu OpenD is down: such candidates get no weight.
- **First open after the update reads the whole items table once.** `NewsStore` builds the partial index `idx_items_fetched` (stories with a `fetched_at`); on the 6 GB store that takes a while at the watcher restart (Task 3.5). Without it, the candidate queries by `fetched_at` scanned the table every cycle.

## Gate runner (Task 1.4, 2026-12-06)
- **The moomoo stock-loan rate is assumed.** Futu's fee page (https://www.futuhk.com/en/support/topic2_417, read 2026-12-06) gives the formula (market value x rate x days / 365, or 360 for USD) but says the rate "varies for different stocks"; it shows only in the app at order time. `fees.MOOMOO_STOCK_LOAN_RATE` is 3% a year (orchestrator's call; Brian may change it). The gate 3 long-short row says "assumed", and a second row repeats the result at the cash margin rates (6.8% HK, 4.8% US) as an upper bound.
- **The default cost dominates short horizons.** Gate 3 charges the dearer broker on the smallest real trade (HK$10,000 / US$1,300: Hang Seng Bank's HK$100 or US$15 minimum), about 2.2% a round trip, on turnover. On the synthetic table a planted 5-day signal needs a rank correlation near 0.8 to pass gate 4's double-cost check, and no 1-day planted signal below 0.8 passed gate 3. Task 1.5's "IC about 0.05 passes all five gates" cannot hold at this cost; the plan's default (or the turnover model) is the lever, not the statistics.
- **Gate tests are slow-ish:** `tests/test_bench_gates.py` takes about 45 s (each gate run loops over periods for three top fractions and 15 splits).

## Bench proof (Task 1.5, 2026-12-06)
- **The planted edge in the proof is persistent.** `tests/test_bench_proof.py` plants a fixed drift per stock; the signal is that drift plus noise drawn once per stock (IC about 0.05, almost no turnover). A forward-return-plus-fresh-noise signal at IC 0.05 stops at gate 3 at the default cost (orchestrator's call; the case stays in the test and in `docs/study-results/bench-proof.md`).
- **`tests/test_bench_proof.py` is the slowest test file:** about 2 minutes on an idle PC, 4.5 minutes beside other jobs (building the 200-stock, 15-year table is about 12 to 50 s; 20 null event studies about 70 s under load). `stats.rank_ic` loops per date; the 100-seed check uses a vectorised copy checked against it.

## Round 1 signals (Task 4.1, 2026-12-06)
- **The 8-K history is thin.** The news store holds about 3,600 EDGAR rows since 1994 (about 140 a year for 118 US stocks), so `filing_8k` marks only 1,419 table rows (504 with item 2.02). Item numbers before 2004-08-23 are missing; those filings count as "any" only.
- **`cftc_positioning` cannot run through the rank gates as is.** It scores only ^GSPC and ^NDX rows (`Signal.time_series`); the gate runner's rank IC needs at least 5 stocks a date, so every period comes out empty.
- **Short-position variants use shares, not share of issued shares** (`short_pct_issued` is empty): days of volume to cover, and the 4-week change.

## Round 1 job (Task 4.2a, 2026-12-06)
- **The daily table holds index rows (market `OTHER`, from 1927).** The gate runner has costs for HK and US only (`gates.DEFAULT_TRADE`), so a run on the whole table fails on them; `scripts/bench_round.py` keeps HK and US stocks only.
- **`run_gates` names its report `<date>-<signal>.md`,** so a second variant or horizon of the same signal overwrites the first. `bench_round.py` gives each run its own folder (`runs/<ledger id>`) and joins the reports into one file per signal.
- **The round is slow even when cut:** the 10-symbol dry run (`--symbols 10 --dry-run`) took about 10 minutes, 4 of them loading the table, adding the 8-K column and working out the gate-2 t-stats. A dry run drops the hold-out rows so it can never open the hold-out.

## Market news event study (Task 4.3a, 2026-12-06)
- **Ranged event reads must walk the time index.** SQLite's own plan for events joined to scores scans all of `scores` (6 GB with embeddings): a one-month read ran over 10 minutes. `news_events.load_events` forces `INDEXED BY idx_events_time` when a date range is given (one month: 3 to 11 s); the full run keeps the scan.
- **Daily index bars start 1999.** `calendars` builds its calendars from 1999-01-01, so session open times, and therefore events, before 1999 are not tested.
- **Hourly rows are exploratory only** (orchestrator's call, 2026-12-06): Yahoo's 60m index bars start December 2024, after `HOLDOUT_START`, so those rows cannot pass and do not open the daily hold-out.
- **Market-level tests have a weak baseline.** News happens nearly every day, so the 250-day estimation window holds other event days too; a kind that covers most days measures little.
- Event study (bench/news_events, job 899): event kinds that cover nearly every daily bar (all categories, tones, 1 source) all show the same CAR and t, about -0.0005 and -5 on ^HSI 1d, and pass gate 2 by the rule. The test cannot tell such a kind from any day; require kinds with events on well under half the bars, or compare against non-event days, before trusting a pass (Task 4.3b, 2026-12-06).

## Round 1 summary (Task 4.4, 2026-12-06)
- **`ideas_cli suggest` needs the API key.** A worker checkout has no `.env`, so the call fails there; run it in the project folder (slot 1). The research-inbox path from a worktree was fixed by requests Task R25.
- **Gate 3 printed "Sharpe n/a" for four rows that cleared gate 2** (L0007, L0011, L0012, L0013; job 895). Cause (requests Task R26): the price store holds opens of 0 for 2800.HK on 19 days in 2009, so `fwd_1d`/`fwd_5d` were inf (entry at 0) or -100% (exit at 0); one inf period made the Sharpe NaN. `table.price_columns` now gives no forward return at an open of 0 or below. The four rows reran gates 1 to 3 on job 895's table with the fix and all fail gate 3 on costs (ledger notes dated 2026-12-06).
- **`data/bench/table_1d.parquet` was rebuilt on 2026-12-06 (requests Task R27) and holds no inf.** Round 1's other gate 3 rows (12-1 winners, SFC short, 8-K) ran on it with the -100% values; they were not rerun. `hourly_columns` has no zero-open guard; checked 2026-12-06: no hourly bar has an open of 0 or below.
- **No plotting library in `stock_advisor`** (no matplotlib, no kaleido for plotly). Round summary charts are hand-written SVG.

## Pre-release review of the signals bench (Task 5.1, 2026-12-06)
- **Event-study CARs carried minus the mean overnight gap** (fixed). The window runs from an open to a close, but the normal return came from close-to-close returns, which hold the gap. On ^HSI that was about -0.0005 a day: the 19 market news rows that "passed" gate 2 (L0037 to L0156, job 899) show that bias, not news. `event_study` now adds back the estimation window's mean gap. Rerun as job 917 (Task 5.2, 2026-12-06): all 80 daily rows fail, ^HSI 1-day t now -0.73 to 0.48; the 19 passes are gone. Report `docs/study-results/2026-12-06-market-news-events-rerun.md`; the ledger rows carry the correction note, no new try.
- **A bug-fix rerun of the news study needs `--rerun`** (Task 5.2). `news_events run` tests only ledger rows still `planned`; job 915 found all 120 filled and skipped every one. Queue it with `jobq.ps1 add ... -Script scripts\bench_news_job.ps1 -ScriptArgs "-Rerun"`.
- **Date-only news events started the same day's Hong Kong open** (fixed): `news_events.start_bars` now starts an event with no time of day at the first open after its date ends.
- **A resumed round could open a hold-out twice** (fixed): gate 5 now counts the row's own earlier opening.
- **`bench_cli run` on the real table crashed at gate 3** (fixed): it now drops index rows (market OTHER, no fee table) and adds the `filing_8k` column, through `signals.stock_table`, as `scripts/bench_round.py` does. A run that cannot proceed sets its row back to `planned`.
- **The ledger rewrite is atomic** (fixed): `ledger._write_rows` writes `signals.csv.tmp`, then replaces the file.

## Time-series gate runner (round 2 Task 1.2, 2026-12-07)
- **A timing rule has no fitted parameter, so purged splits change nothing.** `timeseries.run_timeseries_gates` tests "in while the score is above 0" as given; the purged cross-validation of `gates.purged_portfolio` fits a top fraction, and a rule with nothing to fit leaves every period out of sample unchanged. The excess series is used as it is (fable's call; the docstring says so).
- **Two near-equal variants fail the overfitting check by design.** The probability of backtest overfitting ranks the variants; two variants with the same edge are a coin flip, so PBO sits near 0.5 and gate 4 fails. The proof uses hit rates 0.9 and 0.6 (PBO 0.017); hit rates 0.9 and 0.8 gave 0.62. A real signal's variants should differ in kind, not only in a small parameter.
- **A rule that knows each period's sign still fails double cost.** On random-walk indices a planted rule right 90% of the time per 5-day period switches about half the periods and pays about 1.15% a switch: mean excess 0.14%/period at the default cost, -0.50% at double. Only a rule that stays put for many periods (regimes) can pass; `tests/test_bench_timeseries.py` plants regimes for that reason.

## Round 2 job (round 2 Task 3.1a, 2026-12-07)
- **^GSPC, ^NDX and ^HSI are stored with market US and HK, not `OTHER`.** Only ^TNX, CL=F and the currency rows are `OTHER`. Keeping markets HK and US therefore kept the three indices, and round 1 ranked them among the stocks (3 of about 211 symbols; round 1 is not rerun). `bench_round.py` now drops `signals.INDEX_SYMBOLS` from the ranked table and gives those rows to time-series signals only; funds (SPY, QQQ, 2800.HK) stay ranked.
- **A queue snapshot holds no `data/`.** `bench_round_job.ps1` runs the snapshot's code and passes `--table` and `--news-db` from the project folder; the ledger it copies is the snapshot's committed one.
- **In a 10-stock dry run the `filing_8k` rows are skipped** ("fewer than 3 periods with a rank IC"): 8-K scores cover US stocks only, and 5 US stocks are too few to rank. The full run has enough.
- The round 2 dry run (`--symbols 10 --dry-run`, 27 rows) took 1 min 41 s.

## Round 3 fixes (round 3 Task 1.1, 2026-12-07)
- **News labels made in 2026 may carry hindsight** (a 2008 story marked severe by a model that knows what followed); no code can remove it.
  Rule (round 3, decision 3): a news row that clears gate 2 on history goes on only if it also clears gate 2 on stories labelled within 7 days of publication.
- **A per-stock tone row starts at the first open after the session's last story** (`signals` column `news_last`), not the open after the session: 2,246 of 3,565 round 2 tone events (63%) start one session earlier. Move rows keep the open after the session.
- **Index timing rows start at `config.TIMESERIES_START` (1987-01-01)**: `timeseries.covered` drops earlier rows after scoring, so a rule still reads the years before.

## Overfitting check against noise (round 5 Task 1.1, repaired in round 6 Task 1.1, 2026-12-07)
- Gate 4's overfitting check in `bench/gates.py` (`noise_check`) compares the row's own variant against three noise variants: its own scores with the stock columns reordered by one fixed permutation within each market (seeds 0 to 2), returns left in place. The copies trade as often as the signal and pay the same costs. Round 5 redrew the shuffle every period, so noise traded every period and any slow signal passed on costs alone; round 5 also judged the best variant, not the row's own. The old number across the signal's own variants is a second row with no pass mark. This is the stock lead's working default while the inbox card "How should the test bench check that a signal was not picked by luck among its versions?" is open; Brian may change it.
- The time-series runner (`bench/timeseries.py`, `_pbo_row`) still uses the old check across the signal's own variants (a reordering across stocks has no meaning for a single series).
- `vol_250d` and `high_250d` both start at a stock's 200th session (199 daily returns); `beta_250d` needs 200 shared daily returns, so it starts one session later.
## Period floor of round 5 (Task 2.1a, 2026-12-07)
- The gates' own minimum is 12 non-overlapping periods (`gates.MIN_PERIODS`); round 5's floor of 60 lives in `scripts/bench_round.py --min-periods 60` (`bench_round_job.ps1 -MinPeriods 60`). A row under it is `failed` at gate 2, "too few periods", gets no t-stat and stays out of the false-find cap. On the 2026-12-07 table, insider buying at 60 sessions has 37 periods (US Form 4 data from 2006); every other round 5 row has 100 or more.
- Rebuilding `data/bench/table_1d.parquet` (`python -m stock_advisor.bench.table --interval 1d`) takes about 1 minute; loading it in `bench_round.py` (with `signals.stock_table`) takes about 4 minutes before the first log line.
- **Run the rebuild as a queue job when a big job holds CPUs 4 to 19** (round 20 Task 2.1a, 2026-12-08). Run from a worker's background shell beside a 16-thread queue job, the rebuild got about 1 second of CPU a minute and was stopped after 30 minutes unfinished. A 1-thread queue job starts at once. The job script's own path must contain `stock_advisor`: the queue ranks jobs by script path, and a script in a plain temp folder ranks last and waits while hk-games work runs.

## Hourly news study (round 6 Task 1.3, 2026-12-07)
- **Most NYT story times are not real times of day**: of 20,082 NYT stories marked with a time (three news kinds, before 2024-12-01), 65% sit exactly on the hour and 62% at 05:00 UTC, midnight in New York. The store marks them `exact`. Since round 6 Task 2.1a the hourly study (`bench/news_hourly.py`) leaves out every story stamped exactly on the hour. Nearly all such NYT stamps are 1990 to 2008 archive stories, before the hourly bars start, so the rule removed almost no events. `news_hourly plan --dry` prints the share per source.
- The store holds no hourly bars of ^HSI or ^GSPC (Yahoo's 60m history starts late 2024), so the hourly study's benchmark is the mean of the market's other stocks.

## Comparing a new variant with an older ledger row (round 6 review, 2026-12-07)
- **An old ledger row's numbers come from an older table.** Round 6 compared its banded rows with L0012, run on an older `table_1d.parquet` (t 5.29, Sharpe -3.90); on today's table the same unbanded variant gives t 5.91, Sharpe -3.03, and the band's gain was overstated twice over. Rerun the base variant on the same table in the same job before stating a gain.

## Editing files by script (2026-12-07)
- **A PowerShell rewrite can empty a file.** `[IO.File]::WriteAllText(path, $null)` writes 0 bytes without an error; it happened when an `IndexOf` search with a `\n` pattern missed (`signals.py` is CRLF) and the later steps failed. Use the Edit tool; restore with `git checkout -- <file>`.

## Reported earnings from SEC company facts (round 7 Task 1.1, 2026-12-07)
- **Run from the repo root:** `python scripts/load_fundamentals.py` (about 90 s for 104 companies). Each company's document is kept gzipped in `data/cache/fundamentals/facts/`; a rerun makes no request, so delete a file to fetch it again. Output: `data/cache/fundamentals/quarters.parquet`.
- **XBRL starts in 2009.** The first filing dates are from May 2009; quarters of 2007-2009 first appear as comparison figures in later filings, so most of the 520 quarters filed over 120 days after their end are from 2008-2009. Treat those as known only from their filing date.
- **No outlier cleaning.** One company's early filings tag diluted EPS in the wrong scale (values of 500,000 and a derived -1,579,998); the loader keeps the first-filed number as it is. Filter extreme values before use.
- **Derived diluted EPS is approximate.** A quarter derived as the year minus three quarters uses different share counts; derived rows are marked (`eps_derived`, `revenue_derived`).
- **Quarter ends a few days apart are one quarter.** 52/53-week filers report the same quarter with different end dates in different filings; rows within 7 days merge and the first filing wins. A fiscal-year change (one company in 2025) leaves two overlapping quarters.
- **Results surprise (round 7 Task 1.2).** `eps_sue` drops quarterly EPS above 10,000 dollars in size (the wrong-scale filings above); a company with a true EPS that large (Berkshire class A) would lose its EPS score. The same fiscal quarter a year earlier is the quarter ending 350 to 380 days before; a company that changed its fiscal year has no change across the switch.
- **Removed index members have no Yahoo prices, and reused codes lie (round 9 Task 1.3).** Yahoo returned no daily bars for 7 delisted US names (LEH, BSC, ENRNQ, YHOO, TWTR, CELG, ATVI). Hong Kong code 0013.HK (Hutchison Whampoa until 2015) now returns HUTCHMED from 2021-06-30 under the old code. The Alpaca and Futu adapters return nothing for symbols off the watchlist; call their inner `_daily` to probe.
- **Value columns (round 29 Task 1.1).** `eps_ttm` and `book_ps` are in the adjusted close's units: a per-share figure is moved by the splits after its filing date (a day's raw/adjusted close ratio moving over 20%), then by that day's adjusted/raw ratio, so `eps_ttm / close` is the yield the day's buyer saw. A symbol with no raw bars gets neither. Gaps: COST and PEP have 16-week fourth quarters, which the 80-100-day quarter rule drops, so they never have four consecutive quarters; XOM's EPS tag gives only quarters from 2025; Linde's 2017-2018 merger filings carry EPS of -182 and 389, so its `eps_ttm` is wrong from 2019-08-12 to 2020-03-02. Multi-class companies (META, MA, ACN, UPS, CMCSA) tag no plain share count after about 2010; `book_ps` uses the quarter's diluted weighted average for them. AMT tagged two 2020 share counts in thousands; counts over 100 times off the company's median are dropped.
- **Revenue tags changed in 2018 (round 9 Task 1.1).** Companies moved from `Revenues` or `SalesRevenueNet` to `RevenueFromContractWithCustomerExcludingAssessedTax` under the new revenue standard.
  A year-on-year change across that switch may compare two definitions of revenue, so `revenue_sue` around 2018 is noisier; left as it is.
- **Late-filed quarters score nothing (round 9 Task 1.1).** A quarter first filed over 120 days after its end gives no surprise of its own but still serves as a later quarter's year-ago value. On the live quarters on 2026-12-07 the rule removed no score: the older rule (a quarter filed after a later quarter was public is dropped) already removed them.

## Count of tries in the money gate (round 10 Task 1.1, 2026-12-07)
- **Gate 3 now deflates by distinct signal and variant pairs** (`ledger.count_tries()`, 100 on 2026-12-07; one pair at several horizons counts once). This is the stock lead's working default while Brian's inbox card "How many earlier tests should the money test count against a new signal?" is open; his answer may change it.
- **Rows judged before round 10 used 15 tries (signal families).** That count stays as `ledger.count_families()`, which `scripts/study_gate3_by_broker.py` keeps using so its report reproduces; L0245 and L0249 carry dated notes on what the new count gives.

## S&P 500 change list (round 10 Task 1.3, 2026-12-07)
- **Effective dates only.** Neither Wikipedia's "Historical components of the S&P 500" nor `fja05680/sp500` gives the announcement date. An index-change test needs the announcement date to be tradable (the price move comes between announcement and effective date); a later round must find announcement dates or test from the effective date only.
- **The change table moved.** "List of S&P 500 companies" now holds only today's members; the dated changes are on "Historical components of the S&P 500". `scripts/load_index_changes.py` reads that page.
- **2001-2006 rows are one-sided and unpaired.** They come from differences between consecutive `fja05680/sp500` member lists: no reason, no company name, and an addition is not matched to its removal. A ticker change in those lists would show as one removal and one addition on the same date; not checked.
- **Pre-2000 rows are sparse** (10 rows from 1976 to 1999); the list is usable from 2000 on.
- **Tickers are today's style, not always the ticker of the time.** Symbols are normalised as the watchlist writes them (BRK.B -> BRK-B), but an old ticker may now belong to another company; match by date before joining prices.
- **The store sits in the checkout that ran the script** (`data/` is gitignored). A worker's run fills only its worktree; run it in the main checkout for the project's own copy.
- **Delisted US names: Yahoo fails, Alpaca serves, reused tickers mislead both.** The probe of 30 removed S&P 500 names (`docs/study-results/2026-12-07-removed-names-probe.md`): the Yahoo adapter raises TypeError for bought-out or delisted tickers; Alpaca serves them to the removal date. SNDK and STI now return a later company's bars from both, so check a name's first bar date against its index dates.

## S&P 500 members on each date (round 11 Task 1.1, 2026-12-07)
- **Members come from a backward walk.** `index_changes.member_spells()` starts from today's members ("List of S&P 500 companies", not the change-table page) and undoes each change back to 2016-01-04. An error in the change list carries back to every earlier date; a change the walk cannot apply (adding a member, removing a non-member) is skipped and listed in the load's report.
- **Renamed tickers.** A rename listed as a removal and an addition on one date gives two spells, one per ticker. A rename not listed leaves today's ticker standing for the whole history, so its bars must be asked under today's ticker. The 2026-12-07 load found 5 such (SATS/ECHO, CDAY/DAY, FLT/CPAY, RE/EG, UA-C/UA): their old ticker's addition is skipped as impossible, so the new ticker's spell wrongly starts at 2016-01-04. Fixed in round 12 Task 1.1 (next item).
- **Renames the change list misses are settled from two other sources** (round 12 Task 1.1). (1) In the walk: an addition of a non-member goes to the one open member that the members page dates on that day ("Date added"), or that the `fja05680/sp500` lists show arriving that day or on the day the added ticker leaves them. That member's spell starts there, with the old ticker in `earlier_name`. With two or more candidates nothing is guessed. (2) After the walk, `cross_check` compares the walk with the dated lists on the first session of each year; a "list only" ticker that leaves the lists on the date a "walk only" ticker arrives is a settled pair. If the members page dates the new ticker's addition on that date (WRK to SW), a new company kept the slot: two spells. Otherwise the same company changed ticker (FB to META): one spell under today's ticker, `earlier_name` set, dates unchanged.
- **Unsettled mismatches stay** (chains like CBS/VIAC/PARA/PSKY, list dates a few days off, reused tickers such as AA). `load_index_changes.py` prints them as `unsettled_symbols`; most are the same company under two tickers, and the guard already marks the late-starting ones suspect.
- **`earlier_name` holds no date.** The spell runs under today's ticker; the rename date is in the load report's `settled` list only. The universe asks bars under today's ticker, so a stock whose new ticker's bars start at the rename (DAY, BBWI, CTRA, VTRS) stays `suspect` ("late first bar").
- **`Invoke-Native` in a queue job splats a lone argument by character** (python got `C` as its script). Pass at least two arguments, e.g. `Invoke-Native $py '-u' <script>`.

## Universe bars of S&P 500 members (round 11 Task 1.2, 2026-12-07)
- **Each ticker stands alone.** `bench/universe.py` keeps a symbol's bars only inside its membership spells, plus 30 sessions before and 260 after. A symbol is `suspect` and left out when it serves no bars, its first bar lags its first spell by more than 10 sessions, or a spell holds a gap over 30 sessions. A renamed company's old ticker is never stitched to its new one.
- **The 5 early spells of Task 1.1 (ECHO, DAY, CPAY, EG, UA) are kept if the new ticker served bars from 2016.** Alpaca may serve a renamed company's whole history under today's ticker; then the guard cannot see the early start, and the symbol counts as a member before its addition.
- **Suspect symbols are the universe's known hole**: `data/cache/universe/report.json` gives the share of member-sessions they hold per year.
- **The download resumes.** `status.csv` records each answer; a rerun asks only symbols that ended in an error. Delete `status.csv` and `served/` to ask everything again.
- **Scores with a one-year lookback start late on this universe** (round 11 Task 2.1). Bars start 2016-01-04 and 30 sessions before a later addition's spell, so `past_year_winners` and `rule_zscore` score a stock only about a year after it joins: new additions are missing from those rankings in their first year.
- **Alpaca serves flat volume-0 bars for about 260 sessions after a delisting** (SBNY after 2023-03-10; 2,549 bars of 13 symbols). The guard drops volume-0 bars (round 11 review), so a stock that stops trading while held is sold at its last real close.
- **A symbol added again years after its removal** (EQT, FSLR, PCG, DD, DOW) has two blocks of kept bars. `study_survivor_bias.score_table` scores each block alone (split at gaps over 30 sessions), so no lookback reaches across the gap; a re-added stock also waits a year for its 12-month scores.
- **Spin-offs are not adjusted** (Alpaca adjusts splits and dividends only): RTX 2020-04-03 -71%, ARNC -89%, TGNA -78% show as one-day drops that feed reversal and `rule_z` scores (round 11 review; not fixed).
- **A rename the change list misses entirely** (WRK to SW, 2024-07) gave the new ticker a spell from 2016 with another security's bars (round 11 review). Fixed in round 12 Task 1.1: WRK has a spell to 2024-07-08 and SW starts there. WRK's bars were never downloaded, so WRK is `suspect` ("no bars") until a download asks it.
- **The guarded bars hold only 30 sessions before a spell**, so an addition never has a 60-session history in `bars.parquet` (5 of 183 did). `bench/index_events.py` reads its estimation window (scale only) from `served/` instead, volume-0 bars dropped and a gap over 10 sessions left out (stock lead, round 12 Task 1.2); the horizon reads `bars.parquet`.
- **Most removals cannot be tested after the effective date** (round 12 Task 1.2 count): 79 of 189 removals from 2016-01-04 to 2024-11-29 have no bars after removal (bought out or delisted), 11 are suspect; 86 are left for the 5-day row, under the 100-event floor.
- **The stored universe is the in-sample one** (round 12 Task 1.1): it was rebuilt with `load_universe.py --no-download --until 2024-12-01`, so no bar from 2024-12-01 on is in `bars.parquet`, and the suspect flag and gap check read none (`report.json` records `until`). A hold-out test must rebuild it without `--until`. A plain run without `--no-download` asks Alpaca for every symbol not yet answered (WRK and the other old tickers among them).

## Honest-label tests (round 13 Task 1.2, 2026-12-07)
- **`tests/test_honest_labels.py` holds no expected failure since round 14 Task 1.1** (the audit's wording changes). A new gap gets a strict `xfail_row` mark; its wording fix makes strict mode fail it, so remove the mark in the same commit.
- **The running dashboard and watcher show the new wording only after a restart** (round 14 Task 1.1 changed texts in `app.py`, `report.py`, `news/notify.py`; no service was restarted). Restart with `svc.ps1 restart -Project stock -Service dashboard` (or `watcher`).
- **Never write "proven" alone on a surface**: the tests count any "proven" ("not proven" too) as a claim. Write `UNPROVEN_WORD`, `NEWS_TEST_PASSED` or `NOT_FIVE_GATES` from `stock_advisor/proven.py`.
- One dashboard render (AppTest) takes about 70 s; the six dashboard tests share it.

## Deflation by tries (round 9 review, call 4)
- **Gate 3 deflates each Sharpe ratio with that row's own sampling variance**, not the spread of Sharpe ratios across the tries (the textbook deflated Sharpe ratio uses the spread).
- How far this moves a score is not measured; the stock lead left it as a standing caveat (round 11 plan, Decisions).

## Stock-loan rates (round 17 Task 1.2, 2026-12-08)
- The long-short gate reads `data/cache/borrow_rates/rates.parquet`; with no fresh row (none, or
  older than 30 days, or no rate) a stock gets the assumed 3% a year. Today's rate is applied to
  the whole history, which understates cost in squeezes (research note 2026-12-08).
- Since round 17 Task 1.5 the reader is on by default (`FUTU_BORROW_RATES=0` switches it off)
  and the 22:00 recorder calls it right after the minute bars (since round 23), in a
  thread with a 10-minute limit. Its
  line in `recorder_log.txt` starts `stock-loan rates:`. OpenD closed gives "OpenD is not
  answering; no rate read today"; a refusal gives "OpenD refused the rate read (HK: ...)". Since
  round 18 a refusal ends that market's read only; the other market is still read and stored.
- **A wrong account looks like "nothing may be sold short".** The reader never lists accounts
  (Brian's word covers the rate call only), so Futu reads with the first account it finds. A
  cash account answers "not shortable" for every stock, with no error. Since round 18 a market
  whose every stock comes back not shortable stores nothing, and the line ends "every stock
  came back not shortable; likely the wrong account; nothing stored for HK" (or US). A market
  with a mix is stored as answered.
- The store keeps one row per stock and day; the gate uses each stock's newest row. Since round
  18 a row also carries `read_at` (the exact time read) and `available` (shares left to borrow,
  Futu's `short_pool_remain`). `read_on` is the day the 22:00 run began, even when the read
  starts after midnight. A store written before round 18 loads with both new columns unknown.
- The gate's long-short value starts "rates of <date>" (or "no stored rates"), so the ledger
  keeps the date: a rerun on another day can read other rates and give other numbers.
- It has never run against OpenD: untested there are the default `security_firm`, the
  `US.<symbol>` codes (a code Futu does not know may fail the whole request, which ends that
  market's read for the night) and whether a cash account answers at all.
- Tests never read the real store or reach OpenD: `tests/conftest.py` points
  `borrow_rates.STORE_PATH` at a missing file and makes `_port_open` answer False.
- A test fails if `borrow_rates.py` names any Futu trade call other than `get_margin_ratio` and
  `close` (any name, even a loop variable such as `start` or `status`, since those are trade
  context method names too).
- **The price store's hourly interval is `60m`, not `1h`.** `price_store.read_bars(symbol, "1h")`
  raises KeyError. Round 17's first-price fill read `1h`, and its test mocked `read_bars`, so
  the error showed only on the real store (fixed in the round 17 review). Test store readers
  against a temporary store written with `price_store.write_bars`, not a mock. Daily bars are
  indexed by plain dates, hourly bars by UTC times. (2026-12-08)
- **Futu writes a US share class with a dot.** `borrow_rates.to_futu_code("BRK-B")` gives
  `US.BRK.B` (round 17 review; not yet checked against OpenD). A wrong code can refuse a
  whole 100-code request.

## Fund holdings from SEC 13F data sets (round 20 Task 1.1, 2026-12-08)
- **Run as a queue job** (`scripts/load_13f_job.ps1`, `-Snapshot -Threads 1`): about 54 zips of 36 to 100 MB, about 40 s to parse each. It writes the main checkout's `data/cache/holdings_13f/`; `status.json` there says where it stopped, and a rerun skips stored data sets. `--map-only` builds only the CUSIP match.
- **Each zip holds a filing window, not a report quarter.** One quarter's reports sit mostly in the next window; late and amended reports for old quarters turn up years later (the June-August 2026 set holds reports for 2001). Rows are keyed by the report's quarter, so every set must be loaded before a quarter is complete.
- **The first set (filings of April-June 2013) holds only 141 reports.** The quarter ending 2013-03-31 is thin; a change in holdings is usable from the quarter ending 2013-06-30 against 2013-09-30.
- **`quarters.parquet` has one row per stock, quarter and date its numbers changed** (`known_on`). Pick the last row on or before a date to know what was public then; never the last row of the quarter, which includes amendments filed months later.
- **CUSIP to ticker comes from the SEC's fails-to-deliver files** (one file a quarter since 2013). A CUSIP takes its latest symbol. Three older companies that once used a watchlist ticker are dropped (old Dell 24702R101, old SanDisk 80004C101, and 532771102 on LIN). Berkshire class A (084670108) is added to BRK-B: funds count once across both classes, but the shares column adds A and B shares as they are, and one A share is worth 1,500 B shares.
- **A fund is a filer CIK.** A combination report covers other managers too, and those managers may also file their own; such holdings can count twice. Not corrected.
- **A report with no holdings rows at all is ignored**, so a cover-page-only amendment typed "restatement" does not wipe a fund's holdings.

## Proven-signal recommendations (round 21 Task 1.1, 2026-12-08)
- **The nightly step needs a fresh bench table.** Nothing rebuilds `data/bench/table_1d.parquet`
  each night. With a proven entry, the 22:00 run refuses an older table with one line
  ("SKIPPED, the bench table is older than the price store") and logs nothing until someone
  rebuilds it (`python -m stock_advisor.bench.table --interval 1d`, about 1 minute).
- **A missed scheduled session waits for the next one.** The basket changes only when the
  newest session is exactly a multiple of `horizon` sessions after the start date. A night the
  run missed or skipped on such a session leaves the basket as it was until the next multiple.
- **Sessions are counted on both markets pooled**, as gate 3 counts its periods: a Hong Kong
  holiday on a US trading day still counts as a session.

## Analyst rating history (round 22 Task 1.1, 2026-12-08)
- **Yahoo only, US only, capped.** Hong Kong answers 404; each stock's list keeps about the newest 1,000 rows, so the busiest names lose their early years (AAPL has none from 2013 to 2018).
- **The stamp's meaning is unknown.** It may be when clients, a wire or Yahoo's provider got the note; rows at exactly 00:00, 04:00 or 05:00 are stored with `has_time` false (a date only, mostly 2014 to 2016).
- **No revision date.** Past rows may have been edited or dropped before the first load; `scripts/load_analyst_ratings.py` keeps the first copy with `first_read` and marks rows the source drops with `gone_on`, so only changes from 2026-12-08 on show. The first load (101 stocks, 49,717 rows) took 880 s inline on a busy PC: run later loads as a queue job.
- **Read every night (round 30 Task 1.1, 2026-12-13).** `record_minutes.py` runs `record_analyst_ratings` after the stock-loan rates, limit 20 minutes, one log line `analyst ratings: asked= answered= no_answer= rows_added= marked_gone= wall=`. A cut-off leaves the store readable (atomic swap after each stock); a rerun the same day skips the stocks already read, the next night re-reads all. The progress file is swapped in the same way, and an unreadable one counts as empty (round 30 review); the day is the run's start date, so a catch-up run past midnight keeps the run's date.
- **Terms as Yahoo prices.** Scripted reading breaks Yahoo's terms item 9 as the price reads already do; the field may vanish without notice (probe: `docs/research/2026-12-08-analyst-ratings-probe.md`).

## Option-chain store (round 30 Task 1.2, 2026-12-13)
- **What it holds.** `data/cache/option_chains/summary.parquet`, from the 22:00 run of 2026-12-13 on: per US watchlist stock (101) and night, the nearest expiry at least 7 days and the nearest at least 20 days after `run_date` (one row when the same). Call and put volume and open interest summed over the chain, `contracts` with open interest above 0, implied volatility, strike, bid, ask and last trade of the contracts nearest the spot (call and put) and nearest 90% (put) and 110% (call) of it. Add only; a rerun the same night adds nothing. Yahoo keeps no history: a night not recorded is lost. Probe: `docs/research/2026-12-13-option-chain-probe.md`.
- **Runs right after the rating step, before the price stores** (the stock lead, 2026-12-13), limit 30 minutes, one line `option chains: asked= answered= no_answer= rows_added= wall=`. In the worst case (minute bars 60, rates 10, ratings 20, options 30 minutes) the price stores keep 30 minutes of their budget; a normal night uses about 6 minutes (estimated from 10 stocks in 52 s).
- **Before or after the open.** The read falls about 22:05-22:20 Hong Kong time: before the New York open in winter time, but after it (10:05 New York) in summer time, when volume is a partial day and quotes are live. `spot_source` carries Yahoo's `marketState` (`PRE`, `REGULAR`, `CLOSED`) to tell the rows apart. Weekend nights repeat Friday's session.
- **Empty is not zero.** Yahoo leaves volume empty for a contract with no trade; a side with no volume at all is stored empty. Yahoo sends implied volatility 0 where bid and ask are empty and 0.00001 on some far contracts: the store keeps any value below 0.001 as empty, bid and ask beside it.
- **Older rows hold 0 for missing figures (round 31 Task 1.1, 2026-12-13).** Rows of the nights before this fix may hold 0 for a missing bid, ask or `contracts` (and open interest sums); since the fix a missing figure is stored empty, and a real volume of 0 stays 0. A test or reader treats 0 in bid, ask and `contracts` as missing. The minute-bars log line carries `symbols_failed=N` only, no symbol list.
- **Open interest is inferred to be the previous close's** clearing-house figure; not checked against the source.
- **Timeout 30 s, not 60.** The option calls share yfinance's session with the Yahoo price fetch but `option_chain()` takes no timeout; the library's fixed 30 s applies. The probe's first new connection took 22.8 s. One thread runs every request, so one connection is reused.
- **Test trap (found 2026-12-13): a cut-off step's thread wrote to the real recorder log.** A test that cuts a step off (`_run_with_limit` with a blocking fake) and then releases it let the thread write its line after monkeypatch had restored the real log path: the stray lines `minute bars: ERROR TypeError: cannot unpack non-iterable bool object` (2026-12-11 16:59, 2026-12-13 20:07) and `analyst ratings: ERROR AttributeError: 'bool' object has no attribute 'loaded'` (2026-12-13 20:06) in `recorder_log.txt` came from the test suite, not from a night. An autouse fixture in `tests/test_record_minutes.py` now joins the threads a test started before monkeypatch undoes. Any new test file that cuts off a recorder step needs the same.

## Nightly run order and time budget (round 23 Task 1.2, 2026-12-09)
- **Order:** minute bars, stock-loan rates, the three price steps, labels (live record), proven
  recommendations. Before round 23 three slow price steps (60 minutes each) used the whole
  3-hour run limit, so the rate read, labels and proven step never ran (nights of 7-8 Dec).
- **One budget for the price steps.** They must end `TAIL_RESERVE_SECONDS` (30 minutes) before
  the run's 3-hour limit, counted from the run's start. Each gets at most 60 minutes or what is
  left; once nothing is left the rest log `store <source>: skipped: the run's time budget is
  used up`. Labels and proven then run whatever the price steps did. A step that ignores its
  limit is abandoned after a further `BACKSTOP_SECONDS` (5 minutes), so the true worst case
  leaves labels and proven 25 minutes, not 30 (round 23 review).
- **Stale labels are named.** When a price source did not finish tonight (error, timeout,
  skipped), the labels line ends `(from prices not refreshed tonight: yahoo, alpaca)`.
- **Not covered:** the minute-bar step has no limit of its own. If it ran near 2 h 30 min, every
  price step would be skipped; only the watchdog bounds it.
- `tests/test_record_minutes.py` once took about 3 minutes on a busy PC (round 23 Task 1.2); with `tests/test_prices_cli.py` it took 44 s in the round 23 review.

## Nightly price refresh is slow when throttled (round 23 Task 1.1, 2026-12-09)
- **Windows throttles the headless 22:00 run.** It starts with no window, so Windows power throttling gives it a few percent of a core; the same Yahoo daily fetch took 8.5 to 11.9 s throttled and 1.7 to 3.5 s opted out. Yahoo's `repair=True` (yfinance `_fix_bad_div_adjust`) makes that fetch CPU-bound, so the Yahoo and Alpaca steps hit their 3,600 s limit on slow nights. Details: `docs/research/2026-12-09-nightly-refresh-timeouts.md`.
- **A timed-out source can keep running (made rare in Task 1.3, not removed).** `_refresh_with_limit` stops waiting for the thread but does not stop it. Since Task 1.3 the walk stops itself at its deadline, so this happens only when one fetch overruns the 5-minute backstop; the old walk then keeps writing beside the next source until the process ends. Fetch threads cut off at 180 s are always left running, but their late answers are never written. Work done before the limit is kept (one atomic file per symbol).
- **Fixed in Task 1.3 (2026-12-09).** `record_minutes.py` opts out of throttling and pins to CPUs 4-19 at start (`stock_advisor/job_process.py`, shared with `run_rebuild_backtest.py`). `prices_cli.refresh` takes a `deadline`: the walk stops before the next fetch once it is reached, and the line reads `store <source>: done= failed= cut_off= bars_added= stopped at the time limit; N fetches left for the next night wall=Ns cpu=Ns`. One fetch that has not answered in `FETCH_LIMIT_SECONDS` (180 s) is cut off, counted in `cut_off=`, and the walk goes on; its thread is left behind and its late answer is dropped. The walk asks holdings first, then the files stored longest ago, so a walk cut off one night starts with the rest the next.
- **Reading the step line.** A slow step with high `cpu=` means the work itself (Yahoo price repair); a slow step with low `cpu=` means a slow server. `cpu=` is the whole process's CPU, so a fetch thread left behind by a cut-off adds to the next step's figure.
- **Not fixed by code:** Yahoo's price repair stays on (`repair=True`); cutting it changes stored data and is the stock lead's call. Server speed and the PC sharing CPUs 4-19 with queue jobs stay outside the code.
- **The run keeps no console log.** The scheduled task does not redirect output, so per-symbol warnings are lost; the store files' write times are the only per-symbol timeline.
- **Every step has its own limit (round 27 Task 1.1, 2026-12-09).** The minute bars get `MINUTE_LIMIT_SECONDS` (60 min; longest logged 49 min) and the labels step `LABELS_LIMIT_SECONDS` (15 min; longest logged 3.6 min). A step at its limit logs `minute bars: stopped at the time limit (3600 s)` or `live record: stopped at the time limit (900 s)`, its thread is left behind, and the run goes on. A minute-bar step cut off this way leaves the exit code at 1 unless it finishes later in the run.
- **A source is stopped after 5 cut-off fetches in a row** (`prices_cli.CUT_OFFS_IN_A_ROW`): each cut-off leaves a thread behind, so a source that is down would pile them up. Its line reads `store <source>: done= ... stopped: 5 fetches in a row were cut off; N fetches left for the next night`, and the next source runs. The labels line names every source that was stopped, skipped, in error, or has `done=0`.

## Yahoo: slow new connections through the VPN (round 28 Task 1.1, 2026-12-11)
- **A new connection to Yahoo takes 12-14 s on this PC.** Yahoo traffic goes through the PC's VPN tunnel, and curl_cffi's newer Chrome profiles, which yfinance uses, connect slowly there; older profiles take 1.3 s. yfinance's `history()` gives up after 10 s and hides it as "possibly delisted; no price data found" with no bars. On 9 and 10 Dec this failed about 340 fetches a night. Details: `docs/research/2026-12-11-yahoo-refresh-failure.md`.
- **Fixed by code:** the Yahoo source passes `timeout=60` and `raise_errors=True`, and `prices_cli.refresh` runs its fetches on one long-lived thread (`_FetchThread`), because curl_cffi keeps one connection per thread. Do not go back to a new thread per fetch.
- **Reading the step line:** `failed=N (first error: ...)` names the first failure's type and message once.
- **yfinance's time-zone lookup still has a hard 10 s timeout** (`_get_ticker_tz`). It is cached on disk, so only a stock never fetched before can fail this way, on the first fetch of a new connection.
- **Compare clock sums with a tolerance.** `(clock + 3600) - clock` came out as 3600.0000000000036 and failed `d <= 3600` in `tests/test_record_minutes.py` (also on origin/main); it depended on the clock's value, so it looked like a test-order effect. Fixed with `+ 1e-6`.

## Paths in job scripts and copied reports (round 24 Task 1.1, 2026-12-09)
- **Job scripts build every path from the environment when they run** (`$env:USERPROFILE`, `$env:LOCALAPPDATA`, `$PSScriptRoot`), as `scripts/load_13f_job.ps1` does: this repo is public, and the guard refuses absolute user-folder paths.
- **The commit guard checks only what is staged before the command runs, and only its first `git commit` or `git push`.** Run `git add` in one command and `git commit` in the next, and push in a command of its own; a report copied into `docs/` must not print absolute paths.

## Push guard refuses the owner's name (round 23 Task 1.3, 2026-12-09)
- The public-repo guard hook refuses a push whose new lines carry the owner's first name, even in a code comment (it hit `JOB_CPUS`' comment copied from `run_rebuild_backtest.py`). Write "the owner" in code and comments; fix an unpushed commit with `git reset --soft origin/main`, then commit again.

## Memory: BLAS threads, not data, filled the suite and the recorder (R30, 2026-12-09)
- On this 20-CPU PC, `import numpy` alone reserves ~650 MB of private memory and `scipy.stats` ~700 MB more, because each BLAS/OpenMP thread reserves a buffer. `tests/conftest.py` now sets `OMP/MKL/OPENBLAS/NUMEXPR_NUM_THREADS=1` (setdefault) before numpy loads, and `scripts/record_minutes.py` sets them to 2. A new script that loads numpy on a big PC should do the same.
- The real sentence model (the `slow` tests in `tests/news/test_categories.py`) adds ~430 MB with torch; a conftest fixture drops the model after each test. Measure with `GetProcessMemoryInfo` `PrivateUsage` after each test (no psutil in the env).
- **Local CI in WSL has no pytest for stock** (2026-12-10, requests Task R31): ci-local skips the `Install dependencies` step (it uses the FRAMEWORK_TOKEN secret), so the fresh WSL venv is empty and every code push is refused with `No module named pytest`. Docs-only pushes still pass. Framework Task R81 fixes it; never push with --no-verify.

## Derived fourth quarters across a split (round 29 review, 2026-12-11)
- `fundamentals.quarterly` derives Q4 EPS as the 10-K's annual figure minus the Q3 10-Q's nine months. When a split falls between those filings the two are in different shares, so the derived Q4 is wrong (WMT Q4 to 2024-01-31: -1.80). `table.value_columns` drops such quarters; round 7's `surprise_columns` (`eps_sue`) does not yet, so WMT and ANET year-ago comparisons there are off.
- `table._split_base` reads any raw/adjusted close step over 20% as a split: spin-offs and mergers count too (GE 2023 and 2024, DELL 2021, T 2022, RTX 2020), and a 5-for-4 split (step 0.8) is missed.
