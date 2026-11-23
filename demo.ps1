<#
.SYNOPSIS
  One command to run Polymath for a demo: starts the backend and the front end, waits until both
  answer, opens the browser, and stops everything when you press Enter.

.EXAMPLE
  .\demo.ps1                    # all six lenses (full build), data already in the database
  .\demo.ps1 -Refresh           # pull fresh papers first (arXiv, PubMed, bioRxiv), then run
  .\demo.ps1 -Build showcase    # worm lab, fusion, math only (no personal-lens data)
#>
param(
    [ValidateSet('full', 'showcase')][string]$Build = 'full',
    [switch]$Refresh,
    [int]$Days = 14,
    [switch]$SelfTest   # start, check, stop; no browser, no waiting (for testing this script)
)

$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
$backend = Join-Path $root 'backend'
$frontend = Join-Path $root 'frontend'
$python = Join-Path $backend '.venv\Scripts\python.exe'
$vite = Join-Path $frontend 'node_modules\.bin\vite.cmd'
$logs = Join-Path $root 'demo-logs'
$apiPort = 8765
$webPort = 5180
$url = "http://localhost:$webPort"

foreach ($need in @($python, $vite)) {
    if (-not (Test-Path $need)) {
        throw "Missing $need. One-time setup: python -m venv backend\.venv, backend\.venv\Scripts\python -m pip install -r backend\requirements.txt, then npm install in frontend\."
    }
}
foreach ($port in @($apiPort, $webPort)) {
    if (Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue) {
        throw "Port $port is already in use. Close the old dev server or backend window and run this again."
    }
}
New-Item -ItemType Directory -Force $logs | Out-Null

# One flag controls both sides (see CLAUDE.md). Process variables beat the .env file.
$env:VITE_BUILD = $Build
$env:VITE_API_URL = "http://127.0.0.1:$apiPort"

if ($Refresh) {
    Write-Host "Refreshing papers (last $Days days, build=$Build). This takes a few minutes..." -ForegroundColor Cyan
    Push-Location $backend
    try {
        & $python -m app.ingest --source arxiv --days $Days
        & $python -m app.ingest --source pubmed --lens worm --days $Days
        & $python -m app.ingest --source biorxiv --days $Days
    } finally { Pop-Location }
}

$procs = @()
function Stop-All {
    foreach ($p in $script:procs) {
        if ($p -and -not $p.HasExited) { & taskkill /T /F /PID $p.Id | Out-Null }
    }
}

try {
    Write-Host "Starting backend on port $apiPort ..."
    $procs += Start-Process -FilePath $python -WindowStyle Hidden -PassThru -WorkingDirectory $backend `
        -ArgumentList '-m', 'uvicorn', 'app.main:app', '--port', $apiPort `
        -RedirectStandardOutput (Join-Path $logs 'backend.log') -RedirectStandardError (Join-Path $logs 'backend.err.log')

    Write-Host "Starting front end on port $webPort ..."
    $procs += Start-Process -FilePath $vite -WindowStyle Hidden -PassThru -WorkingDirectory $frontend `
        -ArgumentList '--port', $webPort, '--strictPort' `
        -RedirectStandardOutput (Join-Path $logs 'frontend.log') -RedirectStandardError (Join-Path $logs 'frontend.err.log')

    $ready = $false
    foreach ($i in 1..60) {
        try {
            $api = Invoke-WebRequest "http://127.0.0.1:$apiPort/lenses" -UseBasicParsing -TimeoutSec 2
            $web = Invoke-WebRequest $url -UseBasicParsing -TimeoutSec 2
            if ($api.StatusCode -eq 200 -and $web.StatusCode -eq 200) { $ready = $true; break }
        } catch { Start-Sleep -Seconds 1 }
    }
    if (-not $ready) { throw "Not ready after 60 seconds. See $logs for the logs." }

    $lensCount = ($api.Content | ConvertFrom-Json).Count
    Write-Host "Ready: $lensCount lenses ($Build build). $url" -ForegroundColor Green

    if ($SelfTest) { return }
    Start-Process $url
    Write-Host "Press Enter here to stop Polymath." -ForegroundColor Yellow
    [void](Read-Host)
} finally {
    Stop-All
    Write-Host "Stopped."
}
