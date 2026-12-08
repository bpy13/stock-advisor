# Restarts the news watcher so it loads the current code and .env (Task 9.3).
# Stops the scheduled task, stops any leftover news_cli --watch / run_watcher.ps1 process
# of this checkout, then starts the task again.
$ErrorActionPreference = 'Stop'
$task = 'stock_advisor_news_watcher'
Stop-ScheduledTask -TaskName $task -ErrorAction SilentlyContinue
Get-CimInstance Win32_Process |
    Where-Object { $_.CommandLine -match 'news_cli --watch|run_watcher.ps1' -and $_.ProcessId -ne $PID } |
    ForEach-Object { Stop-Process -Id $_.ProcessId -Force }
Start-ScheduledTask -TaskName $task
Write-Output "restarted $task"
