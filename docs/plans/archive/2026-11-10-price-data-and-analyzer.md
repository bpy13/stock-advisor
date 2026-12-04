# Archived sections of docs/plans/2026-11-10-price-data-and-analyzer.md (every task ticked)

## Phase 1 – Foundations (sonnet)

- [x] **Task 1.1: add the two new dependencies**
  - Result: installed exchange_calendars 4.13.2 and futu-api 10.12.7208; import OK, pip check clean, 389 tests pass, ruff clean.
  - Files: modify `environment.yml`, `requirements.txt`.
  - Add `exchange_calendars` (trading calendars) and `futu-api` (the only client for Futu's
    local gateway), pinned to the versions pip resolves. Install both into the existing env
    with `...\python.exe -m pip install`. Do not recreate the env.
  - Done when: `...\python.exe -c "import exchange_calendars, futu"` exits 0 (run it from a
    script file); the full test suite passes as before.
  - Notes: if either package fails to install or breaks a pinned package (pandas 3.1,
    numpy 2.5), do not downgrade anything. For calendars try `pandas_market_calendars`
    instead. For Futu, write the error on a `Result:` line and post an inbox question.

- [x] **Task 1.2: the watchlist file** `[parallel-ok]`
  - Files: create `config/watchlist.csv`, `stock_advisor/watchlist.py`,
    `tests/test_watchlist.py`.
  - `config/watchlist.csv` (tracked, Brian edits it): columns `symbol,market,kind,name`,
    Yahoo-style symbols. Rows: the Hang Seng Index members (start from
    `config.DEFAULT_HK_UNIVERSE`; check it against the constituent table on the English
    Wikipedia page "Hang Seng Index" and add or remove to match; write the page's revision
    date in a `#` comment line at the top); the S&P 100 members from the Wikipedia page
    "S&P 100" (this plan's reading of "the 100 largest US stocks"); index funds `2800.HK`,
    `2828.HK`, `3033.HK`, `SPY`, `QQQ` and the eleven sector funds in `config.NEWS_TARGETS`;
    indexes `^HSI`, `^GSPC`, `^NDX`; drivers `CL=F`, `^TNX`, `KWEB`, `HACK`, `CNY=X`; fx
    `HKD=X`.
  - `load_watchlist(include_holdings=True)` reads the file (skipping `#` lines) and adds the
    current holdings from `report.resolve_symbols_and_portfolio()` with kind `holding` when
    the file does not list them. A holding the file lists keeps the file's kind. Holdings
    are never written to the file.
  - Done when: `pytest -q tests/test_watchlist.py` passes (covers: comment lines, duplicate
    symbols rejected with the line number, holdings merged, unknown kind rejected); a script
    prints the row count per market and kind (expect HK stocks 75 to 95, US stocks 99 to 102).
  - Notes: read Wikipedia through its REST API with a descriptive User-Agent, once, by hand
    for this task; no code in the repo fetches it.
  - Result: 215 rows. HK stock 85, US stock 101, HK index fund 3, US index fund 13, indexes 3, drivers 5, fx 1. The HSI Wikipedia table lists 85 members although its text says 88. Six of the old DEFAULT_HK_UNIVERSE symbols are no longer in the table (0011, 0017, 2007, 2018, 6098, 9901). US share classes use Yahoo form (BRK-B).

- [x] **Task 1.3: trading calendars** — needs: Task 1.1
  - Result: calendars.py wraps XHKG/XNYS; bar starts filtered by real close; 7 tests pass.
  - Files: create `stock_advisor/calendars.py`, `tests/test_calendars.py`.
  - Wrap `exchange_calendars` (`XHKG` for market HK, `XNYS` for US). `sessions()` returns
    the session dates. `hourly_bar_starts()` returns the canonical hourly bars of a session,
    as UTC starts: HK 09:30, 10:30, 11:30, 13:00, 14:00, 15:00 Hong Kong time (a half day
    ends with the 11:30 bar); US 09:30 to 15:30 New York time, seven bars, the last one 30
    minutes (an early close at 13:00 ends with the 12:30 bar).
  - Done when: `pytest -q tests/test_calendars.py` passes. Tests pin known dates: 2025-12-24
    is a Hong Kong half day (3 bars); 2025-01-29 is a Hong Kong holiday (no session);
    2025-11-28 is a US early close (4 bars); a US summer and a US winter date give different
    UTC starts.
  - Notes: typhoon closures are not in the library. Do not model them: a typhoon day shows
    up as a `gap_before` flag, which is correct.

- [x] **Task 1.4: accounts, cash and limits** `[parallel-ok]`
  - Result: accounts.py, sample_data/accounts.json, 8 tests pass. Copy of sample to data/accounts.json not made (worktree has no data/); do it in the main folder.
  - Files: create `stock_advisor/accounts.py`, `sample_data/accounts.json`,
    `tests/test_accounts.py`.
  - File format (JSON), as in the sample: `{"accounts": [{"name": "example", "broker":
    "futu", "cash": {"HKD": 0, "USD": 0}, "trade_file": "data/transaction.csv"}],
    "limits": {"max_position_weight": 0.25, "min_trade_hkd": 10000,
    "whole_board_lots": true}}`. An account may have `"trade_file": null`. Brian's real
    accounts go only in `data/accounts.json`; never put them in the sample or in a test.
  - `load_accounts()` reads `data/accounts.json`, else `sample_data/accounts.json`. It
    rejects an unknown broker (not in `BROKERS`), negative cash, an unknown currency (only HKD and USD), and a
    weight outside 0 to 1, each with a message naming the field.
  - Done when: `pytest -q tests/test_accounts.py` passes. In the main project
    folder only: if `data/accounts.json` does not exist, copy the sample there (it is
    gitignored) so Brian has a file to fill in.
  - Notes: do not read or print an existing `data/accounts.json`.

- [x] **Task 1.5: fee tables for two brokers** — needs: Task 1.4
  - Result: fees.py; all worked totals match (HK 243.40/717.00/73.40/247.00, fund 203.40/33.40, US 30.05/4.04); round trip 1.217% HSB, 0.367% Futu for HK$20,000.
  - Files: create `stock_advisor/fees.py`, `tests/test_fees.py`.
  - The rates below were read from each broker's and regulator's own fee page on
    2026-11-10. Put each rate in one table at the top of the module
    with its source page and date in a comment. Cover market HK (kind `stock` pays stamp
    duty 0.1% a side, rounded up to a whole dollar; `index_fund` pays none; both pay the
    0.0085% levies and trading fee a side) and market US (SEC fee 0.00206% and FINRA fee
    US$0.000195 a share, minimum US$0.01, on sales). Brokers: Hang Seng Bank (HK 0.25%,
    minimum HK$100; US US$0.015 a share, minimum US$15); Futu (HK commission 0, platform fee
    HK$15 an order; US US$0.0049 a share minimum US$0.99, plus platform US$0.005 a share
    minimum US$1). Brian set Interactive Brokers aside for later (2026-11-10): build no
    table for it. Its rates are kept outside git for milestone 4.
  - Write the tests first, from these worked totals. A buy and a
    sell of HK$20,000 and of HK$100,000 of one HK stock must total: Hang Seng Bank 243.40
    and 717.00; Futu 73.40 and 247.00. The same for an
    HK index fund: 203.40 and 33.40 (HK$20,000). US, 25 shares at US$100, both sides:
    Hang Seng Bank 30.05 (its schedule lists only the SEC fee, so charge no FINRA fee
    there); Futu 4.04. Allow 0.01 for rounding.
  - Done when: `pytest -q tests/test_fees.py` passes.
  - Notes: currency conversion cost, the price spread and Hang Seng Bank's HK$25 monthly
    custody fee are not per-trade costs: expose the custody fee as a constant, leave the
    others out and say so in the module docstring.

## Phase 2 – The price store (sonnet)

- [x] **Task 2.1: store and quality flags** — needs: Task 1.3
  - Result: price_store.py and quality.py built; market derived from the symbol name; 13 tests pass, ruff clean.
  - Files: create `stock_advisor/price_store.py`, `stock_advisor/quality.py`,
    `tests/test_price_store.py`, `tests/test_quality.py`.
  - `write_bars` merges new raw bars into the stored raw file (new rows win on a duplicate
    index) and replaces the adjusted file whole. It then recomputes the flags and stores
    them in the raw file. `read_bars(adjusted=True)` returns adjusted prices with the raw
    file's flags; a source with no adjusted file returns raw prices.
  - `quality.flag_bars(bars, market, interval, tradable)`: `no_trade` = volume is 0 or
    missing (only when `tradable`, which is true for kinds stock, index_fund and holding);
    `big_move` = absolute close-to-close change above 40% (daily) or 20% (hourly);
    `gap_before` = number of calendar sessions (daily) or canonical bars (hourly) missing
    between the previous bar and this one. Symbols of market `OTHER` (futures, yields, fx)
    get `gap_before` 0.
  - Preferred source: `PREFERRED_SOURCES = {"HK": ("yahoo",), "US": ("yahoo",), "OTHER":
    ("yahoo",)}` in `price_store.py`; `read_bars(source=None)` returns the first source in
    the tuple that has the symbol. Task 2.9 changes the tuples.
  - Done when: both test files pass. Tests cover: append then re-append the same bars
    (no duplicates); an adjusted file replaced by a rescaled one (old values gone); each
    flag on a hand-made series; a daily series with one missing session; reading a symbol
    held by the second source only.
  - Notes: file names replace `.` and `^` and `=` with `_`. The store root comes from one
    module constant so tests point it at `tmp_path`.

- [x] **Task 2.2: Yahoo into the store, and the prices CLI** — needs: Task 1.2, Task 2.1
  - Files: create `stock_advisor/price_sources/__init__.py`,
    `stock_advisor/price_sources/yahoo.py`, `stock_advisor/prices_cli.py`,
    `tests/test_price_source_yahoo.py`, `tests/test_prices_cli.py`.
  - `yahoo.fetch`: daily = one `yf.Ticker(symbol).history(period="max", interval="1d",
    auto_adjust=False, repair=True)` call; raw = Open/High/Low/Close/Volume, adjusted = the
    same bars scaled by `Adj Close / Close`. Hourly = `interval="60m"` for the last 729
    days, regular session only, re-indexed to the canonical bar starts of Task 1.3 (drop
    bars that match no canonical start and count them). Yahoo's hourly bars have no adjusted
    form: return `None`. Hourly bars exist only for markets HK and US.
  - `python -m stock_advisor.prices_cli refresh [--source yahoo] [--interval 1d|60m]
    [--limit N]` walks the watchlist with at least 0.5 s between calls, continues after a
    failed symbol, and prints one summary line (symbols done, failed, bars added). `status`
    prints `price_store.status()` grouped by market, without symbols.
  - Done when: the two test files pass (yfinance is faked); `prices_cli refresh --source
    yahoo --interval 1d --limit 5` then `prices_cli status` run for real and show 5 symbols
    with a first bar before 2010.
  - Notes: sources register in a dict in `price_sources/__init__.py`; Tasks 2.3 and 2.4
    each add one line there, in separate commits.

- [x] **Task 2.3: Alpaca source (code and tests)** — needs: Task 2.2
  - Result: alpaca.py built (paging, sip-to-iex fallback, 30-minute to hourly build); 6 tests pass, ruff clean.
  - Files: create `stock_advisor/price_sources/alpaca.py`,
    `tests/test_price_source_alpaca.py`, `tests/fixtures/alpaca_bars.json`; modify
    `stock_advisor/price_sources/__init__.py`, `.env.example` (add blank
    `ALPACA_API_KEY=` and `ALPACA_API_SECRET=` with a one-line comment).
  - Use `requests` against `https://data.alpaca.markets/v2/stocks/bars` (headers
    `APCA-API-KEY-ID`, `APCA-API-SECRET-KEY`; follow `next_page_token`). Daily:
    `timeframe=1Day`, once with `adjustment=raw` and once with `adjustment=all`. Hourly:
    fetch `timeframe=30Min` and build the canonical US bars of Task 1.3 from them (open of
    the first half hour, close of the last, high, low, summed volume); regular session only.
    Try `feed=sip` first; on a 403 or 422 that names the subscription, use `feed=iex` and
    remember the choice for the run. Only market US symbols of kind stock, index_fund or
    holding; skip the rest.
  - Done when: the test file passes (HTTP faked: paging, the feed fallback, the 30-minute
    to hourly build, a missing key gives a clear error that names the two variables).

- [x] **Task 2.4: Futu source (code and tests)** — needs: Task 1.1, Task 2.3
  - Result: futu.py built (paging, 60 per 30 s limiter, quota stop, closed-port error, end-to-start hourly mapping, HK only); 7 tests pass, ruff clean. Hourly end-label assumption still unverified (Task 2.8).
  - Files: create `stock_advisor/price_sources/futu.py`, `tests/test_price_source_futu.py`;
    modify `stock_advisor/price_sources/__init__.py`.
  - Connect `futu.OpenQuoteContext(host="127.0.0.1", port=11111)`; the gateway (Futu OpenD)
    runs on Brian's PC under his login, so the code holds no credential. If the port is
    closed, raise one clear error ("Futu OpenD is not running") that `prices_cli refresh`
    reports and survives. Use `request_history_kline` with `KLType.K_DAY` and
    `KLType.K_60M`, `AuType.NONE` for raw and `AuType.QFQ` for adjusted, paging on
    `page_req_key`, at most 60 requests in 30 seconds. Map `0005.HK` to `HK.00005`.
    Re-index hourly bars to the canonical HK bar starts (Futu labels a bar by its end time,
    in Hong Kong time: Task 2.8 verifies this on real data).
  - Quota: the lowest account tier allows history for 100 different stocks in a rolling
    period. Fetch in this order: holdings, index funds, then the Hang Seng Index members.
    Before fetching, call `get_history_kl_quota`; stop when none is left and report how many
    symbols wait.
  - Done when: the test file passes with a fake quote context (paging, the rate limit, the
    symbol mapping, bar-end to bar-start, the quota stop, the closed-port error).
  - Notes: needs Task 2.3 only because both edit `price_sources/__init__.py`.

- [x] **Task 2.5: first full Yahoo load** — needs: Task 2.2
  - Files: none (a live run).
  - Run `prices_cli refresh --source yahoo --interval 1d`, then `--interval 60m`, for the
    whole watchlist, in the background, logging to `data/cache/store/refresh_log.txt`.
  - Done when: `prices_cli status` shows, for Yahoo daily, at least 95% of the watchlist
    symbols; write on the `Result:` line the symbol counts, failed count, total flag counts
    per market and the store's size on disk (no symbols).
  - Result (slot 1, 2026-11-10): daily 215 of 215 symbols (HK 89, US 119, other 7), 0 failed, 1,607,784 bars. Hourly 208 symbols (HK 89, US 119), 3 failed (no bars returned), store 144 MB. Flags (no_trade / big_move / gap): daily HK 5042 / 17 / 293, US 2113 / 186 / 0; hourly HK 1228 / 7 / 129079, US 430 / 43 / 2304. Fix found: Yahoo refuses a hourly window over 730 days, and the HK start date lands ahead of UTC, so every HK hourly fetch failed; `HOURLY_DAYS` is now 725. Finding: Yahoo's HK hourly bars start at :30 all day (13:30, 14:30, 15:30) but the canonical grid has 13:00, 14:00, 15:00, so about half the HK hourly bars are dropped and the gap count is huge; Task 2.9 should weigh this against Futu.

- [x] **Task 2.6: nightly refresh, and the minute recorder's size** (slot 1 only) — needs: Task 2.5
  - Result (slot 1, 2026-11-11): real run of scripts/record_minutes.py exit 0 in 41 min; the log has one line per source: yahoo done=423 failed=3 bars_added=119; alpaca done=0 failed=426 (keys missing); futu done=0 failed=426 (OpenD not running). Minute store `1m/`: 38 files, 9,535,493 bytes, 390,425 rows, 32 trading days (2026-09-28 to 2026-11-10), about 2.1 MB per stock per year (mixed HK and US; 37 news targets plus holdings). Bug found for Task 2.7: `price_sources/alpaca.py` reads `os.environ` directly and never loads `.env`, so Alpaca reports its keys missing even though Brian added them; use `news.settings.get_setting`.
  - Code merged (slot 2, 2026-11-11); live run done by slot 1.
  - Files: modify `scripts/record_minutes.py`, `tests/` file that covers it (create
    `tests/test_record_minutes.py` if none exists).
  - After the script's existing 1-minute and 60-minute recording (unchanged), it runs the
    store refresh for every source, daily then hourly, each source in its own try block so
    one failure does not stop the rest, and adds one line per source to the recorder log.
    The scheduled task `stock_advisor_minute_recorder` already runs this script at 22:00;
    do not re-register it.
  - Measure the minute recorder's stored size: bytes and rows under
    `data/cache/prices_intraday/1m/`, days covered, and the size per stock per year this
    implies. Write the numbers on the `Result:` line.
  - Done when: the test passes (sources faked: one raises, the others still run); one real
    run of the script ends with exit code 0 and the log shows a line per source.

- [x] **Task 2.7: Alpaca live load** (slot 1 only) — needs: Task 2.3, Task 2.5
  - Result (slot 1, 2026-11-11): the sip feed answered (no fallback to iex). Daily 117 of 117 US stocks and funds, first bar 2016-01-04; hourly 117 of 117, first bar 2016-01-04 14:30 UTC, last 2026-11-10; flags: daily no_trade 11 / big_move 42, hourly big_move 110 / gap 3552. Fixes: keys now read with `get_setting` (loads `.env`); Alpaca spells share classes `BRK.B`, so `_api_symbol` maps Yahoo `BRK-B`; the after-hours filter now runs in one pass. Finding: the hourly load is network-bound, about 110 requests (1.2 s each) and 2 to 5 minutes per symbol, so a full first load takes about 3 hours with 3 threads; later refreshes pass a start date and are short.
  - Waits for Brian to create a free Alpaca account and put the two keys in `.env`
    (`docs/inbox.md`). If Brian reports that Alpaca refused the sign-up,
    this task instead extends the Futu source to US symbols (`US.AAPL`) and Task 2.8 loads
    them; note that the Futu quota then has to cover about 215 stocks.
  - First fix (found by slot 1, 2026-11-11): `stock_advisor/price_sources/alpaca.py` line 30
    reads the keys with `os.environ.get` and never loads `.env`, so it reports them missing.
    Read them with `news.settings.get_setting` (it loads `.env`), with a test. Never print them.
  - Run `prices_cli refresh --source alpaca` for daily and hourly bars.
  - Done when: `prices_cli status` shows Alpaca daily and hourly bars for at least 95% of
    the US stocks and funds; the `Result:` line says which feed answered (sip or iex) and
    the first hourly bar's date.

- [x] **Task 2.8: Futu live load** (slot 1 only) — needs: Task 2.4, Task 2.5
  - Result (slot 1, 2026-11-12): bar labelling verified on 0388.HK, 9 to 10 Nov: Futu labels hourly bars by END time (10:30, 11:30, 12:00, 14:00, 15:00, 16:00 HKT), as Task 2.4 assumed, so no mapping fix. Daily 89 of 89 HK symbols, first bar 2006-10-31 (not 20 years: Futu's daily history starts there for the earliest symbols); hourly 89 of 89, first bar 2018-11-06 (8 years). Flags: daily no_trade 177 / big_move 25 / gap 783; hourly 3179 / 27 / 1218. Quota: 211 left of 300, 89 used, 0 symbols waiting. US symbols are skipped (HK only), so US stays on Alpaca. Note: a background shell is stopped after about 10 minutes, so the daily load was run twice; the store merges, so reruns are safe. Netstat shows no listener for OpenD's port (blank state); test with `futu.OpenQuoteContext` instead. 484 tests pass, ruff clean.
  - 2026-11-12 14:12, orchestrator: OpenD works. Check it with futu.OpenQuoteContext(host="127.0.0.1", port=11111).get_global_state() (ret 0, qot_logined True), not netstat: netstat does not show its port as listening.
  - 2026-11-12, orchestrator: Brian logged in to Futu OpenD (GUI 10.12.7208); it listens on 127.0.0.1:11111. If OpenD is closed when you run, post an inbox question asking Brian to open it; do not start it yourself.
  - First verify the bar labelling on one liquid stock and one recent full day: print the
    day's hourly `time_key` values and volumes (a Hang Seng Index member, not a holding) and
    fix the mapping if Futu's layout differs from Task 2.4's assumption. Then run
    `prices_cli refresh --source futu` for daily and hourly bars.
  - Done when: `prices_cli status` shows Futu bars for every symbol the quota allowed, with
    hourly bars reaching back at least 7 years for a stock listed that long; the `Result:`
    line gives the quota left and the number of symbols still waiting.

- [x] **Task 2.9: comparison report and the preferred source** (checkpoint) (slot 1 only) — needs: Task 2.7, Task 2.8
  - Result (slot 1, 2026-11-12): real run done; report `data/reports/price-comparison-2026-11-12.md`. Score = bars the source lacks plus big moves it misses (lower is cleaner). HK daily (89 symbols, 339,041 common bars): Yahoo 80, Futu 961, so Yahoo is cleaner. HK hourly (128,696 common): Yahoo 129,311 (its :30 bar grid does not match the canonical grid), Futu 4, so Futu is cleaner. US daily (117 symbols, 307,209 common): Yahoo 31, Alpaca 0. US hourly (403,318 common): Yahoo 2,283, Alpaca 1. Closes differ by more than 0.5% raw on 57,696 HK daily bars, and adjusted closes by more than 1% on 273,670 (the sources adjust differently). `PREFERRED_SOURCES` is now HK (futu, yahoo), US (alpaca, yahoo), OTHER (yahoo). The order is per market, not per interval, so HK daily now reads Futu although Yahoo scored better there (Futu's daily history starts 2006 against Yahoo's 2000); inbox checkpoint posted. 488 tests pass, ruff clean.
  - Result (slot 2, 2026-11-12): code merged. price_compare.py (compare_symbol, compare_all, totals, preferred_order, report_markdown), `prices_cli compare`; 7 tests pass, ruff clean. Still to do in the main folder (slot 1, needs data/): run `prices_cli compare`, set `PREFERRED_SOURCES` in price_store.py from the printed suggested order (`preferred_order`), write the per-market totals here, post the inbox checkpoint, tick the task.
  - Files: create `stock_advisor/price_compare.py`, `tests/test_price_compare.py`; modify
    `stock_advisor/prices_cli.py` (add `compare`), `stock_advisor/price_store.py`
    (`PREFERRED_SOURCES`).
  - For each market and interval, over the period both sources cover, per symbol: bars in
    one source only; bars where the closes differ by more than 0.5% (raw) and 1% (adjusted);
    `no_trade`, `big_move` and `gap_before` counts per source; big moves one source has and
    the other does not. `prices_cli compare` writes the per-symbol detail to
    `data/reports/price-comparison-<date>.md` and prints the per-market totals.
  - The cleaner source for a market and interval is the one with fewer missing bars plus
    unmatched big moves. Set `PREFERRED_SOURCES` accordingly, Yahoo last as the fallback.
  - Checkpoint: post the per-market totals and the chosen order to `docs/inbox.md` as a
    question with the chosen order as the default. Nothing waits on the answer.
  - Done when: the test file passes (two hand-made sources with known differences); the
    real run's per-market totals are on the `Result:` line.

- [x] **Task 2.10: preferred source per market and interval** (slot 1 only) — needs: Task 2.9
  - Result (slot 1, 2026-11-16): `PREFERRED_SOURCES` is now keyed by (market, interval): HK 1d yahoo then futu, HK 60m futu then yahoo, US both alpaca then yahoo, OTHER yahoo. Real store, 0005.HK: daily starts 2000-01-03 (was 2006-10-31, Futu); hourly starts 2018-11-06 (unchanged). Nothing stored derives from HK daily bars (analyzer and risk read the store live; the dashboard report cache is in memory, 1 hour). `price_compare.preferred_order` left as is (per market). 489 tests pass, ruff clean.
  - Decision: Brian, 2026-11-16: "b" (docs/decisions.md). Hong Kong daily reads Yahoo first, Hong Kong
    hourly reads Futu first; US stays Alpaca then Yahoo for both; OTHER stays Yahoo.
  - Files: modify `stock_advisor/price_store.py` (`PREFERRED_SOURCES` and the lookup that uses it),
    `tests/test_price_store.py`; `stock_advisor/price_compare.py` only if `preferred_order` must
    print the per-interval order.
  - Done when: tests pass showing that, for a Hong Kong symbol stored from both sources, a daily
    read returns the Yahoo file and an hourly read returns the Futu file; a symbol held by one
    source only still reads that source; US reads are unchanged; ruff is clean. On the real store
    in the project folder, the daily history of 0005.HK starts in 2000 (Yahoo), where it started
    in 2006 (Futu) before, and its hourly history is unchanged; write both start dates here.
  - Notes: never mix the two sources inside one history. If anything stored was computed from
    Hong Kong daily bars (a cache, a derived file), name it here and rebuild it.

## Phase 3 – The portfolio analyzer (sonnet)

Method choices below are fixed by this plan. Returns for risk work are weekly (Friday close
to Friday close) because Hong Kong and US sessions do not overlap; daily returns would
understate how much the two move together.

- [x] **Task 3.1: value, return and concentration** — needs: Task 1.4, Task 2.1
  - Result: analyzer.py (`summarize`, `load_summary`, `PortfolioSummary`) and 6 hand-checked tests pass. Weights are shares of the holdings (cash excluded); unpriced holdings are valued at cost and kept in the weights.
  - Files: create `stock_advisor/analyzer.py`, `tests/test_analyzer.py`.
  - Inputs: the trades of every account that has a `trade_file` (`transactions.
    load_transactions`), daily bars from `price_store.read_bars`, the cash in the accounts
    file, `HKD=X` for USD to HKD.
  - Outputs (one dataclass, `PortfolioSummary`, all money in HKD): value today (holdings
    plus cash); a daily value series of the holdings since the first trade; **return
    without the timing of deposits** = the chained daily return of the holdings, each day's
    return being the value-weighted adjusted-price return of what was held at the previous
    close; **return with the timing** = the yearly rate that sets the trades' cash flows and
    today's value to zero (scipy root finding); deepest fall of the chained index, with its
    start and end dates; yearly swing = standard deviation of daily returns × √252; weights;
    the three largest weights summed; effective number of holdings = 1 / Σ weight².
  - A holding with no price in the store is valued at cost, listed in
    `summary.unpriced`, and left out of the return series.
  - Done when: the test file passes. Write tests first with hand-checked numbers: two
    stocks, three trades, a known price path; a sale to zero; a USD holding converted; an
    unpriced holding.
  - Notes: the trade file records no cash and no dividends. So the returns cover the
    invested holdings only, and dividends count as reinvested. Say this in the docstring;
    the CLI and the dashboard repeat it in one line.

- [x] **Task 3.2: groups, risk shares and exposures** `[parallel-ok]` — needs: Task 2.1
  - Result: risk.py built; weekly_returns returns (frame, too_short list); 5 tests pass, ruff clean.
  - Files: create `stock_advisor/risk.py`, `tests/test_risk.py`.
  - `weekly_returns(symbols, years=3)` from adjusted daily bars; a symbol with under 52
    weeks is reported as too short and left out.
  - `groups(returns)`: average-linkage clustering (scipy) on distance 1 − correlation, cut
    at 0.5; returns lists of symbols.
  - `risk_shares(returns, weights)`: covariance by `sklearn.covariance.LedoitWolf`; share
    of holding i = weight_i × (Σ·weight)_i / (weightᵀ·Σ·weight). Shares sum to 1.
  - `exposures(returns, symbol)`: the market is `^HSI` for `.HK` symbols, `^GSPC`
    otherwise. Market beta = regression of the holding on its market. For each of the six
    drivers (oil `CL=F`, US rates `^TNX` as the weekly change in yield, China/HK tech
    `KWEB`, US tech `^NDX`, cyber security `HACK`, USD/CNY `CNY=X`), regress the holding on
    the market and the driver together (statsmodels OLS with HAC errors, 4 lags) and report
    the driver's coefficient and t-value. Mark a coefficient "clear" when |t| ≥ 2.
  - Done when: the test file passes on synthetic series with planted structure: two
    perfectly co-moving stocks land in one group; risk shares sum to 1 and a stock with
    twice the swing gets the larger share; a planted driver beta of 0.5 is recovered within
    0.1; a driver with no link gives |t| < 2 in a seeded test.

- [x] **Task 3.3: the analyzer CLI** — needs: Task 1.5, Task 3.1, Task 3.2
  - Result: analyze_cli.py and build_portfolio_report() built (from slot 3's salvaged draft, checked); 3 tests pass; real `cost` run prints 1.22% (Hang Seng Bank) and 0.37% (Futu); 471 tests pass, ruff clean. Real-portfolio run waits for Task 3.5.
  - Files: create `stock_advisor/analyze_cli.py`, `tests/test_analyze_cli.py`; add
    `build_portfolio_report()` to `stock_advisor/analyzer.py` (the one function the CLI and
    the dashboard both call).
  - `python -m stock_advisor.analyze_cli` prints the portfolio block, the per-holding table
    (weight, risk share, group, market beta, clear driver exposures) and the caveat line.
    `--save` also writes it to `data/reports/portfolio-<date>.md`.
    `python -m stock_advisor.analyze_cli cost --symbol 0005.HK --amount 20000` prints the
    cost of buying and of a round trip at each broker in `BROKERS`. The amount is the
    trade's value as given (no rounding to board lots here; milestone 4 adds that).
  - Done when: the test file passes (store and accounts faked); the `cost` command run for
    real prints 1.22% (Hang Seng Bank) and 0.37% (Futu) for the example above.

- [x] **Task 3.4: the dashboard Portfolio tab** — needs: Task 3.3
  - Result (slot 1, 2026-11-11): app.py has a Portfolio tab (Report, Portfolio, News): metrics, value chart with the deepest fall shaded, per-holding table, groups, caveat, cost-of-a-trade form; report cached 1 hour, cleared by Run report. 3 AppTest tests pass (tab renders, cash note, error leaves the News tab); 476 tests pass, ruff clean. Not yet seen in a real browser (Task 4.2).
  - Files: modify `app.py`; create or extend `tests/test_app_portfolio.py`.
  - Add a third tab "Portfolio" (tabs become Report, Portfolio, News) that renders
    `build_portfolio_report()`: headline numbers as metrics, the value and deepest-fall
    chart, the per-holding table, the groups, the caveat line, and a small "cost of a trade"
    form (symbol, amount) showing each broker. Cash of 0 in every account shows the
    note "Cash is not set: edit data/accounts.json". Cache the report for an hour
    (`st.cache_data`), cleared by the existing "Run report" button. A failure inside the
    tab shows `st.error` and must not hide the other tabs (render it the way the News tab is
    rendered before the report).
  - Done when: the Streamlit `AppTest` test passes with a faked report (tab renders, the
    cash note appears, an exception shows an error and the News tab still renders).

- [x] **Task 3.5: the analyzer on the real portfolio** (checkpoint) — needs: Task 2.5, Task 3.4
  - Files: none (a live run).
  - Run `analyze_cli --save` on the real data. Check and print pass or fail only: weights
    sum to 1 (±0.001); risk shares sum to 1; no NaN in the headline numbers; every holding
    is priced, too short, or listed as unpriced; the run takes under 60 seconds.
  - Checkpoint: post one inbox question asking Brian to read the saved report (give its
    path) and say whether any number looks wrong. Nothing waits on the answer.
  - Result (slot 1, 2026-11-11): all checks pass. 22 holdings: 19 priced, 0 too short, 3 unpriced (valued at cost). Weights sum to 1, risk shares sum to 1 (22 rows), no NaN in the headline numbers. Run time 56 s, close to the 60 s limit. Report saved to `data/reports/portfolio-2026-11-11.md`. Checkpoint question posted in the inbox.
  - Done when: all checks pass; the `Result:` line gives the counts (holdings priced, too
    short, unpriced) and the run time.
