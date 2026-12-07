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
| 2016 | 128268 | 124558 | 97.1% |
| 2017 | 127623 | 124292 | 97.4% |
| 2018 | 127374 | 124163 | 97.5% |
| 2019 | 127766 | 125148 | 98.0% |
| 2020 | 128274 | 125985 | 98.2% |
| 2021 | 127692 | 125641 | 98.4% |
| 2022 | 126691 | 124812 | 98.5% |
| 2023 | 126002 | 124244 | 98.6% |
| 2024 | 116428 | 114849 | 98.6% |

Every year is covered at 90% or more.

## Tables

### `reversal` / `1w`

| horizon | measure | A: members on the date | B: survivors only | gap (B - A) |
|---|---|---|---|---|
| 5 sessions | mean rank IC | +0.0106 (t +1.18, 447 periods) | +0.0105 (t +1.16, 447 periods) | -0.0001 (t -0.08) |
| 5 sessions | top 10% minus universe, before costs | +0.051% (t +0.55, 447 periods) | +0.073% (t +0.90, 447 periods) | +0.022% (t +0.81) |
| 5 sessions | top 10% minus universe, after Futu's cost | -0.216% (t -2.35, 447 periods) | -0.195% (t -2.42, 447 periods) | +0.021% (t +0.76) |
| 20 sessions | mean rank IC | +0.0080 (t +0.59, 111 periods) | +0.0117 (t +0.80, 111 periods) | +0.0037 (t +1.16) |
| 20 sessions | top 10% minus universe, before costs | +0.006% (t +0.03, 111 periods) | +0.135% (t +0.62, 111 periods) | +0.130% (t +1.40) |
| 20 sessions | top 10% minus universe, after Futu's cost | -0.260% (t -1.22, 111 periods) | -0.132% (t -0.60, 111 periods) | +0.128% (t +1.39) |

### `past_year_winners` / `12_1`

| horizon | measure | A: members on the date | B: survivors only | gap (B - A) |
|---|---|---|---|---|
| 5 sessions | mean rank IC | +0.0084 (t +0.73, 397 periods) | +0.0035 (t +0.30, 397 periods) | -0.0049 (t -2.66) |
| 5 sessions | top 10% minus universe, before costs | +0.028% (t +0.35, 397 periods) | +0.041% (t +0.53, 397 periods) | +0.013% (t +0.82) |
| 5 sessions | top 10% minus universe, after Futu's cost | -0.019% (t -0.24, 397 periods) | -0.005% (t -0.07, 397 periods) | +0.013% (t +0.83) |
| 20 sessions | mean rank IC | +0.0044 (t +0.20, 99 periods) | -0.0072 (t -0.34, 99 periods) | -0.0115 (t -3.67) |
| 20 sessions | top 10% minus universe, before costs | -0.106% (t -0.36, 99 periods) | -0.017% (t -0.06, 99 periods) | +0.089% (t +1.45) |
| 20 sessions | top 10% minus universe, after Futu's cost | -0.198% (t -0.68, 99 periods) | -0.109% (t -0.40, 99 periods) | +0.089% (t +1.47) |

### `rule_zscore` / `z`

| horizon | measure | A: members on the date | B: survivors only | gap (B - A) |
|---|---|---|---|---|
| 5 sessions | mean rank IC | -0.0048 (t -0.43, 397 periods) | +0.0029 (t +0.26, 397 periods) | +0.0076 (t +4.54) |
| 5 sessions | top 10% minus universe, before costs | +0.007% (t +0.08, 397 periods) | +0.066% (t +0.81, 397 periods) | +0.059% (t +2.27) |
| 5 sessions | top 10% minus universe, after Futu's cost | -0.063% (t -0.75, 397 periods) | -0.002% (t -0.02, 397 periods) | +0.061% (t +2.35) |
| 20 sessions | mean rank IC | -0.0094 (t -0.47, 99 periods) | +0.0070 (t +0.35, 99 periods) | +0.0163 (t +4.68) |
| 20 sessions | top 10% minus universe, before costs | -0.183% (t -0.65, 99 periods) | +0.108% (t +0.39, 99 periods) | +0.291% (t +3.59) |
| 20 sessions | top 10% minus universe, after Futu's cost | -0.318% (t -1.13, 99 periods) | -0.021% (t -0.08, 99 periods) | +0.296% (t +3.65) |

## What it means (written by the worker from the tables above)

1. Survivors flattered one score clearly: the dashboard's rule (`rule_zscore` / `z`, buy a close low within its past year) gains 0.008 (5 sessions) and 0.016 (20 sessions) of rank IC and 0.06% and 0.29% per period of top-10% return when only survivors are ranked, with gap t-stats of 2.3 to 4.7 (checked: tables above).
2. For `reversal` / `1w` the gap is small and not significant (t at most 1.4), and for `past_year_winners` / `12_1` survivors lowered the rank IC (gap t -2.7 and -3.7) while the top-10% return gap stays insignificant (checked: tables above).
3. Rounds 1 to 8 tested today's watchlist (the S&P 100 plus Hong Kong stocks), not this S&P 500, so the gaps carry over only as an estimate (inferred); on that estimate no US result of rounds 1 to 8 changes: the rule already failed gate 2 with a negative IC (L0001, L0002) and survivors made it look better, not worse, and the reversal and momentum rows failed at gate 2 or on costs at gate 3 (L0005 to L0012, L0236 to L0247), which these small or negative gaps do not explain.
