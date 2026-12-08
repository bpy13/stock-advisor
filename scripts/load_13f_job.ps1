# Queue job: load the SEC's 13F data sets into the main checkout's data/cache/holdings_13f/
# (round 20, Task 1.1). One thread, one zip at a time (36 to 100 MB, deleted once read).
# Resumable: a rerun skips stored data sets (status.json in that folder says where it stopped).
# The code runs from this file's folder (a queue snapshot); data and .env come from the project folder.
#   jobq.ps1 add -Lane cpu -Threads 1 -Snapshot -Script <this file>
. 'C:\Users\brian\OneDrive\Documents\workspace\repo\.claude\job-queue\job-prelude.ps1'
$py = Resolve-HkqPython 'stock_advisor'
$main = 'C:\Users\brian\OneDrive\Documents\workspace\repo\stock_advisor'
$out = "$main\data\cache\holdings_13f"
Invoke-Native $py '-u' "$PSScriptRoot\load_13f.py" '--out' $out '--env-file' "$main\.env"
Copy-Item "$out\status.json" (Join-Path $HkqRunDir 'report.json')
