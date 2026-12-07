# Cost of small trades (2026-12-07)

Round 8, Task 1.1. Facts only: no ledger row, no gate change. Script: `scripts/study_small_trade_cost.py`.

## Table 1: round-trip cost by trade size

| Trade size (HK$, US$ equivalent) | Positions in a small basket | Market | Futu | Hang Seng Bank |
|---|---|---|---|---|
| 10,000 (US$1,300) | 1 | HK | 0.52% | 2.22% |
|  |  | US | 0.31% | 2.31% |
| 5,000 (US$650) | 2 | HK | 0.82% | 4.22% |
|  |  | US | 0.62% | 4.62% |
| 3,333 (US$433) | 3 | HK | 1.16% | 6.26% |
|  |  | US | 0.92% | 6.93% |
| 2,000 (US$260) | 5 | HK | 1.72% | 10.22% |
|  |  | US | 1.54% | 11.54% |

Each cell is one buy plus one sell as a percent of the trade, from `fees.py`, at the bench's trade prices (HK$50, US$100); US trades are the US$ equivalent at HK$1 = US$0.13. The cost rises as the trade shrinks because the minimum fees weigh more.

## Table 2: share of watchlist stocks one share of which costs more than the trade

| Trade size (HK$, US$ equivalent) | Hong Kong stocks dearer than the trade | US stocks dearer than the trade |
|---|---|---|
| 10,000 (US$1,300) | 0.0% | 0.0% |
| 5,000 (US$650) | 0.0% | 2.6% |
| 3,333 (US$433) | 0.0% | 14.8% |
| 2,000 (US$260) | 0.0% | 26.1% |

Each cell is the share of the 88 Hong Kong and 115 US watchlist stocks (indices left out) whose latest in-sample close (the bench table's rows before 2024-12-01, newest 2024-11-29) is above the trade size, so one share is not affordable at that size.

## What is not checked

Hong Kong stocks trade in board lots, and lot sizes are not in the store. Table 2 counts one share, not one lot, so the share of Hong Kong stocks a small trade can buy at all is lower than Table 2 says.
