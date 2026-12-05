$ErrorActionPreference = "Stop"

$RootDir = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$VenvPython = Join-Path $RootDir ".venv\Scripts\python.exe"
$BackendDir = Join-Path $RootDir "backend"
$FrontendDir = Join-Path $RootDir "frontend"
$LogsDir = Join-Path $RootDir "storage\logs"
$PidFile = Join-Path $LogsDir "pids.json"

if (-not (Test-Path $LogsDir)) {
    New-Item -ItemType Directory -Path $LogsDir -Force | Out-Null
}

# Load .env into current process environment
$EnvFile = Join-Path $RootDir ".env"
if (Test-Path $EnvFile) {
    Get-Content $EnvFile | ForEach-Object {
        $line = $_.Trim()
        if ($line -and -not $line.StartsWith("#")) {
            $parts = $line -split "=", 2
            if ($parts.Length -eq 2) {
                $key = $parts[0].Trim()
                $val = $parts[1].Trim()
                [Environment]::SetEnvironmentVariable($key, $val, "Process")
            }
        }
    }
}

$BackendHost = if ($env:BACKEND_HOST) { $env:BACKEND_HOST } else { "127.0.0.1" }
$BackendPort = if ($env:BACKEND_PORT) { $env:BACKEND_PORT } else { "8000" }
$FrontendPort = if ($env:FRONTEND_PORT) { $env:FRONTEND_PORT } else { "3000" }

# Stop any stale RoadDocs processes recorded in pids.json
if (Test-Path $PidFile) {
    Write-Host "[INFO] Checking for previously started RoadDocs AI processes..."
    & (Join-Path $RootDir "scripts\stop.ps1")
}

# Ensure migrations are up to date
Write-Host "[INFO] Verifying database migrations..."
Push-Location $BackendDir
& $VenvPython -m alembic upgrade head
if ($LASTEXITCODE -ne 0) {
    Pop-Location
    throw "Alembic migration failed."
}
Pop-Location

# Ensure demo data is seeded if DB is empty
& $VenvPython -c "import sys; sys.path.insert(0, r'$BackendDir'); from app.services.seed_data import initialize_system; initialize_system()"
if ($LASTEXITCODE -ne 0) {
    throw "Database initialization failed."
}

$BackendOutLog = Join-Path $LogsDir "backend.out.log"
$BackendErrLog = Join-Path $LogsDir "backend.err.log"
$WorkerOutLog = Join-Path $LogsDir "worker.out.log"
$WorkerErrLog = Join-Path $LogsDir "worker.err.log"
$FrontendOutLog = Join-Path $LogsDir "frontend.out.log"
$FrontendErrLog = Join-Path $LogsDir "frontend.err.log"

Write-Host "[INFO] Starting FastAPI Backend on http://$BackendHost`:$BackendPort..."
$BackendProc = Start-Process -FilePath $VenvPython `
    -ArgumentList "-m", "uvicorn", "main:app", "--host", $BackendHost, "--port", $BackendPort `
    -WorkingDirectory $BackendDir `
    -RedirectStandardOutput $BackendOutLog `
    -RedirectStandardError $BackendErrLog `
    -WindowStyle Hidden `
    -PassThru

Write-Host "[INFO] Starting Persistent Background Indexing Worker..."
$WorkerProc = Start-Process -FilePath $VenvPython `
    -ArgumentList "-m", "app.worker.worker" `
    -WorkingDirectory $BackendDir `
    -RedirectStandardOutput $WorkerOutLog `
    -RedirectStandardError $WorkerErrLog `
    -WindowStyle Hidden `
    -PassThru

Write-Host "[INFO] Starting Next.js Frontend on http://localhost:$FrontendPort..."
$NpmCmd = (Get-Command npm.cmd -ErrorAction SilentlyContinue).Source
if (-not $NpmCmd) { $NpmCmd = "npm.cmd" }
$FrontendProc = Start-Process -FilePath $NpmCmd `
    -ArgumentList "run", "dev", "--", "-p", $FrontendPort `
    -WorkingDirectory $FrontendDir `
    -RedirectStandardOutput $FrontendOutLog `
    -RedirectStandardError $FrontendErrLog `
    -WindowStyle Hidden `
    -PassThru

$Pids = @{
    backend_pid  = $BackendProc.Id
    worker_pid   = $WorkerProc.Id
    frontend_pid = $FrontendProc.Id
    started_at   = (Get-Date).ToString("o")
}
$Pids | ConvertTo-Json | Set-Content -Path $PidFile -Encoding UTF8

# Wait for Backend Health Check
Write-Host "[INFO] Waiting for backend health check..."
$Healthy = $false
for ($i = 0; $i -lt 30; $i++) {
    Start-Sleep -Seconds 1
    try {
        $resp = Invoke-RestMethod -Uri "http://$BackendHost`:$BackendPort/health" -TimeoutSec 2
        if ($resp.status -eq "ok") {
            $Healthy = $true
            break
        }
    } catch {
        # keep waiting
    }
}

if (-not $Healthy) {
    Write-Host "[WARNING] Backend health check did not respond within 30s. Check $BackendErrLog"
} else {
    Write-Host "[OK] Backend health check passed."
}

# Wait briefly for Frontend
$FrontendReady = $false
for ($i = 0; $i -lt 30; $i++) {
    Start-Sleep -Seconds 1
    try {
        $resp = Invoke-WebRequest -Uri "http://localhost:$FrontendPort" -TimeoutSec 2 -UseBasicParsing
        if ($resp.StatusCode -ge 200 -and $resp.StatusCode -lt 500) {
            $FrontendReady = $true
            break
        }
    } catch {
        # keep waiting
    }
}

if (-not $FrontendReady) {
    Write-Host "[WARNING] Frontend did not respond within 30s. Check $FrontendErrLog"
} else {
    Write-Host "[OK] Frontend is responding."
}

Write-Host ""
Write-Host "============================================================"
Write-Host "  RoadDocs AI is running!"
Write-Host "============================================================"
Write-Host "  Frontend UI:    http://localhost:$FrontendPort"
Write-Host "  Backend API:    http://localhost:$BackendPort"
Write-Host "  API Docs:       http://localhost:$BackendPort/docs"
Write-Host "  Health Check:   http://localhost:$BackendPort/health"
Write-Host "  Logs Folder:    $LogsDir"
Write-Host "  PIDs Saved:     $PidFile"
Write-Host "  To stop:        stop.bat"
Write-Host "============================================================"
