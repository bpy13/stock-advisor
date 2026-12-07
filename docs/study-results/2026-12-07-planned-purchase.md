# Picking a planned purchase by the rankers (2026-12-07)

Round 7, Task 1.3. Facts only: no ledger row, no pass mark. Script: `scripts/study_planned_purchase.py`.

Each row: for every session and market, the mean return of the top 10% of stocks by the ranker's score minus the mean return of every stock of that market the ranker scored, from the next open over the horizon. No cost on either side. The mean is over every session. Periods: every h-th session, so windows do not overlap; the t-stat and the share of periods with the top group ahead are on those, averaged over the h possible first sessions. In-sample only: the table is cut at 2024-12-01 first, so the hold-out is never read. "All" averages the two markets each session.

## `reversal` / `1w`

| Horizon (sessions) | Slice | Periods | Mean extra return | t-stat | Share ahead |
|---|---|---|---|---|---|
| 5 | All | 1245 | +0.46% | 5.24 | 55% |
| 5 | HK | 1223 | +0.46% | 4.90 | 55% |
| 5 | US | 447 | +0.17% | 1.74 | 52% |
| 5 | First half (to 2012-06) | 612 | +0.68% | 4.58 | 57% |
| 5 | Second half (from 2012-06) | 634 | +0.25% | 2.75 | 53% |
| 20 | All | 311 | +0.61% | 1.95 | 52% |
| 20 | HK | 305 | +0.56% | 1.70 | 51% |
| 20 | US | 111 | +0.53% | 1.60 | 52% |
| 20 | First half (to 2012-06) | 153 | +0.82% | 1.50 | 51% |
| 20 | Second half (from 2012-06) | 158 | +0.40% | 1.29 | 53% |
| 60 | All | 103 | +1.19% | 1.07 | 52% |
| 60 | HK | 101 | +1.08% | 0.89 | 50% |
| 60 | US | 37 | +1.23% | 1.22 | 56% |
| 60 | First half (to 2012-05) | 51 | +1.33% | 0.65 | 50% |
| 60 | Second half (from 2012-05) | 53 | +1.06% | 0.94 | 53% |
| 250 | All | 24 | +5.24% | 0.59 | 50% |
| 250 | HK | 24 | +5.03% | 0.52 | 48% |
| 250 | US | 8 | +4.93% | 0.71 | 56% |
| 250 | First half (to 2011-12) | 12 | +4.74% | 0.14 | 45% |
| 250 | Second half (from 2011-12) | 13 | +5.72% | 0.71 | 54% |

## `peer_lag` / `top10`

| Horizon (sessions) | Slice | Periods | Mean extra return | t-stat | Share ahead |
|---|---|---|---|---|---|
| 5 | All | 1199 | +0.42% | 4.99 | 55% |
| 5 | HK | 1179 | +0.43% | 4.75 | 55% |
| 5 | US | 406 | +0.15% | 1.70 | 52% |
| 5 | First half (to 2012-11) | 590 | +0.63% | 4.45 | 57% |
| 5 | Second half (from 2012-11) | 609 | +0.22% | 2.35 | 53% |
| 20 | All | 299 | +0.54% | 1.77 | 52% |
| 20 | HK | 294 | +0.55% | 1.67 | 52% |
| 20 | US | 101 | +0.33% | 1.19 | 53% |
| 20 | First half (to 2012-11) | 148 | +0.76% | 1.40 | 52% |
| 20 | Second half (from 2012-11) | 152 | +0.33% | 1.06 | 52% |
| 60 | All | 99 | +1.27% | 1.14 | 52% |
| 60 | HK | 98 | +1.24% | 1.03 | 51% |
| 60 | US | 33 | +0.98% | 1.12 | 56% |
| 60 | First half (to 2012-10) | 49 | +1.56% | 0.76 | 51% |
| 60 | Second half (from 2012-10) | 51 | +1.00% | 0.87 | 53% |
| 250 | All | 23 | +6.65% | 0.77 | 51% |
| 250 | HK | 23 | +6.68% | 0.74 | 49% |
| 250 | US | 8 | +4.65% | 0.78 | 59% |
| 250 | First half (to 2012-05) | 12 | +6.22% | 0.30 | 47% |
| 250 | Second half (from 2012-05) | 12 | +7.07% | 0.83 | 56% |

## Caveat

The t-stats and shares ahead above are averages over the h possible first sessions, not single tests, and the 250-session rows rest on 8 to 24 periods; the sheet sets no pass mark, so read them as descriptions only (round 7 review, added in round 9 Task 1.1).

The watchlist holds today's index members only. Stocks that fell out of the indices or failed are missing from the past, which flatters every stock's past return; it flatters the 250-session rows most, and a ranker that buys recent losers (`reversal`, `peer_lag`) may gain from it more than the average stock does.

## What they show

Choosing from the top 10% of `reversal` / `1w` beat the market's average stock by +0.46% over 5 sessions (t 5.2) and by +5.24% over 250 sessions (t 0.6, ahead in 50% of years).
Choosing from the top 10% of `peer_lag` / `top10` beat the market's average stock by +0.42% over 5 sessions (t 5.0) and by +6.65% over 250 sessions (t 0.8, ahead in 51% of years).
At 5 sessions the t-stat is 4.9 in Hong Kong and 1.7 in the US for `reversal`, 4.8 in Hong Kong and 1.7 in the US for `peer_lag`; at 250 sessions it reaches 2 for neither ranker in any slice.
