# Market-level news event study, round 1: rerun after the gap fix (Task 5.2)

Source: queue job 917 (`stock_advisor.bench.news_events run --rerun`, snapshot of commit d1ce06d),
ledger rows L0037 to L0156. It replaces the first run, job 899
(`2026-12-06-market-news-events.md`), whose event-study CARs carried minus the mean overnight gap
(Task 5.1 review; `docs/known-issues.md`, "Pre-release review of the signals bench").

## Result

- **0 news event kinds pass.** 120 tests: 80 daily rows failed and 40 hourly rows are exploratory
  (they cannot pass). No signal goes on to gate 3, and the hold-out stays closed.
- **The 19 first-run passes are gone.** With the gap added back, ^HSI 1-day rows fall from a corrected
  t of about -5 to between -0.73 and 0.48 (mean CAR -0.00006 to 0.00041). The first run's
  "drift" was the bug, as the review said.
- **Best rows by index and horizon** (corrected t, Kolari-Pynnonen):

| Index | Horizon | Rows | Best kind | Ledger | t (KP) | Status |
|---|---|---|---|---|---|---|
| ^HSI | 1 day | 20 | category=trade_tariffs | L0057 | -0.73 | all failed |
| ^HSI | 5 days | 20 | sources=5+ | L0096 | 0.97 | all failed |
| ^HSI | 1 hour | 20 | category=geopolitical_tension | L0041 | -2.27 | exploratory |
| ^GSPC | 1 day | 20 | category=cyber_security | L0124 | -1.46 | all failed |
| ^GSPC | 5 days | 20 | category=cyber_security | L0144 | -1.41 | all failed |
| ^GSPC | 1 hour | 20 | category=company_results | L0109 | -1.24 | exploratory |

- **Ledger.** Each of the 120 rows now holds its new result, then a dated correction note and the
  first run's status and result. A rerun that fixes a bug counts no new try (as in requests
  Task R26), so the count of tries is unchanged.
- **What it means for round 2.** The conclusion of the first report holds and is now cleaner:
  "any event of a kind" falls on nearly every trading day and carries no market-level effect.
  A news signal needs to be rarer and sharper (top severity, 5+ sources, novelty, or event days
  against no-event days). That is a new ledger variant, not a rerun.

The method comparison with `results.json` of 2026-10-28 is in the first report and is unchanged.
The study notes below are the job's own `result.md`, unchanged.

---

# Market-level news event study, round 1

Run 2026-12-05 23:31 UTC; events 1,835,910 (1990-01-01 to 2026-12-05); store C:\Users\brian\OneDrive\Documents\workspace\repo\stock_advisor\data.
Daily bars and events before 2024-12-01 only (hold-out closed). Each event starts at the first bar open after it was published. Index on its own: constant-mean model, 250-bar estimation window; all events of a kind on one bar count once.
Hourly rows: Yahoo 60m bars (about two years, after the hold-out start); events with a time of day only; exploratory, they cannot pass.
The news store holds today's sources only; coverage grows over the years, so early years have fewer events per kind.

Daily rows tested: 80; passed: 0. Pass: |t (Kolari-Pynnönen)| >= 3.0 and Benjamini-Yekutieli at 5% across the daily rows. Hourly rows are exploratory.

| Index | Horizon | Kind | Ledger | Events | Event bars | Mean CAR | t (BMP) | r | t (KP) | p | BY | Status |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| ^HSI | 1h | category=trade_tariffs | L0037 | 2625 | 747 | -0.00025 | -1.72 | 0.000 | -1.72 | 0.0850 |  | exploratory |
| ^HSI | 1h | category=monetary_policy | L0038 | 1534 | 495 | -0.00010 | -0.54 | 0.000 | -0.54 | 0.5858 |  | exploratory |
| ^HSI | 1h | category=fiscal_regulation | L0039 | 2945 | 702 | -0.00015 | -1.05 | 0.000 | -1.05 | 0.2930 |  | exploratory |
| ^HSI | 1h | category=war_conflict | L0040 | 6803 | 1161 | -0.00019 | -1.71 | 0.000 | -1.71 | 0.0877 |  | exploratory |
| ^HSI | 1h | category=geopolitical_tension | L0041 | 3381 | 884 | -0.00033 | -2.27 | 0.000 | -2.27 | 0.0234 |  | exploratory |
| ^HSI | 1h | category=terrorism | L0042 | 5098 | 918 | -0.00008 | -0.86 | 0.000 | -0.86 | 0.3915 |  | exploratory |
| ^HSI | 1h | category=pandemic_health | L0043 | 1360 | 536 | -0.00028 | -1.54 | 0.000 | -1.54 | 0.1236 |  | exploratory |
| ^HSI | 1h | category=cyber_security | L0044 | 1286 | 499 | -0.00022 | -1.14 | 0.000 | -1.14 | 0.2523 |  | exploratory |
| ^HSI | 1h | category=natural_disaster | L0045 | 2341 | 701 | -0.00017 | -1.02 | 0.000 | -1.02 | 0.3062 |  | exploratory |
| ^HSI | 1h | category=financial_crisis | L0046 | 2856 | 690 | -0.00018 | -1.08 | 0.000 | -1.08 | 0.2814 |  | exploratory |
| ^HSI | 1h | category=election_politics | L0047 | 6604 | 915 | -0.00022 | -1.54 | 0.000 | -1.54 | 0.1234 |  | exploratory |
| ^HSI | 1h | category=energy_commodities | L0048 | 1639 | 537 | -0.00016 | -1.09 | 0.000 | -1.09 | 0.2765 |  | exploratory |
| ^HSI | 1h | category=company_results | L0049 | 2323 | 445 | -0.00036 | -1.39 | 0.000 | -1.39 | 0.1657 |  | exploratory |
| ^HSI | 1h | category=company_corporate_action | L0050 | 2046 | 543 | -0.00028 | -1.28 | 0.000 | -1.28 | 0.2023 |  | exploratory |
| ^HSI | 1h | category=other | L0051 | 53587 | 2428 | -0.00001 | -0.34 | 0.000 | -0.34 | 0.7327 |  | exploratory |
| ^HSI | 1h | tone=positive | L0052 | 36064 | 2029 | -0.00010 | -1.32 | 0.000 | -1.32 | 0.1881 |  | exploratory |
| ^HSI | 1h | tone=negative | L0053 | 60364 | 2649 | 0.00001 | -0.10 | 0.000 | -0.10 | 0.9199 |  | exploratory |
| ^HSI | 1h | sources=1 | L0054 | 86875 | 2881 | 0.00000 | -0.16 | 0.000 | -0.16 | 0.8733 |  | exploratory |
| ^HSI | 1h | sources=2-4 | L0055 | 8442 | 1048 | -0.00012 | -1.27 | 0.000 | -1.27 | 0.2042 |  | exploratory |
| ^HSI | 1h | sources=5+ | L0056 | 1111 | 93 | -0.00013 | -0.24 | 0.000 | -0.24 | 0.8141 |  | exploratory |
| ^HSI | 1d | category=trade_tariffs | L0057 | 18491 | 5464 | -0.00003 | -0.73 | 0.000 | -0.73 | 0.4646 |  | failed |
| ^HSI | 1d | category=monetary_policy | L0058 | 21700 | 5665 | 0.00001 | -0.51 | 0.000 | -0.51 | 0.6095 |  | failed |
| ^HSI | 1d | category=fiscal_regulation | L0059 | 41363 | 6182 | 0.00001 | -0.27 | 0.000 | -0.27 | 0.7894 |  | failed |
| ^HSI | 1d | category=war_conflict | L0060 | 71244 | 6299 | 0.00000 | -0.35 | 0.000 | -0.35 | 0.7286 |  | failed |
| ^HSI | 1d | category=geopolitical_tension | L0061 | 37830 | 6227 | 0.00000 | -0.38 | 0.000 | -0.38 | 0.7053 |  | failed |
| ^HSI | 1d | category=terrorism | L0062 | 89451 | 6314 | -0.00001 | -0.39 | 0.000 | -0.39 | 0.6932 |  | failed |
| ^HSI | 1d | category=pandemic_health | L0063 | 33118 | 5202 | -0.00002 | -0.38 | 0.000 | -0.38 | 0.7010 |  | failed |
| ^HSI | 1d | category=cyber_security | L0064 | 15889 | 5448 | 0.00005 | -0.16 | 0.000 | -0.16 | 0.8690 |  | failed |
| ^HSI | 1d | category=natural_disaster | L0065 | 22413 | 5443 | 0.00004 | -0.10 | 0.000 | -0.10 | 0.9214 |  | failed |
| ^HSI | 1d | category=financial_crisis | L0066 | 57157 | 6254 | -0.00001 | -0.38 | 0.000 | -0.38 | 0.7069 |  | failed |
| ^HSI | 1d | category=election_politics | L0067 | 84021 | 6317 | -0.00001 | -0.43 | 0.000 | -0.43 | 0.6658 |  | failed |
| ^HSI | 1d | category=energy_commodities | L0068 | 17258 | 5147 | -0.00006 | -0.72 | 0.000 | -0.72 | 0.4742 |  | failed |
| ^HSI | 1d | category=company_results | L0069 | 33071 | 5768 | 0.00006 | 0.06 | 0.000 | 0.06 | 0.9511 |  | failed |
| ^HSI | 1d | category=company_corporate_action | L0070 | 44703 | 6066 | -0.00002 | -0.53 | 0.000 | -0.53 | 0.5951 |  | failed |
| ^HSI | 1d | category=other | L0071 | 882089 | 6326 | -0.00001 | -0.44 | 0.000 | -0.44 | 0.6575 |  | failed |
| ^HSI | 1d | tone=positive | L0072 | 609547 | 6326 | -0.00001 | -0.44 | 0.000 | -0.44 | 0.6575 |  | failed |
| ^HSI | 1d | tone=negative | L0073 | 860251 | 6326 | -0.00001 | -0.44 | 0.000 | -0.44 | 0.6575 |  | failed |
| ^HSI | 1d | sources=1 | L0074 | 1402873 | 6326 | -0.00001 | -0.44 | 0.000 | -0.44 | 0.6575 |  | failed |
| ^HSI | 1d | sources=2-4 | L0075 | 63820 | 6271 | -0.00001 | -0.45 | 0.000 | -0.45 | 0.6512 |  | failed |
| ^HSI | 1d | sources=5+ | L0076 | 3105 | 53 | 0.00041 | 0.48 | 0.000 | 0.48 | 0.6318 |  | failed |
| ^HSI | 5d | category=trade_tariffs | L0077 | 18491 | 5460 | -0.00010 | -0.87 | 0.001 | -0.41 | 0.6815 |  | failed |
| ^HSI | 5d | category=monetary_policy | L0078 | 21700 | 5663 | -0.00037 | -1.55 | 0.001 | -0.72 | 0.4725 |  | failed |
| ^HSI | 5d | category=fiscal_regulation | L0079 | 41363 | 6178 | -0.00029 | -1.42 | 0.001 | -0.64 | 0.5216 |  | failed |
| ^HSI | 5d | category=war_conflict | L0080 | 71244 | 6295 | -0.00018 | -1.15 | 0.001 | -0.52 | 0.6064 |  | failed |
| ^HSI | 5d | category=geopolitical_tension | L0081 | 37830 | 6223 | -0.00026 | -1.34 | 0.001 | -0.61 | 0.5451 |  | failed |
| ^HSI | 5d | category=terrorism | L0082 | 89451 | 6310 | -0.00017 | -1.12 | 0.001 | -0.50 | 0.6168 |  | failed |
| ^HSI | 5d | category=pandemic_health | L0083 | 33118 | 5199 | 0.00008 | -0.52 | 0.001 | -0.25 | 0.8030 |  | failed |
| ^HSI | 5d | category=cyber_security | L0084 | 15889 | 5445 | -0.00030 | -1.46 | 0.001 | -0.69 | 0.4904 |  | failed |
| ^HSI | 5d | category=natural_disaster | L0085 | 22413 | 5439 | -0.00009 | -0.74 | 0.001 | -0.35 | 0.7271 |  | failed |
| ^HSI | 5d | category=financial_crisis | L0086 | 57157 | 6250 | -0.00014 | -1.03 | 0.001 | -0.46 | 0.6433 |  | failed |
| ^HSI | 5d | category=election_politics | L0087 | 84021 | 6313 | -0.00017 | -1.15 | 0.001 | -0.51 | 0.6078 |  | failed |
| ^HSI | 5d | category=energy_commodities | L0088 | 17258 | 5145 | -0.00021 | -0.83 | 0.001 | -0.40 | 0.6895 |  | failed |
| ^HSI | 5d | category=company_results | L0089 | 33071 | 5764 | -0.00007 | -0.71 | 0.001 | -0.33 | 0.7424 |  | failed |
| ^HSI | 5d | category=company_corporate_action | L0090 | 44703 | 6062 | -0.00016 | -1.00 | 0.001 | -0.46 | 0.6489 |  | failed |
| ^HSI | 5d | category=other | L0091 | 882089 | 6322 | -0.00018 | -1.15 | 0.001 | -0.51 | 0.6067 |  | failed |
| ^HSI | 5d | tone=positive | L0092 | 609547 | 6322 | -0.00018 | -1.15 | 0.001 | -0.51 | 0.6067 |  | failed |
| ^HSI | 5d | tone=negative | L0093 | 860251 | 6322 | -0.00018 | -1.15 | 0.001 | -0.51 | 0.6067 |  | failed |
| ^HSI | 5d | sources=1 | L0094 | 1402873 | 6322 | -0.00018 | -1.15 | 0.001 | -0.51 | 0.6067 |  | failed |
| ^HSI | 5d | sources=2-4 | L0095 | 63820 | 6267 | -0.00011 | -1.02 | 0.001 | -0.46 | 0.6471 |  | failed |
| ^HSI | 5d | sources=5+ | L0096 | 3105 | 53 | 0.00451 | 2.21 | 0.074 | 0.97 | 0.3343 |  | failed |
| ^GSPC | 1h | category=trade_tariffs | L0097 | 2624 | 928 | 0.00004 | 0.20 | 0.000 | 0.20 | 0.8429 |  | exploratory |
| ^GSPC | 1h | category=monetary_policy | L0098 | 1540 | 637 | -0.00001 | -0.36 | 0.000 | -0.36 | 0.7193 |  | exploratory |
| ^GSPC | 1h | category=fiscal_regulation | L0099 | 2951 | 1152 | 0.00011 | 0.97 | 0.000 | 0.97 | 0.3302 |  | exploratory |
| ^GSPC | 1h | category=war_conflict | L0100 | 6806 | 1564 | 0.00003 | 0.33 | 0.000 | 0.33 | 0.7382 |  | exploratory |
| ^GSPC | 1h | category=geopolitical_tension | L0101 | 3383 | 1154 | 0.00004 | -0.07 | 0.000 | -0.07 | 0.9456 |  | exploratory |
| ^GSPC | 1h | category=terrorism | L0102 | 5100 | 1513 | -0.00005 | -0.42 | 0.000 | -0.42 | 0.6724 |  | exploratory |
| ^GSPC | 1h | category=pandemic_health | L0103 | 1362 | 635 | 0.00006 | 0.27 | 0.000 | 0.27 | 0.7866 |  | exploratory |
| ^GSPC | 1h | category=cyber_security | L0104 | 1291 | 625 | 0.00003 | 0.22 | 0.000 | 0.22 | 0.8274 |  | exploratory |
| ^GSPC | 1h | category=natural_disaster | L0105 | 2344 | 824 | 0.00010 | 0.71 | 0.000 | 0.71 | 0.4748 |  | exploratory |
| ^GSPC | 1h | category=financial_crisis | L0106 | 2868 | 963 | 0.00010 | 0.64 | 0.000 | 0.64 | 0.5190 |  | exploratory |
| ^GSPC | 1h | category=election_politics | L0107 | 6618 | 1387 | -0.00001 | -0.31 | 0.000 | -0.31 | 0.7584 |  | exploratory |
| ^GSPC | 1h | category=energy_commodities | L0108 | 1645 | 652 | -0.00000 | -0.32 | 0.000 | -0.32 | 0.7463 |  | exploratory |
| ^GSPC | 1h | category=company_results | L0109 | 2330 | 478 | -0.00020 | -1.24 | 0.000 | -1.24 | 0.2149 |  | exploratory |
| ^GSPC | 1h | category=company_corporate_action | L0110 | 2051 | 691 | 0.00003 | -0.24 | 0.000 | -0.24 | 0.8084 |  | exploratory |
| ^GSPC | 1h | category=other | L0111 | 53684 | 3323 | 0.00000 | -0.63 | 0.000 | -0.63 | 0.5287 |  | exploratory |
| ^GSPC | 1h | tone=positive | L0112 | 36140 | 3004 | 0.00002 | -0.31 | 0.000 | -0.31 | 0.7584 |  | exploratory |
| ^GSPC | 1h | tone=negative | L0113 | 60457 | 3368 | 0.00000 | -0.60 | 0.000 | -0.60 | 0.5454 |  | exploratory |
| ^GSPC | 1h | sources=1 | L0114 | 87033 | 3394 | 0.00001 | -0.52 | 0.000 | -0.52 | 0.6034 |  | exploratory |
| ^GSPC | 1h | sources=2-4 | L0115 | 8448 | 1925 | 0.00005 | 0.35 | 0.000 | 0.35 | 0.7240 |  | exploratory |
| ^GSPC | 1h | sources=5+ | L0116 | 1116 | 83 | -0.00014 | -0.43 | 0.000 | -0.43 | 0.6665 |  | exploratory |
| ^GSPC | 1d | category=trade_tariffs | L0117 | 18487 | 5662 | -0.00000 | -0.68 | 0.000 | -0.68 | 0.4947 |  | failed |
| ^GSPC | 1d | category=monetary_policy | L0118 | 21695 | 5854 | -0.00004 | -1.26 | 0.000 | -1.26 | 0.2093 |  | failed |
| ^GSPC | 1d | category=fiscal_regulation | L0119 | 41362 | 6334 | -0.00001 | -1.02 | 0.000 | -1.02 | 0.3082 |  | failed |
| ^GSPC | 1d | category=war_conflict | L0120 | 71243 | 6444 | -0.00001 | -1.06 | 0.000 | -1.06 | 0.2900 |  | failed |
| ^GSPC | 1d | category=geopolitical_tension | L0121 | 37832 | 6389 | -0.00001 | -1.10 | 0.000 | -1.10 | 0.2725 |  | failed |
| ^GSPC | 1d | category=terrorism | L0122 | 89448 | 6452 | -0.00002 | -1.09 | 0.000 | -1.09 | 0.2758 |  | failed |
| ^GSPC | 1d | category=pandemic_health | L0123 | 33116 | 5354 | 0.00000 | -1.04 | 0.000 | -1.04 | 0.2978 |  | failed |
| ^GSPC | 1d | category=cyber_security | L0124 | 15886 | 5557 | -0.00011 | -1.46 | 0.000 | -1.46 | 0.1445 |  | failed |
| ^GSPC | 1d | category=natural_disaster | L0125 | 22411 | 5582 | -0.00001 | -0.90 | 0.000 | -0.90 | 0.3695 |  | failed |
| ^GSPC | 1d | category=financial_crisis | L0126 | 57150 | 6398 | -0.00003 | -1.18 | 0.000 | -1.18 | 0.2375 |  | failed |
| ^GSPC | 1d | category=election_politics | L0127 | 84022 | 6451 | -0.00001 | -1.08 | 0.000 | -1.08 | 0.2792 |  | failed |
| ^GSPC | 1d | category=energy_commodities | L0128 | 17255 | 5375 | 0.00000 | -0.86 | 0.000 | -0.86 | 0.3886 |  | failed |
| ^GSPC | 1d | category=company_results | L0129 | 33066 | 5931 | 0.00000 | -0.93 | 0.000 | -0.93 | 0.3532 |  | failed |
| ^GSPC | 1d | category=company_corporate_action | L0130 | 44697 | 6160 | -0.00000 | -0.93 | 0.000 | -0.93 | 0.3509 |  | failed |
| ^GSPC | 1d | category=other | L0131 | 882062 | 6459 | -0.00001 | -1.07 | 0.000 | -1.07 | 0.2846 |  | failed |
| ^GSPC | 1d | tone=positive | L0132 | 609504 | 6459 | -0.00001 | -1.07 | 0.000 | -1.07 | 0.2846 |  | failed |
| ^GSPC | 1d | tone=negative | L0133 | 860228 | 6459 | -0.00001 | -1.07 | 0.000 | -1.07 | 0.2846 |  | failed |
| ^GSPC | 1d | sources=1 | L0134 | 1402804 | 6459 | -0.00001 | -1.07 | 0.000 | -1.07 | 0.2846 |  | failed |
| ^GSPC | 1d | sources=2-4 | L0135 | 63823 | 6430 | -0.00002 | -1.11 | 0.000 | -1.11 | 0.2683 |  | failed |
| ^GSPC | 1d | sources=5+ | L0136 | 3105 | 52 | 0.00034 | 0.84 | 0.000 | 0.84 | 0.4020 |  | failed |
| ^GSPC | 5d | category=trade_tariffs | L0137 | 18487 | 5658 | 0.00021 | -1.56 | 0.001 | -0.73 | 0.4630 |  | failed |
| ^GSPC | 5d | category=monetary_policy | L0138 | 21695 | 5851 | -0.00003 | -2.23 | 0.001 | -1.03 | 0.3027 |  | failed |
| ^GSPC | 5d | category=fiscal_regulation | L0139 | 41362 | 6330 | -0.00003 | -2.50 | 0.001 | -1.13 | 0.2599 |  | failed |
| ^GSPC | 5d | category=war_conflict | L0140 | 71243 | 6440 | -0.00001 | -2.38 | 0.001 | -1.06 | 0.2878 |  | failed |
| ^GSPC | 5d | category=geopolitical_tension | L0141 | 37832 | 6385 | 0.00002 | -2.31 | 0.001 | -1.04 | 0.2999 |  | failed |
| ^GSPC | 5d | category=terrorism | L0142 | 89448 | 6448 | -0.00003 | -2.45 | 0.001 | -1.10 | 0.2732 |  | failed |
| ^GSPC | 5d | category=pandemic_health | L0143 | 33116 | 5350 | 0.00011 | -2.12 | 0.001 | -1.01 | 0.3116 |  | failed |
| ^GSPC | 5d | category=cyber_security | L0144 | 15886 | 5553 | -0.00028 | -2.98 | 0.001 | -1.41 | 0.1586 |  | failed |
| ^GSPC | 5d | category=natural_disaster | L0145 | 22411 | 5578 | 0.00003 | -1.98 | 0.001 | -0.93 | 0.3530 |  | failed |
| ^GSPC | 5d | category=financial_crisis | L0146 | 57150 | 6394 | 0.00001 | -2.32 | 0.001 | -1.04 | 0.2981 |  | failed |
| ^GSPC | 5d | category=election_politics | L0147 | 84022 | 6447 | -0.00001 | -2.40 | 0.001 | -1.07 | 0.2838 |  | failed |
| ^GSPC | 5d | category=energy_commodities | L0148 | 17255 | 5371 | 0.00015 | -1.45 | 0.001 | -0.69 | 0.4915 |  | failed |
| ^GSPC | 5d | category=company_results | L0149 | 33066 | 5928 | 0.00003 | -2.06 | 0.001 | -0.95 | 0.3438 |  | failed |
| ^GSPC | 5d | category=company_corporate_action | L0150 | 44697 | 6156 | -0.00002 | -2.19 | 0.001 | -1.00 | 0.3189 |  | failed |
| ^GSPC | 5d | category=other | L0151 | 882062 | 6455 | -0.00001 | -2.38 | 0.001 | -1.07 | 0.2867 |  | failed |
| ^GSPC | 5d | tone=positive | L0152 | 609504 | 6455 | -0.00001 | -2.38 | 0.001 | -1.07 | 0.2867 |  | failed |
| ^GSPC | 5d | tone=negative | L0153 | 860228 | 6455 | -0.00001 | -2.38 | 0.001 | -1.07 | 0.2867 |  | failed |
| ^GSPC | 5d | sources=1 | L0154 | 1402804 | 6455 | -0.00001 | -2.38 | 0.001 | -1.07 | 0.2867 |  | failed |
| ^GSPC | 5d | sources=2-4 | L0155 | 63823 | 6426 | -0.00003 | -2.46 | 0.001 | -1.10 | 0.2713 |  | failed |
| ^GSPC | 5d | sources=5+ | L0156 | 3105 | 52 | 0.00026 | 0.14 | 0.075 | 0.06 | 0.9520 |  | failed |
