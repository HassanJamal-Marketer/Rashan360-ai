<#
.SYNOPSIS
  Safely stop ONLY the Rashan360 AI Cloudflare Quick Tunnel and isolated demo server (port 8080).
  Preserves local development servers (5173, 8001) and unrelated processes (e.g., port 8000).
#>
$ErrorActionPreference = "SilentlyContinue"

$RepoRoot = Split-Path -Parent $PSScriptRoot
$PidDir = Join-Path $RepoRoot "scratch"
$ServerPidFile = Join-Path $PidDir "demo_server_8080.pid"
$TunnelPidFile = Join-Path $PidDir "demo_tunnel_8080.pid"

if (Test-Path $TunnelPidFile) {
    $tpid = Get-Content $TunnelPidFile
    if ($tpid) {
        Stop-Process -Id $tpid -Force -ErrorAction SilentlyContinue
        Write-Host "Stopped Cloudflare Quick Tunnel (PID $tpid)."
    }
    Remove-Item $TunnelPidFile -Force
}

if (Test-Path $ServerPidFile) {
    $spid = Get-Content $ServerPidFile
    if ($spid) {
        Stop-Process -Id $spid -Force -ErrorAction SilentlyContinue
        Write-Host "Stopped isolated demo server (PID $spid)."
    }
    Remove-Item $ServerPidFile -Force
}

# Also clean up any remaining listener strictly on port 8080 (never touching 5173, 8001, or 8000)
$conn = Get-NetTCPConnection -LocalPort 8080 -State Listen -ErrorAction SilentlyContinue
if ($conn) {
    foreach ($c in $conn) {
        Stop-Process -Id $c.OwningProcess -Force -ErrorAction SilentlyContinue
        Write-Host "Stopped remaining port 8080 listener (PID $($c.OwningProcess))."
    }
}

Write-Host "Isolated Buildathon demo stopped. Dev servers (5173, 8001) and unrelated processes untouched."
