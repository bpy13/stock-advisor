# Queue job: read the S&P 500 change list and today's members, store the change list and the
# members on each date from 2016-01-04 (round 11, Task 1.1). One thread, four web requests.
# Runs in the main checkout (no snapshot), so the stores land in its data/cache/index_changes/.
# The printed counts are copied to report.json in HKQ_RUN_DIR.
#   jobq.ps1 add -Lane cpu -Threads 1 -Script <this file>
. "$env:USERPROFILE\OneDrive\Documents\workspace\repo\.claude\job-queue\job-prelude.ps1"
$py = Resolve-HkqPython 'stock_advisor'
$main = "$env:USERPROFILE\OneDrive\Documents\workspace\repo\stock_advisor"
# Invoke-Native splats a lone argument string by character (python got "C"): pass two.
$out = Invoke-Native $py '-u' "$main\scripts\load_index_changes.py"
$out
$out | Set-Content -Encoding utf8 (Join-Path $HkqRunDir 'report.json')
