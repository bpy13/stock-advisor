# Queue job: round 1 market-level news event study (Task 4.3a of the signals-bench plan).
# Reads news.db read-only and the price store of the main checkout; writes result.md and
# results.csv to the run folder. Task 4.3b copies them into docs/study-results/ and fills the
# ledger. Rerun from the start if stopped: nothing is saved midway (estimated 30 to 60 minutes).
. 'C:\Users\brian\OneDrive\Documents\workspace\repo\.claude\job-queue\job-prelude.ps1'
$py = Resolve-HkqPython 'stock_advisor'
$proj = 'C:\Users\brian\OneDrive\Documents\workspace\repo\stock_advisor'
Set-Location $proj
Invoke-Native $py -m stock_advisor.bench.news_events run --out $HkqRunDir
