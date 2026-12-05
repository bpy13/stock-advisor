# Queue job: round 1 market-level news event study (Task 4.3a of the signals-bench plan).
# Queue it with `jobq.ps1 add -Snapshot`: the code runs from the snapshot of the pushed commit
# (this script's repo); the data is the main checkout's (news.db read-only, the price store).
# Writes result.md and results.csv to the run folder. Task 4.3b copies them into
# docs/study-results/ and fills the ledger. Rerun from the start if stopped: nothing is saved
# midway (estimated 30 to 60 minutes; job 915 took 5).
# -Rerun (jobq -ScriptArgs "-Rerun") re-tests ledger rows that already hold a result: a bug-fix
# rerun (Task 5.2), which counts no new try.
param([switch]$Rerun)
.'C:\Users\brian\OneDrive\Documents\workspace\repo\.claude\job-queue\job-prelude.ps1'
foreach ($v in 'OMP_NUM_THREADS', 'MKL_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'NUMEXPR_NUM_THREADS') {
    Set-Item "env:$v" "$HkqThreads"
}
$env:STOCK_DATA_ROOT = 'C:\Users\brian\OneDrive\Documents\workspace\repo\stock_advisor\data'
$py = Resolve-HkqPython 'stock_advisor'
Set-Location (Split-Path $PSScriptRoot -Parent)
$extra = @(if ($Rerun) { '--rerun' })
Invoke-Native $py -m stock_advisor.bench.news_events run --out $HkqRunDir @extra
