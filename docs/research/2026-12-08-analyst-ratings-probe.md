# Probe: analyst rating changes from Yahoo (round 20 Task 1.3, 2026-12-08)

The research file `docs/research/2026-12-08-new-data-candidates.md` ranks analyst rating
changes second. It left two things open: Yahoo's terms and the depth of the history. This
probe answers both. Every claim is marked **checked** (seen in this run's output or page text)
or **inferred** (my reading). Nothing was stored: the script ran from a scratch folder outside
the repo, printed counts, and wrote no file.

Method: `yfinance` 1.7.0, the library of the project's Yahoo adapters
(`stock_advisor/price_sources/yahoo.py`, `stock_advisor/news/sources/yahoo.py`), field
`Ticker.upgrades_downgrades`. Sample: AAPL, MSFT, AMZN, NVDA, JPM, XOM, JNJ, WMT, KO, BA and
0005.HK, 0700.HK, 0941.HK, 1299.HK, 9988.HK. Then the count over all 101 US stocks of
`config/watchlist.csv` (funds left out).

## 1. Yahoo's terms

The project reads Yahoo prices and news through `yfinance`, which calls Yahoo's unofficial web
endpoints. Rating changes come from the same kind of endpoint (`quoteSummary`, module
`upgradeDowngradeHistory`) (**checked**: the 404 text for Hong Kong names `quoteSummary`). So
they fall under the same terms as the data already used, no stricter and no looser (**inferred**).

What the Yahoo Terms of Service say (page `https://legal.yahoo.com/us/en/yahoo/terms/otos/index.html`,
read 2026-12-08; all **checked** quotes):

- Section 2(d) "Member conduct", item 9: you must not try to "access or collect data... from our
  Services using any automated means", naming "robots, spiders, scrapers, data mining tools",
  without Yahoo's "express, prior permission".
- Section 2(e) "Use of Services": "You must not misuse or interfere with the Services or try to
  access them using a method other than the interface and the instructions that we provide."
- Section 2(e): "Unless otherwise expressly stated, you may not access or reuse the Services, or
  any portion thereof, for any commercial purpose."
- Section 2(d), item 10: you must not use content "to create any database, archive, mobile
  application, data feed, widget or any other aggregated data source" that "competes with or
  constitutes a material substitute for the Services", including "the services offered by our
  data providers".
- Section 2(h) "Ownership and Reuse": "Unless you have explicit written permission, you must not
  reproduce, modify, rent, lease, sell, trade, distribute, transmit, broadcast..."
- Section 6(a) "Content": "Our Services display some content that we did not create and do not own."

The page names neither analyst ratings nor market data (**checked**). The Developer API terms
(`https://legal.yahoo.com/us/en/yahoo/terms/product-atos/apiforydn/index.html`) cover keyed
developer APIs, not the endpoints `yfinance` uses (**checked** for the page text).

Reading: scripted access breaks item 9 for rating changes exactly as it already does for the
prices and news the project reads (**inferred**). A private store for one person's research is
not a competing data source under item 10, and nothing is redistributed (**inferred**). So
rating changes add no new terms risk beyond the one the owner already carries with Yahoo prices
(**inferred**). The risk that is new: the ratings belong to third-party data providers (6(a)),
and Yahoo could withdraw the field without notice (**inferred**).

## 2. Depth of the history

Per stock (**checked**, this run's output). "Changes" counts every row; up and down are the
rating changes proper. The other rows are "main" (rating kept, often a new price target),
"reit" (reiterated) and "init" (coverage started).

| Stock | First | Last | Rows | Up | Down | Firms | Rows with a time of day |
|---|---|---|---|---|---|---|---|
| AAPL | 2012-09-12 | 2026-11-11 | 971 | 36 | 38 | 59 | all |
| MSFT | 2012-11-28 | 2026-10-29 | 953 | 41 | 32 | 72 | all |
| AMZN | 2020-05-01 | 2026-11-03 | 986 | 5 | 4 | 63 | all |
| NVDA | 2019-04-12 | 2026-11-12 | 950 | 27 | 23 | 57 | all |
| JPM | 2012-02-29 | 2026-11-02 | 452 | 44 | 46 | 53 | all |
| XOM | 2012-03-22 | 2026-11-12 | 424 | 54 | 52 | 49 | all |
| JNJ | 2012-04-16 | 2026-10-16 | 390 | 26 | 22 | 36 | all |
| WMT | 2012-02-22 | 2026-11-12 | 761 | 42 | 29 | 60 | all |
| KO | 2012-02-08 | 2026-10-28 | 313 | 27 | 25 | 45 | all |
| BA | 2012-01-18 | 2026-10-29 | 459 | 48 | 48 | 49 | all |
| 5 HK stocks | none | none | 0 | 0 | 0 | 0 | n/a |

Rows per year, all actions (**checked**):

- AAPL: 2012 1; 2013–2018 none; 2019 91; 2020 186; 2021 94; 2022 86; 2023 137; 2024 131; 2025 144; 2026 101.
- MSFT: 2012 6; 2013 32; 2014 36; 2015 31; 2016 28; 2017 18; 2018 34; 2019 37; 2020 78; 2021 84; 2022 79; 2023 167; 2024 83; 2025 118; 2026 122.
- AMZN: 2020 73; 2021 102; 2022 154; 2023 173; 2024 168; 2025 184; 2026 132.
- NVDA: 2019 37; 2020 94; 2021 72; 2022 85; 2023 170; 2024 204; 2025 161; 2026 127.
- JPM: 2012 23; 2013 24; 2014 24; 2015 18; 2016 30; 2017 13; 2018 14; 2019 21; 2020 37; 2021 21; 2022 39; 2023 52; 2024 53; 2025 43; 2026 40.
- XOM: 2012 9; 2013 14; 2014 23; 2015 18; 2016 12; 2017 12; 2018 16; 2019 16; 2020 40; 2021 26; 2022 39; 2023 54; 2024 48; 2025 40; 2026 57.
- JNJ: 2012 15; 2013 14; 2014 20; 2015 15; 2016 17; 2017 13; 2018 13; 2019 21; 2020 26; 2021 9; 2022 27; 2023 46; 2024 49; 2025 58; 2026 47.
- WMT: 2012 17; 2013 7; 2014 24; 2015 22; 2016 18; 2017 26; 2018 27; 2019 27; 2020 58; 2021 34; 2022 105; 2023 102; 2024 124; 2025 95; 2026 75.
- KO: 2012 11; 2013 15; 2014 15; 2015 10; 2016 20; 2017 14; 2018 12; 2019 18; 2020 25; 2021 13; 2022 25; 2023 25; 2024 30; 2025 32; 2026 48.
- BA: 2012 15; 2013 28; 2014 20; 2015 11; 2016 18; 2017 18; 2018 15; 2019 28; 2020 43; 2021 26; 2022 30; 2023 44; 2024 71; 2025 53; 2026 39.

Findings:

- **Hong Kong: nothing.** All five answered HTTP 404 "No fundamentals data found" (**checked**).
  Hong Kong cannot be tested with this source (**inferred** for the other 80 HK members).
- **History starts in 2012** for most US stocks: the median first date of the 101 is 2012-03-19
  (**checked**).
- **The list looks capped near 1,000 rows.** The largest of 101 stocks has 994 rows; nine have 900
  or more (**checked**). For those, the oldest years are missing: AAPL has no rows from 2013 to
  2018, AMZN starts in 2020, NVDA in 2019 (**checked**). That fits a cap that drops the oldest
  rows (**inferred**). The most-followed stocks therefore lose their early events.
- **Time of day.** Every row carries a timestamp with hours, minutes and seconds (**checked**).
  The library returns it without a time zone (**checked**). Up and down times cluster from 09:00
  to 13:00 as stored (**checked**), which matches UTC for 05:00–09:00 New York, before the open
  (**inferred**). 102 of 6,804 up and down rows sit at exactly 04:00:00 or 05:00:00, all in
  2014–2016 (**checked**). Those are midnight New York, so a date only, with no real time
  (**inferred**).
- **Firms are named** on every row: 36 to 72 firms per sampled stock (**checked**).

## 3. Events a test would have, 2016 to November 2024, US watchlist

Counted over the 101 US stocks, rows dated 2016-01-01 to 2024-11-30 (**checked**):

- **Upgrades: 2,207**
- **Downgrades: 2,007**
- Other actions (kept, reiterated, started): 26,651

Up and down per year, all years (**checked**): 2016 241 up / 235 down; 2017 215 / 175;
2018 241 / 212; 2019 206 / 246; 2020 358 / 270; 2021 250 / 153; 2022 197 / 284; 2023 283 / 212;
2024 236 / 237.

These counts are a floor (**inferred**). Fourteen stocks have no rows before 2016, and the
near-1,000 cap removed early years for the busiest names (**checked** for the count of 14 and
for AAPL, AMZN, NVDA). Events on the same stock and day are not merged here; an event study
would merge them, so the independent count is lower (**inferred**).

## 4. What the data cannot tell us

- **Publication time.** Nothing in the data says whether the stamp is the moment the note
  reached clients, the moment a news wire reported it, or the moment Yahoo's provider logged it
  (**inferred**). Broker notes usually reach paying clients before the open and the public later.
  A stamp before the open may still be after the price moved (**inferred**). The 2014–2016
  date-only rows add a full day of doubt (**checked** for their count).
- **Later edits.** The data carries no version or revision date (**checked**: the columns are
  date, firm, to-grade, from-grade, action and price targets). We cannot tell whether past rows
  were changed, added late or deleted. The near-1,000 cap shows rows do leave the list
  (**inferred**). A firm that later merged or renamed may show under its new name (**inferred**).
  Only a dated copy taken from now on could prove the record stays fixed.
- **Survivorship.** Only today's members are asked, and Yahoo answers only for listed symbols
  (**inferred**), as with the rest of the watchlist.

## 5. Recommendation

Worth one load task for the US watchlist only: about 2,200 upgrades and 2,000 downgrades from
2016 to November 2024 are enough for an event study, and the terms risk is the same one Yahoo
prices already carry. The test must enter at the first price after the stamp, treat the 2014–2016
date-only rows as next-day events, and keep the rows a store saved at first sight so later edits
show. Hong Kong gets no rating data from Yahoo, and the earlier failure of `news_deal_rating` in
the ledger (rows L0184–L0189 and L0234–L0235 all failed, **checked**) means the result should be
read as a second try at a related idea, counted as such.
