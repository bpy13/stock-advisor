# Round-trip cost by trade size (2026-12-07)

Round 3, Task 1.3. Facts only: no pass mark, no ledger row, no gate change. The bench's cost stays at the HK$10,000 trade. Script: `scripts/study_cost_by_size.py`.

## Table 1: round-trip cost by trade size

| Trade size (HK$, US$ equivalent) | Market | hang_seng_bank | futu | Dearer (bench rule) |
|---|---|---|---|---|
| 10,000 (US$1,300) | HK | 2.22% | 0.52% | 2.22% |
|  | US | 2.31% | 0.31% | 2.31% |
| 20,000 (US$2,600) | HK | 1.22% | 0.37% | 1.22% |
|  | US | 1.16% | 0.16% | 1.16% |
| 50,000 (US$6,500) | HK | 0.72% | 0.28% | 0.72% |
|  | US | 0.46% | 0.06% | 0.46% |
| 100,000 (US$13,000) | HK | 0.72% | 0.25% | 0.72% |
|  | US | 0.23% | 0.03% | 0.23% |
| 200,000 (US$26,000) | HK | 0.72% | 0.23% | 0.72% |
|  | US | 0.12% | 0.02% | 0.12% |

Each cell is buy plus sell as a percent of the trade; the bench charges the dearer broker. US trades are the US$ equivalent at HK$1 = US$0.13, as in the bench. A small trade pays a flat minimum fee, so the percent falls as the size grows.

## Table 2: round 1 rows that reached gate 3, against that cost

| Signal / variant / horizon | Top group | Periods | Mean return over the universe, before costs | Turnover per period | Break-even trade size |
|---|---|---|---|---|---|
| filing_8k / results_202_weighted / 1d | top 10% | 2241 | 0.036% | 1% | HK$10,000 |
| ma200_rule / above / 1d | top 10% | 6022 | -0.018% | 9% | none up to HK$200,000 |
| past_year_winners / 12_1 / 1d | top 10% | 5967 | 0.030% | 10% | none up to HK$200,000 |
| past_year_winners / 12_1 / 5d | top 20% | 1198 | 0.121% | 14% | HK$50,000 |
| past_year_winners / 6_1 / 1d | top 20% | 6098 | 0.032% | 10% | none up to HK$200,000 |
| reversal / 1w / 1d | top 10% | 6227 | 0.138% | 45% | none up to HK$200,000 |
| reversal / 1w / 5d | top 10% | 1242 | 0.498% | 88% | none up to HK$200,000 |
| sfc_short_position / change_4w / 1d | top 10% | 2984 | 0.030% | 12% | none up to HK$200,000 |

Mean return and turnover come from `gates.period_returns` on the in-sample table (rows before `HOLDOUT_START`), as the reports do not hold them; the top fraction is the one gate 3 reported. Break-even is the smallest listed size where the return after the dearer broker's cost reaches zero. The table is today's `table_1d.parquet`, rebuilt since round 1, so periods may differ slightly from the reports.

2026-12-07: the `filing_8k` gate 3 numbers here used a basket that held stocks with no filing (fixed in round 4; see `docs/study-results/2026-12-07-round-4-filing-rerun.md`).
