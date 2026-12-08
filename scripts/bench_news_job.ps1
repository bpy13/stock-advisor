# Queue job: round 2 news event study (Task 3.2a of the 2026-12-07 round 2 plan): the 16
# market_news_rare rows on ^GSPC and ^HSI and the 18 per-stock news_* rows, one false-find cap.
# Round 1's market study (Task 4.3a of the signals-bench plan) is `news_events run`.
# Queue it with `jobq.ps1 add -Lane cpu -Threads 1 -Snapshot`: the code runs from the snapshot of
# the pushed commit (this script's repo); the data is the main checkout's (news.db read-only, the
# price store, data/bench/table_1d.parquet). Writes result.md and results.csv to the run folder;
# Task 3.2b copies them into docs/study-results/ and fills the ledger. Rerun from the start if
# stopped: nothing is saved midway (a one-year dry run took 2 minutes).
# -Rerun (jobq -ScriptArgs "-Rerun") re-tests rows that already hold a result: a bug-fix rerun,
# which counts no new try.
param([switch]$Rerun)
. "$env:USERPROFILE\OneDrive\Documents\workspace\repo\.claude\job-queue\job-prelude.ps1"
foreach ($v in 'OMP_NUM_THREADS', 'MKL_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'NUMEXPR_NUM_THREADS') {
    Set-Item "env:$v" "$HkqThreads"
}
$env:STOCK_DATA_ROOT = "$env:USERPROFILE\OneDrive\Documents\workspace\repo\stock_advisor\data"
$py = Resolve-HkqPython 'stock_advisor'
Set-Location (Split-Path $PSScriptRoot -Parent)
$extra = @(if ($Rerun) { '--rerun' })
Invoke-Native $py -m stock_advisor.bench.news_events run2 --out $HkqRunDir @extra
