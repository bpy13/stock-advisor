# Bench proof (Task 1.5, synthetic data only)

Written by `python -m tests.test_bench_proof`; `pytest -q tests/test_bench_proof.py` checks the same cases. Panel: 200 synthetic stocks (half HK, half US), 2011-07-01 to 2026-06-30, daily; horizon 5d; hold-out from 2024-12-01; default cost (the dearer broker on the smallest real trade). Each stock has a fixed daily drift (spread 0.05%) on top of a market factor and 1.5% daily noise.

The planted edge is persistent: the signal is the drift plus noise drawn once per stock, so the top group hardly turns over (orchestrator's call, 2026-12-06; Brian may change it). A forward-return-plus-fresh-noise signal at IC 0.05 fails gate 3 at this cost: its top group changes almost fully each period, and each change pays about 2.2% a round trip.

| Case | Expected | Result |
|---|---|---|
| Random signal (noise) | stops at gate 2 | stopped at gate 2 |
| Planted persistent edge, three strengths (variant c70 run) | passes all five gates | all five gates passed |
| Same edge with fresh noise each period (more turnover) | stops at gate 4 (double cost) | stopped at gate 4 |
| Forward return plus fresh noise, IC 0.05 | stops at gate 3 (cost) | stopped at gate 3 |
| Random signal, 100 seeds (gate 2 statistic) | fails in at least 95 | fails in 100 |
| News: planted 1% jump on 399 events, 1 day | t >= 3.0 | t = 12.33 |
| News: no effect, 20 seeds | \|t\| < 3.0 in at least 19 | in 20 |

## Random signal (noise)

| Gate | Check | Value | Pass mark | Result |
|---|---|---|---|---|
| 1 | reason and planned test | ledger L0001 | present | pass |
| 2 | mean rank IC t-stat (699 non-overlapping periods, Newey-West lag 1) | t = 0.52 (mean IC 0.0014) | >= 3.0 | FAIL |

## Planted persistent edge, three strengths (variant c70 run)

| Gate | Check | Value | Pass mark | Result |
|---|---|---|---|---|
| 1 | reason and planned test | ledger L0001 | present | pass |
| 2 | mean rank IC t-stat (699 non-overlapping periods, Newey-West lag 1) | t = 20.77 (mean IC 0.0546) | >= 3.0 | pass |
| 3 | deflated Sharpe, buy-only (top 30%, 699 periods, 1 tries, round trip HK 2.22%, US 2.31%) | 1.000 (Sharpe 0.621/period, 4.41/yr) | >= 0.95 | pass |
| 4 | mean return, first half of the history | 0.246%/period | > 0 | pass |
| 4 | mean return, second half of the history | 0.227%/period | > 0 | pass |
| 4 | mean return, HK only | 0.233%/period | > 0 | pass |
| 4 | mean return, US only | 0.215%/period | > 0 | pass |
| 4 | mean return at double the cost | 0.235%/period | > 0 | pass |
| 4 | overfitting probability across 3 variants (16 blocks) | 0.000 | <= 0.05 | pass |
| 5 | hold-out mean return from 2024-12-01 (82 periods) against in-sample 0.236%/period | 0.201%/period | same sign, >= 50% of the size | pass |

## Same edge with fresh noise each period (more turnover)

| Gate | Check | Value | Pass mark | Result |
|---|---|---|---|---|
| 1 | reason and planned test | ledger L0001 | present | pass |
| 2 | mean rank IC t-stat (699 non-overlapping periods, Newey-West lag 1) | t = 25.23 (mean IC 0.0653) | >= 3.0 | pass |
| 3 | deflated Sharpe, buy-only (top 30%, 699 periods, 1 tries, round trip HK 2.22%, US 2.31%) | 1.000 (Sharpe 0.223/period, 1.58/yr) | >= 0.95 | pass |
| 4 | mean return, first half of the history | 0.067%/period | > 0 | pass |
| 4 | mean return, second half of the history | 0.101%/period | > 0 | pass |
| 4 | mean return, HK only | 0.062%/period | > 0 | pass |
| 4 | mean return, US only | 0.062%/period | > 0 | pass |
| 4 | mean return at double the cost | -0.117%/period | > 0 | FAIL |
| 4 | overfitting probability across variants | n/a (one variant) | <= 0.05 | reported, no mark |

## Forward return plus fresh noise, IC 0.05

| Gate | Check | Value | Pass mark | Result |
|---|---|---|---|---|
| 1 | reason and planned test | ledger L0001 | present | pass |
| 2 | mean rank IC t-stat (699 non-overlapping periods, Newey-West lag 1) | t = 16.55 (mean IC 0.0455) | >= 3.0 | pass |
| 3 | deflated Sharpe, buy-only (top 10%, 699 periods, 1 tries, round trip HK 2.22%, US 2.31%) | 0.000 (Sharpe -2.309/period, -16.39/yr) | >= 0.95 | FAIL |

## Event study

| Case | Events | Mean CAR | t (BMP) | r | t (Kolari-Pynnönen) |
|---|---|---|---|---|---|
| planted 1% jump | 399 | 0.0097 | 12.33 | 0.0000 | 12.33 |
| no effect, seed 0 | 399 | -0.0003 | -0.35 | 0.0000 | -0.35 |
| no effect, seed 1 | 400 | -0.0008 | -1.06 | 0.0000 | -1.06 |
| no effect, seed 2 | 399 | -0.0006 | -0.83 | 0.0000 | -0.83 |

## Time-series gate runner for index signals (round 2 Task 1.2, synthetic data only)

Written from `python -m tests.test_bench_timeseries`; `pytest -q tests/test_bench_timeseries.py` checks the same cases. Three synthetic indices (^GSPC, ^NDX, ^HSI; market OTHER, fee table US, US, HK), 2001-07-01 to 2026-06-30, daily; horizon 5d; hold-out from 2024-12-01. Each index drifts +0.15% or -0.15% a day in regimes of about 120 sessions (10 in the choppy case) with 1% daily noise. The rule is in while the score is above 0, out (cash) otherwise, checked every 5 sessions and traded at the next open; a switch pays the dearer broker's one-way cost on the smallest real trade. The planted rule knows the regime and reads each regime block wrong with probability 1 - hit rate. `stock_advisor/bench/timeseries.py` has the method.

| Case | Expected | Result |
|---|---|---|
| Random timing rule (noise) | stops at gate 2 | stopped at gate 2 |
| Planted regime rule, hit rate 0.9 (variants 0.9 and 0.6) | passes all five gates | all five gates passed |
| Same rule on 10-session regimes (edge below the switch cost) | stops at gate 3 | stopped at gate 3 |
| Random timing rule, 100 seeds (gate 2 statistic) | fails in at least 95 | fails in 100 |
| Duplicate indices (same bars three times) | gate 2 t unchanged (dates are clusters) | equal to 6 decimals |

## Random timing rule (noise)

Expected: stops at gate 2. Result: stopped at gate 2.

| Gate | Check | Value | Pass mark | Result |
|---|---|---|---|---|
| 1 | reason and planned test | ledger L0001 | present | pass |
| 2 | in minus out forward return t-stat (1838 in, 1825 out index periods over 1221 non-overlapping dates, 3 indices; Newey-West lag 1, dates as clusters) | t = 0.64 (difference 0.051%/period) | >= 3.0 | FAIL |

### Planted regime rule, hit rate 0.9 (variant a; b is 0.6)

Expected: passes all five gates. Result: all five gates passed.

| Gate | Check | Value | Pass mark | Result |
|---|---|---|---|---|
| 1 | reason and planned test | ledger L0001 | present | pass |
| 2 | in minus out forward return t-stat (1650 in, 2013 out index periods over 1221 non-overlapping dates, 3 indices; Newey-West lag 1, dates as clusters) | t = 17.37 (difference 1.322%/period) | >= 3.0 | pass |
| 3 | deflated Sharpe of the excess over buy-and-hold (1221 periods, 1 tries, 101 switches at HK sell 1.11% / buy 1.11%, US sell 1.16% / buy 1.15%) | 1.000 (Sharpe 0.276/period, 1.96/yr; mean excess 0.274%/period) | >= 0.95 | pass |
| 3 | the rule: Sharpe and worst fall (no mark) | Sharpe 0.343/period, mean 0.314%/period, worst fall -10.7% | reported | reported, no mark |
| 3 | buy-and-hold: Sharpe and worst fall (no mark) | Sharpe 0.029/period, mean 0.040%/period, worst fall -61.8% | reported | reported, no mark |
| 4 | mean excess, first half of the history | 0.262%/period | > 0 | pass |
| 4 | mean excess, second half of the history | 0.286%/period | > 0 | pass |
| 4 | mean excess, ^GSPC only | 0.219%/period | > 0 | pass |
| 4 | mean excess, ^HSI only | 0.339%/period | > 0 | pass |
| 4 | mean excess, ^NDX only | 0.263%/period | > 0 | pass |
| 4 | mean excess at double the cost | 0.243%/period | > 0 | pass |
| 4 | overfitting probability across 2 variants (16 blocks, excess series) | 0.017 | <= 0.05 | pass |
| 5 | hold-out mean excess from 2024-12-01 (82 periods) against in-sample 0.274%/period | 0.180%/period | same sign, >= 50% of the size | pass |

### Same rule on 10-session regimes (edge below the switch cost)

Expected: stops at gate 3. Result: stopped at gate 3.

| Gate | Check | Value | Pass mark | Result |
|---|---|---|---|---|
| 1 | reason and planned test | ledger L0001 | present | pass |
| 2 | in minus out forward return t-stat (1831 in, 1832 out index periods over 1221 non-overlapping dates, 3 indices; Newey-West lag 1, dates as clusters) | t = 8.03 (difference 0.609%/period) | >= 3.0 | pass |
| 3 | deflated Sharpe of the excess over buy-and-hold (1221 periods, 1 tries, 1131 switches at HK sell 1.11% / buy 1.11%, US sell 1.16% / buy 1.15%) | 0.000 (Sharpe -0.241/period, -1.71/yr; mean excess -0.243%/period) | >= 0.95 | FAIL |
| 3 | the rule: Sharpe and worst fall (no mark) | Sharpe -0.160/period, mean -0.157%/period, worst fall -88.3% | reported | reported, no mark |
| 3 | buy-and-hold: Sharpe and worst fall (no mark) | Sharpe 0.062/period, mean 0.086%/period, worst fall -24.5% | reported | reported, no mark |
