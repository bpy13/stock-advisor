# Queue job: round 6 hourly news event study (Task 1.3 of the 2026-12-07 round 6 plan): the 6
# `tone_hourly` rows of news_severe, news_results and news_deal_rating, horizons 1h and 1d.
# Queue it with `jobq.ps1 add -Lane cpu -Threads 1 -Snapshot`: the code runs from the snapshot of
# the pushed commit (this script's repo); the data is the main checkout's (news.db read-only, the
# price store's Alpaca and Futu hourly bars). Writes result.md and results.csv to the run folder;
# Task 2.1b fills the ledger. Rerun from the start if stopped: nothing is saved midway.
# -Rerun (jobq -ScriptArgs "-Rerun") re-tests rows that already hold a result: a bug-fix rerun.
param([switch]$Rerun)
. "$env:USERPROFILE\OneDrive\Documents\workspace\repo\.claude\job-queue\job-prelude.ps1"
foreach ($v in 'OMP_NUM_THREADS', 'MKL_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'NUMEXPR_NUM_THREADS') {
    Set-Item "env:$v" "$HkqThreads"
}
$env:STOCK_DATA_ROOT = "$env:USERPROFILE\OneDrive\Documents\workspace\repo\stock_advisor\data"
$py = Resolve-HkqPython 'stock_advisor'
Set-Location (Split-Path $PSScriptRoot -Parent)
$extra = @(if ($Rerun) { '--rerun' })
Invoke-Native $py -m stock_advisor.bench.news_hourly run --out $HkqRunDir @extra
