# Survivor bias in the price rankers, S&P 500 2016-01-04 to 2024-11-29 (round 11, Task 2.1)

Made by `scripts/study_survivor_bias.py`. A study, not a try: no ledger row, no pass mark.
Side A ranks the members on each session; side B only those of them that are members today.
The gap is B minus A, with the t-stat of the per-period difference (Newey-West, lag 1).
Periods do not overlap. Returns are per period; Futu's US round trip at HK$10,000 is 0.309%.
`past_year_winners` and `rule_zscore` need 252 sessions of bars, so they start in January
2017 for the 2016 members and about a year after a later addition joins (its bars start
30 sessions before its spell); `reversal` starts at once.

## Stocks per side (members with a stored bar)

| session | A: members on the date | B: survivors only |
|---|---|---|
| 2016-01-04 | 493 | 336 |
| 2020-06-17 | 498 | 407 |
| 2024-11-29 | 498 | 459 |

`suspect` symbols left out (Task 1.2's guard): 17 in all, 17 with member sessions in the study window (AA, ANDV, APTV, BBWI, CTRA, DAY, FTI, LIN, Q, SKYD, SNDK, STI, TE, TFCF, TFCFA, UAA, VTRS).

## Coverage per year (member-sessions with a stored bar)

| year | member-sessions | with bars | coverage |
|---|---|---|---|
| 2016 | 128268 | 124556 | 97.1% |
| 2017 | 127623 | 124291 | 97.4% |
| 2018 | 127374 | 124160 | 97.5% |
| 2019 | 127766 | 125148 | 98.0% |
| 2020 | 128274 | 125984 | 98.2% |
| 2021 | 127692 | 125641 | 98.4% |
| 2022 | 126691 | 124810 | 98.5% |
| 2023 | 126002 | 124240 | 98.6% |
| 2024 | 116428 | 114849 | 98.6% |

Every year is covered at 90% or more.

## Tables

### `reversal` / `1w`

| horizon | measure | A: members on the date | B: survivors only | gap (B - A) |
|---|---|---|---|---|
| 5 sessions | mean rank IC | +0.0106 (t +1.17, 447 periods) | +0.0104 (t +1.15, 447 periods) | -0.0002 (t -0.10) |
| 5 sessions | top 10% minus universe, before costs | +0.051% (t +0.55, 447 periods) | +0.073% (t +0.90, 447 periods) | +0.022% (t +0.81) |
| 5 sessions | top 10% minus universe, after Futu's cost | -0.216% (t -2.35, 447 periods) | -0.195% (t -2.42, 447 periods) | +0.021% (t +0.76) |
| 20 sessions | mean rank IC | +0.0079 (t +0.58, 111 periods) | +0.0116 (t +0.80, 111 periods) | +0.0036 (t +1.16) |
| 20 sessions | top 10% minus universe, before costs | +0.008% (t +0.04, 111 periods) | +0.138% (t +0.63, 111 periods) | +0.130% (t +1.41) |
| 20 sessions | top 10% minus universe, after Futu's cost | -0.258% (t -1.21, 111 periods) | -0.130% (t -0.59, 111 periods) | +0.128% (t +1.39) |

### `past_year_winners` / `12_1`

| horizon | measure | A: members on the date | B: survivors only | gap (B - A) |
|---|---|---|---|---|
| 5 sessions | mean rank IC | +0.0083 (t +0.72, 397 periods) | +0.0033 (t +0.29, 397 periods) | -0.0050 (t -2.70) |
| 5 sessions | top 10% minus universe, before costs | +0.029% (t +0.36, 397 periods) | +0.037% (t +0.48, 397 periods) | +0.008% (t +0.50) |
| 5 sessions | top 10% minus universe, after Futu's cost | -0.018% (t -0.23, 397 periods) | -0.010% (t -0.12, 397 periods) | +0.009% (t +0.52) |
| 20 sessions | mean rank IC | +0.0040 (t +0.19, 99 periods) | -0.0078 (t -0.37, 99 periods) | -0.0118 (t -3.69) |
| 20 sessions | top 10% minus universe, before costs | -0.109% (t -0.37, 99 periods) | -0.021% (t -0.08, 99 periods) | +0.088% (t +1.43) |
| 20 sessions | top 10% minus universe, after Futu's cost | -0.201% (t -0.69, 99 periods) | -0.113% (t -0.42, 99 periods) | +0.088% (t +1.43) |

### `rule_zscore` / `z`

| horizon | measure | A: members on the date | B: survivors only | gap (B - A) |
|---|---|---|---|---|
| 5 sessions | mean rank IC | -0.0047 (t -0.42, 397 periods) | +0.0031 (t +0.28, 397 periods) | +0.0077 (t +4.58) |
| 5 sessions | top 10% minus universe, before costs | +0.010% (t +0.11, 397 periods) | +0.065% (t +0.79, 397 periods) | +0.055% (t +2.11) |
| 5 sessions | top 10% minus universe, after Futu's cost | -0.060% (t -0.71, 397 periods) | -0.003% (t -0.04, 397 periods) | +0.056% (t +2.18) |
| 20 sessions | mean rank IC | -0.0089 (t -0.44, 99 periods) | +0.0076 (t +0.39, 99 periods) | +0.0166 (t +4.69) |
| 20 sessions | top 10% minus universe, before costs | -0.181% (t -0.64, 99 periods) | +0.110% (t +0.40, 99 periods) | +0.291% (t +3.55) |
| 20 sessions | top 10% minus universe, after Futu's cost | -0.315% (t -1.12, 99 periods) | -0.020% (t -0.07, 99 periods) | +0.296% (t +3.61) |

## What it means (written by the worker from the tables above)

1. Survivors flattered one score clearly: the dashboard's rule (`rule_zscore` / `z`, buy a close low within its past year) gains 0.008 (5 sessions) and 0.017 (20 sessions) of rank IC and 0.06% and 0.29% per period of top-10% return when only survivors are ranked, with gap t-stats of 2.1 to 4.7 (checked: tables above).
2. For `reversal` / `1w` the gap is small and not significant (t at most 1.4), and for `past_year_winners` / `12_1` survivors lowered the rank IC (gap t -2.7 and -3.7) while the top-10% return gap stays insignificant (checked: tables above).
3. Rounds 1 to 8 tested today's watchlist (the S&P 100 plus Hong Kong stocks), not this S&P 500, so the gaps carry over only as an estimate (inferred); on that estimate no US result of rounds 1 to 8 changes: the rule already failed gate 2 with a negative IC (L0001, L0002) and survivors made it look better, not worse, and the reversal and momentum rows failed at gate 2 or on costs at gate 3 (L0005 to L0012, L0236 to L0247), which these small or negative gaps do not explain.
