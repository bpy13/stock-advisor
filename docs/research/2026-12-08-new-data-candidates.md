# New data worth testing (round 19, Task 1.2, 2026-12-08)

Rounds so far tested price rankers, news by kind and tone, insider buying (Form 4), SFC short
positions, CFTC futures positioning, 8-K filings, results surprises and index changes
(`docs/ledger/signals.csv`, 263 rows). This note looks for data no round has used.

Marks: **checked** means read on the named page this run (2026-12-08). **inferred** means my
reasoning or memory, not read this run. No data set was downloaded and no account was created.
The watchlist has 118 US and 89 Hong Kong stocks (`config/watchlist.csv`, **checked**).

## 1. SEC Form 13F institutional holdings (US)

- **What it is.** Managers with over US$100 million file their US stock holdings each quarter.
  The SEC publishes the XML part of every 13F as quarterly zip data sets. (**checked**, except
  the US$100 million line: **inferred**)
- **Published reason.** Chen, Jegadeesh and Wermers (2000, JFQA 35(3)): "stocks purchased by
  funds have significantly higher returns than stocks they sell", while "stocks widely held by
  funds do not outperform other stocks." So the signal is the change in holdings, not the level.
  (**checked**, ideas.repec.org/a/cup/jfinqa/v35y2000i03p343-368_00.html)
  Sias and Starks (2006, Journal of Business 79(6)): institutional trading has "both temporary
  and permanent price effects" tied to information. (**checked**, ideas.repec.org/a/ucp/jnlbus/v79y2006i6p2869-2910.html)
- **Source and terms.** sec.gov/dera/data/form-13f. The data sets are "presented without change
  from the 'as-filed' submissions". SEC fair-access page (sec.gov/os/accessing-edgar-data):
  "Current max request rate: 10 requests/second", "Please declare your user agent in request
  headers", and "Download only what you need". The project already follows these for Form 4
  and 8-K. (**checked**)
- **History and updates.** July 2013 to August 2026. "The data sets will be updated
  quarterly"; since March 2024 they cover three-month windows ending February, May, August and
  November. (**checked**)
- **Known when.** A 13F is due 45 days after quarter end (**inferred**). The data set is
  published later still, so the date to use is each filing's EDGAR filing date: EDGAR's index
  lists "date filed" for every filing (**checked**). Whether the data set itself carries a
  filing date field is not known: the readme PDF could not be read this run.
- **Coverage.** All 118 US watchlist stocks are large and widely held (**inferred**). No Hong
  Kong coverage, except the few HK firms with US listings (**inferred**).
- **Work to load.** One loader for the quarterly zips (about 50 files since 2013), a CUSIP to
  ticker map (the project has none; FTD files carry both and could supply one), and a
  per-stock "net change in manager count and shares" table dated by filing date. About two
  worker tasks (**inferred**).
- **What could go wrong.** The quarter-end snapshot is stale by 45 to 135 days when known. Big
  index funds dominate share changes, so manager counts may be the cleaner measure. The SEC
  says "we cannot guarantee the accuracy of the data sets". Amended filings duplicate rows
  (**inferred**). Daily rank tests on a quarterly signal have few independent periods: only
  about 50 quarters.

## 2. Analyst rating changes (upgrades and downgrades)

- **What it is.** Dated broker upgrades and downgrades per stock, from Yahoo through the
  `yfinance` library the project already uses (`Ticker.upgrades_downgrades`). (**inferred**:
  not called this run)
- **Published reason.** Womack (1996, Journal of Finance 51(1)): after buy recommendations the
  mean drift is "+2.4 percent"; "for sell recommendations, the drift is larger (-9.1 percent)
  and extends for six months." "Analysts appear to have market timing and stock picking
  abilities." (**checked**, ideas.repec.org/a/bla/jfinan/v51y1996i1p137-67.html)
- **Source and terms.** Yahoo Finance via `yfinance`. Yahoo's terms on scripts were not read
  this run; the project already reads prices and news from Yahoo the same way (**inferred**).
  A build task must read the terms first.
- **History and updates.** Yahoo lists grade changes back many years for US large caps, updated
  as brokers publish (**inferred**). A probe of one ticker would settle the depth.
- **Known when.** The listed date is the publication date (**inferred**). Many changes come out
  before the open, so the first tradable price is that day's open (**inferred**).
- **Coverage.** Most of the 118 US stocks (**inferred**). Hong Kong coverage on Yahoo is likely
  thin, as with Yahoo news (`docs/known-issues.md`: Search finds no Hong Kong headlines).
- **Work to load.** One adapter and a cache file per stock; event dates feed the existing event
  study. About one worker task (**inferred**).
- **What could go wrong.** The news signals may already hold many of these events
  (`news_deal_rating` failed in the ledger), so the new data may repeat a failed test. Yahoo may
  keep only the latest change per broker, which would drop history (**inferred**). The effect is
  from 1989 to 1991 data and may have shrunk since.

## 3. Option-implied signals (put/call and volatility smirk), recorded from now

- **What it is.** Per stock, the gap between put and call implied volatility, and put against
  call open interest, read daily from Futu OpenD snapshots.
- **Published reason.** Xing, Zhang and Zhao (2010, JFQA 45(3)): "The shape of the volatility
  smirk has significant cross-sectional predictive power for future equity returns"; the
  steepest smirks "underperform stocks with the least pronounced volatility smirks in their
  options by 10.9% per year on a risk-adjusted basis." (**checked**,
  ideas.repec.org/a/cup/jfinqa/v45y2010i03p641-662_00.html)
  Pan and Poteshman (2006, RFS 19(3)): "Stocks with low put-call ratios outperform stocks with
  high put-call ratios by more than 40 basis points on the next day and more than 1% over the
  next week." Their signal uses buyer-opened volume, which Futu does not give. (**checked**,
  ideas.repec.org/a/oup/rfinst/v19y2006i3p871-908.html)
- **Source and terms.** Futu OpenAPI, the project's own account. `get_market_snapshot` returns
  `option_open_interest`, `option_implied_volatility` and the greeks; "Up to 400 targets can be
  requested each time"; "A maximum of 60 requests every 30 seconds". `get_option_chain`
  returns only "static information" and "does not support the query of expired option chains".
  (**checked**, openapi.futunn.com quote pages)
- **Quote rights.** Hong Kong options: "Global users: LV1 market quotes for free". US options:
  LV1 free above "Total assets greater than $3000", else "Purchase OPRA Options Real-time
  Quote". Whether LV1 snapshots include implied volatility is not documented. (**checked**,
  openapi.futunn.com/futu-api-doc/en/intro/authority.html)
  HKEX's option files are out: its terms forbid scripted access (`docs/known-issues.md`).
- **History and updates.** None: recording starts on day one. A daily cross-section of 200
  stocks needs about 12 months for the 5-day test to have about 50 non-overlapping periods
  (**inferred**).
- **Known when.** At the snapshot time; the next tradable price follows (**checked** by
  construction).
- **Coverage.** All 118 US stocks have listed options (**inferred**). Hong Kong: HKEX lists
  options on roughly 100 underlyings, most of them index members, so most of the 89
  (**inferred**).
- **Work to load.** A daily recorder in the 22:00 minute-recorder task: list near-month chains,
  snapshot about 20 contracts per stock, store one row per stock and day. One worker task plus
  slot 1 for the live run (**inferred**).
- **What could go wrong.** LV1 may lack implied volatility, which would need a paid card. US
  option quotes may need assets over US$3,000 at Futu. Chain listing is rate-limited to 10
  calls per 30 seconds, about 10 minutes for 200 stocks (**inferred** from the summarised
  limit). A year passes before any test.

## 4. Wikipedia page views per company

- **What it is.** Daily views of each company's English Wikipedia article.
- **Published reason.** Moat et al. (2013, Scientific Reports 3:1801): "data on changes in how
  often financially related Wikipedia pages were viewed may have contained early signs of stock
  market moves." Rises in views came before Dow Jones falls. The paper trades only the Dow
  Jones index, never a single stock. (**checked**, pmc.ncbi.nlm.nih.gov/articles/PMC3647164/)
  The per-stock claim rests on Da, Engelberg and Gao (2011, Journal of Finance), whose
  abstract could not be read this run (**inferred**).
- **Source and terms.** Wikimedia Analytics API, `.../metrics/pageviews/per-article/{project}/
  {access}/{agent}/{article}/daily/{start}/{end}`. "Data provided by the API is available
  under the CC0 1.0 license". "The API requires an HTTP User-Agent header for all requests";
  an unauthenticated bot with a compliant User-Agent gets 200 requests per minute. No key or
  account. (**checked**, doc.wikimedia.org analytics-api pages and
  mediawiki.org/wiki/Wikimedia_APIs/Rate_limits)
- **History and updates.** "These endpoints serve data starting on July 1, 2015" (**checked**).
  Daily, available the next day (**inferred**).
- **Known when.** A day's views are known after that UTC day ends (**inferred**), so the next
  Hong Kong open or US open.
- **Coverage.** All 118 US stocks and most of the 89 Hong Kong stocks have English articles
  (**inferred**). A title map per stock is needed; Chinese Wikipedia may suit Hong Kong
  stocks better.
- **Work to load.** One call per stock for the whole history: about 210 calls. A title map,
  one adapter, one cached table. One worker task (**inferred**).
- **What could go wrong.** Views jump on news days, so the signal may repeat the news tests.
  Article renames break title maps. The published evidence is for the index, not single stocks.

## 5. SEC fails-to-deliver (US)

- **What it is.** Shares that failed to settle, per stock and settlement day, from NSCC's
  clearing system. (**checked**)
- **Published reason.** Not read this run: SSRN and ScienceDirect refused the fetch. Boni
  (2006, Journal of Financial Markets 9(1)) studies "strategic delivery failures", but its
  page has no abstract. The idea that fails mark short-sale pressure and later weak returns is
  **inferred**. The SEC itself warns: "fails-to-deliver are not necessarily the result of short
  selling". (**checked**, sec.gov/data/foiadocsfailsdatahtm)
- **Source and terms.** sec.gov/data/foiadocsfailsdatahtm, under the same fair-access rules as
  item 1. (**checked**)
- **History and updates.** February 2004 to November 2026 (first half). Half-month files since
  July 2009. "The first half of a given month is available at the end of the month. The second
  half ... at about the 15th of the next month." (**checked**)
- **Known when.** Two to four weeks after the settlement date, by the publish dates above.
  Each row must be dated by its file's publish date, not its settlement date (**checked** from
  the schedule).
- **Coverage.** Any US stock with a non-zero balance; large caps show small, patchy fails
  (**inferred**). Fields: settlement date, CUSIP, symbol, quantity, description, price
  (**checked**).
- **Work to load.** About 210 half-month zips; one loader. One worker task (**inferred**).
- **What could go wrong.** "The figure is not a daily amount of fails" but a running balance,
  and "the age of fails cannot be determined". The publish lag is long. Large caps rarely fail,
  so the signal may be zero most days.

## Ruled out

- **FRED series** (Treasury yields, credit spreads). The FRED API needs a key ("you must have
  register for an API Key"), which means an account. FRED's legal terms forbid to "Store,
  cache, or archive any portion of the FRED® Services or FRED® Content" without written
  consent. (**checked**, fred.stlouisfed.org/docs/api/terms_of_use.html and /legal/)
  The same Treasury yields are on treasury.gov directly; its terms were not read (**inferred**).
- **HKEX short-sale turnover.** The page gives market-level totals "Today" only, no per-stock
  history on that page (**checked**). HKEX's terms forbid "programmatic, scripted or other
  mechanical means" (**checked** in summary form; also `docs/known-issues.md`).
- **SEC financial statement data sets** (quality and value from filed accounts, Novy-Marx
  2013). Data January 2009 to 2026 Q3, quarterly (**checked**, sec.gov/dera/data/financial-
  statement-data-sets). Left unranked: the paper's page failed to load, and fundamentals are a
  new family that needs its own plan (**inferred**).

## Ranked list

1. **13F changes in holdings.** Free, allowed, 13 years of history, read reason. US only and slow.
2. **Analyst rating changes.** Strong read reason, one task to load. Yahoo terms and depth need a
   probe first.
3. **Option-implied smirk and put/call.** Two read reasons and an allowed source. No history:
   one recorder task now, about 12 months before a test.
4. **Wikipedia page views.** Allowed, CC0, from 2015. Evidence is index-level only.
5. **Fails-to-deliver.** Allowed and long history; no read reason, long lag.

## Ledger rows a round would register (top two)

Columns as in `docs/ledger/signals.csv`; universe "watchlist US" for both.

| signal | family | variant | horizon | reason |
|---|---|---|---|---|
| inst_holdings_change | institutional | manager_count | 5d | Stocks funds buy beat stocks they sell (Chen, Jegadeesh and Wermers 2000); rank by net change in 13F filers holding, dated by filing date. |
| inst_holdings_change | institutional | manager_count | 20d | Same reason; the quarterly signal may need a month to show. |
| inst_holdings_change | institutional | share_change | 5d | Same reason; rank by change in 13F shares held as a share of shares outstanding. |
| inst_holdings_change | institutional | share_change | 20d | Same reason, longer horizon. |
| analyst_rating_change | analyst | downgrade | 5d | Sell recommendations drift -9.1% over six months (Womack 1996); event study on downgrades, first price after publication. |
| analyst_rating_change | analyst | downgrade | 20d | Same reason; the drift lasts months. |
| analyst_rating_change | analyst | upgrade | 1d | Buy recommendations drift +2.4% (Womack 1996), mostly early; event study on upgrades. |
| analyst_rating_change | analyst | upgrade | 5d | Same reason, longer horizon. |

The two 13F variants differ in kind (who buys against how much), which the overfitting check
needs (`docs/known-issues.md`, two near-equal variants). The ledger already uses 1h, 1d, 5d,
20d and 60d horizons (**checked**), so no bench change is needed.
