# Queue job: label the linked news history through the batch API (Task 7.3). Resumable: a rerun
# collects the stored batch ids and sends nothing already labelled.
. "$env:USERPROFILE\OneDrive\Documents\workspace\repo\.claude\job-queue\job-prelude.ps1"
$py = Resolve-HkqPython 'stock_advisor'
$proj = "$env:USERPROFILE\OneDrive\Documents\workspace\repo\stock_advisor"
Invoke-Native $py "$proj\scripts\label_history.py" run --project-dir $proj