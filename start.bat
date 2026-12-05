@echo off
setlocal
cd /d "%~dp0"

echo ============================================================
echo   Starting RoadDocs AI
echo ============================================================

REM Check Python & Node
python --version >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Python is not installed or not in PATH.
    exit /b 1
)
node --version >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Node.js is not installed or not in PATH.
    exit /b 1
)

REM Run setup automatically if initial setup is missing
if not exist ".venv\Scripts\python.exe" (
    echo [INFO] Virtual environment not found. Running setup.bat first...
    call setup.bat
    if errorlevel 1 exit /b 1
)
if not exist "frontend\node_modules" (
    echo [INFO] Frontend dependencies not found. Running setup.bat first...
    call setup.bat
    if errorlevel 1 exit /b 1
)
if not exist ".env" (
    if exist ".env.example" copy /Y ".env.example" ".env" >nul
)

powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\start.ps1"
if errorlevel 1 (
    echo [ERROR] Failed to start RoadDocs AI services.
    exit /b 1
)

exit /b 0
