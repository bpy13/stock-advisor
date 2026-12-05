# Round 1, price and slow signals (2026-12-06)

Table `table_1d.parquet`: 743,755 rows, 207 symbols (HK and US stocks; index rows dropped), 1927-12-30 to 2026-12-04. Hold-out from 2024-12-01. Ledger copy: `signals.csv` in this folder.

The universe holds today's watchlist members only, which flatters the past (survivors only).

1-hour tests: none in this round; no hourly table existed when Task 4.1 wrote the ledger rows.

Gate 2 false-find cap: Benjamini-Yekutieli at 5% across the 32 rows with a t-stat (one-sided p).

| Ledger | Signal | Variant | Horizon | Status | Gate reached | Gate 2 t | Find | Result |
|---|---|---|---|---|---|---|---|---|
| L0001 | rule_zscore | z | 1d | failed | 2 | -2.34 | no | g1 reason and planned test: ledger L0001; g2 mean rank IC t-stat: t = -2.34 (mean IC -0.0065) |
| L0002 | rule_zscore | z | 5d | failed | 2 | -2.45 | no | g1 reason and planned test: ledger L0002; g2 mean rank IC t-stat: t = -2.45 (mean IC -0.0162) |
| L0003 | rule_zscore | pct | 1d | failed | 2 | -3.27 | no | g1 reason and planned test: ledger L0003; g2 mean rank IC t-stat: t = -3.27 (mean IC -0.0089) |
| L0004 | rule_zscore | pct | 5d | failed | 2 | -2.86 | no | g1 reason and planned test: ledger L0004; g2 mean rank IC t-stat: t = -2.86 (mean IC -0.0187) |
| L0005 | past_year_winners | 12_1 | 1d | failed | 3 | 5.39 | yes | g1 reason and planned test: ledger L0005; g2 mean rank IC t-stat: t = 5.39 (mean IC 0.0155); g3 deflated Sharpe, buy-only: 0.000 (Sharpe -0.148/period, -2.34/yr) |
| L0006 | past_year_winners | 12_1 | 5d | failed | 3 | 4.09 | yes | g1 reason and planned test: ledger L0006; g2 mean rank IC t-stat: t = 4.09 (mean IC 0.0294); g3 deflated Sharpe, buy-only: 0.000 (Sharpe -0.116/period, -0.82/yr) |
| L0007 | past_year_winners | 6_1 | 1d | failed | 3 | 3.68 | yes | g1 reason and planned test: ledger L0007; g2 mean rank IC t-stat: t = 3.68 (mean IC 0.0101); g3 deflated Sharpe, buy-only: 0.000 (Sharpe -0.192/period, -3.04/yr); corrected 2026-12-06, requests Task R26 (first run n/a) |
| L0008 | past_year_winners | 6_1 | 5d | failed | 2 | 2.64 | no | g1 reason and planned test: ledger L0008; g2 mean rank IC t-stat: t = 2.64 (mean IC 0.0179) |
| L0009 | reversal | 1m | 1d | failed | 2 | 0.75 | no | g1 reason and planned test: ledger L0009; g2 mean rank IC t-stat: t = 0.75 (mean IC 0.0021) |
| L0010 | reversal | 1m | 5d | failed | 2 | -0.07 | no | g1 reason and planned test: ledger L0010; g2 mean rank IC t-stat: t = -0.07 (mean IC -0.0004) |
| L0011 | reversal | 1w | 1d | failed | 3 | 7.61 | yes | g1 reason and planned test: ledger L0011; g2 mean rank IC t-stat: t = 7.61 (mean IC 0.0199); g3 deflated Sharpe, buy-only: 0.000 (Sharpe -0.470/period, -7.45/yr); corrected 2026-12-06, requests Task R26 (first run n/a) |
| L0012 | reversal | 1w | 5d | failed | 3 | 5.28 | yes | g1 reason and planned test: ledger L0012; g2 mean rank IC t-stat: t = 5.28 (mean IC 0.0318); g3 deflated Sharpe, buy-only: 0.000 (Sharpe -0.549/period, -3.90/yr); corrected 2026-12-06, requests Task R26 (first run n/a) |
| L0013 | ma200_rule | above | 1d | failed | 3 | 3.74 | yes | g1 reason and planned test: ledger L0013; g2 mean rank IC t-stat: t = 3.74 (mean IC 0.0093); g3 deflated Sharpe, buy-only: 0.000 (Sharpe -0.216/period, -3.43/yr); corrected 2026-12-06, requests Task R26 (first run n/a) |
| L0014 | ma200_rule | above | 5d | failed | 2 | 2.65 | no | g1 reason and planned test: ledger L0014; g2 mean rank IC t-stat: t = 2.65 (mean IC 0.0165) |
| L0015 | ma200_rule | distance | 1d | failed | 2 | 2.03 | no | g1 reason and planned test: ledger L0015; g2 mean rank IC t-stat: t = 2.03 (mean IC 0.0060) |
| L0016 | ma200_rule | distance | 5d | failed | 2 | 1.70 | no | g1 reason and planned test: ledger L0016; g2 mean rank IC t-stat: t = 1.70 (mean IC 0.0122) |
| L0017 | insider_buying | net | 1d | failed | 2 | -3.53 | no | g1 reason and planned test: ledger L0017; g2 mean rank IC t-stat: t = -3.53 (mean IC -0.0137) |
| L0018 | insider_buying | net | 5d | failed | 2 | -1.70 | no | g1 reason and planned test: ledger L0018; g2 mean rank IC t-stat: t = -1.70 (mean IC -0.0148) |
| L0019 | insider_buying | buy_only | 1d | failed | 2 | -0.44 | no | g1 reason and planned test: ledger L0019; g2 mean rank IC t-stat: t = -0.44 (mean IC -0.0011) |
| L0020 | insider_buying | buy_only | 5d | failed | 2 | 0.30 | no | g1 reason and planned test: ledger L0020; g2 mean rank IC t-stat: t = 0.30 (mean IC 0.0017) |
| L0021 | sfc_short_position | days_to_cover | 1d | failed | 2 | 1.69 | no | g1 reason and planned test: ledger L0021; g2 mean rank IC t-stat: t = 1.69 (mean IC 0.0045) |
| L0022 | sfc_short_position | days_to_cover | 5d | failed | 2 | 1.37 | no | g1 reason and planned test: ledger L0022; g2 mean rank IC t-stat: t = 1.37 (mean IC 0.0080) |
| L0023 | sfc_short_position | change_4w | 1d | failed | 3 | 3.03 | yes | g1 reason and planned test: ledger L0023; g2 mean rank IC t-stat: t = 3.03 (mean IC 0.0078); g3 deflated Sharpe, buy-only: 0.000 (Sharpe -0.255/period, -4.06/yr) |
| L0024 | sfc_short_position | change_4w | 5d | failed | 2 | 2.27 | no | g1 reason and planned test: ledger L0024; g2 mean rank IC t-stat: t = 2.27 (mean IC 0.0147) |
| L0025 | cftc_positioning | level_contrarian | 1d | skipped | - | n/a | n/a | time-series signal: the gate runner ranks across stocks only |
| L0026 | cftc_positioning | level_contrarian | 5d | skipped | - | n/a | n/a | time-series signal: the gate runner ranks across stocks only |
| L0027 | cftc_positioning | change_4w | 1d | skipped | - | n/a | n/a | time-series signal: the gate runner ranks across stocks only |
| L0028 | cftc_positioning | change_4w | 5d | skipped | - | n/a | n/a | time-series signal: the gate runner ranks across stocks only |
| L0029 | filing_8k | any | 1d | failed | 2 | 0.36 | no | g1 reason and planned test: ledger L0029; g2 mean rank IC t-stat: t = 0.36 (mean IC 0.0014) |
| L0030 | filing_8k | any | 5d | failed | 2 | 0.36 | no | g1 reason and planned test: ledger L0030; g2 mean rank IC t-stat: t = 0.36 (mean IC 0.0032) |
| L0031 | filing_8k | any_weighted | 1d | failed | 2 | 2.39 | no | g1 reason and planned test: ledger L0031; g2 mean rank IC t-stat: t = 2.39 (mean IC 0.0140) |
| L0032 | filing_8k | any_weighted | 5d | failed | 2 | 1.07 | no | g1 reason and planned test: ledger L0032; g2 mean rank IC t-stat: t = 1.07 (mean IC 0.0124) |
| L0033 | filing_8k | results_202 | 1d | failed | 2 | -0.61 | no | g1 reason and planned test: ledger L0033; g2 mean rank IC t-stat: t = -0.61 (mean IC -0.0046) |
| L0034 | filing_8k | results_202 | 5d | failed | 2 | 1.15 | no | g1 reason and planned test: ledger L0034; g2 mean rank IC t-stat: t = 1.15 (mean IC 0.0147) |
| L0035 | filing_8k | results_202_weighted | 1d | failed | 3 | 3.72 | yes | g1 reason and planned test: ledger L0035; g2 mean rank IC t-stat: t = 3.72 (mean IC 0.0291); g3 deflated Sharpe, buy-only: 0.304 (Sharpe 0.018/period, 0.29/yr) |
| L0036 | filing_8k | results_202_weighted | 5d | failed | 2 | 2.03 | no | g1 reason and planned test: ledger L0036; g2 mean rank IC t-stat: t = 2.03 (mean IC 0.0312) |

Run time so far: 126 s.
