# Gate 3 under each broker's cost (2026-12-07)

Round 3, Task 2.2. Facts only: no ledger row, no pass mark, no bench change; gates 4 and 5 not run. Script: `scripts/study_gate3_by_broker.py`.

| Signal / variant / horizon | Version | Periods | Bench rule, HK$10,000: Sharpe/yr, deflated, clears 0.95 | Futu, HK$10,000: Sharpe/yr, deflated, clears 0.95 | Futu, HK$50,000: Sharpe/yr, deflated, clears 0.95 |
|---|---|---|---|---|---|
| filing_8k / results_202_weighted / 1d | buy-only | 2844 | 0.07, 0.071, no | 0.75, 0.719, no | 0.83, 0.789, no |
| ma200_rule / above / 1d | buy-only | 6062 | -3.33, 0.000, no | -1.09, 0.000, no | -0.72, 0.000, no |
| past_year_winners / 12_1 / 1d | buy-only | 6007 | -2.52, 0.000, no | -0.39, 0.000, no | 0.17, 0.197, no |
| past_year_winners / 12_1 / 5d | buy-only | 1201 | -0.88, 0.000, no | 0.13, 0.149, no | 0.29, 0.397, no |
| past_year_winners / 6_1 / 1d | buy-only | 6138 | -3.23, 0.000, no | -0.51, 0.000, no | -0.10, 0.015, no |
| reversal / 1w / 1d | buy-only | 6266 | -7.24, 0.000, no | -0.68, 0.000, no | 0.25, 0.402, no |
| reversal / 1w / 5d | buy-only | 1253 | -3.03, 0.000, no | 0.15, 0.190, no | 0.59, 0.971, yes |
| sfc_short_position / change_4w / 1d | buy-only | 2984 | -4.06, 0.000, no | -0.74, 0.000, no | -0.11, 0.020, no |
| peer_lag / top5 / 5d | buy-only | 1203 | -3.41, 0.000, no | 0.06, 0.089, no | 0.55, 0.914, no |
| peer_lag / top5 / 5d | long-short | 1203 | -4.88, 0.000, no | -0.41, 0.000, no | 0.21, 0.264, no |
| peer_lag / top10 / 5d | buy-only | 1199 | -3.32, 0.000, no | 0.13, 0.160, no | 0.61, 0.964, yes |
| peer_lag / top10 / 5d | long-short | 1199 | -5.11, 0.000, no | -0.42, 0.000, no | 0.23, 0.310, no |

Rows that would clear gate 3: Bench rule, HK$10,000 0 of 12; Futu, HK$10,000 0 of 12; Futu, HK$50,000 2 of 12.

Each cell: the Sharpe a year after costs on the purged out-of-sample periods, the deflated Sharpe with the ledger's 12 tries, and whether it reaches 0.95. Round trips charged: Bench rule, HK$10,000: HK 2.22%, US 2.31%; Futu, HK$10,000: HK 0.52%, US 0.31%; Futu, HK$50,000: HK 0.28%, US 0.06%. Long-short adds moomoo's stock loan at 3% a year (assumed, as in the bench). In-sample rows only (forward window ends before 2024-12-01); the table is cut at that date first, so the hold-out is never read. Rows: round 1's gate 3 rows from `2026-12-07-cost-by-trade-size.md` and `peer_lag` at 5 days (round 3, job 1060); the table is today's `table_1d.parquet`.

2026-12-07: the `filing_8k` gate 3 numbers here used a basket that held stocks with no filing (fixed in round 4; see `docs/study-results/2026-12-07-round-4-filing-rerun.md`).
