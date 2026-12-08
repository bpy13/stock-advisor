# Queue job: can Alpaca and Yahoo price US stocks that left the S&P 500 (round 10, Task 1.2).
# One thread, one Wikipedia page read, 30 names asked of each adapter. Writes probe.md and
# probe.json to HKQ_RUN_DIR; nothing goes to the price store. The code runs from this file's
# folder (a queue snapshot); the Alpaca adapter reads its settings from the main checkout's
# .env, as the nightly price refresh does. No setting value is printed or written.
#   jobq.ps1 add -Lane cpu -Threads 1 -Snapshot -Script <this file>
. "$env:USERPROFILE\OneDrive\Documents\workspace\repo\.claude\job-queue\job-prelude.ps1"
$py = Resolve-HkqPython 'stock_advisor'
$main = "$env:USERPROFILE\OneDrive\Documents\workspace\repo\stock_advisor"
Invoke-Native $py "$PSScriptRoot\probe_removed_names.py" '--out' $HkqRunDir '--settings-from' $main
