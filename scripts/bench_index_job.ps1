# Queue job: round 12 index-change event study (Task 2.1a of the 2026-12-07 round 12 plan): the
# four index_change rows (add_post and del_post, 5d and 20d), one false-find cap.
# Queue it with `jobq.ps1 add -Lane cpu -Threads 1 -Snapshot`: the code runs from the snapshot of
# the pushed commit (this script's repo); the data is the main checkout's (data/cache/universe,
# data/cache/index_changes; bars before 2024-12-01 only). Writes result.md and results.csv to the
# run folder; Task 2.1b copies them into docs/study-results/ and fills the ledger. Rerun from the
# start if stopped: nothing is saved midway.
# -End <date> (jobq -ScriptArgs "-End 2019-12-31") tests effective dates up to that date only: a
# dry run on a cut. -Rerun re-tests rows that already hold a result (a bug-fix rerun, no new try).
param([string]$End, [switch]$Rerun)
. "$env:USERPROFILE\OneDrive\Documents\workspace\repo\.claude\job-queue\job-prelude.ps1"
foreach ($v in 'OMP_NUM_THREADS', 'MKL_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'NUMEXPR_NUM_THREADS') {
    Set-Item "env:$v" "$HkqThreads"
}
$env:STOCK_DATA_ROOT = "$env:USERPROFILE\OneDrive\Documents\workspace\repo\stock_advisor\data"
$py = Resolve-HkqPython 'stock_advisor'
Set-Location (Split-Path $PSScriptRoot -Parent)
$extra = @(if ($End) { '--end', $End }) + @(if ($Rerun) { '--rerun' })
Invoke-Native $py -m stock_advisor.bench.index_events run --out $HkqRunDir @extra
