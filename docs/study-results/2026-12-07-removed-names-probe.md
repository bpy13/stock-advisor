# Can Alpaca and Yahoo price US stocks that left the S&P 500? (round 10, Task 1.2)

Run: queue job 1133, 2026-12-07, from the main checkout (`scripts/probe_removed_names_job.ps1`).
Names: 30 removals from the Wikipedia change table (read 2026-12-07), 10 per period, seed 20261207.
Asked: the project's Alpaca and Yahoo adapters, daily bars from 2016-01-04. Nothing was written
to the price store. "To the removal date" means the last bar falls within 10 sessions of the
removal date, or later.

## What it means

1. Alpaca served daily bars for all 30 names, and for 28 of them up to the removal date, so a
   US universe without survivors from 2016 can rest on Alpaca.
2. Yahoo served only 13 of 30 and none of the bought-out or delisted names, so Yahoo cannot fill
   that universe by itself.
3. The two misses (SNDK, STI) look like tickers a later company reuses (inferred: first bars 2025 and 2022); both adapters silently
   return the new company's bars, so the universe must match names by ticker and date range.

## Counts by period

| Period | Names asked | Served by Alpaca | Served by Yahoo | Alpaca to the removal date | Yahoo to the removal date | Either to the removal date |
|---|---|---|---|---|---|---|
| 2016-2018 | 10 | 10 | 3 | 9 | 2 | 9 |
| 2019-2021 | 10 | 10 | 5 | 9 | 4 | 9 |
| 2022-2024 | 10 | 10 | 5 | 10 | 5 | 10 |
| all | 30 | 30 | 13 | 28 | 11 | 28 |

## The 30 names

Yahoo "TypeError" means the Yahoo adapter raised on a ticker Yahoo no longer lists; it counts
as not served. The "Reason" column is the page's text as read; for some rows (DNB, SWN, MAT) it
explains the addition that replaced the name (Gartner, DXC, Amcor), not the removal. The counts do not use it.

| Period | Removed | Ticker | Name | Reason | Alpaca first | Alpaca last | Alpaca to removal | Yahoo first | Yahoo last | Yahoo to removal |
|---|---|---|---|---|---|---|---|---|---|---|
| 2016-2018 | 2016-07-01 | GAS | AGL Resources | AGL Resources was acquired by Southern Company. | 2016-01-04 | 2016-06-30 | yes | TypeError | TypeError | no |
| 2016-2018 | 2016-05-13 | SNDK | SanDisk | Sandisk was acquired by Western Digital. | 2025-02-13 | 2026-12-04 | no | 2025-02-13 | 2026-12-04 | no |
| 2016-2018 | 2016-06-22 | CVC | Cablevision Systems | Cablevision Systems was acquired by Altice. | 2016-01-04 | 2016-06-20 | yes | TypeError | TypeError | no |
| 2016-2018 | 2018-12-03 | COL | Rockwell Collins | UTX acquired Rockwell Collins. | 2016-01-04 | 2018-11-26 | yes | TypeError | TypeError | no |
| 2016-2018 | 2017-06-19 | R | Ryder System | Market capitalization changes. | 2016-01-04 | 2026-12-04 | yes | 2016-01-04 | 2026-12-04 | yes |
| 2016-2018 | 2017-04-05 | DNB | Dun & Bradstreet | Gartner acquired CEB. | 2016-01-04 | 2025-08-25 | yes | TypeError | TypeError | no |
| 2016-2018 | 2017-04-04 | SWN | Southwestern Energy | HPE completed the corporate spin-off of Everett, merged with CSC to form DXC Tec | 2016-01-04 | 2024-09-30 | yes | TypeError | TypeError | no |
| 2016-2018 | 2016-04-18 | THC | Tenet Healthcare |  | 2016-01-04 | 2026-12-04 | yes | 2016-01-04 | 2026-12-04 | yes |
| 2016-2018 | 2016-02-01 | PCP | Precision Castparts Corporation |  | 2016-01-04 | 2016-01-29 | yes | TypeError | TypeError | no |
| 2016-2018 | 2018-10-01 | ANDV | Andeavor | ANDV was acquired by Marathon Petroleum . | 2017-08-01 | 2018-09-28 | yes | TypeError | TypeError | no |
| 2019-2021 | 2020-10-07 | ETFC | E-Trade | Morgan Stanley acquired E*Trade. | 2016-01-04 | 2020-10-01 | yes | TypeError | TypeError | no |
| 2019-2021 | 2020-09-21 | KSS | Kohl's | Market capitalization changes. | 2016-01-04 | 2026-12-04 | yes | 2016-01-04 | 2026-12-04 | yes |
| 2019-2021 | 2021-07-21 | ALXN | Alexion Pharmaceuticals | AstraZeneca acquired Alexion Pharmaceuticals. | 2016-01-04 | 2021-07-20 | yes | TypeError | TypeError | no |
| 2019-2021 | 2019-12-09 | STI | SunTrust Banks | BB&T acquired SunTrust to form Truist Financial . | 2022-05-02 | 2026-12-04 | no | 2022-05-02 | 2026-12-04 | no |
| 2019-2021 | 2021-01-07 | TIF | Tiffany & Co | LVMH Moet Hennessy-Louis Vuitton SE acquired Tiffany & Co. | 2016-01-04 | 2021-01-06 | yes | TypeError | TypeError | no |
| 2019-2021 | 2019-06-07 | MAT | Mattel | Merger of Bemis and Amcor; Bemis was the surviving entity. | 2016-01-04 | 2026-12-04 | yes | 2016-01-04 | 2026-12-04 | yes |
| 2019-2021 | 2020-06-22 | JWN | Nordstrom | Market capitalization changes. | 2016-01-04 | 2025-05-20 | yes | TypeError | TypeError | no |
| 2019-2021 | 2021-09-20 | NOV | Nov | Market capitalization changes. | 2016-01-04 | 2026-12-04 | yes | 2016-01-04 | 2026-12-04 | yes |
| 2019-2021 | 2020-12-21 | AIV | Aimco | Aimco completed the corporate spin-off of Apartment Income REIT. | 2016-01-04 | 2026-12-04 | yes | 2016-01-04 | 2026-12-04 | yes |
| 2019-2021 | 2019-08-09 | FL | Foot Locker | Market capitalization changes. | 2016-01-04 | 2025-09-05 | yes | TypeError | TypeError | no |
| 2022-2024 | 2022-01-10 | WLTW | Willis Towers Watson | Willis Towers Watson changed its ticker symbol from WLTW to WTW. | 2016-01-05 | 2022-01-07 | yes | TypeError | TypeError | no |
| 2022-2024 | 2024-06-24 | RHI | Robert Half | Market capitalization changes. | 2016-01-04 | 2026-12-04 | yes | 2016-01-04 | 2026-12-04 | yes |
| 2022-2024 | 2022-09-19 | PVH | PVH | Market capitalization changes. | 2016-01-04 | 2026-12-04 | yes | 2016-01-04 | 2026-12-04 | yes |
| 2022-2024 | 2023-06-20 | DISH | Dish Network | Market capitalization changes. | 2016-01-04 | 2023-12-29 | yes | TypeError | TypeError | no |
| 2022-2024 | 2023-09-18 | LNC | Lincoln National Corporation | Market capitalization changes. | 2016-01-04 | 2026-12-04 | yes | 2016-01-04 | 2026-12-04 | yes |
| 2022-2024 | 2022-06-21 | IPGP | IPG Photonics | Market capitalization changes. | 2016-01-04 | 2026-12-04 | yes | 2016-01-04 | 2026-12-04 | yes |
| 2022-2024 | 2022-10-03 | CTXS | Citrix Systems | Vista Equity Partners acquired Citrix Systems. | 2016-01-04 | 2022-09-29 | yes | TypeError | TypeError | no |
| 2022-2024 | 2024-09-23 | BIO | Bio-Rad Laboratories | Market capitalization changes. | 2016-01-04 | 2026-12-04 | yes | 2016-01-04 | 2026-12-04 | yes |
| 2022-2024 | 2022-10-12 | NLSN | Nielsen Holdings | Elliott Investment Management acquired Nielsen Holdings. | 2016-01-04 | 2022-10-11 | yes | TypeError | TypeError | no |
| 2022-2024 | 2023-05-04 | FRC | First Republic Bank | The Federal Deposit Insurance Corporation (FDIC) placed First Republic Bank into | 2016-01-04 | 2023-04-28 | yes | TypeError | TypeError | no |
