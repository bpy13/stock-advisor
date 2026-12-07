# Round 5 gate reports: insider_buying

## insider_buying / net / 60d (ledger L0227)

**Stopped at gate 2: failed.** too few periods: 37 non-overlapping periods before the hold-out; the round needs 60.

## insider_buying / buy_only / 60d (ledger L0229)

**Stopped at gate 2: failed.** too few periods: 37 non-overlapping periods before the hold-out; the round needs 60.

## Gate report: insider_buying / net / 20d (2026-12-07)

Family insider; universe watchlist; ledger row L0226; hold-out from 2024-12-01; run at 2026-12-07T15:49:08+08:00.

The universe holds today's watchlist members only, which flatters the past (survivors only).

| Gate | Check | Value | Pass mark | Result |
|---|---|---|---|---|
| 1 | reason and planned test | ledger L0226 | present | pass |
| 2 | mean rank IC t-stat (112 non-overlapping periods, Newey-West lag 1) | t = -1.99 (mean IC -0.0322) | >= 3.0 | FAIL |

**Stopped at gate 2: failed.**

## Gate report: insider_buying / buy_only / 20d (2026-12-07)

Family insider; universe watchlist; ledger row L0228; hold-out from 2024-12-01; run at 2026-12-07T15:49:08+08:00.

The universe holds today's watchlist members only, which flatters the past (survivors only).

| Gate | Check | Value | Pass mark | Result |
|---|---|---|---|---|
| 1 | reason and planned test | ledger L0228 | present | pass |
| 2 | mean rank IC t-stat (112 non-overlapping periods, Newey-West lag 1) | t = -0.36 (mean IC -0.0038) | >= 3.0 | FAIL |

**Stopped at gate 2: failed.**

