# How the overfitting check scores equally good variants (round 2, Task 1.3, 2026-12-07)

Gate 4 asks that the probability of backtest overfitting across a signal's variants be at most
0.05. The round 1 review suspected that two equally good variants score about 0.5, so a real
signal could fail on this check alone. This study measures it. No pass mark and no behaviour of
the check changed.

**Set-up (synthetic, not real data).** 200 stocks, half HK and half US; 600 non-overlapping
5-day periods, about the real table's in-sample length. A planted variant scores each stock by
its coming return plus its own fresh noise, for a rank correlation of about 0.05. A noise
variant is pure noise. Each variant's net return per period comes from the gate's own code
(`gates.period_returns`, top 20%, the default cost). The check is the gate's own
(`stats.probability_of_backtest_overfitting`, 16 blocks). 100 seeds a case. Script:
`scripts/study_overfitting_check.py`; the table below is its output (about 4 minutes).

| Planted variants (IC 0.05) | Noise variants | Mean overfitting probability | Median | Share of seeds at most 0.05 |
|---|---|---|---|---|
| 1 | 0 | n/a (one variant: the gate reports, no mark) | | |
| 2 | 0 | 0.483 | 0.504 | 6% |
| 3 | 0 | 0.610 | 0.649 | 3% |
| 4 | 0 | 0.460 | 0.406 | 2% |
| 1 | 1 | 0.007 | 0.000 | 95% |
| 1 | 2 | 0.015 | 0.000 | 90% |
| 1 | 3 | 0.013 | 0.000 | 94% |

With two to four equally good variants the check scores about 0.5 and passes in only 2% to 6%
of seeds, so a real signal with interchangeable variants fails gate 4 on this check alone. One
real variant beside noise passes in 90% to 95% of seeds.

**Round 5 rule (Task 1.1, `--noise-check`).** The gate now compares the variant with the best
in-sample Sharpe against three noise variants (its scores shuffled within each period). Same
set-up, 100 seeds a case:

| Planted variants (IC 0.05) | Noise variants | Mean overfitting probability | Median | Share of seeds at most 0.05 |
|---|---|---|---|---|
| 1 | 0 | 0.008 | 0.000 | 95% |
| 2 | 0 | 0.003 | 0.000 | 99% |
| 4 | 0 | 0.001 | 0.000 | 100% |
| 0 | 1 | 0.498 | 0.491 | 2% |
| 0 | 2 | 0.509 | 0.559 | 2% |
| 0 | 4 | 0.474 | 0.462 | 2% |