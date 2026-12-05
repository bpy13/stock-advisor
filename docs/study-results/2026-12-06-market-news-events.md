# Market-level news event study, round 1: report (Task 4.3b)

Source: queue job 899 (`stock_advisor.bench.news_events run`), ledger rows L0037 to L0156.

## Result

- **0 news event kinds are proven.** 120 tests: 19 passed the bench's gate 2 rule, 61 failed, 40 are
  exploratory 1-hour rows that cannot pass. No signal went on to gate 3.
- **The 19 passes are not a news effect.** All 19 are ^HSI at 1 day, and nearly every news event kind
  (all 15 categories, both tones, 1 source and 2-4 sources) shows the same mean CAR (about -0.0005)
  and the same t-stat (about -5). Each kind has an event on 5,200 to 6,300 of about 6,500 daily bars,
  so "the day after an event" is almost "any day". The one kind with few event bars (5+ sources,
  53 bars) shows nothing (t -0.27). The cause of the -0.05% per day is inferred, not checked: likely the index's average return against its
  trailing 250-day mean; ^GSPC shows the same at a smaller size
  (-0.0001, t about -2, none pass). Do not promote these rows. The ledger records them as `passed`
  because the bench rule says so, and the result column carries this caveat. Hold-out stays closed.
- **5-day rows all fail** once the correction for events that overlap in time is applied (BMP t of -2 to -3
  falls to a corrected t of -1 to -1.5).
- **1-hour rows** (Yahoo 60m bars, about two years, all after the hold-out start) are exploratory: the best is
  `geopolitical_tension` on ^HSI, corrected t -2.58 (p 0.0098), which does not survive 40 looks.
  They are `skipped` in the ledger with that reason.
- **Next:** a news signal needs to be rarer and sharper than "any event of a kind" (for example the
  top severity bucket, or an event compared with days with no event of that kind) before it can show
  anything. That is a new variant for the ledger, not a rerun.

## How this differs from `results.json` of 2026-10-28 (0 of 271 proven)

| | `results.json` (news model, 2026-10-28) | This study (job 899) |
|---|---|---|
| Question | Does the model's predicted direction for a stock match its move after a news event? | Does a kind of news move the whole index? |
| Targets | 37 stocks and indices, 10 horizons, 271 target-horizon pairs with enough reactions | ^HSI and ^GSPC, 3 horizons (1h, 1d, 5d), 20 event kinds each |
| Signal | A fitted prediction (similar-event mean plus ridge regression) | The event kind itself, no model |
| Statistic | Welch t of actual return after predicted-up against predicted-down events, with hit rate above 0.5 and at least 30 events on enough distinct days | Event study: constant-mean model on a 250-bar window, Boehmer-Musumeci-Poulsen t, then the Kolari-Pynnonen correction for events on the same day |
| Same-day events | Not corrected (the proven rule asks only for enough distinct days) | All events of a kind on one bar count once |
| Many tests | No correction across the 271 pairs | Benjamini-Yekutieli at 5% across all daily rows, plus |t| >= 3 |
| Hold-out | Not separate | Daily rows use data before 2024-12-01 only |
| Entry price | Reaction start from the reaction table | First bar open after publication |

Both reach "nothing proven". This study's passes come from a baseline drift, not from news (see above),
so the two results agree that news kinds do not predict the index.

The study notes below are the job's own `result.md`, unchanged.

---

# Market-level news event study, round 1

Run 2026-12-05 22:17 UTC; events 1,835,884 (1990-01-01 to 2026-12-05); store C:\Users\brian\OneDrive\Documents\workspace\repo\stock_advisor\data.
Daily bars and events before 2024-12-01 only (hold-out closed). Each event starts at the first bar open after it was published. Index on its own: constant-mean model, 250-bar estimation window; all events of a kind on one bar count once.
Hourly rows: Yahoo 60m bars (about two years, after the hold-out start); events with a time of day only; exploratory, they cannot pass.
The news store holds today's sources only; coverage grows over the years, so early years have fewer events per kind.

Daily rows tested: 80; passed: 19. Pass: |t (Kolari-Pynnönen)| >= 3.0 and Benjamini-Yekutieli at 5% across the daily rows. Hourly rows are exploratory.

| Index | Horizon | Kind | Ledger | Events | Event bars | Mean CAR | t (BMP) | r | t (KP) | p | BY | Status |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| ^HSI | 1h | category=trade_tariffs | L0037 | 2625 | 747 | -0.00028 | -1.95 | 0.000 | -1.95 | 0.0512 |  | exploratory |
| ^HSI | 1h | category=monetary_policy | L0038 | 1534 | 495 | -0.00013 | -0.66 | 0.000 | -0.66 | 0.5085 |  | exploratory |
| ^HSI | 1h | category=fiscal_regulation | L0039 | 2945 | 702 | -0.00019 | -1.28 | 0.000 | -1.28 | 0.2007 |  | exploratory |
| ^HSI | 1h | category=war_conflict | L0040 | 6803 | 1161 | -0.00024 | -2.09 | 0.000 | -2.09 | 0.0365 |  | exploratory |
| ^HSI | 1h | category=geopolitical_tension | L0041 | 3381 | 884 | -0.00038 | -2.58 | 0.000 | -2.58 | 0.0098 |  | exploratory |
| ^HSI | 1h | category=terrorism | L0042 | 5098 | 918 | -0.00013 | -1.21 | 0.000 | -1.21 | 0.2280 |  | exploratory |
| ^HSI | 1h | category=pandemic_health | L0043 | 1360 | 536 | -0.00033 | -1.73 | 0.000 | -1.73 | 0.0835 |  | exploratory |
| ^HSI | 1h | category=cyber_security | L0044 | 1286 | 499 | -0.00026 | -1.30 | 0.000 | -1.30 | 0.1947 |  | exploratory |
| ^HSI | 1h | category=natural_disaster | L0045 | 2341 | 701 | -0.00022 | -1.27 | 0.000 | -1.27 | 0.2038 |  | exploratory |
| ^HSI | 1h | category=financial_crisis | L0046 | 2856 | 690 | -0.00022 | -1.26 | 0.000 | -1.26 | 0.2062 |  | exploratory |
| ^HSI | 1h | category=election_politics | L0047 | 6604 | 915 | -0.00026 | -1.85 | 0.000 | -1.85 | 0.0644 |  | exploratory |
| ^HSI | 1h | category=energy_commodities | L0048 | 1639 | 537 | -0.00019 | -1.23 | 0.000 | -1.23 | 0.2198 |  | exploratory |
| ^HSI | 1h | category=company_results | L0049 | 2323 | 445 | -0.00038 | -1.47 | 0.000 | -1.47 | 0.1421 |  | exploratory |
| ^HSI | 1h | category=company_corporate_action | L0050 | 2046 | 543 | -0.00031 | -1.43 | 0.000 | -1.43 | 0.1536 |  | exploratory |
| ^HSI | 1h | category=other | L0051 | 53587 | 2428 | -0.00007 | -1.14 | 0.000 | -1.14 | 0.2550 |  | exploratory |
| ^HSI | 1h | tone=positive | L0052 | 36064 | 2029 | -0.00015 | -1.96 | 0.000 | -1.96 | 0.0504 |  | exploratory |
| ^HSI | 1h | tone=negative | L0053 | 60364 | 2649 | -0.00005 | -0.94 | 0.000 | -0.94 | 0.3463 |  | exploratory |
| ^HSI | 1h | sources=1 | L0054 | 86875 | 2881 | -0.00005 | -1.07 | 0.000 | -1.07 | 0.2831 |  | exploratory |
| ^HSI | 1h | sources=2-4 | L0055 | 8442 | 1048 | -0.00017 | -1.62 | 0.000 | -1.62 | 0.1048 |  | exploratory |
| ^HSI | 1h | sources=5+ | L0056 | 1111 | 93 | -0.00003 | -0.01 | 0.000 | -0.01 | 0.9945 |  | exploratory |
| ^HSI | 1d | category=trade_tariffs | L0057 | 18491 | 5468 | -0.00057 | -5.24 | 0.000 | -5.24 | 0.0000 | yes | passed |
| ^HSI | 1d | category=monetary_policy | L0058 | 21700 | 5675 | -0.00053 | -4.96 | 0.000 | -4.96 | 0.0000 | yes | passed |
| ^HSI | 1d | category=fiscal_regulation | L0059 | 41363 | 6182 | -0.00052 | -5.00 | 0.000 | -5.00 | 0.0000 | yes | passed |
| ^HSI | 1d | category=war_conflict | L0060 | 71246 | 6301 | -0.00053 | -5.10 | 0.000 | -5.10 | 0.0000 | yes | passed |
| ^HSI | 1d | category=geopolitical_tension | L0061 | 37830 | 6224 | -0.00055 | -5.28 | 0.000 | -5.28 | 0.0000 | yes | passed |
| ^HSI | 1d | category=terrorism | L0062 | 89452 | 6315 | -0.00054 | -5.12 | 0.000 | -5.12 | 0.0000 | yes | passed |
| ^HSI | 1d | category=pandemic_health | L0063 | 33118 | 5205 | -0.00051 | -4.34 | 0.000 | -4.34 | 0.0000 | yes | passed |
| ^HSI | 1d | category=cyber_security | L0064 | 15889 | 5442 | -0.00049 | -4.70 | 0.000 | -4.70 | 0.0000 | yes | passed |
| ^HSI | 1d | category=natural_disaster | L0065 | 22414 | 5453 | -0.00057 | -4.98 | 0.000 | -4.98 | 0.0000 | yes | passed |
| ^HSI | 1d | category=financial_crisis | L0066 | 57157 | 6252 | -0.00054 | -5.07 | 0.000 | -5.07 | 0.0000 | yes | passed |
| ^HSI | 1d | category=election_politics | L0067 | 84022 | 6319 | -0.00054 | -5.15 | 0.000 | -5.15 | 0.0000 | yes | passed |
| ^HSI | 1d | category=energy_commodities | L0068 | 17258 | 5143 | -0.00061 | -5.16 | 0.000 | -5.16 | 0.0000 | yes | passed |
| ^HSI | 1d | category=company_results | L0069 | 33071 | 5767 | -0.00049 | -4.63 | 0.000 | -4.63 | 0.0000 | yes | passed |
| ^HSI | 1d | category=company_corporate_action | L0070 | 44703 | 6058 | -0.00055 | -5.20 | 0.000 | -5.20 | 0.0000 | yes | passed |
| ^HSI | 1d | category=other | L0071 | 882090 | 6326 | -0.00054 | -5.17 | 0.000 | -5.17 | 0.0000 | yes | passed |
| ^HSI | 1d | tone=positive | L0072 | 609549 | 6326 | -0.00054 | -5.17 | 0.000 | -5.17 | 0.0000 | yes | passed |
| ^HSI | 1d | tone=negative | L0073 | 860255 | 6326 | -0.00054 | -5.17 | 0.000 | -5.17 | 0.0000 | yes | passed |
| ^HSI | 1d | sources=1 | L0074 | 1402879 | 6326 | -0.00054 | -5.17 | 0.000 | -5.17 | 0.0000 | yes | passed |
| ^HSI | 1d | sources=2-4 | L0075 | 63820 | 6271 | -0.00054 | -5.15 | 0.000 | -5.15 | 0.0000 | yes | passed |
| ^HSI | 1d | sources=5+ | L0076 | 3105 | 53 | -0.00015 | -0.27 | 0.000 | -0.27 | 0.7876 |  | failed |
| ^HSI | 5d | category=trade_tariffs | L0077 | 18491 | 5464 | -0.00060 | -2.30 | 0.001 | -1.09 | 0.2775 |  | failed |
| ^HSI | 5d | category=monetary_policy | L0078 | 21700 | 5673 | -0.00094 | -3.13 | 0.001 | -1.45 | 0.1464 |  | failed |
| ^HSI | 5d | category=fiscal_regulation | L0079 | 41363 | 6178 | -0.00075 | -2.81 | 0.001 | -1.27 | 0.2049 |  | failed |
| ^HSI | 5d | category=war_conflict | L0080 | 71246 | 6297 | -0.00071 | -2.74 | 0.001 | -1.23 | 0.2203 |  | failed |
| ^HSI | 5d | category=geopolitical_tension | L0081 | 37830 | 6220 | -0.00081 | -2.99 | 0.001 | -1.35 | 0.1785 |  | failed |
| ^HSI | 5d | category=terrorism | L0082 | 89452 | 6311 | -0.00069 | -2.67 | 0.001 | -1.20 | 0.2320 |  | failed |
| ^HSI | 5d | category=pandemic_health | L0083 | 33118 | 5202 | -0.00042 | -1.96 | 0.001 | -0.94 | 0.3462 |  | failed |
| ^HSI | 5d | category=cyber_security | L0084 | 15889 | 5439 | -0.00086 | -3.04 | 0.001 | -1.44 | 0.1505 |  | failed |
| ^HSI | 5d | category=natural_disaster | L0085 | 22414 | 5449 | -0.00070 | -2.41 | 0.001 | -1.13 | 0.2571 |  | failed |
| ^HSI | 5d | category=financial_crisis | L0086 | 57157 | 6248 | -0.00067 | -2.61 | 0.001 | -1.17 | 0.2408 |  | failed |
| ^HSI | 5d | category=election_politics | L0087 | 84022 | 6315 | -0.00069 | -2.71 | 0.001 | -1.21 | 0.2263 |  | failed |
| ^HSI | 5d | category=energy_commodities | L0088 | 17258 | 5141 | -0.00073 | -2.19 | 0.001 | -1.05 | 0.2930 |  | failed |
| ^HSI | 5d | category=company_results | L0089 | 33071 | 5763 | -0.00062 | -2.30 | 0.001 | -1.06 | 0.2904 |  | failed |
| ^HSI | 5d | category=company_corporate_action | L0090 | 44703 | 6054 | -0.00068 | -2.53 | 0.001 | -1.15 | 0.2508 |  | failed |
| ^HSI | 5d | category=other | L0091 | 882090 | 6322 | -0.00071 | -2.74 | 0.001 | -1.23 | 0.2197 |  | failed |
| ^HSI | 5d | tone=positive | L0092 | 609549 | 6322 | -0.00071 | -2.74 | 0.001 | -1.23 | 0.2197 |  | failed |
| ^HSI | 5d | tone=negative | L0093 | 860255 | 6322 | -0.00071 | -2.74 | 0.001 | -1.23 | 0.2197 |  | failed |
| ^HSI | 5d | sources=1 | L0094 | 1402879 | 6322 | -0.00071 | -2.74 | 0.001 | -1.23 | 0.2197 |  | failed |
| ^HSI | 5d | sources=2-4 | L0095 | 63820 | 6267 | -0.00064 | -2.61 | 0.001 | -1.17 | 0.2422 |  | failed |
| ^HSI | 5d | sources=5+ | L0096 | 3105 | 53 | 0.00395 | 1.91 | 0.074 | 0.83 | 0.4051 |  | failed |
| ^GSPC | 1h | category=trade_tariffs | L0097 | 2624 | 928 | 0.00002 | -0.35 | 0.000 | -0.35 | 0.7297 |  | exploratory |
| ^GSPC | 1h | category=monetary_policy | L0098 | 1540 | 637 | -0.00006 | -0.92 | 0.000 | -0.92 | 0.3576 |  | exploratory |
| ^GSPC | 1h | category=fiscal_regulation | L0099 | 2951 | 1152 | 0.00006 | 0.20 | 0.000 | 0.20 | 0.8451 |  | exploratory |
| ^GSPC | 1h | category=war_conflict | L0100 | 6806 | 1564 | -0.00003 | -0.63 | 0.000 | -0.63 | 0.5256 |  | exploratory |
| ^GSPC | 1h | category=geopolitical_tension | L0101 | 3383 | 1154 | -0.00002 | -0.88 | 0.000 | -0.88 | 0.3790 |  | exploratory |
| ^GSPC | 1h | category=terrorism | L0102 | 5100 | 1513 | -0.00010 | -1.42 | 0.000 | -1.42 | 0.1546 |  | exploratory |
| ^GSPC | 1h | category=pandemic_health | L0103 | 1362 | 635 | -0.00000 | -0.29 | 0.000 | -0.29 | 0.7689 |  | exploratory |
| ^GSPC | 1h | category=cyber_security | L0104 | 1291 | 625 | -0.00002 | -0.31 | 0.000 | -0.31 | 0.7555 |  | exploratory |
| ^GSPC | 1h | category=natural_disaster | L0105 | 2344 | 824 | 0.00004 | 0.05 | 0.000 | 0.05 | 0.9632 |  | exploratory |
| ^GSPC | 1h | category=financial_crisis | L0106 | 2868 | 963 | 0.00005 | -0.03 | 0.000 | -0.03 | 0.9726 |  | exploratory |
| ^GSPC | 1h | category=election_politics | L0107 | 6618 | 1387 | -0.00006 | -1.23 | 0.000 | -1.23 | 0.2181 |  | exploratory |
| ^GSPC | 1h | category=energy_commodities | L0108 | 1645 | 652 | -0.00005 | -0.77 | 0.000 | -0.77 | 0.4395 |  | exploratory |
| ^GSPC | 1h | category=company_results | L0109 | 2330 | 478 | -0.00025 | -1.65 | 0.000 | -1.65 | 0.0985 |  | exploratory |
| ^GSPC | 1h | category=company_corporate_action | L0110 | 2051 | 691 | -0.00002 | -0.80 | 0.000 | -0.80 | 0.4235 |  | exploratory |
| ^GSPC | 1h | category=other | L0111 | 53684 | 3323 | -0.00005 | -2.25 | 0.000 | -2.25 | 0.0245 |  | exploratory |
| ^GSPC | 1h | tone=positive | L0112 | 36140 | 3004 | -0.00003 | -1.81 | 0.000 | -1.81 | 0.0708 |  | exploratory |
| ^GSPC | 1h | tone=negative | L0113 | 60457 | 3368 | -0.00005 | -2.24 | 0.000 | -2.24 | 0.0251 |  | exploratory |
| ^GSPC | 1h | sources=1 | L0114 | 87033 | 3394 | -0.00005 | -2.16 | 0.000 | -2.16 | 0.0306 |  | exploratory |
| ^GSPC | 1h | sources=2-4 | L0115 | 8448 | 1925 | -0.00000 | -0.80 | 0.000 | -0.80 | 0.4223 |  | exploratory |
| ^GSPC | 1h | sources=5+ | L0116 | 1116 | 83 | -0.00019 | -0.51 | 0.000 | -0.51 | 0.6068 |  | exploratory |
| ^GSPC | 1d | category=trade_tariffs | L0117 | 18487 | 5666 | -0.00006 | -1.45 | 0.000 | -1.45 | 0.1467 |  | failed |
| ^GSPC | 1d | category=monetary_policy | L0118 | 21695 | 5852 | -0.00011 | -2.00 | 0.000 | -2.00 | 0.0455 |  | failed |
| ^GSPC | 1d | category=fiscal_regulation | L0119 | 41362 | 6339 | -0.00009 | -1.97 | 0.000 | -1.97 | 0.0487 |  | failed |
| ^GSPC | 1d | category=war_conflict | L0120 | 71245 | 6443 | -0.00010 | -2.04 | 0.000 | -2.04 | 0.0418 |  | failed |
| ^GSPC | 1d | category=geopolitical_tension | L0121 | 37832 | 6384 | -0.00009 | -1.99 | 0.000 | -1.99 | 0.0467 |  | failed |
| ^GSPC | 1d | category=terrorism | L0122 | 89449 | 6450 | -0.00010 | -2.04 | 0.000 | -2.04 | 0.0416 |  | failed |
| ^GSPC | 1d | category=pandemic_health | L0123 | 33116 | 5369 | -0.00008 | -1.85 | 0.000 | -1.85 | 0.0646 |  | failed |
| ^GSPC | 1d | category=cyber_security | L0124 | 15886 | 5566 | -0.00017 | -2.11 | 0.000 | -2.11 | 0.0352 |  | failed |
| ^GSPC | 1d | category=natural_disaster | L0125 | 22412 | 5613 | -0.00011 | -1.74 | 0.000 | -1.74 | 0.0821 |  | failed |
| ^GSPC | 1d | category=financial_crisis | L0126 | 57150 | 6400 | -0.00011 | -2.11 | 0.000 | -2.11 | 0.0352 |  | failed |
| ^GSPC | 1d | category=election_politics | L0127 | 84023 | 6450 | -0.00009 | -2.01 | 0.000 | -2.01 | 0.0440 |  | failed |
| ^GSPC | 1d | category=energy_commodities | L0128 | 17255 | 5370 | -0.00004 | -1.33 | 0.000 | -1.33 | 0.1833 |  | failed |
| ^GSPC | 1d | category=company_results | L0129 | 33066 | 5937 | -0.00006 | -1.64 | 0.000 | -1.64 | 0.1004 |  | failed |
| ^GSPC | 1d | category=company_corporate_action | L0130 | 44697 | 6156 | -0.00007 | -1.73 | 0.000 | -1.73 | 0.0833 |  | failed |
| ^GSPC | 1d | category=other | L0131 | 882063 | 6459 | -0.00010 | -2.01 | 0.000 | -2.01 | 0.0445 |  | failed |
| ^GSPC | 1d | tone=positive | L0132 | 609506 | 6459 | -0.00010 | -2.01 | 0.000 | -2.01 | 0.0445 |  | failed |
| ^GSPC | 1d | tone=negative | L0133 | 860232 | 6459 | -0.00010 | -2.01 | 0.000 | -2.01 | 0.0445 |  | failed |
| ^GSPC | 1d | sources=1 | L0134 | 1402810 | 6459 | -0.00010 | -2.01 | 0.000 | -2.01 | 0.0445 |  | failed |
| ^GSPC | 1d | sources=2-4 | L0135 | 63823 | 6430 | -0.00010 | -2.05 | 0.000 | -2.05 | 0.0403 |  | failed |
| ^GSPC | 1d | sources=5+ | L0136 | 3105 | 52 | 0.00022 | 0.53 | 0.000 | 0.53 | 0.5953 |  | failed |
| ^GSPC | 5d | category=trade_tariffs | L0137 | 18487 | 5662 | 0.00011 | -2.01 | 0.001 | -0.94 | 0.3464 |  | failed |
| ^GSPC | 5d | category=monetary_policy | L0138 | 21695 | 5849 | -0.00009 | -2.54 | 0.001 | -1.17 | 0.2400 |  | failed |
| ^GSPC | 5d | category=fiscal_regulation | L0139 | 41362 | 6335 | -0.00011 | -2.87 | 0.001 | -1.29 | 0.1967 |  | failed |
| ^GSPC | 5d | category=war_conflict | L0140 | 71245 | 6439 | -0.00010 | -2.80 | 0.001 | -1.25 | 0.2100 |  | failed |
| ^GSPC | 5d | category=geopolitical_tension | L0141 | 37832 | 6380 | -0.00007 | -2.77 | 0.001 | -1.25 | 0.2128 |  | failed |
| ^GSPC | 5d | category=terrorism | L0142 | 89449 | 6446 | -0.00010 | -2.83 | 0.001 | -1.27 | 0.2049 |  | failed |
| ^GSPC | 5d | category=pandemic_health | L0143 | 33116 | 5365 | 0.00002 | -2.51 | 0.001 | -1.20 | 0.2313 |  | failed |
| ^GSPC | 5d | category=cyber_security | L0144 | 15886 | 5562 | -0.00034 | -3.24 | 0.001 | -1.53 | 0.1257 |  | failed |
| ^GSPC | 5d | category=natural_disaster | L0145 | 22412 | 5609 | -0.00000 | -2.22 | 0.001 | -1.04 | 0.2980 |  | failed |
| ^GSPC | 5d | category=financial_crisis | L0146 | 57150 | 6396 | -0.00007 | -2.70 | 0.001 | -1.21 | 0.2260 |  | failed |
| ^GSPC | 5d | category=election_politics | L0147 | 84023 | 6446 | -0.00009 | -2.78 | 0.001 | -1.24 | 0.2136 |  | failed |
| ^GSPC | 5d | category=energy_commodities | L0148 | 17255 | 5366 | 0.00008 | -1.65 | 0.001 | -0.79 | 0.4320 |  | failed |
| ^GSPC | 5d | category=company_results | L0149 | 33066 | 5934 | -0.00003 | -2.38 | 0.001 | -1.09 | 0.2751 |  | failed |
| ^GSPC | 5d | category=company_corporate_action | L0150 | 44697 | 6152 | -0.00007 | -2.47 | 0.001 | -1.13 | 0.2606 |  | failed |
| ^GSPC | 5d | category=other | L0151 | 882063 | 6455 | -0.00009 | -2.79 | 0.001 | -1.25 | 0.2126 |  | failed |
| ^GSPC | 5d | tone=positive | L0152 | 609506 | 6455 | -0.00009 | -2.79 | 0.001 | -1.25 | 0.2126 |  | failed |
| ^GSPC | 5d | tone=negative | L0153 | 860232 | 6455 | -0.00009 | -2.79 | 0.001 | -1.25 | 0.2126 |  | failed |
| ^GSPC | 5d | sources=1 | L0154 | 1402810 | 6455 | -0.00009 | -2.79 | 0.001 | -1.25 | 0.2126 |  | failed |
| ^GSPC | 5d | sources=2-4 | L0155 | 63823 | 6426 | -0.00012 | -2.86 | 0.001 | -1.28 | 0.1998 |  | failed |
| ^GSPC | 5d | sources=5+ | L0156 | 3105 | 52 | 0.00014 | 0.04 | 0.075 | 0.02 | 0.9872 |  | failed |
