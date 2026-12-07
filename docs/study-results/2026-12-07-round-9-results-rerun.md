# Round 9 rerun of the results-surprise rows (queue job 1120, 2026-12-07)

Source: `C:\Users\brian\AppData\Local\hkq\runs\1120\result.md`; per-signal report copied beside this file as `2026-12-07-round-9-results_surprise.md`. The job ended with exit 0 (11 s, 1 thread, commit a68d012). Hold-out from 2024-12-01 stays closed.

**Why.** Round 7's review found that the score read numbers filed after the scoring date (look-ahead). Round 7's review fixed it (commit e97f74f); round 9 Task 1.1 added the 120-day rule for late filings (it changed no score), and Task 2.1a rebuilt the table. This is a bug-fix rerun: the rows keep their ids, no try is counted. The false-find cap is judged across the first job's four rows (`--cap-from` job 1109).

**Survivorship caveat.** The universe holds today's watchlist members only, which flatters the past (survivors only).

| Ledger | Variant | Horizon | Periods (first run / rerun) | Gate 2 t, first run | Gate 2 t, rerun | Gate reached (first / rerun) |
|---|---|---|---|---|---|---|
| L0240 | eps_sue | 20d | 112 / 112 | 1.02 | 1.07 | 2 (failed) / 2 (failed) |
| L0241 | eps_sue | 60d | 37 / 37 | 0.04 | 0.12 | 2 (failed) / 2 (failed) |
| L0242 | revenue_sue | 20d | 112 / 112 | 1.36 | 1.32 | 2 (failed) / 2 (failed) |
| L0243 | revenue_sue | 60d | 37 / 37 | 1.11 | 1.09 | 2 (failed) / 2 (failed) |

- The fix moved t by at most 0.08. All four rows still fail gate 2 (mark 3.0); none is a find under the cap. Gates 3 to 5 did not run; the hold-out stays closed. The conclusion of round 7 stands.
- The table now holds 698,675 stock rows, 204 symbols (same as round 7).

Cost: US$0.
