# Round 2, price, slow and index signals (2026-12-07)

Table `table_1d.parquet`: 698,675 stock rows, 204 symbols (HK and US stocks and funds), 2000-01-03 to 2026-12-04; 45,079 index rows (3 indices, time-series signals only). Hold-out from 2024-12-01. Ledger copy: `signals.csv` in this folder. Rows: asked by `plan 2026-12-07 round 2, Task 2.1`, plus L0025, L0026, L0027, L0028; families left out: news.

The universe holds today's watchlist members only, which flatters the past (survivors only).

1-hour tests: none in this run (daily horizons only).

Gate 2 false-find cap: Benjamini-Yekutieli at 5% across the 27 rows with a t-stat (one-sided p), time-series rows included.

| Ledger | Signal | Variant | Horizon | Status | Gate reached | Gate 2 t | Find | Result |
|---|---|---|---|---|---|---|---|---|
| L0157 | past_year_winners | 12_1 | 20d | failed | 2 | 3.08 | no | g2 t-stat: t = 3.08, but not a find under the round's false-find cap (Benjamini-Yekutieli 5%) |
| L0158 | past_year_winners | 6_1 | 20d | failed | 2 | 1.69 | no | g1 reason and planned test: ledger L0158; g2 mean rank IC t-stat: t = 1.69 (mean IC 0.0214) |
| L0159 | past_year_winners | 3_0 | 20d | failed | 2 | 0.01 | no | g1 reason and planned test: ledger L0159; g2 mean rank IC t-stat: t = 0.01 (mean IC 0.0001) |
| L0160 | ma200_rule | above | 20d | failed | 2 | 1.42 | no | g1 reason and planned test: ledger L0160; g2 mean rank IC t-stat: t = 1.42 (mean IC 0.0174) |
| L0161 | ma200_rule | distance | 20d | failed | 2 | 1.43 | no | g1 reason and planned test: ledger L0161; g2 mean rank IC t-stat: t = 1.43 (mean IC 0.0200) |
| L0162 | reversal | 1m | 20d | failed | 2 | 0.08 | no | g1 reason and planned test: ledger L0162; g2 mean rank IC t-stat: t = 0.08 (mean IC 0.0010) |
| L0163 | filing_8k | any | 20d | failed | 2 | 0.14 | no | g1 reason and planned test: ledger L0163; g2 mean rank IC t-stat: t = 0.14 (mean IC 0.0021) |
| L0164 | filing_8k | any_weighted | 20d | failed | 2 | 1.27 | no | g1 reason and planned test: ledger L0164; g2 mean rank IC t-stat: t = 1.27 (mean IC 0.0286) |
| L0165 | filing_8k | results_202 | 20d | failed | 2 | 0.84 | no | g1 reason and planned test: ledger L0165; g2 mean rank IC t-stat: t = 0.84 (mean IC 0.0288) |
| L0166 | filing_8k | results_202_weighted | 20d | failed | 2 | 2.46 | no | g1 reason and planned test: ledger L0166; g2 mean rank IC t-stat: t = 2.46 (mean IC 0.0634) |
| L0167 | sfc_short_position | change_4w | 20d | failed | 2 | 2.57 | no | g1 reason and planned test: ledger L0167; g2 mean rank IC t-stat: t = 2.57 (mean IC 0.0352) |
| L0169 | overnight | overnight_20d | 20d | failed | 2 | -0.81 | no | g1 reason and planned test: ledger L0169; g2 mean rank IC t-stat: t = -0.81 (mean IC -0.0075) |
| L0171 | overnight | spread_20d | 20d | failed | 2 | -1.32 | no | g1 reason and planned test: ledger L0171; g2 mean rank IC t-stat: t = -1.32 (mean IC -0.0124) |
| L0191 | index_trend | ma200 | 20d | failed | 2 | 0.81 | no | g1 reason and planned test: ledger L0191; g2 in minus out forward return t-stat: t = 0.81 (difference 0.309%/period) |
| L0193 | index_trend | ma100 | 20d | failed | 2 | 0.20 | no | g1 reason and planned test: ledger L0193; g2 in minus out forward return t-stat: t = 0.20 (difference 0.069%/period) |
| L0195 | index_trend | ma50 | 20d | failed | 2 | 0.13 | no | g1 reason and planned test: ledger L0195; g2 in minus out forward return t-stat: t = 0.13 (difference 0.046%/period) |
| L0196 | cftc_positioning | level_contrarian | 20d | failed | 2 | -0.54 | no | g1 reason and planned test: ledger L0196; g2 in minus out forward return t-stat: t = -0.54 (difference -0.215%/period) |
| L0197 | cftc_positioning | change_4w | 20d | failed | 2 | -0.97 | no | g1 reason and planned test: ledger L0197; g2 in minus out forward return t-stat: t = -0.97 (difference -0.417%/period) |
| L0026 | cftc_positioning | level_contrarian | 5d | failed | 2 | 0.30 | no | g1 reason and planned test: ledger L0026; g2 in minus out forward return t-stat: t = 0.30 (difference 0.033%/period) |
| L0028 | cftc_positioning | change_4w | 5d | failed | 2 | -1.32 | no | g1 reason and planned test: ledger L0028; g2 in minus out forward return t-stat: t = -1.32 (difference -0.158%/period) |
| L0168 | overnight | overnight_20d | 5d | failed | 2 | -2.55 | no | g1 reason and planned test: ledger L0168; g2 mean rank IC t-stat: t = -2.55 (mean IC -0.0130) |
| L0170 | overnight | spread_20d | 5d | failed | 2 | -0.99 | no | g1 reason and planned test: ledger L0170; g2 mean rank IC t-stat: t = -0.99 (mean IC -0.0049) |
| L0190 | index_trend | ma200 | 5d | failed | 2 | 1.59 | no | g1 reason and planned test: ledger L0190; g2 in minus out forward return t-stat: t = 1.59 (difference 0.157%/period) |
| L0192 | index_trend | ma100 | 5d | failed | 2 | 1.42 | no | g1 reason and planned test: ledger L0192; g2 in minus out forward return t-stat: t = 1.42 (difference 0.130%/period) |
| L0194 | index_trend | ma50 | 5d | failed | 2 | 1.31 | no | g1 reason and planned test: ledger L0194; g2 in minus out forward return t-stat: t = 1.31 (difference 0.115%/period) |
| L0025 | cftc_positioning | level_contrarian | 1d | failed | 2 | 0.85 | no | g1 reason and planned test: ledger L0025; g2 in minus out forward return t-stat: t = 0.85 (difference 0.022%/period) |
| L0027 | cftc_positioning | change_4w | 1d | failed | 2 | -1.36 | no | g1 reason and planned test: ledger L0027; g2 in minus out forward return t-stat: t = -1.36 (difference -0.035%/period) |

Run time so far: 42 s.
