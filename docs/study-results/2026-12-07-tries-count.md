# How many tries should the money gate count (2026-12-07)

Round 9, Task 1.2. Facts and a recommendation only: no ledger row, no change to `count_tries`.
Script: `scripts/study_tries_count.py` (the tables below are its output, run on 2026-12-07 on
today's `table_1d.parquet`, cut before 2024-12-01 first, so the hold-out was never read).

Gate 3 deflates a row's Sharpe ratio for the number of tries; today it passes
`ledger.count_tries()`, the 15 distinct signal families. Skipped rows never ran and are left out
of every count below, as `count_tries` does.

## Three sentences

1. **Which count the data supports.** The 22 rows that reached gate 3 come from 6 families,
   8 signals and 20 signal and variant pairs, yet their returns behave like about 12 independent
   tries (Galwey 12.8, Li and Ji 12.0); so families undercount (about 2 independent tries per
   family) and rows overcount (about 0.55 per row), and the data supports a count between
   distinct signals (21 ledger-wide) and distinct signal and variant pairs (100), not today's 15.
2. **What it would have changed.** L0245 and L0249, the two rows that cleared gate 3, keep
   clearing it at 21 signals (0.952 and 0.951) and stop at gate 3 under 100 variant pairs
   (0.856, 0.852) or 211 rows (0.791, 0.786); both cross 0.95 at about 22 tries (inferred from
   the table's values), and no other row changes outcome under any count (the next best,
   L0244 and L0248, stay at 0.365 or below). No ledger status would differ today: L0249 failed
   gate 4 anyway, and L0245, which passed gate 4 and failed on its hold-out, would have stopped
   at gate 3 under 100 or 211 tries with its hold-out still unopened.
3. **What stays unknown.** About 190 rows failed gate 2 and never produced a return series,
   yet they were tries: if they are as redundant as the 22 rows per row, the ledger-wide count
   is about 120; if as redundant per family, about 30; the data cannot choose between these,
   and the 22 rows that reached gate 3 are a chosen subset (strong rank power), so their
   redundancy may not be typical.

## Method notes

- **The two estimators** (checked on the poolr package's `meff` page, Cinar and Viechtbauer
  2022, J Stat Softw 101(1), which implements them; lambda: the eigenvalues of the correlation
  matrix): Galwey (2009), Genet Epidemiol 33(7) 559-568, (sum of sqrt(max(0, lambda)))^2 / sum
  of max(0, lambda); Li and Ji (2005), Heredity 95(3) 221-227, sum of f(|lambda|) with
  f(x) = 1 if x >= 1, plus x - floor(x). poolr rounds both down; here they are unrounded.
  Nyholt (2004), the third common method, was left out: on two groups of five copies it gives
  6.0, not 2. Li and Ji counts a tight cluster of near-copies as nearly 2; Galwey reads higher
  than 1 for a cluster that is only moderately correlated (10 series at correlation 0.96 give
  2.4). The test (`tests/test_study_tries_count.py`) checks that 10 copies of one series count
  as about 1 and 10 unrelated series as about 10.
- **Series.** Each row's buy-only out-of-sample period returns, rebuilt with
  `gates.purged_portfolio` and the row's exit mark, broker cost and basket size (pairs signals'
  long-short version is left out). Every series is summed into calendar months by period start,
  so all 22 share one calendar; a pair with fewer than 30 shared months would count as
  correlation 0 (none had). Correction 2026-12-07 (round 9 review): the first run summed every
  series into the 5-day periods of L0006, whose start days differ from most other 5-day rows by
  1 to 4 sessions (L0245 shares 4 of 1,242 start dates); months fix that. Galwey moved from 12.65
  to 12.83, Li and Ji stayed at 12.00, Table 3 changed only in the Galwey column's third decimal.
- **Rebuild check.** 16 of the 22 rows match the ledger's Sharpe exactly. Six round 1
  rows differ by up to 0.12 a period (L0012: -0.426 rebuilt, -0.549 recorded) most likely because
  the bench's portfolio code changed after round 1 (inferred, not traced); all stay far below 0, so no outcome moves.
- **Deflated Sharpe.** `gates.deflated_sharpe` with each count as the number of tries (the
  estimates as fractions). The crossing at about 22 tries comes from fitting the deflation's
  curve through the 15- and 21-try values; not computed on the series.

## Table 1: the ledger's counts

| Count | Tries |
|---|---|
| distinct families (today's `count_tries`) | 15 |
| distinct signals | 21 |
| distinct signal and variant pairs | 100 |
| distinct signal, variant and horizon rows | 211 |
| all rows not skipped | 211 |

## Table 2: effective independent tries among the rows that reached gate 3

| Method | Effective independent series |
|---|---|
| Galwey (2009) | 12.83 of 22 |
| Li and Ji (2005) | 12.00 of 22 |

22 buy-only series on 299 shared calendar months; mean pairwise correlation 0.29, median 0.17, range -0.11 to 0.99.

Rebuild check (the rebuilt series against the Sharpe the ledger recorded):

| Row | Out-of-sample periods | Sharpe/period, rebuilt | Sharpe/period, ledger |
|---|---|---|---|
| L0005 past_year_winners / 12_1 / 1d | 5967 | -0.159 | -0.148 |
| L0006 past_year_winners / 12_1 / 5d | 1198 | -0.124 | -0.116 |
| L0007 past_year_winners / 6_1 / 1d | 6098 | -0.204 | -0.192 |
| L0011 reversal / 1w / 1d | 6227 | -0.456 | -0.470 |
| L0012 reversal / 1w / 5d | 1242 | -0.426 | -0.549 |
| L0013 ma200_rule / above / 1d | 6022 | -0.210 | -0.216 |
| L0023 sfc_short_position / change_4w / 1d | 2984 | -0.255 | -0.255 |
| L0035 filing_8k / results_202_weighted / 1d | 2241 | -0.124 | -0.124 |
| L0214 peer_lag / top5 / 5d | 1203 | -0.481 | -0.481 |
| L0216 peer_lag / top10 / 5d | 1199 | -0.467 | -0.467 |
| L0236 reversal_band / exit30 / 5d | 1242 | -0.355 | -0.355 |
| L0237 reversal_band / exit50 / 5d | 1242 | -0.315 | -0.315 |
| L0238 peer_lag_band / exit30 / 5d | 1199 | -0.437 | -0.437 |
| L0239 peer_lag_band / exit50 / 5d | 1199 | -0.383 | -0.383 |
| L0244 reversal_band / exit50_futu / 5d | 1242 | 0.036 | 0.036 |
| L0245 reversal_band / top1_futu / 5d | 1242 | 0.055 | 0.055 |
| L0246 reversal_band / top3_futu / 5d | 1242 | 0.001 | 0.001 |
| L0247 reversal_band / top5_futu / 5d | 1242 | -0.124 | -0.124 |
| L0248 peer_lag_band / exit50_futu / 5d | 1199 | 0.028 | 0.028 |
| L0249 peer_lag_band / top1_futu / 5d | 1199 | 0.100 | 0.100 |
| L0250 peer_lag_band / top3_futu / 5d | 1199 | -0.026 | -0.026 |
| L0251 peer_lag_band / top5_futu / 5d | 1199 | -0.142 | -0.142 |

## Table 3: deflated Sharpe under each count (gate 3's mark is 0.95)

| Row | Sharpe/period | distinct families (15) | distinct signals (21) | distinct signal and variant pairs (100) | distinct signal, variant and horizon rows (211) | all rows not skipped (211) | Galwey (2009) estimate (12.8) | Li and Ji (2005) estimate (12.0) |
|---|---|---|---|---|---|---|---|---|
| L0245 reversal_band / top1_futu / 5d | 0.055 | 0.966 | 0.952 | 0.856 | 0.791 | 0.791 | 0.971 | 0.973 |
| L0249 peer_lag_band / top1_futu / 5d | 0.100 | 0.964 | 0.951 | 0.852 | 0.786 | 0.786 | 0.970 | 0.972 |
| L0244 reversal_band / exit50_futu / 5d | 0.036 | 0.326 | 0.274 | 0.113 | 0.072 | 0.072 | 0.353 | 0.365 |
| L0248 peer_lag_band / exit50_futu / 5d | 0.028 | 0.214 | 0.173 | 0.060 | 0.036 | 0.036 | 0.237 | 0.247 |
