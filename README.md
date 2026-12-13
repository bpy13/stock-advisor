# Stock Advisor

[![CI](https://github.com/bpy13/stock-advisor/actions/workflows/ci.yml/badge.svg)](https://github.com/bpy13/stock-advisor/actions/workflows/ci.yml)

Produces a buy/sell/hold report for a list of stocks based purely on **relative
valuation vs. their own historical price**, with cross-stock correlation context
and portfolio-aware adjustments. Price data comes from Yahoo Finance via
[`yfinance`](https://pypi.org/project/yfinance/).

This is a self-contained repo — all code, tests, and sample data live under this
folder.

## Local price cache

Daily OHLCV history fetched from Yahoo Finance is cached to disk under
`data/cache/prices/` (gitignored) as one parquet file per symbol. A cache is
considered fresh for 12 hours (`CACHE_TTL_HOURS` in
[stock_advisor/market_data.py](stock_advisor/market_data.py)); after that, only
new bars since the last cached date are re-fetched and merged in, rather than
re-downloading the full history. Pass `use_cache=False` to
`fetch_price_history`/`fetch_close_prices` to bypass it entirely.

## How the signal works

For each symbol:

1. **Valuation** ([stock_advisor/price_analysis.py](stock_advisor/price_analysis.py)):
   compute the current price's z-score and percentile rank against its trailing
   history (default: last 252 trading days), plus 20/50/200-day moving averages.
   - Price far **below** its historical mean → `BUY` (cheap).
   - Price far **above** its historical mean → `SELL` (expensive).
   - Otherwise → `HOLD`.
2. **Correlation** ([stock_advisor/correlation.py](stock_advisor/correlation.py)):
   compute pairwise return correlations across the requested symbols (rolling
   90-day window) and surface each symbol's most correlated peers, since equity
   markets move together and a single-stock dip may just be a sector-wide move.
3. **Portfolio adjustment** ([stock_advisor/recommendation.py](stock_advisor/recommendation.py)):
   if a portfolio file is supplied, `BUY` signals are downgraded to `HOLD` when
   the position is already over-concentrated (default: >25% of portfolio value),
   and `SELL` signals are downgraded to `HOLD` when there's no existing position
   to sell.

## Usage

```bash
pip install -r requirements.txt

# analyze specific tickers
python -m stock_advisor.cli AAPL MSFT GOOG NVDA --portfolio sample_data/portfolio.json

# or omit tickers entirely: defaults to your resolved portfolio's holdings,
# or a curated Hang Seng Index universe if no portfolio is available
python -m stock_advisor.cli
```

The report and the dashboard's Report tab open with a "Proven signals" section. It lists
the latest logged BUY, HOLD and SELL actions of each signal that passed the signals bench's
five gates (`stock_advisor/proven.py`). The 22:00 nightly run computes them once, after its
other work, and stores them in `data/live_record.db` (table `recommendations`); the report and
the dashboard only read that table. Each market is scored on its own latest session, and a
session is stored once however often the step runs. The basket changes on the bench's
schedule: every `horizon` sessions from the date the signal joined the set. The step refuses
a bench table older than the price store, with one line in the recorder log; rebuild it with
`python -m stock_advisor.bench.table --interval 1d`. No signal has passed yet, so the nightly
step logs "the proven set is empty; nothing computed" and the section reads "No signal has passed the five gates yet; the
labels below come from unproven rules."

### Interactive app

For a persistent, browsable way to study the market instead of one-off CLI
runs, launch the Streamlit app ([app.py](app.py)):

```bash
streamlit run app.py
```

This opens a local web page where you can adjust symbols/portfolio/period in
the sidebar, view the same report as a sortable table, then pick any symbol
from a dropdown to see its close price over the chosen period plotted with
20/50/200-day moving averages (e.g. select `1398.HK` to see its 1-year trend).

Portfolio file format (see [sample_data/portfolio.json](sample_data/portfolio.json)):

```json
{
  "cash": 2500.0,
  "positions": [
    {"symbol": "AAPL", "shares": 10, "cost_basis": 150.0}
  ]
}
```

### Using your real portfolio

Drop your real data into `data/` (gitignored, so it's never committed). Two
formats are supported, checked in this order:

1. `data/transaction.csv` — a raw brokerage transaction history:

   ```
   #date,name,ticker,currency,price,quantity
   11-03-2019,Hang Seng Bank,00011,HKD,188.3,100
   03-05-2024,Nvidia,NVDA,USD,850,10
   ```

   Dates are `dd-mm-yyyy`; `quantity` is signed (negative = sell). Numeric
   HK tickers with currency `HKD` are converted to Yahoo's `NNNN.HK` format
   automatically. Transactions are aggregated into net positions using the
   average-cost method (sells reduce shares but leave the average cost per
   remaining share unchanged); fully closed-out positions are dropped.

2. `data/portfolio.json` — a plain positions snapshot (see schema above).

If neither exists, the tracked `sample_data/portfolio.json` is used as a demo
fallback. Pass `--portfolio <path>` to override with either a `.csv` or
`.json` file explicitly.

### Choosing which stocks get analyzed

- Symbols passed on the command line always win.
- Otherwise, if a portfolio is resolved (see above) and it holds positions,
  those holdings are analyzed.
- Otherwise, the analysis falls back to `DEFAULT_HK_UNIVERSE` in
  [stock_advisor/config.py](stock_advisor/config.py) — a curated list of Hang
  Seng Index constituents. Yahoo Finance has no bulk "list every HK ticker"
  endpoint, so this list is a practical stand-in for "all HK stocks", not
  literally exhaustive.

## Which metrics are actually good indicators?

The report's valuation signal (z-score + percentile rank vs. own history) is
one hypothesis among several plausible ones. [stock_advisor/indicators.py](stock_advisor/indicators.py)
implements a wider range of candidate metrics as full historical time series
(not just a single current snapshot):

- `zscore_252d`, `percentile_rank_252d` — the metrics the report itself uses
- `pct_from_ma_200d` — percent above/below the 200-day moving average
- `rsi_14d` — Wilder's Relative Strength Index (classic oversold/overbought)
- `bollinger_percent_b_20d` — position within the 20-day Bollinger Bands
- `momentum_60d` — trailing 60-day return (tests the opposite, trend-following hypothesis)
- `distance_from_52w_high` — percent below the trailing 252-day high

[stock_advisor/validation.py](stock_advisor/validation.py) backtests each one:
for every historical day it computes the metric's BUY/SELL/HOLD signal using
only data available up to that day, then measures the forward N-day return
that was *actually* realized afterward (pooled across all requested symbols).
A metric is flagged as a genuine indicator only if it has enough BUY/SELL
samples, BUY signals really did outperform SELL signals going forward
(positive spread), and that spread clears a statistical-significance bar
(Welch's t-stat, default |t| >= 2).

Run it with:

```bash
python -m stock_advisor.validate_cli --period 5y --forward-window 20
# or against specific symbols:
python -m stock_advisor.validate_cli 0700.HK 9988.HK AAPL MSFT --period 5y
```

This prints a ranked table (sample sizes, average forward return per signal
class, spread, t-stat, and a `good_indicator` flag) so you can see which
metrics have real predictive power on your symbols vs. which just look
plausible but don't actually beat noise.

## Price store and portfolio analyzer

Clean daily and hourly prices for a watchlist (`config/watchlist.csv`, editable), from Yahoo, Futu
(Hong Kong) and Alpaca (US), and an analysis of your portfolio. Setup beyond the news keys: add
`ALPACA_API_KEY` and `ALPACA_API_SECRET` to `.env`; for Futu, run Futu OpenD on this PC and log
in. Copy `sample_data/accounts.json` to `data/accounts.json` and fill in your accounts, cash and
limits (gitignored).

```powershell
python -m stock_advisor.prices_cli refresh --source yahoo --interval 1d   # also futu, alpaca; --interval 60m; --limit N
python -m stock_advisor.prices_cli status                                 # what the store holds, by market
python -m stock_advisor.prices_cli compare                                # Yahoo vs Futu and Alpaca; writes data/reports/
python -m stock_advisor.analyze_cli [--save]                              # portfolio report; --save writes data/reports/
python -m stock_advisor.analyze_cli cost --symbol 0005.HK --amount 20000  # fee at each broker, buy and round trip
```

The dashboard has a **Portfolio** tab (Report, Portfolio, News) with the same report and a cost
form. The nightly recorder also refreshes the store. The portfolio returns cover invested holdings
only (no cash, dividends reinvested). Limits: [docs/known-issues.md](docs/known-issues.md).

### Testing shared stock ideas

Every post the owner shares to the research inbox with the `stock` tag is turned into a test plan
and tested (`stock_advisor/ideas.py`):

```powershell
python -m stock_advisor.ideas_cli draft [--items 20 22] [--redo] [--no-send]  # Claude drafts up to two test plans per new item (about US$0.01-0.03 each); sent to Telegram
python -m stock_advisor.ideas_cli approve 20 --plan 1 [--no-send]   # run that plan (or queue a heavy one); verdict and picture to Telegram
python -m stock_advisor.ideas_cli run 22 --plan 1 [--no-send]       # what the queue job runs
python -m stock_advisor.ideas_cli status                            # every idea, its state, queue job and cost
python -m stock_advisor.ideas_cli suggest                           # add new shares to docs/suggestions.json, the bench's suggestion list (about US$0.001 each)
```

Test kinds: `price_rule` (price above its average, or an average crossover, against holding),
`signal_vote` (three price analysts and a 2-of-3 vote against the single trend rule; a proxy for
layered AI-bot setups) and `review_tone` (Amazon review tone against next-quarter sales from SEC
EDGAR and returns; streams tens of GB, so `approve` adds it to the PC's job queue and the job
sends the verdict; the review data stops Sept 2023). There is no "not testable": an idea no kind
covers is drafted as `needs_module` (a worker builds it), and one needing paid data or over
US$5 of API calls as `needs_paid`, which adds a question to `docs/inbox.md`. State, drafts,
review caches and pictures stay in `data/cache/ideas/` (gitignored).

## News event module

A separate module that watches the news for market-moving events (new government policies,
wars, security vulnerabilities, crashes). For each event it:

1. finds similar past events (nearest neighbours by meaning of the headlines);
2. measures how markets reacted to them (1 minute, 1 hour and 1 day, plus a path out to 10 days);
3. predicts today's move for `^HSI`, `^GSPC`, sector funds and your holdings at the 1-minute,
   1-hour and 1-day horizons, with an 80% range;
4. suggests an action (add or hold; never sell advice) and a profitable window, such as "exit within 1-3 days";
5. sends a Telegram alert for severe events that need attention.

The News tab of the dashboard lists the labelled stories per holding and driver, newest first, with
filters for severity and event type. Not-relevant stories are hidden unless you tick "Show not
relevant".

Each new story is linked to the watchlist stocks and drivers it concerns (or dropped), and Claude
Haiku labels each linked story (relevant, event type, new or repeat, severity 1 to 3). Headlines are
scored for tone with FinBERT and for meaning with a small sentence-embedding model, both running on
the CPU. Headlines about one story merge into one event. An event is severe when a member story is
labelled relevant with severity 3; full articles are fetched only for severe events.

**Honest caveat.** News effects on prices are small, and professionals price most of them in
within seconds. The aim is to beat ordinary investors who read the news late, not trading
algorithms. A walk-forward backtest decides whether each prediction is worth trusting. This is a
personal research tool and not financial advice.

### Sources

| Source | Status | History reach | Notes |
|---|---|---|---|
| Wikipedia Current events | kept | 2002-04 onward | Date only, no time of day |
| SEC EDGAR 8-K filings | kept | 1994 onward | Date only for old filings; live feed limited to an allowlist plus your US holdings |
| GDELT | kept | about 2017 onward | Strict rate limits |
| Guardian Open Platform | kept | 1990-02 onward | Free key; 500 calls a day; headline and link only |
| New York Times Archive and Top Stories | kept | 1990 onward | Free key; 500 calls a day |
| Yahoo Finance headlines (yfinance) | kept | recent only | Per symbol, through the Search fallback |
| Public RSS feeds (14) | kept | recent only | RTHK, BBC, news.gov.hk, SFC, CNA, HKFP, Federal Reserve, HKMA, CISA, USGS earthquakes. SCMP and Investing.com were removed (terms) |
| SEC EDGAR 8-K item numbers | kept | 1994 onward | Every US watchlist stock; item numbers (2.02 results, 5.02 officer change) from 2004-08 |
| SEC Form 4 insider trades | kept | 2006 onward | Table `insider_trades`; run `scripts/load_insider.py --day <date>` by hand for a live day |
| SFC weekly short positions | kept | 2012 onward | Table `short_selling`; fetched in the 02:00 backfill |
| CFTC Commitments of Traders | kept | 1986 onward | Table `cot_positions`; fetched in the 02:00 backfill |
| research-inbox shares tagged `stock` | kept | from the file | Your own shares; never sent to Telegram |
| FINRA short volume and interest | skipped | n/a | FINRA terms forbid scraping and building a database |
| Google News RSS | skipped | n/a | Its robots.txt disallows `/rss` for every crawler |
| HKEXnews | skipped | n/a | HKEX Terms of Use (section 5) forbid scripted access and data mining |

The rule: use only official feeds, APIs and filings. Skip sites whose terms forbid scraping and
skip paywalled articles.

### Setup

```powershell
conda env create -f environment.yml          # python 3.12 env "stock_advisor"
Copy-Item .env.example .env                  # then fill in the keys below
```

`.env` is gitignored. Never commit it. Keys:

| Key | What it is | How to get it |
|---|---|---|
| `SEC_CONTACT_EMAIL` | contact address EDGAR requires in the User-Agent | your own email |
| `GUARDIAN_API_KEY` | Guardian Open Platform | register for a free developer key at open-platform.theguardian.com |
| `NYT_API_KEY` | NYT Archive and Top Stories | create an app at developer.nytimes.com, enable the Archive API and the Top Stories API |
| `ANTHROPIC_API_KEY` | Claude Haiku labelling of linked stories | your Anthropic console key; without it stories are collected and linked but not labelled |
| `LABEL_MONTHLY_CEILING_USD` | optional, default 10 | the most Claude may cost in one UTC month; at the ceiling labelling stops until next month |
| `SEARCH_MONTHLY_CEILING_USD` | optional, default 10 | the most the triggered web search may cost in one UTC month; 0 turns it off |
| `TELEGRAM_BOT_TOKEN` | your alert bot | message @BotFather in Telegram, send `/newbot` |
| `TELEGRAM_CHAT_ID` | where alerts go | filled in by `notify --setup` |
| `TELEGRAM_MAX_ALERTS_PER_HOUR` | optional, default 10 | a number |

A source whose key is missing logs one warning and returns nothing. Telegram setup:

```powershell
# 1. put TELEGRAM_BOT_TOKEN in .env, 2. send your bot one message in Telegram, then:
conda run -n stock_advisor python -m stock_advisor.news.notify --setup   # saves TELEGRAM_CHAT_ID
conda run -n stock_advisor python -m stock_advisor.news.notify --test    # sends one test message
```

### Commands

Run all of these from the repo root. Prefix with `conda run -n stock_advisor` (or activate the env).

Note: `conda run` passes arguments through `cmd`, which strips `^`, so `--targets ^HSI` arrives
as `HSI`. The CLIs map `HSI` and `GSPC` back to `^HSI` and `^GSPC`. You can also write `^^HSI`
or call the env's own `python.exe` directly.

```powershell
# Collect headlines now (every source's latest items)
python -m stock_advisor.news.collect --recent
python -m stock_advisor.news.collect --backfill --source guardian --start 2020-01-01

# Build history: all long-history sources, then score, categorize and cluster. Resumable.
python scripts/backfill_news.py                 # runs for hours; one at a time (lock file)
python scripts/backfill_news.py --status        # progress per source
python scripts/backfill_news.py --max-minutes 90
# Re-apply the current category rules to stored items (back up news.db first; needs the lock)
python scripts/recategorize_news.py --dry-run   # old -> new category counts, writes nothing
python scripts/recategorize_news.py             # update changed rows and their events

# Current events, similar past events, predicted moves, actions
python -m stock_advisor.news_cli                # one-shot, last 24 h from the store
python -m stock_advisor.news_cli --collect      # fetch and score first
python -m stock_advisor.news_cli --watch        # keep polling; prints new severe events
python -m stock_advisor.news_cli --watch --no-alerts   # watch without Telegram (and without labels and web search)

# Triggered web search (paid, under SEARCH_MONTHLY_CEILING_USD); the watcher runs it after each slow poll
python -m stock_advisor.search_cli status       # this month's search cost against the ceiling
python -m stock_advisor.search_cli run --limit 1   # search triggers of the last 2 hours now

# Walk-forward backtest; saves data/cache/news/model/results.json and fitted.pkl
# (the models the watcher, report and dashboard load; they never fit themselves)
python -m stock_advisor.news_backtest_cli
# Refit and save only fitted.pkl from the cached reactions (no backtest; results.json unchanged)
python -m stock_advisor.news_backtest_cli --fit-only

# Record today's 1-minute and 60-minute bars (Yahoo keeps 1m for only ~30 days); no arguments.
# Nightly steps: minute bars, stock-loan rates, analyst ratings (limit 20 min), option-chain summaries (limit 30 min), price refresh, labels, proven recommendations
python scripts/record_minutes.py

# Dated S&P 500 additions and removals (Wikipedia + fja05680/sp500) -> data/cache/index_changes/
python scripts/load_index_changes.py

# Daily bars (Alpaca, adjusted) of every S&P 500 member since 2016, guarded -> data/cache/universe/
python scripts/load_universe.py

# Today's stock-loan rate per watchlist stock (Futu get_margin_ratio, read-only) -> data/cache/borrow_rates/,
# one row per stock and day. The 22:00 recorder runs it every night; this is a read by hand.
# On by default; FUTU_BORROW_RATES=0 in .env switches it off. OpenD closed or refusing: one log line, no error.
python scripts/load_borrow_rates.py
```

Predictions also appear as a `news` column in `python -m stock_advisor.cli` and in the **News** tab
of `streamlit run app.py`.

### Scheduled tasks (Windows)

The watcher and dashboard tasks come from `service.json` through the shared service script (`install`, `restart`, `status`: `$env:USERPROFILE\OneDrive\Documents\workspace\repo\.claude\tools\svc.ps1 <action> -Project stock [-Service watcher|dashboard]`). Two scripts register the timed tasks; each replaces its task if you run it again.
All run headless (`conhost.exe --headless`, no window) and need no administrator rights.
`scripts\run_watcher.ps1` and `scripts\run_dashboard.ps1` find the `stock_advisor` env's python
under `$env:USERPROFILE` (miniconda3, then anaconda3); pass `-Python <path>` to use another one.

| Script | Task name | When |
|---|---|---|
| `service.json` (`dashboard`) | `stock_advisor_dashboard` | at login, `streamlit run app.py` on fixed port 8502 (hk-estate holds 8501), restarted if it stops |
| `scripts\register_recorder_task.ps1` | `stock_advisor_minute_recorder` | daily 22:00, saves minute bars |
| `scripts\register_backfill_task.ps1` | `stock_advisor_news_backfill` | daily 02:00, continues the backfill |
| `service.json` (`watcher`) | `stock_advisor_news_watcher` | at login, runs `news_cli --watch`, logs to `data\cache\news\watcher_log.txt` |

```powershell
powershell -NoProfile -File $env:USERPROFILE\OneDrive\Documents\workspace\repo\.claude\tools\svc.ps1 install -Project stock -Service watcher
Start-ScheduledTask -TaskName stock_advisor_news_watcher
Get-ScheduledTask stock_advisor_news_watcher
# remove a task
Unregister-ScheduledTask -TaskName stock_advisor_news_watcher -Confirm:$false
```

Memory guard: the watcher and the dashboard exit (code 86) when they use more private memory than
a limit, and their wrapper scripts restart them. Set the limit in GB with
`STOCK_ADVISOR_WATCHER_MEMORY_GB` (default 8) and `STOCK_ADVISOR_DASHBOARD_MEMORY_GB`
(default 10), in the environment or `.env`. Each watcher `cycle:` log line ends with
`memory <MB> MB (<change>)`; a warning follows 10 cycles in a row of growth above 20 MB each.

### How to read the output

- **Predicted move**: for each target, 1m, 1h and 1d returns with an 80% range, for example
  `1d -1.20% (80% range -3.00% to +0.60%)`.
- **`⚠ unproven`**: the backtest has not shown, on held-out later years, that this target and
  horizon beats chance. Treat the number as a note, not a signal. It never changes the
  price-based recommendation.
- **`news backtest passed; not the five gates`**: a target and horizon passes the news
  backtest when it has at least 30 out-of-sample events
  on at least 250 distinct trading days (events on one day share one market move), an
  absolute Welch t-stat of at least 2 and a hit rate above 50%. This test is far weaker than
  the signals bench's five gates, so the screen never calls it proven. The backtest table (the
  command and the dashboard's "Backtest results") shows it as `passed news backtest` (yes or
  no), with a line saying a pass is not the five gates. An "add" that passed it
  moves the price-based recommendation one step up (never toward SELL) (default awaiting your confirmation, see
  `docs/decisions.md`).
- **Action**: predicted 1-day move at or above +1.5% says add; otherwise hold. A predicted drop
  never gives sell advice and shows no exit window (the owner, 2026-12-05). The threshold is `NEWS_ACTION_THRESHOLD_PCT` in `stock_advisor/config.py`.
- **Window**: "exit within 1-3 days" comes from when similar past events' price paths peaked.
  "no reversal within 10 days" means the move had not reversed in the history.
- **`n/a`**: too little history to predict. Run the backfill and the backtest first.

More detail: [docs/architecture.md](docs/architecture.md) and
[docs/known-issues.md](docs/known-issues.md).

## Backtest results

**No valid backtest yet, and no result is proven.** The run of 2026-10-29 published here
earlier measured the wrong thing. Valid 1-day reactions existed only for events of 22-27 Oct
2026, so each test measured what the market did on those 3-4 trading days, not what news
did. The news history covers 1990-2002 and 2026 so far, and the cached daily prices started
in 2006 until Task 6.2i (in `docs/plans/`) fixed that.

Next: the price fix ("max" now means all of Yahoo's history), a rebuilt reaction table, and a
rerun of the backtest under the 250-day rule (a result needs events on at least 250 distinct
trading days). The results will replace this note.

Reproduce (needs the news backfill first; writes `data/cache/news/model/results.json`):

```powershell
python -m stock_advisor.news_backtest_cli
```

The price-indicator backtest (`python -m stock_advisor.validate_cli`) prints its table and
saves no results file, so no numbers from it are listed here.

## Project layout

```
app.py                  Streamlit interactive app (report + Portfolio tab + News tab + per-symbol trend charts)
scripts/
  backfill_news.py       resumable news history backfill (+ --status)
  link_history.py, label_history.py, load_insider.py   one-time history jobs: links, Haiku labels (batch), Form 4
  load_fundamentals.py   SEC quarterly diluted EPS and revenue, dated by first filing -> data/cache/fundamentals/
  load_analyst_ratings.py  Yahoo analyst upgrades and downgrades of US watchlist stocks, kept as first seen -> data/cache/analyst_ratings/
  load_13f.py            SEC 13F fund holdings per US stock and quarter, dated by filing (queue: load_13f_job.ps1) -> data/cache/holdings_13f/
  record_minutes.py      daily 1m and 60m price recorder
  register_*_task.ps1    register the timed tasks; run_watcher.ps1 / run_dashboard.ps1 are the wrappers service.json runs
docs/                    architecture.md, known-issues.md, decisions.md, open-items.md, plans/
stock_advisor/
  news/                  news module: sources/, store, link, label, scoring, categories, events,
                         reactions, model, window, analysis, collect, notify, digest
  news_cli.py            current events, predictions, --watch
  news_backtest_cli.py   walk-forward backtest of the news model
  market_data.py       Yahoo Finance loading (yfinance), with a local disk cache
  price_analysis.py    z-score / percentile-rank valuation vs. own history
  indicators.py         wider range of time-series metrics (RSI, Bollinger, momentum, ...)
  validation.py          backtests each metric against realized forward returns
  correlation.py        return correlation across requested symbols
  portfolio.py          load/aggregate user holdings; portfolio JSON schema
  transactions.py        parse transaction-history CSV into net positions
  recommendation.py     combine valuation + correlation + portfolio -> action
  watchlist.py, calendars.py, price_store.py, quality.py, price_sources/, prices_cli.py,
  price_compare.py       the price store (see docs/architecture.md)
  accounts.py, fees.py, analyzer.py, risk.py, analyze_cli.py   the portfolio analyzer
  ideas.py, ideas_cli.py, rule_backtest.py   draft, approve and test shared stock ideas
  suggestions.py                             shared stock ideas as suggestions for the signals bench
  signal_vote.py, review_tone.py             test kinds for layered setups and review tone
  report.py             orchestrates the pipeline into a report DataFrame
  cli.py                command-line entrypoint
  validate_cli.py        metric-backtesting command-line entrypoint
tests/                  unit tests (synthetic data, no network calls)
sample_data/            example portfolio.json
```

## Tests

```bash
pytest
```

Tests use synthetic price data (no live network calls to Yahoo Finance).

## License

MIT; see [LICENSE](LICENSE).
