# Queue job (round 12, Task 1.1): reload the S&P 500 change list and the members on each date
# (renames settled from the members page and the dated member lists), then rebuild the
# universe guard from the stored downloads for the in-sample universe (no bar from 2024-12-01).
# Reads Wikipedia and GitHub only; asks Alpaca nothing and reads no .env. One thread.
# Runs in the main checkout (no snapshot), so the stores land in its data/cache/.
# The guard's previous result is copied to HKQ_RUN_DIR first, to count status changes.
#   jobq.ps1 add -Lane cpu -Threads 1 -Script <this file>
. "$env:USERPROFILE\OneDrive\Documents\workspace\repo\.claude\job-queue\job-prelude.ps1"
$py = Resolve-HkqPython 'stock_advisor'
$main = "$env:USERPROFILE\OneDrive\Documents\workspace\repo\stock_advisor"
$store = "$main\data\cache\universe"
Copy-Item "$store\symbols.csv" (Join-Path $HkqRunDir 'symbols_before.csv')
Copy-Item "$main\data\cache\index_changes\members.parquet" (Join-Path $HkqRunDir 'members_before.parquet')
# Invoke-Native splats a lone argument string by character (python got "C"): pass two.
$members = Invoke-Native $py '-u' "$main\scripts\load_index_changes.py"
$members
$members | Set-Content -Encoding utf8 (Join-Path $HkqRunDir 'members_report.json')
$guard = Invoke-Native $py '-u' "$main\scripts\load_universe.py" '--root' $main '--no-download' '--until' '2024-12-01'
$guard
$guard | Set-Content -Encoding utf8 (Join-Path $HkqRunDir 'universe_report.txt')
