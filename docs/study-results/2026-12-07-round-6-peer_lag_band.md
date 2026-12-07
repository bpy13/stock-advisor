# Round 6 gate reports: peer_lag_band

## Gate report: peer_lag_band / exit30 / 5d (2026-12-07)

Family links; universe watchlist; ledger row L0238; hold-out from 2024-12-01; run at 2026-12-07T17:10:10+08:00.

The universe holds today's watchlist members only, which flatters the past (survivors only).

| Gate | Check | Value | Pass mark | Result |
|---|---|---|---|---|
| 1 | reason and planned test | ledger L0238 | present | pass |
| 2 | mean rank IC t-stat (1199 non-overlapping periods, Newey-West lag 1) | t = 5.41 (mean IC 0.0275) | >= 3.0 | pass |
| 3 | deflated Sharpe, buy-only (top 10%, exit when out of the top 30%, 1199 periods, 14 tries, round trip HK 2.22%, US 2.31%) | 0.000 (Sharpe -0.437/period, -3.10/yr) | >= 0.95 | FAIL |
| 3 | top 10% over the universe before costs, buy-only (all in-sample periods) | 19.48%/yr | none | reported, no mark |
| 3 | turnover of the top group (all in-sample periods) | 34.9 round trips/yr | none | reported, no mark |
| 3 | break-even cost (the mean after costs is zero; all in-sample periods) | 0.56% a round trip | none | reported, no mark |

**Stopped at gate 3: failed.**

## Gate report: peer_lag_band / exit50 / 5d (2026-12-07)

Family links; universe watchlist; ledger row L0239; hold-out from 2024-12-01; run at 2026-12-07T17:10:10+08:00.

The universe holds today's watchlist members only, which flatters the past (survivors only).

| Gate | Check | Value | Pass mark | Result |
|---|---|---|---|---|
| 1 | reason and planned test | ledger L0239 | present | pass |
| 2 | mean rank IC t-stat (1199 non-overlapping periods, Newey-West lag 1) | t = 5.41 (mean IC 0.0275) | >= 3.0 | pass |
| 3 | deflated Sharpe, buy-only (top 10%, exit when out of the top 50%, 1199 periods, 14 tries, round trip HK 2.22%, US 2.31%) | 0.000 (Sharpe -0.383/period, -2.72/yr) | >= 0.95 | FAIL |
| 3 | top 10% over the universe before costs, buy-only (all in-sample periods) | 16.28%/yr | none | reported, no mark |
| 3 | turnover of the top group (all in-sample periods) | 27.1 round trips/yr | none | reported, no mark |
| 3 | break-even cost (the mean after costs is zero; all in-sample periods) | 0.60% a round trip | none | reported, no mark |

**Stopped at gate 3: failed.**

