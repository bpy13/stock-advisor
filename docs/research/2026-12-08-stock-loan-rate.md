# Where the real stock-loan rate can be read (round 17, Task 1.1, 2026-12-08)

Question: Brian decided on 2026-12-08 that the stock-loan rate for short sales is fetched, not
assumed (`docs/decisions.md`). Today `stock_advisor/fees.py` assumes 3% a year
(`MOOMOO_STOCK_LOAN_RATE`). This note finds where the real rate can be read.

Marks: **checked** = read in the installed package's source or on the named page this session;
**inferred** = my reading, not stated by a source. No live call was made: no OpenD connection,
no account query, no FTP download.

## 1. What the installed Futu API offers

Package: `futu` 10.12.7208 in the `stock_advisor` env (`site-packages/futu`). **checked**

### 1a. `OpenSecTradeContext.get_margin_ratio(code_list)`, the one call that returns a rate

- **Side:** trading, not quotes (`futu/trade/open_trade_context.py:973`, proto
  `Trd_GetMarginRatio`). **checked**
- **Needs:** OpenD running and logged in, and a **real** securities account: the code calls
  `_check_acc_id_and_acc_index(TrdEnv.REAL, 0, 0)` and sends `trdEnv = 1` (real) in the
  header (`futu/trade/trade_query.py:977`). There is no paper-account path. **checked**
- **Unlock:** not needed, as far as the docs say. The unlock page says live accounts must unlock
  "before calling Place Order or Modify or Cancel Orders"; the margin page's own example calls
  `get_margin_ratio` without `unlock_trade`. **checked** (both pages). That no unlock is needed
  for this query is **inferred**: no page says so in words.
- **Account type:** the pages do not say whether a cash account gets an answer. **inferred:** a
  cash account either gets an error or `is_short_permit = False`, since short selling needs a
  margin account.
- **Fields returned per stock** (`open_trade_context.py:1004`, `trade_query.py:1000`): **checked**
  - `is_short_permit` (bool): may this account sell the stock short.
  - `short_pool_remain` (float, shares): shares left in the broker's lending pool.
  - `short_fee_rate` (float): "Borrow rate". The doc says "This field is in percentage form, so
    20 is equivalent to 20%". Example values: Tencent (HK.00700) 0.89, Alibaba (HK.09988)
    0.95. **checked** (docs page). That it is a yearly rate is **inferred**: the field note does
    not say "per year", but moomoo's help pages quote the stock-loan rate as yearly (part 2), and
    0.89% fits a yearly rate for an easy-to-borrow large stock.
  - Margin ratios for long and short positions (`im_`, `mcm_`, `mm_`, `alert_` long/short), in
    percent. Not needed here.
  - A field the broker leaves out comes back as the string `'N/A'`, not a number
    (`trade_query.py:1000-1011`). **checked**
- **Limits:** at most 10 requests per 30 seconds per user, at most 100 stocks per request
  (docs page). **checked**. The watchlist's stocks fit in a few requests.
- **Markets:** the docs page says "Only HK stocks and US stocks are supported"; a later part of
  the same page mentions A-shares too. Both cover our two markets. **checked**
- **Which market per call:** one call serves one trading market, taken from the first code
  (`_get_trd_market_from_market`, `open_trade_context.py:989`). **inferred** from the code:
  Hong Kong and US stocks need separate calls, each with a context for that market.

A sample answer copied from the docs page is in
`tests/fixtures/futu_margin_ratio_doc_sample.json` (two rows, every column, as printed there).

### 1b. `OpenSecTradeContext.acctradinginfo_query(...)`: shares one may short, no rate

- Trading side; returns `max_sell_short` ("maximum quantity can be shorted", whole lots) and
  `max_buy_back` (`open_trade_context.py:898`, `:924`). **checked**
- Needs a real account and a price; one stock per call; 10 requests per 30 seconds per account;
  "Cash account request options are not supported" (docs page). **checked**
- It depends on the account's buying power, so it says what Brian could short now, not what the
  stock costs to borrow. Not useful for the cost. **inferred**

### 1c. Quote-side calls: short activity, no rate

These are on `OpenQuoteContext` and need only the quote login. None returns a borrow rate.
**checked** (source)
- `get_short_interest(code)` (`open_quote_context.py:6206`): US shares short, days to cover;
  Hong Kong aggregated short positions.
- `get_daily_short_volume(code)` (`:6144`): daily short-sale volume, US and Hong Kong.
- `get_short_selling_rank(market, ...)` (`:4891`): a ranking of short-selling changes.
These overlap with the SFC short positions the project already stores; they are signals, not
costs.

## 2. Public pages with the same figures

- **moomoo help pages.** They give the formula, not a per-stock rate: interest = market value of
  borrowed shares × stock-loan rate × days borrowed ÷ days in the year; Hong Kong uses 365
  days, US 360; interest accrues per calendar day and is taken at month end; "the short selling
  interest rate varies by stock", and the rate is shown when placing an order or on the
  statement (search results for moomoo support pages topic9_126 (Malaysia) and topic5_205
  (Singapore)). **checked** from search-result text, pages not opened in full. This matches the
  2026-12-06 note in `fees.py` ("Varies for different stocks"). No moomoo page found publishes a
  per-stock rate. moomoo.com's robots.txt allows crawling; its terms of use were not read.
- **HKEX, "List of Designated Securities Eligible for Short Selling".** Dated HTML pages
  (`https://www.hkex.com.hk/eng/market/sec_tradinfo/ds<yyyymmdd>.htm`): stock code, short name,
  tick-rule exemption. It says which stocks may be sold short, with no rate and no lendable
  shares. **checked** (search results). **Not proposed:** HKEX's terms of use (section 5) forbid
  "programmatic, scripted or other mechanical means" of access (read 2026-11-26; see
  `docs/known-issues.md`).
- **Interactive Brokers' public short-stock file** (FTP user `shortstock`, no password; files such
  as `usa.txt`, `hongkong.txt`): per stock, an indicative fee rate (yearly percent) and shares
  available, updated during the day (IBKR knowledge-base article "Monitoring Stock Loan
  Availability", search-result text). **checked** for the content; IBKR's terms for scripted use
  of the file were **not read** (the campus page answered 403). It is IBKR's own lending rate,
  not moomoo's: moomoo borrows through its own lenders and may charge more or less.
  **inferred.** Usable only as a cross-check, and only after its terms are read.
- **iBorrowDesk** republishes the IBKR file; its terms could not be read. Not proposed.
- **US exchanges, SEC, FINRA:** they publish short interest and short volume, not a borrow rate
  per stock. **inferred** (no such page found; FINRA's terms were already ruled out in 2026-10).

## 3. What "the real rate" can and cannot mean

- `get_margin_ratio` gives **today's** rate per stock for Brian's account. It has no date
  argument and no history. **checked** (the request has only the account header and the codes).
- So the tool can use the real rate for **today's** recommendations: the long-short version of a
  pairs signal can show "borrowing this stock costs 0.89% a year now", and refuse a short when
  `is_short_permit` is false or `short_pool_remain` is below the size.
- A **backtest** cannot use past real rates, because none are stored anywhere we may read.
  Options for the past (**inferred**):
  - use the rate fetched today for every past day: honest for easy-to-borrow large stocks,
    whose rate moves little; it understates cost in squeezes, when hard-to-borrow rates jump
    (the dates when short signals often fire);
  - or, from the first fetch on, store each day's rate, so that later tests use real past rates
    from that date; older history stays an assumption.
- The pool and the permit change during the day; a stored daily value is a snapshot.
- For gate 3's long-short report this means: the borrow cost line becomes "today's moomoo rate,
  applied to the whole history", marked as such, with the old assumed 3% and the margin rates
  kept as stress cases. **inferred**

## 4. Recommendation

Use `get_margin_ratio` through Futu OpenD, once a day after the close, for the watchlist's Hong
Kong and US stocks, storing `short_fee_rate`, `is_short_permit` and `short_pool_remain` with the
date. Brian must do once: keep OpenD logged in with his moomoo securities account that is
enabled for short selling (a margin account), so the trading side answers; no trade unlock is
needed, and no worker logs in or calls it before he says the account is ready. The rate for
every day before the first fetch, and for any stock that returns `'N/A'`, stays an assumption
(today's rate carried back, with 3% a year as the fallback), and each report says so.
