# Hourly news event study, round 6 (Task 1.3)

Run 2026-12-07 09:10 UTC; stories all to 2024-12-01; store C:\Users\brian\OneDrive\Documents\workspace\repo\stock_advisor\data.
Hourly bars (US: Alpaca, Hong Kong: Futu) before 2024-12-01 only (hold-out closed). Entry: the first bar of the stock's session opening at least 15 minutes after the story; 1h exits at the next bar's open, 1d at the open one session later at the same time. Stories with no time of day, or stamped exactly on the hour (a date stamp), are left out. An event counts as in session when its first story fell inside the stock's regular hours.
Abnormal return: the stock's minus its market's over the same span (HK: mean of the other stocks; US: mean of the other stocks). One event per stock and entry bar, direction by the sign of the stories' mean tone; one-sided, Kolari-Pynnönen corrected; Benjamini-Yekutieli at 5% across these rows; pass at corrected t >= 3.0.
The watchlist holds today's index members only, which flatters the past. The labels were made in 2026 (hindsight rule of round 3).

| Ledger | Signal | Horizon | Events | Tested | Tested, story in session | Tested, story outside | Mean abnormal return | t (BMP) | r | Corrected t | p (one-sided) | BY | Status |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| L0230 | news_severe | 1h | 1070 | 1070 | 340 | 730 | -0.00044 | -0.41 | 0.000 | -0.38 | 0.6482 |  | failed |
| L0231 | news_severe | 1d | 1070 | 1068 | 339 | 729 | -0.00083 | 0.08 | 0.000 | 0.07 | 0.4726 |  | failed |
| L0232 | news_results | 1h | 772 | 769 | 211 | 558 | -0.00019 | -0.77 | 0.000 | -0.70 | 0.7573 |  | failed |
| L0233 | news_results | 1d | 772 | 768 | 210 | 558 | -0.00056 | -1.03 | 0.000 | -0.88 | 0.8114 |  | failed |
| L0234 | news_deal_rating | 1h | 961 | 958 | 361 | 597 | -0.00017 | -0.26 | 0.000 | -0.24 | 0.5952 |  | failed |
| L0235 | news_deal_rating | 1d | 961 | 957 | 359 | 598 | -0.00029 | -0.30 | 0.000 | -0.26 | 0.6037 |  | failed |
