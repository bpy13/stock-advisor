# Architecture

Three parts share the CLI report:

1. The price-vs-own-history advisor (`market_data`, `price_analysis`, `indicators`,
   `validation`, `correlation`, `portfolio`, `transactions`, `recommendation`, `report`, `cli`).
2. The news event module (`stock_advisor/news/` plus two CLIs).
3. The price store and portfolio analyzer (below).

Proven signals (round 19, reworked in round 21): `proven.PROVEN` lists what the signals bench
proved (signal, variant, horizon, holding rule, ledger row, start date); it is empty. The 22:00
run (`scripts/record_minutes.py`, `record_proven`, last step) calls
`proven_recommendations.nightly_lines`: it loads the bench table once, refuses it if a market's
latest session in it is older than the price store's, and calls `recommend`. That scores each
market on its own latest session with the bench's signal code. On the entry's schedule (every
`horizon` sessions from its start date, sessions of both markets pooled as gate 3 counts them)
it applies the holding rule to the holdings logged since the start date, ties going to the
score at the previous change, then the symbol. It logs BUY, HOLD and SELL and the scored
(signal, market, session) keys through `live_record.record_recommendations`, in one transaction
(tables `recommendations` and `recommendation_runs` of `data/live_record.db`).
`report.format_proven_section` reads the latest logged change (`section_lines`) and puts it
above the labels in the CLI and the dashboard; it never loads the bench table, and any failure,
a failed import included, is one line.

## Price store and portfolio analyzer (milestone 1)

```
watchlist.csv -> price_sources (yahoo, futu, alpaca) -> price_store -> analyzer / risk
accounts.json + transaction.csv + fees -> analyzer -> analyze_cli / dashboard Portfolio tab
```

| Module | What it does |
|---|---|
| `watchlist.py`, `config/watchlist.csv` | The tracked, editable list (215 rows: Hang Seng Index members, S&P 100, index funds, indexes, six drivers, `HKD=X`). `load_watchlist()` adds the holdings at run time; they are never written to the file. |
| `calendars.py` | Wraps `exchange_calendars` (`XHKG`, `XNYS`): session dates and the canonical hourly bar starts (UTC). Starts at 1999-01-01. Typhoon closures are not modelled; they show as a `gap_before` flag. |
| `price_store.py`, `quality.py` | Files `data/cache/store/<source>/<interval>/<raw or adjusted>/<symbol>.parquet`. Raw bars merge by index (new rows win); the adjusted file is replaced whole each refresh. Flags `no_trade`, `big_move` (over 40% daily, 20% hourly) and `gap_before` are computed from raw bars and stored in the raw file. Writes go through a temp file and a rename. `read_bars(source=None)` reads the first source in `PREFERRED_SOURCES[(market, interval)]` that holds the symbol; it never mixes two sources in one history. Today: HK daily yahoo then futu, HK hourly futu then yahoo, US both alpaca then yahoo, other yahoo. |
| `price_sources/` | `yahoo.py` (all 215 symbols, daily from 2000, hourly 725 days), `futu.py` (HK only, through the local Futu OpenD gateway on 127.0.0.1:11111, no credential in code), `alpaca.py` (US stocks and funds, keys from `.env`, hourly built from 30-minute bars). A source with one market skips the other market's symbols. Each exposes `fetch(symbol, interval, start, end)` and registers in a dict in `__init__.py`. |
| `prices_cli.py`, `price_compare.py` | `refresh`, `status`, `compare` (see README). `compare` writes `data/reports/price-comparison-<date>.md` and suggests the order per market and interval. |
| `accounts.py`, `fees.py` | `data/accounts.json` (else the sample): each account's broker, cash and the position limits. Fee tables for Hang Seng Bank and Futu: `trade_cost`, `round_trip_pct`. |
| `analyzer.py`, `risk.py`, `analyze_cli.py` | `build_portfolio_report()` (shared by the CLI and the dashboard): value, both returns, deepest fall, yearly swing, weights, concentration. `risk.py` uses weekly returns: groups, risk shares (Ledoit-Wolf), market and driver exposures. |

The old paths (`market_data.py`, the report, the news module) still read their own caches; the
analyzer and the new CLIs read the store.

## News data flow

```
sources -> store (+ link on insert) -> labeller (linked stories only)
        -> scoring -> categories -> events -> reactions -> model + window
        -> analysis -> news_cli / report column / dashboard News tab / notify (Telegram)
```

| Step | Module | What it does |
|---|---|---|
| Sources | `news/sources/*.py` | One adapter per source. Each has `name`, `fetch_recent()` and, if it has history, `fetch_range(start, end)`. All HTTP goes through `PoliteSession` (descriptive User-Agent, minimum gap, retry on 429 and 5xx). Story adapters: `wikipedia_events`, `edgar` (8-Ks with their item numbers in `items.event_items`, for every US watchlist stock and holding), `gdelt`, `guardian`, `nyt`, `yahoo`, `rss_feeds` (14 feeds, incl. news.gov.hk, SFC, CNA, HKMA), `research_inbox` (Brian's shares tagged `stock`, read from a local file, never scored, clustered or sent to Telegram). Data adapters that fill their own tables, not stories: `insider` (Form 4), `short_selling` (SFC), `cftc_cot`. |
| Link | `news/link.py`, `config/aliases.csv` | `Linker` matches a story's title, summary and body against names, tickers and Chinese names (kinds `name`, `short`, `weak`, `ticker`, `zh`, `hans`, `driver`) and gives the watchlist symbols and the six drivers it concerns. `NewsStore.add_items(items, linker)` runs it on every new story and sets `items.drivers`, `link_state` (`linked` or `dropped`) and `linked_at`; a dropped story stays in `items`. Holdings missing from the names file join at run time with drafted ticker aliases. `scripts/link_history.py` linked the stored history. |
| Label | `news/label.py` | Claude Haiku 5.5 (`claude-haiku-5-5`) labels each linked story once per `PROMPT_VERSION`: `relevant`, `event_type`, `novelty` (new or repeat), `severity` 1 to 3, as JSON under a fixed schema. Dropped stories are never sent. Every request's tokens and US$ go on the story's row in `labels`; the month's sum there is the ceiling (`LABEL_MONTHLY_CEILING_USD`, default US$10): at the ceiling no paid call is made until the next UTC month, and stories are still collected and linked. `LiveLabeller` runs after each slow poll in the watcher on stories of the last 3 days with no label (200 at a time). `scripts/label_history.py` labelled the history through the batch API (half price). |
| Collect | `news/collect.py` | Runs adapters, stores items, keeps backfill cursors and per-source daily call budgets (Guardian and NYT 480 a day). One failing source logs and the rest continue. |
| Store | `news/store.py`, `news/models.py`, `news/settings.py` | SQLite file; ids are a hash of source plus URL, so repeats are ignored. `settings.py` reads secrets from `.env`. |
| Scoring | `news/scoring.py` | FinBERT tone (`ProsusAI/finbert`, tone = p_pos - p_neg) and a sentence embedding (`all-MiniLM-L6-v2`). Models load lazily, run on the CPU in batches of 64. |
| Categories | `news/categories.py` | Nearest seed-phrase centroid by embedding, with keyword overrides where the match is weak. Categories include trade_tariffs, monetary_policy, war_conflict, cyber_security, financial_crisis, geopolitical_tension, company_results and other. |
| Events | `news/events.py`, `news/article.py` | Clusters headlines into events (cosine similarity 0.60 to the event centroid, 12 h window, 48 h maximum span). An event is **severe** when a member story has a good label under the current prompt version that says relevant with severity 3 (`SEVERE_EVENT_SQL`); an unlabelled story counts as not severe. The old `high_impact` flag is gone from the code. `article.py` fetches the body of severe events, skipping paywalled domains and honouring robots.txt. |
| Reactions | `news/reactions.py` | Cumulative return paths per event and target: 1m, 5m, 15m, 1h, 4h and the 1st, 2nd, 3rd, 5th and 10th close. Uses 1m bars, then 60m bars, then daily bars. Missing data is NaN. Stocks also get a market-adjusted return. |
| Model | `news/model.py` | For each target and horizon: similarity-weighted mean reaction of the 20 most similar earlier events, plus a ridge regression on category, tone, source count, severe flag and 20-day volatility. Uses only earlier events. Live code never fits: it loads the backtest's saved models (`fitted.pkl`) and runs only the one-row analog search. |
| Window | `news/window.py` | From the paths of similar earlier events, the median and quartiles of the peak time, shown as "exit within X-Y". |
| Backtest | `news_backtest_cli.py` | Walk-forward by calendar year. Writes `results.json` and `fitted.pkl` (`--fit-only` writes only `fitted.pkl`). A target and horizon is `proven` when n >= 30 on >= 250 distinct trading days, abs(t) >= 2 and hit rate > 0.5. |
| Analysis | `news/analysis.py` | Shared layer that returns data and prints nothing: `NewsAnalyzer`, `process_new` (score, categorize, cluster), and the watcher's source groups. |
| Output | `news_cli.py`, `report.py`, `app.py`, `news/notify.py`, `news/digest.py` | CLI text, a `news` column in the report, the dashboard News tab (labelled stories per holding and driver, newest first, filters for severity and event type, "Show not relevant" off by default; `NewsStore.labelled_stories`), Telegram alerts and the 11:00 digest. |

Rules the output layers keep: unproven predictions only warn; Guardian items show the headline
and link only, never the stored summary.

## Tables in `news.db`

| Table | Content |
|---|---|
| `items` | one row per headline: id, source, `published_at` (UTC text), title, url, summary, symbols, language, body, `time_precision` (`exact` or `day`) |
| `scores` | per item: tone values, category, embedding (BLOB), `event_id`; the old `high_impact` column stays in the file, unread |
| `events` | per event: start time, category, title, item and source counts; the old `high_impact` column stays, unread |
| `api_calls` | calls made per source and UTC day (daily caps) |
| `backfill_cursor` | how far each source's backfill has got |
| `sent_alerts` | event ids already alerted or suppressed, so no event is alerted twice |
| `labels` | per story and prompt version: `status` (`ok` or `error`), `relevant`, `event_type`, `novelty`, `severity`, `model`, tokens in and out, `cost_usd`, `labelled_at`. The month's spend is a SUM here |
| `short_selling` | per symbol, date and source: `position` (shares sold short), `value`, `total_volume`. Source `sfc_short` (Hong Kong weekly) |
| `cot_positions` | CFTC weekly futures positions per contract and date (open interest, non-commercial and commercial long and short) |
| `insider_trades` | US Form 4 non-derivative lines: symbol, filer, role, trade and filed dates, code, shares, price, value, 10b5-1 flag, accession and line (unique). An amended filing marks its original `superseded_by`; readers use `WHERE superseded_by IS NULL` |

`items` also holds `event_items` (8-K item numbers as JSON), `drivers` (JSON), `link_state`, `linked_at` and `time_precision` (`exact`, `day` or `batch`).

## Files and caches (all under `data/cache/`, gitignored)

| Path | Content |
|---|---|
| `prices/<symbol>.parquet` | daily bars, fresh for 12 hours (old path) |
| `store/<source>/<interval>/<raw or adjusted>/<symbol>.parquet` | the price store above; `store/refresh_log.txt` |
| `prices_intraday/<interval>/<symbol>.parquet` | 1m and 60m bars, merged over time; `recorder_log.txt` |
| `news/news.db` | the store above |
| `news/model/reactions.parquet` | reaction table cache; new events are added on each backtest run |
| `news/model/results.json` | backtest results read by the CLI, report and dashboard |
| `news/model/fitted.pkl` | ridge models fitted on all events, loaded by the watcher, CLI, report and dashboard (pickle; local cache) |
| `news/backfill_status.json`, `backfill.lock`, `backfill_log.txt` | backfill progress, lock, log |
| `news/watcher_log.txt` | watcher output |
| `fundamentals/facts/`, `quarters.parquet`, `book.parquet` | SEC company facts per US company, and what `scripts/load_fundamentals.py` reads from them (`bench/fundamentals.py`): first-filed quarterly diluted EPS and revenue; every filed version of shareholders' equity and the share count, each with its filing date. The bench table (`bench/table.py`) turns them into point-in-time columns: `eps_sue`, `revenue_sue`, and (round 29) `eps_ttm` (four consecutive filed quarters) and `book_ps`, both split-adjusted and in the units of the table's adjusted `close`. |
| `option_chains/summary.parquet` | (round 30) one row per US watchlist stock, night and expiry (nearest at least 7 and at least 20 days away): volumes, open interest, at-the-money and 90%/110% implied volatility with their strikes, bids, asks and last trades, the spot and the quote's market state; written by the nightly recorder (`bench/option_chains.py`), add only, from the night of 2026-12-13 |

## Scheduled tasks (Windows Task Scheduler)

| Task | Trigger | Runs |
|---|---|---|
| `stock_advisor_minute_recorder` | daily 22:00, runs a missed run at next login, 4 hour limit | `scripts/record_minutes.py`: 1m and 60m recording, stock-loan rates, analyst ratings and option-chain summaries (round 30), then the store refresh of each source (one log line each, 60 minute limit per source, 3 hour limit overall) |
| `stock_advisor_news_backfill` | daily 02:00, no time limit | `scripts/backfill_news.py` |
| `stock_advisor_news_watcher` | at login, no time limit | `scripts/run_watcher.ps1`, which runs `news_cli --watch` in a loop |

The watcher and dashboard tasks are made by `svc.ps1 install` from `service.json`; the two timed tasks by their register scripts.

The watcher and the dashboard (`stock_advisor_dashboard`, `scripts/run_dashboard.ps1`) each start
`memory_guard.py`, a daemon thread that reads the process's private bytes every 15 s. Above the
limit it logs an error and calls `os._exit(86)`; the wrapper script then restarts the process.

## Watcher

`news_cli --watch` polls EDGAR, RSS (without CISA), yfinance headlines and the research-inbox file every 60 s. CISA,
Guardian, NYT and GDELT run every 15 min; GDELT runs on a side thread and is skipped while the
backfill is using it. New items are scored and clustered, the model refreshes every 6 hours, and
after each slow poll `LiveLabeller` labels new linked stories, and only new severe events print and go to the Telegram notifier. The notifier alerts when a
target has a predicted 1-day move of at least 1.5%, at most 10 alerts an hour (rest recorded as
suppressed), and never logs the bot token.

## Concurrency

SQLite allows one writer at a time. The backfill, the watcher and interactive commands share
`news.db`:

- `NewsStore` connects with a 30 s timeout and `analysis.open_store` sets `busy_timeout` to
  30 s, so a reader or writer waits instead of failing at once.
- `news_backtest_cli` opens the store read-only (`mode=ro`).
- The backfill takes `backfill.lock` (holds its pid; a lock left by a dead process is replaced),
  so a second backfill exits at once. The scheduled task also uses `MultipleInstances IgnoreNew`.
- The watcher reads `backfill_status.json` only. It never takes the lock.
- Never run two GDELT callers at once: GDELT locks out for a minute or more after a burst.
- `NewsStore` sets `PRAGMA journal_mode=WAL` on connect (the mode persists in the file). Readers
  run while a writer holds a transaction. Writers still take turns. The `-wal` and `-shm` side
  files sit next to `news.db`; copy all three together when taking a backup.
