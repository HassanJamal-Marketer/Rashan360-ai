<#
.SYNOPSIS
  Start the isolated Rashan360 AI Buildathon production demonstration (127.0.0.1:8080)
  and expose ONLY that isolated server via a free Cloudflare Quick Tunnel.
.NOTES
  - Does NOT expose Vite dev (5173), dev backend (8001), or unrelated port 8000.
  - Does NOT store any API keys (loaded server-side from backend/.env).
  - Temporary trycloudflare.com URLs change on restart and stop when this laptop sleeps.
#>
$ErrorActionPreference = "Stop"

$RepoRoot = Split-Path -Parent $PSScriptRoot
$BackendDir = Join-Path $RepoRoot "backend"
$PythonExe = Join-Path $BackendDir ".venv\Scripts\python.exe"
$DemoPort = 8080
$DemoUrl = "http://127.0.0.1:$DemoPort"
$PidDir = Join-Path $RepoRoot "scratch"
New-Item -ItemType Directory -Force -Path $PidDir | Out-Null
$ServerPidFile = Join-Path $PidDir "demo_server_8080.pid"
$TunnelPidFile = Join-Path $PidDir "demo_tunnel_8080.pid"
$TunnelLogFile = Join-Path $PidDir "demo_tunnel_8080.log"

# Locate cloudflared
$Cloudflared = (Get-Command cloudflared -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Source)
if (-not $Cloudflared) {
    foreach ($candidate in @("C:\Program Files (x86)\cloudflared\cloudflared.exe", "C:\Program Files\cloudflared\cloudflared.exe")) {
        if (Test-Path $candidate) { $Cloudflared = $candidate; break }
    }
}
if (-not $Cloudflared) {
    throw "cloudflared is not installed. Run: winget install --id Cloudflare.cloudflared --exact"
}

# Verify compiled frontend exists
$DistIndex = Join-Path $RepoRoot "frontend\dist\index.html"
if (-not (Test-Path $DistIndex)) {
    throw "frontend/dist/index.html not found. Run 'cd frontend && npm run build' first."
}

# Ensure isolated demo DB exists
$DemoDb = Join-Path $BackendDir "demo_public.db"
if (-not (Test-Path $DemoDb)) {
    Write-Host "Creating clean isolated demo database (demo_public.db)..."
    & $PythonExe (Join-Path $BackendDir "scripts\prepare_isolated_demo_db.py")
}

# Start isolated production demo server on 127.0.0.1:8080 if not already listening
$listening = Get-NetTCPConnection -LocalPort $DemoPort -State Listen -ErrorAction SilentlyContinue
if (-not $listening) {
    Write-Host "Starting isolated production demo server on $DemoUrl ..."
    $env:APP_ENV = "production"
    $env:SERVE_FRONTEND_DIST = "true"
    $env:FRONTEND_DIST_DIR = "../frontend/dist"
    $env:PUBLIC_BUILDATHON_DEMO = "true"
    $env:TRUST_PROXY_HEADERS = "true"
    $env:HSTS_ENABLED = "true"
    $env:DATABASE_URL = "sqlite:///./demo_public.db"
    $env:AI_RATE_LIMIT_PER_MINUTE = "6"
    $env:AI_IP_RATE_LIMIT_PER_MINUTE = "12"
    $env:AI_GLOBAL_RATE_LIMIT_PER_MINUTE = "20"
    $env:AI_GLOBAL_DAILY_LIMIT = "150"

    $proc = Start-Process -FilePath $PythonExe `
        -ArgumentList @("-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "$DemoPort", "--workers", "1") `
        -WorkingDirectory $BackendDir `
        -PassThru -WindowStyle Hidden
    $proc.Id | Out-File -FilePath $ServerPidFile -Encoding ascii
} else {
    Write-Host "Isolated demo server already listening on port $DemoPort."
}

# Wait for readiness probe
$ready = $false
for ($i = 0; $i -lt 20; $i++) {
    try {
        $resp = Invoke-RestMethod -Uri "$DemoUrl/api/v1/health/ready" -TimeoutSec 3
        if ($resp.status -eq "ready") { $ready = $true; break }
    } catch { }
    Start-Sleep -Seconds 1
}
if (-not $ready) {
    throw "Isolated demo server on $DemoUrl failed readiness check."
}
Write-Host "Backend readiness: READY ($DemoUrl/api/v1/health/ready)"

# Stop any stale tunnel tracked by our PID file
if (Test-Path $TunnelPidFile) {
    $oldPid = Get-Content $TunnelPidFile -ErrorAction SilentlyContinue
    if ($oldPid) { Stop-Process -Id $oldPid -Force -ErrorAction SilentlyContinue }
    Remove-Item $TunnelPidFile -ErrorAction SilentlyContinue
}
if (Test-Path $TunnelLogFile) { Remove-Item $TunnelLogFile -Force }

Write-Host "Starting Cloudflare Quick Tunnel to $DemoUrl ..."
$tproc = Start-Process -FilePath $Cloudflared `
    -ArgumentList @("tunnel", "--url", $DemoUrl, "--logfile", $TunnelLogFile) `
    -PassThru -WindowStyle Hidden
$tproc.Id | Out-File -FilePath $TunnelPidFile -Encoding ascii

$publicUrl = $null
for ($i = 0; $i -lt 30; $i++) {
    if (Test-Path $TunnelLogFile) {
        $match = Select-String -Path $TunnelLogFile -Pattern "https://[a-z0-9-]+\.trycloudflare\.com" -ErrorAction SilentlyContinue | Select-Object -First 1
        if ($match) {
            $publicUrl = $match.Matches[0].Value
            break
        }
    }
    Start-Sleep -Seconds 1
}

if ($publicUrl) {
    Write-Host ""
    Write-Host "==========================================================" -ForegroundColor Green
    Write-Host " Rashan360 AI Public Buildathon Demo URL:" -ForegroundColor Green
    Write-Host "   $publicUrl" -ForegroundColor Cyan
    Write-Host " Keep this laptop awake and online during judging." -ForegroundColor Yellow
    Write-Host " Stop safely with: .\scripts\stop_buildathon_demo.ps1" -ForegroundColor Yellow
    Write-Host "==========================================================" -ForegroundColor Green
} else {
    Write-Warning "Tunnel started (PID $($tproc.Id)) but URL not yet visible in $TunnelLogFile."
}
