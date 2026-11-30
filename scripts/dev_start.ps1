# Rashan360 AI — Standardized Local Development Startup (Windows PowerShell)
# Uses backend port 8001 (avoiding conflicts with unrelated local services on port 8000)
# and frontend port 5173 (Vite proxy defaults to http://127.0.0.1:8001).

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot

Write-Host "Starting Rashan360 AI Backend on http://127.0.0.1:8001 ..." -ForegroundColor Green
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$Root\backend'; .\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8001 --reload"

Write-Host "Starting Rashan360 AI Frontend on http://127.0.0.1:5173 ..." -ForegroundColor Green
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$Root\frontend'; `$env:VITE_BACKEND_URL='http://127.0.0.1:8001'; npm run dev -- --host 127.0.0.1 --port 5173"
