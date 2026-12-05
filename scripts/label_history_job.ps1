# Queue job: label the linked news history through the batch API (Task 7.3). Resumable: a rerun
# collects the stored batch ids and sends nothing already labelled.
. 'C:\Users\brian\OneDrive\Documents\workspace\repo\.claude\job-queue\job-prelude.ps1'
$py = Resolve-HkqPython 'stock_advisor'
$work = 'C:\Users\brian\OneDrive\Documents\workspace\repo\.worktrees\stock-2'
$proj = 'C:\Users\brian\OneDrive\Documents\workspace\repo\stock_advisor'
Invoke-Native $py "$work\scripts\label_history.py" run --project-dir $proj