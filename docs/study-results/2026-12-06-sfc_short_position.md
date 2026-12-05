# Round 1 gate reports: sfc_short_position

## Gate report: sfc_short_position / days_to_cover / 1d (2026-12-06)

Family short_interest; universe watchlist; ledger row L0021; hold-out from 2024-12-01; run at 2026-12-06T05:55:27+08:00.

The universe holds today's watchlist members only, which flatters the past (survivors only).

| Gate | Check | Value | Pass mark | Result |
|---|---|---|---|---|
| 1 | reason and planned test | ledger L0021 | present | pass |
| 2 | mean rank IC t-stat (3004 non-overlapping periods, Newey-West lag 1) | t = 1.69 (mean IC 0.0045) | >= 3.0 | FAIL |

**Stopped at gate 2: failed.**

## Gate report: sfc_short_position / days_to_cover / 5d (2026-12-06)

Family short_interest; universe watchlist; ledger row L0022; hold-out from 2024-12-01; run at 2026-12-06T05:55:27+08:00.

The universe holds today's watchlist members only, which flatters the past (survivors only).

| Gate | Check | Value | Pass mark | Result |
|---|---|---|---|---|
| 1 | reason and planned test | ledger L0022 | present | pass |
| 2 | mean rank IC t-stat (600 non-overlapping periods, Newey-West lag 1) | t = 1.37 (mean IC 0.0080) | >= 3.0 | FAIL |

**Stopped at gate 2: failed.**

## Gate report: sfc_short_position / change_4w / 1d (2026-12-06)

Family short_interest; universe watchlist; ledger row L0023; hold-out from 2024-12-01; run at 2026-12-06T05:55:27+08:00.

The universe holds today's watchlist members only, which flatters the past (survivors only).

| Gate | Check | Value | Pass mark | Result |
|---|---|---|---|---|
| 1 | reason and planned test | ledger L0023 | present | pass |
| 2 | mean rank IC t-stat (2984 non-overlapping periods, Newey-West lag 1) | t = 3.03 (mean IC 0.0078) | >= 3.0 | pass |
| 3 | deflated Sharpe, buy-only (top 10%, 2984 periods, 8 tries, round trip HK 2.22%) | 0.000 (Sharpe -0.255/period, -4.06/yr) | >= 0.95 | FAIL |

**Stopped at gate 3: failed.**

## Gate report: sfc_short_position / change_4w / 5d (2026-12-06)

Family short_interest; universe watchlist; ledger row L0024; hold-out from 2024-12-01; run at 2026-12-06T05:55:27+08:00.

The universe holds today's watchlist members only, which flatters the past (survivors only).

| Gate | Check | Value | Pass mark | Result |
|---|---|---|---|---|
| 1 | reason and planned test | ledger L0024 | present | pass |
| 2 | mean rank IC t-stat (596 non-overlapping periods, Newey-West lag 1) | t = 2.27 (mean IC 0.0147) | >= 3.0 | FAIL |

**Stopped at gate 2: failed.**

