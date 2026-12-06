# News event study, round 3 bug-fix rerun (job 1061; first run: round 2 Task 3.2a)

Run 2026-12-06 21:44 UTC; events all to 2024-12-01; store C:\Users\brian\OneDrive\Documents\workspace\repo\stock_advisor\data.
Daily bars, events and stock sessions before 2024-12-01 only (hold-out closed). Each abnormal return runs open to open: from the first open after the event to the open 1, 5 or 20 sessions later, times the direction fixed before the run.
Market rows (`market_news_rare`): the target is the index itself; the expected return is the index's own mean open-to-open return over the 250 sessions before the event (constant-mean model). All stories of a kind that start on one session count once. Direction: +1 for a positive-tone kind, -1 for a negative-tone kind.
Per-stock rows (`news_*`): an event is a stock-session where the variant's score is set and not 0; direction is the score's sign (tone, or the session's move). The expected return comes from a market model on the stock's own index (^HSI for Hong Kong, ^GSPC for US), fitted on open-to-open returns over the 250 sessions before the event. Hong Kong and US are fitted apart; pairs across them count as uncorrelated.
The watchlist holds today's index members only, which flatters the past. The news store holds today's sources only; early years have fewer stories.

Rows tested: 34; cleared gate 2: 0. Pass: corrected t (Kolari-Pynnönen) >= 3.0, one-sided, direction fixed before the run: by tone, or by the session's move for move variants (round 1's market study was two-sided), and a Benjamini-Yekutieli find at 5% across the rows tested here. A row that clears it: cleared gate 2; gates 3 to 5 for event signals are not built.

## Rare market-level news on the index

| Ledger | Signal | Variant | Horizon | Events | Tested | Mean abnormal return | t (BMP) | r | Corrected t | p (one-sided) | BY | Status |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| L0198 | market_news_rare | severe macro, positive tone on ^HSI | 1d | 438 | 434 | -0.00055 | -0.14 | 0.000 | -0.14 | 0.5541 |  | failed |
| L0199 | market_news_rare | severe macro, positive tone on ^HSI | 5d | 438 | 434 | 0.00025 | 0.61 | 0.001 | 0.51 | 0.3066 |  | failed |
| L0200 | market_news_rare | severe macro, negative tone on ^HSI | 1d | 622 | 612 | -0.00098 | -1.22 | 0.000 | -1.22 | 0.8896 |  | failed |
| L0201 | market_news_rare | severe macro, negative tone on ^HSI | 5d | 622 | 612 | -0.00026 | 0.20 | 0.001 | 0.15 | 0.4388 |  | failed |
| L0202 | market_news_rare | severe regulation, positive tone on ^HSI | 1d | 124 | 123 | 0.00227 | 0.51 | 0.000 | 0.51 | 0.3053 |  | failed |
| L0203 | market_news_rare | severe regulation, positive tone on ^HSI | 5d | 124 | 123 | 0.00448 | 0.49 | 0.002 | 0.43 | 0.3350 |  | failed |
| L0204 | market_news_rare | severe regulation, negative tone on ^HSI | 1d | 188 | 188 | -0.00030 | 0.07 | 0.000 | 0.07 | 0.4734 |  | failed |
| L0205 | market_news_rare | severe regulation, negative tone on ^HSI | 5d | 188 | 188 | 0.00115 | 0.39 | 0.002 | 0.34 | 0.3671 |  | failed |
| L0206 | market_news_rare | severe macro, positive tone on ^GSPC | 1d | 450 | 445 | -0.00003 | -0.66 | 0.000 | -0.66 | 0.7440 |  | failed |
| L0207 | market_news_rare | severe macro, positive tone on ^GSPC | 5d | 450 | 445 | 0.00009 | -0.12 | 0.001 | -0.10 | 0.5381 |  | failed |
| L0208 | market_news_rare | severe macro, negative tone on ^GSPC | 1d | 636 | 626 | -0.00003 | -0.13 | 0.000 | -0.13 | 0.5531 |  | failed |
| L0209 | market_news_rare | severe macro, negative tone on ^GSPC | 5d | 636 | 626 | -0.00061 | 0.26 | 0.001 | 0.19 | 0.4229 |  | failed |
| L0210 | market_news_rare | severe regulation, positive tone on ^GSPC | 1d | 122 | 121 | 0.00220 | 1.49 | 0.000 | 1.49 | 0.0675 |  | failed |
| L0211 | market_news_rare | severe regulation, positive tone on ^GSPC | 5d | 122 | 121 | 0.00514 | 1.50 | 0.002 | 1.33 | 0.0913 |  | failed |
| L0212 | market_news_rare | severe regulation, negative tone on ^GSPC | 1d | 190 | 190 | 0.00103 | 1.38 | 0.000 | 1.38 | 0.0834 |  | failed |
| L0213 | market_news_rare | severe regulation, negative tone on ^GSPC | 5d | 190 | 190 | 0.00179 | 0.99 | 0.002 | 0.86 | 0.1951 |  | failed |

## Per-stock news

| Ledger | Signal | Variant | Horizon | Events | Tested | Mean abnormal return | t (BMP) | r | Corrected t | p (one-sided) | BY | Status |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| L0172 | news_severe | tone | 1d | 1271 | 1040 | -0.00169 | -1.22 | 0.000 | -1.11 | 0.8655 |  | failed |
| L0173 | news_severe | tone | 5d | 1271 | 1038 | 0.00079 | 0.35 | 0.001 | 0.27 | 0.3922 |  | failed |
| L0174 | news_severe | tone | 20d | 1271 | 1028 | -0.00040 | 0.13 | 0.002 | 0.08 | 0.4682 |  | failed |
| L0175 | news_severe | move | 1d | 1261 | 1080 | 0.00045 | -0.29 | 0.000 | -0.26 | 0.6040 |  | failed |
| L0176 | news_severe | move | 5d | 1261 | 1076 | 0.00035 | -0.51 | 0.001 | -0.39 | 0.6530 |  | failed |
| L0177 | news_severe | move | 20d | 1261 | 1067 | -0.00081 | -0.58 | 0.002 | -0.35 | 0.6357 |  | failed |
| L0178 | news_results | tone | 1d | 892 | 770 | -0.00114 | -1.74 | 0.000 | -1.54 | 0.9385 |  | failed |
| L0179 | news_results | tone | 5d | 892 | 770 | -0.00103 | -1.08 | 0.001 | -0.85 | 0.8026 |  | failed |
| L0180 | news_results | tone | 20d | 892 | 764 | -0.00157 | -1.22 | 0.002 | -0.82 | 0.7940 |  | failed |
| L0181 | news_results | move | 1d | 882 | 782 | 0.00098 | 0.98 | 0.000 | 0.87 | 0.1927 |  | failed |
| L0182 | news_results | move | 5d | 882 | 780 | 0.00141 | 0.23 | 0.001 | 0.18 | 0.4285 |  | failed |
| L0183 | news_results | move | 20d | 882 | 774 | 0.00084 | -0.61 | 0.002 | -0.41 | 0.6579 |  | failed |
| L0184 | news_deal_rating | tone | 1d | 1402 | 1273 | -0.00123 | -1.66 | 0.000 | -1.53 | 0.9374 |  | failed |
| L0185 | news_deal_rating | tone | 5d | 1402 | 1270 | -0.00007 | -1.11 | 0.000 | -0.93 | 0.8233 |  | failed |
| L0186 | news_deal_rating | tone | 20d | 1402 | 1273 | -0.00318 | -1.35 | 0.001 | -0.89 | 0.8131 |  | failed |
| L0187 | news_deal_rating | move | 1d | 1367 | 1286 | -0.00099 | -1.45 | 0.000 | -1.34 | 0.9099 |  | failed |
| L0188 | news_deal_rating | move | 5d | 1367 | 1284 | -0.00236 | -2.28 | 0.000 | -1.86 | 0.9688 |  | failed |
| L0189 | news_deal_rating | move | 20d | 1367 | 1285 | -0.00434 | -2.49 | 0.001 | -1.61 | 0.9468 |  | failed |
