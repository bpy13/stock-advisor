# Queue job: round 22 analyst rating event study (Task 2.1a of the 2026-12-08 round 22 plan): the
# four analyst_rating_change rows (upgrade and downgrade, 5d and 20d), one false-find cap.
# Queue it with `jobq.ps1 add -Lane cpu -Threads 1 -Snapshot`: the code runs from the snapshot of
# the pushed commit (this script's repo); the data is the main checkout's (data/bench/table_1d.parquet,
# data/cache/analyst_ratings; bars and stamps before 2024-12-01 only). Writes result.md and
# results.csv to the run folder; Task 2.1b copies them into docs/study-results/ and fills the
# ledger. Rerun from the start if stopped: nothing is saved midway.
# -End <date> (jobq -ScriptArgs "-End 2019-12-31") tests stamp dates up to that date only: a
# dry run on a cut. -Rerun re-tests rows that already hold a result (a bug-fix rerun, no new try).
param([string]$End, [switch]$Rerun)
.'C:\Users\brian\OneDrive\Documents\workspace\repo\.claude\job-queue\job-prelude.ps1'
foreach ($v in 'OMP_NUM_THREADS', 'MKL_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'NUMEXPR_NUM_THREADS') {
    Set-Item "env:$v" "$HkqThreads"
}
$env:STOCK_DATA_ROOT = 'C:\Users\brian\OneDrive\Documents\workspace\repo\stock_advisor\data'
$py = Resolve-HkqPython 'stock_advisor'
Set-Location (Split-Path $PSScriptRoot -Parent)
$extra = @(if ($End) { '--end', $End }) + @(if ($Rerun) { '--rerun' })
Invoke-Native $py -m stock_advisor.bench.rating_events run --out $HkqRunDir @extra
