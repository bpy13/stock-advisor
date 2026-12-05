# Queue job: round 1 of the signals bench, price and slow signals (Task 4.2a). One thread.
# Writes result.md, signals.csv (the ledger copy) and one <date>-<signal>.md per signal to
# HKQ_RUN_DIR; Task 4.2b copies them into the repo. Resumable: a rerun in the same run folder
# keeps finished rows and runs a row left half done again.
. 'C:\Users\brian\OneDrive\Documents\workspace\repo\.claude\job-queue\job-prelude.ps1'
foreach ($v in 'OMP_NUM_THREADS', 'MKL_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'NUMEXPR_NUM_THREADS') {
    Set-Item "env:$v" "$HkqThreads"
}
$py = Resolve-HkqPython 'stock_advisor'
$proj = 'C:\Users\brian\OneDrive\Documents\workspace\repo\stock_advisor'
Invoke-Native $py "$proj\scripts\bench_round.py" --out $HkqRunDir
