# Round 8 gate reports: peer_lag_band

## Gate report: peer_lag_band / exit50_futu / 5d (2026-12-07)

Family links; universe watchlist; ledger row L0248; hold-out from 2024-12-01; run at 2026-12-07T18:16:17+08:00.

The universe holds today's watchlist members only, which flatters the past (survivors only).

| Gate | Check | Value | Pass mark | Result |
|---|---|---|---|---|
| 1 | reason and planned test | ledger L0248 | present | pass |
| 2 | mean rank IC t-stat (1199 non-overlapping periods, Newey-West lag 1) | t = 5.41 (mean IC 0.0275) | >= 3.0 | pass |
| 3 | deflated Sharpe, buy-only (top 10%, exit when out of the top 50%, 1199 periods, 15 tries, round trip HK 0.52%, US 0.31%, futu at HK$10,000) | 0.214 (Sharpe 0.028/period, 0.20/yr) | >= 0.95 | FAIL |
| 3 | top 10% over the universe before costs, buy-only (all in-sample periods) | 16.28%/yr | none | reported, no mark |
| 3 | turnover of the top group (all in-sample periods) | 27.1 round trips/yr | none | reported, no mark |
| 3 | break-even cost (the mean after costs is zero; all in-sample periods) | 0.60% a round trip | none | reported, no mark |

**Stopped at gate 3: failed.**

## Gate report: peer_lag_band / top1_futu / 5d (2026-12-07)

Family links; universe watchlist; ledger row L0249; hold-out from 2024-12-01; run at 2026-12-07T18:16:17+08:00.

The universe holds today's watchlist members only, which flatters the past (survivors only).

| Gate | Check | Value | Pass mark | Result |
|---|---|---|---|---|
| 1 | reason and planned test | ledger L0249 | present | pass |
| 2 | mean rank IC t-stat (1199 non-overlapping periods, Newey-West lag 1) | t = 5.41 (mean IC 0.0275) | >= 3.0 | pass |
| 3 | deflated Sharpe, buy-only (1 positions, exit when out of the top 50%, 1199 periods, 15 tries, round trip HK 0.52%, US 0.31%, futu at HK$10,000) | 0.964 (Sharpe 0.100/period, 0.71/yr) | >= 0.95 | pass |
| 3 | 1 positions over the universe before costs, buy-only (all in-sample periods) | 45.57%/yr | none | reported, no mark |
| 3 | turnover of the top group (all in-sample periods) | 28.2 round trips/yr | none | reported, no mark |
| 3 | break-even cost (the mean after costs is zero; all in-sample periods) | 1.62% a round trip | none | reported, no mark |
| 4 | mean return, first half of the history (out-of-sample) | 0.692%/period | > 0 | pass |
| 4 | mean return, second half of the history (out-of-sample) | 0.573%/period | > 0 | pass |
| 4 | mean return, HK only (out-of-sample) | 0.493%/period | > 0 | pass |
| 4 | mean return, US only (out-of-sample) | -0.201%/period | > 0 | FAIL |
| 4 | mean return at double the cost (out-of-sample) | 0.361%/period | > 0 | pass |
| 4 | overfitting probability across this variant and 3 noise variants (16 blocks) | 0.001 | <= 0.05 | pass |
| 4 | overfitting probability across 6 variants (old check, no pass mark) | 0.000 | none | reported, no mark |

**Stopped at gate 4: failed.**

## Gate report: peer_lag_band / top3_futu / 5d (2026-12-07)

Family links; universe watchlist; ledger row L0250; hold-out from 2024-12-01; run at 2026-12-07T18:16:17+08:00.

The universe holds today's watchlist members only, which flatters the past (survivors only).

| Gate | Check | Value | Pass mark | Result |
|---|---|---|---|---|
| 1 | reason and planned test | ledger L0250 | present | pass |
| 2 | mean rank IC t-stat (1199 non-overlapping periods, Newey-West lag 1) | t = 5.41 (mean IC 0.0275) | >= 3.0 | pass |
| 3 | deflated Sharpe, buy-only (3 positions, exit when out of the top 50%, 1199 periods, 15 tries, round trip HK 1.16%, US 0.92%, futu at HK$3,333) | 0.004 (Sharpe -0.026/period, -0.18/yr) | >= 0.95 | FAIL |
| 3 | 3 positions over the universe before costs, buy-only (all in-sample periods) | 25.54%/yr | none | reported, no mark |
| 3 | turnover of the top group (all in-sample periods) | 27.2 round trips/yr | none | reported, no mark |
| 3 | break-even cost (the mean after costs is zero; all in-sample periods) | 0.94% a round trip | none | reported, no mark |

**Stopped at gate 3: failed.**

## Gate report: peer_lag_band / top5_futu / 5d (2026-12-07)

Family links; universe watchlist; ledger row L0251; hold-out from 2024-12-01; run at 2026-12-07T18:16:17+08:00.

The universe holds today's watchlist members only, which flatters the past (survivors only).

| Gate | Check | Value | Pass mark | Result |
|---|---|---|---|---|
| 1 | reason and planned test | ledger L0251 | present | pass |
| 2 | mean rank IC t-stat (1199 non-overlapping periods, Newey-West lag 1) | t = 5.41 (mean IC 0.0275) | >= 3.0 | pass |
| 3 | deflated Sharpe, buy-only (5 positions, exit when out of the top 50%, 1199 periods, 15 tries, round trip HK 1.72%, US 1.54%, futu at HK$2,000) | 0.000 (Sharpe -0.142/period, -1.01/yr) | >= 0.95 | FAIL |
| 3 | 5 positions over the universe before costs, buy-only (all in-sample periods) | 20.34%/yr | none | reported, no mark |
| 3 | turnover of the top group (all in-sample periods) | 26.7 round trips/yr | none | reported, no mark |
| 3 | break-even cost (the mean after costs is zero; all in-sample periods) | 0.76% a round trip | none | reported, no mark |

**Stopped at gate 3: failed.**

