# Round 8 gate reports: reversal_band

## Gate report: reversal_band / exit50_futu / 5d (2026-12-07)

Family reversal; universe watchlist; ledger row L0244; hold-out from 2024-12-01; run at 2026-12-07T18:16:17+08:00.

The universe holds today's watchlist members only, which flatters the past (survivors only).

| Gate | Check | Value | Pass mark | Result |
|---|---|---|---|---|
| 1 | reason and planned test | ledger L0244 | present | pass |
| 2 | mean rank IC t-stat (1242 non-overlapping periods, Newey-West lag 1) | t = 5.91 (mean IC 0.0357) | >= 3.0 | pass |
| 3 | deflated Sharpe, buy-only (top 10%, exit when out of the top 50%, 1242 periods, 15 tries, round trip HK 0.52%, US 0.31%, futu at HK$10,000) | 0.326 (Sharpe 0.036/period, 0.26/yr) | >= 0.95 | FAIL |
| 3 | top 10% over the universe before costs, buy-only (all in-sample periods) | 17.59%/yr | none | reported, no mark |
| 3 | turnover of the top group (all in-sample periods) | 26.8 round trips/yr | none | reported, no mark |
| 3 | break-even cost (the mean after costs is zero; all in-sample periods) | 0.66% a round trip | none | reported, no mark |

**Stopped at gate 3: failed.**

## Gate report: reversal_band / top1_futu / 5d (2026-12-07)

Family reversal; universe watchlist; ledger row L0245; hold-out from 2024-12-01; run at 2026-12-07T18:16:17+08:00.

The universe holds today's watchlist members only, which flatters the past (survivors only).

| Gate | Check | Value | Pass mark | Result |
|---|---|---|---|---|
| 1 | reason and planned test | ledger L0245 | present | pass |
| 2 | mean rank IC t-stat (1242 non-overlapping periods, Newey-West lag 1) | t = 5.91 (mean IC 0.0357) | >= 3.0 | pass |
| 3 | deflated Sharpe, buy-only (1 positions, exit when out of the top 50%, 1242 periods, 15 tries, round trip HK 0.52%, US 0.31%, futu at HK$10,000) | 0.966 (Sharpe 0.055/period, 0.39/yr) | >= 0.95 | pass |
| 3 | 1 positions over the universe before costs, buy-only (all in-sample periods) | 51.24%/yr | none | reported, no mark |
| 3 | turnover of the top group (all in-sample periods) | 26.4 round trips/yr | none | reported, no mark |
| 3 | break-even cost (the mean after costs is zero; all in-sample periods) | 1.94% a round trip | none | reported, no mark |
| 4 | mean return, first half of the history (out-of-sample) | 0.756%/period | > 0 | pass |
| 4 | mean return, second half of the history (out-of-sample) | 0.775%/period | > 0 | pass |
| 4 | mean return, HK only (out-of-sample) | 0.685%/period | > 0 | pass |
| 4 | mean return, US only (out-of-sample) | 0.176%/period | > 0 | pass |
| 4 | mean return at double the cost (out-of-sample) | 0.514%/period | > 0 | pass |
| 4 | overfitting probability across this variant and 3 noise variants (16 blocks) | 0.013 | <= 0.05 | pass |
| 4 | overfitting probability across 6 variants (old check, no pass mark) | 0.000 | none | reported, no mark |
| 5 | hold-out mean return from 2024-12-01 (102 periods) against in-sample 0.765%/period | -0.930%/period | same sign, >= 50% of the size | FAIL |

**Stopped at gate 5: failed.**

## Gate report: reversal_band / top3_futu / 5d (2026-12-07)

Family reversal; universe watchlist; ledger row L0246; hold-out from 2024-12-01; run at 2026-12-07T18:16:17+08:00.

The universe holds today's watchlist members only, which flatters the past (survivors only).

| Gate | Check | Value | Pass mark | Result |
|---|---|---|---|---|
| 1 | reason and planned test | ledger L0246 | present | pass |
| 2 | mean rank IC t-stat (1242 non-overlapping periods, Newey-West lag 1) | t = 5.91 (mean IC 0.0357) | >= 3.0 | pass |
| 3 | deflated Sharpe, buy-only (3 positions, exit when out of the top 50%, 1242 periods, 15 tries, round trip HK 1.16%, US 0.92%, futu at HK$3,333) | 0.041 (Sharpe 0.001/period, 0.01/yr) | >= 0.95 | FAIL |
| 3 | 3 positions over the universe before costs, buy-only (all in-sample periods) | 29.38%/yr | none | reported, no mark |
| 3 | turnover of the top group (all in-sample periods) | 26.1 round trips/yr | none | reported, no mark |
| 3 | break-even cost (the mean after costs is zero; all in-sample periods) | 1.13% a round trip | none | reported, no mark |

**Stopped at gate 3: failed.**

## Gate report: reversal_band / top5_futu / 5d (2026-12-07)

Family reversal; universe watchlist; ledger row L0247; hold-out from 2024-12-01; run at 2026-12-07T18:16:17+08:00.

The universe holds today's watchlist members only, which flatters the past (survivors only).

| Gate | Check | Value | Pass mark | Result |
|---|---|---|---|---|
| 1 | reason and planned test | ledger L0247 | present | pass |
| 2 | mean rank IC t-stat (1242 non-overlapping periods, Newey-West lag 1) | t = 5.91 (mean IC 0.0357) | >= 3.0 | pass |
| 3 | deflated Sharpe, buy-only (5 positions, exit when out of the top 50%, 1242 periods, 15 tries, round trip HK 1.72%, US 1.54%, futu at HK$2,000) | 0.000 (Sharpe -0.124/period, -0.88/yr) | >= 0.95 | FAIL |
| 3 | 5 positions over the universe before costs, buy-only (all in-sample periods) | 20.27%/yr | none | reported, no mark |
| 3 | turnover of the top group (all in-sample periods) | 26.3 round trips/yr | none | reported, no mark |
| 3 | break-even cost (the mean after costs is zero; all in-sample periods) | 0.77% a round trip | none | reported, no mark |

**Stopped at gate 3: failed.**

