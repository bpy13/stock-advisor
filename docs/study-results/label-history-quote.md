# Label history quote, 2026-12-05 (Task 7.2)

Model claude-haiku-5-5, prompt v1. Nothing paid ran. Tokens per story are measured on the 200-story sample (200 labels; mean 821 in, 31.5 out). Prices: US$0.1 in and US$0.5 out per million tokens; the batch API charges half.

## Cost
| Cut | Stories | Plain | Batch (half price) |
|---|---|---|---|
| All linked stories | 137582 | US$13.43 | US$6.72 |
| Last 8 years only (2019 to 2026) | 22783 | US$2.23 | US$1.11 |
| One story per event group | 122153 | US$11.93 | US$5.97 |
| One story per event group, last 8 years | 18484 | US$1.81 | US$0.90 |

The one-story-per-group cut labels one story per event and copies its label to the other stories of the group (inferred: a group's stories share a type and severity; not tested). Only recent stories sit in event groups; older ones count as their own group, so this cut saves little on the full history.

## Run time (inferred, not measured)
- Batch: the API returns every result within 24 hours, usually much sooner.
- Plain calls: the sample ran 200 stories one at a time; at that pace the full history is long (see the rate in the sample report), so the batch job is the practical route.

## Linked stories per year and source
| Year | edgar | gdelt | guardian | nyt | research_inbox | rss | wikipedia_events | yahoo | Total |
|---|---|---|---|---|---|---|---|---|---|
| 1990 | 0 | 0 | 0 | 3490 | 0 | 0 | 0 | 0 | 3490 |
| 1991 | 0 | 0 | 0 | 2471 | 0 | 0 | 0 | 0 | 2471 |
| 1992 | 0 | 0 | 0 | 2056 | 0 | 0 | 0 | 0 | 2056 |
| 1993 | 0 | 0 | 0 | 2055 | 0 | 0 | 0 | 0 | 2055 |
| 1994 | 10 | 0 | 0 | 2736 | 0 | 0 | 0 | 0 | 2746 |
| 1995 | 19 | 0 | 0 | 3069 | 0 | 0 | 0 | 0 | 3088 |
| 1996 | 20 | 0 | 1 | 2703 | 0 | 0 | 0 | 0 | 2724 |
| 1997 | 15 | 0 | 0 | 2192 | 0 | 0 | 0 | 0 | 2207 |
| 1998 | 29 | 0 | 4 | 2656 | 0 | 0 | 0 | 0 | 2689 |
| 1999 | 31 | 0 | 456 | 2959 | 0 | 0 | 0 | 0 | 3446 |
| 2000 | 32 | 0 | 577 | 3193 | 0 | 0 | 0 | 0 | 3802 |
| 2001 | 18 | 0 | 580 | 3089 | 0 | 0 | 0 | 0 | 3687 |
| 2002 | 35 | 0 | 758 | 2737 | 0 | 0 | 18 | 0 | 3548 |
| 2003 | 57 | 0 | 747 | 2810 | 0 | 0 | 54 | 0 | 3668 |
| 2004 | 79 | 0 | 1054 | 3082 | 0 | 0 | 69 | 0 | 4284 |
| 2005 | 144 | 0 | 1068 | 3876 | 0 | 0 | 69 | 0 | 5157 |
| 2006 | 219 | 0 | 1205 | 5747 | 0 | 0 | 70 | 0 | 7241 |
| 2007 | 261 | 0 | 1362 | 3520 | 0 | 0 | 126 | 0 | 5269 |
| 2008 | 306 | 0 | 1635 | 3981 | 0 | 0 | 413 | 0 | 6335 |
| 2009 | 82 | 0 | 1458 | 4412 | 0 | 0 | 189 | 0 | 6141 |
| 2010 | 86 | 0 | 1375 | 3848 | 0 | 0 | 337 | 0 | 5646 |
| 2011 | 106 | 0 | 1436 | 2527 | 0 | 0 | 475 | 0 | 4544 |
| 2012 | 100 | 0 | 1469 | 2999 | 0 | 0 | 247 | 0 | 4815 |
| 2013 | 119 | 0 | 1666 | 2592 | 0 | 0 | 164 | 0 | 4541 |
| 2014 | 123 | 0 | 1660 | 2721 | 0 | 0 | 111 | 0 | 4615 |
| 2015 | 129 | 0 | 1586 | 1911 | 0 | 0 | 150 | 0 | 3776 |
| 2016 | 140 | 0 | 1416 | 1543 | 0 | 0 | 148 | 0 | 3247 |
| 2017 | 146 | 2532 | 923 | 1424 | 0 | 0 | 97 | 0 | 5122 |
| 2018 | 114 | 0 | 794 | 1371 | 0 | 0 | 110 | 0 | 2389 |
| 2019 | 136 | 0 | 732 | 1244 | 0 | 0 | 120 | 0 | 2232 |
| 2020 | 153 | 0 | 772 | 1151 | 0 | 0 | 196 | 0 | 2272 |
| 2021 | 141 | 0 | 789 | 1269 | 0 | 0 | 408 | 0 | 2607 |
| 2022 | 128 | 0 | 711 | 1143 | 0 | 0 | 119 | 0 | 2101 |
| 2023 | 124 | 0 | 662 | 962 | 0 | 0 | 54 | 0 | 1802 |
| 2024 | 136 | 0 | 791 | 1030 | 0 | 0 | 78 | 0 | 2035 |
| 2025 | 154 | 0 | 848 | 1034 | 0 | 0 | 74 | 0 | 2110 |
| 2026 | 206 | 1934 | 1008 | 1037 | 2 | 1575 | 162 | 1700 | 7624 |
