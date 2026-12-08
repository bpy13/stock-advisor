# Starts the news watcher and appends its output to data\cache\news\watcher_log.txt.
# The scheduled task (service.json, via svc.ps1) starts this script.
#
# Two ways the watcher can stop, both seen (Task 5.2b, 2026-11-17):
# - dead: the watcher and this wrapper ended on 2026-11-11 without a line. The scheduled task's
#   health watch (orchestrator health.ps1, service.json) starts the task again.
# - stuck or starved: the watcher logs a "cycle:" line every poll (about once a minute), so a log
#   that has not grown for $QuietMinutes means it is stuck. This wrapper then kills it and starts
#   it again.
param(
    # The env's python; found under the user folder when not given.
    [string]$Python,
    # Start-up (imports, models, opening the 6 GB store) logs little; leave it room.
    [int]$QuietMinutes = 30
)

# No -Python given: the stock_advisor env's python under the user folder (miniconda3 or
# anaconda3), found the same way the job queue's prelude finds it. Tasks registered with the
# old -Python argument keep passing it.
if (-not $Python) {
    $Python = foreach ($condaRoot in 'miniconda3', 'anaconda3') {
        $candidate = Join-Path $env:USERPROFILE "$condaRoot\envs\stock_advisor\python.exe"
        if (Test-Path $candidate) { $candidate; break }
    }
    if (-not $Python) { throw "no stock_advisor env python under $env:USERPROFILE (miniconda3 or anaconda3); pass -Python" }
}
$ErrorActionPreference = 'Stop'

$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$logDir = Join-Path $repoRoot 'data\cache\news'
New-Item -ItemType Directory -Force $logDir | Out-Null
$log = Join-Path $logDir 'watcher_log.txt'

function Write-WatcherLog([string]$text) {
    Add-Content -Path $log -Value "$(Get-Date -Format s) wrapper: $text"
}

# The size read through an open handle: the directory entry's size and time can lag while
# another process holds the file open for appending.
function Get-LogLength {
    $stream = [System.IO.File]::Open($log, 'Open', 'Read', 'ReadWrite')
    try { return $stream.Length } finally { $stream.Dispose() }
}

Set-Location $repoRoot
# OpenBLAS (numpy's, and scipy's own copy) and torch's OpenMP set aside buffers for every logical
# CPU: on this 20-CPU PC that was 1.1 GB of the watcher's memory before any work (Task R29,
# 2026-12-09: 2,285 MB with the defaults, 1,208 MB with 4 threads, scoring models loaded).
$env:OPENBLAS_NUM_THREADS = '4'
$env:OMP_NUM_THREADS = '4'
$env:MKL_NUM_THREADS = '4'
# Task Scheduler's restart-on-failure only covers a failed launch, not a crash mid-run, so this
# loop restarts the watcher itself after a non-zero exit. A clean exit (code 0) ends the loop.
while ($true) {
    # Written before python starts its heavy imports, so even a slow start leaves a line.
    Write-WatcherLog "starting the watcher (pid $PID; restarts it after $QuietMinutes quiet minutes)"
    # cmd does the redirect so the python stderr lines land in the log without PowerShell wrapping them.
    $proc = Start-Process -FilePath 'cmd.exe' -NoNewWindow -PassThru `
        -ArgumentList "/c `"`"$Python`" -m stock_advisor.news_cli --watch >> `"$log`" 2>&1`""
    $null = $proc.Handle  # keep a handle so ExitCode is readable after the exit
    $lastLength = Get-LogLength
    $lastGrowth = Get-Date
    $stuck = $false
    while (-not $proc.WaitForExit(60000)) {
        $length = Get-LogLength
        if ($length -ne $lastLength) {
            $lastLength = $length
            $lastGrowth = Get-Date
        } elseif (((Get-Date) - $lastGrowth).TotalMinutes -ge $QuietMinutes) {
            $stuck = $true
            & taskkill.exe /T /F /PID $proc.Id | Out-Null  # cmd and the python under it
            $proc.WaitForExit()
            break
        }
    }
    if ($stuck) {
        Write-WatcherLog "log quiet for $QuietMinutes minutes; killed the stuck watcher; restarting in 60 s"
    } else {
        $code = $proc.ExitCode
        if ($code -eq 0) { exit 0 }
        Write-WatcherLog "watcher exited with code $code; restarting in 60 s"
    }
    Start-Sleep -Seconds 60
}
