# Interim waiter for the stock lead (docs/fable-session.md, section 8). Blocks until something
# needs the session, prints one line per reason and exits. No timer wakes it on its own except
# the weekly report. It is replaced by the framework's wait-event.ps1 once events are routed to
# the lead (charter section 9, item 2).
# Exits when:
#   - origin/main of this repo has a new commit (a worker ended, a board file or inbox answer landed);
#   - a queue job whose folder is this repo reached a final status since the last run;
#   - the weekly report is due (Sunday 20:00 Hong Kong time, not yet written for that Sunday).
# State (last seen commit, handled job ids) lives in %USERPROFILE%\.stock-lead\waiter-state.json,
# so a job that ends while no waiter runs is still reported by the next one.
# Usage: powershell -NoProfile -File scripts\lead_wait.ps1 [-PollSeconds 120] [-Once]
param(
    [string]$Repo = (Join-Path $env:USERPROFILE 'OneDrive\Documents\workspace\repo\stock_advisor'),
    [string]$QueueDir = (Join-Path ([Environment]::GetFolderPath('LocalApplicationData')) 'hkq\jobs'),
    [string]$StateDir = (Join-Path $env:USERPROFILE '.stock-lead'),
    [int]$PollSeconds = 120,
    [switch]$Once   # one check, then exit (for tests)
)
$ErrorActionPreference = 'Stop'
New-Item -ItemType Directory -Force $StateDir | Out-Null
$utf8 = New-Object System.Text.UTF8Encoding($false)
$stateFile = Join-Path $StateDir 'waiter-state.json'
$final = 'done', 'failed', 'cancelled', 'skipped'

$state = @{ lastCommit = ''; jobs = @() }
if (Test-Path -LiteralPath $stateFile) {
    try {
        $s = [IO.File]::ReadAllText($stateFile, $utf8) | ConvertFrom-Json
        $state.lastCommit = [string]$s.lastCommit
        $state.jobs = @($s.jobs | ForEach-Object { [int]$_ })
    } catch { }
}
function Save-State { [IO.File]::WriteAllText($stateFile, ($state | ConvertTo-Json -Compress), $utf8) }

function Get-RemoteHead {
    $out = & git -C $Repo ls-remote origin refs/heads/main 2>$null
    if ($LASTEXITCODE -ne 0 -or -not $out) { return $null }
    return ($out -split '\s+')[0]
}

function Get-EndedJobs {
    $ended = @()
    foreach ($f in Get-ChildItem -LiteralPath $QueueDir -Filter '*.json' -ErrorAction SilentlyContinue) {
        $j = try { [IO.File]::ReadAllText($f.FullName, $utf8) | ConvertFrom-Json } catch { $null }
        if (-not $j -or -not $j.dir) { continue }
        if ($j.dir.TrimEnd('\') -ne $Repo.TrimEnd('\')) { continue }
        if ($final -notcontains $j.status) { continue }
        if ($state.jobs -contains [int]$j.id) { continue }
        $ended += $j
    }
    return $ended
}

function Report-Due {
    # Sunday 20:00 Hong Kong time (UTC+8, no summer time), until docs/reports/<that Sunday>.md exists.
    $hk = [DateTime]::UtcNow.AddHours(8)
    $daysBack = ([int]$hk.DayOfWeek + 7 - [int][DayOfWeek]::Sunday) % 7
    $sunday = $hk.Date.AddDays(-$daysBack)
    if ($hk -lt $sunday.AddHours(20)) { return $null }
    $file = Join-Path $Repo ("docs\reports\" + $sunday.ToString('yyyy-MM-dd') + '.md')
    if (Test-Path -LiteralPath $file) { return $null }
    return $sunday.ToString('yyyy-MM-dd')
}

if (-not $state.lastCommit) {
    # First run: start from now. Past commits and jobs are already known to whoever started the session.
    $state.lastCommit = Get-RemoteHead
    $state.jobs = @(Get-EndedJobs | ForEach-Object { [int]$_.id })
    Save-State
}

while ($true) {
    $reasons = @()
    $head = Get-RemoteHead
    if ($head -and $head -ne $state.lastCommit) {
        $reasons += "origin/main moved: $($state.lastCommit.Substring(0, [Math]::Min(7, $state.lastCommit.Length))) -> $($head.Substring(0, 7)) (read: git log $($state.lastCommit)..$head --oneline)"
        $state.lastCommit = $head
    }
    foreach ($j in Get-EndedJobs) {
        $reasons += "queue job $($j.id) ($($j.label)) ended: $($j.status) (log: jobq.ps1 log $($j.id))"
        $state.jobs += [int]$j.id
    }
    $due = Report-Due
    if ($due) { $reasons += "weekly report due: docs/reports/$due.md" }
    if ($reasons.Count -gt 0) {
        Save-State
        $reasons | ForEach-Object { Write-Output "$(Get-Date -Format s) $_" }
        exit 0
    }
    if ($Once) { Write-Output "$(Get-Date -Format s) nothing new"; exit 0 }
    Start-Sleep -Seconds $PollSeconds
}
