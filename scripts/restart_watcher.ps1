# Restarts the news watcher (the Telegram alert service) and checks its log.
#   powershell -File scripts\restart_watcher.ps1
# Stops the scheduled task and the wrapper tree under it (Stop-ScheduledTask alone leaves the
# wrapper and python running), starts the task again, then waits up to 6 minutes for a new
# "starting the watcher" line and a "cycle:" line in data\cache\news\watcher_log.txt.
# Exit code 0 when both lines appear, 1 when not.
$ErrorActionPreference = 'Stop'
$taskName = 'stock_advisor_news_watcher'
$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$log = Join-Path $repoRoot 'data\cache\news\watcher_log.txt'

Stop-ScheduledTask -TaskName $taskName -ErrorAction SilentlyContinue
Get-CimInstance Win32_Process |
    Where-Object { $_.CommandLine -match 'run_watcher\.ps1' -or $_.CommandLine -match 'news_cli --watch' } |
    ForEach-Object { & taskkill.exe /T /F /PID $_.ProcessId | Out-Null }

$before = if (Test-Path $log) { (Get-Item $log).Length } else { 0 }
Start-ScheduledTask -TaskName $taskName
Write-Host "Started $taskName; watching $log for new lines..."

$deadline = (Get-Date).AddMinutes(6)
$started = $false
$cycled = $false
while ((Get-Date) -lt $deadline -and -not ($started -and $cycled)) {
    Start-Sleep -Seconds 10
    if (-not (Test-Path $log)) { continue }
    $stream = [System.IO.File]::Open($log, 'Open', 'Read', 'ReadWrite')
    try {
        if ($stream.Length -le $before) { continue }
        $null = $stream.Seek($before, 'Begin')
        $text = (New-Object System.IO.StreamReader($stream)).ReadToEnd()
    } finally { $stream.Dispose() }
    $started = $text -match 'starting the watcher'
    $cycled = $text -match 'cycle:'
}
if ($started -and $cycled) {
    Write-Host 'OK: the watcher started and logged a cycle.'
    exit 0
}
Write-Host "NOT CONFIRMED: started=$started cycle=$cycled. Last log lines:"
Get-Content $log -Tail 10
exit 1
