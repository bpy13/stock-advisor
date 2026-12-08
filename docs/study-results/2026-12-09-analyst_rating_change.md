# Analyst rating event study, round 22

Run 2026-12-08 16:30 UTC; stamp dates 2016-01-01 to 2024-11-30 (US calendar); store C:\Users\brian\OneDrive\Documents\workspace\repo\stock_advisor\data. No bar or stamp from 2024-12-01 on is read (hold-out closed).
Entry at the open of the first session after the stamp's date; open-to-open log return minus the mean of the other US watchlist stocks over the same span. Scale: daily abnormal returns over up to 250 sessions before the stamp's date.
Caveats: the test starts the day after the stamp (its meaning is doubtful), so the first-day jump is not measured. Past rows may have been edited or dropped before the first load (2026-12-08). The watchlist holds today's stocks only, which flatters the past.
Pass: corrected t (Kolari-Pynnönen) at least 3.0 in the fixed direction (upgrades up, downgrades down), one-sided, and a Benjamini-Yekutieli find at 5% across the rows; under 100 events tested fails. A row that clears gate 2 is recorded failed at gate 3 (gates 3 to 5 not built for rating events).

| Ledger | Variant | Horizon | Events | Tested | Mean abnormal return | t (BMP) | r | Corrected t | p (one-sided) | BY | Status | Gate |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| L0268 | upgrade | 5d | 2128 | 1997 | 0.00083 | 0.07 | 0.000 | 0.07 | 0.4725 |  | failed | 2 |
| L0269 | upgrade | 20d | 2128 | 1983 | 0.00157 | -0.64 | 0.000 | -0.56 | 0.7116 |  | failed | 2 |
| L0270 | downgrade | 5d | 1863 | 1769 | -0.00075 | -0.87 | 0.000 | -0.80 | 0.2128 |  | failed | 2 |
| L0271 | downgrade | 20d | 1863 | 1763 | 0.00111 | 0.22 | 0.000 | 0.18 | 0.5726 |  | failed | 2 |

## Events left out

| Variant | Horizon | up and down on one date | no bars | horizon reaches the hold-out | a bar missing in the horizon | fewer than 60 sessions before | one-day move beyond 40% |
|---|---|---|---|---|---|---|---|
| upgrade | 5d | 33 | 0 | 5 | 0 | 78 | 15 |
| upgrade | 20d | 33 | 0 | 19 | 0 | 78 | 15 |
| downgrade | 5d | 33 | 0 | 4 | 0 | 56 | 1 |
| downgrade | 20d | 33 | 0 | 10 | 0 | 56 | 1 |
