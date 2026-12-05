$ErrorActionPreference = "SilentlyContinue"

$RootDir = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$LogsDir = Join-Path $RootDir "storage\logs"
$PidFile = Join-Path $LogsDir "pids.json"

if (-not (Test-Path $PidFile)) {
    Write-Host "[INFO] No active PID file found at $PidFile. Nothing to stop."
    exit 0
}

$Pids = Get-Content $PidFile -Raw | ConvertFrom-Json

function Stop-ProcessTree {
    param([int]$TargetPid, [string]$Label)
    if ($TargetPid -le 0) { return }
    $proc = Get-Process -Id $TargetPid -ErrorAction SilentlyContinue
    if ($proc) {
        Write-Host "[INFO] Stopping $Label (PID: $TargetPid)..."
        # Use taskkill /T /F on Windows to cleanly terminate child processes (e.g., npm -> next-server)
        & taskkill.exe /PID $TargetPid /T /F > $null 2>&1
        Write-Host "[OK] $Label stopped."
    } else {
        Write-Host "[INFO] $Label (PID: $TargetPid) is not running."
    }
}

if ($Pids.frontend_pid) { Stop-ProcessTree -TargetPid $Pids.frontend_pid -Label "Next.js Frontend" }
if ($Pids.worker_pid)   { Stop-ProcessTree -TargetPid $Pids.worker_pid   -Label "Background Worker" }
if ($Pids.backend_pid)  { Stop-ProcessTree -TargetPid $Pids.backend_pid  -Label "FastAPI Backend" }

Remove-Item $PidFile -Force -ErrorAction SilentlyContinue
Write-Host "[OK] All RoadDocs AI processes stopped. Databases and documents preserved."
