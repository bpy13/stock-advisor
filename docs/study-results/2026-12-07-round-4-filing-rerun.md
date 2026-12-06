# Round 4: `filing_8k` gate 3 rerun (2026-12-07)

Row L0035 (`filing_8k` / `results_202_weighted` / 1 day, US watchlist). Round 4 Task 1.1 fixed gate 3: the top group had held stocks with no filing, filled up to 10% of the list from scores of 0. It now holds only stocks the signal scored above 0. Gate 2 is unchanged. The rerun is job 1069 (commit fea10ce, gate 2 cap from job 895's `gate2.json`, hold-out dropped). It is a bug-fix rerun, so no try is counted.

| Run | Periods with a holding | Mean names held | Sharpe after costs (a period, a year) | Deflated Sharpe | Gate reached |
|---|---|---|---|---|---|
| First run (job 895 table, 2026-12-06) | 2,241 of 2,241 | 11.1 (top 10% of the stocks with both values; most had no filing) | 0.018, 0.29 | 0.304 (7 tries) | 3, failed |
| Rerun (job 1069, 2026-12-07) | 130 of 2,241 | 1.2 on those 130 periods (0.07 over all periods) | -0.124, -1.96 | 0.000 (12 tries) | 3, failed |

Gate 2 on the rerun: t = 3.71 (first run 3.72), still a find. Gate 3 needs a deflated Sharpe of 0.95.

What it means (inference): the first run's small positive Sharpe came from the dense basket of stocks without a filing, not from the filings. With only stocks that filed, the signal holds a stock in 6% of the periods, about one name at a time, and loses money after costs. The two tries counts differ because other rows entered the ledger between the runs. The first run's names-held figure and both period counts come from a recount on the in-sample table (`table_1d.parquet`, US rows, top 10% as gate 3 chose); Sharpe and deflated Sharpe come from the two reports.

No other event-signal row reached gate 3 (board file for Task 1.2a), so none else was rerun.
