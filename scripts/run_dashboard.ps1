# Runs the dashboard (streamlit run app.py) on a fixed port and starts it again whenever it stops.
# The scheduled task stock_advisor_dashboard (service.json, via svc.ps1) calls this at logon.
# The port is fixed (default 8502) so bookmarks keep working: hk-estate's dashboard holds 8501,
# and without a fixed port Streamlit silently moves to the next free one.
# Starts and stops go to data\cache\dashboard_log.txt, Streamlit's own output to
# data\cache\dashboard_server_log.txt (both gitignored).
param(
    # The env's python; found under the user folder when not given.
    [string]$Python,
    [int]$Port = 8502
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

$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$logDir = Join-Path $repoRoot 'data\cache'
New-Item -ItemType Directory -Force $logDir | Out-Null
$log = Join-Path $logDir 'dashboard_log.txt'
$serverLog = Join-Path $logDir 'dashboard_server_log.txt'
$env:PYTHONIOENCODING = 'utf-8'

Set-Location $repoRoot
while ($true) {
    Add-Content -Path $log -Value "$(Get-Date -Format s) starting on port $Port"
    # --server.headless: no browser tab and no first-run e-mail prompt (nobody is there to answer).
    # cmd does the redirect so the python stderr lines land in the log without PowerShell wrapping them.
    cmd /c "`"$Python`" -m streamlit run app.py --server.port $Port --server.headless true >> `"$serverLog`" 2>&1"
    Add-Content -Path $log -Value "$(Get-Date -Format s) stopped with code $LASTEXITCODE; restarting in 30 s"
    Start-Sleep -Seconds 30
}
