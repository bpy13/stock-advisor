# Queue job: one round of the signals bench (scripts\bench_round.py). One thread.
# Writes result.md, signals.csv (the ledger copy) and one <date>-<signal>.md per signal to
# HKQ_RUN_DIR; the round's report task copies them into the repo. Resumable: a rerun in the same
# run folder keeps finished rows and runs a row left half done again.
# Without arguments it runs round 1's rows. Round 2, price and index rows (Task 3.1a):
#   jobq.ps1 add -Lane cpu -Snapshot -Script <this file> -ScriptArgs "-Round 2 -AskedBy 'plan 2026-12-07 round 2, Task 2.1' -Ids 'L0025,L0026,L0027,L0028' -SkipFamily news"
# The code runs from this file's folder (a queue snapshot); data comes from the project folder.
param(
    [int]$Round = 1,
    [string]$AskedBy = '',
    [string]$Ids = '',
    [string]$SkipFamily = ''
)
. 'C:\Users\brian\OneDrive\Documents\workspace\repo\.claude\job-queue\job-prelude.ps1'
foreach ($v in 'OMP_NUM_THREADS', 'MKL_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'NUMEXPR_NUM_THREADS') {
    Set-Item "env:$v" "$HkqThreads"
}
$py = Resolve-HkqPython 'stock_advisor'
$data = 'C:\Users\brian\OneDrive\Documents\workspace\repo\stock_advisor\data'  # untracked: not in a snapshot
$pyArgs = @("$PSScriptRoot\bench_round.py", '--out', $HkqRunDir, '--round', "$Round",
    '--table', "$data\bench\table_1d.parquet", '--news-db', "$data\cache\news\news.db")
if ($AskedBy) { $pyArgs += @('--asked-by', $AskedBy) }
if ($Ids) { $pyArgs += @('--ids', $Ids) }
if ($SkipFamily) { $pyArgs += @('--skip-family', $SkipFamily) }
Invoke-Native $py @pyArgs
