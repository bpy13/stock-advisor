# Index-change event study, round 12

Run 2026-12-07 13:23 UTC; effective dates 2016-01-04 to 2024-11-29; store C:\Users\brian\OneDrive\Documents\workspace\repo\stock_advisor\data. No bar from 2024-12-01 on is read (hold-out closed).
Entry at the open of the first session after the effective date; open-to-open log return minus the mean of the members on the effective date over the same span. Scale: daily abnormal returns over up to 250 sessions before the effective date, from the served bars (the guard keeps only 30 sessions before a spell).
Caveats: the test starts at the effective date, not the announcement (about 5 trading days earlier, where most of the move falls). Removals cover only names that kept trading after removal, a chosen subset; bought-out names are counted under 'no bars after removal'.
Pass: corrected t (Kolari-Pynnönen) >= 3.0, one-sided (both variants up), and a Benjamini-Yekutieli find at 5% across the rows; under 100 events tested fails.

| Ledger | Variant | Horizon | Events | Tested | Mean abnormal return | t (BMP) | r | Corrected t | p (one-sided) | BY | Status |
|---|---|---|---|---|---|---|---|---|---|---|---|
| L0252 | add_post | 5d | 188 | 149 | -0.00364 | -1.41 | 0.000 | -1.38 | 0.9165 |  | failed |
| L0253 | add_post | 20d | 188 | 149 | -0.00464 | -0.53 | 0.000 | -0.51 | 0.6958 |  | failed |
| L0254 | del_post | 5d | 189 | 86 | -0.01081 | -1.20 | 0.001 | -1.16 | 0.8767 |  | failed (too few events (86 tested)) |
| L0255 | del_post | 20d | 189 | 85 | -0.03145 | -2.25 | 0.001 | -2.14 | 0.9837 |  | failed (too few events (85 tested)) |

## Events left out

| Variant | Horizon | no membership spell | suspect in the universe guard | no guarded bars | horizon reaches the hold-out | no bars after removal (bought out or delisted) | a bar missing in the horizon | gap of over 10 sessions in the estimation window | fewer than 60 sessions before | one-day move beyond 40% |
|---|---|---|---|---|---|---|---|---|---|---|
| add_post | 5d | 0 | 2 | 0 | 1 | 0 | 1 | 0 | 32 | 3 |
| add_post | 20d | 0 | 2 | 0 | 1 | 0 | 1 | 0 | 32 | 3 |
| del_post | 5d | 0 | 11 | 0 | 1 | 79 | 3 | 0 | 4 | 5 |
| del_post | 20d | 0 | 11 | 0 | 1 | 79 | 4 | 0 | 4 | 5 |
