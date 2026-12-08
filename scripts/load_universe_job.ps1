# Queue job: daily bars of every S&P 500 member since 2016-01-04, guarded (round 11, Task 1.2).
# One thread, about 700 Alpaca requests; sleeps on rate-limit answers and resumes from
# data/cache/universe/status.csv when added again. The code runs from this file's folder (a
# queue snapshot); it reads the member spells from the main checkout and writes the bars to its
# data/cache/universe/. The Alpaca adapter reads its settings from the main checkout's .env, as
# the nightly price refresh does. No setting value is printed or written.
#   jobq.ps1 add -Lane cpu -Threads 1 -Snapshot -Script <this file>
. "$env:USERPROFILE\OneDrive\Documents\workspace\repo\.claude\job-queue\job-prelude.ps1"
$py = Resolve-HkqPython 'stock_advisor'
$main = "$env:USERPROFILE\OneDrive\Documents\workspace\repo\stock_advisor"
$out = Invoke-Native $py '-u' "$PSScriptRoot\load_universe.py" '--root' $main '--settings-from' $main
$out
$out | Set-Content -Encoding utf8 (Join-Path $HkqRunDir 'report.txt')
